import type { FileServerStatus } from "./library";
import { callable } from "../host";

/**
 * Signing in to somebody else's service: RetroAchievements and SteamGridDB.
 *
 * Mirrors `plugin_accounts.py`, which groups them for the reason that shows up
 * here too -- both are a credential this plugin holds on the user's behalf, both
 * have to be obtainable without typing on the on-screen keyboard, and both would
 * otherwise be a stray pair of endpoints in a file about something else.
 *
 * Neither password nor key is ever handed back to the frontend. RetroAchievements
 * returns a username; the SteamGridDB endpoints return whether a key was found
 * and where from.
 */

/** Who is signed in to RetroAchievements, and what it is set to do. */
export interface CheevosStatus {
  signed_in: boolean;
  username: string;
  enabled: boolean;
  hardcore: boolean;
  unlock_sound: boolean;
  steam_toasts: boolean;
  /** A web API key is kept, so the in-game page can list achievements. */
  web_key_set: boolean;
}

export const cheevosStatus = callable<[], CheevosStatus>("cheevos_status");
export const cheevosSignOut = callable<[], { ok: boolean }>("cheevos_sign_out");

export const validateSgdbKey = callable<
  [apiKey: string],
  { ok: boolean; error?: string }
>("validate_sgdb_key");


/** Put the RetroAchievements sign-in on a phone, by QR code and six digits. */
export const startCheevosSetup = callable<[], { ok: boolean; error?: string } & Partial<FileServerStatus>>(
  "start_cheevos_setup",
);
/** Take that form down, and the server with it unless a file is moving. */
export const endCheevosSetup = callable<[], { ok: boolean }>("end_cheevos_setup");

/** Whether IGDB is signed in, for game details on the Game Info tab. */
export const igdbStatus = callable<[], { signed_in: boolean }>("igdb_status");
export const igdbSignOut = callable<[], { ok: boolean }>("igdb_sign_out");
/** Put the IGDB sign-in on a phone, by QR code and six digits. */
export const startIgdbSetup = callable<[], { ok: boolean; error?: string } & Partial<FileServerStatus>>(
  "start_igdb_setup",
);
export const endIgdbSetup = callable<[], { ok: boolean }>("end_igdb_setup");

/** What IGDB says about one of our games. */
export interface GameInfo {
  summary: string;
  developers: string[];
  publishers: string[];
  franchises: string[];
  release: number;
  categories: number[];
}
/** `error` says why there's no info: "signed_out" or "unreachable". */
export const gameInfo = callable<
  [appId: number],
  { ours: boolean; info: GameInfo | null; error?: string }
>("game_info");
export const gameInfos = callable<[], Record<string, GameInfo>>("game_infos");

/** A game short of artwork: which slots, and what to look it up by. */
export interface MissingArt {
  app_id: number;
  title: string;
  missing: Array<"capsule" | "header" | "hero" | "logo">;
  rom_path: string;
  core_id: string;
  system: string;
}
export const missingMetadata = callable<
  [],
  { art: MissingArt[]; details: Array<{ app_id: number; title: string }>; igdb: boolean }
>("missing_metadata");
export const noteArtTried = callable<[appId: number, slots: string[]], { ok: boolean }>("note_art_tried");

/** A game IGDB has, as the picker lists it. */
export interface IgdbCandidate {
  id: number;
  name: string;
  year: number;
  platforms: string[];
  /** "remake", "mod" and so on; "" for a main game. */
  kind: string;
}
/** What IGDB gave this game, and whether that was picked by hand. */
export type KeptGameInfo = GameInfo & { igdb_id: number; name: string; platforms?: string[]; kind?: string };
export const gameDetailsSource = callable<
  [appId: number],
  { signed_in: boolean; pinned: boolean; info: KeptGameInfo | null }
>("game_details_source");
export const igdbCandidates = callable<
  [appId: number, term: string],
  { ok: boolean; error: string; term: string; candidates: IgdbCandidate[] }
>("igdb_candidates");
export const pickGameInfo = callable<
  [appId: number, igdbId: number],
  { ok: boolean; error: string; info: KeptGameInfo | null }
>("pick_game_info");
/** Re-match a game's details by another name, as after choosing its artwork. */
export const rematchGameInfo = callable<
  [appId: number, name: string],
  { ok: boolean; kept: boolean; info: KeptGameInfo | null; error: string }
>("rematch_game_info");
