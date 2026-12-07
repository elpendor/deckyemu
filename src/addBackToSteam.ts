import {
  fullRestoreGames,
  fullRestoreRekey,
  gameIcon,
  resolveGame,
  type AddedGame,
  type ArtImage,
  type RestoredGame,
} from "./backend";
import { createOrReuseShortcut } from "./reuseShortcut";
import {
  addToCollection,
  applyArtwork,
  onlyOnAnotherDevice,
  setShortcutIcon,
} from "./steam";
import { logError } from "./logError";

type Art = Partial<Record<"capsule" | "header" | "hero" | "logo", ArtImage>>;

/**
 * Give a listed game a shortcut on this machine, with its icon, shelf and
 * `art`, and move its record to the id Steam gives it. Returns that id.
 */
export async function addBackToSteam(
  game: RestoredGame,
  art: (appId: number) => Promise<Art>,
): Promise<number> {
  const { appId } = await createOrReuseShortcut({
    title: game.title,
    exe: game.exe,
    startDir: game.start_dir,
    launchOptions: "",
    layout: game.layout,
  });
  const moved = await fullRestoreRekey(game.app_id, appId);
  if (!moved.ok) throw new Error(moved.error);
  const found = await art(appId);
  if (Object.keys(found).length) await applyArtwork(appId, found);
  try {
    const { path } = await gameIcon(appId, "");
    setShortcutIcon(appId, path);
  } catch (iconError) {
    logError("could not set a re-added game's icon", iconError);
  }
  if (game.collection) await addToCollection(appId, game.collection);
  return appId;
}

let running = false;

/**
 * Games listed under an id Steam knows only from another device: a transfer
 * left them without a shortcut here, so Steam offers to stream them from
 * there. Each gets its own shortcut, with artwork looked up as Fill in
 * missing looks it up. Returns how many were added.
 */
export async function addGamesFromAnotherDevice(games: AddedGame[]): Promise<number> {
  const stranded = games.filter(
    (game) => game.launcher_path && onlyOnAnotherDevice(game.app_id),
  );
  if (stranded.length === 0 || running) return 0;
  running = true;
  let added = 0;
  try {
    const { games: steamSide } = await fullRestoreGames();
    for (const game of stranded) {
      const entry = steamSide.find((one) => one.app_id === game.app_id);
      if (!entry) continue;
      try {
        await addBackToSteam(entry, async () => {
          const resolved = await resolveGame(game.rom_path, game.core_id, game.title, game.system);
          return resolved.art ?? {};
        });
        added += 1;
      } catch (error) {
        logError(`could not add ${game.title} to Steam`, error);
      }
    }
  } finally {
    running = false;
  }
  if (added) console.info(`[deckyemu] added ${added} game(s) from another device to Steam`);
  return added;
}
