import { forwardRef, useEffect, useRef, useState, type FC, type ReactNode } from "react";

import { DialogButtonPrimary, DialogButtonSecondary, Focusable } from "../steamui/base";
import { reclaimFocus, type FrameHandle } from "./frameFocus";
import { styled } from "./styles";

type Any = Record<string, any>;

const join = (...names: Array<string | false | undefined>) => names.filter(Boolean).join(" ");

/**
 * Steam's dialog layout pieces. Its own are plain elements carrying these
 * global class names, which have not changed in years, so nothing is looked up.
 */
function classed(name: string, focusable: boolean): FC<Any> {
  const component = forwardRef<unknown, Any>(({ className, ...rest }, ref) =>
    focusable
      ? <Focusable {...rest} ref={ref} className={join(name, className)} />
      : <div {...rest} ref={ref as never} className={join(name, className)} />,
  );
  component.displayName = name;
  return component as unknown as FC<Any>;
}

export const DialogHeader = classed("DialogHeader", false);
export const DialogBody = classed("DialogBody", true);
export const DialogBodyText = classed("DialogBodyText", false);
export const DialogFooter = classed("DialogFooter", false);

/**
 * Steam draws its own window over a running game only while it is told a
 * dialog is up -- its composition reads this flag, and Steam's own dialog
 * frame sets it for as long as it is mounted. Without it a dialog opened
 * during a game exists but is never shown. Counted, because one of our
 * dialogs can open another and only the last one closing may clear it.
 */
let globalDialogs = 0;
function showingGlobalDialog(on: boolean): void {
  globalDialogs = Math.max(0, globalDialogs + (on ? 1 : -1));
  try {
    const main = (window as unknown as { SteamUIStore?: Any }).SteamUIStore?.WindowStore
      ?.GamepadUIMainWindowInstance;
    main?.SetShowingGlobalModal?.(globalDialogs > 0);
  } catch (error) {
    console.error("[deckyemu] could not mark a dialog as showing", error);
  }
}


export interface ModalRootProps extends Any {
  closeModal?: () => void;
  onCancel?: () => unknown;
  bAllowFullSize?: boolean;
  bDestructiveWarning?: boolean;
  bDisableBackgroundDismiss?: boolean;
  bHideCloseIcon?: boolean;
  className?: string;
  children?: ReactNode;
}

/**
 * A dialog's frame, shown through Steam's modal manager (`showModal`), which
 * hands it `closeModal`. B, and a tap outside the box, cancel: `onCancel`
 * runs, and the dialog closes unless it returned something truthy -- the rule
 * Steam's own frame follows.
 */
export function ModalRoot({
  closeModal, onCancel, bAllowFullSize, bDisableBackgroundDismiss, className, children,
  bDestructiveWarning: _destructive, bHideCloseIcon: _noClose, onOK: _ok, ...rest
}: ModalRootProps) {
  const cancel = () => {
    if (!onCancel?.()) closeModal?.();
  };
  // Steam's navigation handle for the frame. Focus otherwise stays on the
  // dialog layer's root, which holds no control, so the D-pad has nowhere to
  // move it from. At mount the layer's tree is not active yet and taking
  // focus does nothing, so it is retried until focus is inside.
  const frame = useRef<FrameHandle | null>(null);
  // And the browser's focus, as Steam's own frame takes it: that is what makes
  // the window holding the dialog the active one, so Quick Access closes
  // instead of staying in front of a dialog opened from it.
  const element = useRef<HTMLElement | null>(null);
  useEffect(() => {
    showingGlobalDialog(true);
    return () => showingGlobalDialog(false);
  }, []);
  useEffect(() => {
    const el = element.current;
    if (el && !el.contains(el.ownerDocument.activeElement)) el.focus();
    let tries = 0;
    let timer = 0;
    const attempt = () => {
      const handle = frame.current;
      if (!handle || handle.BFocusWithin?.()) return;
      handle.TakeFocus?.();
      if (++tries < 10) timer = window.setTimeout(attempt, 50);
    };
    attempt();
    return () => window.clearTimeout(timer);
  }, []);
  // After every render, since what had focus may be gone with it; a tick
  // later too, in case Steam moves focus off the removed control only after
  // the commit. And whenever this dialog comes back to the front: a dialog
  // stacked on it, like a removal's confirmation, closes with the control it
  // was opened from possibly already removed.
  useEffect(() => {
    reclaimFocus(frame.current);
    const timer = window.setTimeout(() => reclaimFocus(frame.current), 0);
    return () => window.clearTimeout(timer);
  });
  useEffect(() => {
    const subscription = frame.current?.NavTree?.()?.OnActivateCallbacks?.Register?.(
      () => reclaimFocus(frame.current),
    );
    return () => subscription?.Unregister?.();
  }, []);
  // `focusableIfEmpty`: a dialog left with no control in it -- "Added games"
  // once its last game is removed -- otherwise has nowhere for focus to go,
  // TakeFocus fails, and B, which reaches `onCancel` only through a focused
  // node inside the frame, does nothing. Measured: with it, the frame takes
  // focus and B closes the dialog.
  return (
    <Focusable className="dek-modal" onCancel={cancel} navRef={frame} ref={element} tabIndex={-1}
      focusableIfEmpty>
      <div className="dek-modal-backdrop" ref={styled}
        onClick={bDisableBackgroundDismiss ? undefined : cancel} />
      {/* A column, said outright: unset, Steam infers the flow from the CSS,
          which lays this out as a flex row, so up and down could not move
          between a list and the buttons under it. */}
      <Focusable
        flow-children="column"
        {...rest}
        role="dialog"
        className={join(
          "DialogContent _DialogLayout GenericDialogBase GenericConfirmDialog",
          bAllowFullSize && "DialogContentFullSize",
          className,
        )}
      >
        <div className="DialogContent_InnerWidth">{children}</div>
      </Focusable>
    </Focusable>
  );
}

export interface ConfirmModalProps extends ModalRootProps {
  strTitle?: ReactNode;
  strDescription?: ReactNode;
  strOKButtonText?: ReactNode;
  strCancelButtonText?: ReactNode;
  strMiddleButtonText?: ReactNode;
  onOK?: () => unknown;
  onMiddleButton?: () => void;
  bAlertDialog?: boolean;
  bOKDisabled?: boolean;
  bCancelDisabled?: boolean;
  bMiddleDisabled?: boolean;
  /**
   * Focus Cancel first, for an OK that cannot be undone. Defaults to on for a
   * destructive one: a stray A must not delete anything.
   */
  bFocusCancel?: boolean;
}

/**
 * Title, text and buttons, laid out with the same global classes as Steam's.
 * OK first and focused, as Steam has it, unless destructive; an alert has OK
 * alone.
 */
export function ConfirmModal(props: ConfirmModalProps) {
  const {
    strTitle, strDescription, strOKButtonText, strCancelButtonText, strMiddleButtonText,
    onOK, onCancel, onMiddleButton, bAlertDialog, bOKDisabled, bCancelDisabled,
    bMiddleDisabled, bFocusCancel, closeModal, children, ...rest
  } = props;
  const [busy, setBusy] = useState(false);

  const ok = async () => {
    if (bOKDisabled || busy) return;
    setBusy(true);
    try {
      await onOK?.();
    } finally {
      setBusy(false);
    }
    closeModal?.();
  };
  const cancel = () => {
    onCancel?.();
    closeModal?.();
  };
  const middle = () => {
    onMiddleButton?.();
    closeModal?.();
  };

  let buttons: ReactNode;
  if (bAlertDialog) {
    buttons = (
      <DialogButtonPrimary onClick={ok} disabled={bOKDisabled}>
        {strOKButtonText ?? "Close"}
      </DialogButtonPrimary>
    );
  } else {
    buttons = (
      <Focusable
        className={strMiddleButtonText
          ? "DialogThreeColLayout _DialogColLayout"
          : "DialogTwoColLayout _DialogColLayout"}
        flow-children="row"
      >
        <DialogButtonPrimary onClick={ok} disabled={bOKDisabled}>
          {strOKButtonText ?? "OK"}
        </DialogButtonPrimary>
        {strMiddleButtonText && (
          <DialogButtonSecondary onClick={middle} disabled={bMiddleDisabled}>
            {strMiddleButtonText}
          </DialogButtonSecondary>
        )}
        <DialogButtonSecondary onClick={cancel} disabled={bCancelDisabled}
          autoFocus={bFocusCancel ?? Boolean(rest.bDestructiveWarning)}>
          {strCancelButtonText ?? "Cancel"}
        </DialogButtonSecondary>
      </Focusable>
    );
  }

  return (
    <ModalRoot {...rest} closeModal={closeModal} onCancel={() => { onCancel?.(); return false; }}>
      <DialogHeader role="heading" aria-level={2}>{strTitle || " "}</DialogHeader>
      <DialogBody>
        <DialogBodyText>
          {strDescription}
          {children}
        </DialogBodyText>
        <DialogFooter>{buttons}</DialogFooter>
      </DialogBody>
    </ModalRoot>
  );
}
