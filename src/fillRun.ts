import { gameInfo, noteArtTried, resolveGame } from "./backend";
import { fillMissing, type FillPlan, type FillResult } from "./fillMissing";
import { reloadGameDetails } from "./gameDetails";
import { applyArtwork } from "./steam";

/**
 * The one fill-in run, kept outside the panel: leaving the Metadata tab
 * mid-run and coming back shows the run still going, and can't start a second.
 */

export interface FillProgress {
  done: number;
  total: number;
}

let progress: FillProgress | null = null;
const listeners = new Set<() => void>();

function tell(next: FillProgress | null) {
  progress = next;
  for (const listener of listeners) listener();
}

export function fillProgress(): FillProgress | null {
  return progress;
}

export function onFillProgress(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Run the plan, unless a run is going; null when one was. */
export async function startFill(plan: FillPlan): Promise<FillResult | null> {
  if (progress) return null;
  tell({ done: 0, total: 0 });
  try {
    return await fillMissing(
      plan,
      {
        lookUp: async (game) =>
          (await resolveGame(game.rom_path, game.core_id, game.title, game.system)).art ?? {},
        apply: (appId, art) => applyArtwork(appId, art, true),
        tried: noteArtTried,
        details: async (appId) => {
          const answer = await gameInfo(appId);
          return answer.info ? "found" : answer.error ? "failed" : "none";
        },
      },
      (done, total) => tell({ done, total }),
    );
  } finally {
    tell(null);
    await reloadGameDetails();
  }
}
