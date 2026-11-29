/**
 * Finding Steam's own modules and exports at runtime.
 *
 * Steam's UI is one webpack build, and its runtime hands its `require` to
 * anything that pushes a chunk into `webpackChunksteamui`. Every factory's
 * source is then readable, which is what an anchor is matched against: a string
 * literal, a localization key or a prop name, never a minified identifier.
 *
 * Every lookup is recorded, found or not, so a Steam update that moves
 * something shows up as a named entry in `report()` rather than as a blank
 * panel. A missing component never throws here; the caller decides how to
 * degrade.
 */

type Require = ((id: string) => Record<string, unknown>) & { m: Record<string, unknown> };

let require: Require | null = null;

/**
 * Vite's build has no registry: each chunk is an ES module. The service hands
 * over every loaded chunk's module scope (all its top-level names) and
 * source, and a chunk then stands in for a webpack module.
 */
interface ViteChunks {
  scopes: Record<string, Record<string, unknown>>;
  sources: Record<string, string>;
}

function vite(): ViteChunks | null {
  return (window as unknown as { __deckyemu?: { vite?: ViteChunks } }).__deckyemu?.vite ?? null;
}

/** A needle written with double quotes also matches Vite's backticks. */
function contains(src: string, needle: string): boolean {
  return src.includes(needle) || (needle.includes('"') && src.includes(needle.replace(/"/g, "`")));
}

/** The chunks whose source has every needle, as module-like scopes. */
function viteModules(needles: string[]): Record<string, unknown>[] {
  const chunks = vite();
  if (!chunks) return [];
  return Object.keys(chunks.scopes)
    .filter((file) => needles.every((needle) => contains(chunks.sources[file] ?? "", needle)))
    .map((file) => chunks.scopes[file]);
}
const sources = new Map<string, string>();
const results = new Map<string, boolean>();

function webpackRequire(): Require | null {
  if (require) return require;
  const chunks = (window as unknown as { webpackChunksteamui?: unknown[] }).webpackChunksteamui;
  if (!chunks) return null;
  chunks.push([[Symbol("deckyemu")], {}, (r: Require) => (require = r)]);
  return require;
}

function factorySource(id: string, factory: unknown): string {
  let src = sources.get(id);
  if (src === undefined) {
    src = typeof factory === "function" ? Function.prototype.toString.call(factory) : "";
    sources.set(id, src);
  }
  return src;
}

const sourceCache = new WeakMap<object, string>();

/**
 * The source of an export, looking through forwardRef, memo and observer.
 * Plain backtick strings read as double-quoted, as webpack wrote them, so
 * one test fits both builds.
 */
export function sourceOf(value: unknown): string {
  if (!value || (typeof value !== "function" && typeof value !== "object")) return "";
  const kept = sourceCache.get(value as object);
  if (kept !== undefined) return kept;
  let src = "";
  try {
    if (typeof value === "function") src = Function.prototype.toString.call(value);
    else {
      const v = value as { render?: unknown; type?: unknown };
      if (typeof v.render === "function") src = Function.prototype.toString.call(v.render);
      else if (v.type) src = sourceOf(v.type);
    }
  } catch {
    // An exotic export. Not what we are looking for.
  }
  if (src.includes("`")) src = src.replace(/`([^`\\$]*)`/g, '"$1"');
  sourceCache.set(value as object, src);
  return src;
}

/** The exports of the first module whose factory contains every needle. */
export function findModule(name: string, needles: string[]): Record<string, unknown> | null {
  const [chunk] = viteModules(needles);
  if (chunk) {
    results.set(name, true);
    return chunk;
  }
  const r = webpackRequire();
  if (r) {
    for (const [id, factory] of Object.entries(r.m)) {
      const src = factorySource(id, factory);
      if (!needles.every((needle) => src.includes(needle))) continue;
      try {
        const exported = r(id);
        results.set(name, true);
        return exported;
      } catch {
        break;
      }
    }
  }
  results.set(name, false);
  return null;
}

/** The source of the first module whose factory contains every needle. */
export function findSource(name: string, needles: string[]): string | null {
  const chunks = vite();
  const file = chunks && Object.keys(chunks.sources).find((f) => needles.every((n) => contains(chunks.sources[f], n)));
  if (file) {
    results.set(name, true);
    return chunks!.sources[file];
  }
  const r = webpackRequire();
  if (r) {
    for (const [id, factory] of Object.entries(r.m)) {
      const src = factorySource(id, factory);
      if (needles.every((needle) => src.includes(needle))) {
        results.set(name, true);
        return src;
      }
    }
  }
  results.set(name, false);
  return null;
}

/**

 * The first export of `module` that `test` accepts, given it and its source.

 */
export function findExport<T = unknown>(
  name: string,
  module: Record<string, unknown> | null,
  test: (value: unknown, source: string) => boolean,
): T | null {
  if (module) {
    for (const value of Object.values(module)) {
      try {
        if (test(value, sourceOf(value))) {
          results.set(name, true);
          return value as T;
        }
      } catch {
        // Keep looking.
      }
    }
  }
  results.set(name, false);
  return null;
}

/**
 * The first export that `test` accepts, in any module whose factory contains
 * every needle. Unlike findModule + findExport, a needle that also matches
 * some other module can't hide the right one: which matches first depends on
 * the chunks Steam has loaded so far.
 */
export function findModuleExport<T = unknown>(
  name: string,
  needles: string[],
  test: (value: unknown, source: string) => boolean,
): T | null {
  for (const chunk of viteModules(needles)) {
    const found = findExport<T>(name, chunk, test);
    if (found) return found;
  }
  const r = webpackRequire();
  if (r) {
    for (const [id, factory] of Object.entries(r.m)) {
      const src = factorySource(id, factory);
      if (!needles.every((needle) => src.includes(needle))) continue;
      let exported: Record<string, unknown>;
      try {
        exported = r(id);
      } catch {
        continue;
      }
      for (const key of Object.keys(exported ?? {})) {
        try {
          // Exports are getters, and one that throws must not end the search.
          const value = exported[key];
          if (test(value, sourceOf(value))) {
            results.set(name, true);
            return value as T;
          }
        } catch {
          // Keep looking.
        }
      }
    }
  }
  results.set(name, false);
  return null;
}

/** Note the outcome of a lookup made some other way. */
export function noteLookup(name: string, found: boolean) {
  results.set(name, found);
}

/**
 * Drop a lookup from the report: for a part only some Steam builds have,
 * whose absence is expected rather than a sign something moved.
 */
export function forgetLookup(name: string) {
  results.delete(name);
}

/** Everything looked up so far, and whether it was found. */
export function report(): Record<string, boolean> {
  return Object.fromEntries(results);
}

/** Cached once found; looked up again next time if it was not. */
export function once<T>(lookup: () => T | null): () => T | null {
  let found: T | null = null;
  return () => (found ??= lookup());
}
