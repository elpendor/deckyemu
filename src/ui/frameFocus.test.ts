import { describe, expect, it, vi } from "vitest";

/*
 * A dialog whose focused control is removed must take focus back, or B cannot
 * close it: Steam routes B through the focused control and its ancestors, and
 * after a removal focus sits on the dialog layer's root, above the frame that
 * handles B. Seen with "Added games" after removing the last game.
 */

import { reclaimFocus } from "./frameFocus";

function handle({ within, active }: { within: boolean; active: boolean | null }) {
  const TakeFocus = vi.fn();
  return {
    TakeFocus,
    BFocusWithin: () => within,
    NavTree: () => (active === null ? null : { BIsActive: () => active }),
  };
}

describe("reclaimFocus", () => {
  it("takes focus when the dialog is in front and nothing inside it has focus", () => {
    const frame = handle({ within: false, active: true });
    reclaimFocus(frame);
    expect(frame.TakeFocus).toHaveBeenCalledOnce();
  });

  it("leaves focus alone when something inside already has it", () => {
    const frame = handle({ within: true, active: true });
    reclaimFocus(frame);
    expect(frame.TakeFocus).not.toHaveBeenCalled();
  });

  it("never takes focus from a dialog stacked on top", () => {
    const frame = handle({ within: false, active: false });
    reclaimFocus(frame);
    expect(frame.TakeFocus).not.toHaveBeenCalled();
  });

  it("does nothing on a Steam that offers no tree", () => {
    const frame = handle({ within: false, active: null });
    reclaimFocus(frame);
    expect(frame.TakeFocus).not.toHaveBeenCalled();
    expect(() => reclaimFocus(null)).not.toThrow();
  });
});
