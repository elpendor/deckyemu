/**
 * Notes on a DeckyEmu game, opened from its Your Stuff tab in Game Mode.
 *
 * Steam files a shortcut's notes under its name ({shortcut: name}), and the
 * Notes section reads them that way. But a note opens on Game Mode's notes
 * page, which has only an app-id route, so it looks under {appid} and finds
 * nothing: pressing a saved note opens a blank one. Steam's own bug, for every
 * shortcut.
 *
 * So for our games -- only ours, as `isOurs` says -- the notes store answers
 * the app id with the name, and the page's query shares the section's cache
 * entry, so an edit shows in both.
 */

import { appStore } from "./client";
import { invalidateQueries, rewriteQueries } from "./queryOptions";
import { wrapMethod } from "./wrap";
import { findModuleExport } from "../steamui/webpack";

/** The name a DeckyEmu game's notes are filed under, or "" for any other. */
function nameIfOurs(isOurs: (appId: number) => boolean, appid: unknown): string {
  if (typeof appid !== "number" || !isOurs(appid)) return "";
  const overview = appStore()?.GetAppOverviewByAppID?.(appid);
  return overview?.BIsShortcut?.() ? String(overview.display_name ?? "").trim() : "";
}

/** {appid} becomes {shortcut} for a shortcut, as Steam builds it. */
export function noteParent(parent: any, nameOf: (appid: unknown) => string): any {
  const name = parent && "appid" in parent ? nameOf(parent.appid) : "";
  return name ? { shortcut: name } : parent;
}

/** ["GameNotes", "NotesByAppID", id] becomes the shortcut's own key. */
export function noteKey(key: unknown, nameOf: (appid: unknown) => string): unknown {
  if (!Array.isArray(key) || key[0] !== "GameNotes" || key[1] !== "NotesByAppID") return key;
  const name = nameOf(key[2]);
  return name ? ["GameNotes", "NotesForShortcut", name] : key;
}

const METHODS = ["GetGameNotesList", "SaveGameNotes", "NewNote"] as const;

/** Patch Steam until the returned function is called. */
export function patchNotes(isOurs: (appId: number) => boolean): {
  stop(): void;
  refresh(appIds: number[]): void;
} {
  const nameOf = (appid: unknown) => nameIfOurs(isOurs, appid);
  const store = findModuleExport<{ prototype: any }>(
    "Notes store",
    ["InternalLoadNotes", "GetGameNotesList", "SaveGameNotes"],
    (value) => typeof value === "function" && typeof (value as any).prototype?.GetGameNotesList === "function",
  );
  // All three or none: reading notes by name while saving them by app id
  // would split a game's notes in two.
  const proto = store?.prototype;
  if (!METHODS.every((method) => typeof proto?.[method] === "function")) {
    console.error("[deckyemu] Steam's notes store has moved; our games' notes stay as Steam has them");
    return { stop: () => undefined, refresh: () => undefined };
  }
  const undo: Array<() => void> = [];
  for (const method of METHODS) {
    const done = wrapMethod(proto, method, (original) =>
      function (this: unknown, parent: any, ...rest: unknown[]) {
        return original.call(this, noteParent(parent, nameOf), ...rest);
      },
    );
    if (done) undo.push(done);
  }

  undo.push(
    rewriteQueries({
      before(options) {
        const key = noteKey(options?.queryKey, nameOf);
        return key === options?.queryKey ? options : { ...options, queryKey: key, queryHash: undefined };
      },
    }),
  );

  return {
    stop() {
      for (const done of undo.splice(0)) done();
    },
    refresh(appIds) {
      // By id and by name: the page asks one way, the section the other.
      const names = appIds.map((appid) => String(appStore()?.GetAppOverviewByAppID?.(appid)?.display_name ?? "").trim());
      invalidateQueries(
        (key) => key[0] === "GameNotes" && (appIds.includes(key[2] as number) || names.includes(key[2] as string)),
      );
    },
  };
}
