import { useCallback, useEffect, useRef, useState } from "react";
import { ConfirmModal, DialogButton, Focusable, ModalRoot } from "./steamui";
import { FileSelectionType, addEventListener, openFilePicker, removeEventListener } from "./host";

import {
  cancelFullBackup,
  fullBackupDrives,
  fullRestoreArt,
  fullRestoreFinished,
  fullRestoreGames,
  fullRestoreRekey,
  gameIcon,
  fetchFirmware,
  installCore,
  installEmulator,
  installFirmware,
  installRetroArch,
  rebuildLaunchers,
  startFileServer,
  startFullRestore,
  type BackupDrive,
  type RestoreTodo,
} from "./backend";
import { openModal } from "./modalStack";
import { createOrReuseShortcut } from "./reuseShortcut";
import { addToCollection, applyArtwork, removeShortcut, setShortcutIcon, shortcutExists } from "./steam";
import { sweepEmptyCollections, unfileGames } from "./collections";
import { ProgressBar, TransferModal, humanSize } from "./TransferModal";
import { logError } from "./logError";
import { keepAwake } from "./keepAwake";
import { BackupPlaces, LIVE, NETWORK } from "./BackupPlaces";
import { LiveFind } from "./LiveFind";
import { device } from "./device";
import { RestorePickModal } from "./RestorePickModal";
import { when } from "./restorePick";
import { BroughtModal } from "./BroughtModal";

/** What to restore: null parts or games is all of them. */
type Pick = {
  parts: string[] | null;
  games: string[] | null;
  merge: boolean;
  keep: boolean;
  removing: number;
};

/** Steam's sleep blocker for the restore under way, through its last step. */
let awake = () => {};

function stayAwake() {
  awake = keepAwake();
}

/** The next event of `name` whose arguments `match`. */
function nextEvent<T extends unknown[]>(name: string, match: (...args: T) => boolean): Promise<T> {
  return new Promise((resolve) => {
    const listener = addEventListener<T>(name, (...args: T) => {
      if (!match(...args)) return;
      removeEventListener(name, listener);
      resolve(args);
    });
  });
}

/**
 * After the files are back: reinstall what is missing, rebuild the launchers,
 * and add the games Steam lost back under new ids. Returns what failed.
 */
/** A game the restore brought, under the app id Steam has for it now. */
export interface BroughtGame {
  app_id: number;
  title: string;
  collection: string;
}

async function finish(
  todo: RestoreTodo,
  say: (text: string) => void,
): Promise<{ problems: string[]; brought: BroughtGame[] }> {
  const problems: string[] = [];
  const attempt = async (label: string, work: () => Promise<void>) => {
    say(label);
    try {
      await work();
    } catch (error) {
      problems.push(`${label}: ${String(error)}`);
    }
  };

  // The games this machine had that the restore no longer lists. Off their
  // shelves first, while Steam can still name them, then out of Steam.
  const leaving = todo.leaving ?? [];
  if (leaving.length > 0) {
    const named = leaving.length === 1 ? "1 game" : `${leaving.length} games`;
    await attempt(`Removing ${named} the archive doesn't have`, async () => {
      await unfileGames(leaving);
      for (const game of leaving) removeShortcut(game.app_id);
      await sweepEmptyCollections();
    });
  }

  if (todo.retroarch) {
    await attempt("Installing RetroArch", async () => {
      const done = nextEvent<[ok: boolean, message?: string]>("retroarch_install_done", () => true);
      const started = await installRetroArch();
      if (!started.ok) throw new Error(started.error);
      const [ok, message] = await done;
      if (!ok) throw new Error(message ?? "failed");
    });
  }
  const { games, cores } = await fullRestoreGames();
  for (const core of cores) {
    await attempt(`Installing ${core}`, async () => {
      const result = await installCore(core);
      if (!result.ok) throw new Error(result.error ?? "failed");
    });
  }
  for (const emulator of todo.emulators) {
    await attempt(`Installing ${emulator.name}`, async () => {
      const done = nextEvent<[id: string, ok: boolean, message?: string]>(
        "emulator_install_done",
        (id) => id === emulator.id,
      );
      const started = await installEmulator(emulator.id);
      if (!started.ok) throw new Error(started.error);
      const [, ok, message] = await done;
      if (!ok) throw new Error(message ?? "failed");
    });
  }
  // After the emulators, which do the unpacking. Downloaded where DeckyEmu
  // can (Sony's Vita and PS3 firmware), else installed from the firmware
  // folder; a dump only the user can supply is named in the end report.
  for (const item of todo.firmware ?? []) {
    if (item.manual && item.waiting) {
      problems.push(
        `${item.requirement} is ready for ${item.emulator}. Press Install on it in ` +
          `${item.emulator}'s firmware, in the Emulators tab.`,
      );
      continue;
    }
    if (!item.fetch && !item.waiting) {
      problems.push(
        `${item.emulator} still needs ${item.requirement}. Send it to this ${device()}, ` +
          `then install it from ${item.emulator}'s firmware in the Emulators tab.`,
      );
      continue;
    }
    await attempt(`Installing ${item.requirement} for ${item.emulator}`, async () => {
      if (!item.waiting) {
        const fetched = await fetchFirmware(item.id, item.requirement);
        if (!fetched.ok) throw new Error(fetched.error ?? "download failed");
        if (fetched.installed) return;
      }
      const installed = await installFirmware(item.id, item.requirement);
      if (!installed.ok) throw new Error(installed.error ?? "failed");
    });
  }
  await attempt("Rebuilding launchers", async () => {
    await rebuildLaunchers();
  });

  // Only the games restored: one already here and missing from Steam is not
  // this restore's to add, and counted in, it made "1/4" of two games picked.
  const restored = new Set(todo.games);
  const brought = new Map<number, BroughtGame>(
    games
      .filter((game) => restored.has(game.app_id))
      .map((game) => [
        game.app_id,
        { app_id: game.app_id, title: game.title, collection: game.collection },
      ]),
  );
  const lost = games.filter((game) => restored.has(game.app_id) && !shortcutExists(game.app_id));
  for (const [index, game] of lost.entries()) {
    await attempt(`Adding games to Steam ${index + 1}/${lost.length}`, async () => {
      const { appId } = await createOrReuseShortcut({
        title: game.title,
        exe: game.exe,
        startDir: game.start_dir,
        launchOptions: "",
        layout: game.layout,
      });
      const moved = await fullRestoreRekey(game.app_id, appId);
      if (!moved.ok) throw new Error(moved.error);
      const listed = brought.get(game.app_id);
      if (listed) listed.app_id = appId;
      const { art } = await fullRestoreArt(appId);
      if (Object.keys(art).length) await applyArtwork(appId, art);
      try {
        const { path } = await gameIcon(appId, "");
        setShortcutIcon(appId, path);
      } catch (iconError) {
        logError("could not set a restored game's icon", iconError);
      }
      if (game.collection) await addToCollection(appId, game.collection);
    });
  }
  await fullRestoreFinished().catch((error) => logError("could not drop restored art", error));
  return { problems, brought: [...brought.values()] };
}

/**
 * Restore a full backup from an SD card or USB drive, or one sent from a
 * phone or PC (see fullbackup.py).
 */
export function RestoreEverythingModal({
  closeModal,
  transfer = false,
}: {
  closeModal?: () => void;
  /** Receive from another Deck or PC: the same restore, read live off the other
   *  device, with no backup to pick and worded as the move it is. */
  transfer?: boolean;
}) {
  const noun = transfer ? "Transfer" : "Restore";
  const [drives, setDrives] = useState<BackupDrive[] | null>(null);
  const [onDeck, setOnDeck] = useState<{ path: string; name: string; bytes: number }[]>([]);
  const [arrivals, setArrivals] = useState("");
  const [place, setPlace] = useState("");
  const [unreadable, setUnreadable] = useState(0);
  const [running, setRunning] = useState(false);
  // `cancellable` turns false once the copy is done: what follows sets things
  // up, and stopping it would only leave them half set up.
  const [status, setStatus] = useState({ text: "", percent: 0, cancellable: true });
  // Whether the restore running is of all of it, for what the end says.
  const whole = useRef(true);

  const load = useCallback(() => {
    fullBackupDrives()
      .then((result) => {
        setDrives(result.drives);
        setUnreadable(result.unreadable?.length ?? 0);
        setOnDeck(result.on_deck ?? []);
        setArrivals(result.arrivals ?? "");
        // Where a backup is: a drive holding one, else one sent over, else
        // the first drive, else Phone or PC. A transfer has one place.
        setPlace((current) => {
          if (transfer) return LIVE;
          const paths = result.drives.map((drive) => drive.path);
          if (current === NETWORK || paths.includes(current)) return current;
          const holding = result.drives.find((drive) => drive.backups.length > 0);
          if (holding) return holding.path;
          if ((result.on_deck ?? []).length > 0) return NETWORK;
          return paths[0] ?? NETWORK;
        });
      })
      .catch((error) => logError("could not list drives", error));
  }, [transfer]);

  useEffect(() => load(), [load]);

  useEffect(() => {
    const moving = addEventListener<[text: string, percent: number, cancellable?: boolean]>(
      "full_restore_progress",
      (text, percent, cancellable) =>
        setStatus({ text, percent, cancellable: cancellable !== false }),
    );
    const done = addEventListener<[ok: boolean, error: string, todo: RestoreTodo | null]>(
      "full_restore_done",
      (ok, error, todo) => {
        const report = (title: string, body: string) => {
          awake();
          setRunning(false);
          openModal(
            <ConfirmModal strTitle={title} strDescription={body} strOKButtonText="Close" bAlertDialog />,
          );
        };
        if (!ok) {
          report(error.startsWith("Cancelled") ? `${noun} cancelled` : `${noun} failed`, error);
          return;
        }
        setStatus({ text: "Finishing", percent: -1, cancellable: false });
        void finish(
          todo ?? { emulators: [], retroarch: false, games: [] },
          (text) => setStatus({ text, percent: -1, cancellable: false }),
        )
          .then(({ problems, brought }) => {
            awake();
            setRunning(false);
            openModal(
              <BroughtModal
                title={transfer ? "Transfer finished" : "Restored"}
                games={brought}
                problems={problems}
                note={error}
                whole={whole.current}
                moved={transfer}
              />,
            );
            closeModal?.();
          })
          .catch((finishError) => report(`${noun} failed`, String(finishError)));
      },
    );
    return () => {
      removeEventListener("full_restore_progress", moving);
      removeEventListener("full_restore_done", done);
    };
  }, [closeModal, noun, transfer]);

  const network = place === NETWORK;
  const live = place === LIVE;
  const drive = (drives ?? []).find((one) => one.path === place);
  const backups = live
    ? []
    : network
    ? onDeck.map((one) => ({ name: one.name, path: one.path, label: `${when(one.name)} · ${humanSize(one.bytes)}` }))
    : (drive?.backups ?? []).map((name) => ({ name, path: `${drive!.path}/${name}`, label: when(name) }));

  // From a phone or PC: received into the backups folder, then restored here.
  const sendOne = () => {
    closeModal?.();
    void (async () => {
      try {
        const started = await startFileServer(arrivals);
        if (!started.ok) logError("could not start receiving a backup", started.error);
      } catch (error) {
        logError("could not start receiving a backup", error);
      }
      openModal(
        <TransferModal
          purpose="backup"
          expecting={[
            {
              label: "DeckyEmu archive",
              expects: "The DeckyEmu-backup .zip made by Make an archive.",
            },
          ]}
          onRestore={() => openModal(<RestoreEverythingModal />)}
        />,
      );
    })();
  };

  const start = (path: string, pick: Pick) => {
    const { keep, merge } = pick;
    whole.current = pick.parts === null && pick.games === null;
    setRunning(true);
    setStatus({ text: "Starting", percent: 0, cancellable: true });
    stayAwake();
    startFullRestore(path, keep, merge, pick.parts, pick.games)
      .then((result) => {
        if (!result.ok) {
          awake();
          setRunning(false);
          openModal(
            <ConfirmModal
              strTitle="Restore failed"
              strDescription={result.error ?? ""}
              strOKButtonText="Close"
              bAlertDialog
            />,
          );
        }
      })
      .catch((error) => {
        awake();
        setRunning(false);
        logError("could not start the restore", error);
        openModal(
          <ConfirmModal
            strTitle="Restore failed"
            strDescription={String(error)}
            strOKButtonText="Close"
            bAlertDialog
          />,
        );
      });
  };

  // A backup already on this machine, wherever it was saved: Downloads, a
  // folder a phone synced. Only the drives and the backups folder are listed.
  const chooseFile = async () => {
    let picked: { path: string; realpath: string } | undefined;
    try {
      picked = await openFilePicker(
        FileSelectionType.FILE, arrivals ? arrivals.replace(/\/deckyemu\/backups\/?$/, "") : "/",
        true, true, undefined, ["zip", "001"], false, true,
      );
    } catch (pickError) {
      if (!String(pickError ?? "").toLowerCase().includes("cancel")) {
        logError("file picker failed", pickError);
      }
      return;
    }
    const path = picked?.realpath || picked?.path || "";
    if (path) restore(path);
  };

  // One confirmation, saying what the answers on the page before will do.
  const confirm = (path: string, pick: Pick, from?: string) => {
    const here = `this ${device()}`;
    const theirs = from ? `${from}'s` : "the archive's";
    const removing = pick.removing === 1 ? "1 game" : `${pick.removing} games`;
    const what = pick.merge
      ? `What you picked is added to ${here}, beside its own games, and its settings stay. ` +
        "Where both have a save, the newer one stays."
      : `${here[0].toUpperCase()}${here.slice(1)} ends up with only what you picked, and ` +
        `${theirs} settings.` +
        (pick.removing > 0
          ? ` Its other ${removing} ${pick.removing === 1 ? "is" : "are"} deleted with ` +
            "their files; saves stay."
          : "");
    const saves = pick.keep
      ? " Saves it replaces are kept under Restore saves."
      : " Saves it replaces can't be got back.";
    openModal(
      <ConfirmModal
        strTitle={from ? `Bring this over from ${from}?` : "Restore this archive?"}
        strDescription={what + saves}
        strOKButtonText={noun}
        onOK={() => start(path, pick)}
        bDestructiveWarning={!pick.keep || pick.removing > 0}
      />,
    );
  };

  // First what to restore and how, then one confirmation.
  const restore = (path: string, from?: string) =>
    openModal(
      <RestorePickModal path={path} from={from} onPick={(pick) => confirm(path, pick, from)} />,
    );

  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={{ fontSize: "20px", fontWeight: 600, marginBottom: "8px" }}>
        {transfer ? "Receive from another Deck or PC" : "Restore an archive"}
      </div>

      {drives !== null && !running && !transfer && (
        <BackupPlaces drives={drives} chosen={place} onChoose={setPlace} />
      )}

      {drives !== null && drives.length === 0 && unreadable > 0 && (
        <div style={{ padding: "4px 0 8px", fontSize: "13px" }}>
          Can't read the drive. Format it in Settings → Storage, or use another.
        </div>
      )}

      {!running &&
        backups.map((one, index) => (
          <Focusable key={one.path} style={{ marginBottom: "8px" }}>
            <DialogButton autoFocus={index === 0} onClick={() => restore(one.path)}>
              {one.label}
            </DialogButton>
          </Focusable>
        ))}

      {drives !== null && !running && live && (
        <LiveFind autoFocus onPaired={(path, name) => restore(path, name)} />
      )}

      {drives !== null && !running && !network && !live && backups.length === 0 && (
        <div style={{ padding: "8px 0", fontSize: "13px", opacity: 0.8 }}>
          No archive on this drive.
        </div>
      )}

      {drives !== null && !running && network && (
        <Focusable style={{ marginBottom: "8px" }}>
          <DialogButton autoFocus={backups.length === 0 && drives.length === 0} onClick={sendOne}>
            Send an archive to this {device()}
          </DialogButton>
        </Focusable>
      )}

      {/* Its own row, not beside Close: Steam returns to the button last used
          in a row, so coming down from the drives a pad could land on Close
          and never reach this. It has the focus when there is no backup to
          pick, as it is then the way forward. */}
      {!running && drives !== null && !live && (
        <Focusable style={{ marginBottom: "8px" }}>
          <DialogButton
            autoFocus={backups.length === 0 && !network}
            onClick={() => void chooseFile()}
          >
            Choose a file
          </DialogButton>
        </Focusable>
      )}

      {running && (
        <div style={{ margin: "8px 0" }}>
          <div style={{ fontSize: "13px", marginBottom: "4px" }}>{status.text}</div>
          <ProgressBar fraction={status.percent < 0 ? -1 : status.percent / 100} />
        </div>
      )}

      <Focusable flow-children="row" style={{ display: "flex", gap: "8px", marginTop: "12px" }}>
        {!running && drives?.length === 0 && <DialogButton onClick={load}>Look for drives</DialogButton>}
        {running ? (
          status.cancellable && (
            <DialogButton
              onClick={() =>
                openModal(
                  <ConfirmModal
                    strTitle={transfer ? "Stop the transfer?" : "Stop the restore?"}
                    strDescription="What's already copied stays. The rest isn't brought over."
                    strOKButtonText="Stop"
                    strCancelButtonText="Keep going"
                    onOK={() => void cancelFullBackup()}
                  />,
                )
              }
            >
              Cancel
            </DialogButton>
          )
        ) : (
          <DialogButton onClick={() => closeModal?.()}>Close</DialogButton>
        )}
      </Focusable>
    </ModalRoot>
  );
}
