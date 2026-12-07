/**
 * Our games' RetroAchievements in Steam's own Achievements section and page.
 *
 * Steam reads both through three React Query queries -- the schema, global
 * percentages and the user's unlocks, keyed ["achievements", appid, kind] --
 * fetched from Steam's servers, which answer a shortcut with empty lists.
 * Every query's options pass through QueryClient.defaultQueryOptions (see
 * queryOptions.ts), so that is where ours get a queryFn of their own. Steam
 * then draws everything, counts, rarity and unlock dates included, exactly as
 * for a Steam game.
 *
 * The page lists the section only where it expects achievements, so it is
 * added for our games; Steam hides it again when the total is 0. The in-game
 * menu goes by the count in the game's details, so that is laid over too.
 */

import { appDetailsStore } from "./client";
import { invalidateQueries, rewriteQueries } from "./queryOptions";
import { onGameLaunch, runningGames } from "./running";
import { wrapMethod } from "./wrap";
import { findModuleExport, forgetLookup } from "../steamui/webpack";

export interface RaAchievement {
  id: number;
  title: string;
  description: string;
  earned: boolean;
  earned_at: number;
  badge: string;
  rarity: number;
}

type Fetch = (appId: number) => Promise<RaAchievement[] | null>;

// "schema_v2" is the beta's name for the schema, in the same shape.
const KINDS = new Set(["schema", "schema_v2", "globalpercentages", "user_achievements"]);
const GROUP = 0;

/** What Steam's servers answer for a game without achievements. */
function empty(kind: string, appid: number, steamid: string) {
  if (kind === "schema") return { appid, language: "english", groups: [], schema_hash: 0, schema_version: 0 };
  if (kind === "globalpercentages") return { percentages: {} };
  return { appid, steamid, achievements: {}, groups: {}, schema_hash: 0 };
}

/** Steam's shapes, from RetroAchievements'. RA's ids are the internal keys. */
export function steamShape(asked: string, appid: number, steamid: string, list: RaAchievement[] | null) {
  const kind = asked === "schema_v2" ? "schema" : asked;
  if (!list?.length) return empty(kind, appid, steamid);
  if (kind === "schema") {
    return {
      appid,
      language: "english",
      schema_hash: 1,
      schema_version: 1,
      groups: [
        {
          id: GROUP,
          name: "",
          archived: false,
          ispublic: true,
          developeronly: false,
          dlcappid: 0,
          order: 0,
          achievements: list.map((a) => ({
            internal_key: a.id,
            api_name: String(a.id),
            name: a.title,
            description: a.description,
            hidden: false,
            archived: false,
            icon_achieved: a.badge,
            icon_unachieved: a.badge.replace(/\.png$/, "_lock.png"),
            groupid: GROUP,
          })),
        },
      ],
    };
  }
  if (kind === "globalpercentages") {
    return { percentages: Object.fromEntries(list.map((a) => [String(a.id), a.rarity])) };
  }
  const earned = list.filter((a) => a.earned);
  return {
    appid,
    steamid,
    schema_hash: 1,
    // Steam reads `internal_key` from inside each entry, not from its key.
    achievements: Object.fromEntries(
      earned.map((a) => [String(a.id), { internal_key: a.id, unlocked: true, unlock_time: a.earned_at }]),
    ),
    groups: {
      [String(GROUP)]: {
        groupid: GROUP,
        is_achievable: true,
        completed_achievements: earned.length,
        is_completed: earned.length === list.length,
      },
    },
  };
}

/**
 * Patch Steam until the returned function is called. Only DeckyEmu games, as
 * `isOurs` says, are answered or given the section; the rest stay Steam's.
 */
export function patchAchievements(
  isOurs: (appId: number) => boolean,
  fetch: Fetch,
): { stop(): void; refresh(appIds: number[]): void; reload(appId: number): void } {
  const ours = (appid: unknown): appid is number => typeof appid === "number" && isOurs(appid);

  // One request per game for all three queries, kept briefly.
  const asked = new Map<number, { at: number; answer: Promise<RaAchievement[] | null> }>();
  // The last answer's counts, readable synchronously for the details below.
  const counts = new Map<number, { total: number; achieved: number }>();
  /** Make Steam fetch a game's achievements again, and redraw its page. */
  const refreshQueries = (appid: number) => {
    invalidateQueries((key) => key[0] === "achievements" && key[1] === appid);
    if (shown?.props?.overview?.appid === appid) shown?.forceUpdate?.();
  };
  const lookUp = (appid: number) => {
    const kept = asked.get(appid);
    if (kept && Date.now() - kept.at < 30_000) return kept.answer;
    const answer = fetch(appid)
      .then((list) => {
        const before = counts.get(appid)?.total ?? 0;
        counts.set(appid, { total: list?.length ?? 0, achieved: list?.filter((a) => a.earned).length ?? 0 });
        // A first launch is answered before RetroArch has named the game,
        // and Steam keeps that empty answer: once there is a list, it asks
        // again.
        if (!before && list?.length) refreshQueries(appid);
        return list;
      })
      .catch((error) => {
        console.error("[deckyemu] could not fetch achievements", error);
        return null;
      });
    asked.set(appid, { at: Date.now(), answer });
    return answer;
  };

  // Steam's in-game menu offers Achievements only where a game's details
  // count some. Ours get their own count laid over Steam's details, one
  // object per details and counts so Steam's observers see it hold still.
  const counted = new WeakMap<object, { total: number; achieved: number; details: object }>();
  const stopDetails = wrapMethod(Object.getPrototypeOf(appDetailsStore() ?? {}), "GetAppDetails", (original) =>
    function (this: unknown, appid: number, ...rest: unknown[]) {
      const details = original.call(this, appid, ...rest);
      if (!details || !ours(appid)) return details;
      const count = counts.get(appid);
      // None yet, or none while RetroArch may still be naming the game:
      // asked again, no more than lookUp's 30 seconds allow.
      if (!count?.total) {
        void lookUp(appid);
        return details;
      }
      const kept = counted.get(details);
      if (kept && kept.total === count.total && kept.achieved === count.achieved) return kept.details;
      const layered = Object.create(details);
      layered.achievements = {
        vecHighlight: [], vecUnachieved: [], vecAchievedHidden: [],
        nTotal: count.total, nAchieved: count.achieved,
      };
      counted.set(details, { ...count, details: layered });
      return layered;
    },
  );
  if (!stopDetails) console.error("[deckyemu] appDetailsStore has moved; no Achievements in the in-game menu");

  // The menu doesn't redraw when a count lands, so one of ours is counted as
  // it starts, before the menu is first built; again each launch, so it's
  // current.
  const countNow = (appid: number) => {
    if (!ours(appid)) return;
    asked.delete(appid);
    void lookUp(appid);
  };
  const stopLaunches = onGameLaunch(countNow);
  for (const game of runningGames()) countNow(game.appId);

  const stopQueries = rewriteQueries({
    after(result) {
      const key = result?.queryKey;
      if (Array.isArray(key) && key[0] === "achievements" && KINDS.has(key[2]) && ours(key[1])) {
        const [, appid, kind, steamid = ""] = key;
        result.queryFn = async () => steamShape(kind, appid, steamid, await lookUp(appid));
        // Ours change when the game is played, not once a day.
        result.staleTime = 60_000;
      }
    },
  });

  const page = findModuleExport<{ prototype: any }>(
    "Game page",
    ["GetSections", '"nonsteam"', '"achievements"'],
    (value) => typeof value === "function" && typeof (value as any).prototype?.GetSections === "function",
  );
  // The page on screen, so a game that became ours (or stopped being) can
  // have its sections counted again.
  let shown: { props?: any; forceUpdate?: () => void } | null = null;
  const stopSections = wrapMethod(page?.prototype, "GetSections", (original) =>
    function (this: any, overview: any, details: any) {
      shown = this;
      const sections: Set<string> = original.call(this, overview, details);
      if (sections.has("achievements") || !ours(overview?.appid)) return sections;
      const next = new Set([...sections, "achievements"]);
      // The same set, the same object: Steam's own memo compares by identity.
      const kept: Set<string> | undefined = this.__deckyemuSections;
      if (kept && kept.size === next.size && [...next].every((s) => kept.has(s))) return kept;
      this.__deckyemuSections = next;
      return next;
    },
  );
  if (!stopSections) console.error("[deckyemu] the game page has moved; no achievements section");

  // Newer clients take an icon as a file in Steam's own cache and build its
  // address; ours are RetroAchievements URLs already, so they pass through.
  // Older clients use the icon as given and have no such method.
  const urls = findModuleExport<any>(
    "Achievement icon URLs",
    ["BuildCachedAchievementIconURL"],
    (value: any) =>
      typeof value?.prototype?.BuildCachedAchievementIconURL === "function" ||
      (typeof value === "object" && typeof value?.BuildCachedAchievementIconURL === "function"),
  );
  if (!urls) forgetLookup("Achievement icon URLs");
  const stopIcons = wrapMethod(
    typeof urls === "function" ? urls.prototype : urls && Object.getPrototypeOf(urls),
    "BuildCachedAchievementIconURL",
    (original) =>
      function (this: unknown, appid: number, icon: unknown, ...rest: unknown[]) {
        if (ours(appid) && typeof icon === "string" && /^https?:\/\//.test(icon)) return icon;
        return original.call(this, appid, icon, ...rest);
      },
  );

  return {
    stop() {
      stopQueries();
      stopSections?.();
      stopDetails?.();
      stopIcons?.();
      stopLaunches();
      shown = null;
    },
    // A game's list asked again, its count kept meanwhile: the in-game menu
    // offers Achievements by the count, and drops the entry without one.
    reload(appid) {
      asked.delete(appid);
      refreshQueries(appid);
    },
    refresh(appIds) {
      for (const appid of appIds) {
        asked.delete(appid);
        counts.delete(appid);
      }
      for (const appid of appIds) refreshQueries(appid);
    },
  };
}
