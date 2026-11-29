/**
 * Patching Steam when its UI is Vite's ES modules (the beta since Nov 2026)
 * rather than webpack's chunks.
 *
 * An ES module can't be changed once loaded and has no registry to reach
 * into. So before Steam loads anything, each chunk holding a patch's anchors
 * is read, patched, and swapped in by an import map: every import of its URL
 * then gets the patched copy, and only that copy runs. These are the pure
 * parts; the preload supplies the reading and the map.
 */

/** Steam's entry is Vite's when it opens with Vite's preload table. */
export function isVite(library: string): boolean {
  return library.startsWith("const __vite__mapDeps");
}

/** Every chunk a Vite file names, as `chunk~<hash>.js?contenthash=<h>`. */
export function chunkRefs(src: string): string[] {
  return [...new Set([...src.matchAll(/\.\/(chunk~[0-9a-f]+\.js\?contenthash=[\w-]+)/g)].map((m) => m[1]))];
}

/**
 * The copy that runs from a blob, which has no address of its own for
 * relative URLs to resolve against: its imports, lazy chunks and stylesheets
 * made absolute, and `import.meta.url` given the original's.
 */
export function blobReady(src: string, origin: string, url: string): string {
  return src
    .replace(/(["'`])\.\/((?:chunk~|css\/|library\.js)[^"'`]*)\1/g, (_m, q, path) => q + origin + path + q)
    .replace(/\bimport\.meta\.url\b/g, JSON.stringify(url));
}

/**
 * Most of Steam's files read looking for anchors. The patches are all in the
 * first few today; this keeps a Steam update that moves one from making every
 * start-up read all ~100 MB of them.
 */
const READ_BUDGET = 40_000_000;

/**
 * Patched copies, by URL, of the chunks that needed one: from Steam's entry
 * through everything it and those chunks name, until `done` or the budget.
 * `patch` returns its input unchanged where nothing applies.
 */
export function patchedChunks(
  library: string,
  origin: string,
  read: (url: string) => string | null,
  patch: (src: string, name: string) => string,
  done: () => boolean,
): Record<string, string> {
  const queue = chunkRefs(library);
  const seen = new Set(queue);
  const copies: Record<string, string> = {};
  let spent = 0;
  while (queue.length && !done() && spent < READ_BUDGET) {
    const name = queue.shift()!;
    const url = origin + name;
    const src = read(url);
    if (!src) continue;
    spent += src.length;
    for (const ref of chunkRefs(src)) {
      if (!seen.has(ref)) {
        seen.add(ref);
        queue.push(ref);
      }
    }
    const out = patch(src, name.slice(0, name.indexOf(".js")));
    if (out !== src) copies[url] = blobReady(out, origin, url);
  }
  return copies;
}
