import { useEffect, useMemo, useState } from "react";
import {
  ButtonItem,
  DialogButton,
  DialogButtonPrimary,
  Focusable,
  ModalRoot,
  ToggleField,
} from "./steamui";

import {
  fullRestoreContents,
  type RestoreContents,
  type RestoreGame,
} from "./backend";
import { humanSize } from "./TransferModal";
import { logError } from "./logError";
import { gamesSummary, pickedOrAll, systemsOf, when } from "./restorePick";

/** The backup dialog's names for the parts, so both read the same. */
const LABELS: Record<string, { label: string; note?: string }> = {
  roms: { label: "ROMs" },
  saves: { label: "Saves" },
  emulators: { label: "Emulators", note: "Reinstalled if left out" },
  firmware: { label: "BIOS and firmware" },
  settings: { label: "Settings and games" },
  signins: { label: "Cloud sign-ins" },
};

const TITLE = { fontSize: "20px", fontWeight: 600 } as const;
const SUBTITLE = {
  fontSize: "13px",
  opacity: 0.7,
  margin: "2px 0 10px",
} as const;
const NOTE = { fontSize: "13px", padding: "8px 0" } as const;
const FOOTER = { display: "flex", gap: "8px", marginTop: "4px" } as const;

interface Props {
  path: string;
  /** What was picked; null for a part or game list that is all of it. */
  onPick: (parts: string[] | null, games: string[] | null) => void;
  closeModal?: () => void;
}

/**
 * Which parts of a backup to restore, and which games' ROMs.
 *
 * Three views in one dialog, so the parts fit on one screen and the games,
 * which can be dozens, have their own: the parts; the systems, one row each;
 * and one system's games. B goes back a view, as Steam's settings pages do,
 * and only closes the dialog from the parts. A game comes back whole (its
 * discs, patches, updates and DLC) or not at all; one left out is not put on
 * the game list either, unless its ROM is already on this machine.
 * Everything starts ticked, so Continue alone restores all of it.
 */
export function RestorePickModal({ path, onPick, closeModal }: Props) {
  const [contents, setContents] = useState<RestoreContents | null>(null);
  const [error, setError] = useState("");
  const [parts, setParts] = useState<string[]>([]);
  const [games, setGames] = useState<string[]>([]);
  // "parts", "systems", or the name of the system whose games are shown.
  const [view, setView] = useState("parts");

  useEffect(() => {
    fullRestoreContents(path)
      .then((result) => {
        if (!result.ok) {
          setError(result.error ?? "This backup can't be read.");
          return;
        }
        setContents(result);
        setParts(result.parts.map((part) => part.id));
        setGames(result.games.map((game) => game.id));
      })
      .catch((readError) => {
        logError("could not read the backup's contents", readError);
        setError("This backup can't be read.");
      });
  }, [path]);

  const systems = useMemo(() => systemsOf(contents?.games ?? []), [contents]);
  const name = path.split("/").pop() ?? "";

  if (error || !contents) {
    return (
      <ModalRoot closeModal={closeModal}>
        <div style={TITLE}>What to restore</div>
        <div style={NOTE}>{error || "Reading the backup…"}</div>
        <Focusable style={FOOTER}>
          <DialogButton autoFocus onClick={() => closeModal?.()}>
            Close
          </DialogButton>
        </Focusable>
      </ModalRoot>
    );
  }

  const bytesOf = (list: RestoreGame[]) =>
    list.reduce((sum, game) => sum + game.bytes, 0);
  const pickedIn = (list: RestoreGame[]) =>
    list.filter((game) => games.includes(game.id));
  const toggleGames = (ids: string[], on: boolean) =>
    setGames((now) =>
      on
        ? [...new Set([...now, ...ids])]
        : now.filter((id) => !ids.includes(id)),
    );

  const roms = parts.includes("roms");
  const hasGames = contents.games.length > 0;
  const size = (id: string) =>
    contents.parts.find((part) => part.id === id)?.bytes ?? 0;
  // The ROMs part as picked: the games ticked, and the files no game owns,
  // which stay out when no game is picked.
  const romBytes =
    bytesOf(pickedIn(contents.games)) +
    (games.length > 0 || !hasGames ? contents.other_bytes : 0);
  const total = parts.reduce(
    (sum, id) => sum + (id === "roms" ? romBytes : size(id)),
    0,
  );
  const nothing =
    parts.length === 0 || (parts.length === 1 && roms && romBytes === 0);
  const backupBytes = contents.parts.reduce((sum, part) => sum + part.bytes, 0);

  // B on a games view goes back to the one before it, not out of the dialog.
  const back = () => setView(view === "systems" ? "parts" : "systems");
  const footer = (
    <Focusable flow-children="row" style={FOOTER}>
      <DialogButtonPrimary onClick={back}>Done</DialogButtonPrimary>
    </Focusable>
  );

  if (view !== "parts" && view !== "systems") {
    const list = systems.find((one) => one.name === view)?.games ?? [];
    const ids = list.map((game) => game.id);
    const chosen = pickedIn(list);
    return (
      <ModalRoot closeModal={back} bAllowFullSize>
        <div style={TITLE}>{view}</div>
        <div style={SUBTITLE}>
          {gamesSummary(chosen.length, list.length, humanSize(bytesOf(chosen)))}
        </div>
        <ToggleField
          autoFocus
          label="All games"
          checked={chosen.length === list.length}
          onChange={(on) => toggleGames(ids, on)}
        />
        {list.map((game) => (
          <ToggleField
            key={game.id}
            label={game.title}
            description={humanSize(game.bytes)}
            checked={games.includes(game.id)}
            onChange={(on) => toggleGames([game.id], on)}
          />
        ))}
        {footer}
      </ModalRoot>
    );
  }

  if (view === "systems") {
    const chosen = pickedIn(contents.games);
    return (
      <ModalRoot closeModal={back} bAllowFullSize>
        <div style={TITLE}>Choose games</div>
        <div style={SUBTITLE}>
          {gamesSummary(
            chosen.length,
            contents.games.length,
            humanSize(bytesOf(chosen)),
          )}
        </div>
        {systems.map((system, index) => {
          const ids = system.games.map((game) => game.id);
          const picked = pickedIn(system.games);
          const focus = index === 0 ? { autoFocus: true } : {};
          // One game: the row is the game. Several: the row opens them.
          if (system.games.length === 1) {
            const game = system.games[0];
            return (
              <ToggleField
                key={system.name}
                {...focus}
                label={system.name}
                description={`${game.title} · ${humanSize(game.bytes)}`}
                checked={picked.length === 1}
                onChange={(on) => toggleGames(ids, on)}
              />
            );
          }
          return (
            <ButtonItem
              key={system.name}
              {...focus}
              label={system.name}
              description={gamesSummary(
                picked.length,
                ids.length,
                humanSize(bytesOf(picked)),
              )}
              onClick={() => setView(system.name)}
            >
              Choose
            </ButtonItem>
          );
        })}
        {footer}
      </ModalRoot>
    );
  }

  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={TITLE}>What to restore</div>
      <div
        style={SUBTITLE}
      >{`Backup from ${when(name)} · ${humanSize(backupBytes)}`}</div>

      {contents.parts.map((part, index) => {
        const label = LABELS[part.id] ?? { label: part.id };
        const shown = part.id === "roms" && roms ? romBytes : part.bytes;
        const description = [
          part.id !== "signins" ? humanSize(shown) : "",
          label.note ?? "",
        ]
          .filter(Boolean)
          .join(" · ");
        return (
          <div key={part.id}>
            <ToggleField
              {...(index === 0 ? { autoFocus: true } : {})}
              label={label.label}
              description={description || undefined}
              checked={parts.includes(part.id)}
              onChange={(on) =>
                setParts((now) =>
                  on ? [...now, part.id] : now.filter((id) => id !== part.id),
                )
              }
            />
            {part.id === "roms" && roms && hasGames && (
              <ButtonItem
                label="Games"
                description={gamesSummary(
                  pickedIn(contents.games).length,
                  contents.games.length,
                  humanSize(bytesOf(pickedIn(contents.games))),
                )}
                onClick={() => setView("systems")}
              >
                Choose
              </ButtonItem>
            )}
          </div>
        );
      })}

      {roms && !parts.includes("settings") && size("settings") > 0 && (
        <div style={NOTE}>
          Without Settings and games, the ROMs come back but aren't added to
          your game list.
        </div>
      )}

      <div style={{ ...NOTE, opacity: 0.7 }}>
        {nothing
          ? "Nothing picked."
          : `Restores ${humanSize(total)} · ${humanSize(contents.free)} free`}
      </div>

      <Focusable flow-children="row" style={FOOTER}>
        <DialogButtonPrimary
          disabled={nothing}
          onClick={() => {
            closeModal?.();
            const [pickedParts, pickedGames] = pickedOrAll(
              contents,
              parts,
              games,
            );
            onPick(pickedParts, pickedGames);
          }}
        >
          Continue
        </DialogButtonPrimary>
        <DialogButton onClick={() => closeModal?.()}>Cancel</DialogButton>
      </Focusable>
    </ModalRoot>
  );
}
