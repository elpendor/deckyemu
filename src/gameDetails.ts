import { gameInfo, gameInfos } from "./backend";
import { patchGameInfo, type GameDetails, type GameInfoPatch } from "./steam/gameInfo";

/**
 * IGDB's details on our games' Game Info tab. Started with the plugin; the
 * panel calls `retryGameDetails` after an IGDB sign-in, so a page already
 * looked at asks again.
 */

let patch: GameInfoPatch | null = null;

export function startGameDetails(): () => void {
  let stopped = false;
  void gameInfos()
    .catch((error) => {
      console.error("[deckyemu] could not read kept game details", error);
      return {};
    })
    .then((known) => {
      if (stopped) return;
      patch = patchGameInfo(async (appId) => (await gameInfo(appId)).info, known);
    });
  return () => {
    stopped = true;
    patch?.stop();
    patch = null;
  };
}

export function retryGameDetails(): void {
  patch?.retry();
}

/** Show these details for a game at once, as after picking them by hand. */
export function setGameDetails(appId: number, info: GameDetails | null): void {
  patch?.set(appId, info);
}

/** Read every game's kept details again, as after signing out or a fill-in. */
export async function reloadGameDetails(): Promise<void> {
  try {
    patch?.replace(await gameInfos());
  } catch (error) {
    console.error("[deckyemu] could not reload game details", error);
  }
}
