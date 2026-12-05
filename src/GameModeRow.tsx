import { ButtonItem, Field, PanelSectionRow, ToggleField } from "./steamui";
import { useEffect, useState } from "react";

import { getGameModeAlways, setGameModeAlways } from "./backend";
import { showGameModeSetup } from "./GameModeSetupModal";
import { logError } from "./logError";
import { showFailure } from "./showFailure";

/** The row's heading: what the user loses, not which program is missing. */
const HEADING = "Your games won't get the Steam menu";

/**
 * On a desktop whose Steam is outside gamescope: say so, and set it up.
 *
 * Inside gamescope Steam draws its in-game menu and knows which game is in
 * front, as on a Deck; outside it, neither reaches a flatpak emulator. So this
 * is the one fix for every emulator, rather than one per emulator. The button
 * opens the setup dialog, which restarts Steam and offers to make its icon do
 * that every time.
 */
export function GameModeRow({ gamescopeMissing }: { gamescopeMissing: boolean }) {
  // No button that cannot work: without gamescope the restart only fails.
  if (gamescopeMissing) {
    return (
      <PanelSectionRow>
        <Field
          label={HEADING}
          description="They need Steam's Game Mode, which needs gamescope. Install it from your software center (on Fedora: sudo dnf install gamescope), then open this panel again."
        />
      </PanelSectionRow>
    );
  }

  return (
    <PanelSectionRow>
      <ButtonItem
        layout="below"
        label={HEADING}
        description="They need Steam in Game Mode: full screen, the way a Steam Deck runs it."
        onClick={() => showGameModeSetup()}
      >
        Switch to Game Mode
      </ButtonItem>
    </PanelSectionRow>
  );
}

/**
 * The same switch as the setup dialog's, kept in Settings → Library so it can
 * be turned off again. It shows what the app menu actually holds, not a saved
 * wish. A Deck is always in Game Mode and gets nothing.
 */
export function GameModeSetting() {
  const [state, setState] = useState<{ available: boolean; on: boolean } | null>(null);

  useEffect(() => {
    getGameModeAlways()
      .then(setState)
      .catch((error) => logError("could not read Steam's icon", error));
  }, []);

  if (!state?.available) return null;

  return (
    <PanelSectionRow>
      <ToggleField
        label="Always open Steam in Game Mode"
        description="Steam's icon opens Game Mode, which your emulated games need. Steam (Desktop) in your app menu opens the usual window."
        checked={state.on}
        onChange={(value) => {
          setState({ available: true, on: value });
          setGameModeAlways(value)
            .then((result) => {
              if (!result.ok) {
                setState({ available: true, on: !value });
                showFailure("Couldn't change Steam's icon", result.error ?? "");
              }
            })
            .catch((error) => {
              setState({ available: true, on: !value });
              logError("could not change Steam's icon", error);
            });
        }}
      />
    </PanelSectionRow>
  );
}
