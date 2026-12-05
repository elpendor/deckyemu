import {
  DialogBody,
  DialogButton,
  DialogButtonPrimary,
  DialogFooter,
  DialogHeader,
  Focusable,
  ModalRoot,
} from "./steamui";
import { useEffect, useState } from "react";

import { installGlDriver } from "./backend";
import { addEventListener, removeEventListener } from "./host";
import { InstallProgress } from "./InstallProgress";
import { logError } from "./logError";
import { openModal } from "./modalStack";

/**
 * Flatpak's copy of the NVIDIA driver is behind the system's, and the fix is
 * one download, done here so a player in Game Mode never needs a terminal.
 *
 * Opened before a launch (the launcher refused it, `launchGate`) and after
 * one (the game drew without the card and died, `LaunchFailedModal`).
 *
 * **Update driver has the first focus**, not Start anyway: a reflex A press
 * should do the thing that works. Start anyway is offered only before a
 * launch, where the launcher can be told to let the game try.
 */
interface Props {
  title: string;
  driver: string;
  /** Start the game, once the driver is in, or anyway. */
  onLaunch: () => void;
  /** Start it without the update. Only before a launch. */
  onStartAnyway?: () => void;
  closeModal?: () => void;
}

export function showDriverUpdate(props: Omit<Props, "closeModal">) {
  openModal(<DriverUpdateModal {...props} />);
}

export function DriverUpdateModal({ title, driver, onLaunch, onStartAnyway, closeModal }: Props) {
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState("");
  const [percent, setPercent] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    const progress = addEventListener<[text: string, percent: number]>(
      "gl_driver_progress",
      (text, value) => {
        setStatus(text);
        if (value >= 0) setPercent(value);
      },
    );
    const done = addEventListener<[ok: boolean, message: string]>(
      "gl_driver_done",
      (ok, message) => {
        setRunning(false);
        if (!ok) {
          setError(message || "The download didn't finish.");
          return;
        }
        closeModal?.();
        onLaunch();
      },
    );
    return () => {
      removeEventListener("gl_driver_progress", progress);
      removeEventListener("gl_driver_done", done);
    };
  }, [closeModal, onLaunch]);

  const update = async () => {
    setRunning(true);
    setError("");
    setStatus("Starting");
    setPercent(0);
    try {
      const result = await installGlDriver();
      if (!result.ok) {
        setRunning(false);
        setError(result.error ?? "The download couldn't start.");
      }
    } catch (startError) {
      logError("could not start the driver download", startError);
      setRunning(false);
      setError("The download couldn't start.");
    }
  };

  return (
    <ModalRoot closeModal={closeModal}>
      <DialogHeader>{`${title} needs a driver update`}</DialogHeader>
      <DialogBody>
        <div>
          {`Your NVIDIA driver was updated${driver ? ` to ${driver}` : ""}, but ` +
            "flatpak programs still use the old copy, so the game would run " +
            "without your graphics card."}
        </div>
        <div style={{ marginTop: "6px" }}>
          Update driver downloads the matching copy from Flathub, a few hundred
          megabytes, then starts the game.
        </div>
        {running && (
          <div style={{ marginTop: "10px" }}>
            <InstallProgress label="Downloading the driver" percent={percent} status={status} />
          </div>
        )}
        {error && (
          <div style={{ color: "#e35d5d", fontSize: "13px", marginTop: "10px" }}>{error}</div>
        )}
      </DialogBody>
      <DialogFooter>
        <Focusable style={{ display: "flex", gap: "8px" }}>
          <DialogButtonPrimary autoFocus disabled={running} onClick={() => void update()}>
            {error ? "Try again" : "Update driver"}
          </DialogButtonPrimary>
          {onStartAnyway && (
            <DialogButton
              disabled={running}
              onClick={() => {
                closeModal?.();
                onStartAnyway();
              }}
            >
              Start anyway
            </DialogButton>
          )}
          <DialogButton onClick={() => closeModal?.()}>Close</DialogButton>
        </Focusable>
      </DialogFooter>
    </ModalRoot>
  );
}
