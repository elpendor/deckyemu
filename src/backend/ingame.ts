import { callable } from "../host";

/** One save slot, as RetroArch keeps it. */
export interface InGameSlot {
  slot: number;
  /** Unix seconds; 0 when the slot is empty. */
  saved_at: number;
  /** RetroArch's screenshot of the moment, as a data URL, or "". */
  thumbnail: string;
  /** Empty, with a deleted save that can be put back. */
  restorable?: boolean;
}

/** The running game as the in-game page shows it. See plugin_ingame.py. */
export interface InGameInfo {
  /** False for anything the page has nothing to offer for. */
  ok: boolean;
  system?: string;
  /** RetroAchievements hardcore is on, which turns save states off. */
  hardcore?: boolean;
  slots?: InGameSlot[];
  /** Changes with each launch. */
  session?: number;
  /** This game's own fast forward speed, or "default". */
  speed?: string;
  /** The speed this run has. */
  fastforward?: string;
  /** The speed the next launch gets, when it differs from this run's. */
  next_speed?: string;
}

export type InGameCommand =
  | "FAST_FORWARD"
  | "RESET"
  | "MENU_TOGGLE"
  | "SAVE_SLOT"
  | "LOAD_SLOT"
  | "DELETE_SLOT"
  | "RESTORE_SLOT";

export const inGameInfo = callable<[appid: number], InGameInfo>("ingame_info");
export const inGameCommand = callable<
  [appid: number, command: InGameCommand, slot?: number],
  { ok: boolean; error?: string }
>("ingame_command");
/** Ask the game's RetroArch to quit cleanly; false when it has no pipe. */
export const inGameQuit = callable<[appid: number], { ok: boolean }>("ingame_quit");

export const inGameSetSpeed = callable<[appid: number, speed: string], { ok: boolean; error?: string }>(
  "ingame_set_speed",
);

/** One achievement, from RetroAchievements' web API. */
export interface InGameAchievement {
  id: number;
  title: string;
  description: string;
  points: number;
  earned: boolean;
  earned_hardcore: boolean;
  /** As RetroAchievements writes it, e.g. "2026-11-23 18:04:12"; "" if not. */
  earned_at: string;
  /** Badge image URL; the greyed one while not earned. */
  badge: string;
  /** Share of the game's players who have it, in percent. */
  rarity: number;
}

/** The running game's achievements. See plugin_ingame.ingame_achievements. */
export interface InGameAchievements {
  state: "off" | "loading" | "unidentified" | "ok";
  user?: string;
  hardcore?: boolean;
  earned?: number;
  total?: number;
  points?: number;
  points_total?: number;
  /** Unlocked this run, from RetroArch's log. */
  session?: { id: number; title: string }[];
  /** The full list; empty without a web API key. */
  achievements?: InGameAchievement[];
  has_key?: boolean;
}

export const inGameAchievements = callable<[appid: number], InGameAchievements>("ingame_achievements");

/** An unlock RetroArch logged, with what the achievement list adds. */
export interface InGameUnlock {
  id: number;
  title: string;
  /** "" and 0 without the web API key. */
  description: string;
  points: number;
  rarity: number;
  badge: string;
}

/** See plugin_ingame.ingame_unlocks. */
export interface InGameUnlocks {
  /** False when Steam notifications for unlocks are off: stop asking. */
  enabled: boolean;
  cursor?: string;
  unlocks?: InGameUnlock[];
}

export const inGameUnlocks = callable<[appid: number, cursor: string], InGameUnlocks>("ingame_unlocks");

/** One of a game's RetroAchievements, for its Your Stuff tab. */
export interface LibraryAchievement {
  id: number;
  title: string;
  description: string;
  earned: boolean;
  /** Unix seconds; 0 when locked. */
  earned_at: number;
  /** The unlocked badge; the locked one adds `_lock` to its name. */
  badge: string;
  /** Percent of the game's players who have it. */
  rarity: number;
}
export const libraryAchievements = callable<
  [appid: number],
  { ok: boolean; achievements?: LibraryAchievement[] }
>("library_achievements");
