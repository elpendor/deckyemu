import { ConfirmModal } from "./steamui";
import { toaster } from "./host";

import { discardStoppedTransfer, discardTransferredFile } from "./backend";
import { FileName } from "./FileName";
import { DANGER_TEXT } from "./danger";
import { logError } from "./logError";
import { openModal } from "./modalStack";
import { ownedCount } from "./receivedGroups";
import { humanSize } from "./TransferModal";
import { showFailure } from "./showFailure";
import { device } from "./device";

/**
 * Deleting a file from the transfer folder, with the one question worth asking.
 *
 * The transfer folder is a staging post, and until this existed nothing could
 * take anything out of it except by *using* it -- an import consumes a
 * definition, a firmware install moves the file, a cancel deletes the partial
 * it was writing. A file that was simply not wanted stayed forever, and the
 * only way to remove it was Desktop Mode and a file manager.
 *
 * Shared by the two lists that show these files so both ask the same way. A
 * delete offered twice with two different amounts of friction is worse than
 * either, because the lighter one teaches you the heavier one is noise.
 */

/**
 * Ask, then delete `name`. `onDiscarded` runs only if something was removed.
 *
 * A confirmation for a plain delete, which is more friction than a staging
 * folder usually deserves -- but the file arrived over wifi from another
 * device, it can be several gigabytes, and there is no undo anywhere in Game
 * Mode. One press against sending a 4 GB ROM twice is a fair trade.
 */
export function confirmDiscardTransfer(
  file: {
    name: string;
    /** The whole set where this is a playlist, so the sentence is honest. */
    size: number;
    /**
     * How many files this one names, for a `.cue` or an `.m3u`. The backend
     * deletes them with it -- a sheet without its tracks is a game that cannot
     * start, and tracks without their sheet are sectors nothing can assemble --
     * so the question has to be about all of them.
     */
    owned?: number;
    /** The other discs of a set, each deleted with its tracks after this. */
    also?: string[];
  },
  onDiscarded: () => void,
  /**
   * A stopped transfer rather than a finished file: the half-file's name to
   * delete, and a sentence that says what deleting it costs.
   */
  stopped?: { partial: string },
): void {
  openModal(
    <ConfirmModal
      /*
       * The name is in the body, not the title.
       *
       * A .pkg arrives named
       * UP4415-NPUB31749_00-GOATSIMULATORPS3_bg_1_fbd920a6....pkg -- a hundred
       * characters with no spaces in them, so a title built from it has no
       * break to wrap at and runs out of the dialog. The title says what the
       * question is; the name is the detail it is about.
       */
      strTitle={file.owned ? "Delete these files?" : "Delete this file?"}
      strOKButtonText="Delete"
      bDestructiveWarning
      onOK={() =>
        void (async () => {
          try {
            let result = stopped
              ? await discardStoppedTransfer(stopped.partial)
              : await discardTransferredFile(file.name);
            for (const name of file.also ?? []) {
              if (!result.ok) break;
              result = await discardTransferredFile(name);
            }
            if (!result.ok) {
              showFailure("Could not delete", result.error);
              return;
            }
            // Quiet when it was already gone: the list was stale, the folder is
            // in the state the user asked for, and a toast saying nothing
            // happened reads as a failure.
            if (result.removed) {
              toaster.toast({ title: "Deleted", body: `${file.name} · ${humanSize(file.size)}` });
            }
            onDiscarded();
          } catch (error) {
            logError("could not discard a transferred file", error);
            showFailure("Could not delete", error);
          }
        })()
      }
      strDescription={
        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {/*
           * Wrapped whole rather than cut short, which is the opposite of what
           * the transfer status row does with the same names -- and the
           * difference is what the reader is doing. That row repolls and a name
           * allowed to reflow would change the panel's height every couple of
           * seconds, so it gets one line and a middle ellipsis. This is a
           * destructive question asked once, and the answer depends on being
           * sure which file it is. `anywhere` because these names have no
           * spaces to break at.
           */}
          <FileName name={file.name} mode="wrap" style={{ fontWeight: 600 }} />

          {stopped ? (
            <div style={DANGER_TEXT}>
              This deletes the {humanSize(file.size)} already sent to this {device()}. Sending
              the file again starts from the beginning instead of carrying on.
            </div>
          ) : (
            <div style={DANGER_TEXT}>
              {file.owned
                ? `This deletes it and the ${ownedCount(file.name, file.owned)} it names, `
                : "This deletes "}
              {humanSize(file.size)} from the transfer folder on this {device()}. It cannot be
              undone from here — {file.owned ? "they" : "the file"} would have to be sent
              again. Anything already added to your library or installed into an emulator
              is unaffected.
            </div>
          )}
        </div>
      }
    />,
  );
}
