import { useEffect, useState } from "react";
import { DialogButton, Focusable, ModalRoot } from "./steamui";

import {
  liveSendStart,
  liveSendStatus,
  liveSendStop,
  type LiveSendStatus,
} from "./backend";
import { ProgressBar, humanSize } from "./TransferModal";
import { keepAwake } from "./keepAwake";
import { logError } from "./logError";
import { device } from "./device";

const TITLE = {
  fontSize: "20px",
  fontWeight: 600,
  marginBottom: "8px",
} as const;
const TEXT = { fontSize: "14px", lineHeight: 1.5 } as const;
const CODE = {
  fontSize: "44px",
  fontWeight: 700,
  letterSpacing: "0.18em",
  fontVariantNumeric: "tabular-nums",
  margin: "14px 0",
} as const;

/**
 * This device's side of a live transfer: it offers everything, shows the
 * code the other one types, and says what is happening. The other device
 * picks what to take (see livetransfer.py). Sending stops when this closes,
 * and the device stays awake until then.
 */
export function SendLiveModal({ closeModal }: { closeModal?: () => void }) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [error, setError] = useState("");
  const [status, setStatus] = useState<LiveSendStatus>({ running: false });
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    const letSleep = keepAwake();
    let stopped = false;
    liveSendStart()
      .then((result) => {
        if (stopped) return;
        if (!result.ok) setError(result.error ?? "Sending couldn't start.");
        else {
          setCode(result.code ?? "");
          setName(result.name ?? "");
          setAddress(result.address ?? "");
        }
      })
      .catch((startError) => {
        logError("could not start sending", startError);
        setError("Sending couldn't start.");
      });
    const timer = window.setInterval(() => {
      liveSendStatus()
        .then((now) => {
          if (stopped) return;
          setStatus(now);
          setUnread(0);
        })
        .catch((statusError) => {
          logError("could not read the sending status", statusError);
          if (!stopped) setUnread((count) => count + 1);
        });
    }, 1000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
      letSleep();
      liveSendStop().catch((stopError) =>
        logError("could not stop sending", stopError),
      );
    };
  }, []);

  const sent = status.sent ?? 0;
  let state: string;
  // A few seconds of no answer: what was shown may no longer be so.
  if (unread >= 3) state = "Can't tell how sending is going. Keep this open.";
  else if (status.finished) state = `Done. ${status.peer} has everything it picked.`;
  else if (status.locked)
    state = "Too many wrong codes. Close this and send again.";
  else if (status.peer && sent > 0)
    state = `Sending to ${status.peer}: ${humanSize(sent)} so far.`;
  else if (status.peer)
    state = `Connected to ${status.peer}. Waiting for it to pick.`;
  else state = "Waiting for the other device.";

  return (
    <ModalRoot closeModal={closeModal}>
      <div style={TITLE}>Send to another Deck or PC</div>
      {error ? (
        <div style={TEXT}>{error}</div>
      ) : (
        <>
          <div style={TEXT}>
            {`On the other Deck or PC, press Receive under Add a game in DeckyEmu, ` +
              `pick ${name ? `"${name}"` : `this ${device()}`}, and type this code:`}
          </div>
          <div style={CODE}>{code || "······"}</div>
          <div style={TEXT}>{state}</div>
          {/* Moving, without a fraction: the other device picked what it takes,
              and only it knows how much that is. */}
          {status.active && !status.finished && (
            <div style={{ marginTop: "8px" }}>
              <ProgressBar fraction={-1} />
            </div>
          )}
          <div
            style={{
              ...TEXT,
              fontSize: "13px",
              opacity: 0.7,
              marginTop: "10px",
            }}
          >
            {`Both need to be on the same network. Keep this open until the other one ` +
              `says it's done.` +
              (address
                ? ` If it doesn't show up there, press Type its address and type ${address}.`
                : "")}
          </div>
        </>
      )}
      <Focusable style={{ display: "flex", gap: "8px", marginTop: "14px" }}>
        <DialogButton autoFocus onClick={() => closeModal?.()}>
          {status.finished || error ? "Close" : "Stop sending"}
        </DialogButton>
      </Focusable>
    </ModalRoot>
  );
}
