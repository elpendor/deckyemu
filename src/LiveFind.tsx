import { useEffect, useState } from "react";
import {
  DialogButton,
  DialogButtonPrimary,
  Focusable,
  ModalRoot,
  TextField,
} from "./steamui";

import { liveDiscover, livePair, type LiveDevice } from "./backend";
import { openModal } from "./modalStack";
import { logError } from "./logError";
import { parseAddress } from "./liveAddress";

const NOTE = { padding: "8px 0", fontSize: "13px", opacity: 0.8 } as const;

/**
 * The Deck and PCs on this network offering their DeckyEmu, for Restore's
 * Another Deck or PC. Looked for again every few seconds while shown, so one
 * that starts sending after this opened still turns up. Picking one asks
 * for the code it shows; once paired, `onPaired` gets a path that restores
 * like a backup's.
 */
export function LiveFind({
  autoFocus,
  onPaired,
}: {
  autoFocus: boolean;
  onPaired: (path: string, name: string) => void;
}) {
  const [devices, setDevices] = useState<LiveDevice[] | null>(null);

  useEffect(() => {
    let stopped = false;
    let timer = 0;
    const look = () => {
      liveDiscover()
        .then((result) => {
          if (!stopped) setDevices(result.devices);
        })
        .catch((error) => {
          logError("could not look for devices", error);
          // Said as nothing found, with the address to type, rather than
          // "Looking" for good.
          if (!stopped) setDevices((now) => now ?? []);
        })
        .finally(() => {
          if (!stopped) timer = window.setTimeout(look, 3000);
        });
    };
    look();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  // For when the search can't see it: a firewall on this machine, or a
  // network that doesn't pass broadcasts. The connection itself goes out
  // from here, which those let through.
  const typed = (
    <Focusable style={{ marginBottom: "8px" }}>
      <DialogButton
        autoFocus={autoFocus && (devices ?? []).length === 0}
        onClick={() => openModal(<LiveCodeModal onPaired={onPaired} />)}
      >
        Type its address
      </DialogButton>
    </Focusable>
  );
  if (devices === null) {
    return (
      <>
        <div style={NOTE}>Looking on this network...</div>
        {typed}
      </>
    );
  }
  if (devices.length === 0) {
    return (
      <>
        <div style={NOTE}>
          Nothing found yet. On the other Deck or PC, press Send under Add a
          game in DeckyEmu. Both need to be on the same network.
        </div>
        {typed}
      </>
    );
  }
  return (
    <>
      {devices.map((one, index) => (
        <Focusable
          key={`${one.address}:${one.port}`}
          style={{ marginBottom: "8px" }}
        >
          <DialogButton
            autoFocus={autoFocus && index === 0}
            onClick={() =>
              openModal(<LiveCodeModal device={one} onPaired={onPaired} />)
            }
          >
            {one.device ? `${one.name} · ${one.device}` : one.name}
          </DialogButton>
        </Focusable>
      ))}
      {typed}
    </>
  );
}

/** The code for a device found on the network, or its address and code
 *  typed, for one the search can't see. */
function LiveCodeModal({
  device,
  onPaired,
  closeModal,
}: {
  device?: LiveDevice;
  onPaired: (path: string, name: string) => void;
  closeModal?: () => void;
}) {
  const [code, setCode] = useState("");
  const [typedAddress, setTypedAddress] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const digits = code.replace(/\D/g, "");

  const connect = () => {
    const target = device ?? parseAddress(typedAddress);
    if (!target) {
      setError(
        "Type the address the other one shows, such as 192.168.0.5:41234.",
      );
      return;
    }
    if (digits.length !== 6) {
      setError("Type all six digits.");
      return;
    }
    setBusy(true);
    setError("");
    livePair(target.address, target.port, digits)
      .then((result) => {
        setBusy(false);
        if (!result.ok || !result.path) {
          setError(result.error ?? "Couldn't connect.");
          return;
        }
        closeModal?.();
        onPaired(result.path, result.name ?? device?.name ?? target.address);
      })
      .catch((pairError) => {
        setBusy(false);
        logError("could not pair", pairError);
        setError("Couldn't connect.");
      });
  };

  return (
    <ModalRoot closeModal={closeModal}>
      <div style={{ fontSize: "20px", fontWeight: 600 }}>
        {device ? `Connect to ${device.name}` : "Connect by address"}
      </div>
      <div style={{ fontSize: "13px", opacity: 0.7, margin: "2px 0 10px" }}>
        {device
          ? "Type the six-digit code it shows."
          : "Type the address and the six-digit code the other one shows."}
      </div>
      {!device && (
        <TextField
          autoFocus
          label="Address"
          value={typedAddress}
          disabled={busy}
          onChange={(event) => setTypedAddress(event.target.value)}
        />
      )}
      <TextField
        autoFocus={!!device}
        label="Code"
        value={code}
        disabled={busy}
        onChange={(event) => setCode(event.target.value)}
      />
      {error && (
        <div style={{ fontSize: "13px", padding: "8px 0" }}>{error}</div>
      )}
      <Focusable
        flow-children="row"
        style={{ display: "flex", gap: "8px", marginTop: "12px" }}
      >
        <DialogButtonPrimary disabled={busy} onClick={connect}>
          {busy ? "Connecting..." : "Connect"}
        </DialogButtonPrimary>
        <DialogButton onClick={() => closeModal?.()}>Cancel</DialogButton>
      </Focusable>
    </ModalRoot>
  );
}
