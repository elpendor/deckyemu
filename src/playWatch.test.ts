import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * When a game ending turns into a copy, and when it does not.
 *
 * The whole of this module is an interval and the two conditions that end it,
 * and neither is reachable by looking at it: the first frames of a launch look
 * exactly like a game that has already closed, because Steam has not listed it
 * yet. A fake clock reaches both.
 */

const running = vi.hoisted(() => ({ ids: [] as number[] }));
const copied = vi.hoisted(() => ({ calls: [] as string[] }));
const ends = vi.hoisted(() => ({
  answer: { ended: false } as Record<string, unknown>,
  asked: [] as [number, number][],
  shown: [] as string[],
}));

vi.mock("./steam", () => ({
  onGameLaunch: () => () => undefined,
  runningGames: () => running.ids.map((appId) => ({ appId, title: "x", gameId: "x" })),
}));
vi.mock("./backend", () => ({
  cloudBackupAfterPlay: (coreId: string) => {
    copied.calls.push(coreId);
    return Promise.resolve({ ok: true });
  },
  launchEnded: (appId: number, wait: number) => {
    ends.asked.push([appId, wait]);
    return Promise.resolve(ends.answer);
  },
  cloudHoldLaunch: () => Promise.resolve({ ok: true, held: false }),
  cloudBeforePlay: () => Promise.resolve({ ok: true, differing: [], restored: 0 }),
}));
vi.mock("./CloudDifferModal", () => ({ showCloudDiffer: () => undefined }));
// ./host reaches for a service that only exists inside Steam.
vi.mock("./host", () => ({
  addEventListener: () => () => undefined,
  removeEventListener: () => undefined,
}));
// Pulls in ./steamui, which needs Steam's webpack chunk to exist. There is no
// DOM here on purpose -- see the repo's test notes.
vi.mock("./CloudFetchModal", () => ({ showCloudFetch: () => () => undefined }));
vi.mock("./LaunchFailedModal", () => ({
  showLaunchFailed: (_appId: number, title: string) => {
    ends.shown.push(title);
  },
}));
vi.mock("./addedGames", () => ({ addedGame: () => ({ title: "Golden Sun" }) }));
vi.mock("./logError", () => ({ logError: () => undefined }));

const { watchOne } = await import("./playWatch");

const TICK = 4000;

beforeEach(() => {
  vi.useFakeTimers();
  running.ids = [];
  copied.calls = [];
  ends.answer = { ended: false };
  ends.asked = [];
  ends.shown = [];
});

afterEach(() => {
  vi.runOnlyPendingTimers();
  vi.useRealTimers();
});

describe("watchOne", () => {
  it("copies once the game it was given has gone", () => {
    running.ids = [77];
    watchOne(77, "emu:xenia");
    vi.advanceTimersByTime(TICK * 2);
    expect(copied.calls).toEqual([]);

    running.ids = [];
    vi.advanceTimersByTime(TICK);
    expect(copied.calls).toEqual(["emu:xenia"]);
  });

  it("does not copy on a launch that has not been listed yet", () => {
    // The failure this prevents: Steam lists a game a moment after it says the
    // launch began, so the first look finds nothing running -- which is the
    // same thing an ended game looks like. Copying there would fire on every
    // single launch and call it the end of a session.
    running.ids = [];
    watchOne(78, "emu:rpcs3");
    vi.advanceTimersByTime(TICK * 3);
    expect(copied.calls).toEqual([]);

    running.ids = [78];
    vi.advanceTimersByTime(TICK);
    expect(copied.calls).toEqual([]);

    running.ids = [];
    vi.advanceTimersByTime(TICK);
    expect(copied.calls).toEqual(["emu:rpcs3"]);
  });

  it("stops looking once it has copied", () => {
    running.ids = [79];
    watchOne(79, "emu:xemu");
    vi.advanceTimersByTime(TICK);
    running.ids = [];
    vi.advanceTimersByTime(TICK * 5);
    expect(copied.calls).toEqual(["emu:xemu"]);
  });

  it("ignores a second watch of a game already being watched", () => {
    // A relaunch while the first watch is still live would otherwise leave two
    // intervals on one game and copy twice.
    running.ids = [80];
    watchOne(80, "emu:cemu");
    watchOne(80, "emu:cemu");
    vi.advanceTimersByTime(TICK);
    running.ids = [];
    vi.advanceTimersByTime(TICK);
    expect(copied.calls).toEqual(["emu:cemu"]);
  });

  it("gives up on a game that never ends rather than leaving a timer forever", () => {
    running.ids = [81];
    watchOne(81, "emu:ppsspp");
    vi.advanceTimersByTime(9 * 60 * 60 * 1000);
    running.ids = [];
    vi.advanceTimersByTime(TICK * 2);
    // The watch was abandoned, so nothing is copied -- and, more to the point,
    // no interval is still running eight hours later.
    expect(copied.calls).toEqual([]);
  });
});

describe("a game that closed at once", () => {
  it("is explained when it ends, after the copy is asked for", async () => {
    running.ids = [80];
    watchOne(80, "retroarch");
    await vi.advanceTimersByTimeAsync(TICK);
    ends.answer = { ended: true, failed: true, cause: "x", fix: "y" };
    running.ids = [];
    await vi.advanceTimersByTimeAsync(TICK);
    await vi.waitFor(() => expect(ends.shown).toEqual(["Golden Sun"]));
    expect(copied.calls).toEqual(["retroarch"]);
    expect(ends.asked[ends.asked.length - 1]).toEqual([80, 3]);
  });

  it("is explained even if Steam never listed it, and the watch ends", async () => {
    running.ids = [];
    watchOne(81, "retroarch");
    await vi.advanceTimersByTimeAsync(TICK);
    expect(ends.shown).toEqual([]);

    ends.answer = { ended: true, failed: true, cause: "x", fix: "y" };
    await vi.advanceTimersByTimeAsync(TICK);
    await vi.waitFor(() => expect(ends.shown).toEqual(["Golden Sun"]));
    const asked = ends.asked.length;
    await vi.advanceTimersByTimeAsync(TICK * 3);
    expect(ends.asked.length).toBe(asked);
    // Nothing ran long enough to have saves worth sending.
    expect(copied.calls).toEqual([]);
  });

  it("says nothing about a game that was played and quit", async () => {
    running.ids = [82];
    watchOne(82, "retroarch");
    await vi.advanceTimersByTimeAsync(TICK);
    ends.answer = { ended: true, failed: false };
    running.ids = [];
    await vi.advanceTimersByTimeAsync(TICK);
    await vi.waitFor(() => expect(ends.asked.length).toBeGreaterThan(0));
    expect(ends.shown).toEqual([]);
  });
});
