import {
  ConfirmModal,
  DialogButton,
  Field,
  PanelSection,
  PanelSectionRow,
} from "./steamui";
import { toaster } from "./host";
import { Fragment, useCallback, useEffect, useState } from "react";
import {
  FaCheckCircle,
  FaDownload,
  FaExclamationTriangle,
  FaInfoCircle,
  FaTrash,
  FaUpload,
} from "react-icons/fa";

import {
  firmwareState,
  optionalSummary,
  STATE_COLOR,
  STATE_TITLE,
  type FirmwareRowState,
} from "./firmwareState";

import {
  deleteFirmware,
  tidyFirmware,
  fetchFirmware,
  firmwareDir,
  firmwareStatus,
  installFirmware,
  startFileServer,
  uninstallFirmware,
  type FirmwareReport,
  type FirmwareState,
} from "./backend";
import { humanSize, TransferModal } from "./TransferModal";
import { callWithRetry } from "./timeout";
import { installThroughEmulator } from "./firmwareInstall";
import { byName } from "./order";
import { OptionalFilesModal } from "./OptionalFilesModal";
import { confirmUnknownDump } from "./confirmUnknownDump";
import { openModal } from "./modalStack";
import { ICON_BUTTON, ICON_BUTTON_WIDE } from "./iconButton";
import { showFailure } from "./showFailure";
import { plural } from "./plural";
import { device } from "./device";

/** "Installed: 4.93", leaving out what the row's title already names. */
function withNames(state: string, title: string, names: string[]): string {
  const news = names.filter((name) => !title.includes(name));
  return news.length ? `${state}: ${news.join(", ")}` : `${state}.`;
}

/** The tick or the triangle, in the colour that state is drawn in. */
function StatusIcon({ state }: { state: FirmwareRowState }) {
  const Icon = state === "installed" ? FaCheckCircle : FaExclamationTriangle;
  return (
    <Icon
      title={STATE_TITLE[state]}
      style={{ color: STATE_COLOR[state], flexShrink: 0, fontSize: "15px" }}
    />
  );
}

/**
 * BIOS files and keys the user has to supply.
 *
 * Only emulators that are installed appear here — firmware for something not
 * installed is noise, and its destination folder would not exist to check.
 *
 * The section is deliberately blunt about the one thing this plugin cannot do:
 * these are dumps from the user's own hardware, so nothing is ever downloaded.
 * What it can do is remove every step after that — the file arrives over the
 * transfer flow and is put where the emulator reads it, with no file manager.
 */
interface Props {
  /**
   * Changes whenever an emulator is installed, removed or registered above.
   *
   * What belongs in this section is decided entirely by which emulators are
   * present, and that is decided in a different panel — so without a nudge,
   * installing RPCS3 added nothing here until the settings page was closed and
   * reopened. Which reads as the firmware step not existing.
   */
  reloadKey?: number;
  /** RetroArch's BIOS files alone, for its own tab; otherwise every other. */
  retroarch?: boolean;
  /** One emulator's requirements alone, without the section, for its dialog. */
  only?: string;
  /** Told each time the report is read, so a summary elsewhere keeps up. */
  onReport?: (report: FirmwareReport) => void;
}

export function FirmwarePanel({ reloadKey = 0, retroarch = false, only, onReport }: Props) {
  const [report, setReport] = useState<FirmwareReport | null>(null);
  const [busy, setBusy] = useState("");

  /*
   * Sweep first, then read.
   *
   * The one requirement installed through the emulator's own window has no
   * result to act on -- the emulator is opened as a Steam shortcut, asks the
   * user to confirm, and the plugin never hears how it went. The panel coming
   * back into view is the next moment the question can be asked at all, so it
   * is asked here, before the rows are drawn: otherwise the row renders with a
   * spent file still "waiting" and then rearranges itself under the user.
   *
   * A failure here is not allowed to cost the status read. Not knowing that a
   * file could have been tidied is untidiness; not knowing what is installed
   * is an empty panel.
   */
  const load = useCallback(() => {
    void callWithRetry(tidyFirmware)
      .then((result) => {
        const gone = result?.removed ?? [];
        if (gone.length) {
          toaster.toast({
            title: "Firmware file no longer needed",
            // Named rather than counted: a file disappearing from the transfer
            // folder with nothing said reads as the plugin having lost it.
            body: `${gone.join(", ")} is already installed, so it has been deleted.`,
          });
        }
      })
      .catch((error) => console.error("[deckyemu] could not tidy firmware", error))
      .finally(() => {
        callWithRetry(firmwareStatus)
          .then((read) => {
            setReport(read);
            onReport?.(read);
          })
          .catch((error) =>
            console.error("[deckyemu] could not read firmware status", error),
          );
      });
  }, [onReport]);

  useEffect(load, [load, reloadKey]);

  // Opened from the row that needs the file, so the dialog can say which one it
  // is waiting for; a single button at the bottom had no idea which of four
  // requirements the user was about to satisfy. Re-reads on dismiss, since the
  // point is that an arriving file turns "still needed" into "ready".
  const send = useCallback(
    (
      entryId: string,
      emulatorName: string,
      label: string,
      expects: string,
      // Absent for the optional-files line, which is not one requirement: the
      // dialog then goes by the name of whatever arrives.
      requirementName?: string,
    ) => {
      void (async () => {
        // Started before the dialog opens, like the ROM transfer does, so
        // there is nothing to press before sending. The ROM side gets away
        // with startFileServer("") -- the backend's default folder is the ROM
        // inbox -- which is exactly the folder a BIOS must not land in, so the
        // firmware folder is resolved and named instead.
        try {
          const where = await firmwareDir();
          const result = await startFileServer(where.path || "");
          if (!result.ok) {
            showFailure(
              "Could not start receiving",
              result.error ?? "You can try again from the dialog.",
            );
          }
        } catch (startError) {
          console.error("[deckyemu] could not start the file server", startError);
        }

        openModal(
          <TransferModal
            purpose="firmware"
            onClosed={load}
            // Named, so an arriving file can be put in place from the dialog
            // rather than sending the user back to this row to press install.
            installInto={
              requirementName ? { entryId, requirement: requirementName } : undefined
            }
            expecting={[{ label: `${emulatorName} — ${label}`, expects }]}
          />,
        );
      })();
    },
    [load],
  );

  const install = useCallback(
    (entryId: string, requirement: FirmwareState) => {
      setBusy(`${entryId}/${requirement.name}`);
      void (async () => {
        try {
          // What this press would put in place: the files waiting, or else the
          // one another emulator holds.
          const incoming = requirement.waiting.length
            ? requirement.waiting
            : (requirement.elsewhere ?? []).map((item) => item.name);
          const unknown = incoming.filter((name) =>
            (requirement.unrecognised ?? []).includes(name),
          );
          if (unknown.length && !(await confirmUnknownDump(unknown, requirement.name))) {
            return;
          }
          const result = await installFirmware(entryId, requirement.name);
          if (!result.ok) {
            showFailure("Could not install", result.error);
            return;
          }
          const moved = result.copied?.length ?? 0;
          const kept = result.kept?.length ?? 0;
          const shared = result.linked?.length ?? 0;
          toaster.toast({
            title: `${requirement.name} installed`,
            // An imported requirement was unpacked rather than copied, so what
            // to report is what the emulator produced — and that the file it
            // was given has been deleted, which the user would otherwise find
            // out by looking for it.
            body: requirement.imported
              ? `${(result.installed ?? []).join(", ")} is installed.` +
                (result.deleted?.length ? ` ${result.deleted.join(", ")} is no longer needed and has been deleted.` : "")
              : shared
                ? `${(result.linked ?? []).join(", ")} shared from ${(result.shared_from ?? []).join(", ")}, which keeps it too.`
                : kept
                  ? `${plural(moved, "file")} moved into place; ${kept} already there and left alone.`
                  : `${plural(moved, "file")} moved into place.`,
          });
          load();
        } finally {
          setBusy("");
        }
      })();
    },
    [load],
  );

  /**
   * The one prerequisite this plugin fetches rather than asks for.
   *
   * Everything else here is a dump from the user's own hardware and is never
   * downloaded — that is the whole reason the transfer flow exists. xemu's
   * hard disk image is an empty formatted disk published by xemu's own
   * project, and without it xemu will not start at all, so the alternative is
   * telling somebody in Game Mode to go and find a zip.
   */
  const fetchIt = useCallback(
    (entryId: string, requirement: FirmwareState) => {
      setBusy(`${entryId}/${requirement.name}`);
      void (async () => {
        try {
          const result = await fetchFirmware(entryId, requirement.name);
          if (!result.ok) {
            showFailure("Could not download", result.error);
            return;
          }
          toaster.toast({
            title: `${requirement.name} ready`,
            // Naming the setting is the point: the file being on disk is not
            // the same as the emulator knowing where it is.
            body: result.configured
              ? `Downloaded, and ${result.configured} now points at it.`
              : result.config_error || "Downloaded.",
          });
          load();
        } finally {
          setBusy("");
        }
      })();
    },
    [load],
  );

  /**
   * Hands the file to the emulator's own window, for the one requirement that
   * has no other route. The work is in `installThroughEmulator`, shared with
   * the transfer dialog — which offered the same button and did not have it.
   */
  const guiInstall = useCallback(
    (entryId: string, emulatorName: string, requirement: FirmwareState) => {
      const key = `${entryId}/${requirement.name}`;
      setBusy(key);
      void (async () => {
        try {
          await installThroughEmulator(
            entryId,
            emulatorName,
            requirement.name,
            requirement.prompt,
          );
        } finally {
          setBusy("");
        }
      })();
    },
    [],
  );

  /**
   * Throws away a file that has already been imported.
   *
   * An imported requirement — RPCS3's firmware, Vita3K's — is unpacked by the
   * emulator rather than moved, so the .PUP it came from stays in the transfer
   * folder afterwards, doing nothing at two hundred megabytes. It also made the
   * row offer to install what was already installed, since a file waiting is
   * how "there is something to install" is decided.
   */
  const discard = useCallback(
    (requirement: FirmwareState) => {
      const key = `discard/${requirement.name}`;
      setBusy(key);
      void (async () => {
        try {
          const result = await deleteFirmware(requirement.waiting);
          if (!result.ok) {
            showFailure("Could not delete", result.error);
            return;
          }
          toaster.toast({
            title: "Deleted",
            body: `${(result.removed ?? []).join(", ")} was already unpacked and is no longer needed.`,
          });
          load();
        } finally {
          setBusy("");
        }
      })();
    },
    [load],
  );

  // Deletes. Installing moved the file rather than copying it, so there is no
  // second copy and this is the end of it — which is not what a trash button
  // next to "In place" implies on its own, so the dialog says it outright.
  const confirmUninstall = useCallback(
    (entryId: string, emulatorName: string, requirement: FirmwareState) => {
      const foreign = requirement.foreign.length;
      const keptBy = requirement.kept_by ?? [];
      openModal(
        <ConfirmModal
          strTitle={`Remove ${requirement.name} from ${emulatorName}?`}
          strDescription={
            requirement.tree
              ? // Nothing was copied here, so there is no "you would have to
                // send it again". What the user is agreeing to is deleting
                // everything the emulator wrote, which is the only way back to
                // a firmware that installed badly — so it is worth offering,
                // and worth being plain about.
                `Everything ${emulatorName} unpacked from it will be deleted. ` +
                `Games and saves are kept — they are stored elsewhere. ` +
                (requirement.manual
                  ? // Ryujinx installs its own, so putting it back is not a
                    // button here and saying which step it is beats "install
                    // it again" from a panel that cannot.
                    requirement.manual
                  : requirement.fetchable
                    ? "Installing it again is one press: it is downloaded, not sent."
                    : "Installing it again means sending the file from another device.")
              : `${requirement.installed.join(", ")} will be deleted from ${requirement.dest}. ` +
                (keptBy.length
                  ? // Removing one name of a shared file leaves the other, so
                    // the warning about sending it again would be untrue.
                    `${keptBy.join(", ")} keeps its copy, so installing it here again is one press. `
                  : "There is no other copy — installing moved it — so you would have to send it " +
                    "from another device again. ") +
                (foreign
                  ? `${foreign} of these was not put there by DeckyEmu, so it may be a file you placed yourself. `
                  : "")
          }
          strOKButtonText="Remove"
          bDestructiveWarning
          onOK={() => {
            void (async () => {
              const result = await uninstallFirmware(entryId, requirement.name);
              if (!result.ok) {
                showFailure("Could not remove", result.error);
                return;
              }
              toaster.toast({
                title: `${requirement.name} removed`,
                body: result.freed
                  ? `${humanSize(result.freed)} recovered.`
                  : `${plural((result.removed?.length ?? 0) + (result.foreign?.length ?? 0), "file")} deleted.`,
              });
              load();
            })();
          }}
        />,
      );
    },
    [load],
  );

  // Nothing installed that wants firmware: say nothing at all rather than
  // showing an empty section.
  const groups = (report?.emulators ?? []).filter((emulator) =>
    only ? emulator.id === only : (emulator.id === "retroarch") === retroarch,
  );
  if (groups.length === 0) return null;

  /* Waiting and missing share the triangle as well as the colour: both mean
     this requirement is not met yet, and the row's own words say which of the
     two it is and what to press. A third symbol would be a thing to learn for a
     distinction already spelled out an inch to the right. */

  const Frame = only ? Fragment : PanelSection;
  return (
    <Frame {...(only ? {} : { title: retroarch ? "BIOS" : "BIOS and firmware" })}>
      {!only && (
        <PanelSectionRow>
          <Field description="Some systems need files only you can supply. They are never downloaded by this plugin — send one from another device and it is put where the emulator reads it." />
        </PanelSectionRow>
      )}

      {/* Grouped under the emulator, and in the same order as every other list
          of emulators in the plugin. Three of these ask for more than one file
          — xemu wants two dumps and a disk image — and repeating "xemu — " on
          every row spent the front of each label saying what the row above had
          already said. */}
      {[...groups].sort(byName).map((emulator) => (
        <div key={emulator.id}>
          {/* On RetroArch's own tab the tab already names it, and in an
              emulator's own dialog the title does. */}
          {!retroarch && !only && (
            <PanelSectionRow>
              <div style={{ fontWeight: 600, padding: "10px 0 2px" }}>{emulator.name}</div>
            </PanelSectionRow>
          )}

          {/* Files a core in use could read and does not need. One line
              rather than a row each: as rows they were a column of warnings
              about nothing. First in the group, because it is the one line
              that is always there while rows come and go with what is sent.
              What arrives is recognised by name and becomes a row of its own. */}
          {(emulator.optional_files?.length ?? 0) > 0 && (
            <PanelSectionRow>
              <Field
                label="Optional files"
                description={optionalSummary(emulator.optional_files?.length ?? 0)}
                childrenContainerWidth="min"
              >
                <div style={{ display: "flex", gap: "6px" }}>
                  {/* The subtitle only counts them; this lists every one
                      with the cores that read it. */}
                  <DialogButton
                    onClick={() =>
                      openModal(
                        <OptionalFilesModal
                          emulatorName={emulator.name}
                          files={emulator.optional_files ?? []}
                        />,
                      )
                    }
                    style={ICON_BUTTON}
                  >
                    <FaInfoCircle />
                  </DialogButton>
                  <DialogButton
                    onClick={() =>
                      send(
                        emulator.id,
                        emulator.name,
                        "optional files",
                        "Recognised by name, whichever of these you send.",
                      )
                    }
                    style={ICON_BUTTON}
                  >
                    <FaUpload />
                  </DialogButton>
                </div>
              </Field>
            </PanelSectionRow>
          )}

          {emulator.requirements.map((requirement) => {
            const key = `${emulator.id}/${requirement.name}`;
            const ready = requirement.waiting.length > 0;
            const done = requirement.installed.length > 0;
            const elsewhere = requirement.elsewhere ?? [];

            // A requirement the emulator has to import itself never gets a
            // button, so the arrival of the file must not read as "ready" — the
            // remaining step is still the user's, and saying which one is the
            // whole value of detecting the file at all.
            // Until a file turns up, the naming rule is the useful thing to
            // say: matching is on the filename, so a dump under any other name
            // is never recognised and nothing would explain why.
            let description: string;
            if (done) {
              // An imported requirement reports what the emulator produced —
              // RPCS3 says "4.93" — rather than which file was copied, because
              // no file was.
              description = requirement.detected
                ? // Read from a folder the emulator filled, so there is no
                  // filename or version to quote — only that it is there.
                  `Installed by ${emulator.name}.`
                : requirement.imported
                  ? withNames("Installed", requirement.name, requirement.installed)
                  : withNames("In place", requirement.name, requirement.installed);
              // The file it was unpacked from is still sitting in the transfer
              // folder, because importing reads it rather than moving it. Said
              // here because a couple of hundred megabytes of it is worth
              // knowing about, and the bin next to this row is the way out.
              if (ready && (requirement.imported || requirement.detected)) {
                description += `. ${requirement.waiting.join(", ")} is still in the transfer folder and no longer needed`;
              }
            } else if (requirement.manual) {
              description = ready
                ? `${requirement.waiting.join(", ")} is here. ${requirement.manual}`
                : [requirement.manual, requirement.expects].filter(Boolean).join(" ");
            } else if (ready) {
              description = requirement.imported
                ? `Ready: ${requirement.waiting.join(", ")}. ${emulator.name} unpacks it itself — a few seconds, nothing to press.`
                : `Ready to install: ${requirement.waiting.join(", ")}`;
            } else if (elsewhere.length) {
              // Named with where it is, so the file is not a mystery arrival
              // and nobody goes looking for a dump the Deck already has.
              // Only after a shared copy was removed, or for an emulator no
              // game uses yet: otherwise sharing already happened on its own.
              description = `Also on the ${device()} for ${[
                ...new Set(elsewhere.map((item) => item.from)),
              ].join(", ")}: ${elsewhere.map((item) => item.name).join(", ")}`;
            } else {
              description = [requirement.note, requirement.expects]
                .filter(Boolean)
                .join(" ");
            }
            // Said whatever the state: a bad dump installs fine and then fails
            // in the game, where nothing points back here.
            const unrecognised = requirement.unrecognised ?? [];
            if (unrecognised.length) {
              description = `${description.replace(/\.$/, "")}. ${unrecognised.join(", ")} is not a known dump, so it may not work.`;
            }

            return (
              <PanelSectionRow key={key}>
                <Field
                  label={
                    <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                      <StatusIcon state={firmwareState(requirement)} />
                      {requirement.name}
                    </span>
                  }
                  description={description}
                  childrenContainerWidth="min"
                >
                  {/* One action per state: nothing sent yet means send it, a
                      file waiting means install it, and installed means take it
                      out again. The one row that offers two is an imported
                      requirement with its source file still lying about — the
                      firmware and the .PUP it came from are different things in
                      different places, and either can go without the other. */}
                  <div style={{ display: "flex", gap: "6px" }}>
                    {/* Installed decides first. It used to be `done &&
                        can_remove`, so an imported requirement fell through to
                        the next branch and offered to install what was already
                        installed, purely because the .PUP it was unpacked from
                        had not been cleaned up. The row said "Installed: 4.93"
                        and had an Install button on it. */}
                    {done ? (
                      <>
                        {ready && (requirement.imported || requirement.detected) && (
                          // Not the firmware — the file it was unpacked from,
                          // still in the transfer folder because importing
                          // reads it rather than moving it. Imported only: for
                          // a copied requirement a waiting file is a second
                          // dump the user may well want installed, not litter.
                          <DialogButton
                            disabled={busy === `discard/${requirement.name}`}
                            onClick={() => discard(requirement)}
                            style={ICON_BUTTON_WIDE}
                          >
                            Delete file
                          </DialogButton>
                        )}
                        {requirement.can_remove && (
                          <DialogButton
                            disabled={busy === key}
                            onClick={() =>
                              confirmUninstall(emulator.id, emulator.name, requirement)
                            }
                            style={ICON_BUTTON}
                          >
                            <FaTrash />
                          </DialogButton>
                        )}
                      </>
                    ) : (ready || elsewhere.length > 0) && requirement.can_install ? (
                      // Same button either way. Whether the file is moved into
                      // place, unpacked by the emulator unattended, or handed
                      // to its window to confirm is the emulator's business,
                      // not something to make the user hold in their head.
                      <DialogButton
                        disabled={busy === key}
                        onClick={() =>
                          requirement.gui_install
                            ? guiInstall(emulator.id, emulator.name, requirement)
                            : install(emulator.id, requirement)
                        }
                        style={ICON_BUTTON_WIDE}
                      >
                        Install
                      </DialogButton>
                    ) : requirement.can_fetch ? (
                      // Before the send button, because this one needs nothing
                      // from the user at all.
                      <DialogButton
                        disabled={busy === key}
                        onClick={() => fetchIt(emulator.id, requirement)}
                        style={ICON_BUTTON}
                      >
                        <FaDownload />
                      </DialogButton>
                    ) : (
                      <DialogButton
                        disabled={busy === key}
                        onClick={() =>
                          send(
                            emulator.id,
                            emulator.name,
                            requirement.name,
                            requirement.expects || requirement.note,
                            requirement.name,
                          )
                        }
                        style={ICON_BUTTON}
                      >
                        <FaUpload />
                      </DialogButton>
                    )}
                  </div>
                </Field>
              </PanelSectionRow>
            );
          })}

        </div>
      ))}
    </Frame>
  );
}
