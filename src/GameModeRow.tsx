import {
  ButtonItem,
  DropdownItem,
  Field,
  PanelSectionRow,
  ToggleField,
  type SingleDropdownOption,
} from "./steamui";
import { useEffect, useState } from "react";

import {
  getGameModeAlways,
  getGameModeScreens,
  setGameModeAlways,
  setGameModeScreen,
  type GameModeScreen,
} from "./backend";
import { OFFER_ALWAYS, showGameModeSetup } from "./GameModeSetupModal";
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
export function GameModeRow({
  gamescopeMissing,
}: {
  gamescopeMissing: boolean;
}) {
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
  const [state, setState] = useState<{
    available: boolean;
    on: boolean;
  } | null>(null);

  // Hidden unless offered, or already on when read: whoever turned it on
  // can still turn it off, and the row stays put while they do.
  const [shown, setShown] = useState(OFFER_ALWAYS);

  useEffect(() => {
    getGameModeAlways()
      .then((read) => {
        setState(read);
        if (read.on) setShown(true);
      })
      .catch((error) => logError("could not read Steam's icon", error));
  }, []);

  if (!state?.available) return null;

  return (
    <>
      {shown && (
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
                    showFailure(
                      "Couldn't change Steam's icon",
                      result.error ?? "",
                    );
                  }
                })
                .catch((error) => {
                  setState({ available: true, on: !value });
                  logError("could not change Steam's icon", error);
                });
            }}
          />
        </PanelSectionRow>
      )}
      <GameModeScreenSetting />
    </>
  );
}

/** "DP-1 · 1920x1080, 60 Hz", so two screens of one model can be told apart. */
export function screenLabel(screen: GameModeScreen): string {
  const rate = Number.parseFloat(screen.rate);
  const detail = [
    screen.size,
    Number.isFinite(rate) ? `${Math.round(rate)} Hz` : "",
  ]
    .filter(Boolean)
    .join(", ");
  return detail ? `${screen.name} · ${detail}` : screen.name;
}

/**
 * Which screen Game Mode opens on. The desktop's primary unless picked here,
 * and pinned there: left to the desktop, it followed the last click to
 * another screen each time a game closed. Shown only with two screens or
 * more, and only once Game Mode has run, which is when the list is known.
 */
function GameModeScreenSetting() {
  const [state, setState] = useState<{
    screens: GameModeScreen[];
    chosen: string;
  } | null>(null);

  useEffect(() => {
    getGameModeScreens()
      .then(setState)
      .catch((error) => logError("could not read the screens", error));
  }, []);

  if (!state || state.screens.length < 2) return null;

  const options: SingleDropdownOption[] = [
    { data: "", label: "The primary screen" },
    ...state.screens.map((screen) => ({
      data: screen.name,
      label: screenLabel(screen),
    })),
  ];
  // A screen picked earlier and unplugged since: the script falls back to
  // the primary, and so does the list.
  const known = state.screens.some((screen) => screen.name === state.chosen);

  return (
    <PanelSectionRow>
      <DropdownItem
        label="Game Mode screen"
        description="Takes effect the next time Game Mode starts."
        rgOptions={options}
        selectedOption={known ? state.chosen : ""}
        onChange={(option) => {
          const previous = state.chosen;
          const name = String(option.data);
          setState({ ...state, chosen: name });
          setGameModeScreen(name)
            .then((result) => {
              if (!result.ok) {
                setState({ ...state, chosen: previous });
                showFailure("Couldn't change the screen", result.error ?? "");
              }
            })
            .catch((error) => {
              setState({ ...state, chosen: previous });
              logError("could not change the screen", error);
            });
        }}
      />
    </PanelSectionRow>
  );
}
