/**
 * DeckyEmu games' Game Info tab, drawn as Steam draws its own games'.
 *
 * Steam's info section reads the description and companies from
 * appDetailsStore, and swaps them all for a "non-Steam game" notice when
 * `overview.BIsModOrShortcut()` is true. So the store's two getters answer for
 * our games, and the info section alone is handed an overview that says it is
 * not a shortcut; everything else on the page still sees one, which keeps the
 * store links and community buttons away. Every other app is left as Steam
 * has it: `isOurs` decides, before anything else is looked at.
 *
 * Handed over through an accessor on the instance's `props`, not by wrapping
 * `render`: the section is a mobx observer, whose first render pins its own
 * non-writable `render` on the instance, and that first render is empty.
 */

import { appDetailsStore } from "./client";
import { wrapMethod } from "./wrap";
import { findModuleExport } from "../steamui/webpack";

export interface GameDetails {
  summary: string;
  developers: string[];
  publishers: string[];
  franchises: string[];
  /** Unix seconds, or 0. */
  release: number;
  /** Steam store category ids, for the feature list. */
  categories: number[];
}

type Instance = { props: any; forceUpdate?: () => void };

const names = (list: string[]) => list.map((strName) => ({ strName, strURL: null }));

export interface GameInfoPatch {
  stop(): void;
  /** Ask again for games that had nothing, as after signing in. */
  retry(): void;
  /** Use these details for a game from now on, as after picking them. */
  set(appId: number, info: GameDetails | null): void;
  /** Start again from these, as after a sign-out or a fill-in. */
  replace(known: Record<string, GameDetails>): void;
  /** Take these kept details in, without dropping any fetched since. */
  seed(known: Record<string, GameDetails>): void;
  /** Redraw these games' open Game Info, as after they became ours or not. */
  refresh(appIds: number[]): void;
}

/**
 * Patch Steam until `stop`. `isOurs` says whether an app is a DeckyEmu game;
 * `fetch` answers one's details, or null; `known` seeds them.
 */
export function patchGameInfo(
  isOurs: (appId: number) => boolean,
  fetch: (appId: number) => Promise<GameDetails | null>,
  known: Record<string, GameDetails>,
): GameInfoPatch {
  const details = new Map<number, GameDetails | null>(
    Object.entries(known).map(([id, info]) => [Number(id), info]),
  );
  const mounted = new Set<Instance>();
  const undo: Array<() => void> = [];
  let active = true;

  const show = (appId: number, info: GameDetails | null) => {
    details.set(appId, info);
    for (const instance of mounted)
      if (instance.props?.overview?.appid === appId) instance.forceUpdate?.();
  };

  /** Our game's details, asked for once; null for every other app. */
  const want = (appId: unknown): GameDetails | null => {
    if (!active || typeof appId !== "number" || !isOurs(appId)) return null;
    if (details.has(appId)) return details.get(appId) ?? null;
    details.set(appId, null);
    void fetch(appId)
      .then((info) => {
        if (info && active) show(appId, info);
      })
      .catch((error) => {
        details.delete(appId);
        console.error("[deckyemu] could not fetch game details", error);
      });
    return null;
  };

  const keep = (done: (() => void) | null, what: string) => {
    if (done) undo.push(done);
    else console.error(`[deckyemu] ${what} has moved; our games' Game Info stays as Steam has it`);
    return !!done;
  };

  const store = Object.getPrototypeOf(appDetailsStore() ?? {});
  // Steam asks for these as a game's page opens, well before its Game Info tab
  // is: asking IGDB then means the tab usually opens with the details ready.
  keep(
    wrapMethod(store, "GetAppDetails", (original) => function (this: unknown, appId: number, ...rest: unknown[]) {
      want(appId);
      return original.call(this, appId, ...rest);
    }),
    "appDetailsStore.GetAppDetails",
  );
  keep(
    wrapMethod(store, "GetDescriptions", (original) => function (this: unknown, appId: number) {
      const info = want(appId);
      return info ? { strSnippet: info.summary, strFullDescription: info.summary } : original.call(this, appId);
    }),
    "appDetailsStore.GetDescriptions",
  );
  keep(
    wrapMethod(store, "GetAssociations", (original) => function (this: unknown, appId: number) {
      const info = want(appId);
      return info
        ? { rgDevelopers: names(info.developers), rgPublishers: names(info.publishers), rgFranchises: names(info.franchises) }
        : original.call(this, appId);
    }),
    "appDetailsStore.GetAssociations",
  );

  // One per overview and details, so Steam's own props comparison holds still.
  const posing = new WeakMap<object, { info: GameDetails; overview: any }>();
  const pose = (overview: any, info: GameDetails) => {
    const kept = posing.get(overview);
    if (kept?.info === info) return kept.overview;
    const fake = Object.create(overview);
    fake.BIsModOrShortcut = () => false;
    if (info.release) fake.GetCanonicalReleaseDate = () => info.release;
    fake.m_setStoreCategories = new Set(info.categories);
    posing.set(overview, { info, overview: fake });
    return fake;
  };

  // The module's one export is the box the section sits in, which passes its
  // overview down; the section itself isn't exported.
  const section = findModuleExport<{ prototype: any }>(
    "Game Info section",
    ["#AppDetails_Shortcut_Explanation", "GetAssociations", "m_bDelayedLoad"],
    // setBoxHeight: the box's own method, which no other class here has.
    (value) =>
      typeof value === "function" &&
      typeof (value as any).prototype?.render === "function" &&
      typeof (value as any).prototype?.setBoxHeight === "function",
  );
  const proto = section?.prototype;
  // On every instance, because Steam reuses one from game to game; for any
  // app that isn't ours the getter hands back Steam's own props untouched.
  const rendering = keep(
    wrapMethod(proto, "render", (original) => function (this: Instance) {
      if (!Object.getOwnPropertyDescriptor(this, "props")?.get) {
        let raw = this.props;
        let derived: { raw: any; overview: any; props: any } | null = null;
        mounted.add(this);
        Object.defineProperty(this, "props", {
          configurable: true,
          get() {
            const info = want(raw?.overview?.appid);
            if (!info) return raw;
            const overview = pose(raw.overview, info);
            if (!derived || derived.raw !== raw || derived.overview !== overview)
              derived = { raw, overview, props: { ...raw, overview } };
            return derived.props;
          },
          set(value) {
            raw = value;
          },
        });
      }
      return original.call(this);
    }),
    "The Game Info section",
  );
  if (rendering) {
    keep(
      wrapMethod(
        proto,
        "componentWillUnmount",
        (original) => function (this: Instance) {
          mounted.delete(this);
          return original.call(this);
        },
        true,
      ),
      "The Game Info section's unmount",
    );
  }

  return {
    stop() {
      active = false;
      mounted.clear();
      for (const done of undo.splice(0)) done();
    },
    retry() {
      for (const [appId, info] of details) if (!info) details.delete(appId);
    },
    set(appId, info) {
      if (active) show(appId, info);
    },
    seed(kept) {
      if (!active) return;
      for (const [id, info] of Object.entries(kept)) {
        const appId = Number(id);
        if (!details.get(appId)) show(appId, info);
      }
    },
    refresh(appIds) {
      for (const instance of mounted)
        if (appIds.includes(instance.props?.overview?.appid)) instance.forceUpdate?.();
    },
    replace(fresh) {
      if (!active) return;
      details.clear();
      for (const [id, info] of Object.entries(fresh)) details.set(Number(id), info);
      for (const instance of mounted) {
        const appId = instance.props?.overview?.appid;
        if (typeof appId === "number" && isOurs(appId)) instance.forceUpdate?.();
      }
    },
  };
}
