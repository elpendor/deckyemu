import type { SaveBackupContents } from "./backend";
import { device } from "./device";

/** "1 file", "12 files". */
export function fileCount(count: number): string {
  return `${count} file${count === 1 ? "" : "s"}`;
}

/**
 * What is in a backup and how much of it this Deck already has.
 *
 * One sentence rather than one per option, because the options are the buttons
 * now. A switch labelled "replace" cost a row, a two-line explanation and a
 * summary that had to describe both states -- on a screen that was already too
 * tall for the device. Two buttons say the same thing in the place somebody is
 * already looking.
 */
export function restoreSummary(
  contents: SaveBackupContents[],
  from: "backup" | "storage" = "backup",
): string {
  // **Nothing there and nothing usable are different things.** Both used to say
  // "None of these emulators are installed on this Deck", which is a sentence
  // about this Deck -- so a storage nothing had ever been copied to read as a
  // Deck missing every emulator it holds, and sent somebody looking for the
  // fault in the wrong place.
  if (contents.length === 0) {
    return from === "storage"
      ? "This storage holds no saves yet."
      : "This backup holds no saves.";
  }
  const usable = contents.filter((entry) => entry.installed);
  if (usable.length === 0) return `None of these emulators are installed on this ${device()}.`;

  const files = usable.reduce((sum, entry) => sum + entry.files, 0);
  const present = usable.reduce((sum, entry) => sum + entry.present, 0);
  if (present === 0) return `${fileCount(files)}, none of them already here.`;
  if (present === files) {
    // The case that reads as a failure unless it is named: every file is here,
    // so restoring what is missing does nothing and its button is disabled.
    return `${fileCount(files)}, all of them already on this ${device()}, so only restoring all of them would change anything.`;
  }
  return `${fileCount(files)}, ${present} of them already on this ${device()}.`;
}

/**
 * What one emulator's row says, with the number that matters first.
 *
 * The row used to lead with what the backup holds and mention what is already
 * here at the end -- "3 file(s), 40 KB - 2 already on this Deck" -- which left
 * the only actionable number, the one file that would actually be written, as
 * arithmetic for the reader to do. Restoring is a decision about what is
 * *missing*, so that is what the row is about.
 *
 * A row with nothing to restore says so plainly rather than going quiet, since
 * "all of them are here" and "this row failed to load" must not look alike.
 */
export function sourceLine(
  entry: SaveBackupContents,
  size: string,
): { line: string; missing: number } {
  if (!entry.installed) {
    return {
      line: `${fileCount(entry.files)}, ${size} · not installed here, so these stay in the backup`,
      missing: 0,
    };
  }
  const missing = Math.max(0, entry.files - entry.present);
  if (missing === 0) {
    return {
      // What to do about it is the summary's line, once, rather than this
      // row's -- on a Deck holding everything already it was the same clause
      // fourteen times over the same advice.
      line: `All ${entry.files} already on this ${device()}`,
      missing: 0,
    };
  }
  return {
    line: `${missing} of ${entry.files} missing here, ${size} in the backup`,
    missing,
  };
}

/** How many files a plain restore would write. Zero disables its button. */
export function missingCount(contents: SaveBackupContents[]): number {
  return contents
    .filter((entry) => entry.installed)
    .reduce((sum, entry) => sum + entry.files - entry.present, 0);
}

/**
 * The emulators a plain restore would actually write to.
 *
 * What "restore missing" is *for*: with one file gone from one emulator, this
 * is one emulator, not thirteen. Passing them all is what the buttons used to
 * do, and against cloud storage that is a network call per save root of every
 * emulator up there -- twenty-odd round trips to write one file, with the
 * progress bar naming each in turn, which reads as restoring everything
 * because it very nearly is.
 *
 * `--ignore-existing` meant the extra calls changed nothing, so this was slow
 * and alarming rather than destructive. It was still wrong: the screen said one
 * row would change and the work said otherwise.
 */
export function missingIds(contents: SaveBackupContents[]): string[] {
  return contents
    .filter((entry) => entry.installed && entry.files - entry.present > 0)
    .map((entry) => entry.id);
}

/** How many an overwrite would destroy, for the sentence that confirms it. */
export function presentCount(contents: SaveBackupContents[]): number {
  return contents
    .filter((entry) => entry.installed)
    .reduce((sum, entry) => sum + entry.present, 0);
}

/** Emulators in the archive that this Deck does not have, for the line that says so. */
export function notInstalled(contents: SaveBackupContents[]): string[] {
  return contents.filter((entry) => !entry.installed).map((entry) => entry.name);
}
