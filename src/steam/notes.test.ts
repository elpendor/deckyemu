import { describe, expect, it } from "vitest";

import { noteKey, noteParent } from "./notes";

// App 7 is a DeckyEmu game called "Blob Quest"; app 9 is anything else.
const nameOf = (appid: unknown) => (appid === 7 ? "Blob Quest" : "");

describe("shortcut notes", () => {
  it("files a shortcut's notes under its name, as Steam's Notes section does", () => {
    expect(noteParent({ appid: 7 }, nameOf)).toEqual({ shortcut: "Blob Quest" });
    expect(noteParent({ appid: 9 }, nameOf)).toEqual({ appid: 9 });
    expect(noteParent({ shortcut: "Pixel Racer" }, nameOf)).toEqual({ shortcut: "Pixel Racer" });
  });

  it("gives the notes page the section's cache entry", () => {
    expect(noteKey(["GameNotes", "NotesByAppID", 7], nameOf)).toEqual(["GameNotes", "NotesForShortcut", "Blob Quest"]);
    const steam = ["GameNotes", "NotesByAppID", 9];
    expect(noteKey(steam, nameOf)).toBe(steam);
    const other = ["achievements", 7, "schema"];
    expect(noteKey(other, nameOf)).toBe(other);
  });
});
