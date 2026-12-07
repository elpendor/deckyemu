import { DialogButton, Focusable, ModalRoot } from "./steamui";
import { RowArt } from "./AddedGamesModal";
import { ScrollList, ScrollRow } from "./ScrollList";
import { landscapeArtUrls } from "./steam";
import type { BroughtGame } from "./RestoreEverythingModal";

const MUTED = { fontSize: "13px", opacity: 0.7 } as const;

interface Props {
  title: string;
  games: BroughtGame[];
  /** What didn't work, one line each. */
  problems: string[];
  /** The restore's own note: games kept as they were here, files missing. */
  note: string;
  /** Everything was picked, so "everything" can be said. */
  whole: boolean;
  /** A move from another device, rather than a restore. */
  moved: boolean;
  closeModal?: () => void;
}

/**
 * The end of a restore or a move: the games it brought, as Add games ends
 * with the games it added, and then what didn't work.
 */
export function BroughtModal({ title, games, problems, note, whole, moved, closeModal }: Props) {
  const count = games.length === 1 ? "1 game" : `${games.length} games`;
  const came = moved ? "came over" : "came back";
  const said = games.length
    ? `${count} ${came}.`
    : problems.length
      ? `${whole ? "Everything else" : "The rest of what you picked"} is back.`
      : whole
        ? "Everything is back."
        : "What you picked is back.";
  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={{ fontSize: "20px", fontWeight: 600, marginBottom: "4px" }}>{title}</div>
      <div style={{ fontSize: "14px", margin: "4px 0 8px" }}>{said}</div>
      {(games.length > 0 || problems.length > 0 || note) && (
        <ScrollList style={{ maxHeight: "50vh" }}>
          {games.map((game) => (
            <ScrollRow key={game.app_id}>
              <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "6px" }}>
                <RowArt urls={landscapeArtUrls(game.app_id)} />
                <div style={{ minWidth: 0 }}>
                  <div>{game.title}</div>
                  {game.collection && <div style={MUTED}>{game.collection}</div>}
                </div>
              </div>
            </ScrollRow>
          ))}
          {problems.length > 0 && (
            <ScrollRow>
              <div style={{ fontSize: "14px", margin: "8px 0 4px" }}>These didn't work:</div>
            </ScrollRow>
          )}
          {problems.map((problem) => (
            <ScrollRow key={problem}>
              <div style={{ ...MUTED, color: "#e35d5d", opacity: 1, marginBottom: "6px" }}>
                {problem}
              </div>
            </ScrollRow>
          ))}
          {note && (
            <ScrollRow>
              <div style={{ ...MUTED, marginBottom: "6px" }}>{note}</div>
            </ScrollRow>
          )}
        </ScrollList>
      )}
      <Focusable flow-children="row" style={{ display: "flex", gap: "8px", marginTop: "12px" }}>
        <DialogButton autoFocus onClick={() => closeModal?.()}>
          Close
        </DialogButton>
      </Focusable>
    </ModalRoot>
  );
}
