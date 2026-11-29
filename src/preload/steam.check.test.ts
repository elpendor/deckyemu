import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { runInNewContext } from "node:vm";
import { describe, expect, it } from "vitest";

import { PATCHES, applyPatches } from "./patches";
import { isVite, patchedChunks } from "./vite";

/*
 * Every patch against a real Steam UI, the way the preload meets it, without
 * Steam. Skipped unless STEAMUI_DIR names a copy of Steam's steamui folder:
 * scripts/check-steam-patches.sh fetches the Deck's and runs this. A failure
 * shows each patch's place, or why it was refused.
 */
const dir = process.env.STEAMUI_DIR;

/** Webpack's module factories, as the preload sees them pushed. */
function webpackModules(folder: string): [string, string][] {
  const found: [string, string][] = [];
  for (const file of readdirSync(folder).filter((name) => name.endsWith(".js"))) {
    const chunks: unknown[] = [];
    try {
      runInNewContext(readFileSync(join(folder, file), "utf8"), {
        self: { webpackChunksteamui: chunks },
        window: {},
      });
    } catch {
      // Not a chunk (the runtime, a worker): nothing to patch in it.
    }
    for (const chunk of chunks as [unknown, Record<string, unknown>][]) {
      for (const [id, factory] of Object.entries(chunk?.[1] ?? {})) {
        if (typeof factory === "function") found.push([id, Function.prototype.toString.call(factory)]);
      }
    }
  }
  return found;
}

describe.skipIf(!dir)("the Deck's own Steam", () => {
  it("takes every patch", () => {
    const status: Record<string, string> = Object.fromEntries(PATCHES.map((p) => [p.name, "not found"]));
    const library = readFileSync(join(dir!, "library.js"), "utf8");
    if (isVite(library)) {
      const read = (url: string) => {
        try {
          return readFileSync(join(dir!, url.slice(url.lastIndexOf("/") + 1).split("?")[0]), "utf8");
        } catch {
          return null;
        }
      };
      patchedChunks(library, "https://steamloopback.host/", read,
        (src, where) => applyPatches(src, where, status), () => false);
    } else {
      for (const [id, src] of webpackModules(dir!)) applyPatches(src, id, status);
    }
    const expected = Object.fromEntries(PATCHES.map((p) => [p.name, expect.stringMatching(/^patched /)]));
    expect(status).toEqual(expected);
  }, 300_000);
});
