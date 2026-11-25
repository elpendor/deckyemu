/**
 * DeckyEmu's page beside Steam's in-game menu, for RetroArch games.
 *
 * Steam lists it with its own pages (Notes, Controller settings) and shows it
 * when the "DeckyEmu" row is chosen; the preload's two overlay patches put both
 * there. Everything it does goes to the running RetroArch through
 * plugin_ingame.py, and ingame.py says why each action works the way it does.
 *
 * What a press does decides whether the menu closes. Loading, resetting and
 * fast forward are seen in the game, so they go back to it, through Steam's own
 * Resume. Saving stays, so the slot's new picture is the confirmation. Anything
 * that throws progress away asks for the press twice, and a load can be undone.
 */

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { FaBars, FaForward, FaRedo, FaUndo } from "react-icons/fa";

import {
  inGameAchievements,
  inGameCommand,
  inGameInfo,
  inGameSetSpeed,
  type InGameAchievements,
  type InGameCommand,
  type InGameInfo,
  type InGameSlot,
} from "./backend";
import { OverlayAchievements } from "./OverlayAchievements";
import type { OverlayApp, OverlayItem } from "./preload/bridge";
import { DialogButton, Focusable } from "./steamui";

/** Steam's Resume for each game, taken from the menu list it last built. */
const resumers = new Map<number, () => void>();

export function noteResume(app: OverlayApp, list: OverlayItem[]): void {
  const resume = list.find((item) => item.strKey === "resume");
  if (resume) resumers.set(app.appid, resume.fnAction);
}

/** RetroArch cannot say whether fast forward is on, so it is tracked here,
 * per launch. */
const fastForwardOn = new Map<number, boolean>();

/** X on Fast forward steps through these, for the next launch. */
const SPEEDS: [string, string][] = [
  ["2", "2×"],
  ["3", "3×"],
  ["4", "4×"],
  ["6", "6×"],
  ["unlimited", "Max"],
];

function speedName(speed: string | undefined): string {
  return SPEEDS.find(([value]) => value === speed)?.[1] ?? "";
}

/** "3 min ago", "2 h ago", or the date: the question is whether it is fresh. */
function ago(seconds: number): string {
  const minutes = Math.round((Date.now() / 1000 - seconds) / 60);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return new Date(seconds * 1000).toLocaleDateString();
}

/** How long a first press waits for the second. */
const CONFIRM_MS = 3000;

/**
 * A press that has to come twice. `armed` is the key of what is waiting for
 * its second press, cleared after CONFIRM_MS.
 */
function useConfirm(): [string, (key: string) => boolean] {
  const [armed, setArmed] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const press = useCallback(
    (key: string) => {
      window.clearTimeout(timer.current);
      if (armed === key) {
        setArmed("");
        return true;
      }
      setArmed(key);
      timer.current = window.setTimeout(() => setArmed(""), CONFIRM_MS);
      return false;
    },
    [armed],
  );
  return [armed, press];
}

// The pane is the whole space right of the menu, as for Notes. Rows reflow
// into as many columns as fit. The pane clips what overflows it, so the page
// scrolls itself: focus moving down brings the next row into view.
const PAGE = {
  display: "flex",
  flexDirection: "column" as const,
  gap: "18px",
  width: "100%",
  height: "100%",
  overflowY: "auto" as const,
  // Room for the achievements' sticky heading: a badge brought into view by
  // focus stops below it rather than under it.
  scrollPaddingTop: "130px",
  boxSizing: "border-box" as const,
  padding: "28px 36px",
};
const ACTIONS = { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: "10px" };
const SLOTS = { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: "10px" };
const ACTION = { display: "flex", alignItems: "center", gap: "10px", padding: "10px 14px", minHeight: "48px" };
const SLOT = { display: "flex", flexDirection: "column" as const, gap: "6px", padding: "8px", textAlign: "left" as const };
const SHOT = {
  width: "100%",
  aspectRatio: "3 / 2",
  objectFit: "contain" as const,
  background: "#000",
  borderRadius: "3px",
  imageRendering: "pixelated" as const,
};
const EMPTY = { ...SHOT, display: "flex", alignItems: "center", justifyContent: "center", opacity: 0.4, fontSize: "13px" };
const HEADING = { fontSize: "13px", fontWeight: 600, letterSpacing: "0.04em", opacity: 0.6 };
const NOTE = { fontSize: "14px", opacity: 0.8 };

interface ActionProps {
  icon: ReactNode;
  label: string;
  note?: string;
  onClick: () => void;
  okLabel?: string;
  onSecondary?: () => void;
  secondaryLabel?: string;
}

function Action({ icon, label, note, onClick, okLabel, onSecondary, secondaryLabel }: ActionProps) {
  return (
    <DialogButton
      style={ACTION}
      onClick={onClick}
      onOKActionDescription={okLabel}
      onSecondaryButton={onSecondary}
      onSecondaryActionDescription={secondaryLabel}
    >
      <span style={{ fontSize: "16px", flex: "0 0 auto" }}>{icon}</span>
      <span style={{ textAlign: "left" }}>
        <div style={{ fontSize: "15px", fontWeight: 600 }}>{label}</div>
        {note && <div style={{ fontSize: "12px", opacity: 0.7, marginTop: "2px" }}>{note}</div>}
      </span>
    </DialogButton>
  );
}

interface SlotProps {
  slot: InGameSlot;
  confirming: boolean;
  onLoad: () => void;
  onSave: () => void;
}

/** A on a slot loads it, or saves into it when empty; X saves over it. */
function Slot({ slot, confirming, onLoad, onSave }: SlotProps) {
  const full = slot.saved_at > 0;
  return (
    <DialogButton
      style={SLOT}
      onClick={full ? onLoad : onSave}
      onOKActionDescription={full ? "Load" : "Save here"}
      // An empty slot's A already saves; a second "Save here" says nothing new.
      onSecondaryButton={full ? onSave : undefined}
      onSecondaryActionDescription={full ? (confirming ? "Overwrite" : "Save here") : undefined}
    >
      {slot.thumbnail ? <img src={slot.thumbnail} style={SHOT} /> : <div style={EMPTY}>Empty</div>}
      <span style={{ fontSize: "14px", fontWeight: 600 }}>Slot {slot.slot}</span>
      <span style={{ fontSize: "12px", opacity: 0.7 }}>
        {confirming ? "Press X again to overwrite" : full ? ago(slot.saved_at) : "Nothing saved"}
      </span>
    </DialogButton>
  );
}

export function OverlayPage({ app }: { app: OverlayApp }) {
  const [info, setInfo] = useState<InGameInfo | null>(null);
  const [status, setStatus] = useState("");
  const [, redraw] = useState(0);
  const [armed, confirm] = useConfirm();
  const top = useRef<HTMLDivElement>(null);

  const [cheevos, setCheevos] = useState<InGameAchievements | null>(null);

  // Two calls, so the achievements' network round trip never holds up the
  // rest of the page.
  const load = useCallback(() => {
    inGameInfo(app.appid).then(setInfo).catch(() => setInfo({ ok: false }));
    inGameAchievements(app.appid).then(setCheevos).catch(() => setCheevos(null));
  }, [app.appid]);
  useEffect(load, [load]);

  const resume = () => resumers.get(app.appid)?.();
  const session = info?.session ?? 0;
  const ffOn = fastForwardOn.get(session) ?? false;
  const upcoming = info?.next_speed || info?.fastforward || "";
  const nextSpeed = SPEEDS[(SPEEDS.findIndex(([value]) => value === upcoming) + 1) % SPEEDS.length];

  /** Run one action; true when it went through. Errors stay on the page. */
  const act = async (command: InGameCommand, slot?: number): Promise<boolean> => {
    try {
      const result = await inGameCommand(app.appid, command, slot);
      if (!result.ok) setStatus(result.error ?? "RetroArch did not take that.");
      return result.ok;
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
      return false;
    }
  };

  const toggleFastForward = async () => {
    if (!(await act("FAST_FORWARD"))) return;
    fastForwardOn.set(session, !ffOn);
    redraw((n) => n + 1);
    resume();
  };

  const changeSpeed = async () => {
    try {
      const result = await inGameSetSpeed(app.appid, nextSpeed[0]);
      if (!result.ok) setStatus(result.error ?? "Could not set the speed.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    }
    load();
  };

  const reset = async () => {
    if (!confirm("reset")) return;
    if (await act("RESET")) resume();
  };

  const loadSlot = async (slot: number) => {
    setStatus(`Loading slot ${slot}...`);
    if (await act("LOAD_SLOT", slot)) resume();
  };

  const saveSlot = async (slot: InGameSlot) => {
    if (slot.saved_at && !confirm(`slot-${slot.slot}`)) return;
    setStatus(`Saving to slot ${slot.slot}...`);
    if (!(await act("SAVE_SLOT", slot.slot))) return;
    setStatus(`Saved to slot ${slot.slot}.`);
    load();
  };

  const undo = async () => {
    if (await act("UNDO_LOAD")) resume();
  };

  const openMenu = async () => {
    if (await act("MENU_TOGGLE")) resume();
  };

  if (info && !info.ok) {
    return (
      <Focusable style={PAGE}>
        <div style={NOTE}>Nothing here for this game.</div>
      </Focusable>
    );
  }

  return (
    <Focusable
      flow-children="column"
      style={PAGE}
      onFocusWithin={(inside: boolean) => {
        if (!inside) return;
        setStatus("");
        load();
      }}
    >
      <div ref={top}>
        <div style={{ fontSize: "26px", fontWeight: 600, color: "#fff" }}>{app.display_name ?? "DeckyEmu"}</div>
        {info?.system && <div style={{ fontSize: "15px", opacity: 0.7, marginTop: "4px" }}>{info.system} · RetroArch</div>}
      </div>

      {/* The title above cannot take focus, so reaching the first row would
          otherwise leave it scrolled out of view. */}
      <Focusable
        flow-children="grid"
        style={ACTIONS}
        onFocusWithin={(inside: boolean) => inside && top.current?.scrollIntoView({ block: "start" })}
      >
        <Action
          icon={<FaForward />}
          label={`Fast forward${info?.fastforward ? ` (${speedName(info.fastforward)})` : ""}: ${ffOn ? "on" : "off"}`}
          note={info?.next_speed ? `${speedName(info.next_speed)} from the next launch` : undefined}
          onClick={() => void toggleFastForward()}
          okLabel={ffOn ? "Turn off" : "Turn on"}
          onSecondary={() => void changeSpeed()}
          secondaryLabel={`Speed: ${nextSpeed[1]}`}
        />
        <Action
          icon={<FaRedo />}
          label={armed === "reset" ? "Press again to reset" : "Reset game"}
          note={armed === "reset" ? "Anything not saved is lost" : undefined}
          onClick={() => void reset()}
        />
        <Action icon={<FaBars />} label="RetroArch menu" onClick={() => void openMenu()} />
        {info?.can_undo && (
          <Action icon={<FaUndo />} label="Undo load" note="Back to before the last load" onClick={() => void undo()} />
        )}
      </Focusable>

      <div style={HEADING}>SAVE SLOTS</div>
      {info?.hardcore ? (
        <div style={NOTE}>Save states are off in RetroAchievements hardcore mode.</div>
      ) : (
        <Focusable flow-children="grid" style={SLOTS}>
          {(info?.slots ?? []).map((slot) => (
            <Slot
              key={slot.slot}
              slot={slot}
              confirming={armed === `slot-${slot.slot}`}
              onLoad={() => void loadSlot(slot.slot)}
              onSave={() => void saveSlot(slot)}
            />
          ))}
        </Focusable>
      )}

      {status && <div style={NOTE}>{status}</div>}

      <OverlayAchievements info={cheevos} />
    </Focusable>
  );
}
