import { describe, expect, it } from "vitest";

import type { SaveBackupContents } from "./backend";
import {
  missingCount,
  missingIds,
  notInstalled,
  presentCount,
  restoreSummary,
  sourceLine,
} from "./saveBackup";

const inBackup = (
  over: Partial<SaveBackupContents> & { id: string },
): SaveBackupContents => ({
  name: over.id,
  installed: true,
  files: 0,
  bytes: 0,
  present: 0,
  ...over,
});

describe("restoreSummary", () => {
  it("says how much of the backup is already here", () => {
    expect(restoreSummary([inBackup({ id: "a", files: 12, present: 5 })])).toBe(
      "12 files, 5 of them already on this Deck.",
    );
  });

  it("says so when none of it is", () => {
    expect(restoreSummary([inBackup({ id: "a", files: 12 })])).toBe(
      "12 files, none of them already here.",
    );
  });

  // The case that reads as a failure unless it is named: Restore missing is
  // disabled here, and the sentence has to say why.
  it("names the case where only restoring all of it would do anything", () => {
    const text = restoreSummary([inBackup({ id: "a", files: 12, present: 12 })]);
    expect(text).toContain("all of them already on this Deck");
    expect(text).toContain("so only restoring all of them would change anything");
  });

  // Nothing there is not the same as nothing usable, and saying the second when
  // the first is true sends somebody looking for a fault on their own Deck.
  it("says a storage is empty rather than blaming this Deck", () => {
    expect(restoreSummary([], "storage")).toBe("This storage holds no saves yet.");
    expect(restoreSummary([])).toBe("This backup holds no saves.");
  });

  // An uninstalled emulator contributes nothing and must not be counted, or the
  // sentence promises files that are never written.
  it("ignores emulators this Deck does not have", () => {
    expect(
      restoreSummary([
        inBackup({ id: "a", files: 4 }),
        inBackup({ id: "b", files: 99, installed: false }),
      ]),
    ).toBe("4 files, none of them already here.");
  });

  it("says so when none of them are installed", () => {
    expect(restoreSummary([inBackup({ id: "b", files: 99, installed: false })])).toBe(
      "None of these emulators are installed on this Deck.",
    );
  });
});

describe("missingCount and presentCount", () => {
  // What the two buttons are wired to: nothing missing disables the plain
  // restore, and the count present is what the replace confirmation promises to
  // destroy.
  it("count only what an installed emulator contributes", () => {
    const contents = [
      inBackup({ id: "a", files: 12, present: 5 }),
      inBackup({ id: "b", files: 99, installed: false }),
    ];
    expect(missingCount(contents)).toBe(7);
    expect(presentCount(contents)).toBe(5);
  });

  it("report nothing missing once every file is here", () => {
    expect(missingCount([inBackup({ id: "a", files: 12, present: 12 })])).toBe(0);
  });
});

describe("notInstalled", () => {
  it("names the emulators whose saves stay in the archive", () => {
    expect(
      notInstalled([
        inBackup({ id: "a", name: "RPCS3" }),
        inBackup({ id: "b", name: "Vita3K", installed: false }),
      ]),
    ).toEqual(["Vita3K"]);
  });
});

describe("sourceLine", () => {
  it("leads with what is missing, since that is what restoring would write", () => {
    expect(sourceLine(inBackup({ id: "a", files: 3, present: 2 }), "40 KB")).toEqual({
      line: "1 of 3 missing here, 40 KB in the backup",
      missing: 1,
    });
  });

  it("says when there is nothing to restore rather than going quiet", () => {
    // A row that said nothing was indistinguishable from one that failed to
    // load, and this is the case where the button beside it is disabled.
    expect(sourceLine(inBackup({ id: "a", files: 3, present: 3 }), "40 KB")).toEqual({
      line: "All 3 already on this Deck",
      missing: 0,
    });
  });

  it("counts everything as missing when none of it is here", () => {
    expect(sourceLine(inBackup({ id: "a", files: 3 }), "40 KB").missing).toBe(3);
  });

  it("says an emulator that is not installed keeps its saves in the backup", () => {
    const said = sourceLine(
      inBackup({ id: "a", files: 3, present: 0, installed: false }),
      "40 KB",
    );
    expect(said).toEqual({
      line: "3 files, 40 KB · not installed here, so these stay in the backup",
      missing: 0,
    });
  });

  it("never reports a negative, whatever the archive claims", () => {
    // `present` is counted on this Deck and `files` in the archive, so nothing
    // stops the two disagreeing if a root is listed twice.
    expect(sourceLine(inBackup({ id: "a", files: 1, present: 4 }), "1 KB").missing).toBe(0);
  });
});

describe("missingIds", () => {
  it("is the emulators that would actually be written to", () => {
    // The failure this prevents: one file missing from one emulator asked the
    // storage for all thirteen, a network call per save root of each.
    expect(
      missingIds([
        inBackup({ id: "xenia", files: 3, present: 2 }),
        inBackup({ id: "rpcs3", files: 200, present: 200 }),
        inBackup({ id: "xemu", files: 61, present: 61 }),
      ]),
    ).toEqual(["xenia"]);
  });

  it("leaves out an emulator that is not installed here", () => {
    // Its saves stay where they are; there is nowhere on this Deck to put them.
    expect(
      missingIds([inBackup({ id: "vita3k", files: 9, installed: false })]),
    ).toEqual([]);
  });

  it("is empty when there is nothing to do, which disables the button", () => {
    expect(missingIds([inBackup({ id: "a", files: 3, present: 3 })])).toEqual([]);
  });
});
