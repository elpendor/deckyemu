import { callable } from "../host";

import type { SaveBackupContents } from "./library";

/**
 * Adding a game: probing a ROM, resolving its name and artwork, and the
 * shortcut that comes out.
 *
 * `Core` lives here rather than in retroarch.ts because this is where what a
 * core *is* matters -- it is what a probe returns and what a game records. That
 * file imports it to talk about installing one.
 */

export interface Core {
  id: string;
  path: string;
  display_name: string;
  /** The core's own name, e.g. "BlastEm". Prefer this when listing cores. */
  short_name: string;
  system_name: string;
  databases: string[];
  /**
   * A short label per entry in `databases`, in the same order — "Genesis",
   * "Game Gear". Sent from the backend because the name table is there: the
   * database name's own last word is "Mark III" for the Master System.
   */
  database_labels: string[];
  extensions: string[];
  /**
   * A native port of one game, which is neither an emulator nor a core. Listed
   * in its own group wherever the two are offered.
   */
  port?: boolean;
  has_info: boolean;
  /**
   * Whether the core publishes the memory map achievements are read from.
   * "yes" means it can take part, not that RetroAchievements has a set for a
   * given game; "unknown" means its .info file does not say, which is not a no.
   */
  cheevos: "yes" | "unknown";
  /**
   * Whether this emulator can change disc from its own menu.
   *
   * Only consulted for something that cannot be handed a playlist, and it
   * decides whether a multi-disc set may be one entry at all. PCSX2 reaches
   * them from *Change Disc* in the menu Select + Start opens; Xenia's own games
   * ask the console for the next disc and get it from the folder.
   */
  changes_disc?: boolean;
  /** Set for registered standalone emulators, which are shaped like cores. */
  source?: "emulator";
}

/**
 * The added game a Switch update or DLC belongs to. `app_id` is 0 when that game
 * is not in the library, and `problem` then says so.
 */
export interface GameContentOwner {
  kind: "update" | "dlc";
  /** "Update v2.0.2", "Update" or "DLC". */
  label: string;
  app_id: number;
  title: string;
  problem: string;
}

/** A catalog emulator that would run a file, not installed yet. */
export interface UninstalledEmulator {
  /** As the picker and the library spell it: `emu:<id>`. */
  core_id: string;
  emulator_id: string;
  name: string;
  port: boolean;
  /** The one game a port plays, or "". */
  plays: string;
  /** The system it would take this file as, or "". */
  system: string;
}

export interface RomProbe {
  /**
   * Set when the file is a Switch update or DLC rather than a game. The core
   * list is empty then, and the panel offers Install into the game it names.
   */
  game_content?: GameContentOwner;
  /**
   * For a Switch game: its updates and DLC sent with it, waiting in the same
   * folder, newest update first. Installed straight after the game is added.
   */
  content_waiting?: { path: string; name: string; label: string }[];
  /**
   * Set when the file is a ROM hack -- read from its bytes -- rather than a game.
   * The core list is empty then, and the panel offers Install, which asks which
   * game it goes on.
   */
  rom_patch?: { kind: string };
  extension: string;
  /** What cores were matched against — the content extension inside archives. */
  match_extension: string;
  /** What to call this file in a sentence: ".iso", or a phrase when it has no extension. */
  what: string;
  /**
   * Whether this file can be unpacked here: a `.zip`, or a Switch `.nsz`,
   * sitting in the transfer folder. False anywhere else, since that is the only
   * directory an archive's contents are written into.
   */
  can_unpack: boolean;
  /** What unpacking does: `"zip"` takes it apart, `"nsz"` makes an `.nsp`. */
  unpack_kind: "zip" | "nsz";
  /**
   * What is inside an archive nothing can run as it stands, by its header:
   * `"stfs"`, `"xex"`, or empty for an ordinary zip. When set, `matching_cores`
   * is deliberately empty — the alternative was offering the twenty-two cores
   * that claim `.zip` for a file none of them can read.
   */
  archived_content: string;
  /**
   * What restoring this would put back, per emulator, or null when the file is
   * not a DeckyEmu save backup.
   *
   * Recognised by the manifest inside it rather than by its name, since the name
   * is the user's to change the moment it lands in a downloads folder. When set,
   * the panel offers restoring **instead of** the core list: an archive of save
   * files is not a ROM, and "Run with" over it is a confident wrong answer.
   */
  save_backup: SaveBackupContents[] | null;
  /**
   * The game already added for this file, or null.
   *
   * `same_file` separates the two claims. True means a registered game runs
   * this exact path — certain. False means one runs a file with the same name
   * somewhere else, which is what sending the same ROM twice looks like: the
   * add flow files a ROM into the library folder, so the copy left in the
   * transfer folder has the same name and a different path. Likely, not
   * certain — two systems both have a `Frogger.zip`.
   *
   * Said, never enforced. Adding the same ROM twice is a reasonable thing to
   * want, so this changes what the panel says and not what it allows.
   */
  already_added: { app_id: string; name: string; same_file: boolean } | null;
  /**
   * The discs of the set this file belongs to, in order, or `[]`.
   *
   * Filenames, not paths — every disc is in the folder the picked file is in,
   * which is what a playlist can name. Empty for the ordinary single-file game.
   *
   * Detection is by filename and nothing else: the disc number is not inside
   * the file, and every tool that does this keys off the name. A set named in a
   * way the rules do not reach is missed rather than guessed at, and the panel
   * lets the discs be picked by hand instead.
   */
  disc_set: string[];
  /** What the playlist would be called, so the panel can name it before it exists. */
  disc_playlist: string;
  /**
   * Set when each disc sits in a folder of its own — how a Redump download
   * arrives, and a layout no playlist can name, since a playlist reaches only
   * the files beside it. Said rather than worked around: following one out of
   * its own directory is what filing deliberately refuses to do.
   */
  disc_folder_warning: string;
  /** A zip holding a disc's sheet and tracks: unpacked before it plays. */
  zipped_disc?: boolean;
  /**
   * Set when the file is one track of a disc with no `.cue` beside it.
   *
   * A CD with audio is ripped as several `.bin` files and one `.cue` saying
   * where each track starts. The `.bin` files are raw sectors and carry none of
   * that, so a rip whose sheet never arrived cannot be assembled — and nothing
   * about the file says so, which is why this is said here. Empty for a
   * single-track dump, which works and must stay silent.
   */
  track_warning: string;
  is_archive: boolean;
  provisional_title: string;
  matching_cores: Core[];
  all_cores: Core[];
  suggested_core_id: string;
  unsupported_extension: boolean;
  /**
   * Which of its systems each core would take this file as, by core id. "" for
   * a core covering one system, and for a file whose extension names none —
   * `.cue` is a medium rather than a system. This is what preselects the
   * system row, so the answer is a default on screen rather than a guess.
   */
  system_for_core: Record<string, string>;
  /**
   * Emulators not installed here that would run this file: a port only for the
   * game it plays, an emulator only for this file's system. Picked, the row
   * installs it on Add. Absent from an older backend.
   */
  uninstalled_emulators?: UninstalledEmulator[];
  /**
   * The system the file itself says it is -- its disc, its folder, the platform
   * it was sent as -- or empty when nothing does. The picker shows that
   * system's emulators and keeps the rest behind its switch.
   */
  file_systems?: string[];
  /** The platform picked on the upload page, or "". */
  system_hint?: string;
  /**
   * Set when the file is an Xbox disc image with no `default.xbe` at its root,
   * so there is nothing for the console to start. Said here because the console
   * says it so badly — "Please insert an Xbox disc" on a black screen reads as
   * a broken emulator long before it reads as a bad file. Absent for every
   * other kind of .iso; the backend only speaks when it is certain.
   */
  disc_warning?: string;
  dump_warning?: string;
  /**
   * Set when a `.zip` turns out to be a PS Vita release rather than a zipped
   * ROM. `.zip` belongs to everyone — every zipped SNES and NES ROM has it —
   * so this is decided by looking inside for `sce_sys/param.sfo`, and absent
   * for every archive that is not one.
   */
  vita_release?: {
    vita: boolean;
    title: string;
    title_id: string;
    /** Whether the release brought its NoNpDrm `work.bin` licence with it. */
    licence: boolean;
  };
  /**
   * Present only for a `.pkg`: the one thing the picker can be pointed at that
   * is not a game yet. RPCS3 has to unpack it first, and what boots afterwards
   * is `dev_hdd0/game/<TITLE_ID>/USRDIR/EBOOT.BIN` — so the add flow installs
   * it and carries on with that path, and neither the product code nor the word
   * EBOOT is ever shown.
   */
  ps3_package?: PackageState;
  /**
   * The same, for PlayStation 4. `.pkg` does not say which console it is for —
   * a PS3 package begins \x7fPKG and a PS4 one \x7fCNT, and nothing else about
   * the file distinguishes them. Only one of these two is ever set.
   */
  ps4_package?: PackageState;
  /**
   * And PS Vita, which shares the PS3's `\x7fPKG` magic and differs only in a
   * type field. Only one of the three is ever set.
   */
  vita_package?: PackageState;
}

export interface PackageState {
  /** Catalog id of the emulator this console's packages install into. */
  emulator_id: string;
  /** Its display name, for saying which one is missing. */
  emulator_name: string;
  /**
   * Whether that emulator is registered yet.
   *
   * Reported with the package rather than found out by pressing install,
   * because that is a question worth answering *before* spending anything: a
   * PS4 package is several gigabytes and its `.pkg` is deleted on the way. The
   * panel offers to install the emulator when this is false.
   */
  emulator_ready: boolean;
  /**
   * Whether the emulator needs firmware before anything it launches will run.
   *
   * A static fact about the catalog entry, shown only while offering to install
   * it — there it answers "is installing this enough to play the game", which
   * for RPCS3 and Vita3K is no. Once the emulator exists the panel's own
   * firmware row takes over, keyed on the chosen core.
   */
  needs_firmware: boolean;
  title_id: string;
  /** Already unpacked, so `title` and `eboot` are filled and it can be added. */
  installed: boolean;
  /** From the game's own param.sfo, e.g. "Braid". Empty until it is installed. */
  title: string;
  eboot: string;
  /**
   * Vita only: whether the zRIF that decrypts this package was found beside
   * it. Vita3K cannot install without one and cannot derive it, so the panel
   * says so before the button rather than after the failure.
   */
  licence?: boolean;
  /**
   * Vita only: key files sitting in the folder that hold a zRIF but that
   * nothing ties to this package. Empty unless there are at least two — one on
   * its own is taken as the answer. This is the difference between "send the
   * key" and "say which of these is the key", and telling somebody to send a
   * file they have already sent is the worse of the two failures.
   */
  licence_candidates?: string[];
  /** Vita only: the filename that would resolve the above, e.g. `PCSA00011.zrif`. */
  licence_name?: string;
  /**
   * PS3 only: where this content's `.rap` is — `"installed"`, `"waiting"` (sent
   * but not yet put in place), or `""` (not here at all). Reported rather than
   * enforced, because licence-free packages boot without one; what it buys is
   * that "Failed to decrypt content" is no longer the first anyone hears of it.
   */
  licence_state?: "installed" | "waiting" | "" | "unknown";
  /** PS3 only: what the package's DRM type says; null when it says nothing. */
  licence_needed?: boolean | null;
  /**
   * PS3 only: the package's full content id, e.g.
   * `UP4049-NPUB30133_00-BRAID00000000001`. Reported because it *is* the
   * answer — RPCS3 reads a licence only under `<content id>.rap`, so naming
   * the file is more use than saying one is missing.
   */
  content_id?: string;
}

/** A downloaded image: `data` is a data URI, ready for both <img> and Steam. */
export interface ArtImage {
  data: string;
  kind: "png" | "jpg";
}

export interface ResolvedGame {
  title: string;
  system: string;
  matched_name: string;
  match_kind: "exact" | "index" | "none";
  /**
   * Where the name came from, which is not always where the artwork came from.
   *
   * An exact libretro match wins outright — the filename is a known ROM name.
   * With no match at all the title used to be the filename tidied up, even when
   * SteamGridDB had identified the game well enough to fetch artwork for it;
   * now that identification names it too. Reported rather than silently applied
   * because SteamGridDB's search does sometimes answer with a different game in
   * the same series.
   */
  title_source: "libretro" | "steamgriddb" | "filename" | "port";
  /**
   * `icon` is not applied like the other four. Steam draws a shortcut's icon
   * from a file path, so it is written to disk and handed over separately --
   * see `gameIcon`.
   */
  art: Partial<Record<"capsule" | "header" | "hero" | "logo" | "icon", ArtImage>>;
  art_source: "libretro" | "steamgriddb" | "none";
  /** The SteamGridDB title the art came from, so a wrong match is spottable. */
  art_game_name: string;
  core_id: string;
  rom_path: string;
}

export type PreparedShortcut =
  | { ok: false; error: string }
  | {
      ok: true;
      title: string;
      exe: string;
      start_dir: string;
      launch_options: string;
      launcher_path: string;
      core_path: string;
      collection_name: string;
      warn_flatpak_sdcard: boolean;
      /**
       * Where the ROM ended up, which is not where it was picked from if
       * adding it filed it out of the transfer folder and into one named after
       * its system. Register this rather than the path you sent, or the
       * library records a file that is no longer there.
       */
      rom_path?: string;
    };

/**
 * Per-game launch overrides.
 *
 * An absent field means "follow the global setting", which matters: a game left
 * alone still picks up a later change in Settings, while one that was overridden
 * deliberately keeps what it was given.
 */
/** Something to say about a fix a game is about to launch with. */
export interface LaunchNotice {
  id: string;
  name: string;
  /**
   * `source_moved` is not about a fix at all: the emulator was installed from
   * somewhere the catalog has stopped naming, and only reinstalling moves it.
   * Said once ever, which is why the backend records having said it.
   */
  state: "retired" | "unavailable" | "source_moved";
  /** The same sentence the Emulators tab and the row show. */
  note: string;
}

export const launchNoticesForGame = callable<
  [appId: number],
  { notices: LaunchNotice[] }
>("launch_notices_for_game");

/** Record that the one-time source message has been said. */
export const sourceNoticeShown = callable<
  [emulatorId: string],
  { ok: boolean; error?: string }
>("source_notice_shown");


export interface GameOptions {
  hide_osd?: "keep" | "startup" | "all";
  fullscreen?: boolean;
  /** Appended to the command line, parsed like a shell would. */
  extra_args?: string;
  /**
   * This game's answer to its emulator's Deck fixes, as `{id: on}`.
   *
   * An id absent from here follows the emulator's own setting rather than being
   * off -- the cost of a fix lands per game, so a shortcut is allowed to differ,
   * but one that silently stopped tracking the default would never be found.
   */
  workarounds?: Record<string, boolean>;
}

export interface AddedGame {
  app_id: number;
  title: string;
  rom_path: string;
  core_id: string;
  core_path: string;
  /** libretro database name; empty for emulators with no libretro system. */
  system: string;
  /** Short system label, e.g. "SNES" or "Switch". Preferred for display. */
  platform: string;
  launcher_path: string;
  /**
   * The Steam collection this game was filed into, recorded when it was added.
   *
   * Needed on the way out: removing the shortcut leaves the collection holding
   * an app id that no longer exists, so it never reads as empty and the shelf
   * outlives the last game on it. Absent for games added before this was
   * recorded, and for anyone who turned collections off.
   */
  collection?: string;
  options?: GameOptions;
}

/**
 * Controller shortcut that opens RetroArch's menu.
 *
 * RetroArch takes a fixed enum here, not a free-form binding, so these are the
 * only combos that exist. Kept in sync with `MENU_COMBOS` in launchers.py, which
 * owns the mapping to RetroArch's own numbers. Applies to libretro cores only --
 * a standalone emulator's menu binding is that emulator's business.
 */
export type MenuCombo =
  | "off"
  | "start_select"
  | "l1_r1_start_select"
  | "l3_r3"
  | "l1_r1"
  | "l3_r"
  | "l2_r2"
  | "down_select"
  | "down_y_l_r"
  | "hold_start"
  | "hold_select";

export interface PluginSettings {
  art_source: "auto" | "libretro" | "sgdb";
  hide_osd: "keep" | "startup" | "all";
  menu_combo: MenuCombo;
  /** RetroArch's fast forward speed; see ra_overrides.FASTFORWARD_SPEEDS. */
  fastforward_speed: "2" | "3" | "4" | "6" | "unlimited";
  add_to_collection: boolean;
  collection_name: string;
  collection_per_platform: boolean;
  collection_template: string;
  platform_names: "short" | "full";
  emulator_fullscreen: boolean;
  /**
   * Keep the transfer address the same between sessions so it can be bookmarked.
   *
   * Off by default: it turns the link into a standing credential that works
   * whenever the server runs, rather than one that dies with the session.
   */
  transfer_remember: boolean;
  last_rom_dir: string;
  last_core_by_ext: Record<string, string>;
  sgdb_api_key_set: boolean;
  /** IGDB is signed in: our games get descriptions on the Game Info tab. */
  igdb_signed_in: boolean;
  /**
   * Show the dot on the Quick Access icon when a newer release exists.
   *
   * The dot is the only part of the update check that reaches somebody who did
   * not ask, so it is the only part with a switch. The row inside the panel and
   * the Updates tab are both places you went to look.
   */
  show_update_dot: boolean;
  /** The switch button's one-time dot was pressed away. */
  standalone_offer_answered?: boolean;
  /**
   * One tab per system in the added-games list, instead of one scrolling list
   * of headed groups.
   *
   * Off by default. Tabs cost the overview — you see one system at a time —
   * and only pay for themselves once a tab is full, which depends on a library
   * this plugin cannot guess at.
   */
  added_games_tabs: boolean;
  /**
   * The one hidden shortcut that opens an emulator's own window, or 0.
   *
   * Not in the library: it is not a game, it is repointed rather than added to,
   * and only the frontend can create or remove a Steam shortcut. Declared here
   * because a reset has to take it away -- the backend deletes the record and
   * the script, and without this the shortcut is left behind pointing at
   * nothing.
   */
  setup_app_id: number;
}

/**
 * Libretro cores only, in the order a reader expects.
 *
 * `list_cores` deliberately returns registered standalone emulators alongside
 * real cores -- everything downstream treats them alike -- but a list headed
 * "installed cores" is not that place. Sorted by the name actually shown, since
 * the backend sorts by `display_name`, which carries a system prefix the reader
 * never sees ("Arcade (FinalBurn Neo)" sorting under A).
 */
export function realCores(cores: Core[]): Core[] {
  return cores
    .filter((core) => core.source !== "emulator")
    .sort((a, b) => a.short_name.localeCompare(b.short_name, undefined, { sensitivity: "base" }));
}

export const probeRom = callable<[romPath: string], RomProbe>("probe_rom");

/**
 * Put a disc into a game and repoint its shortcut, in one press.
 *
 * The transfer dialog's version of `addDiscToGame`: there the press means "put
 * this disc in that game", and the repointing is bookkeeping nobody needs to be
 * shown. Whether the shortcut moves to the playlist is decided by the core, the
 * same way the panel decides it.
 */
export const joinDiscToGame = callable<
  [appId: number, discPath: string],
  { ok: boolean; error?: string; title?: string; exe?: string; launcher_changed?: boolean }
>("join_disc_to_game");

/**
 * The discs beside a file that look like one game with it, before adding it.
 *
 * `probe_rom` carries the same answer, but it also reads the file, picks cores
 * and looks up artwork — too much for a list that only needs to know whether to
 * ask a question. Fewer than two discs comes back empty, so a caller can treat
 * "no set" and "one disc" alike and say nothing.
 */
export const discSetFor = callable<
  [romPath: string],
  { discs: string[]; playlist: string }
>("disc_set_for");

/**
 * Whether a hand-picked file can join a set being built.
 *
 * Refuses a disc in another folder — a playlist names files beside itself — so
 * the panel can say why rather than writing something that will not load.
 */
export const discCandidate = callable<
  [romPath: string, folder: string],
  { ok: boolean; name: string; error: string }
>("disc_candidate");

/**
 * Write the `.m3u` for a set and return the path to add in the disc's place.
 *
 * Called when Add is pressed, never at pick time: backing out of the flow has
 * to leave the folder as it was, and everything before this point is worked out
 * from a disc, which is the file carrying the evidence. `.m3u` is claimed by
 * one system in the whole catalog, so a playlist would match almost no cores.
 */
export const makeDiscPlaylist = callable<
  [romPath: string, discs: string[]],
  { ok: boolean; path: string; error: string }
>("make_disc_playlist");
/**
 * `title` overrides the name taken from the filename, for files that are not
 * named after the game. Every PS3 game installed from a package boots
 * `USRDIR/EBOOT.BIN`, so without it they would all search SteamGridDB for
 * "EBOOT"; the PARAM.SFO says "Braid".
 */
/**
 * `system` puts one of a multi-system core's databases at the front of the
 * artwork search, so the cover matches the shelf the game is going on. Without
 * it a Mega Drive ROM came back with the Game Gear cover of a same-named game.
 */
export const resolveGame = callable<
  [romPath: string, coreId: string, title?: string, system?: string],
  ResolvedGame
>("resolve_game");
/** `resolveGame` with only the capsule returned; `art_key` fetches the rest. */
export const resolveGameStashed = callable<
  [romPath: string, coreId: string, title?: string, system?: string],
  ResolvedGame & { art_key: string }
>("resolve_game_stashed");
/** The artwork kept under `key`, removed as it is read. */
export const takeStashedArt = callable<[key: string], ResolvedGame["art"]>("take_stashed_art");
export const clearStashedArt = callable<[], { ok: boolean }>("clear_stashed_art");
export interface LibretroArtCandidate {
  name: string;
  system: string;
  score: number;
  url: string;
}

export interface SgdbArtCandidate {
  id: number;
  name: string;
  year: number;
  score: number;
}

export interface ArtCandidates {
  query: string;
  libretro: LibretroArtCandidate[];
  steamgriddb: SgdbArtCandidate[];
  sgdb_available: boolean;
}

export type AppliedArt =
  | { ok: false; error: string }
  | {
      ok: true;
      art: ResolvedGame["art"];
      art_source: "libretro" | "steamgriddb";
      art_game_name: string;
      /**
       * What the game should be called, if the caller has nothing better. The
       * picked name through the same tidier a filename goes through — a
       * libretro thumbnail is named like one, and "Super Mario World (USA)" is
       * the right artwork with the wrong shortcut name.
       */
      suggested_title: string;
    };

export const listArtCandidates = callable<
  [romPath: string, coreId: string, query: string],
  ArtCandidates
>("list_art_candidates");
/**
 * `pickedName` is the label on the row that was pressed. The SteamGridDB branch
 * asks its API for the name too, and that call answers nothing on any failure --
 * which produced artwork with no name, and a rename that did half of itself.
 */
export const applyArtCandidate = callable<
  [source: string, ref: string, system: string, pickedName: string],
  AppliedArt
>("apply_art_candidate");

/**
 * `system` is the database resolveGame settled on. It only matters for a core
 * covering more than one — Dolphin declares GameCube and Wii — where the first
 * one would otherwise decide the collection and file every Wii game as GameCube.
 */
/**
 * `titleId` is for emulators that start an installed title rather than a file
 * — Vita3K, whose launcher takes `-r PCSA00011`. Ignored by every other, and
 * empty for every game picked as a file.
 */
/**
 * `launchName` separates what the game *is* from what gets run: a bare filename
 * in the same folder, used only for a multi-disc set whose emulator cannot read
 * a playlist. `romPath` stays the playlist — that is what is filed, recorded and
 * deleted — while the shortcut starts the disc named here.
 */
export const prepareShortcut = callable<
  [title: string, coreId: string, romPath: string, system: string, titleId?: string,
   launchName?: string],
  PreparedShortcut
>("prepare_shortcut");
/**
 * `rememberCore` is what makes the next ROM of the same kind suggest this core.
 * Pass false for a PS3 game: what boots is EBOOT.BIN, and remembering it would
 * file `.bin` under RPCS3 and suggest a PS3 emulator for the next PS1 disc.
 *
 * `collection` is the shelf the game was actually filed onto — "" when filing
 * was not attempted or did not take. Omit it only if you have not tried yet;
 * the backend then records where the game *belongs*, which is a guess. Go
 * through `addPreparedGame` rather than calling this directly.
 */
/**
 * The icon to give a game, as a path on disk.
 *
 * Pass the `icon` slot's data URI to use the artwork found for this game; pass
 * nothing for the generic one that ships with the plugin. Steam stores the
 * path rather than the image, so whatever comes back has to stay where it is.
 */
/** A game still wearing the shipped icon, or none at all. */
export interface GameWithoutIcon {
  app_id: number;
  title: string;
}
/**
 * Which games have no icon of their own.
 *
 * Told apart by whether a file exists under the game's app id, so a game that
 * fell back to the shipped picture counts as one without.
 */
export const gamesWithoutIcon = callable<[], GameWithoutIcon[]>("games_without_icon");
/**
 * Look one game up on SteamGridDB and give it the icon found there.
 *
 * `found: false` is an ordinary answer, not a failure: plenty of games have no
 * icon published, and a run over a whole library would otherwise report those
 * as errors.
 */
export const fetchGameIcon = callable<
  [appId: number],
  { ok: boolean; found?: boolean; path?: string; error?: string }
>("fetch_game_icon");

export const gameIcon = callable<
  [appId: number, data: string], { path: string }
>("game_icon");
export const registerGame = callable<
  [
    appId: number,
    title: string,
    romPath: string,
    coreId: string,
    launcherPath: string,
    system: string,
    rememberCore?: boolean,
    collection?: string,
  ],
  AddedGame
>("register_game");
export type UpdatedGame =
  | { ok: false; error: string }
  | {
      ok: true;
      title: string;
      rom_path: string;
      rom_changed: boolean;
      exe: string;
      start_dir: string;
      launcher_changed: boolean;
      collection: string;
      /** Where it was filed before, so the caller can move it out. */
      previous_collection: string;
      platform: string;
    };

/** `romPath` empty keeps the current ROM; `options` replaces the overrides. */
/**
 * `system` refiles a game onto another of its core's systems. Empty means the
 * edit says nothing about it and the stored answer stands — renaming a Wii game
 * must not move it to GameCube. It is the only way to correct a game filed
 * under the wrong system without deleting and re-adding it.
 */
export const updateGame = callable<
  [
    appId: number,
    title: string,
    coreId: string,
    romPath: string,
    options: GameOptions,
    system?: string,
  ],
  UpdatedGame
>("update_game");

/** One ROM hack on a game's list. `file` is our copy of it, and its id. */
export interface RomPatch {
  file: string;
  name: string;
  /** "ips", "bps" or "ups". */
  kind: string;
  on: boolean;
}
export type RomPatches =
  | { ok: false; error: string }
  | {
      ok: true;
      patches: RomPatch[];
      warning: string;
      /** Where "Install a patch" opens: the transfer folder a patch arrives in. */
      start_in: string;
    };
/**
 * A game's hacks, in the order RetroArch applies them.
 *
 * `warning` is about the ROM rather than the patches, so the list can say
 * RetroArch may not manage this one before anything is added.
 */
export const romPatches = callable<[appId: number], RomPatches>("rom_patches");

/**
 * Changing the list. Each writes the switched-on patches beside the ROM at
 * once, so what is on screen and what RetroArch will read cannot drift.
 */
export type PatchResult =
  | { ok: false; error: string; patches?: RomPatch[] }
  | { ok: true; name: string; applied: number; patches: RomPatch[] };
export const addRomPatch = callable<
  [appId: number, patchPath: string], PatchResult
>("add_rom_patch");
export const removeRomPatch = callable<
  [appId: number, stored: string], PatchResult
>("remove_rom_patch");
export const switchRomPatch = callable<
  [appId: number, stored: string, on: boolean], PatchResult
>("switch_rom_patch");
/** After the ROM changes: the files are named after it. */
export const syncRomPatches = callable<
  [appId: number], PatchResult
>("sync_rom_patches");

/** A game a patch could be installed on. */
export interface PatchTarget {
  app_id: number;
  title: string;
  platform: string;
  /** Its title is named in the patch's filename, so it is listed first. */
  likely: boolean;
  /** What RetroArch may not manage for this game, or "". */
  warning: string;
}
/**
 * The RetroArch games a patch could go on, the likely ones first. A patch does
 * not say which game it is for, so Install asks.
 */
export const patchTargets = callable<
  [patchPath: string],
  { ok: true; games: PatchTarget[] } | { ok: false; error: string }
>("patch_targets");

/** One update or DLC kept for a Switch game. `file` is its name in our folder, and its id. */
export interface GameContentRow {
  file: string;
  /** "Update v2.0.2", "Update" or "DLC". */
  label: string;
  kind: "update" | "dlc";
  size: number;
  /** False for an update older than another kept one: Ryujinx runs only the newest. */
  used: boolean;
}
export type GameContent =
  | { ok: false; error: string }
  | {
      ok: true;
      /** Whether this game's emulator takes updates and DLC at all. Ryujinx only. */
      supported: boolean;
      /** Why a game whose emulator does still cannot take one, or "". */
      problem: string;
      rows: GameContentRow[];
      /** Where "Install an update or DLC" opens: the transfer folder. */
      start_in: string;
    };
export const gameContent = callable<[appId: number], GameContent>("game_content");

/** Each change rewrites Ryujinx's list for the game at once. */
export type GameContentResult =
  | { ok: false; error: string; rows?: GameContentRow[] }
  | { ok: true; name: string; rows: GameContentRow[] };
export const installGameContent = callable<
  [appId: number, path: string], GameContentResult
>("install_game_content");
export const removeGameContent = callable<
  [appId: number, file: string], GameContentResult
>("remove_game_content");
/**
 * What a collection name made by this plugin looks like, for recognising the
 * ones it left behind empty. See `collection_shape` and `ownedCollectionMatcher`.
 */
/** The pieces a collection name is built from, as the settings have them. */
export interface CollectionShape {
  base: string;
  per_platform: boolean;
  template: string;
  /**
   * Collections this plugin has actually filed a game into, whatever the
   * settings said at the time. The fields above can only describe shelves the
   * *current* naming would produce, so they lose every one made under a naming
   * since changed; these are the ones it knows it made.
   */
  known?: string[];
}
export const collectionShape = callable<[], CollectionShape>("collection_shape");
/** One offered naming format, and the name it would actually produce. */
export interface CollectionTemplate {
  template: string;
  /**
   * Rendered by the backend, using the same function that names a real
   * collection — so a preview cannot promise a format the filing does not use.
   * Holds a real newline where the format asks for one.
   */
  preview: string;
}
export const collectionTemplates = callable<[], { templates: CollectionTemplate[] }>(
  "collection_templates",
);
/**
 * Stop claiming collections, because they have been deleted. Keeps the record
 * from growing forever and from coming to claim a shelf somebody later makes by
 * hand under a name this plugin once used.
 */
export const forgetCollections = callable<
  [names: string[]],
  { ok: boolean; forgotten: string[] }
>("forget_collections");
export const unregisterGame = callable<[appId: number], AddedGame | null>("unregister_game");
export const listAdded = callable<[], AddedGame[]>("list_added");

/** A game already added, and the Steam Input layout its emulator depends on. */
export interface GameLayout {
  app_id: number;
  layout: string;
}

/**
 * Games added before their emulator asked for a layout.
 *
 * Vita3K is why this exists: the Deck powers its gyro down unless the running
 * game's layout binds it, so motion in every Vita game added earlier is dead
 * until something re-pins them. Adding a game does it for new ones; this is the
 * repair for the rest, and it runs at startup so nobody is asked to do it.
 */
export const gamesNeedingLayout = callable<[], GameLayout[]>("games_needing_layout");

/**
 * Everything the backend forgot, so the caller can undo the Steam side.
 *
 * Reported rather than acted on because the backend cannot touch Steam, and it
 * has to be reported *before* the records are deleted -- afterwards nothing
 * remembers which apps or collections were involved.
 */
export interface ClearedLibrary {
  ok: boolean;
  games: Array<{ app_id: number; title: string; collection: string }>;
  collections: string[];
  /** Shortcuts running a launcher of ours that no game claimed; removed too. */
  unclaimed?: number[];
  launchers_deleted: number;
  /** Bytes recovered by deleting the games themselves, ROMs and installs alike. */
  freed: number;
}

/**
 * Emits `clear_library_progress` (text, percent 0-100) while it runs.
 *
 * The percentages cover the backend's own work only, and it is not all of the
 * work: the caller still has to empty the collections and remove the shortcuts
 * afterwards. See `LibraryPanel`, which folds this into a scale that includes
 * those.
 */
export const clearLibrary = callable<[], ClearedLibrary>("clear_library");

/**
 * What was already running when this game's launcher refused to start.
 *
 * The launch gate lives in the generated launcher script, because that is the
 * last place that can decide not to start a game: Steam will not warn before
 * launching one of these over another -- its check is gated on an `app_type` a
 * non-Steam shortcut does not carry -- and neither of the two Steam calls that
 * look like they would stop a launch actually does. `launchers.py` has the
 * measurements.
 *
 * So the script decides and this reports the decision. Asking rather than
 * predicting is the point: the dialog appears for a launch that really was
 * stopped, so it can never be shown over a game that started anyway.
 *
 * `others` is the space-separated app ids the script saw. Consumed by reading.
 */
export interface LaunchBounce {
  bounced: boolean;
  others: string;
  /** On a desktop: stopped because Steam is outside Game Mode. */
  game_mode?: boolean;
}

export const launchBounced = callable<[appId: number], LaunchBounce>("launch_bounced");

/** Let one launch past the gate, after the user has said to. */
export const approveLaunch = callable<[appId: number], { ok: boolean }>("approve_launch");

/**
 * Did this game's launcher stop because a piece of the game is gone?
 *
 * `"rom"` when the file is not there — an SD card that did not mount is the
 * ordinary cause — `"emulator"` when the emulator or core is not, which is what
 * uninstalling it outside this plugin looks like. `""` when nothing was stopped.
 *
 * Asked rather than predicted, exactly like `launchBounced`: the script is what
 * knows what is on the disk, and a dialog built from this side's own guess could
 * appear over a game that started perfectly well.
 */
/** Our games on a desktop Steam left on its Steam Input default, to turn on. */
export const steamInputWanted = callable<[], { app_ids: number[] }>("steam_input_wanted");

export const launchMissing = callable<
  [appId: number],
  {
    missing: "" | "rom" | "emulator" | "driver" | "firmware" | "steaminput";
    name: string;
    what?: string;
  }
>("launch_missing");

/**
 * How a game's emulator ended, and if it failed at once, why.
 *
 * `ended` is false until the launcher has written its note; `wait` gives it
 * that long. The sentences and the log tail come from `launchdiag`.
 */
export interface LaunchEnded {
  ended: boolean;
  failed?: boolean;
  /** "start": within half a minute of starting, the only kind reported. */
  kind?: "start";
  /** "driver" when updating flatpak's NVIDIA driver copy is the fix. */
  action?: "" | "driver";
  driver?: string;
  status?: number;
  seconds?: number;
  cause?: string;
  fix?: string;
  log?: string;
  log_path?: string;
}
export const launchEnded = callable<[appId: number, wait: number], LaunchEnded>(
  "launch_ended",
);
