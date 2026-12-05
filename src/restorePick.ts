import type { RestoreContents, RestoreGame } from "./backend";

/** A backup's games by system, in the order the backend gave them. */
export function systemsOf(
  games: RestoreGame[],
): { name: string; games: RestoreGame[] }[] {
  const systems: { name: string; games: RestoreGame[] }[] = [];
  for (const game of games) {
    const last = systems.find((system) => system.name === game.platform);
    if (last) last.games.push(game);
    else systems.push({ name: game.platform, games: [game] });
  }
  return systems;
}

/**
 * The selection as the backend takes it: null for a list that is all of it,
 * so a restore of everything stays one, and a backup sent over for it is
 * still removed afterwards.
 */
export function pickedOrAll(
  contents: Pick<RestoreContents, "parts" | "games">,
  parts: string[],
  games: string[],
): [string[] | null, string[] | null] {
  const allParts = contents.parts.every((part) => parts.includes(part.id));
  const allGames = contents.games.every((game) => games.includes(game.id));
  return [allParts ? null : parts, allGames ? null : games];
}
