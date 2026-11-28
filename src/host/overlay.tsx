/**
 * The "DeckyEmu" row in Steam's in-game menu, and the page it opens.
 *
 * The preload patches both into Steam (see its "overlay menu" and "overlay
 * page" patches); this fills them. The row is there only for a RetroArch game
 * DeckyEmu added: nothing else can take the page's commands.
 */

import { addedGame } from "../addedGames";
import { OverlayPage, noteMenuActions } from "../OverlayPage";
import type { Bridge } from "../preload/bridge";

/** Register the row and the page. Returns what undoes it. */
export function registerOverlay(bridge: Bridge): () => void {
  bridge.overlay?.set((app, open, list, active) => {
    const game = addedGame(app.appid);
    if (!game || !game.core_path.endsWith("_libretro.so")) return [];
    noteMenuActions(app, list);
    return [{ strKey: "deckyemu", strLabel: "DeckyEmu", bDisabled: false, bActive: active, fnAction: open }];
  });
  bridge.overlayPages?.set((app) => <OverlayPage app={app} />);
  return () => {
    bridge.overlay?.set(() => []);
    bridge.overlayPages?.set(() => null);
  };
}
