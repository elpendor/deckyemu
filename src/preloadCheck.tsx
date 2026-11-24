/**
 * Whether Steam is running an older preload than this bundle expects.
 *
 * The preload is what patches Steam (the Quick Access tab, the settings route,
 * the in-game menu row), and Steam runs it only when it starts. An update
 * replaces the bundle at once but the preload only at the next Steam start, so
 * a feature that needs a new patch is missing until then. This says so, with
 * the restart one press away.
 *
 * Always false in the plugin build, which has no preload.
 */

import { PRELOAD_REVISION, type Bridge } from "./preload/bridge";
import { restartSteam } from "./restartSteam";
import { ButtonItem, PanelSectionRow } from "./steamui";

export function preloadOutdated(): boolean {
  const status = (window as unknown as { __deckyemu?: Partial<Bridge> }).__deckyemu?.status;
  if (!status) return false;
  // Revisions began at 2; a preload without one is older.
  return (status.revision ?? 1) < PRELOAD_REVISION;
}

/** The row asking for the restart, or nothing when none is needed. */
export function PreloadRestartRow() {
  if (!preloadOutdated()) return null;
  return (
    <PanelSectionRow>
      <ButtonItem
        layout="below"
        label="Restart Steam to finish updating"
        description="Until then, the DeckyEmu row in a game's Steam menu is missing. A running game closes."
        onClick={restartSteam}
      >
        Restart Steam
      </ButtonItem>
    </PanelSectionRow>
  );
}
