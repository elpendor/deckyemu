import { useEffect, useState } from "react";
import {
  ButtonItem,
  DialogButton,
  DialogButtonPrimary,
  Focusable,
  ModalRoot,
  ToggleField,
} from "./steamui";

import {
  fullRestoreCheck,
  fullRestoreContents,
  type RestoreContents,
  type RestoreGame,
} from "./backend";
import { humanSize } from "./TransferModal";
import { logError } from "./logError";
import { gamesSummary, pickedOrAll, when } from "./restorePick";
import { showChooseGames } from "./ChooseGamesModal";
import { device } from "./device";

/** The backup dialog's names for the parts, so both read the same. */
const LABELS: Record<string, { label: string; note?: string }> = {
  roms: { label: "ROMs" },
  saves: { label: "Saves" },
  emulators: { label: "Emulators", note: "Reinstalled if left out" },
  firmware: { label: "BIOS and firmware" },
  settings: { label: "Settings and games" },
  signins: { label: "Cloud sign-ins" },
};

/** "A, B, C and 4 more": a list kept to a line or two. */
function named(titles: string[]): string {
  if (titles.length <= 3) return titles.join(", ");
  return `${titles.slice(0, 3).join(", ")} and ${titles.length - 3} more`;
}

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
  /** The device it comes from, for a live move; a backup is named by date. */
  from?: string;
  /** What was picked (null for a part or game list that is all of it), and
   *  the answers to the two questions: merge keeps this machine's other games
   *  and settings, keep puts a copy of each save replaced under Restore saves.
   *  `removing` is how many games a restore without merge takes off. */
  onPick: (pick: {
    parts: string[] | null;
    games: string[] | null;
    merge: boolean;
    keep: boolean;
    removing: number;
  }) => void;
  closeModal?: () => void;
}

/**
 * Which parts of a backup to restore, and which games' ROMs.
 *
 * The parts fit on one screen; the games, which can be dozens, are chosen in
 * their own dialog (`ChooseGamesModal`), as for a backup. A game comes back
 * whole (its discs, patches, updates and DLC) or not at all; one left out is
 * not put on the game list either, unless its ROM is already on this
 * machine. Everything starts ticked, so Continue alone restores all of it.
 *
 * The questions a restore used to ask in dialogs of their own, one after
 * another, are here too: whether to keep this machine's games the backup
 * lacks (asked only when there are some, and worked out again as the pick
 * changes), and whether to keep a copy of the saves it replaces.
 */
export function RestorePickModal({ path, from, onPick, closeModal }: Props) {
  const [contents, setContents] = useState<RestoreContents | null>(null);
  const [error, setError] = useState("");
  const [parts, setParts] = useState<string[]>([]);
  const [games, setGames] = useState<string[]>([]);
  const [onlyHere, setOnlyHere] = useState(0);
  // Games on this machine at all. With any, a restore merges even when none
  // is missing from the pick: a merge also keeps the saves played here since.
  const [here, setHere] = useState(0);
  // Whether `onlyHere` is for the current pick. Continue waits for it: a
  // restore without merge deletes the games only here.
  const [checked, setChecked] = useState(false);
  const [checkFailed, setCheckFailed] = useState(false);
  const [merge, setMerge] = useState(true);
  const [keep, setKeep] = useState(true);

  useEffect(() => {
    fullRestoreContents(path)
      .then((result) => {
        if (!result.ok) {
          setError(result.error ?? "This archive can't be read.");
          return;
        }
        setContents(result);
        setParts(result.parts.map((part) => part.id));
        setGames(result.games.map((game) => game.id));
      })
      .catch((readError) => {
        logError("could not read the backup's contents", readError);
        setError("This archive can't be read.");
      });
  }, [path]);

  // This machine's games the pick lacks, which only a merge keeps.
  useEffect(() => {
    if (!contents) return;
    let current = true;
    setChecked(false);
    setCheckFailed(false);
    const [pickedParts, pickedGames] = pickedOrAll(contents, parts, games);
    const timer = window.setTimeout(() => {
      fullRestoreCheck(path, pickedParts, pickedGames)
        .then((result) => {
          if (!current) return;
          setOnlyHere(result.only_here);
          setHere(result.here ?? result.only_here);
          setChecked(true);
        })
        .catch((checkError) => {
          logError("could not compare the games", checkError);
          if (current) setCheckFailed(true);
        });
    }, 300);
    return () => {
      current = false;
      window.clearTimeout(timer);
    };
  }, [path, contents, parts, games]);

  const name = path.split("/").pop() ?? "";

  if (error || !contents) {
    return (
      <ModalRoot closeModal={closeModal}>
        <div style={TITLE}>{from ? "What to bring over" : "What to restore"}</div>
        <div style={NOTE}>{error || "Reading the archive..."}</div>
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

  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={TITLE}>{from ? "What to bring over" : "What to restore"}</div>
      <div
        style={SUBTITLE}
      >{`${from ? `From ${from}` : `Archive from ${when(name)}`} · ${humanSize(backupBytes)}`}</div>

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
                onClick={() =>
                  showChooseGames({
                    games: contents.games,
                    picked: games,
                    onChange: setGames,
                  })
                }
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

      {/* Games this machine lists but can't start: leaving them out keeps
          them broken, which nothing else would say. */}
      {(() => {
        const lost = contents.games.filter(
          (game) => game.missing_here && (!roms || !games.includes(game.id)),
        );
        if (lost.length === 0) return null;
        return (
          <div style={NOTE}>
            {`${named(lost.map((game) => game.title))} ${lost.length === 1 ? "is" : "are"} ` +
              `missing on this ${device()} and won't start. Pick ${lost.length === 1 ? "it" : "them"} ` +
              "under Games to bring the files over."}
          </div>
        );
      })()}

      {onlyHere > 0 && (
        // Off, the usual case, adds to what is here. On, this machine ends
        // up with only what is picked: the games it has that aren't picked
        // go, and it takes the other side's settings.
        <ToggleField
          label="Start from scratch"
          description={
            merge
              ? `What you pick is added to the games already on this ${device()}. Its settings stay.`
              : `This ${device()} ends up with only what you pick, and ` +
                `${from ? `${from}'s` : "the archive's"} settings. Its other ` +
                `${onlyHere === 1 ? "game is" : `${onlyHere} games are`} deleted with ` +
                `${onlyHere === 1 ? "its files" : "their files"}; saves stay.`
          }
          checked={!merge}
          onChange={(on) => setMerge(!on)}
        />
      )}
      <ToggleField
        label="Keep a copy of saves it replaces"
        description={
          keep
            ? `Under Restore saves, in This ${device()} — earlier copies.`
            : "Saves it replaces can't be got back."
        }
        checked={keep}
        onChange={setKeep}
      />

      <div style={{ ...NOTE, opacity: 0.7 }}>
        {nothing
          ? "Nothing picked."
          : checkFailed
          ? `Couldn't compare with the games on this ${device()}. Change the pick or close and try again.`
          : !checked
          ? `Checking the games on this ${device()}...`
          : `${from ? "Brings over" : "Restores"} ${humanSize(total)} · ` +
            `${humanSize(contents.free)} free`}
      </div>

      <Focusable flow-children="row" style={FOOTER}>
        <DialogButtonPrimary
          disabled={nothing || !checked}
          onClick={() => {
            if (!checked) return;
            closeModal?.();
            const [pickedParts, pickedGames] = pickedOrAll(
              contents,
              parts,
              games,
            );
            onPick({
              parts: pickedParts,
              games: pickedGames,
              merge: onlyHere > 0 ? merge : here > 0,
              keep,
              removing: onlyHere > 0 && !merge ? onlyHere : 0,
            });
          }}
        >
          Continue
        </DialogButtonPrimary>
        <DialogButton onClick={() => closeModal?.()}>Cancel</DialogButton>
      </Focusable>
    </ModalRoot>
  );
}
