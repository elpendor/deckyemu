import { afterEach, describe, expect, it } from "vitest";

import { findModule, findModuleExport, findSource, report, sourceOf } from "./webpack";

/*
 * The lookups against Steam's Vite build (beta): a chunk stands in for a
 * webpack module, its scope for the module's exports. The service hands both
 * over at `__deckyemu.vite`.
 */

class NotesStore {
  GetGameNotesList() {
    return [];
  }
}
function Panel() {
  return `gpfocuswithin`;
}

function giveChunks() {
  (globalThis as any).window = globalThis;
  (globalThis as any).__deckyemu = {
    vite: {
      scopes: { "chunk~a1.js": { NotesStore, Panel, other: 3 }, "chunk~b2.js": { unrelated: () => 0 } },
      sources: {
        "chunk~a1.js": "class NotesStore{InternalLoadNotes(){}GetGameNotesList(){}} `#Field_MoreInfo_Action`",
        "chunk~b2.js": "const unrelated=()=>0",
      },
    },
  };
}

afterEach(() => {
  delete (globalThis as any).__deckyemu;
});

describe("lookups in Steam's Vite build", () => {
  it("find an export by its chunk's needles and its own test", () => {
    giveChunks();
    const found = findModuleExport("Notes store (test)", ["InternalLoadNotes", "GetGameNotesList"],
      (value: any) => typeof value?.prototype?.GetGameNotesList === "function");
    expect(found).toBe(NotesStore);
    expect(report()["Notes store (test)"]).toBe(true);
  });

  it("match a needle written with double quotes against Vite's backticks", () => {
    giveChunks();
    expect(findModule("field module (test)", ['"#Field_MoreInfo_Action"'])).toHaveProperty("Panel", Panel);
    expect(findSource("field source (test)", ['"#Field_MoreInfo_Action"'])).toContain("InternalLoadNotes");
  });

  it("read backtick strings as double-quoted, so one test fits both builds", () => {
    expect(sourceOf(Panel)).toContain('"gpfocuswithin"');
    expect(sourceOf(() => `a${1}b`)).toContain("`a${1}b`");
  });

  it("say not found, rather than throw, when no chunk has the needles", () => {
    giveChunks();
    expect(findModule("missing (test)", ["NoSuchNeedle"])).toBeNull();
    expect(report()["missing (test)"]).toBe(false);
  });
});
