import { addedGame } from "./addedGames";
import { refreshAchievements } from "./gameDetails";
import { inGameUnlocks } from "./backend";
import { logError } from "./logError";
import { onGameLaunch, runningGames } from "./steam";
import { showAchievementToast } from "./steam/achievementToast";

/**
 * RetroAchievements unlocks as Steam's own achievement notifications.
 *
 * RetroArch logs each unlock; while one of our RetroArch games runs, this asks
 * the service for new ones and hands each to Steam. Off unless switched on in
 * the Achievements settings, which also turns RetroArch's own popup off: the
 * service answers `enabled: false` and the watch ends at once.
 *
 * Steam says nothing when a shortcut ends (see playWatch.ts), so the watch
 * looks at RunningApps and stops when the game is gone.
 */

/** How often to ask while a game runs: a stat and a short read each time. */
const LOOK_MS = 1500;

/** appid -> its timer, so a relaunch does not start a second one and a
 * replaced bundle can stop its own. */
const watching = new Map<number, number>();

function watchOne(appId: number): void {
  if (watching.has(appId)) return;
  let cursor = "";
  let seen = false;
  const startedAt = Date.now();

  const stop = () => {
    window.clearInterval(watching.get(appId));
    watching.delete(appId);
  };

  const look = async () => {
    const up = runningGames().some((game) => game.appId === appId);
    if (up) seen = true;
    // Not yet listed just after launch; a game never seen in a minute did
    // not start.
    else if (seen || Date.now() - startedAt > 60_000) return stop();
    try {
      const answer = await inGameUnlocks(appId, cursor);
      if (!answer.enabled) return stop();
      cursor = answer.cursor ?? cursor;
      // Steam's Achievements page for the game keeps its list for a minute;
      // asked again, it shows the unlock with the notification.
      if (answer.unlocks?.length) refreshAchievements(appId);
      for (const unlock of answer.unlocks ?? []) {
        showAchievementToast({
          appId,
          title: unlock.title,
          description: unlock.points ? `${unlock.description} · ${unlock.points} pts` : unlock.description,
          imageUrl: unlock.badge,
          rarity: unlock.rarity,
        });
      }
    } catch (error) {
      logError("could not check for achievement unlocks", error);
    }
  };
  watching.set(appId, window.setInterval(() => void look(), LOOK_MS));
}

function watchIfOurs(appId: number): void {
  if (addedGame(appId)?.core_path.endsWith("_libretro.so")) watchOne(appId);
}

/** Start watching our RetroArch games, including one already running when
 * this loads. Returns the way to stop. */
export function watchUnlocks(): () => void {
  for (const game of runningGames()) watchIfOurs(game.appId);
  const stopLaunches = onGameLaunch(watchIfOurs);
  return () => {
    stopLaunches();
    for (const timer of watching.values()) window.clearInterval(timer);
    watching.clear();
  };
}
