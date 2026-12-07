import { isAddedGame, onAddedGamesChange } from "./addedGames";
import { gameInfo, gameInfos, libraryAchievements } from "./backend";
import { patchAchievements } from "./steam/achievements";
import { patchNotes } from "./steam/notes";
import { patchGameInfo, type GameDetails, type GameInfoPatch } from "./steam/gameInfo";

/**
 * Our games' Steam pages: IGDB details on Game Info; RetroAchievements, and
 * saved notes that open, on Your Stuff. Started with the plugin; the panel
 * calls `retryGameDetails` after an IGDB sign-in, so a page already looked at
 * asks again.
 */

let patch: GameInfoPatch | null = null;
let reloadAchievements: ((appId: number) => void) | null = null;

/** Only DeckyEmu games are ever touched; every other app stays Steam's. */
const isOurs = isAddedGame;

export function startGameDetails(): () => void {
  // All three at once, from the app ids the last run left (see addedGames),
  // so nothing waits for the backend before treating our games as ours.
  patch = patchGameInfo(isOurs, async (appId) => (await gameInfo(appId)).info, {});
  // Saved notes on a non-Steam game open again, rather than a blank one.
  const notes = patchNotes(isOurs);
  // RetroAchievements in Steam's own Achievements section and page.
  const achievements = patchAchievements(isOurs, async (appId) => {
    const answer = await libraryAchievements(appId);
    return answer.ok ? (answer.achievements ?? []) : null;
  });

  reloadAchievements = achievements.reload;

  // The details already looked up, taken in once the backend has them.
  void gameInfos()
    .then((known) => patch?.seed(known))
    .catch((error) => console.error("[deckyemu] could not read kept game details", error));

  // A game that became ours, or stopped being, while its page was open: its
  // tabs are redrawn rather than left as they were.
  const stopListening = onAddedGamesChange((changed) => {
    patch?.refresh(changed);
    achievements.refresh(changed);
    notes.refresh(changed);
  });

  return () => {
    stopListening();
    achievements.stop();
    reloadAchievements = null;
    notes.stop();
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

/** Ask a game's achievements again, as after an unlock while it runs. */
export function refreshAchievements(appId: number): void {
  reloadAchievements?.(appId);
}
