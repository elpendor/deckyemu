/**
 * Keeping Steam's controller focus inside a dialog frame. A `.ts` module so
 * vitest can reach it: anything that renders imports `react`, which only Steam
 * provides.
 */

export interface FrameHandle {
  TakeFocus?: () => void;
  BFocusWithin?: () => boolean;
  NavTree?: () => FrameTree | null | undefined;
}

/** The part of Steam's navigation tree for a dialog layer that is used here. */
interface FrameTree {
  BIsActive?: () => boolean;
  OnActivateCallbacks?: { Register?: (callback: () => void) => { Unregister?: () => void } | undefined };
}

/**
 * Bring focus back into the frame when this dialog is the one in front and
 * nothing inside it has focus.
 *
 * Steam gives a dialog's controls B and the D-pad only through the focused
 * control and its ancestors. When the focused control is removed -- removing
 * the last game from "Added games" took the row and its button with it --
 * Steam moves focus to the dialog layer's root, which is above this frame, so
 * B never reached `onCancel` and the dialog could not be closed. Only while
 * this dialog's tree is active, so a dialog stacked on top keeps its focus.
 */
export function reclaimFocus(handle: FrameHandle | null): void {
  if (!handle || handle.BFocusWithin?.()) return;
  if (!handle.NavTree?.()?.BIsActive?.()) return;
  handle.TakeFocus?.();
}
