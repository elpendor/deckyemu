import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * Steam's Switch to Desktop on a PC: the panel notices Steam's stalled
 * "Switching to Desktop..." dialog and asks the backend to close Game Mode.
 *
 * What matters is that it acts only on that dialog, only once it is past the
 * point Steam lets it be cancelled, and only where the backend says Steam is
 * in Game Mode on a PC; a Deck leaves Game Mode by itself. `./backend` is
 * mocked because its bindings run at import time, and `./showFailure`
 * because it renders. The window is a stand-in with just what is read.
 */

const canLeaveGameMode = vi.fn();
const leaveGameMode = vi.fn();
const showFailure = vi.fn();

vi.mock("./backend", () => ({ canLeaveGameMode, leaveGameMode }));
vi.mock("./showFailure", () => ({ showFailure }));

const { SETTLE_MS, watchSwitchToDesktop } = await import("./switchToDesktop");

interface FakeText {
  nodeType: 3;
  nodeValue: string;
  isConnected: boolean;
  drawn: boolean;
  parentElement: { getClientRects: () => unknown[] };
}

let observed: ((records: unknown[]) => void) | null;

function text(value: string, drawn = true): FakeText {
  const node: FakeText = {
    nodeType: 3,
    nodeValue: value,
    isConnected: true,
    drawn,
    parentElement: { getClientRects: () => (node.drawn ? [{}] : []) },
  };
  return node;
}

/** Steam changing a class somewhere in its window. */
function restyle() {
  observed?.([{ type: "attributes", addedNodes: [] }]);
}

/** Steam adding `node` to its window. */
function add(node: FakeText) {
  observed?.([{ type: "childList", addedNodes: [node] }]);
}

beforeEach(() => {
  vi.useFakeTimers();
  observed = null;
  class Observer {
    constructor(callback: (records: unknown[]) => void) {
      observed = callback;
    }
    observe() {}
    disconnect() {
      observed = null;
    }
  }
  const doc = { body: { nodeType: 1, ownerDocument: null }, defaultView: { MutationObserver: Observer } };
  (window as any).SteamUIStore = {
    WindowStore: { GamepadUIMainWindowInstance: { BrowserWindow: { document: doc } } },
  };
  (window as any).LocalizationManager = {
    LocalizeString: (token: string) =>
      token === "#SwitchingToDesktop" ? "Switching to Desktop..." : undefined,
  };
  canLeaveGameMode.mockResolvedValue(true);
  leaveGameMode.mockResolvedValue({ ok: true, error: "" });
});

afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
  delete (window as any).SteamUIStore;
});

describe("watchSwitchToDesktop", () => {
  it("leaves Game Mode once Steam's dialog has stayed up past its cancel", async () => {
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    add(text("Library"));
    add(text("Switching to Desktop..."));
    await vi.advanceTimersByTimeAsync(SETTLE_MS - 100);
    expect(leaveGameMode).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(200);
    expect(leaveGameMode).toHaveBeenCalledTimes(1);
    stop();
  });

  it("leaves it alone when the dialog was cancelled in time", async () => {
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    const line = text("Switching to Desktop...");
    add(line);
    line.isConnected = false;
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 100);
    expect(leaveGameMode).not.toHaveBeenCalled();
    stop();
  });

  it("catches the same dialog shown again after a cancel", async () => {
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    const line = text("Switching to Desktop...");
    add(line);
    line.drawn = false;
    restyle();
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 100);
    expect(leaveGameMode).not.toHaveBeenCalled();
    line.drawn = true;
    restyle();
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 100);
    expect(leaveGameMode).toHaveBeenCalledTimes(1);
    stop();
  });

  it("catches a dialog already up when the panel loads", async () => {
    const line = text("Switching to Desktop...");
    const body = (window as any).SteamUIStore.WindowStore.GamepadUIMainWindowInstance
      .BrowserWindow.document.body;
    body.ownerDocument = {
      createTreeWalker: () => {
        let done = false;
        return { nextNode: () => (done ? null : ((done = true), line)) };
      },
    };
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 100);
    expect(leaveGameMode).toHaveBeenCalledTimes(1);
    stop();
  });

  it("ignores the words where they are not drawn", async () => {
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    add(text("Switching to Desktop...", false));
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 100);
    expect(leaveGameMode).not.toHaveBeenCalled();
    stop();
  });

  it("does not watch where Steam is not in Game Mode on a PC", async () => {
    canLeaveGameMode.mockResolvedValue(false);
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    expect(observed).toBeNull();
    stop();
  });

  it("says so when the backend could not close it", async () => {
    leaveGameMode.mockResolvedValue({ ok: false, error: "Steam's command was not found." });
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    add(text("Switching to Desktop..."));
    await vi.advanceTimersByTimeAsync(SETTLE_MS + 100);
    expect(showFailure).toHaveBeenCalledWith(
      "Couldn't switch to the desktop",
      "Steam's command was not found.",
    );
    stop();
  });

  it("stops watching when stopped", async () => {
    const stop = watchSwitchToDesktop();
    await vi.advanceTimersByTimeAsync(0);
    stop();
    expect(observed).toBeNull();
  });
});
