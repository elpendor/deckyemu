/**
 * The Quick Access menu's own class names, looked up in Steam's UI build.
 *
 * A module of its own, not part of components.tsx, so the plugin build can
 * fall back to it without taking every control that file defines: the loader's
 * library exports `undefined` for these on a Steam built with Vite.
 */

import { findModule, noteLookup, sourceOf } from "./webpack";

let done = false;
let found: Record<string, string> | null = null;

/** The class map, looked up the first time it is asked for. */
export function quickAccessClassesLookup(): Record<string, string> | null {
  if (!done) {
    try {
      found = lookup();
    } catch (error) {
      console.error("[deckyemu] lookup failed", error);
      found = null;
    }
    done = true;
  }
  return found;
}

/**
 * The Quick Access menu's own class names. Empty strings if Steam moved them.
 */
export const quickAccessMenuClasses = new Proxy({} as Record<string, string>, {
  get(_target, key: string) {
    return quickAccessClassesLookup()?.[key] ?? "";
  },
});

function lookup(): Record<string, string> | null {
  const map = findModule("quick access classes", ['QuickAccessMenuEmbeddedContainer:"', 'TabGroupPanel:"', 'Title:"']);
  if (map) return map as Record<string, string>;
  const vite = viteTitleClass();
  if (vite) noteLookup("quick access classes", true);
  return vite;
}

/**
 * Vite inlines class names, so there is no map to find. The Title class is
 * read off the component Steam's own tabs render their titles with.
 */
function viteTitleClass(): Record<string, string> | null {
  const scope = findModule("quick access title", ["#QuickAccess_Tab_Help_Title", "locId"]);
  for (const value of Object.values(scope ?? {})) {
    const name = /\{className:([\w$]+),children:[\w$]+\([\w$]+\.locId\)\}/.exec(sourceOf(value))?.[1];
    const title = name && scope?.[name];
    if (typeof title === "string") return { Title: title };
  }
  return null;
}
