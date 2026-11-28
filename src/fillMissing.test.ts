import { describe, expect, it, vi } from "vitest";

import { fillMissing, type FillDeps } from "./fillMissing";

const art = (slots: Record<string, string>) =>
  Object.fromEntries(Object.entries(slots).map(([slot, data]) => [slot, { data, kind: "png" }])) as Awaited<
    ReturnType<FillDeps["lookUp"]>
  >;

const game = (app_id: number, title: string, missing: Array<"capsule" | "header" | "hero" | "logo">) => ({
  app_id, title, missing, rom_path: `/roms/${title}.zip`, core_id: "core", system: "Blob - System",
});

describe("fillMissing", () => {
  it("writes only the missing slots, and notes the ones not found", async () => {
    const apply = vi.fn(async () => 1);
    const tried = vi.fn(async () => undefined);
    const result = await fillMissing(
      { art: [game(1, "Blob Quest", ["hero", "logo"])], details: [] },
      {
        lookUp: async () => art({ capsule: "c", hero: "h" }),
        apply, tried, details: async () => "none" as const,
      },
      () => undefined,
    );
    expect(apply).toHaveBeenCalledWith(1, art({ hero: "h" }));
    expect(tried).toHaveBeenCalledWith(1, ["logo"]);
    expect(result).toEqual({ total: 1, filled: ["Blob Quest"], empty: [], failed: [] });
  });

  it("never reports an unreachable source as nothing found", async () => {
    const result = await fillMissing(
      { art: [], details: [{ app_id: 4, title: "Blob Quest" }] },
      { lookUp: async () => ({}), apply: async () => 0, tried: async () => undefined,
        details: async () => "failed" as const },
      () => undefined,
    );
    expect(result).toEqual({ total: 1, filled: [], empty: [], failed: ["Blob Quest"] });
  });

  it("counts a game once for both jobs, and goes on past a failure", async () => {
    const progress = vi.fn();
    const result = await fillMissing(
      { art: [game(1, "Blob Quest", ["logo"]), game(2, "Pixel Racer", ["logo"])],
        details: [{ app_id: 1, title: "Blob Quest" }, { app_id: 3, title: "Third One" }] },
      {
        lookUp: async (g) => { if (g.app_id === 2) throw new Error("offline"); return {}; },
        apply: async () => 0, tried: async () => undefined,
        details: async (appId) => (appId === 1 ? "found" : "none"),
      },
      progress,
    );
    expect(result).toEqual({ total: 3, filled: ["Blob Quest"], empty: ["Third One"], failed: ["Pixel Racer"] });
    expect(progress).toHaveBeenLastCalledWith(3, 3);
  });
});
