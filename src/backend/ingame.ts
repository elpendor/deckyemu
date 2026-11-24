import { callable } from "../host";

/** One save slot, as RetroArch keeps it. */
export interface InGameSlot {
  slot: number;
  /** Unix seconds; 0 when the slot is empty. */
  saved_at: number;
  /** RetroArch's screenshot of the moment, as a data URL, or "". */
  thumbnail: string;
}

/** The running game as the in-game page shows it. See plugin_ingame.py. */
export interface InGameInfo {
  /** False for anything the page has nothing to offer for. */
  ok: boolean;
  system?: string;
  /** RetroAchievements hardcore is on, which turns save states off. */
  hardcore?: boolean;
  slots?: InGameSlot[];
  /** A load this session can be taken back. */
  can_undo?: boolean;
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
  | "UNDO_LOAD";

export const inGameInfo = callable<[appid: number], InGameInfo>("ingame_info");
export const inGameCommand = callable<
  [appid: number, command: InGameCommand, slot?: number],
  { ok: boolean; error?: string }
>("ingame_command");
export const inGameSetSpeed = callable<[appid: number, speed: string], { ok: boolean; error?: string }>(
  "ingame_set_speed",
);
