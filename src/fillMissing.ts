import type { MissingArt, ResolvedGame } from "./backend";

type Slot = MissingArt["missing"][number];
type Art = ResolvedGame["art"];

export interface FillPlan {
  art: MissingArt[];
  details: Array<{ app_id: number; title: string }>;
}

export interface FillDeps {
  /** The usual lookup: what would be added for this game now. */
  lookUp: (game: MissingArt) => Promise<Art>;
  /** Write the slots given and touch no others; how many were written. */
  apply: (appId: number, art: Art) => Promise<number>;
  /** These slots were looked for and not found. */
  tried: (appId: number, slots: Slot[]) => Promise<unknown>;
  /** Whether IGDB had details for the game, or couldn't be asked. */
  details: (appId: number) => Promise<"found" | "none" | "failed">;
}

export interface FillResult {
  total: number;
  /** Titles of games that got something. */
  filled: string[];
  /** Titles of games nothing was found for. */
  empty: string[];
  /** Titles of games a source couldn't be asked about. */
  failed: string[];
}

/** Every game the plan names, one at a time, so a key isn't rate-limited. */
export async function fillMissing(
  plan: FillPlan,
  deps: FillDeps,
  progress: (done: number, total: number) => void,
): Promise<FillResult> {
  const titles = new Map<number, string>();
  for (const game of [...plan.art, ...plan.details]) titles.set(game.app_id, game.title);
  const art = new Map(plan.art.map((game) => [game.app_id, game]));
  const details = new Set(plan.details.map((game) => game.app_id));
  const result: FillResult = { total: titles.size, filled: [], empty: [], failed: [] };

  let done = 0;
  progress(0, result.total);
  for (const [appId, title] of titles) {
    let got = false;
    let failed = false;
    const game = art.get(appId);
    if (game) {
      try {
        const found = await deps.lookUp(game);
        const wanted: Art = {};
        for (const slot of game.missing) if (found?.[slot]?.data) wanted[slot] = found[slot];
        if (Object.keys(wanted).length > 0 && (await deps.apply(appId, wanted)) > 0) got = true;
        const absent = game.missing.filter((slot) => !wanted[slot]);
        if (absent.length > 0) await deps.tried(appId, absent);
      } catch (error) {
        failed = true;
        console.error(`[deckyemu] could not fill artwork for ${appId}`, error);
      }
    }
    if (details.has(appId)) {
      try {
        const answer = await deps.details(appId);
        if (answer === "found") got = true;
        if (answer === "failed") failed = true;
      } catch (error) {
        failed = true;
        console.error(`[deckyemu] could not fetch details for ${appId}`, error);
      }
    }
    // Something found counts, even if another source failed; a failure is
    // never reported as nothing being there.
    (got ? result.filled : failed ? result.failed : result.empty).push(title);
    progress(++done, result.total);
  }
  return result;
}
