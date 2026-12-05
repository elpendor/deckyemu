import { callable } from "../host";
import { type ArtImage, type PluginSettings } from "./games";
import { type BlockedState } from "./emulators";

/**
 * Everything after a game is added: settings, updates, collections, the
 * library audit, and the file transfer server.
 */

/** What the backend half is. Compare with FRONTEND_BUILD to spot a stale bundle. */
export interface PluginVersion {
  version: string;
  /** Commit CI built from, or "dev" for a local build. */
  build: string;
  built_at: string;
  /**
   * What changed in this build, as markdown. Written into the stamp by CI, so it
   * needs no network and no token. Empty for a local build.
   */
  notes: string;
}

export const pluginVersion = callable<[], PluginVersion>("plugin_version");

/**
 * Put a frontend failure in the plugin log, where the diagnostic report can
 * carry it. Go through `logError` rather than calling this: it writes to the
 * console too, and it cannot throw.
 */
export const logFrontendError = callable<
  [where: string, message: string, detail: string],
  { ok: boolean }
>("log_frontend_error");

/** A release the plugin could install, as found on GitHub. */
export interface ReleaseInfo {
  version: string;
  tag: string;
  notes: string;
  asset_url: string;
  asset_name: string;
  /** From the release body, for stage_update to verify the download. "" if
   * absent. */
  sha256: string;
  prerelease: boolean;
  published_at: string;
}

export interface UpdateCheck {
  available: boolean;
  current: string;
  /**
   * Whether the request succeeded — not whether it found anything. A repository
   * with nothing published is a successful check that found nothing, and
   * conflating the two reported GitHub as unreachable when it had answered.
   */
  checked: boolean;
  /** Why it failed, when it did. Empty on success. */
  error: string;
  /** How many installable releases exist. */
  count: number;
  latest?: ReleaseInfo;
}

/** Only looks; `stageUpdate` installs. */
export const checkForUpdate = callable<[force: boolean], UpdateCheck>("check_for_update");

/**
 * Download the newest release, install it beside this one, and restart into it.
 *
 * The service checks the digest, unpacks and checks the release in a staging
 * folder, and switches only once it is whole. The reply comes back before the
 * restart; the panel is then replaced by the new version's, in place.
 */
export const stageUpdate = callable<
  [],
  { ok: boolean; error?: string; version?: string; sha256?: string; url?: string; restarting?: boolean }
>("stage_update");

/** The other build of DeckyEmu, the service or the plugin, to switch to. */
export interface SwitchOffer {
  available: boolean;
  to?: "service" | "plugin";
  /** False when switching downloads and installs it first. */
  installed?: boolean;
  version?: string;
}

export interface SwitchResult {
  ok: boolean;
  error?: string;
  version?: string;
}

export const switchOffer = callable<[], SwitchOffer>("switch_offer");
export const switchBuild = callable<[], SwitchResult>("switch_build");
/** From the panel of a build that stays off: use it instead of the other. */
export const takeOver = callable<[], SwitchResult & { blocked?: BlockedState }>("take_over");

export const getSettings = callable<[], PluginSettings>("get_settings");
export const setSettings = callable<[patch: Record<string, unknown>], PluginSettings>(
  "set_settings",
);
export interface CollectionMigrationPlan {
  moves: Array<{ app_id: number; title: string; from: string; to: string }>;
}

export const planCollectionMigration = callable<
  [previous: Partial<PluginSettings> | null],
  CollectionMigrationPlan
>("plan_collection_migration");
export const collectionTargets = callable<
  [],
  { targets: Record<string, string>; titles: Record<string, string> }
>("collection_targets");
export const recordCollections = callable<
  [assignments: Record<string, string>],
  { ok: boolean; recorded: number }
>("record_collections");
export interface AuditRecord {
  app_id: number;
  title: string;
  rom_path: string;
  launcher_path: string;
}

export interface AuditReport {
  registry: AuditRecord[];
  broken: Array<AuditRecord & { reasons: string[] }>;
  strays: string[];
  /**
   * ROMs filed under a system that no game points at. Removing a game offers
   * to delete its ROM and defaults to keeping it, so they accumulate — and a
   * shortcut deleted in Steam itself never reaches that dialog at all.
   */
  unused_roms: Array<{ path: string; name: string; system: string; bytes: number }>;
  /** What removed games left: updates and DLC, ROM hacks, icons. */
  leftovers?: Array<{ path: string; kind: string; bytes: number; name?: string }>;
  /**
   * Shortcuts of ours that the registry does not account for.
   *
   * Read from Steam's own shortcuts.vdf rather than from anything the plugin
   * keeps, which is the point: a reset deletes the registry and the launcher
   * scripts, and Steam's shortcuts outlive both. Every other check here starts
   * from a registry entry, so that pair was invisible.
   *
   * `dead` — the launcher is gone, so it cannot start anything.
   * `duplicate` — a registered game already runs this same launcher.
   * `orphan` — the launcher works, but nothing claims it.
   */
  unknown_shortcuts: Array<{
    app_id: number;
    title: string;
    exe: string;
    launcher: string;
    launcher_exists: boolean;
    kind: "dead" | "duplicate" | "orphan" | "moved";
    /** For `moved`: the game's record, which names another device's id. */
    entry_id?: string;
  }>;
  /**
   * Entries whose appid belongs to a shortcut that runs something else.
   *
   * The other direction of `unknown_shortcuts`. Steam reuses the appids of
   * deleted shortcuts, so an entry can come to name an id that is now another
   * game — and then editing this game rewrites that one, and removing it
   * deletes it. `shortcutExists` cannot see this: from the frontend a
   * shortcut's executable is not readable at all, so an app existing under that
   * id looks like agreement.
   */
  mispointed: Array<{
    app_id: number;
    title: string;
    launcher_path: string;
    /** What the shortcut actually runs. */
    runs: string;
    /** And what Steam calls it, which is the game that would have been rewritten. */
    runs_title: string;
  }>;
  previous_installs: Array<{
    name: string;
    path: string;
    games: Array<{
      app_id: number;
      title: string;
      rom_path: string;
      core_id: string;
      rom_exists: boolean;
    }>;
  }>;
}

export const auditLibrary = callable<[], AuditReport>("audit_library");
export const deleteLeftovers = callable<
  [paths: string[]],
  { ok: boolean; deleted: number; bytes: number }
>("delete_leftovers");

/**
 * The appid of a Steam shortcut already running this launcher, or 0.
 *
 * Read from Steam's shortcuts.vdf, which is the only place an appid and the
 * executable it runs are written down together — `appStore` can confirm an
 * appid exists but not say what it launches.
 */
export const shortcutForLauncher = callable<[exe: string], { app_id: number }>(
  "shortcut_for_launcher",
);

/**
 * How many of our Steam shortcuts the registry cannot account for.
 *
 * Cheaper than the full audit, because the panel asks on every open. See
 * `shortcut_health` — the point is that this class of problem is invisible
 * unless something goes looking for it.
 */
export const shortcutHealth = callable<
  [],
  {
    unknown: number;
    dead: number;
    duplicate: number;
    orphan: number;
    moved?: number;
    no_rom?: number;
    firmware?: import("../shortcutNudge").MissingFirmware[];
  }
>("shortcut_health");

export interface ReceivedFile {
  name: string;
  path: string;
  size: number;
  at: number;
  /** For a Switch update or DLC: the added game it installs into, if any. */
  game_content?: import("./games").GameContentOwner | null;
  /** A Vita licence key, which is used when its package is unpacked. */
  licence_key?: boolean;
  /** For a game: the names of the files beside it that go in with it. */
  brings?: string[];
  /** The disc set this is one disc of: its key, its name, and which disc. */
  disc_set?: string;
  disc_title?: string;
  disc_number?: number;
  /**
   * The playlist in the same folder that names this file — so it is a track of
   * a disc, or a disc of a set, and not a game in its own right. Empty for
   * everything else, including a track whose sheet has not arrived yet: that
   * one is on its own and the reader has to be able to see it.
   */
  part_of?: string;
  /**
   * The added game this disc would join, when it is a disc of one.
   *
   * Worked out from the library rather than from the folder: the discs this one
   * belongs to were filed into `roms/<system>` when the game was added, so
   * nothing beside the file can say so. Absent when two added games match,
   * which is not a guess worth making.
   */
  disc_for?: { app_id: number; title: string; disc: number };
  /** The platform picked on the upload page ("SNES"), or "". */
  platform?: string;
}

/** A file still arriving. `total` is the size its sender declared. */
export interface UploadInFlight {
  /** What cancelUpload is addressed by; two devices can send the same name. */
  id: number;
  name: string;
  received: number;
  total: number;
  /** Already asked to stop, but the handler has not let go yet. */
  cancelled: boolean;
}

/**
 * A half-sent file nobody is sending: cancelled, or interrupted and not yet
 * picked up again. Kept so sending it again carries on; deletable from the list.
 */
export interface StoppedTransfer {
  /** The file's own name, as the sender picked it. */
  name: string;
  /** The half-file's name in the transfer folder, which is what deleting it takes. */
  partial: string;
  received: number;
  /** The whole file's size, or 0 when the sender gave no fingerprint to read it from. */
  total: number;
  /** Cancelled on the Deck, as opposed to merely interrupted. */
  cancelled: boolean;
}

export interface FileServerStatus {
  /** Half-sent files nobody is sending. See `StoppedTransfer`. */
  stopped?: StoppedTransfer[];
  running: boolean;
  /** Contains the access token, so treat it as a secret while running. */
  url: string;
  /** Tokenless address for the code form — short enough to type on a keyboard. */
  short_url: string;
  /** Six digits that redirect to `url`. Empty when not running. */
  pin: string;
  /** True once too many wrong codes were tried; a restart mints a new one. */
  pin_locked: boolean;
  /**
   * Whether this server is an inbox, rather than one that only hands something
   * out. Not the same as `uploading` below: an idle transfer session accepts
   * files without any being in flight, and an errand that needs the inbox shut
   * — a report, a backup, the cloud form — has to be able to tell those apart.
   */
  accepts_uploads: boolean;
  /** Uploads in flight. Stopping now would cut them off. */
  uploading: number;
  /**
   * Downloads in flight — a report or a save backup being read off the Deck.
   *
   * The other direction of `uploading`, and it counts for the same reason: a
   * 75MB backup over wifi takes real time, so closing a dialog must not stop the
   * server on top of it.
   */
  downloading: number;
  /**
   * Half-received files with nobody sending them at this instant.
   *
   * A transfer that lost its connection is waiting for the sender to reconnect
   * and carry on, so stopping the server ends it just as surely as stopping one
   * mid-flight — which is why this counts alongside `uploading` wherever the
   * question is "would closing this cut something off".
   */
  paused: number;
  /** Those same uploads with their progress, oldest first. */
  uploads: UploadInFlight[];
  port: number;
  target_dir: string;
  received: ReceivedFile[];
  idle_seconds: number;
  idle_timeout: number;
  suggested_dir?: string;
  /** PS3 licences that went into RPCS3 as they arrived, in the last while. */
  licences_taken?: { id: number; game: string; note: string }[];
  /**
   * Where a diagnostic report is waiting to be read, or "" when none is. Also
   * carries the token, so the same caution applies as to `url`.
   */
  report_url?: string;
  /**
   * Where a save backup is waiting to be read, or "" when none is. Same caution
   * as `url` and `report_url`: it carries the token.
   */
  download_url?: string;
  /** What that file is called. Carries the date the backup was taken. */
  download_name?: string;
  download_bytes?: number;
}

/** One emulator's saves, as a backup would carry them. */
export interface SaveSource {
  id: string;
  name: string;
  /**
   * True when this emulator declares no save directory, so what would be backed
   * up is everything it keeps — configuration and all.
   *
   * Worth showing rather than hiding: it is the difference between a few
   * megabytes of memory cards and the emulator's whole directory, and it is why
   * `bytes` on one row can dwarf every other.
   */
  whole: boolean;
  paths: string[];
  /**
   * Save folders that are symlinks, which nothing backs up: neither the archive
   * nor the copy to a storage follows one. Both agree, which is why it never
   * looked broken — the count and the copy show the same thing, and both show
   * nothing. Named so the row cannot read as "this is everything" when it is
   * not.
   */
  links?: { at: string; target: string }[];
  files: number;
  bytes: number;
}

export const fileServerStatus = callable<[], FileServerStatus>("file_server_status");
/** An empty `targetDir` means the default folder, resolved by the backend. */
export const startFileServer = callable<
  [targetDir: string],
  { ok: boolean; error?: string } & Partial<FileServerStatus>
>("start_file_server");
/**
 * Gather a diagnostic report and put it where another device can read it.
 *
 * Starts the transfer server if it is not already running, because it is the
 * same problem in the other direction: getting something between a Deck in Game
 * Mode and a device with a keyboard. Scan `report_url`, or type `short_url` and
 * the code and follow the link on the page.
 *
 * Keys, tokens and the user's game names are struck out of the report — see
 * py_modules/diagnostics.py, where that is the whole point of the module rather
 * than a courtesy.
 */
export const startReport = callable<
  [],
  { ok: boolean; error?: string } & Partial<FileServerStatus>
>("start_report");
/**
 * Done with the report: withdraw it, and stop the server if it was only there
 * for that. Left running when an upload is in flight, so closing this dialog
 * cannot cut off an unrelated transfer.
 */
export const endReport = callable<
  [],
  { ok: boolean } & Partial<FileServerStatus>
>("end_report");
/**
 * Put the cloud storage setup form where a device with a keyboard can reach it.
 *
 * Same server, same QR code and same six digits as a transfer and a report, and
 * on another device for the same reason: setting storage up means typing a URL,
 * a username and a password, which is exactly what the Deck's on-screen
 * keyboard is worst at.
 *
 * Only the storage that needs no browser login is offered — WebDAV, SFTP,
 * S3. The OAuth providers answer to `localhost`, which from a phone is the
 * phone, so they take the Deck's own browser instead.
 */
export const startCloudSetup = callable<
  [],
  { ok: boolean; error?: string } & Partial<FileServerStatus>
>("start_cloud_setup");
/**
 * Whether saves have somewhere to go, and where.
 *
 * The remote's name only. rclone holds the password and the token and nothing
 * on this side ever reads them back, so there is no credential to leak here.
 */
export interface CloudRemote {
  /** The name it was set up under. A label, not a service. */
  name: string;
  /** The rclone backend: "dropbox", "webdav", "sftp"… */
  kind: string;
  /** That backend in words, for a person to read. */
  label: string;
  /** Who it says you are, or "" for a service that will not say. */
  account?: string;
  /** Its sign-in has expired or been revoked: copies fail until renewed. */
  signin_lost?: boolean;
}

export interface CloudState {
  ok: boolean;
  /** Whether rclone is here yet. */
  tool: boolean;
  /** Which storage saves go to, or "" when none is chosen. */
  remote: string;
  kind: string;
  label: string;
  /**
   * Who the remote is signed in as, when the service will say. Most will not —
   * Dropbox answers "doesn't support UserInfo" — so empty is ordinary and the
   * panel names the service instead of claiming to know the account.
   */
  account: string;
  /** Live figures, so their presence is itself proof the sign-in still works. */
  space: { total?: number; used?: number; free?: number };
  /** Whether a game ending copies that emulator's saves up on its own. */
  after_play: boolean;
  /** Whether a game starting looks for saves this Deck does not have. */
  before_play: boolean;
  /** When saves last went up, unix seconds. 0 when they never have. */
  last_sync: number;
  /**
   * Which copy is running: "after-play", "launch", "backup", "restore", or ""
   * when nothing is. The first two start on their own, so this is the only way
   * a screen can know saves are moving without having started them.
   */
  copying: string;
  /** The storage in use needs signing in again. */
  signin_lost?: boolean;
  /** A sign-in open in the Deck's browser, by service ("Dropbox"), or "". */
  signing_in?: string;
  remotes: CloudRemote[];
}

/**
 * Where saves go, and which storages are signed in.
 *
 * `details` asks the storage who you are and how much room is left, which is
 * two network round trips and only the setup dialog shows either. Everything
 * else passes false and is answered from local files.
 */
export const cloudStatus = callable<[details?: boolean], CloudState>("cloud_status");
/**
 * Sign in to a storage in the Deck's own browser: answers with the address to
 * open, and later with a `cloud_login_done` event (ok, error, label, again).
 * A name renews that storage's sign-in instead of adding one.
 */
export const cloudSignInHere = callable<
  [kind: string, name?: string],
  { ok: boolean; error?: string; url?: string }
>("cloud_sign_in_here");
/** Abandon a sign-in started on the Deck. */
export const cloudSignInCancel = callable<[], { ok: boolean }>("cloud_sign_in_cancel");
/**
 * Choose which configured storage saves go to. Empty name clears the choice.
 *
 * On the Deck rather than the web page: signing in needs a browser, but picking
 * between storages already set up needs neither a browser nor a keyboard.
 */
export const chooseCloudRemote = callable<[name: string], CloudState & { error?: string }>(
  "choose_cloud_remote",
);
/** Remove one storage and its credentials. */
export const forgetCloudRemote = callable<[name: string], CloudState & { error?: string }>(
  "forget_cloud_remote",
);
/**
 * Done: take the form down, and stop the server if it was only there for that.
 */
export const endCloudSetup = callable<
  [],
  { ok: boolean } & Partial<FileServerStatus>
>("end_cloud_setup");
/**
 * What a save backup would carry, per emulator, measured on the device.
 *
 * Asked before anything is built: the sizes are the whole of the decision, since
 * an emulator that declares its save directory contributes kilobytes and one
 * that does not contributes everything it keeps.
 */
export const saveBackupSources = callable<
  [],
  { ok: boolean; sources: SaveSource[] }
>("save_backup_sources");
/**
 * Build a backup of the listed emulators' saves and offer it for download.
 *
 * `ids` empty means every emulator with something to back up. Starts the
 * transfer server if it is not running, exactly as the report does, and for the
 * same reason.
 */
export const startSaveBackup = callable<
  [ids: string[] | null],
  { ok: boolean; error?: string; backup?: { files: number; bytes: number; emulators: string[] } } &
    Partial<FileServerStatus>
>("start_save_backup");
/**
 * Done with the backup: withdraw it, **delete it**, and stop the server if it
 * was only there for that.
 *
 * The deletion is the point. A report is a log tail held in memory; this is a
 * copy of the user's save files on disk, and leaving it behind is a copy nobody
 * asked to keep.
 */
export const endSaveBackup = callable<
  [],
  { ok: boolean } & Partial<FileServerStatus>
>("end_save_backup");

/** One emulator's saves inside a backup, as this Deck would receive them. */
export interface SaveBackupContents {
  id: string;
  /** The name the backup was taken under, so a row reads the same on either Deck. */
  name: string;
  /** False when this emulator is not on this Deck; its saves are left in the archive. */
  installed: boolean;
  files: number;
  bytes: number;
  /**
   * How many of those files already exist here.
   *
   * The whole of the decision between putting back what is missing and
   * replacing what is there, so it is counted rather than described.
   */
  present: number;
}

/** One backup file waiting in the transfer folder. */
export interface SaveBackupFile {
  name: string;
  path: string;
  bytes: number;
  /** Unix seconds. Newest first, since restoring is usually about the last one. */
  modified: number;
  /** An earlier copy's "RetroArch - 12 Nov, 18:21"; absent on a backup. */
  label?: string;
}

/**
 * Backups waiting in the transfer folder, newest first.
 *
 * The Library tab finds the file rather than the user pointing at it in the ROM
 * picker: a backup is not a game, and every row of the add flow is about
 * something it is not.
 */
export const listSaveBackups = callable<
  [],
  /** `dir` is where a backup belongs, for pointing the transfer server at it. */
  /** `earlier`: what replaces here overwrote, as a storage keeps. */
  { ok: boolean; dir: string; backups: SaveBackupFile[]; earlier?: SaveBackupFile[] }
>("list_save_backups");
/**
 * Delete one backup from the Deck without restoring it.
 *
 * Restoring already consumes the archive, so this is the other case: a backup
 * finished with, sent by mistake, or simply the old one.
 */
export const discardSaveBackup = callable<
  [path: string],
  { ok: boolean; error?: string; removed?: boolean }
>("discard_save_backup");
export const describeSaveBackup = callable<
  [path: string],
  { ok: boolean; error?: string; sources?: SaveBackupContents[] }
>("describe_save_backup");
/**
 * Put saves back from an archive in the transfer folder.
 *
 * `replace` overwrites saves already on this Deck and is the one destructive
 * thing here — with it off, nothing already present is touched, which cannot
 * lose a save played since the backup was taken.
 *
 * The archive is deleted once it has been read, the same way unpacking a zip
 * consumes it, unless it is an earlier copy. `removed` names the file when
 * that happened. `keep` puts what a replace overwrites in the earlier copies.
 */
export const restoreSaveBackup = callable<
  [path: string, ids: string[] | null, replace: boolean, keep: boolean],
  {
    ok: boolean;
    error?: string;
    written?: number;
    skipped?: number;
    refused?: number;
    emulators?: string[];
    not_installed?: string[];
    /** The archive, once it was deleted. Absent when it could not be. */
    removed?: string;
    /** The earlier copy holding what a replace overwrote, or "". */
    kept?: string;
  }
>("restore_save_backup");
/**
 * Start copying saves up to the storage in use, per emulator.
 *
 * Loose files rather than the zip the transfer flow builds, so a second copy
 * sends only what changed.
 *
 * Returns as soon as it has started, because a save directory over wifi takes
 * as long as it takes and a blocked call cannot report a percentage. Both this
 * and `cloudRestore` report on `cloud_sync_progress` (emulator, percent) and
 * finish on `cloud_sync_done` (ok, error, emulators) — one pair of events,
 * since only one of them can be running and both screens draw one bar.
 */
/**
 * Which emulators hold saves newer than the last copy that went up.
 *
 * Walks every save directory to answer, so it is asked by a screen that has
 * already drawn rather than as part of the cloud status. No network: the
 * comparison is against the record this Deck keeps of its own last copy.
 */
export const cloudWaiting = callable<
  [],
  {
    ok: boolean;
    waiting: { id: string; name: string; overdue?: boolean }[];
    /**
     * The subset still waiting after some later copy finished — so nothing is
     * going to pick them up on its own. Between quitting a game and its copy
     * landing everything is waiting, which is the feature working; this is the
     * half worth interrupting somebody about.
     */
    overdue: { id: string; name: string }[];
  }
>("cloud_waiting");
export const cloudBackupNow = callable<
  [ids: string[] | null],
  { ok: boolean; error?: string; started?: boolean }
>("cloud_backup_now");
/**
 * What one signed-in storage holds, per emulator.
 *
 * Any storage, not only the one in use: saves left on a provider switched away
 * from are still there and still readable, which is the whole reason switching
 * costs nothing.
 */
/**
 * Which emulators a storage holds saves for. One cheap listing.
 *
 * The restore screen draws its rows from this and fills each one in with
 * `cloudDescribe`. Describing an emulator is a tree walk — 4.7 seconds against
 * Dropbox, whatever form the question takes — and fourteen of them was eleven
 * seconds with nothing on screen.
 */
export const cloudEmulators = callable<
  [name: string, stamp: string],
  { ok: boolean; error?: string; emulators: string[] }
>("cloud_emulators");
/** One emulator's row, asked for on its own so the screen can fill in. */
export const cloudDescribe = callable<
  [name: string, emulator: string, stamp: string],
  { ok: boolean; error?: string; row?: SaveBackupContents | null }
>("cloud_describe");
/** One state a copy replaced, kept in the storage rather than thrown away. */
export interface CloudSnapshot {
  /** The folder it lives in. Passed back to read or restore from it. */
  stamp: string;
  /** Which saves it holds and when they were set aside — "RetroArch — 3 Sep, 22:10". */
  label: string;
  /** The emulator whose saves these are. */
  emulator: string;
  /** Just the moment, for a list already grouped by storage. */
  when: string;
}
/**
 * The states a copy replaced, newest first and capped at a few.
 *
 * Offered on the Deck rather than left for a laptop to find: a safety copy
 * reachable only through a storage provider's website is the second device this
 * plugin exists to do without.
 */
export const cloudSnapshots = callable<
  [name: string],
  { ok: boolean; error?: string; snapshots: CloudSnapshot[] }
>("cloud_snapshots");
/**
 * Start bringing saves down from one storage.
 *
 * `replace` means what it means on the archive restore — off writes only what
 * is missing here and cannot lose a save played since; on overwrites. Reports
 * on the same two events as `cloudBackupNow`.
 */
export const cloudRestore = callable<
  [name: string, ids: string[] | null, replace: boolean, stamp: string,
   keep?: boolean],
  { ok: boolean; error?: string; started?: boolean }
>("cloud_restore");
/**
 * Copy one emulator's saves up, after a game using it has closed.
 *
 * Takes the game's `core_id`; the backend turns that into a save source, since
 * every libretro core keeps its saves in RetroArch's directories rather than
 * its own.
 *
 * Answers `{ok: true, skipped}` when cloud saves are off, no storage is chosen,
 * the emulator has nothing to send, or the launch never reached the emulator —
 * a launch refused by the two-games gate or declined at the save conflict ends
 * exactly like a finished session, and uploading after one of those overwrites
 * the saves somebody just declined to overwrite. None of those is a failure worth
 * surfacing at the moment a game ends.
 */
export const cloudBackupAfterPlay = callable<
  [core_id: string, app_id: number],
  { ok: boolean; error?: string; skipped?: string }
>("cloud_backup_after_play");
/**
 * Bring down what this Deck is missing, then let the launch go.
 *
 * `restored` is how many files came down without anyone being asked — a file
 * that is not here cannot overwrite anything, so it needs no permission.
 * `differing` names files that exist in both places and are not the same, which
 * is the one thing worth interrupting a launch for.
 *
 * Releases the launch on every path, including failure. A game held by a check
 * that died is worse than any problem this prevents.
 *
 * Called by the backend's own launch watch, not from here: the launcher writes
 * a file as it starts waiting and the backend answers it, because Steam tells
 * the panel about a launch a moment *after* the script has run. The panel hears
 * about it on `cloud_fetch_started` (app id, title) and `cloud_fetch_done`
 * (app id, differing files), which is what puts the dialogs up.
 */
export const cloudBeforePlay = callable<
  [app_id: number, core_id: string],
  { ok: boolean; differing: string[]; restored: number }
>("cloud_before_play");
/**
 * Let a held launch go now, whatever the fetch is doing.
 *
 * Whatever is still coming down keeps coming; a file that lands after the
 * emulator read it can be put back from the restore screen.
 */
export const cloudReleaseLaunch = callable<[app_id: number], { ok: boolean }>(
  "cloud_release_launch",
);
/**
 * What somebody chose in the save conflict dialog.
 *
 * The game is held while the question is on screen — the launcher waits on the
 * backend's heartbeat — so this is what lets it go. "cloud" takes the storage's
 * copies, "deck" keeps what is here, "stop" does not start the game at all.
 */
export const cloudAnswerConflict = callable<
  [app_id: number, choice: "cloud" | "deck" | "stop"],
  { ok: boolean; error?: string }
>("cloud_answer_conflict");
export const stopFileServer = callable<
  [],
  { ok: boolean } & Partial<FileServerStatus>
>("stop_file_server");

/**
 * Stop it only if nothing is arriving — what dismissing the dialog does.
 *
 * The decision is the backend's, and deliberately not this side's. The dialog
 * only knows what its last poll said, so closing it in the second after a file
 * was sent read "nothing is uploading" from a snapshot taken before the upload
 * started, and took the server down with the transfer running.
 */
export const stopFileServerIfIdle = callable<
  [],
  { ok: boolean; running: boolean; uploading: number; paused: number }
>("stop_file_server_if_idle");

/**
 * Abandon a transfer in progress. `0` cancels every one of them.
 *
 * What already arrived is kept: sending the same file again carries on from
 * there rather than starting over. The next server session clears it if nobody
 * does.
 */
export const cancelUpload = callable<
  [uploadId: number],
  { ok: boolean; cancelled: number } & Partial<FileServerStatus>
>("cancel_upload");

/**
 * Delete one file from the transfer folder.
 *
 * The only way to, in Game Mode. Everything else that removes something from
 * there does it as a side effect of using the file; a file that was simply not
 * wanted had no route out except Desktop Mode and a file manager.
 *
 * `removed` is false when it had already gone, which is success rather than
 * failure -- a stale list pressed twice must not report an error.
 */
/** Stop listing licences taken on arrival; all of them when `ids` is null. */
export const forgetTakenLicences = callable<[ids: number[] | null], { ok: boolean }>(
  "forget_taken_licences",
);

export const discardTransferredFile = callable<
  [name: string],
  { ok: boolean; error?: string; removed?: boolean; received?: ReceivedFile[] }
>("discard_transferred_file");

/**
 * Delete what arrived of a stopped transfer, by the half-file's name. Sending
 * the file again afterwards starts from the beginning. Refused for a transfer
 * that is still arriving -- Cancel is what stops one of those.
 */
export const discardStoppedTransfer = callable<
  [partial: string],
  { ok: boolean; error?: string; removed?: boolean }
>("discard_stopped_transfer");

/**
 * Extract a zip sitting in the transfer folder, in place.
 *
 * The files come out flat beside the zip rather than in the folders the archive
 * named them in -- partly because honouring a path inside an archive that
 * arrived over wifi is how you get a file written somewhere it was not meant to
 * go, and partly because the rest of the plugin only acts on files sitting
 * directly in the transfer folder.
 *
 * The zip goes once everything in it is out, and so does an `.nsz` once the
 * `.nsp` it became has checked out against the names inside it. An `.nsz`
 * reports `nsz_unpack_progress` (name, percent) while it runs.
 */
export const unpackTransferredFile = callable<
  [name: string],
  { ok: boolean; error?: string; written?: string[]; received?: ReceivedFile[] }
>("unpack_transferred_file");

/**
 * Invalidate every saved transfer link and issue a fresh one.
 *
 * All or nothing: the link is the credential, so there is nothing per-device to
 * revoke. Refused while a transfer is running, since taking the address away
 * mid-upload would cut off the device using it.
 */
export const resetTransferLink = callable<
  [],
  { ok: boolean; error?: string } & Partial<FileServerStatus>
>("reset_transfer_link");
export const adoptPreviousInstall = callable<
  [path: string],
  {
    ok: boolean;
    error?: string;
    adopted?: Array<{ app_id: number; title: string; exe: string; collection: string }>;
    skipped?: string[];
  }
>("adopt_previous_install");
export const forgetGames = callable<
  [appIds: number[]],
  {
    ok: boolean;
    removed: string[];
    /** With the collection each was filed into, so it can be emptied too. */
    games: Array<{ app_id: number; title: string; collection: string }>;
  }
>("forget_games");

/**
 * Delete an old install's registry so it stops being offered for adoption.
 *
 * Its launcher scripts are left alone: they are why the old shortcuts still work.
 */
export const discardPreviousInstall = callable<
  [path: string],
  { ok: boolean; error?: string; discarded?: number }
>("discard_previous_install");
export const deleteStrayLaunchers = callable<
  [paths: string[]],
  { ok: boolean; deleted: number }
>("delete_stray_launchers");

/** A drive a full backup can go to. */
export interface BackupDrive {
  path: string;
  label: string;
  free: number;
  total: number;
  /** Backups already on the drive, newest first. */
  backups: string[];
  /** Space those backups take. */
  backup_bytes: number;
}
export const fullBackupDrives = callable<
  [],
  {
    ok: boolean;
    drives: BackupDrive[];
    unreadable?: { name: string; size: number }[];
    /** Backups sent to this Deck over the network. */
    on_deck?: { path: string; name: string; bytes: number }[];
    /** Where a backup sent to this Deck lands. */
    arrivals?: string;
  }
>(
  "full_backup_drives",
);
/** What each part of a full backup would carry. */
export const fullBackupSizes = callable<
  [],
  {
    ok: boolean;
    sizes: Record<string, { files: number; bytes: number }>;
    /** The games the ROMs part can be narrowed to. */
    games?: RestoreGame[];
    other_bytes?: number;
  }
>("full_backup_sizes");
/** Start a full backup; it ends on `full_backup_done`. */
export const startFullBackup = callable<
  [drive: string, include: string[], replaceFirst?: boolean, games?: string[] | null],
  { ok: boolean; error?: string; started?: boolean }
>("start_full_backup");
/** Stop a running full backup. */
export const cancelFullBackup = callable<[], { ok: boolean }>("cancel_full_backup");
/** What a restore leaves to do. */
export interface RestoreTodo {
  emulators: { id: string; name: string }[];
  retroarch: boolean;
  /** Every restored game's app id; the panel checks which Steam is missing. */
  games: number[];
  /**
   * Games this machine had that the restore no longer lists. Their launchers
   * and files are already gone; the panel takes them out of Steam.
   */
  leaving?: { app_id: number; title: string; collection: string }[];
  /**
   * Firmware the games' emulators still need: what an emulator unpacked
   * itself doesn't come with a transfer. `fetch`: DeckyEmu can download it.
   * `waiting`: the file is already in the firmware folder.
   */
  firmware?: {
    id: string;
    emulator: string;
    requirement: string;
    fetch: boolean;
    waiting: boolean;
    /** Installed through the emulator's own window. */
    manual: boolean;
  }[];
}
  /** Restored games' app ids; the panel asks Steam which are missing. */
/** How many games here the backup lacks: 0 means a restore need not ask. */
/** A game whose files a backup carries, for picking what to restore. */
export interface RestoreGame {
  id: string;
  title: string;
  platform: string;
  bytes: number;
  /** This machine lists the game but has lost its files. */
  missing_here?: boolean;
}

/** What a backup holds: its parts, its games, and ROM files no game owns. */
export interface RestoreContents {
  ok: boolean;
  error?: string;
  parts: { id: string; bytes: number }[];
  games: RestoreGame[];
  other_bytes: number;
  /** Free space where it would go. */
  free: number;
}

export const fullRestoreContents = callable<[path: string], RestoreContents>(
  "full_restore_contents",
);
/** `parts` and `games`: what was picked; null is all of it. */
export const fullRestoreCheck = callable<
  [path: string, parts?: string[] | null, games?: string[] | null],
  { ok: boolean; only_here: number }
>("full_restore_check");
export const startFullRestore = callable<
  [path: string, keep: boolean, merge: boolean, parts?: string[] | null, games?: string[] | null],
  { ok: boolean; error?: string; started?: boolean }
>("start_full_restore");
/** A restored game, as Steam needs it to add it back. */
export interface RestoredGame {
  app_id: number;
  title: string;
  exe: string;
  start_dir: string;
  layout: string;
  collection: string;
}
export const fullRestoreGames = callable<
  [],
  { ok: boolean; games: RestoredGame[]; cores: string[] }
>("full_restore_games");
export const fullRestoreArt = callable<
  [appId: number],
  { ok: boolean; art: Partial<Record<"capsule" | "header" | "hero" | "logo", ArtImage>> }
>("full_restore_art");
export const fullRestoreRekey = callable<
  [oldId: number, newId: number],
  { ok: boolean; error?: string }
>("full_restore_rekey");
export const rebuildLaunchers = callable<
  [],
  { ok: boolean; rebuilt?: number; skipped?: string[] }
>("rebuild_launchers");
export const fullRestoreFinished = callable<[], { ok: boolean }>("full_restore_finished");
/** Offer a backup as a download to a phone or PC; each download ends on
 * `full_backup_done`. */
export const startFullBackupNetwork = callable<
  [include: string[], games?: string[] | null],
  { ok: boolean; error?: string } & Partial<FileServerStatus>
>("start_full_backup_network");
export const endFullBackupNetwork = callable<[], { ok: boolean }>("end_full_backup_network");
/** One storage's speed, scaled to this Deck's saves, in seconds. */
export interface CloudSpeed {
  name: string;
  label: string;
  ok: boolean;
  error: string;
  /** A copy with nothing changed: every copy after the first. */
  check: number;
  /** The first copy, sending everything. */
  upload: number;
}
/** Time every signed-in storage; reports each on `cloud_speed_progress`. */
export const cloudSpeedTest = callable<
  [],
  { ok: boolean; error?: string; files?: number; results?: CloudSpeed[] }
>("cloud_speed_test");
/** A game the compressor can shrink, as `romcompress.plan` describes it. */
export interface CompressGame {
  app_id: number;
  title: string;
  system: string;
  /** The shelf name the library shows for it. */
  platform: string;
  bytes: number;
  /** The extension it ends up with: chd, rvz, zcci, zip... */
  format: string;
}
/** The games that can be compressed, and those that can't with the reason. */
export const compressPlan = callable<
  [],
  { ok: boolean; games: CompressGame[]; skipped: { title: string; reason: string }[] }
>("compress_plan");
/** Compress these games. Reports on `compress_progress`, ends on
 * `compress_done`. */
export const startCompress = callable<[appIds: number[]], { ok: boolean; error?: string }>(
  "start_compress",
);
/** Stop after the game being compressed, which is left as it was. */
export const cancelCompress = callable<[], { ok: boolean }>("cancel_compress");

/** A device on this network offering its DeckyEmu (see livetransfer.py). */
export interface LiveDevice {
  name: string;
  device: string;
  address: string;
  port: number;
}

/** What the sending side's dialog shows. */
export interface LiveSendStatus {
  running: boolean;
  code?: string;
  peer?: string;
  sent?: number;
  total?: number;
  active?: boolean;
  finished?: boolean;
  locked?: boolean;
}

export const liveSendStart = callable<
  [],
  { ok: boolean; code?: string; name?: string; address?: string; error?: string }
>("live_send_start");
export const liveSendStatus = callable<[], LiveSendStatus>("live_send_status");
export const liveSendStop = callable<[], { ok: boolean }>("live_send_stop");
export const liveDiscover = callable<[], { ok: boolean; devices: LiveDevice[] }>(
  "live_discover",
);
/**
 * Pair by the code the other device shows; `path` then restores like a
 * backup's.
 */
export const livePair = callable<
  [address: string, port: number, code: string],
  { ok: boolean; path?: string; name?: string; error?: string }
>("live_pair");
