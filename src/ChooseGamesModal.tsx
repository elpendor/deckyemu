import { useMemo, useState } from "react";
import {
  ButtonItem,
  DialogButton,
  DialogButtonPrimary,
  Focusable,
  ModalRoot,
  ToggleField,
} from "./steamui";

import type { RestoreGame } from "./backend";
import { humanSize } from "./TransferModal";
import { openModal } from "./modalStack";
import { device } from "./device";
import { gamesSummary, systemsOf } from "./restorePick";

const TITLE = { fontSize: "20px", fontWeight: 600 } as const;
const SUBTITLE = {
  fontSize: "13px",
  opacity: 0.7,
  margin: "2px 0 10px",
} as const;
const FOOTER = { display: "flex", gap: "8px", marginTop: "4px" } as const;

interface Props {
  games: RestoreGame[];
  picked: string[];
  /** Every change, as it happens: closing keeps what was picked. */
  onChange: (picked: string[]) => void;
  closeModal?: () => void;
}

/** Said of a game this machine lists but whose files it has lost (picking
 *  it is how they come back), or already has: picking it copies nothing. */
const lost = (game: RestoreGame) =>
  game.missing_here
    ? ` · Missing on this ${device()}`
    : game.here
      ? ` · On this ${device()}`
      : "";

const bytesOf = (list: RestoreGame[]) =>
  list.reduce((sum, game) => sum + game.bytes, 0);

/**
 * Which games' ROMs go: for a backup, a restore, and a transfer.
 *
 * One row per system. A system with one game is that game's toggle; one with
 * several opens its own list, so dozens of games never share one screen with
 * the rest of the choices. B goes back from a system to the systems, and
 * closes this from there, keeping what was picked.
 */
export function showChooseGames(props: Omit<Props, "closeModal">) {
  openModal(<ChooseGamesModal {...props} />);
}

export function ChooseGamesModal({
  games,
  picked: initial,
  onChange,
  closeModal,
}: Props) {
  const [picked, setPicked] = useState(initial);
  const [system, setSystem] = useState("");
  const systems = useMemo(() => systemsOf(games), [games]);

  const pickedIn = (list: RestoreGame[]) =>
    list.filter((game) => picked.includes(game.id));
  const toggle = (ids: string[], on: boolean) => {
    const next = on
      ? [...new Set([...picked, ...ids])]
      : picked.filter((id) => !ids.includes(id));
    setPicked(next);
    onChange(next);
  };
  const summary = (list: RestoreGame[]) =>
    gamesSummary(
      pickedIn(list).length,
      list.length,
      humanSize(bytesOf(pickedIn(list))),
    );

  const back = () => (system ? setSystem("") : closeModal?.());
  const footer = (
    <Focusable flow-children="row" style={FOOTER}>
      <DialogButtonPrimary onClick={back}>Done</DialogButtonPrimary>
      {/* One press to clear, where the All games switch, off while some
          are picked, would take two: on, then off. */}
      {!system && picked.length > 0 && (
        <DialogButton
          onClick={() =>
            toggle(
              games.map((game) => game.id),
              false,
            )
          }
        >
          None
        </DialogButton>
      )}
    </Focusable>
  );

  const open = systems.find((one) => one.name === system);
  if (open) {
    const ids = open.games.map((game) => game.id);
    return (
      <ModalRoot closeModal={back} bAllowFullSize>
        <div style={TITLE}>{open.name}</div>
        <div style={SUBTITLE}>{summary(open.games)}</div>
        <ToggleField
          autoFocus
          label="All games"
          checked={pickedIn(open.games).length === ids.length}
          onChange={(on) => toggle(ids, on)}
        />
        {open.games.map((game) => (
          <ToggleField
            key={game.id}
            label={game.title}
            description={humanSize(game.bytes) + lost(game)}
            checked={picked.includes(game.id)}
            onChange={(on) => toggle([game.id], on)}
          />
        ))}
        {footer}
      </ModalRoot>
    );
  }

  return (
    <ModalRoot closeModal={back} bAllowFullSize>
      <div style={TITLE}>Choose games</div>
      <div style={SUBTITLE}>{summary(games)}</div>
      {/* Every game on or off at once, as each system's list has for its own:
          the quick way to pick a few out of many is none, then those. */}
      <ToggleField
        autoFocus
        label="All games"
        checked={picked.length === games.length}
        onChange={(on) =>
          toggle(
            games.map((game) => game.id),
            on,
          )
        }
      />
      {systems.map((one) => {
        const ids = one.games.map((game) => game.id);
        if (one.games.length === 1) {
          const game = one.games[0];
          return (
            <ToggleField
              key={one.name}
              label={one.name}
              description={`${game.title} · ${humanSize(game.bytes)}${lost(game)}`}
              checked={picked.includes(game.id)}
              onChange={(on) => toggle(ids, on)}
            />
          );
        }
        return (
          <ButtonItem
            key={one.name}
            label={one.name}
            description={summary(one.games)}
            onClick={() => setSystem(one.name)}
          >
            Choose
          </ButtonItem>
        );
      })}
      {footer}
    </ModalRoot>
  );
}
