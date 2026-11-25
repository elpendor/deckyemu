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
