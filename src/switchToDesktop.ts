import { canLeaveGameMode, leaveGameMode } from "./backend";
import { logError } from "./logError";
import { showFailure } from "./showFailure";
import { steamText } from "./steam/text";

/**
 * Steam's "Switch to Desktop" on a PC in Game Mode.
 *
 * Steam answers that button only on SteamOS. Elsewhere it shows "Switching to
 * Desktop..." and goes no further. This watches what Steam adds to its window
 * for that dialog and has the backend close Game Mode, so Steam's usual window
 * opens, as on a Deck. It reads the window and changes nothing.
 */

/**
 * The dialog can be cancelled for its first 2 s (Steam's own delay), and
 * stays up for good after. Acting only once it has outlived that keeps a
 * cancel a cancel.
 */
export const SETTLE_MS = 2500;

/** Steam may build its window after this starts; checking costs one read. */
const WINDOW_CHECK_MS = 5000;

function label(): string {
  return steamText("#SwitchingToDesktop", "Switching to Desktop...").trim();
}

/** The text node under `root` that reads exactly `text`, if any. */
export function findLine(root: Node, text: string): Node | null {
  if (!text) return null;
  if (root.nodeType === 3) return root.nodeValue?.trim() === text ? root : null;
  const doc = root.ownerDocument;
  if (!doc) return null;
  const walker = doc.createTreeWalker(root, 4 /* NodeFilter.SHOW_TEXT */);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.nodeValue?.trim() === text) return node;
  }
  return null;
}

/** Still in the window and drawn, not a copy kept off screen. */
export function showing(node: Node): boolean {
  const element = node.parentElement;
  return Boolean(node.isConnected && element && element.getClientRects().length > 0);
}

function gameModeDocument(): Document | null {
  const store = (window as unknown as { SteamUIStore?: any }).SteamUIStore;
  return store?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.document ?? null;
}

/** Start watching, on a PC in Game Mode only. Returns the stop. */
export function watchSwitchToDesktop(): () => void {
  let stopped = false;
  let watched: Document | null = null;
  let observer: MutationObserver | null = null;
  let windowTimer: ReturnType<typeof setInterval> | null = null;
  let settle: ReturnType<typeof setTimeout> | null = null;
  let left = false;

  const leave = () => {
    left = true;
    stop();
    console.info("[deckyemu] Steam's Switch to Desktop: leaving Game Mode");
    leaveGameMode()
      .then((result) => {
        if (!result.ok) showFailure("Couldn't switch to the desktop", result.error ?? "");
      })
      .catch((error) => logError("could not leave Game Mode", error));
  };

  // Every copy of the dialog's line seen so far. Steam keeps a cancelled
  // dialog and shows the same one again, so a press may add nothing.
  const lines = new Set<Node>();

  const seen = (records: MutationRecord[]) => {
    if (left) return;
    const text = label();
    for (const record of records) {
      if (record.type === "characterData") {
        if (findLine(record.target, text)) lines.add(record.target);
        continue;
      }
      for (const added of Array.from(record.addedNodes)) {
        const line = findLine(added, text);
        if (line) lines.add(line);
      }
    }
    for (const line of lines) if (!line.isConnected) lines.delete(line);
    if (settle || ![...lines].some(showing)) return;
    settle = setTimeout(() => {
      settle = null;
      if ([...lines].some(showing)) leave();
    }, SETTLE_MS);
  };

  const attach = () => {
    const doc = gameModeDocument();
    if (!doc?.body || doc === watched) return;
    observer?.disconnect();
    watched = doc;
    const View = (doc.defaultView as unknown as { MutationObserver?: typeof MutationObserver })
      ?.MutationObserver ?? MutationObserver;
    observer = new View(seen);
    // Already up when this loads: one look at the whole window.
    const present = findLine(doc.body, label());
    if (present) lines.add(present);
    seen([]);
    // Classes and styles too: that is how a kept dialog is shown again.
    observer.observe(doc.body, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ["class", "style"],
    });
  };

  const stop = () => {
    stopped = true;
    observer?.disconnect();
    observer = null;
    if (windowTimer) clearInterval(windowTimer);
    windowTimer = null;
    if (settle) clearTimeout(settle);
    settle = null;
  };

  // Asked once: Steam enters or leaves Game Mode only by restarting, which
  // loads this again.
  canLeaveGameMode()
    .then((wanted) => {
      if (!wanted || stopped) return;
      attach();
      windowTimer = setInterval(attach, WINDOW_CHECK_MS);
    })
    .catch((error) => logError("could not ask whether Steam is in Game Mode", error));

  return stop;
}
