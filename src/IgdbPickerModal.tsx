import { DialogButton, Focusable, ModalRoot, Spinner, TextField } from "./steamui";
import { useCallback, useEffect, useState } from "react";

import { igdbCandidates, pickGameInfo, type IgdbCandidate, type KeptGameInfo } from "./backend";
import { setGameDetails } from "./gameDetails";
import { logError } from "./logError";
import { ScrollList } from "./ScrollList";

interface Props {
  appId: number;
  /** The IGDB game the details come from now, marked in the list; 0 if none. */
  currentId: number;
  onPicked: (info: KeptGameInfo | null) => void;
  closeModal?: () => void;
}

/** "1995 · SNES, Wii · remake": what tells an entry from its namesakes. */
function sublabel(row: IgdbCandidate, current: boolean): string {
  return [current ? "In use" : "", row.year ? String(row.year) : "", row.platforms.join(", "), row.kind]
    .filter(Boolean)
    .join(" · ");
}

/**
 * Which IGDB game a game's details come from, picked by hand.
 *
 * Several entries often share a name -- the game, its remakes, its ports, fan
 * mods -- so each row says its year, systems and kind. A pick is kept: no
 * automatic match replaces it.
 */
export function IgdbPickerModal({ appId, currentId, onPicked, closeModal }: Props) {
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<IgdbCandidate[] | null>(null);
  const [searching, setSearching] = useState(true);
  const [picking, setPicking] = useState<number | null>(null);
  const [error, setError] = useState("");

  const search = useCallback(
    async (term: string) => {
      setSearching(true);
      setError("");
      try {
        const result = await igdbCandidates(appId, term);
        setQuery(result.term);
        setRows(result.candidates);
        if (!result.ok) setError(result.error);
      } catch (searchError) {
        logError("IGDB search failed", searchError);
        setError("Could not search IGDB.");
      } finally {
        setSearching(false);
      }
    },
    [appId],
  );

  useEffect(() => {
    void search("");
  }, [search]);

  const pick = useCallback(
    async (igdbId: number) => {
      setPicking(igdbId);
      setError("");
      try {
        const result = await pickGameInfo(appId, igdbId);
        if (!result.ok) {
          setError(result.error);
          return;
        }
        setGameDetails(appId, result.info);
        onPicked(result.info);
        closeModal?.();
      } catch (pickError) {
        logError("could not keep the picked game", pickError);
        setError("Could not fetch that game's details.");
      } finally {
        setPicking(null);
      }
    },
    [appId, onPicked, closeModal],
  );

  return (
    <ModalRoot closeModal={closeModal}>
      <div style={{ fontSize: "20px", fontWeight: 600, marginBottom: "4px" }}>Which game is this?</div>
      <div style={{ opacity: 0.7, fontSize: "13px", marginBottom: "12px" }}>
        The Game Info tab shows the details of the game you choose, and keeps them.
      </div>

      <Focusable style={{ display: "flex", gap: "8px", marginBottom: "12px" }}>
        <div style={{ flexGrow: 1 }}>
          <TextField value={query} onChange={(event) => setQuery(event.target.value)} disabled={searching} />
        </div>
        <DialogButton
          onClick={() => void search(query)}
          disabled={searching || !query.trim()}
          style={{ width: "auto", minWidth: "100px" }}
        >
          Search
        </DialogButton>
      </Focusable>

      {error && <div style={{ color: "#e35d5d", fontSize: "13px", marginBottom: "8px" }}>{error}</div>}

      {searching ? (
        <div style={{ display: "flex", justifyContent: "center", padding: "20px" }}>
          <Spinner style={{ height: "32px" }} />
        </div>
      ) : (
        // 38vh, as in the artwork picker: more runs under Steam's button bar.
        <ScrollList style={{ gap: "4px", maxHeight: "38vh" }}>
          {rows?.length === 0 && <div style={{ opacity: 0.7, padding: "12px 0" }}>Nothing found for that name.</div>}
          {rows?.map((row) => (
            <DialogButton
              key={row.id}
              // Focus starts on the game in use, so keeping it is one press.
              autoFocus={row.id === currentId}
              onClick={() => void pick(row.id)}
              disabled={picking !== null}
              style={{
                textAlign: "left",
                padding: "10px 12px",
                display: "flex",
                flexDirection: "column",
                alignItems: "flex-start",
                gap: "2px",
              }}
            >
              <span>{picking === row.id ? "Fetching..." : row.name}</span>
              <span style={{ fontSize: "12px", opacity: 0.6 }}>{sublabel(row, row.id === currentId)}</span>
            </DialogButton>
          ))}
          <DialogButton onClick={() => void pick(0)} disabled={picking !== null} style={{ marginTop: "8px" }}>
            Show no details for this game
          </DialogButton>
        </ScrollList>
      )}
    </ModalRoot>
  );
}
