/**
 * The achievements part of the in-game page.
 *
 * The count, the mode and this run's unlocks come from RetroArch's own log, so
 * they are current the moment something unlocks. The full list is Steam's own
 * Achievements page, which `listRow` opens; it is only there with the web API
 * key, so without one the section says how to get it.
 */

import type { ReactNode } from "react";

import type { InGameAchievements } from "./backend";
import { Focusable, Spinner } from "./steamui";

const HEADING = { fontSize: "13px", fontWeight: 600, letterSpacing: "0.04em", opacity: 0.6 };
const SUMMARY = { fontSize: "13px", opacity: 0.7 };
const NOTE = { fontSize: "14px", opacity: 0.8 };
const COLUMN = { display: "flex", flexDirection: "column" as const, gap: "8px" };

function summary(info: InGameAchievements): string {
  const parts = [`${info.earned ?? 0} of ${info.total ?? 0}`];
  if (info.points_total) parts.push(`${info.points ?? 0} of ${info.points_total} points`);
  parts.push(info.hardcore ? "hardcore" : "softcore");
  return parts.join(" · ");
}

/**
 * A message with nothing to press, made reachable: gamepad scrolling follows
 * focus, so text below the slots with nothing focusable stays out of view.
 */
function Readable({ children }: { children: ReactNode }) {
  return (
    <Focusable onActivate={() => undefined} style={COLUMN}>
      {children}
    </Focusable>
  );
}

export function OverlayAchievements({ info, listRow }: { info: InGameAchievements | null; listRow?: ReactNode }) {
  // Not answered yet: RetroArch can take a few seconds to identify the game.
  if (!info || info.state === "loading") {
    return (
      <Readable>
        <div style={HEADING}>ACHIEVEMENTS</div>
        <div style={{ ...NOTE, display: "flex", alignItems: "center", gap: "10px" }}>
          <Spinner style={{ height: "20px" }} />
          Loading achievements...
        </div>
      </Readable>
    );
  }
  if (info.state === "off") return null;

  if (info.state === "unidentified") {
    return (
      <Readable>
        <div style={HEADING}>ACHIEVEMENTS</div>
        <div style={NOTE}>RetroAchievements has no set for this game.</div>
      </Readable>
    );
  }

  // Identified, with none to earn: RetroAchievements has a set for another
  // version of the game, or for none at all.
  if (!info.total) {
    return (
      <Readable>
        <div style={HEADING}>ACHIEVEMENTS</div>
        <div style={NOTE}>RetroAchievements has no achievements for this version of the game.</div>
      </Readable>
    );
  }

  const session = info.session ?? [];
  const body = (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <div style={HEADING}>ACHIEVEMENTS{info.user ? ` · ${info.user.toUpperCase()}` : ""}</div>
        <div style={SUMMARY}>{summary(info)}</div>
      </div>
      <div style={NOTE}>
        {session.length
          ? `This session: ${session.map((a) => a.title).join(" · ")}`
          : "Nothing unlocked yet this session."}
      </div>
      {!info.has_key && (
        <div style={{ fontSize: "12px", opacity: 0.6 }}>
          Sign in again from your phone in Settings, RetroArch, Achievements to see them all.
        </div>
      )}
    </>
  );
  if (info.has_key && listRow) {
    return (
      <div style={COLUMN}>
        {body}
        {listRow}
      </div>
    );
  }
  return <Readable>{body}</Readable>;
}
