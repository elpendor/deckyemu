import {
  DialogBody,
  DialogButton,
  DialogButtonPrimary,
  DialogFooter,
  DialogHeader,
  Focusable,
  ModalRoot,
} from "./steamui";

import { openModal } from "./modalStack";

/**
 * A game on a desktop stopped because Steam Input doesn't wrap the
 * controller, so the emulator would get none of the buttons DeckyEmu bound
 * (`launch_gate._STEAM_INPUT_TEST`).
 *
 * **Turn on and start has the first focus**: a reflex A press should do the
 * thing that works. Start anyway lets the game try, for somebody who set the
 * emulator's controls up themselves.
 */
interface Props {
  title: string;
  emulator: string;
  /** Turn Steam Input on for this game and start it. */
  onTurnOn: () => void;
  /** Start it as it is. */
  onStartAnyway: () => void;
  closeModal?: () => void;
}

export function showSteamInputOff(props: Omit<Props, "closeModal">) {
  openModal(<SteamInputOffModal {...props} />);
}

export function SteamInputOffModal({ title, emulator, onTurnOn, onStartAnyway, closeModal }: Props) {
  return (
    <ModalRoot closeModal={closeModal}>
      <DialogHeader>{`Steam Input is off for ${title}`}</DialogHeader>
      <DialogBody>
        <div>
          {`${emulator || "The emulator"} would get your controller without the controls ` +
            "DeckyEmu set up, so its buttons wouldn't work."}
        </div>
        <div style={{ marginTop: "6px" }}>
          Turn on and start switches Steam Input on for this game, the same as its
          controller settings in Steam do.
        </div>
      </DialogBody>
      <DialogFooter>
        <Focusable style={{ display: "flex", gap: "8px" }}>
          <DialogButtonPrimary
            autoFocus
            onClick={() => {
              closeModal?.();
              onTurnOn();
            }}
          >
            Turn on and start
          </DialogButtonPrimary>
          <DialogButton
            onClick={() => {
              closeModal?.();
              onStartAnyway();
            }}
          >
            Start anyway
          </DialogButton>
          <DialogButton onClick={() => closeModal?.()}>Close</DialogButton>
        </Focusable>
      </DialogFooter>
    </ModalRoot>
  );
}
