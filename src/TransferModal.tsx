import {
  ConfirmModal,
  DialogButton,
  Focusable,
  ModalRoot,
} from "./steamui";
import { FileSelectionType, openFilePicker, toaster } from "./host";
import { useCallback, useEffect, useRef, useState } from "react";
import { FaListUl, FaTrash } from "react-icons/fa";

import {
  cancelUpload,
  fileServerStatus,
  joinDiscToGame,
  firmwareDir,
  firmwareMatches,
  firmwareStatus,
  moveToFirmware,
  type FirmwareReport,
  getSettings,
  installFirmware,
  resetTransferLink,
  setSettings,
  startFileServer,
  stopFileServer,
  stopFileServerIfIdle,
  type FileServerStatus,
} from "./backend";
import { summariseUploads } from "./arriving";
import { confirmJoinDisc } from "./confirmDiscSet";
import { FileName } from "./FileName";
import { HandoffCode } from "./HandoffCode";
import { TransferCodeModal } from "./TransferCodeModal";
import { TrustedDevices } from "./TrustedDevices";

/**
 * What marks a sent file as an emulator definition rather than a ROM.
 *
 * Kept in step with `emulator_catalog.imported.SUFFIX` by a test, not by
 * remembering: the two halves disagreeing means the Import button never appears
 * and the file looks like a ROM the picker cannot read.
 */
const DEFINITION_SUFFIX = ".deckyemu.json";

/**
 * A ROM hack, which belongs to a game rather than being one.
 *
 * By name here, unlike the editor, which reads the bytes. This only decides
 * which sentence a row shows; getting it wrong costs a wrong hint, and the add
 * that matters still checks the file itself.
 */
const PATCH_SUFFIXES = [".ips", ".bps", ".ups"];
import { DANGER_CLASS, DANGER_CSS, DANGER_TEXT } from "./danger";
import { COLUMN, MUTED } from "./dialogStyle";
import { logError } from "./logError";
import { ScrollList } from "./ScrollList";
import { installThroughEmulator } from "./firmwareInstall";
import { requirementForFile, type RequirementMatch } from "./firmwareMatch";
import { confirmUnknownDump } from "./confirmUnknownDump";
import { confirmDiscardTransfer } from "./discardTransfer";
import { importDefinition } from "./importDefinition";
import { installContentFor } from "./installContent";
import { openPatchInstall } from "./installPatch";
import { openRestoreSaves } from "./openRestore";
import { DiscTracksModal } from "./DiscTracksModal";
import { batchInputs, broughtSummary, groupReceived, ownedCount } from "./receivedGroups";
import { BatchImportModal } from "./BatchImportModal";
import { resumeOrStartBatch, type BatchFile } from "./batchImport";
import { closeOpenModals, openModal } from "./modalStack";
import { repointShortcut } from "./steam";
import { ICON_BUTTON, ICON_BUTTON_WIDE } from "./iconButton";
import { showFailure } from "./showFailure";
import { confirmDeleteKeys, licenceSummary, LicenceKeysModal } from "./LicenceKeysModal";
import { device } from "./device";

/** How often to re-check while running, to pick up newly arrived files. */
const POLL_MS = 3000;
/** While bytes are moving the numbers change, so they are read more often. */
const ACTIVE_POLL_MS = 1000;

/** Exported for the panel, which reports the same sizes and must round them alike. */
export function humanSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  if (bytes >= 1024 ** 2) return `${Math.round(bytes / 1024 ** 2)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

interface Props {
  closeModal?: () => void;
  /**
   * What is being sent. "firmware" starts in the firmware folder instead of the
   * ROM folder, so BIOS files and keys do not land among the games -- the same
   * reason `fileserver.default_dir()` is not the ROM picker's default.
   * "backup" is the same idea for a save backup, which has a folder of its own
   * so it never appears in the ROM picker.
   */
  purpose?: "roms" | "firmware" | "backup";
  /**
   * What the sender should be looking for, shown for as long as the dialog is
   * open. Matching is on the filename, so the names are the thing they need in
   * front of them at the moment they pick a file — realising afterwards means
   * renaming and sending again.
   */
  expecting?: Array<{ label: string; expects: string }>;
  /** What an arrived backup's Restore opens; restoring saves by default. */
  onRestore?: () => void;
  /**
   * Which requirement an arriving file should be installed into.
   *
   * Present only for a firmware send, and it is what lets the received list
   * finish the job rather than hand the file on. Without it every arrival was
   * offered to the ROM add flow -- so a PS3 firmware .PUP came with a button
   * asking to add it to Steam as a game.
   */
  installInto?: { entryId: string; requirement: string };
  /**
   * Called once when the dialog goes away, however it was dismissed.
   *
   * Fired from an unmount effect rather than from the close handler because the
   * B button, the Close button and the auto-close after a transfer are three
   * different paths out, and a panel that has to re-read what arrived must not
   * depend on which one was taken. Without this, a file sent from another device
   * did not appear as installable until the settings page was left and reopened.
   */
  onClosed?: () => void;
}

/**
 * Something worth reading, which is not an error.
 *
 * This dialog is mostly muted grey by design -- the address, the folder, the
 * idle countdown, the hints under the toggles -- so a fifth line of it is
 * invisible however carefully it is worded. A paused transfer is the one thing
 * here somebody has to notice *before* pressing Done, and it first shipped as
 * exactly that fifth line.
 *
 * The bar down the left is doing the work rather than the colour: it is the
 * only vertical accent in the dialog, so the block reads as a different kind of
 * thing at a glance, before any of it has been read. Amber rather than the red
 * used for errors, because nothing has gone wrong -- the transfer is coming
 * back.
 */
const NOTICE = {
  display: "flex",
  flexDirection: "column" as const,
  gap: "2px",
  padding: "8px 10px",
  borderLeft: "4px solid #e8a33d",
  borderRadius: "4px",
  background: "rgba(232, 163, 61, 0.12)",
  fontSize: "13px",
};

/**
 * The stripe an unknown-length transfer sweeps back and forth.
 *
 * Injected beside the bar rather than kept in a stylesheet, for the reason the
 * danger styling gives: a modal renders outside whichever panel opened it, so
 * anything scoped to a panel is not there.
 */
const SWEEP = `
@keyframes deckyemu-sweep {
  0%   { transform: translateX(-100%); }
  100% { transform: translateX(300%); }
}`;

/**
 * A progress bar, hand-rolled.
 *
 * Steam does have its own ProgressBar, but finding it at runtime means
 * searching the webpack bundle for a matching module -- it comes back undefined
 * when Steam renames or reshapes it, and rendering undefined takes the whole
 * dialog with it. The same reasoning as steam.ts: a Steam change should cost a
 * feature,
 * not the panel. Two divs and a width owe nothing to Steam's internals.
 */
/**
 * A bar, and what it does when there is no number yet.
 *
 * `fraction` below zero means "something is happening and nobody knows how
 * much of it". That is not a hypothetical: rclone reports a percentage once a
 * second, and a 40KB save is finished before the first one arrives -- so a
 * plain bar sat at zero for the whole transfer and then vanished, which reads
 * exactly like a transfer that never started. Measured on the device, on the
 * save that prompted this.
 *
 * A stripe that moves says the same thing an empty bar cannot: this is running,
 * the figure is what is missing.
 */
export function ProgressBar({ fraction }: { fraction: number }) {
  const unknown = fraction < 0;
  const clamped = Math.max(0, Math.min(1, fraction));
  return (
    <div
      style={{
        height: "6px",
        borderRadius: "3px",
        background: "rgba(255, 255, 255, 0.15)",
        overflow: "hidden",
      }}
    >
      <style>{SWEEP}</style>
      <div
        style={{
          height: "100%",
          width: unknown ? "35%" : `${clamped * 100}%`,
          background: "#4c6ef5",
          ...(unknown ? { animation: "deckyemu-sweep 1.1s ease-in-out infinite" } : {}),
          // Matches the poll interval, so the bar glides between readings
          // instead of stepping once a second.
          transition: "width 1s linear",
        }}
      />
    </div>
  );
}

/**
 * The received list is the only thing that grows, so it scrolls, not the dialog.
 *
 * 22vh rather than 26: the dialog now also carries an Arriving section and the
 * remembered-link toggle, and the list is the one part that can afford to give
 * height back -- it scrolls by design, so a smaller window costs a little more
 * scrolling *inside* it and nothing else, whereas the dialog scrolling costs the
 * QR code being off screen.
 */
/**
 * The received list: four rows, then it scrolls.
 *
 * A row is the 48px of its buttons plus the 6px gap, so four is 216 -- the same
 * arithmetic the optional-files list settled on, and about the most that can be
 * taken in without reading. Letting it take the whole dialog was worse than it
 * sounds: with twelve files waiting the code, what is arriving and **Done**
 * were all pushed apart by a list nobody scrolls to the bottom of anyway.
 *
 * Its own scroller rather than the dialog's, and the nesting is avoided by
 * arithmetic rather than by hope: with this capped, the head and the foot add
 * up to well under the shell's ceiling, so the region around it has nothing
 * left to scroll.
 */
const RECEIVED = {
  gap: "6px",
  maxHeight: "216px",
};

/**
 * The dialog as a column with a ceiling, rather than a stack that grows.
 *
 * Measured on the device at 1280x800: the code block is 200px of QR and
 * address, the received list was capped at 22vh, the trusted-devices toggle and
 * its two-line description another 90 -- about 612px before a single transfer
 * is in flight, against roughly 680 of usable modal. So the dialog scrolled,
 * **and the list scrolled inside it**, which on a thumbstick is the worst thing
 * this screen could do. `Done` sat under all of it.
 *
 * A ceiling with one scroller between a pinned head and a pinned foot fixes
 * both: nothing nests, and the button that finishes never moves. `maxHeight`
 * rather than `height` so the dialog with nothing waiting stays small instead
 * of drawing an empty box down the screen.
 */
const SHELL = {
  display: "flex",
  flexDirection: "column" as const,
  gap: "10px",
  maxHeight: "76vh",
};

/**
 * The one scroll region: the received list, and the stopped list above it.
 *
 * `ScrollList` carries the rest, and `minHeight: 0` is the part that makes it
 * work at all -- a flex child defaults to `min-height: auto` and refuses to
 * shrink below its content, so without it the list pushes the footer off the
 * bottom instead of scrolling.
 */
const SCROLLER = {
  gap: "10px",
  flex: "1 1 auto",
  // A container, not a list: the groups inside reserve their own gutter, and
  // reserving a second one out here put the rows two steps in from the footer.
  scrollbarGutter: "auto" as const,
};

/**
 * Send files to the Deck from another device.
 *
 * A modal rather than a page: this is a thing you do for a minute and dismiss, not
 * somewhere you configure. It used to be a tab on the manage page, which meant
 * navigating away from the panel to reach it and navigating back afterwards --
 * three taps to see a QR code. Opened from the Quick Access panel with the server
 * already running, it is one.
 *
 * Steam unmounts the panel behind a modal, so a file chosen here is handed over
 * through the shared draft (see romDraft.ts) rather than through a callback into a
 * component that no longer exists.
 */
export function TransferModal({
  closeModal,
  purpose = "roms",
  onClosed,
  expecting = [],
  installInto,
  onRestore,
}: Props) {
  const [status, setStatus] = useState<FileServerStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dir, setDir] = useState("");
  // Which requirement each waiting file belongs to, read from the backend's own
  // matching rather than guessed at here -- it tells an MCPX ROM from an Xbox
  // BIOS by size, which no filename can do.
  const [firmware, setFirmware] = useState<FirmwareReport | null>(null);
  // The same question for a ROM send: a BIOS sent from the Quick Access
  // transfer lands among the ROMs and was only ever offered Add.
  const [inboxFirmware, setInboxFirmware] = useState<
    Record<string, RequirementMatch>
  >({});
  const [remember, setRemember] = useState(false);
  /** Per-file rows for what is arriving, in place of the one-line summary. */
  const [showArriving, setShowArriving] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  // Through a ref so the unmount effect below can stay dependency-free: given
  // `onClosed` in its dependency list, a caller passing an inline function would
  // make it fire on every render instead of once at the end.
  const closedRef = useRef(onClosed);
  // Updated in an effect rather than assigned during render. A ref written
  // while rendering is written again if React discards and replays that render,
  // and the value is not the one the committed tree is holding -- so the rule
  // against it is not pedantry even where, as here, the write happens to be
  // idempotent. No dependency array: it has to track the latest prop, and the
  // cost of running after every render is one assignment.
  useEffect(() => {
    closedRef.current = onClosed;
  });
  useEffect(() => () => closedRef.current?.(), []);

  /*
   * Stopping the server has to happen however the dialog goes, and whether it
   * *should* stop is not this side's decision.
   *
   * `close` is only one of the ways out. Opening the Quick Access panel
   * dismisses every modal this plugin has open (see index.tsx), and that path
   * calls Steam's own `Close` on the handle rather than anything in here -- so
   * for a while the two disagreed, and a dialog dismissed from outside left an
   * idle server standing until its own timeout swept it up.
   *
   * The condition used to be evaluated here, against the last polled status.
   * That status is up to a few seconds old, so closing the dialog in the second
   * after sending a file read "nothing is uploading" from a snapshot taken
   * before the upload began -- and stopped the server on top of a transfer that
   * had already started. The sending device went on showing progress into a
   * socket that was closing. `stop_file_server_if_idle` asks the backend, which
   * reads what is in flight under the same lock the upload handlers write it
   * with.
   */
  // So a dismissal that already asked does not ask again on the way out. Not
  // merely wasteful: the second call would race a server the user has since
  // restarted from the panel.
  const stoppedRef = useRef(false);

  const stopIfIdle = useCallback(async () => {
    if (stoppedRef.current) return;
    stoppedRef.current = true;
    try {
      await stopFileServerIfIdle();
    } catch (stopError) {
      logError("could not stop the file server", stopError);
    }
  }, []);

  useEffect(() => () => void stopIfIdle(), [stopIfIdle]);

  useEffect(() => {
    getSettings()
      .then((loaded) => setRemember(Boolean(loaded.transfer_remember)))
      .catch(() => undefined);
  }, []);

  // Resolved before the status load can seed `dir`, so the firmware folder wins
  // over whatever the server was last pointed at.
  useEffect(() => {
    if (purpose !== "firmware") return;
    firmwareDir()
      .then((result) => setDir((current) => result.path || current))
      .catch(() => undefined);
  }, [purpose]);

  const load = useCallback(async () => {
    let received: string[] = [];
    try {
      const result = await fileServerStatus();
      setStatus(result);
      setDir((current) => current || result.target_dir || result.suggested_dir || "");
      received = (result.received ?? []).map((file) => file.name);
    } catch (loadError) {
      logError("could not read file server status", loadError);
    }
    if (purpose === "roms" && received.length) {
      try {
        const matches = await firmwareMatches(received);
        setInboxFirmware(
          Object.fromEntries(
            Object.entries(matches ?? {}).map(([name, match]) => [
              name,
              {
                entryId: match.entry_id,
                emulatorName: match.emulator,
                requirement: match.requirement,
                guiInstall: match.gui_install,
                prompt: match.prompt,
                unrecognised: Boolean(match.unrecognised),
              },
            ]),
          ),
        );
      } catch (matchError) {
        logError("could not match sent files to firmware", matchError);
      }
    }
    // What each arrival is actually for. Only on a firmware send: on a ROM send
    // nothing here installs anything, and the call would be asking the backend
    // a question with no bearing on the dialog.
    //
    // A failure is not allowed to cost the transfer. Not knowing which
    // requirement a file belongs to loses the Install button; not knowing the
    // server is running loses the QR code, which is the dialog's whole job.
    if (purpose === "firmware") {
      try {
        setFirmware(await firmwareStatus());
      } catch (reportError) {
        logError("could not read firmware status", reportError);
      }
    }
  }, [purpose]);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll only while running: that is the only time anything changes on its own.
  const active = (status?.uploading ?? 0) > 0;
  useEffect(() => {
    if (!status?.running) {
      window.clearInterval(timer.current);
      return;
    }
    timer.current = window.setInterval(() => void load(), active ? ACTIVE_POLL_MS : POLL_MS);
    return () => window.clearInterval(timer.current);
  }, [status?.running, active, load]);

  const pickDir = useCallback(async () => {
    try {
      const picked = await openFilePicker(
        FileSelectionType.FOLDER,
        dir || status?.suggested_dir || status?.target_dir || "/",
        false,
        true,
        undefined,
        undefined,
        false,
        true,
      );
      const path = picked?.realpath || picked?.path || "";
      if (path) setDir(path);
    } catch (pickError) {
      if (!String(pickError ?? "").toLowerCase().includes("cancel")) {
        logError("folder picker failed", pickError);
      }
    }
  }, [dir, status?.suggested_dir, status?.target_dir]);

  const start = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const result = await startFileServer(dir);
      if (!result.ok) {
        setError(result.error ?? "Could not start the server.");
        return;
      }
      await load();
    } catch (startError) {
      logError("could not start file server", startError);
      setError("Could not start the server.");
    } finally {
      setBusy(false);
    }
  }, [dir, load]);

  /**
   * Dismiss, and stop the server on the way out.
   *
   * One button rather than two: a separate "Stop receiving" was redundant, since
   * nobody wants the server left listening once they are done reading the code off
   * the screen. A listening socket should not outlive the window that opened it.
   *
   * Unless something is still arriving -- dismissing a dialog you were only using
   * to read a code must not kill a multi-gigabyte transfer. It stops on its own
   * once idle.
   */
  const close = useCallback(async () => {
    await stopIfIdle();
    // Nothing is announced when a transfer is left running. A toast here was
    // measured on the device as unreadable: the Quick Access panel slides in over
    // the same corner as the dialog closes, so it was occluded before it could be
    // read. The panel it was occluded by is now the answer -- TransferStatusPanel
    // sits at the top of it with the live progress, for as long as the transfer
    // lasts, which is both more visible and true for longer than a toast.
    closeModal?.();
  }, [stopIfIdle, closeModal]);

  /**
   * Turn the durable link on or off.
   *
   * Restarted when the server is already up, because the setting *is* the
   * address: leaving it running would show the old link beside a toggle claiming
   * the new behaviour, and the QR code on screen would be the one that is about
   * to stop working.
   */
  const changeRemember = useCallback(
    async (next: boolean) => {
      setRemember(next);
      setBusy(true);
      try {
        await setSettings({ transfer_remember: next });
        // The restart is only there to hand out a link of the new kind, and it
        // is not worth a transfer: with something arriving the setting is saved
        // and takes effect the next time receiving starts, which is what the
        // dialog promised before the press.
        const live =
          (status?.uploading ?? 0) > 0 ||
          (status?.uploads?.length ?? 0) > 0 ||
          (status?.paused ?? 0) > 0;
        if (status?.running && !live) {
          await stopFileServer();
          await startFileServer(status.target_dir || dir);
        }
        await load();
      } catch (rememberError) {
        logError("could not change the remembered link", rememberError);
        setError("Could not change that setting.");
      } finally {
        setBusy(false);
      }
    },
    [
      status?.running,
      status?.target_dir,
      status?.uploading,
      status?.uploads?.length,
      status?.paused,
      dir,
      load,
    ],
  );

  /** Invalidate every saved link, and hand out a new one. */
  const resetLink = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const result = await resetTransferLink();
      if (!result.ok) {
        setError(result.error ?? "Could not reset the link.");
        return;
      }
      await load();
      toaster.toast({
        title: "Transfer link reset",
        body: "Saved bookmarks no longer work. Scan or type the new one to pair again.",
      });
    } catch (resetError) {
      logError("could not reset the transfer link", resetError);
      setError("Could not reset the link.");
    } finally {
      setBusy(false);
    }
  }, [load]);

  /**
   * Ask before invalidating every saved link.
   *
   * It is the one control here that reaches devices which are not in the room.
   * The link *is* the credential -- there is nothing per-device to revoke, so
   * this is all or nothing -- and a phone that bookmarked it simply stops
   * working, with nothing on this screen to say which phones those were.
   *
   * The tell that it wanted asking: the toast afterwards already explains what
   * broke. If the consequence needs a sentence, it needed the sentence first.
   *
   * Recoverable, and the dialog says so: re-pairing is scanning the code again.
   * That is why this warns rather than demanding the emphasis a deletion gets.
   */
  const confirmResetLink = useCallback(() => {
    openModal(
      <ConfirmModal
        strTitle="Reset the transfer link?"
        strOKButtonText="Reset link"
        bDestructiveWarning
        onOK={() => void resetLink()}
        strDescription={
          <div style={DANGER_TEXT}>
            Every device that bookmarked this link stops being able to reach the
            {device()}, and there is no way to undo it or to reset only one of them.
            Pairing again is scanning the code, the same as the first time.
          </div>
        }
      />,
    );
    // `resetLink` is stable, and listing it here would rebuild this callback on
    // every render that touches `load`.
  }, [resetLink]);

  /**
   * Abandon a transfer.
   *
   * No confirmation step: this is the ordinary "stop this download" gesture, and
   * the row it sits on is showing the transfer it stops. The half-written file
   * goes with it, which is the point -- nothing can resume an upload, so keeping
   * it would leave a dead .uploading file in the folder the ROM picker opens on.
   */
  const abandon = useCallback(
    async (uploadId: number) => {
      try {
        setStatus(await cancelUpload(uploadId) as FileServerStatus);
      } catch (cancelError) {
        logError("could not cancel the upload", cancelError);
        // Fall back to a plain read, so the row reflects reality either way.
        void load();
      }
    },
    [load],
  );

  /**
   * Take a received file into the add flow.
   *
   * The selection lands in the shared draft, so dismissing this modal reveals the
   * panel with the game already probed and its artwork resolved.
   */
  /**
   * Open the review on some received files. Every dialog of ours closes first:
   * Steam re-reveals each modal as the one above it dismisses, so one left
   * underneath would come back over the review.
   */
  const review = useCallback(
    (files: BatchFile[]) => {
      resumeOrStartBatch(files);
      void close();
      closeOpenModals();
      openModal(<BatchImportModal />);
    },
    [close],
  );

  /**
   * Take a received file into the review, the same screen fifty go through.
   * Whether its discs are one game is asked there, where they are listed.
   */
  const use = useCallback(
    (path: string, name: string, single = false) => review([{ path, name, single }]),
    [review],
  );

  /**
   * Put an arrival into the game it belongs to, rather than making a new entry.
   *
   * The row already names that game, so the press is not a guess -- but merging
   * is never implied here either, and *Its own entry* drops into the ordinary
   * add flow. The backend files the disc, writes or extends the playlist and
   * repoints the shortcut; the only part Steam has to be told is where the
   * launcher moved to.
   */
  const joinDisc = useCallback(
    async (path: string, name: string, target: { app_id: number; title: string }) => {
      const choice = await confirmJoinDisc(target.title, name);
      // Backing out does nothing at all. Adding it as its own entry is a thing
      // this can do, so it cannot also be what dismissing means.
      if (choice === "cancel") return;
      if (choice === "single") {
        // Carried, not asked again: the siblings of this disc may be waiting
        // beside it, and the review would offer them as one game next.
        use(path, name, true);
        return;
      }
      setBusy(true);
      try {
        const result = await joinDiscToGame(target.app_id, path);
        if (!result.ok) {
          showFailure("Could not add the disc", result.error);
          return;
        }
        // Only when the launcher moved. Its filename embeds a hash of the ROM
        // path, so repointing at the playlist relocates it.
        if (result.launcher_changed && result.exe) {
          repointShortcut(target.app_id, result.exe);
        }
        toaster.toast({ title: "Added to " + target.title, body: name });
        await load();
      } catch (error) {
        logError("could not add a disc to a game", error);
        showFailure("Could not add the disc", error);
      } finally {
        setBusy(false);
      }
    },
    [load, use],
  );

  /**
   * Put what has arrived where the emulator reads it, without leaving.
   *
   * The row that opened this dialog can do the same thing, and having to close
   * the dialog, find that row again and press a second button is a step that
   * exists only because the two were built separately. The dialog stays open:
   * a requirement can want more than one file, and xemu wants three.
   *
   * Installs the requirement rather than the one file the button sits on --
   * that is what the backend does, and it is why the result is reported by
   * count instead of by the name that was pressed. Saying "mcpx.bin installed"
   * while quietly moving the other two would be a lie in the safe direction,
   * which is still a lie.
   */
  /**
   * The requirement a given arrival satisfies.
   *
   * The file's own, not the one whose Send button opened the dialog — those
   * agree only for the first file sent, which is why xemu's second dump used to
   * run the first one's requirement and report that nothing matched it.
   *
   * `installInto` remains the fallback for the moment before the report has
   * loaded, and for a file the backend does not recognise at all: the dialog
   * was opened from a row that wanted something, so offering that row's
   * requirement is a better guess than offering nothing.
   */
  const matchFor = useCallback(
    (name: string): RequirementMatch | undefined =>
      requirementForFile(firmware, name) ??
      inboxFirmware[name] ??
      (installInto
        ? {
            entryId: installInto.entryId,
            emulatorName: "",
            requirement: installInto.requirement,
            guiInstall: false,
            prompt: "",
          }
        : undefined),
    [firmware, inboxFirmware, installInto],
  );

  // A PS3 licence sent on its own. Refusals are a dialog, as for an update: the
  // list is about to be looked at again, and a corner toast goes unseen.
  const install = useCallback(
    async (name: string) => {
      const match = matchFor(name);
      if (!match) return;
      const { entryId, requirement } = match;

      if (match.unrecognised && !(await confirmUnknownDump([name], requirement))) {
        return;
      }

      setBusy(true);
      setError("");
      try {
        // Arrived among the ROMs: every install reads the firmware folder, so
        // the file goes there first and then takes the same path.
        if (inboxFirmware[name] && !requirementForFile(firmware, name)) {
          let moved = await moveToFirmware(name);
          // A different file of the same name is already waiting there. Only
          // the user knows which dump is the right one, so ask; an identical
          // one never gets here, the backend just drops the spare.
          if (!moved.ok && moved.exists) {
            const replace = await new Promise<boolean>((resolve) =>
              openModal(
                <ConfirmModal
                  strTitle="Replace the waiting file?"
                  strDescription={`A different ${name} is already in the firmware folder, not yet installed. Replace it with the one you just sent?`}
                  strOKButtonText="Replace"
                  onOK={() => resolve(true)}
                  onCancel={() => resolve(false)}
                />,
              ),
            );
            if (!replace) return;
            moved = await moveToFirmware(name, true);
          }
          if (!moved.ok) {
            setError(moved.error ?? "Could not move that file.");
            return;
          }
        }
        // Some requirements are not a copy at all: the emulator will only take
        // the file through its own window. Falling through to the copy path
        // returned that requirement's instructions *as an error*, which read
        // as the plugin refusing to do what it was describing.
        if (match.guiInstall) {
          const started = await installThroughEmulator(
            entryId,
            match.emulatorName,
            requirement,
            match.prompt,
          );
          /*
           * This one dismisses the dialog, and only this one.
           *
           * The rule is the kind of install, not the emulator: a copy is
           * instant and local, and a requirement can want several files -- xemu
           * wants three -- so staying open is right for those and is why it
           * does. An install through the emulator's own window is not that. It
           * launches a game through Steam and takes the screen for minutes,
           * with this dialog left drawn over the top of it, and the file server
           * still listening the whole time because `close` is what stops it.
           *
           * Only once it has actually started. A prepare that failed, or a
           * Steam that would not launch it, has just put a toast on screen and
           * left something to retry -- closing over that would take the retry
           * away along with the reason.
           *
           * This is the narrow form of a wider question: every action in this
           * list is a one-shot hand-off attached to a list that is plural, and
           * that is what makes each of them want its own rule. Worth solving
           * properly rather than growing a second exception here.
           */
          if (started) {
            await close();
            return;
          }
          await load();
          return;
        }

        const result = await installFirmware(entryId, requirement);
        if (!result.ok) {
          setError(result.error ?? "Could not install that file.");
          return;
        }
        const moved = result.copied?.length ?? 0;
        const kept = result.kept?.length ?? 0;
        toaster.toast({
          title: `${requirement} installed`,
          body: kept
            ? `${moved} file(s) moved into place; ${kept} already there and left alone.`
            : `${moved} file(s) moved into place.`,
        });
        await load();
      } catch (installError) {
        logError("could not install firmware", installError);
        setError("Could not install that file.");
      } finally {
        setBusy(false);
      }
    },
    [matchFor, inboxFirmware, firmware, load, close],
  );

  const running = Boolean(status?.running);
  const received = status?.received ?? [];
  /*
   * One row per game, not per file. A CD rip is a sheet and a dozen tracks, and
   * listed flat each track got its own Add -- which makes a Steam entry out of
   * raw sectors. The count above the list still counts files, so it still says
   * what arrived; see receivedGroups.
   */
  // Plainly, not memoised: the list is capped at a hundred names and the poll
  // hands back a new array every few seconds anyway, so a memo would recompute
  // on the renders that matter and only bind the two together.
  const groups = groupReceived(received);
  // Licence keys have nothing to do on their own: they go in with their game.
  // One entry for all of them, so they do not crowd the files that do.
  const keys = groups.filter(({ file }) => file.licence_key);
  const shown = groups.filter(({ file }) => !file.licence_key);
  const taken = status?.licences_taken ?? [];
  // What Add all takes: every row, each as what it is.
  const everything = batchInputs(groups, purpose, (name) => Boolean(matchFor(name)));
  const stopped = status?.stopped ?? [];
  const uploads = status?.uploads ?? [];
  const arriving = summariseUploads(uploads);
  /**
   * Something is moving, or waiting to move again.
   *
   * What the trusted-devices change must not interrupt: the restart it does is
   * only there to reissue the link, and `stop_file_server` stops whatever is
   * happening. A paused transfer counts -- it is between attempts, not over,
   * and restarting the server is the end of it.
   */
  const transferLive = uploads.length > 0 || (status?.paused ?? 0) > 0;
  // See the fold below. `received` counts the folder rather than this session,
  // which is the point: a file sent yesterday and never added is still the
  // reason you are looking at this dialog rather than at a QR code.
  const codeFolded = received.length > 0 || uploads.length > 0
    || (status?.paused ?? 0) > 0 || (status?.licences_taken ?? []).length > 0;

  // ModalRoot gets our handler, not the raw one, so dismissing with B stops the
  // server too rather than leaving it listening behind a closed dialog.
  return (
    <ModalRoot closeModal={() => void close()} bAllowFullSize>
      {/* Injected here as well as in the panels: the rule is scoped to a class,
          not global, and a modal renders outside whichever panel opened it. */}
      <style>{DANGER_CSS}</style>
      <Focusable style={SHELL}>
      {/* Matches the button that opens it. The heading and the button used to
          use different words for the same thing, so arriving here read as
          having gone somewhere else. */}
      <div style={{ fontSize: "18px", fontWeight: 600 }}>
        Send from a phone or computer
      </div>

      {/* Shown while sending, not only in the panel that opened this: the
          filenames are the thing the sender needs in front of them at the
          moment they pick a file, and renaming afterwards means sending twice. */}
      {expecting.length > 0 && (
        <div style={{ ...MUTED, marginBottom: "8px" }}>
          {expecting.map((item) => (
            <div key={item.label}>
              <b>{item.label}</b> — {item.expects}
            </div>
          ))}
        </div>
      )}

      <Focusable style={{ ...COLUMN, flex: "0 0 auto" }}>
        {!running && (
          <>
            <div style={MUTED}>
              Starts a small upload page on your local network. Scan the QR code with a
              camera, or open the short address on a computer and type the code shown.
            </div>
            {/* Start leads; changing the folder is the exception, so they share a
                row rather than taking one each. */}
            <Focusable style={{ display: "flex", gap: "8px" }}>
              <DialogButton
                onClick={() => void start()}
                disabled={busy || !dir}
                style={{ flex: 2 }}
              >
                {busy ? "Starting..." : "Start receiving"}
              </DialogButton>
              <DialogButton onClick={() => void pickDir()} disabled={busy} style={{ flex: 1 }}>
                Change folder
              </DialogButton>
            </Focusable>
            <div style={MUTED}>{dir || "Choose a folder"}</div>
          </>
        )}

        {/*
          * The code folds away once there is something else to look at.
          *
          * It is 190px of QR plus the address and the six digits, and it is
          * read exactly once -- after that the dialog is about what is arriving
          * and what has arrived, and the thing you came back for is below the
          * fold. Folded on "a transfer is in flight, or files are waiting",
          * rather than on a device having connected: coming back to the dialog
          * to add what arrived is the case this is for, and by then the
          * connection is long over.
          *
          * Never one-way, and never sticky. Sending from a second device is
          * ordinary, so **Show QR** is always there, and an empty list with
          * nothing arriving leaves it open -- which is exactly when the dialog
          * was opened to scan something.
          */}
        {running && status && codeFolded && (
          <HandoffCode
            url={status.url}
            shortUrl={status.short_url}
            pin={status.pin}
            pinLocked={status.pin_locked}
            compact
          >
            {/* Over the top, not in place. Expanding here put the dialog
                back the way it was with nothing to press to undo it; a modal
                gives B a job and leaves this dialog as it was found. One
                button, because what it opens carries the square and the
                settings both -- the whole of what folding put away. */}
            <DialogButton
              onClick={() =>
                openModal(
                  <TransferCodeModal
                    url={status.url}
                    shortUrl={status.short_url}
                    pin={status.pin}
                    pinLocked={status.pin_locked}
                    targetDir={status.target_dir}
                    idleMinutes={Math.round(status.idle_timeout / 60)}
                    remember={remember}
                    onRemember={(next) => void changeRemember(next)}
                    deferred={transferLive}
                    busy={busy}
                  />,
                )
              }
              style={ICON_BUTTON_WIDE}
            >
              QR code
            </DialogButton>
          </HandoffCode>
        )}

        {/* The one thing folding would otherwise lose, and only while it
            matters. Close reads like it cancels, and a transfer running is
            exactly when somebody wants to put the Deck down. */}
        {running && codeFolded && uploads.length > 0 && (
          <div style={MUTED}>Closing this is fine — transfers keep going.</div>
        )}

        {running && status && !codeFolded && (
          <HandoffCode
            url={status.url}
            shortUrl={status.short_url}
            pin={status.pin}
            pinLocked={status.pin_locked}
          >
            {/* Worth saying at all because the Close button reads like it
                cancels. It does not, and a transfer still running is exactly
                when someone wants to put the Deck down. */}
            Saving into {status.target_dir}. Stops after{" "}
            {Math.round(status.idle_timeout / 60)} min idle — closing this is fine,
            transfers keep going.
          </HandoffCode>
        )}

        {error && <div style={{ color: "#e35d5d", fontSize: "13px" }}>{error}</div>}

        {/* A transfer that lost its connection, waiting for the sender to carry
            on. Said here as well as in the panel because this is the screen with
            the Done button on it, and "nothing is arriving" is what somebody
            reads just before pressing it -- which would end the transfer they
            are waiting for. */}
        {uploads.length === 0 && (status?.paused ?? 0) > 0 && (
          <div style={NOTICE}>
            <div style={{ fontWeight: 600 }}>
              {status?.paused === 1 ? "A transfer is paused" : `${status?.paused} transfers are paused`}
            </div>
            <div style={{ opacity: 0.85 }}>
              {status?.paused === 1
                ? "It carries on where it left off when the sender reconnects. Closing this does not stop it."
                : "They carry on where they left off when the sender reconnects. Closing this does not stop them."}
            </div>
          </div>
        )}

        {/* Above the received list, because this is the thing changing. Until
            this existed a multi-gigabyte ROM produced no sign of life at all --
            a file only appeared once it had finished and been renamed into
            place, so a long transfer and a dead connection looked identical. */}
        {/*
          * One line for the lot, with the rows a press away.
          *
          * Two lines per file was already the compact version, and it is still
          * 70px each -- three files arriving is 210px of bars above the list,
          * at exactly the moment the list is what the dialog is for. The
          * summary is what somebody glancing at this wants: is it moving, and
          * how far. Cancelling one of several is the reason **Details** exists,
          * and it is rare enough to be a press.
          */}
        {uploads.length > 0 && !showArriving && (
          <Focusable style={{ ...COLUMN, gap: "4px" }}>
            <Focusable style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <div style={{ flex: 1, minWidth: 0 }}>
                {arriving.files === 1 ? "1 file" : `${arriving.files} files`}
                {" · "}
                {Math.round(arriving.fraction * 100)}%
                {" · "}
                {humanSize(arriving.received)} of {humanSize(arriving.total)}
              </div>
              <DialogButton onClick={() => setShowArriving(true)} style={ICON_BUTTON_WIDE}>
                Details
              </DialogButton>
            </Focusable>
            <ProgressBar fraction={arriving.fraction} />
          </Focusable>
        )}

        {uploads.length > 0 && showArriving && (
          <div style={{ ...COLUMN, gap: "8px" }}>
            <Focusable style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <div style={{ fontWeight: 600, flex: 1 }}>Arriving</div>
              <DialogButton onClick={() => setShowArriving(false)} style={ICON_BUTTON_WIDE}>
                Hide
              </DialogButton>
            </Focusable>
            {/* Two lines per file, not three: name and size share a row with the
                button, and the bar gets the row under it. Three rows each meant
                two simultaneous uploads could push the dialog into scrolling,
                which is the one thing a glance-and-scan dialog must not do. */}
            {uploads.map((file) => (
              <Focusable key={file.id} style={{ ...COLUMN, gap: "4px" }}>
                <Focusable
                  style={{ display: "flex", alignItems: "center", gap: "10px" }}
                >
                  <FileName name={file.name} style={{ flex: 1 }} />
                  <div style={{ ...MUTED, whiteSpace: "nowrap" }}>
                    {file.cancelled
                      ? "Cancelling..."
                      : `${humanSize(file.received)} of ${humanSize(file.total)}`}
                  </div>
                  <div className={DANGER_CLASS}>
                    <DialogButton
                      onClick={() => void abandon(file.id)}
                      disabled={file.cancelled}
                      style={ICON_BUTTON_WIDE}
                    >
                      Cancel
                    </DialogButton>
                  </div>
                </Focusable>
                <ProgressBar fraction={file.total > 0 ? file.received / file.total : 0} />
              </Focusable>
            ))}
          </div>
        )}

        {(!running || !codeFolded) && (
          <TrustedDevices
            remember={remember}
            onChange={(next) => void changeRemember(next)}
            busy={busy}
            deferred={transferLive}
          />
        )}
      </Focusable>

      {/* The only thing that scrolls, and it takes whatever the head and the
          foot leave. It was 22vh of a dialog that also scrolled. */}
      <ScrollList style={SCROLLER}>
        {/* Half-sent files nobody is sending: cancelled, or interrupted and not
            picked up again. Kept so choosing the file again carries on, which
            made them invisible -- the list skips half-files, and the only way
            to be rid of one was to wait for the next server session. A heading
            of their own, so Received still counts only finished files. */}
        {stopped.length > 0 && (
          <div style={{ ...COLUMN, gap: "6px" }}>
            <div>
              <div style={{ fontWeight: 600 }}>Stopped ({stopped.length})</div>
              {/* Said once for the group: nothing else on this screen tells you a
                  cancel kept what arrived, so the bin reads as the only way on. */}
              {/* "While this stays open" is the load-bearing half: closing the
                  dialog lets the server stop, and starting it again clears
                  what a cancelled transfer left. */}
              <div style={MUTED}>
                Resume it from the page that sent it while this stays open, or send
                the same file again.
              </div>
            </div>
            <ScrollList style={RECEIVED}>
              {stopped.map((file) => (
                <Focusable
                  key={file.partial}
                  style={{ display: "flex", alignItems: "center", gap: "10px" }}
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <FileName name={file.name} />
                    <div style={MUTED}>
                      {file.total > 0
                        ? `${file.cancelled ? "Cancelled" : "Stopped"} at ${Math.floor((file.received / file.total) * 100)}% · ${humanSize(file.received)} of ${humanSize(file.total)}`
                        : `${file.cancelled ? "Cancelled" : "Stopped"} · ${humanSize(file.received)} sent`}
                    </div>
                  </div>
                  <div className={DANGER_CLASS}>
                    <DialogButton
                      onClick={() =>
                        confirmDiscardTransfer(
                          { name: file.name, size: file.received },
                          load,
                          { partial: file.partial },
                        )
                      }
                      style={ICON_BUTTON}
                      onOKActionDescription="Delete"
                    >
                      <FaTrash />
                    </DialogButton>
                  </div>
                </Focusable>
              ))}
            </ScrollList>
          </div>
        )}

        {(received.length > 0 || taken.length > 0) && (
          <div style={{ ...COLUMN, gap: "6px" }}>
            <Focusable
              flow-children="row"
              style={{ display: "flex", alignItems: "center", gap: "10px" }}
            >
              <div style={{ fontWeight: 600, flex: 1 }}>Received{received.length ? ` (${received.length})` : ""}</div>
              {/* Only with two or more rows: one file is its own row's
                  button, and keys go in with their game. */}
              {shown.length >= 2 && (
                <DialogButton
                  disabled={busy}
                  onClick={() => review(everything)}
                  style={ICON_BUTTON_WIDE}
                >
                  {/* Not a count: the review decides what gets added, and the
                      ellipsis is Steam's mark for a dialog that follows. */}
                  Add all…
                </DialogButton>
              )}
            </Focusable>
            <ScrollList style={RECEIVED}>
              {shown.map(({ file, tracks, size, discs, title, brought }, index) => (
                <Focusable
                  key={file.path}
                  style={{ display: "flex", alignItems: "center", gap: "10px" }}
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <FileName name={title ?? file.name} />
                    <div style={MUTED}>
                      {/* The set, not the two kilobytes of text naming it --
                          the size a reader checks against what they sent, and
                          what deleting the row costs. */}
                      {humanSize(size)}
                      {/* What the sender said it is, from the upload page. */}
                      {file.platform
                        ? ` · for ${file.platform}`
                        : ""}
                      {discs
                        ? ` · ${discs.length} discs`
                        : tracks.length > 0
                          ? ` · ${ownedCount(file.name, tracks.length)}`
                          : ""}
                      {brought?.length ? ` · ${broughtSummary(brought)}` : ""}
                      {/* Which game, said here rather than on the button. The
                          subtitle has the whole row, so a long title costs
                          nothing; a button carrying one shrinks the filename
                          beside it and then ellipsizes the title anyway. */}
                      {file.disc_for
                        ? ` · disc ${file.disc_for.disc} of ${file.disc_for.title}`
                        : ""}
                      {file.game_content
                        ? ` · ${file.game_content.label}` +
                          (file.game_content.app_id ? ` for ${file.game_content.title}` : "")
                        : ""}
                    </div>
                  </div>
                  {/* Before the action, because it is about the row rather
                      than a second thing to do with it -- and folding twelve
                      rows away raises "did the rest arrive?", which nothing
                      else here can answer. Only on a row that folded some. */}
                  {(tracks.length > 0 || Boolean(brought?.length)) && (
                    <DialogButton
                      onClick={() =>
                        openModal(
                          <DiscTracksModal
                            playlist={title ?? file.name}
                            tracks={discs || brought?.length ? [file, ...tracks, ...(brought ?? [])] : tracks}
                            set={Boolean(discs)}
                            brought={Boolean(brought?.length)}
                          />,
                        )
                      }
                      style={ICON_BUTTON}
                      onOKActionDescription="Show files"
                    >
                      <FaListUl />
                    </DialogButton>
                  )}
                  {/* What the file is for decides the button. A BIOS offered
                      "Add" was being offered the ROM add flow, which would have
                      made a Steam entry out of a firmware dump. */}
                  {file.name.endsWith(DEFINITION_SUFFIX) ? (
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      onClick={() => importDefinition(file.name, load)}
                      style={ICON_BUTTON_WIDE}
                    >
                      Import
                    </DialogButton>
                  ) : matchFor(file.name) ? (
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      disabled={busy}
                      onClick={() => void install(file.name)}
                      style={ICON_BUTTON_WIDE}
                    >
                      Install
                    </DialogButton>
                  ) : file.game_content ? (
                    // A Switch update or DLC names the game it is for, so this
                    // installs straight into that game -- the same Install a
                    // BIOS row has, and never Add, which would make a Steam
                    // entry out of something that is not a game. Offered even
                    // when that game is not in the library: pressing it says so.
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      disabled={busy}
                      onClick={() => {
                        setBusy(true);
                        void installContentFor(file.game_content!, file.path).finally(() => {
                          setBusy(false);
                          void load();
                        });
                      }}
                      style={ICON_BUTTON_WIDE}
                    >
                      Install
                    </DialogButton>
                  ) : PATCH_SUFFIXES.some((one) =>
                      file.name.toLowerCase().endsWith(one),
                    ) ? (
                    // Not "Add": a patch is not a game, and the add flow would
                    // make a Steam entry out of one. Install, like an update --
                    // but a patch does not say which game it is for, so the
                    // button asks first.
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      disabled={busy}
                      onClick={() => openPatchInstall(file.path, file.name, () => void load())}
                      style={ICON_BUTTON_WIDE}
                    >
                      Install
                    </DialogButton>
                  ) : purpose === "firmware" ? (
                    // A firmware send with no requirement named -- nothing to
                    // install it into from here, so it says where it went
                    // rather than offering an action that would be wrong.
                    <div style={MUTED}>In the firmware folder</div>
                  ) : purpose === "backup" ? (
                    // The action, not a sentence about where the file went --
                    // the same shape Import and Install have above. A save
                    // backup is not a game, so Add would make a Steam entry out
                    // of somebody's save files; Restore is what it is for, and
                    // it lands on the same screen the Library tab opens.
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      onClick={() => {
                        // The dialog goes first. Steam re-reveals each modal as
                        // the one above it dismisses, so leaving this underneath
                        // would put the transfer list back over the restore
                        // screen afterwards -- see modalStack.
                        closeModal?.();
                        (onRestore ?? openRestoreSaves)();
                      }}
                      style={ICON_BUTTON_WIDE}
                    >
                      Restore
                    </DialogButton>
                  ) : file.disc_for ? (
                    // A disc of a game already in the library. Plain "Add"
                    // here is the press that makes a second entry with the same
                    // name, and the row knows better -- so the button says so,
                    // and the subtitle above says which game. The name is not
                    // on the button because a button carrying one shrinks the
                    // filename beside it and ellipsizes the title regardless.
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      disabled={busy}
                      onClick={() =>
                        void joinDisc(file.path, file.name, file.disc_for!)
                      }
                      style={ICON_BUTTON_WIDE}
                    >
                      Add to game
                    </DialogButton>
                  ) : (
                    <DialogButton
                      autoFocus={codeFolded && index === 0}
                      // A set goes in whole; the review asks how.
                      onClick={() => brought?.length
                        ? review(batchInputs([{ file, tracks, size, discs, brought }], purpose,
                          (name) => Boolean(matchFor(name))))
                        : discs
                          ? review(discs.map((disc) => ({ path: disc.path, name: disc.name })))
                          : void use(file.path, file.name)}
                      style={ICON_BUTTON_WIDE}
                    >
                      Add
                    </DialogButton>
                  )}

                  {/* Last, and that is the whole of the reasoning: gamepad
                      focus enters a row from the left, so the first control is
                      the one a thumb lands on without aiming. Every other row
                      in this plugin already puts the destructive one at the end
                      -- edit before remove, register before forget -- and this
                      was briefly the exception.

                      Beside the action rather than instead of it: a file can be
                      both usable and unwanted, and until this existed the only
                      way out of the folder was to use it. */}
                  {purpose !== "backup" && (
                    <div className={DANGER_CLASS}>
                      <DialogButton
                        onClick={() =>
                          confirmDiscardTransfer(
                            {
                              name: file.name,
                              size,
                              owned: tracks.length,
                              also: [
                                ...(discs?.slice(1).map((disc) => disc.name) ?? []),
                                ...(brought ?? []).map((one) => one.name),
                              ],
                            },
                            load,
                          )
                        }
                        style={ICON_BUTTON}
                        onOKActionDescription="Delete"
                      >
                        <FaTrash />
                      </DialogButton>
                    </div>
                  )}
                </Focusable>
              ))}
              {/* Waiting keys and licences taken on arrival, one entry. A
                  taken one has left the folder, so it is said here for a
                  while or it looks like it never came. */}
              {(keys.length > 0 || taken.length > 0) && (
                <Focusable style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div>Licence keys</div>
                    <div style={MUTED}>{licenceSummary(keys.length, taken)}</div>
                  </div>
                  <DialogButton
                    onClick={() =>
                      openModal(
                        <LicenceKeysModal
                          keys={keys.map(({ file }) => file)}
                          taken={taken}
                          onChanged={() => void load()}
                        />,
                      )
                    }
                    style={ICON_BUTTON}
                    onOKActionDescription="Show keys"
                  >
                    <FaListUl />
                  </DialogButton>
                  <div className={DANGER_CLASS}>
                    <DialogButton
                      onClick={() => confirmDeleteKeys(keys.map(({ file }) => file), taken, () => void load())}
                      style={ICON_BUTTON}
                      onOKActionDescription="Delete"
                    >
                      <FaTrash />
                    </DialogButton>
                  </div>
                </Focusable>
              )}
            </ScrollList>
          </div>
        )}

      </ScrollList>

      {/* Pinned, so finishing never means scrolling past the list to find it. */}
      <Focusable style={{ ...COLUMN, flex: "0 0 auto" }}>
        {/* One row, the same shape as Start receiving / Change folder above.
            Reset is conditional and secondary, so it takes the narrow half and
            leaves twice the width to the button everyone actually presses --
            rather than each taking a full row of its own. */}
        <Focusable style={{ display: "flex", gap: "8px" }}>
          <DialogButton
            onClick={() => void close()}
            disabled={busy}
            style={{ flex: 2, minWidth: "auto" }}
          >
            {running && (status?.uploading ?? 0) === 0 ? "Done" : "Close"}
          </DialogButton>
          {/* After the button everybody presses, not before it. Gamepad focus
              enters a row from the left, so the first control is the one a
              thumb lands on without aiming -- and this one revokes a credential
              on devices that are not in the room. Every other row in the plugin
              puts the destructive control last. */}
          {remember && (
            <div className={DANGER_CLASS} style={{ flex: 1, display: "flex" }}>
              <DialogButton
                onClick={confirmResetLink}
                disabled={busy}
                style={{ flex: 1, minWidth: "auto" }}
              >
                Reset link
              </DialogButton>
            </div>
          )}
        </Focusable>
      </Focusable>
      </Focusable>
    </ModalRoot>
  );
}
