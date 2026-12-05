import {
  DialogBody,
  DialogButtonPrimary,
  DialogButtonSecondary,
  DialogFooter,
  DialogHeader,
  Focusable,
  ModalRoot,
} from "./steamui";
import type { CSSProperties } from "react";

import type { LaunchEnded } from "./backend";
import { MUTED } from "./dialogStyle";
import { openModal } from "./modalStack";
import { ReportModal } from "./ReportModal";

/**
 * Why a game closed as soon as it started.
 *
 * Without it the game goes back to the library in a second with nothing on
 * screen, and the only explanation is a log file nobody in Game Mode can open.
 * So: what went wrong and what to do, when `launchdiag` recognises it; the
 * exit code and the end of the log always, which is what anyone helping asks
 * for first; and the diagnostic report, which carries the same log off the
 * device with the secrets struck out.
 *
 * Opened from `playWatch`, which sees the game end.
 */
interface Props {
  title: string;
  ended: LaunchEnded;
  closeModal?: () => void;
}

const LOG: CSSProperties = {
  fontFamily: "monospace",
  fontSize: "11px",
  whiteSpace: "pre-wrap",
  wordBreak: "break-all",
  maxHeight: "40vh",
  overflowY: "auto",
  background: "rgba(0, 0, 0, 0.35)",
  borderRadius: "4px",
  padding: "8px",
  marginTop: "10px",
};

export function showLaunchFailed(title: string, ended: LaunchEnded) {
  openModal(<LaunchFailedModal title={title} ended={ended} />);
}

export function LaunchFailedModal({ title, ended, closeModal }: Props) {
  const code =
    ended.status === undefined
      ? ""
      : `Exit code ${ended.status}, after ${ended.seconds ?? 0}s.`;

  return (
    <ModalRoot closeModal={closeModal}>
      <DialogHeader>{`${title} closed right after starting`}</DialogHeader>
      <DialogBody>
        <div>{ended.cause}</div>
        <div style={{ marginTop: "6px" }}>{ended.fix}</div>
        <div style={{ ...MUTED, marginTop: "10px" }}>
          {code}
          {ended.log_path ? ` Full log: ${ended.log_path}` : ""}
        </div>
        {ended.log ? (
          // Focusable so a pad can scroll it; a plain div cannot take focus.
          <Focusable style={LOG} onActivate={() => {}}>
            {ended.log}
          </Focusable>
        ) : null}
      </DialogBody>
      <DialogFooter>
        <Focusable className="DialogTwoColLayout _DialogColLayout">
          <DialogButtonSecondary
            onClick={() => {
              closeModal?.();
              openModal(<ReportModal />);
            }}
          >
            Send a report
          </DialogButtonSecondary>
          <DialogButtonPrimary onClick={() => closeModal?.()}>Close</DialogButtonPrimary>
        </Focusable>
      </DialogFooter>
    </ModalRoot>
  );
}
