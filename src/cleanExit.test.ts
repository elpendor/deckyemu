import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const inGameQuit = vi.fn();
const addedGame = vi.fn();

vi.mock("./backend", () => ({ inGameQuit: (...args: unknown[]) => inGameQuit(...args) }));
vi.mock("./addedGames", () => ({ addedGame: (...args: unknown[]) => addedGame(...args) }));
vi.mock("./logError", () => ({ logError: vi.fn() }));

const { appIdOfGameId, patchCleanExit } = await import("./cleanExit");

/** Emerald's GameID: its appid in the top half, a shortcut's mark below. */
const OURS = 2566493228;
const OURS_GAMEID = ((BigInt(OURS) << 32n) | 0x02000000n).toString();

let terminated: unknown[][];
let running: { appid: number }[];

beforeEach(() => {
  vi.useFakeTimers();
  inGameQuit.mockReset();
  addedGame.mockReset();
  terminated = [];
  running = [{ appid: OURS }];
  (globalThis as Record<string, unknown>).SteamClient = {
    Apps: { TerminateApp: (...args: unknown[]) => terminated.push(args) },
  };
  (globalThis as Record<string, unknown>).SteamUIStore = {
    get RunningApps() {
      return running.map((app) => ({ ...app, display_name: "Emerald" }));
    },
  };
});

afterEach(() => {
  vi.useRealTimers();
  delete (globalThis as Record<string, unknown>).SteamClient;
  delete (globalThis as Record<string, unknown>).SteamUIStore;
});

const terminate = (gameId: string) =>
  (globalThis as unknown as { SteamClient: { Apps: { TerminateApp: (...a: unknown[]) => void } } })
    .SteamClient.Apps.TerminateApp(gameId, false);

describe("appIdOfGameId", () => {
  it("reads a shortcut's appid", () => {
    expect(appIdOfGameId(OURS_GAMEID)).toBe(OURS);
  });
  it("is 0 for a Steam game or nonsense", () => {
    expect(appIdOfGameId("440")).toBe(0);
    expect(appIdOfGameId("not a number")).toBe(0);
  });
});

describe("Steam's Exit game", () => {
  it("leaves games that are not ours to Steam", () => {
    patchCleanExit();
    terminate("440");
    expect(terminated).toEqual([["440", false]]);
    expect(inGameQuit).not.toHaveBeenCalled();
  });

  it("asks RetroArch to quit and does not kill it once it has gone", async () => {
    addedGame.mockReturnValue({ app_id: OURS });
    inGameQuit.mockImplementation(async () => {
      running = [];
      return { ok: true };
    });
    patchCleanExit();
    terminate(OURS_GAMEID);
    await vi.runAllTimersAsync();
    expect(inGameQuit).toHaveBeenCalledWith(OURS);
    expect(terminated).toEqual([]);
  });

  it("falls back to Steam's close when RetroArch does not go", async () => {
    addedGame.mockReturnValue({ app_id: OURS });
    inGameQuit.mockResolvedValue({ ok: true });
    patchCleanExit();
    terminate(OURS_GAMEID);
    await vi.runAllTimersAsync();
    expect(terminated).toEqual([[OURS_GAMEID, false]]);
  });

  it("waits out a second Exit game instead of killing RetroArch mid-quit", async () => {
    addedGame.mockReturnValue({ app_id: OURS });
    inGameQuit.mockResolvedValue({ ok: true });
    patchCleanExit();
    terminate(OURS_GAMEID);
    terminate(OURS_GAMEID);
    expect(terminated).toEqual([]);
    await vi.advanceTimersByTimeAsync(1000);
    running = [];
    await vi.runAllTimersAsync();
    expect(inGameQuit).toHaveBeenCalledTimes(1);
    expect(terminated).toEqual([]);
  });

  it("closes at once when the game has no pipe", async () => {
    addedGame.mockReturnValue({ app_id: OURS });
    inGameQuit.mockResolvedValue({ ok: false });
    patchCleanExit();
    terminate(OURS_GAMEID);
    await vi.runAllTimersAsync();
    expect(terminated).toEqual([[OURS_GAMEID, false]]);
  });

  it("closes the game when the service never answers", async () => {
    addedGame.mockReturnValue({ app_id: OURS });
    inGameQuit.mockReturnValue(new Promise(() => undefined));
    patchCleanExit();
    terminate(OURS_GAMEID);
    await vi.runAllTimersAsync();
    expect(terminated).toEqual([[OURS_GAMEID, false]]);
  });

  it("puts Steam's own back when unpatched", () => {
    const apps = (globalThis as unknown as { SteamClient: { Apps: Record<string, unknown> } })
      .SteamClient.Apps;
    const before = apps.TerminateApp;
    const unpatch = patchCleanExit();
    expect(apps.TerminateApp).not.toBe(before);
    unpatch();
    expect(apps.TerminateApp).toBe(before);
  });
});
