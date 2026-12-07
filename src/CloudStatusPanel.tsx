import { ButtonItem, PanelSection, PanelSectionRow } from "./steamui";
import { addEventListener, removeEventListener, useQuickAccessVisible } from "./host";
import { useCallback, useEffect, useRef, useState } from "react";

import { cloudBackupNow, cloudStatus, cloudWaiting } from "./backend";
import { logError } from "./logError";
import { useCopyPercent } from "./useCopyPercent";
import { namesOf } from "./waitingNames";
import { showFailure } from "./showFailure";
import { takeGamepadFocus } from "./steam/focus";

/**
 * That saves are moving right now, and that some never got there, for the
 * panel you can actually reach.
 *
 * Two of the four copies start on their own -- closing a game copies that
 * emulator up, starting one brings down what is missing. Silent, that is
 * indistinguishable from broken; a section of its own after every game took
 * the top of the panel for something that needs nothing from anybody. So a
 * copy is one line in the status row (`useCopyingSaves`), and only saves no
 * copy is coming back for get a row here.
 */
const SAYS: Record<string, string> = {
  // Named by direction, not by which copy it is: "after-play" is a word from
  // the backend, and the person reading just closed a game.
  "after-play": "Saves going up",
  backup: "Saves going up",
  launch: "Saves coming down",
  restore: "Saves coming down",
  first: "Syncing saves",
};

//: When the waiting list was last read, so opening the panel repeatedly does
//: not walk every save directory on the Deck each time. A copy finishing clears
//: it, because that is when the answer really changes.
let askedAt = 0;
const ASK_EVERY_MS = 60000;

/**
 * The line the status row shows while saves are moving, or "". One line in a
 * row already there, so a copy after every game moves nothing on the panel.
 */
export function useCopyingSaves(): string {
  const [copying, setCopying] = useState("");
  const percent = useCopyPercent(copying);
  const visible = useQuickAccessVisible();

  // Once per open, which catches a copy that began while the panel was closed
  // -- the usual case, since quitting a game is what starts most of them.
  useEffect(() => {
    if (!visible) return;
    // `false`: the local half of the status, as this is on every panel open.
    cloudStatus(false).then(
      (status) => setCopying(String(status.copying || "")),
      (error) => logError("could not read what the cloud is doing", error),
    );
  }, [visible]);

  // And live after that: the copy worth showing is the one that starts while
  // somebody is already looking.
  useEffect(() => {
    const moving = addEventListener<[kind: string]>("cloud_copying", (kind) => {
      setCopying(kind || "");
      // A copy that has just finished is exactly when the waiting list
      // changes, so the next open asks rather than repeating what it knew.
      if (!kind) askedAt = 0;
    });
    return () => removeEventListener("cloud_copying", moving);
  }, []);

  if (!copying) return "";
  const words = SAYS[copying] ?? "Copying saves";
  return percent >= 0 ? `${words} · ${percent}%` : `${words}…`;
}

/** Saves no copy is coming back for, with the button that sends them. */
export function CloudStatusPanel() {
  const [copying, setCopying] = useState("");
  const [overdue, setOverdue] = useState<{ id: string; name: string }[]>([]);
  const visible = useQuickAccessVisible();
  // "Upload saves now" removes itself, which left nothing focused; the ring
  // goes to the control after it once the row is gone.
  const row = useRef<HTMLDivElement | null>(null);
  const after = useRef<Element | null>(null);
  const showsButton = !copying && overdue.length > 0;
  useEffect(() => {
    if (showsButton || !after.current) return;
    if (after.current.isConnected) takeGamepadFocus(after.current);
    after.current = null;
  }, [showsButton]);

  const load = useCallback(async () => {
    try {
      // `false`: the local half of the status. Asking the provider who you are
      // is two round trips, and this row is on the path of every panel open.
      const status = await cloudStatus(false);
      setCopying(String(status.copying || ""));
      // Only worth asking when the automatic copy is meant to be happening:
      // with it switched off, saves piling up is the choice somebody made, not
      // a fault, and the Library tab is where that is dealt with.
      if (!status.remote || !status.after_play) {
        setOverdue([]);
      } else if (Date.now() - askedAt > ASK_EVERY_MS) {
        askedAt = Date.now();
        setOverdue((await cloudWaiting()).overdue || []);
      }
    } catch (error) {
      logError("could not read what the cloud is doing", error);
    }
  }, []);

  // Once per open, which catches a copy that began while the panel was closed
  // -- the usual case, since quitting a game is what starts most of them.
  useEffect(() => {
    if (visible) void load();
  }, [visible, load]);

  // Hidden while any copy runs: right after a game closes every save waits.
  useEffect(() => {
    const moving = addEventListener<[kind: string]>("cloud_copying", (kind) => {
      setCopying(kind || "");
    });
    return () => removeEventListener("cloud_copying", moving);
  }, []);

  // **Not a badge, and not while anything is moving.** Right after a game
  // closes every save is waiting, which is why the ordinary wait says
  // nothing anywhere near here. What is left is saves no copy is coming
  // back for -- a storage that stopped accepting them, or an emulator
  // nobody has opened since one failed -- which is the state that ends in
  // somebody losing a save while believing they were covered.
  if (copying || !overdue.length) return null;
  return (
    <div ref={row} style={{ display: "contents" }}>
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            label={`Saves not copied: ${
              overdue.length === 1 ? namesOf(overdue) : `${overdue.length} emulators`}`}
            onClick={() => {
              const here = row.current;
              after.current =
                [...(here?.ownerDocument.querySelectorAll("button") ?? [])].find(
                  (button) =>
                    !here!.contains(button) &&
                    here!.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING,
                ) ?? null;
              void cloudBackupNow(overdue.map((one) => one.id))
                .then(() => setOverdue([]))
                .catch((error) => showFailure("Could not copy the saves", error));
            }}
          >
            Upload saves now
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
}
