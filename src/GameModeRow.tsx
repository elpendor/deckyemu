import { ButtonItem, PanelSectionRow } from "./steamui";
import { useState } from "react";

import { startGameMode } from "./backend";
import { logError } from "./logError";
import { showFailure } from "./showFailure";

/**
 * On a desktop whose Steam is outside gamescope: say so, and restart it inside.
 *
 * Inside gamescope Steam draws its in-game menu and knows which game is in
 * front, as on a Deck; outside it, neither reaches a flatpak emulator. So this
 * is the one fix for every emulator, rather than one per emulator. The same
 * thing is in the desktop's app menu as "Steam (Game Mode)".
 */
export function GameModeRow() {
  const [starting, setStarting] = useState(false);

  const start = async () => {
    setStarting(true);
    try {
      const result = await startGameMode();
      if (!result.ok) {
        showFailure("Could not start Game Mode", result.error ?? "");
        setStarting(false);
      }
      // On success Steam closes, and this panel with it.
    } catch (error) {
      logError("could not start Game Mode", error);
      setStarting(false);
    }
  };

  return (
    <PanelSectionRow>
      <ButtonItem
        layout="below"
        label="Steam is not in Game Mode"
        description="In games, the Steam button's menu and the controller need Steam to run in Game Mode, as on a Steam Deck. Steam restarts; it is also in your app menu as Steam (Game Mode)."
        disabled={starting}
        onClick={() => void start()}
      >
        {starting ? "Restarting Steam..." : "Restart in Game Mode"}
      </ButtonItem>
    </PanelSectionRow>
  );
}
