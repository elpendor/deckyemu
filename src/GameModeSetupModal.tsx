import {
  DialogBody,
  DialogButton,
  DialogButtonPrimary,
  DialogButtonSecondary,
  DialogFooter,
  DialogHeader,
  ModalRoot,
  ToggleField,
} from "./steamui";
import { useEffect, useState } from "react";

import { getGameModeAlways, startGameMode } from "./backend";
import { logError } from "./logError";
import { openModal } from "./modalStack";
import { showFailure } from "./showFailure";
import { runningGames } from "./steam";

interface Props {
  /** Set when a launch was stopped for it: the game that needs Game Mode. */
  game?: string;
  closeModal?: () => void;
}

/**
 * Restart Steam in Game Mode, and offer to make its icon do that every time.
 *
 * One dialog for both ways in -- the panel's row and a game stopped by its
 * launcher (launch_gate) -- so the question is asked the same way wherever it
 * is met. The switch starts off: DeckyEmu does not work properly outside
 * Game Mode, but replacing Steam's icon is the user's to agree to, and a
 * switch already on would agree for anyone who presses Switch unread. Left
 * off, the next Play outside Game Mode brings this dialog, and the offer, back.
 */
/**
 * "Always open Steam in Game Mode" (Steam's own icon opens Game Mode) is
 * hidden for now. Settings → Library still lists it for anyone who had it on.
 */
export const OFFER_ALWAYS = false;

export function showGameModeSetup(game?: string) {
  openModal(<GameModeSetupModal game={game} />);
}

export function GameModeSetupModal({ game, closeModal }: Props) {
  const [busy, setBusy] = useState(false);
  const [always, setAlways] = useState(false);
  // Whether the icon already opens Game Mode. Until known, and when it does,
  // there is nothing to offer and the switch is left out.
  const [alreadyOn, setAlreadyOn] = useState<boolean | null>(null);
  // Without gamescope a restart can only fail, and a launch stopped for Game
  // Mode would stop again at every Play: say what to install instead.
  const [gamescopeMissing, setGamescopeMissing] = useState(false);

  useEffect(() => {
    getGameModeAlways()
      .then((state) => {
        setAlreadyOn(state.on);
        setGamescopeMissing(!!state.gamescope_missing);
      })
      .catch((error) => logError("could not read Steam's icon", error));
  }, []);

  const restart = async () => {
    setBusy(true);
    try {
      const result = await startGameMode(
        OFFER_ALWAYS && alreadyOn === false && always,
      );
      if (!result.ok) {
        showFailure("Couldn't switch to Game Mode", result.error ?? "");
        setBusy(false);
      }
      // Steam closes, and this dialog with it.
    } catch (error) {
      logError("could not start Game Mode", error);
      setBusy(false);
    }
  };

  // Steam closing takes a running game with it, so say which. A stopped
  // launch never started, so it is not among them.
  const running = runningGames().map((one) => one.title);
  const title = game ? `${game} needs Game Mode` : "Switch to Game Mode";
  const paragraph = { marginTop: "0.75rem" };

  if (gamescopeMissing) {
    return (
      <ModalRoot closeModal={closeModal}>
        <DialogHeader>{title}</DialogHeader>
        <DialogBody>
          Your emulated games need Steam&apos;s Game Mode, and Game Mode needs
          gamescope, which this PC doesn&apos;t have.
          <div style={paragraph}>
            Install it from your software center (on Fedora: sudo dnf install
            gamescope), then open Steam again.
          </div>
        </DialogBody>
        <DialogFooter>
          <DialogButton autoFocus onClick={() => closeModal?.()}>
            OK
          </DialogButton>
        </DialogFooter>
      </ModalRoot>
    );
  }

  return (
    <ModalRoot closeModal={closeModal}>
      <DialogHeader>{title}</DialogHeader>
      <DialogBody>
        Game Mode is Steam full screen, the way a Steam Deck runs it. Your
        emulated games need it for the Steam button and your controller layout
        to work in them.
        {(game || running.length > 0) && (
          <div style={paragraph}>
            {running.length > 0 &&
              `${running.join(", ")} will close, and anything unsaved is lost. `}
            {game && "Press Play again once Steam is back."}
          </div>
        )}
        <div style={paragraph}>
          Next time, open Steam (Game Mode) from your app menu.
        </div>
        <div style={paragraph}>
          To get back to your desktop, choose Power in Steam&apos;s menu.
        </div>
        {OFFER_ALWAYS && alreadyOn === false && (
          <div style={paragraph}>
            <ToggleField
              label="Always open Steam in Game Mode"
              description="Steam's icon opens Game Mode. Steam (Desktop) in your app menu opens the usual window."
              checked={always}
              disabled={busy}
              onChange={setAlways}
            />
          </div>
        )}
      </DialogBody>
      <DialogFooter>
        {/* Focus here, not on the switch above, so a quick A restarts rather
            than turning "Always" off. */}
        <DialogButtonPrimary
          className="Stacked"
          autoFocus
          disabled={busy}
          onClick={() => void restart()}
        >
          {busy ? "Switching..." : "Switch to Game Mode"}
        </DialogButtonPrimary>
        <DialogButtonSecondary disabled={busy} onClick={() => closeModal?.()}>
          Not now
        </DialogButtonSecondary>
      </DialogFooter>
    </ModalRoot>
  );
}
