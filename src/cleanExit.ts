import { addedGame } from "./addedGames";
import { inGameQuit } from "./backend";
import { logError } from "./logError";
import { runningGames } from "./steam";

/** How long RetroArch gets to quit before Steam's own close goes ahead. */
const QUIT_WAIT_MS = 8000;
const QUIT_POLL_MS = 200;
/** How long the service gets to answer before Steam's close goes ahead. */
const ASK_WAIT_MS = 3000;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** The appid inside a non-Steam shortcut's 64-bit GameID, or 0. */
export function appIdOfGameId(gameId: string): number {
  try {
    const id = BigInt(gameId);
    // A shortcut's GameID: the appid in the top 32 bits, 0x02000000 below.
    if ((id & 0xffffffffn) !== 0x02000000n) return 0;
    return Number(id >> 32n);
  } catch {
    return 0;
  }
}

async function gone(appId: number): Promise<boolean> {
  const deadline = Date.now() + QUIT_WAIT_MS;
  while (Date.now() < deadline) {
    if (!runningGames().some((game) => game.appId === appId)) return true;
    await sleep(QUIT_POLL_MS);
  }
  return false;
}

/**
 * Steam's Exit game, made a clean quit for DeckyEmu's RetroArch games.
 *
 * Steam ends a game with INT and TERM a millisecond apart, and RetroArch takes
 * the second as "exit now", in the middle of the shutdown the first started:
 * a core that writes its save only when unloading -- Beetle GBA -- loses it
 * (measured on a desktop, Dec 2026; the same as Emusync found). So for our
 * games `TerminateApp` first asks RetroArch to quit through the command pipe
 * its launcher made, as Quit in its menu does, and waits for it to go. Steam's
 * close still follows if it has not: a RetroArch that hangs, or a game with no
 * pipe (a standalone emulator), is closed exactly as before.
 *
 * Every caller of `TerminateApp` passes through here, the two-games dialog
 * included, which is wanted: closing a game to start another is the same exit.
 * Returns the unpatch.
 */
export function patchCleanExit(): () => void {
  // Through unknown: the plugin build types SteamClient.Apps, without an
  // index signature to take a replaced method.
  const apps = (globalThis as unknown as { SteamClient?: { Apps?: Record<string, unknown> } })
    .SteamClient?.Apps;
  const original = apps?.TerminateApp as ((...args: unknown[]) => unknown) | undefined;
  if (!apps || typeof original !== "function") return () => undefined;

  // One quit per game at a time: Steam, or a player pressing Exit game
  // again, may ask while the first waits. The repeat is dropped: Steam's close
  // would kill RetroArch mid-shutdown. The first falls back to it anyway.
  const quitting = new Set<number>();

  const patched = function (this: unknown, ...args: unknown[]) {
    const appId = appIdOfGameId(String(args[0] ?? ""));
    if (!appId || !addedGame(appId)) {
      return original.apply(this, args);
    }
    if (quitting.has(appId)) return undefined;
    quitting.add(appId);
    void (async () => {
      try {
        // A service that stopped answering must not leave Exit game dead.
        const asked = await Promise.race([
          inGameQuit(appId),
          sleep(ASK_WAIT_MS).then(() => undefined),
        ]);
        if (asked?.ok && (await gone(appId))) return;
      } catch (error) {
        logError("could not ask RetroArch to quit", error);
      }
      original.apply(apps, args);
    })().finally(() => quitting.delete(appId));
    return undefined;
  };

  apps.TerminateApp = patched;
  return () => {
    if (apps.TerminateApp === patched) apps.TerminateApp = original;
  };
}
