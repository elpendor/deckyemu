import { addedGame } from "./addedGames";
import {
  approveLaunch,
  launchBounced,
  launchMissing,
  launchNoticesForGame,
  sourceNoticeShown,
} from "./backend";
import { showFixNotice } from "./FixNoticeModal";
import { showGameModeSetup } from "./GameModeSetupModal";
import { showLaunchConflict } from "./LaunchConflictModal";
import { showDriverUpdate } from "./DriverUpdateModal";
import { showMissingFirmware } from "./MissingFirmwareModal";
import { showMissingPiece } from "./MissingPieceModal";
import { showSteamInputOff } from "./SteamInputOffModal";
import type { MissingPiece } from "./missingPiece";
import {
  launchApp,
  onGameLaunch,
  runningGames,
  turnOnSteamInput,
  type RunningGame,
} from "./steam";
import { logError } from "./logError";

/**
 * The panel half of the launch gate.
 *
 * Steam will not warn before launching one of our games over a running one: its
 * check is gated on `app_type & 1` (`EAppType.Game`) and every DeckyEmu game is
 * a non-Steam shortcut, `1073741824`. Nothing on the Steam side can stop the
 * launch either -- `launchers.py` records what each of the two candidates did
 * instead, both measured on a device.
 *
 * What stops it is the generated launcher script, because that is what Steam
 * actually starts; the emulator is the line after. The script refuses and
 * leaves a note. This side collects the note and asks:
 *
 *   Steam starts a launch  ->  onGameLaunch
 *     one of ours, and the launcher refused  ->  the dialog, then relaunch
 *     anything else                          ->  nothing at all
 *
 * **Asked rather than predicted**, and that is the whole design. This side could
 * work out for itself that two games are about to overlap, but then the dialog
 * and the launcher would be two guesses that can disagree -- and the way they
 * disagree is a game that silently does not start with nothing on screen to say
 * why. Waiting for the note means the dialog only ever belongs to a launch that
 * really was stopped.
 */

/** How long to wait for the launcher to leave its note, and how often to look. */
const BOUNCE_TIMEOUT_MS = 4000;
const BOUNCE_POLL_MS = 250;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Wait for this launch to be refused, or decide it was not.
 *
 * Polled rather than pushed because the two ends share no channel: the launcher
 * is `/bin/sh` with Steam's runtime stripped out of its environment, and a file
 * it can write is the whole protocol. The two are milliseconds apart in practice
 * -- the script runs about 90ms after the launch starts -- but the backend call
 * has to get there too, so the window is generous and cheap: a handful of calls
 * that stop at the first yes.
 */
type Stopped =
  | { reason: "gamemode" }
  | { reason: "conflict"; others: string }
  | { reason: "missing"; piece: MissingPiece; name: string; what: string };

async function waitForStop(appId: number): Promise<Stopped | null> {
  const deadline = Date.now() + BOUNCE_TIMEOUT_MS;
  for (;;) {
    try {
      // **Both notes, every tick.** A launcher writes one or the other and
      // exits, so which one is not knowable in advance -- and asking for the
      // second only after giving up on the first would put the dialog four
      // seconds behind a game that was already back at the library.
      const [conflict, missing] = await Promise.all([
        launchBounced(appId),
        launchMissing(appId),
      ]);
      if (conflict?.game_mode) return { reason: "gamemode" };
      if (conflict?.bounced) return { reason: "conflict", others: conflict.others ?? "" };
      if (missing?.missing)
        return {
          reason: "missing",
          piece: missing.missing,
          name: missing.name ?? "",
          what: missing.what ?? "",
        };
    } catch (error) {
      // The backend is the only thing that can answer this. If it cannot, the
      // launcher has already decided either way and nothing here improves on it.
      logError("could not check whether the launch was stopped", error);
      return null;
    }
    if (Date.now() >= deadline) return null;
    await sleep(BOUNCE_POLL_MS);
  }
}

/**
 * Fall back to the ids the launcher saw when Steam's own list has nothing.
 *
 * `RunningApps` is the better source because it carries names, but the two are
 * read at slightly different moments and this dialog must never open with an
 * empty list behind it -- it puts `running[0]` straight into a sentence.
 */
export function namedFromIds(others: string): RunningGame[] {
  return (others || "")
    .split(/\s+/)
    .filter(Boolean)
    .map((id) => ({ appId: Number(id), title: "another game", gameId: id }));
}

/**
 * Emulators already told about, so a second launch does not say it again.
 *
 * Per session and per emulator, because the thing being asked for is one action
 * -- update that emulator -- and repeating it every launch would turn a useful
 * notice into something people learn to dismiss without reading.
 */
const told = new Set<string>();

/**
 * Say, as a game starts, that a fix it asked for is not doing what it says.
 *
 * Two cases, and they are the same thing from the user's side -- what the switch
 * claims is not what is happening. A fix that is switched on and working says
 * nothing at all.
 *
 * A dialog rather than a toast, which is what this was. Ten seconds at the exact
 * moment a game takes over the screen is the least readable place to put a
 * sentence, and this one is not decoration: it is the only thing standing
 * between a switch that reads "on" and an emulator behaving as though it were
 * off. It also carries the decision, which a toast cannot.
 *
 * Still never blocks the launch and never fails it: the game is starting either
 * way, the dialog is over it, and a notice that could stop a launch would be a
 * worse bug than the one it describes.
 */
async function noticeFixes(appId: number, coreId: string): Promise<void> {
  if (told.has(coreId)) return;
  try {
    const result = await launchNoticesForGame(appId);
    const notices = result?.notices ?? [];
    if (notices.length === 0) return;
    told.add(coreId);
    showFixNotice(notices);
    // Recorded only now, because the dialog is on screen. The same list is read
    // to draw the Emulators tab, so marking it when the notice is *fetched*
    // would spend the one showing on a panel opened for something else.
    if (notices.some((notice) => notice.state === "source_moved")) {
      void sourceNoticeShown(coreId.replace(/^emu:/, ""))
        .catch((error) => logError("could not record the source notice", error));
    }
  } catch (error) {
    logError("could not check this game's fixes", error);
  }
}

/** Watch for a stopped launch and ask about it. Returns an unregister function. */
export function watchLaunches(): () => void {
  return onGameLaunch((appId) => {
    void handleLaunch(appId);
  });
}

async function handleLaunch(appId: number): Promise<void> {
  const game = addedGame(appId);
  // Not one of ours: the launcher is not ours to gate, so nothing was stopped
  // and there is nothing to say about it.
  if (!game) return;

  // Ahead of the wait below, which can take four seconds: by then the game is
  // on screen and a toast about it has missed its moment. Not awaited, so a slow
  // backend cannot delay the gate this function exists for.
  void noticeFixes(appId, game.core_id);

  // Read now, not after the wait. By then the launch has resolved and this list
  // has moved on.
  const others = runningGames(appId);

  const stopped = await waitForStop(appId);
  if (stopped === null) return;

  if (stopped.reason === "gamemode") {
    showGameModeSetup(game.title);
    return;
  }
  if (stopped.reason === "missing") {
    if (stopped.piece === "driver") {
      showDriverUpdate({
        title: game.title,
        driver: stopped.name,
        onLaunch: () => launchApp(appId),
        onStartAnyway: () => launchApproved(appId),
      });
      return;
    }
    if (stopped.piece === "steaminput") {
      showSteamInputOff({
        title: game.title,
        emulator: stopped.name,
        onTurnOn: () => {
          turnOnSteamInput(appId);
          launchApp(appId);
        },
        onStartAnyway: () => launchApproved(appId),
      });
      return;
    }
    if (stopped.piece === "firmware") {
      showMissingFirmware({
        title: game.title,
        emulator: stopped.name,
        what: stopped.what,
        onStartAnyway: () => launchApproved(appId),
      });
      return;
    }
    showMissingPiece(stopped.piece, game.title, stopped.name);
    return;
  }
  const bounced = stopped.others;

  showLaunchConflict({
    title: game.title,
    running: others.length ? others : namedFromIds(bounced),
    onLaunch: () => launchApproved(appId),
  });
}

/** Launch again, past the gate once, because the user said so. */
function launchApproved(appId: number): void {
  void (async () => {
    try {
      await approveLaunch(appId);
    } catch (error) {
      // Without the token the next launch bounces again, which is a loop
      // with no way out. Better that nothing starts than that something
      // starts which cannot.
      logError("could not approve the launch", error);
      return;
    }
    launchApp(appId);
  })();
}
