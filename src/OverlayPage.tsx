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
 * Resume. Saving stays, so the slot's new picture is the confirmation. Reset
 * asks for the press twice; a slot's menu is its own second press.
 */

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { FaBars, FaForward, FaRedo, FaCheck, FaTachometerAlt, FaTrophy } from "react-icons/fa";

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
import { logError } from "./logError";
import { OverlayAchievements } from "./OverlayAchievements";
import type { OverlayApp, OverlayItem } from "./preload/bridge";
import { DialogButton, Focusable, Spinner } from "./steamui";

/** Steam's Resume and Achievements for each game, from its last menu list. */
const resumers = new Map<number, () => void>();
const achievementLists = new Map<number, () => void>();

export function noteMenuActions(app: OverlayApp, list: OverlayItem[]): void {
  const resume = list.find((item) => item.strKey === "resume");
  if (resume) resumers.set(app.appid, resume.fnAction);
  const achievements = list.find((item) => item.strKey === "achievements");
  if (achievements) achievementLists.set(app.appid, achievements.fnAction);
  else achievementLists.delete(app.appid);
}

/** RetroArch cannot say whether fast forward is on, so it is tracked here,
 * per launch. */
const fastForwardOn = new Map<number, boolean>();

/** The speeds the Speed menu offers, for the next launch. */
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
  // And the page's own bottom padding below the last row, or focus stops
  // with that row against the pane's edge.
  scrollPaddingBottom: "28px",
  boxSizing: "border-box" as const,
  padding: "28px 36px",
};
const ACTIONS = { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: "10px" };
const SLOTS = { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: "10px" };
const ACTION = { display: "flex", alignItems: "center", gap: "10px", padding: "10px 14px", minHeight: "48px" };
const SLOT = { display: "flex", flexDirection: "column" as const, gap: "6px", padding: "8px", textAlign: "left" as const };
const SHOT = {
  // Block, or an inline picture leaves a gap under it and the slot's title
  // sits lower than an empty slot's.
  display: "block",
  width: "100%",
  aspectRatio: "3 / 2",
  objectFit: "contain" as const,
  background: "#000",
  borderRadius: "3px",
  imageRendering: "pixelated" as const,
};
// The same black box as a picture's letterbox; only the word is dimmed.
const EMPTY = { ...SHOT, display: "flex", alignItems: "center", justifyContent: "center", fontSize: "13px" };
// Over the picture while a save or load runs, so the slot shows its own work.
const WORKING = {
  position: "absolute" as const,
  inset: 0,
  display: "flex",
  flexDirection: "column" as const,
  alignItems: "center",
  justifyContent: "center",
  gap: "6px",
  background: "rgba(0, 0, 0, 0.6)",
  borderRadius: "3px",
  fontSize: "13px",
};
const HEADING = { fontSize: "13px", fontWeight: 600, letterSpacing: "0.04em", opacity: 0.6 };
const NOTE = { fontSize: "14px", opacity: 0.8 };

interface ActionProps {
  icon: ReactNode;
  label: string;
  note?: string;
  onClick: () => void;
  okLabel?: string;
  navRef?: (handle: NavHandle | null) => void;
}

function Action({ icon, label, note, onClick, okLabel, navRef }: ActionProps) {
  return (
    <DialogButton style={ACTION} onClick={onClick} onOKActionDescription={okLabel} navRef={navRef}>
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
  /** "Saving" or "Loading" while that runs in this slot. */
  working?: string;
  error?: string;
  onChoose: () => void;
  navRef: (handle: NavHandle | null) => void;
}

/** The part of a Steam focus node used here. */
interface NavHandle {
  TakeFocus?: () => void;
  BFocusWithin?: () => boolean;
}

interface MenuChoice {
  label: string;
  onSelected: () => void;
  /** Set apart at the bottom, in red: it throws a save away. */
  destructive?: boolean;
  /** The choice already in effect, marked with a tick. */
  checked?: boolean;
}

// Over the whole page, so it stays in view behind the menu, dimmed.
const MENU_BACKDROP = {
  position: "fixed" as const,
  inset: 0,
  zIndex: 10,
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  background: "rgba(0, 0, 0, 0.6)",
};
const MENU = {
  display: "flex",
  flexDirection: "column" as const,
  gap: "4px",
  width: "260px",
  padding: "12px",
  background: "#23262e",
  borderRadius: "4px",
  boxShadow: "0 8px 24px rgba(0, 0, 0, 0.6)",
};
const MENU_ITEM = { textAlign: "left" as const, padding: "8px 14px", minHeight: "40px" };
// Red text on the grey row, and a red row with white text when focused: red
// text on the focused row's light background would be hard to read.
const DESTRUCTIVE = { color: "#ff8a7a" };
const DESTRUCTIVE_FOCUSED = { background: "#c8402f", color: "#fff" };

function MenuRow({ choice, onClose }: { choice: MenuChoice; onClose: () => void }) {
  const [focused, setFocused] = useState(false);
  const look = choice.destructive ? { marginTop: "8px", ...(focused ? DESTRUCTIVE_FOCUSED : DESTRUCTIVE) } : undefined;
  return (
    <DialogButton
      style={{ ...MENU_ITEM, ...look }}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      onClick={() => {
        onClose();
        choice.onSelected();
      }}
    >
      {choice.label}
      {choice.checked && <FaCheck style={{ float: "right", marginTop: "3px" }} />}
    </DialogButton>
  );
}

interface PageMenuProps {
  title: string;
  /** A line under the title, for what the choices have in common. */
  note?: string;
  choices: MenuChoice[];
  onClose: () => void;
}

/**
 * A menu drawn inside the page. Steam's own context menu opens in its main
 * window, which hides this page while it is up.
 */
function PageMenu({ title, note, choices, onClose }: PageMenuProps) {
  const frame = useRef<NavHandle | null>(null);
  // Steam's tree may not take focus on the first try right after mounting.
  useEffect(() => {
    let tries = 0;
    let timer = 0;
    const attempt = () => {
      if (!frame.current || frame.current.BFocusWithin?.()) return;
      frame.current.TakeFocus?.();
      if (++tries < 10) timer = window.setTimeout(attempt, 50);
    };
    attempt();
    return () => window.clearTimeout(timer);
  }, []);
  // A move that would leave the menu is swallowed, as Steam's keyboard does.
  const stay = () => true;
  return (
    <div style={MENU_BACKDROP}>
      <Focusable
        style={MENU}
        flow-children="column"
        navRef={frame}
        onCancel={onClose}
        onMoveUp={stay}
        onMoveDown={stay}
        onMoveLeft={stay}
        onMoveRight={stay}
      >
        <div style={{ textAlign: "center", padding: "4px 0 8px" }}>
          <div style={{ fontSize: "16px", color: "#fff" }}>{title}</div>
          {note && <div style={{ fontSize: "12px", opacity: 0.7, marginTop: "2px" }}>{note}</div>}
        </div>
        {choices.map((choice) => (
          <MenuRow key={choice.label} choice={choice} onClose={onClose} />
        ))}
        <DialogButton style={{ ...MENU_ITEM, marginTop: "8px" }} onClick={onClose}>
          Cancel
        </DialogButton>
      </Focusable>
    </div>
  );
}

/** A save slot. Pressing it opens a menu of what can be done with it, every
 * choice in words, so nothing depends on the button legend. */
function Slot({ slot, working, error, onChoose, navRef }: SlotProps) {
  const full = slot.saved_at > 0;
  return (
    <DialogButton
      style={SLOT}
      onClick={onChoose}
      navRef={navRef}
      onOKActionDescription={full || slot.restorable ? "Options" : "Save here"}
    >
      <div style={{ position: "relative", width: "100%" }}>
        {slot.thumbnail ? <img src={slot.thumbnail} alt={`Slot ${slot.slot}`} style={SHOT} /> : <div style={EMPTY}>
            {/* A fixed grey: focus turns the slot's text dark, which on the
                black box would hide it. */}
            <span style={{ color: "rgba(255, 255, 255, 0.6)" }}>Empty</span>
          </div>}
        {working && (
          <div style={WORKING}>
            <Spinner style={{ height: "24px" }} />
            {working}...
          </div>
        )}
      </div>
      <span style={{ fontSize: "14px", fontWeight: 600 }}>Slot {slot.slot}</span>
      {error ? (
        <span style={{ fontSize: "12px", color: "#ff9b7a" }}>{error}</span>
      ) : (
        <span style={{ fontSize: "12px", opacity: 0.7 }}>
          {/* An empty slot's picture already says so; the blank keeps the
              slots' heights equal. */}
          {full ? ago(slot.saved_at) : slot.restorable ? "Deleted" : "\u00a0"}
        </span>
      )}
    </DialogButton>
  );
}

export function OverlayPage({ app }: { app: OverlayApp }) {
  const [info, setInfo] = useState<InGameInfo | null>(null);
  const [status, setStatus] = useState("");
  // A save or load's progress and errors show in its own slot.
  const [working, setWorking] = useState<{ slot: number; what: string } | null>(null);
  const [slotError, setSlotError] = useState<{ slot: number; text: string } | null>(null);
  const [, redraw] = useState(0);
  const [armed, confirm] = useConfirm();
  const top = useRef<HTMLDivElement>(null);

  const [cheevos, setCheevos] = useState<InGameAchievements | null>(null);

  // Two calls, so the achievements' network round trip never holds up the
  // rest of the page.
  const loadCheevos = useCallback(
    // A failed request is asked again (see below): a game just launched can
    // keep the service busy for a moment.
    () =>
      void inGameAchievements(app.appid)
        .then(setCheevos)
        .catch((error) => {
          logError("could not read the in-game achievements", error);
          setCheevos((was) => was ?? { state: "loading" });
        }),
    [app.appid],
  );
  const load = useCallback(() => {
    loadCheevos();
    return inGameInfo(app.appid).then(setInfo).catch(() => setInfo({ ok: false }));
  }, [app.appid, loadCheevos]);
  useEffect(() => void load(), [load]);

  // RetroArch is still identifying the game: ask again until it has.
  useEffect(() => {
    if (cheevos?.state !== "loading") return;
    const timer = window.setTimeout(loadCheevos, 2000);
    return () => window.clearTimeout(timer);
  }, [cheevos, loadCheevos]);

  const resume = () => resumers.get(app.appid)?.();
  const session = info?.session ?? 0;
  const ffOn = fastForwardOn.get(session) ?? false;
  const upcoming = info?.next_speed || info?.fastforward || "";

  /** Run one action; true when it went through. Errors stay on the page,
   * below the actions unless `report` puts them elsewhere. */
  const act = async (
    command: InGameCommand,
    slot?: number,
    report: (text: string) => void = setStatus,
  ): Promise<boolean> => {
    try {
      const result = await inGameCommand(app.appid, command, slot);
      if (!result.ok) report(result.error ?? "RetroArch did not take that.");
      return result.ok;
    } catch (error) {
      report(error instanceof Error ? error.message : String(error));
      return false;
    }
  };

  /** An action on one slot. `what` ("Saving") shows over it while it runs;
   * the file-only ones are instant and pass "". */
  // A ref, not the state: two presses in one frame both see the old state.
  const busy = useRef(false);
  const inSlot = async (slot: number, what: string, command: InGameCommand): Promise<boolean> => {
    // One slot action at a time; a press during one is ignored.
    if (busy.current) return false;
    busy.current = true;
    try {
      return await runInSlot(slot, what, command);
    } finally {
      busy.current = false;
    }
  };
  const runInSlot = async (slot: number, what: string, command: InGameCommand): Promise<boolean> => {
    setSlotError(null);
    setWorking({ slot, what });
    const ok = await act(command, slot, (text) => setSlotError({ slot, text }));
    if (ok && command !== "LOAD_SLOT") await load(); // the slot's new look confirms it
    setWorking(null);
    return ok;
  };

  const toggleFastForward = async () => {
    if (!(await act("FAST_FORWARD"))) return;
    fastForwardOn.set(session, !ffOn);
    redraw((n) => n + 1);
    resume();
  };

  const setSpeed = async (speed: string) => {
    try {
      const result = await inGameSetSpeed(app.appid, speed);
      if (!result.ok) setStatus(result.error ?? "Could not set the speed.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    }
    void load();
  };

  const reset = async () => {
    if (!confirm("reset")) return;
    if (await act("RESET")) resume();
  };

  const loadSlot = async (slot: number) => {
    if (await inSlot(slot, "Loading", "LOAD_SLOT")) resume();
  };

  /** The open menu, and the control it was opened from. */
  const [menu, setMenu] = useState<(Omit<PageMenuProps, "onClose"> & { from?: NavHandle }) | null>(null);
  const slotNodes = useRef(new Map<number, NavHandle>());
  const speedNode = useRef<NavHandle | null>(null);
  const closeMenu = () => {
    const from = menu?.from;
    setMenu(null);
    // The focused menu item goes with the menu; without this, focus is left
    // on nothing and the pad stops working on the page.
    window.setTimeout(() => from?.TakeFocus?.(), 0);
  };

  const openSpeedMenu = () =>
    setMenu({
      title: "Fast forward speed",
      note: "From the next launch",
      from: speedNode.current ?? undefined,
      choices: SPEEDS.map(([value, name]) => ({
        label: name,
        checked: value === upcoming,
        onSelected: () => void setSpeed(value),
      })),
    });

  /** Saving into an empty slot loses nothing, so it needs no menu; a full
   * one, or one whose save can still come back, asks what to do. */
  const chooseSlot = (slot: InGameSlot) => {
    if (!slot.saved_at && !slot.restorable) return void inSlot(slot.slot, "Saving", "SAVE_SLOT");
    setMenu({
      title: `Slot ${slot.slot}` + (slot.saved_at ? ` · ${ago(slot.saved_at)}` : ""),
      choices: menuChoices(slot),
      from: slotNodes.current.get(slot.slot),
    });
  };
  const menuChoices = (slot: InGameSlot): MenuChoice[] => {
    const n = slot.slot;
    const save = () => void inSlot(n, "Saving", "SAVE_SLOT");
    return slot.saved_at
      ? [
          { label: "Load", onSelected: () => void loadSlot(n) },
          { label: "Save over this", onSelected: save },
          { label: "Delete", onSelected: () => void inSlot(n, "", "DELETE_SLOT"), destructive: true },
        ]
      : [
          { label: "Save here", onSelected: save },
          { label: "Undo delete", onSelected: () => void inSlot(n, "", "RESTORE_SLOT") },
        ];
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
        setSlotError(null);
        void load();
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
          label={`Fast forward: ${ffOn ? "on" : "off"}`}
          onClick={() => void toggleFastForward()}
          okLabel={ffOn ? "Turn off" : "Turn on"}
        />
        <Action
          icon={<FaTachometerAlt />}
          // This run's speed, and the next launch's once the menu changed it.
          label={`Speed: ${speedName(info?.fastforward) || "..."}`}
          note={info?.next_speed ? `${speedName(info.next_speed)} from the next launch` : undefined}
          onClick={openSpeedMenu}
          okLabel="Choose"
          navRef={(handle) => {
            speedNode.current = handle;
          }}
        />
        <Action
          icon={<FaRedo />}
          label={armed === "reset" ? "Press again to reset" : "Reset game"}
          note={armed === "reset" ? "Anything not saved is lost" : undefined}
          onClick={() => void reset()}
        />
        <Action icon={<FaBars />} label="RetroArch menu" onClick={() => void openMenu()} />
      </Focusable>

      <div style={HEADING}>SAVE SLOTS</div>
      {!info ? (
        // Soon after a launch the service can take a moment to answer.
        <div style={{ ...NOTE, display: "flex", alignItems: "center", gap: "10px" }}>
          <Spinner style={{ height: "20px" }} />
          Loading save slots...
        </div>
      ) : info.hardcore ? (
        <div style={NOTE}>Save states are off in RetroAchievements hardcore mode.</div>
      ) : (
        <Focusable flow-children="grid" style={SLOTS}>
          {(info?.slots ?? []).map((slot) => (
            <Slot
              key={slot.slot}
              slot={slot}
              working={working?.slot === slot.slot ? working.what : undefined}
              error={slotError?.slot === slot.slot ? slotError.text : undefined}
              onChoose={() => chooseSlot(slot)}
              navRef={(handle) => {
                if (handle) slotNodes.current.set(slot.slot, handle);
                else slotNodes.current.delete(slot.slot);
              }}
            />
          ))}
        </Focusable>
      )}

      {status && <div style={NOTE}>{status}</div>}

      {menu && <PageMenu title={menu.title} note={menu.note} choices={menu.choices} onClose={closeMenu} />}

      <OverlayAchievements
        info={cheevos}
        listRow={
          achievementLists.has(app.appid) && (
            <Action
              icon={<FaTrophy />}
              label="All achievements"
              onClick={() => achievementLists.get(app.appid)?.()}
            />
          )
        }
      />
    </Focusable>
  );
}
