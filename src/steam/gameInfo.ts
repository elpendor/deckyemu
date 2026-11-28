/**
 * Our games' Game Info tab, drawn as Steam draws its own games'.
 *
 * Steam's info section reads the description and companies from
 * appDetailsStore, and swaps them all for a "non-Steam game" notice when
 * `overview.BIsModOrShortcut()` is true. So the store's two getters answer for
 * our games, and the info section alone is handed an overview that says it is
 * not a shortcut; everything else on the page still sees one, which keeps the
 * store links and community buttons away.
 *
 * Handed over through an accessor on the instance's `props`, not by wrapping
 * `render`: the section is a mobx observer, whose first render pins its own
 * non-writable `render` on the instance, and that first render is empty.
 */

import { appDetailsStore, appStore } from "./client";
import { findExport, findModule } from "../steamui/webpack";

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
}

/**
 * Patch Steam until `stop`. `fetch` answers a shortcut's details, or null for
 * one that isn't ours or has none; `known` seeds them.
 */
export function patchGameInfo(
  fetch: (appId: number) => Promise<GameDetails | null>,
  known: Record<string, GameDetails>,
): GameInfoPatch {
  const details = new Map<number, GameDetails | null>(
    Object.entries(known).map(([id, info]) => [Number(id), info]),
  );
  const mounted = new Set<Instance>();
  let active = true;

  const show = (appId: number, info: GameDetails | null) => {
    details.set(appId, info);
    for (const instance of mounted)
      if (instance.props?.overview?.appid === appId) instance.forceUpdate?.();
  };

  const want = (overview: any): GameDetails | null => {
    const appId = overview?.appid;
    if (typeof appId !== "number") return null;
    if (details.has(appId)) return details.get(appId) ?? null;
    if (!overview.BIsShortcut?.()) return null;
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

  const store = Object.getPrototypeOf(appDetailsStore() ?? {});
  const getDescriptions = store?.GetDescriptions;
  const getAssociations = store?.GetAssociations;
  const getAppDetails = store?.GetAppDetails;
  // Steam asks for these as a game's page opens, well before its Game Info tab
  // is: asking IGDB then means the tab usually opens with the details ready.
  if (typeof getAppDetails === "function") {
    store.GetAppDetails = function (appId: number, ...rest: unknown[]) {
      if (active && !details.has(appId)) want(appStore()?.GetAppOverviewByAppID?.(appId));
      return getAppDetails.call(this, appId, ...rest);
    };
  }
  if (typeof getDescriptions === "function" && typeof getAssociations === "function") {
    store.GetDescriptions = function (appId: number) {
      const info = active ? details.get(appId) : null;
      return info ? { strSnippet: info.summary, strFullDescription: info.summary } : getDescriptions.call(this, appId);
    };
    store.GetAssociations = function (appId: number) {
      const info = active ? details.get(appId) : null;
      return info
        ? {
            rgDevelopers: names(info.developers),
            rgPublishers: names(info.publishers),
            rgFranchises: names(info.franchises),
          }
        : getAssociations.call(this, appId);
    };
  } else {
    console.error("[deckyemu] appDetailsStore has moved; no game details");
  }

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
  const section = findExport<{ prototype: any }>(
    "Game Info section",
    findModule("Game Info section module", ["#AppDetails_Shortcut_Explanation", "GetAssociations", "m_bDelayedLoad"]),
    (value) => typeof value === "function" && !!(value as any).prototype?.render,
  );
  const proto = section?.prototype;
  const render = proto?.render;
  const unmount = proto?.componentWillUnmount;
  if (proto && typeof render === "function") {
    proto.render = function (this: Instance) {
      if (!Object.getOwnPropertyDescriptor(this, "props")?.get) {
        let raw = this.props;
        let derived: { raw: any; overview: any; props: any } | null = null;
        mounted.add(this);
        Object.defineProperty(this, "props", {
          configurable: true,
          get() {
            const info = active ? want(raw?.overview) : null;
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
      return render.call(this);
    };
    proto.componentWillUnmount = function (this: Instance) {
      mounted.delete(this);
      return unmount?.call(this);
    };
  } else {
    console.error("[deckyemu] the Game Info section has moved; no game details");
  }

  return {
    stop() {
      active = false;
      mounted.clear();
      if (store && getDescriptions) store.GetDescriptions = getDescriptions;
      if (store && getAssociations) store.GetAssociations = getAssociations;
      if (store && getAppDetails) store.GetAppDetails = getAppDetails;
      if (proto && render) proto.render = render;
      if (proto) proto.componentWillUnmount = unmount;
    },
    retry() {
      for (const [appId, info] of details) if (!info) details.delete(appId);
    },
    set(appId, info) {
      if (active) show(appId, info);
    },
    replace(fresh) {
      if (!active) return;
      details.clear();
      for (const [id, info] of Object.entries(fresh)) details.set(Number(id), info);
      for (const instance of mounted) instance.forceUpdate?.();
    },
  };
}
