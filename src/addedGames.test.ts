import { beforeEach, describe, expect, it, vi } from "vitest";

const listAdded = vi.fn();
vi.mock("./backend", () => ({ listAdded: () => listAdded() }));
vi.mock("./logError", () => ({ logError: () => undefined }));

// Node has no localStorage; this stands in for Steam's, kept across restarts.
const stored = new Map<string, string>();
(globalThis as any).localStorage = {
  getItem: (key: string) => stored.get(key) ?? null,
  setItem: (key: string, value: string) => void stored.set(key, value),
};

async function freshModule() {
  vi.resetModules();
  return import("./addedGames");
}

const game = (app_id: number) => ({ app_id, title: `Game ${app_id}` });

describe("the added games, from the first moment", () => {
  beforeEach(() => {
    stored.clear();
    listAdded.mockReset();
  });

  it("knows the last run's games before the backend answers", async () => {
    stored.set("deckyemu.addedAppIds", JSON.stringify([7, 8]));
    const { isAddedGame } = await freshModule();
    expect([isAddedGame(7), isAddedGame(9)]).toEqual([true, false]);
  });

  it("keeps this run's list for the next, and says which games changed", async () => {
    stored.set("deckyemu.addedAppIds", JSON.stringify([7, 8]));
    const { isAddedGame, onAddedGamesChange, refreshAddedGames } = await freshModule();
    const heard: number[][] = [];
    onAddedGamesChange((changed) => heard.push(changed));

    listAdded.mockResolvedValue([game(7), game(9)]);
    await refreshAddedGames();
    expect([isAddedGame(8), isAddedGame(9)]).toEqual([false, true]);
    expect(heard).toEqual([[9, 8]]);
    expect(JSON.parse(stored.get("deckyemu.addedAppIds")!)).toEqual([7, 9]);

    await refreshAddedGames();
    expect(heard).toHaveLength(1);
  });

  it("starts empty, not broken, when nothing was kept or it can't be read", async () => {
    stored.set("deckyemu.addedAppIds", "not json");
    const { isAddedGame } = await freshModule();
    expect(isAddedGame(7)).toBe(false);
  });
});
