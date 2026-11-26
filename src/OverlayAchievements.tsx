/**
 * The achievements part of the in-game page.
 *
 * The count, the mode and this run's unlocks come from RetroArch's own log, so
 * they need nothing set up. With the account's web API key the page also shows
 * every achievement as its badge, earned ones first; the one in focus is
 * described above the grid, where it stays in view as focus moves.
 */

import { useState, type ReactNode } from "react";

import type { InGameAchievement, InGameAchievements } from "./backend";
import { DialogButton, Focusable, Spinner } from "./steamui";

const HEADING = { fontSize: "13px", fontWeight: 600, letterSpacing: "0.04em", opacity: 0.6 };
const SUMMARY = { fontSize: "13px", opacity: 0.7 };
const NOTE = { fontSize: "14px", opacity: 0.8 };
const GRID = { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(56px, 1fr))", gap: "8px" };
// Steam's buttons carry a minimum width wider than these cells.
const BADGE = { padding: "4px", minWidth: 0, width: "100%", aspectRatio: "1 / 1" };
const DETAIL = { minHeight: "52px", display: "flex", flexDirection: "column" as const, gap: "2px" };
const SECTION = { display: "flex", flexDirection: "column" as const, gap: "12px" };
// The heading and the focused achievement stay at the top of the page while
// the badges scroll under them, and leave with the section. The background is
// the pane's own, so it reads as part of the page.
// It pins to the very top edge, past the page's own top padding (28px in
// OverlayPage), and fills that gap so nothing shows above it. Pulled up by the
// row gap (18px), so in place it meets the row above without covering it.
const STICKY = {
  position: "sticky" as const,
  top: "-28px",
  zIndex: 1,
  display: "flex",
  flexDirection: "column" as const,
  gap: "10px",
  padding: "38px 0 10px",
  marginTop: "-18px",
  background: "rgb(14, 20, 27)",
};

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
    <Focusable onActivate={() => undefined} style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      {children}
    </Focusable>
  );
}

function Detail({ achievement }: { achievement?: InGameAchievement }) {
  if (!achievement) return <div style={DETAIL} />;
  const when = achievement.earned_at ? `Earned ${achievement.earned_at.slice(0, 10)}` : "Not earned yet";
  return (
    <div style={DETAIL}>
      <div style={{ fontSize: "15px", fontWeight: 600 }}>
        {achievement.title} · {achievement.points} pts
      </div>
      <div style={{ fontSize: "13px", opacity: 0.8 }}>{achievement.description}</div>
      <div style={{ fontSize: "12px", opacity: 0.6 }}>
        {when} · {achievement.rarity}% of players have it
      </div>
    </div>
  );
}

export function OverlayAchievements({ info }: { info: InGameAchievements | null }) {
  const [focused, setFocused] = useState<number | null>(null);
  // Badges whose picture has arrived: the first time a game's page opens they
  // download one by one, and the grid says so until they are all in.
  const [shown, setShown] = useState<Set<number>>(() => new Set());
  const arrived = (id: number) => setShown((was) => (was.has(id) ? was : new Set(was).add(id)));
  // Not answered yet: the list comes from RetroAchievements, which can take
  // a few seconds.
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

  const list = info.achievements ?? [];
  const session = info.session ?? [];
  const heading = (
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
      <div style={HEADING}>ACHIEVEMENTS{info.user ? ` · ${info.user.toUpperCase()}` : ""}</div>
      <div style={SUMMARY}>{summary(info)}</div>
    </div>
  );
  return (
    <>
      {list.length > 0 ? (
        <div style={SECTION}>
          <div style={STICKY}>
            {heading}
            {list.some((a) => !shown.has(a.id)) && (
              <div style={{ ...SUMMARY, display: "flex", alignItems: "center", gap: "8px" }}>
                <Spinner style={{ height: "14px" }} />
                Loading badges...
              </div>
            )}
            <Detail achievement={list.find((a) => a.id === focused) ?? list[0]} />
          </div>
          <Focusable flow-children="grid" style={GRID}>
            {list.map((achievement) => (
              <DialogButton
                key={achievement.id}
                style={BADGE}
                onGamepadFocus={() => setFocused(achievement.id)}
                onFocus={() => setFocused(achievement.id)}
              >
                <img
                  src={achievement.badge}
                  alt={achievement.title}
                  onLoad={() => arrived(achievement.id)}
                  onError={() => arrived(achievement.id)}
                  style={{
                    width: "100%",
                    height: "100%",
                    borderRadius: "3px",
                    // A dim square until the picture is in, then it fades up.
                    background: "rgba(255, 255, 255, 0.06)",
                    opacity: shown.has(achievement.id) ? 1 : 0.4,
                    transition: "opacity 150ms",
                  }}
                />
              </DialogButton>
            ))}
          </Focusable>
        </div>
      ) : (
        <Readable>
          {heading}
          <div style={NOTE}>
            {session.length
              ? `This session: ${session.map((a) => a.title).join(" · ")}`
              : "Nothing unlocked yet this session."}
          </div>
          <div style={{ fontSize: "12px", opacity: 0.6 }}>
            Sign in again from your phone in Settings, RetroArch, Achievements to see them all.
          </div>
        </Readable>
      )}
    </>
  );
}
