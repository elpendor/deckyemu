import { useEffect, useMemo, useState } from "react";
import {
  DialogButton,
  DialogButtonPrimary,
  Focusable,
  ModalRoot,
  ToggleField,
} from "./steamui";

import { fullRestoreContents, type RestoreContents } from "./backend";
import { humanSize } from "./TransferModal";
import { logError } from "./logError";
import { pickedOrAll, systemsOf } from "./restorePick";

/** The backup dialog's names for the parts, so both read the same. */
const LABELS: Record<string, { label: string; note?: string }> = {
  roms: { label: "ROMs" },
  saves: { label: "Saves" },
  emulators: { label: "Emulators", note: "Reinstalled if left out" },
  firmware: { label: "BIOS and firmware" },
  settings: { label: "Settings and games" },
  signins: { label: "Cloud sign-ins" },
};

interface Props {
  path: string;
  /** What was picked; null for a part or game list that is all of it. */
  onPick: (parts: string[] | null, games: string[] | null) => void;
  closeModal?: () => void;
}

/**
 * Which parts of a backup to restore, and which games' ROMs. ROMs are most
 * of a backup's size, so they can be picked per system and per game; a game
 * comes back whole (its discs, patches, updates and DLC) or not at all, and
 * one left out is not put on the game list either, unless its ROM is already
 * on this machine. Everything starts ticked.
 */
export function RestorePickModal({ path, onPick, closeModal }: Props) {
  const [contents, setContents] = useState<RestoreContents | null>(null);
  const [error, setError] = useState("");
  const [parts, setParts] = useState<string[]>([]);
  const [games, setGames] = useState<string[]>([]);
  const [open, setOpen] = useState<string[]>([]);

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

  if (error || !contents) {
    return (
      <ModalRoot closeModal={closeModal}>
        <div style={{ fontSize: "20px", fontWeight: 600, marginBottom: "8px" }}>
          Restore DeckyEmu
        </div>
        <div style={{ fontSize: "13px", marginBottom: "12px" }}>
          {error || "Reading the backup…"}
        </div>
        <Focusable>
          <DialogButton autoFocus onClick={() => closeModal?.()}>
            Close
          </DialogButton>
        </Focusable>
      </ModalRoot>
    );
  }

  const roms = parts.includes("roms");
  const size = (id: string) =>
    contents.parts.find((part) => part.id === id)?.bytes ?? 0;
  const gameBytes = (ids: string[]) =>
    contents.games
      .filter((game) => ids.includes(game.id))
      .reduce((sum, game) => sum + game.bytes, 0);
  const allGameBytes = gameBytes(contents.games.map((game) => game.id));
  // What the restore writes: the parts ticked, less the games left out.
  const total =
    parts.reduce((sum, id) => sum + size(id), 0) -
    (roms ? allGameBytes - gameBytes(games) : 0) -
    (roms && games.length === 0 && contents.games.length > 0
      ? contents.other_bytes
      : 0);
  const nothing =
    parts.length === 0 || (parts.length === 1 && roms && games.length === 0);

  const toggleGames = (ids: string[], on: boolean) =>
    setGames((now) =>
      on
        ? [...new Set([...now, ...ids])]
        : now.filter((id) => !ids.includes(id)),
    );

  const romsWithoutList =
    roms &&
    !parts.includes("settings") &&
    contents.parts.some((p) => p.id === "settings");

  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={{ fontSize: "20px", fontWeight: 600, marginBottom: "8px" }}>
        What to restore
      </div>

      {contents.parts.map((part, index) => {
        const label = LABELS[part.id] ?? { label: part.id };
        const description = [
          part.id !== "signins"
            ? humanSize(
                part.id === "roms" && roms
                  ? gameBytes(games) + contents.other_bytes
                  : part.bytes,
              )
            : "",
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
            {part.id === "roms" && roms && (
              <div style={{ paddingLeft: "24px" }}>
                {systems.map((system) => {
                  const ids = system.games.map((game) => game.id);
                  const chosen = ids.filter((id) => games.includes(id));
                  const expanded = open.includes(system.name);
                  const count =
                    system.games.length === 1
                      ? "1 game"
                      : `${system.games.length} games`;
                  return (
                    <div key={system.name}>
                      <ToggleField
                        label={system.name}
                        description={
                          (chosen.length === ids.length || chosen.length === 0
                            ? count
                            : `${chosen.length} of ${count}`) +
                          ` · ${humanSize(gameBytes(chosen.length ? chosen : ids))}`
                        }
                        checked={chosen.length > 0}
                        onChange={(on) => toggleGames(ids, on)}
                      />
                      {ids.length > 1 && (
                        <Focusable style={{ padding: "2px 0 6px" }}>
                          <DialogButton
                            style={{
                              width: "auto",
                              minWidth: 0,
                              padding: "4px 14px",
                              fontSize: "13px",
                            }}
                            onClick={() =>
                              setOpen((now) =>
                                expanded
                                  ? now.filter((name) => name !== system.name)
                                  : [...now, system.name],
                              )
                            }
                          >
                            {expanded ? "Hide games" : "Pick games"}
                          </DialogButton>
                        </Focusable>
                      )}
                      {expanded &&
                        system.games.map((game) => (
                          <div key={game.id} style={{ paddingLeft: "24px" }}>
                            <ToggleField
                              label={game.title}
                              description={humanSize(game.bytes)}
                              checked={games.includes(game.id)}
                              onChange={(on) => toggleGames([game.id], on)}
                            />
                          </div>
                        ))}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}

      {romsWithoutList && (
        <div style={{ fontSize: "13px", padding: "6px 0" }}>
          Without Settings and games, the ROMs come back but aren't added to
          your game list.
        </div>
      )}

      <div style={{ fontSize: "13px", opacity: 0.8, padding: "8px 0" }}>
        {nothing
          ? "Nothing picked."
          : `Restores ${humanSize(Math.max(total, 0))}.`}
      </div>

      <Focusable flow-children="row" style={{ display: "flex", gap: "8px" }}>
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
