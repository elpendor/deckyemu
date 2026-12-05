import {
  DialogBody,
  DialogButton,
  DialogButtonPrimary,
  DialogFooter,
  DialogHeader,
  Focusable,
  ModalRoot,
} from "./steamui";
import { useEffect, useRef, type CSSProperties } from "react";

import type { LaunchEnded } from "./backend";
import { MUTED } from "./dialogStyle";
import { showDriverUpdate } from "./DriverUpdateModal";
import { failedHeading } from "./launchFailure";
import { openModal } from "./modalStack";
import { ReportModal } from "./ReportModal";
import { launchApp } from "./steam";

/**
 * Why a game closed as soon as it started, or crashed later.
 *
 * Without it the game goes back to the library with nothing on screen, and
 * the only explanation is a log file nobody in Game Mode can open. So: what
 * went wrong and what to do, when `launchdiag` recognises it; the exit code
 * and the end of the log always, which is what anyone helping asks for
 * first; and the diagnostic report, which carries the same log off the device
 * with the secrets struck out.
 *
 * Opened from `playWatch`, which sees the game end.
 */
interface Props {
  appId: number;
  title: string;
  ended: LaunchEnded;
  closeModal?: () => void;
}

const LOG_BOX: CSSProperties = {
  background: "rgba(0, 0, 0, 0.35)",
  borderRadius: "4px",
  padding: "8px",
  marginTop: "10px",
};

const LOG_TEXT: CSSProperties = {
  fontFamily: "monospace",
  fontSize: "13px",
  whiteSpace: "pre-wrap",
  wordBreak: "break-all",
  maxHeight: "40vh",
  overflowY: "auto",
};

export function showLaunchFailed(appId: number, title: string, ended: LaunchEnded) {
  openModal(<LaunchFailedModal appId={appId} title={title} ended={ended} />);
}

export function LaunchFailedModal({ appId, title, ended, closeModal }: Props) {
  const log = useRef<HTMLDivElement>(null);

  // The lines that explain a failure are the last ones, so the box opens on
  // them rather than on the top of the tail.
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, []);

  const driver = ended.action === "driver";
  const code =
    ended.status === undefined
      ? ""
      : `Exit code ${ended.status}, after ${ended.seconds ?? 0} seconds.`;

  return (
    <ModalRoot closeModal={closeModal}>
      <DialogHeader>{failedHeading(title, ended.kind)}</DialogHeader>
      <DialogBody>
        <div>{ended.cause}</div>
        <div style={{ marginTop: "6px" }}>{ended.fix}</div>
        {ended.log ? (
          // Focusable so a pad can reach it to scroll; it is not the first
          // stop, the buttons are (autoFocus below).
          <Focusable style={LOG_BOX} onActivate={() => {}}>
            <div ref={log} style={LOG_TEXT}>
              {ended.log}
            </div>
          </Focusable>
        ) : null}
        <div style={{ ...MUTED, marginTop: "10px" }}>{code}</div>
        {ended.log_path ? (
          <div style={{ ...MUTED, wordBreak: "break-all" }}>{`Full log: ${ended.log_path}`}</div>
        ) : null}
      </DialogBody>
      <DialogFooter>
        <Focusable style={{ display: "flex", gap: "8px" }}>
          {driver ? (
            <DialogButtonPrimary
              autoFocus
              onClick={() => {
                closeModal?.();
                showDriverUpdate({
                  title,
                  driver: ended.driver ?? "",
                  onLaunch: () => launchApp(appId),
                });
              }}
            >
              Update driver
            </DialogButtonPrimary>
          ) : (
            <DialogButtonPrimary autoFocus onClick={() => closeModal?.()}>
              Close
            </DialogButtonPrimary>
          )}
          <DialogButton
            onClick={() => {
              closeModal?.();
              openModal(<ReportModal />);
            }}
          >
            Send a report
          </DialogButton>
          {driver && <DialogButton onClick={() => closeModal?.()}>Close</DialogButton>}
        </Focusable>
      </DialogFooter>
    </ModalRoot>
  );
}
