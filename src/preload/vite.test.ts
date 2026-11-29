import { describe, expect, it } from "vitest";

import { blobReady, chunkRefs, isVite, patchedChunks } from "./vite";

const ORIGIN = "https://steamloopback.host/";

describe("Steam's Vite build", () => {
  it("is told from webpack's by its entry", () => {
    expect(isVite('const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["./chunk~a1.js?contenthash=X"])))')).toBe(true);
    expect(isVite("(()=>{var e,t={},r={};")).toBe(false);
  });

  it("names its chunks in either quote, once each", () => {
    expect(chunkRefs('import{a}from"./chunk~a1.js?contenthash=X";import(`./chunk~b2.js?contenthash=Y-z`);"./chunk~a1.js?contenthash=X"')).toEqual([
      "chunk~a1.js?contenthash=X",
      "chunk~b2.js?contenthash=Y-z",
    ]);
  });

  it("gives a blob copy absolute URLs and the original's own address", () => {
    const url = ORIGIN + "chunk~a1.js?contenthash=X";
    const src =
      'import{a}from"./library.js?contenthash=L";const s=["./css/chunk~c.css"];' +
      "import(`./chunk~b2.js?contenthash=Y`);new URL(`./ghost.png`,import.meta.url)";
    expect(blobReady(src, ORIGIN, url)).toBe(
      `import{a}from"${ORIGIN}library.js?contenthash=L";const s=["${ORIGIN}css/chunk~c.css"];` +
        `import(\`${ORIGIN}chunk~b2.js?contenthash=Y\`);new URL(\`./ghost.png\`,${JSON.stringify(url)})`,
    );
  });
});

describe("finding the chunks to patch", () => {
  const files: Record<string, string> = {
    "chunk~a1.js?contenthash=X": 'import"./chunk~c3.js?contenthash=Z";const a=1',
    "chunk~b2.js?contenthash=Y": "const b=2",
    // Named only by another chunk, not by the entry.
    "chunk~c3.js?contenthash=Z": "const ANCHOR=3",
  };
  const library = 'const __vite__mapDeps=(m.f=["./chunk~a1.js?contenthash=X","./chunk~b2.js?contenthash=Y"])';
  const read = (url: string) => files[url.slice(ORIGIN.length)] ?? null;

  it("follows what the chunks import, and copies only what changed", () => {
    const patch = (src: string) => src.replace("ANCHOR", "PATCHED");
    const copies = patchedChunks(library, ORIGIN, read, patch, () => false);
    expect(Object.keys(copies)).toEqual([ORIGIN + "chunk~c3.js?contenthash=Z"]);
    expect(copies[ORIGIN + "chunk~c3.js?contenthash=Z"]).toBe("const PATCHED=3");
  });

  it("stops reading once every patch is placed", () => {
    const asked: string[] = [];
    patchedChunks(library, ORIGIN, (url) => (asked.push(url), read(url)), (s) => s, () => asked.length >= 1);
    expect(asked).toEqual([ORIGIN + "chunk~a1.js?contenthash=X"]);
  });
});
