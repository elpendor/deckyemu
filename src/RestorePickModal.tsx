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

/** The parts that are a choice; the rest come with the games picked. */
const OPTIONAL = ["saves", "signins"];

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
 * Which games to restore or bring over, and whether their saves come too.
 *
 * A game comes whole: its ROM (discs, patches, updates and DLC), its place on
 * the game list, its artwork, the emulator it starts in and that emulator's
 * BIOS files. So the parts a backup is stored in are not choices here, apart
 * from saves and cloud sign-ins. A replaced save is always kept as a copy.
 * The games, which can be dozens, are chosen in their own dialog
 * (`ChooseGamesModal`). Everything starts picked, so Continue alone restores
 * all of it.
 *
 * Whether to keep this machine's games the backup lacks is asked here too,
 * only when there are some, and worked out again as the pick changes.
 */
export function RestorePickModal({ path, from, onPick, closeModal }: Props) {
  const [contents, setContents] = useState<RestoreContents | null>(null);
  const [error, setError] = useState("");
  const [saves, setSaves] = useState(true);
  const [signins, setSignins] = useState(true);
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

  useEffect(() => {
    fullRestoreContents(path)
      .then((result) => {
        if (!result.ok) {
          setError(result.error ?? "This archive can't be read.");
          return;
        }
        setContents(result);
        setGames(result.games.map((game) => game.id));
      })
      .catch((readError) => {
        logError("could not read the backup's contents", readError);
        setError("This archive can't be read.");
      });
  }, [path]);

  // Every part the backup has, less the optional ones switched off.
  const parts = useMemo(
    () =>
      (contents?.parts ?? [])
        .map((part) => part.id)
        .filter(
          (id) => !OPTIONAL.includes(id) || (id === "saves" ? saves : signins),
        ),
    [contents, saves, signins],
  );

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
  const allGames = games.length === contents.games.length;
  const hasSignins = contents.parts.some((part) => part.id === "signins");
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
  // With games to pick, none picked brings nothing but the sign-ins: saves
  // and everything else come with games.
  const nothing = hasGames
    ? games.length === 0 && !(signins && hasSignins)
    : parts.length === 0;
  const backupBytes = contents.parts.reduce((sum, part) => sum + part.bytes, 0);

  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={TITLE}>{from ? "What to bring over" : "What to restore"}</div>
      <div
        style={SUBTITLE}
      >{`${from ? `From ${from}` : `Archive from ${when(name)}`} · ${humanSize(backupBytes)}`}</div>

      {hasGames && (
        <ButtonItem
          autoFocus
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
      {size("saves") > 0 && (
        <ToggleField
          {...(hasGames ? {} : { autoFocus: true })}
          label={hasGames ? "Their saves" : "Saves"}
          description={
            saves
              ? // The size is of every save: with some games picked, only
                // their emulators' saves come, which nothing here measures.
                [
                  allGames ? humanSize(size("saves")) : "",
                  "Saves replaced here are kept under Restore saves",
                ]
                  .filter(Boolean)
                  .join(" · ")
              : undefined
          }
          checked={saves}
          onChange={setSaves}
        />
      )}
      {hasSignins && (
        <ToggleField
          label="Cloud sign-ins"
          checked={signins}
          onChange={setSignins}
        />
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
              ? `What you pick is added to the games already on this ${device()}, and its settings stay.`
              : `This ${device()} ends up with only what you pick, and ` +
                `${from ? `${from}'s` : "the archive's"} settings. Its other ` +
                `${onlyHere === 1 ? "game is" : `${onlyHere} games are`} deleted with ` +
                `${onlyHere === 1 ? "its files" : "their files"}; saves stay.`
          }
          checked={!merge}
          onChange={(on) => setMerge(!on)}
        />
      )}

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
              keep: true,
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
