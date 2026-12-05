import type { RestoreContents, RestoreGame } from "./backend";

/**
 * "All 3 games · 13.4 GB", "2 of 3 games · 6.4 GB" or "None of 3 games":
 * whether a list is whole, in part or left out, said in words rather than by
 * a toggle that cannot show "some".
 */
export function gamesSummary(
  picked: number,
  total: number,
  size: string,
): string {
  const games = total === 1 ? "1 game" : `${total} games`;
  if (picked === 0) return `None of ${games}`;
  const count =
    picked === total
      ? total === 1
        ? "1 game"
        : `All ${games}`
      : `${picked} of ${games}`;
  return `${count} · ${size}`;
}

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

/** "DeckyEmu-backup-20261109-190426.zip" as "9 Nov 2026, 19:04". */
export function when(name: string): string {
  const found = /(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(name);
  if (!found) return name;
  const [, y, m, d, hh, mm] = found;
  const date = new Date(Number(y), Number(m) - 1, Number(d));
  return `${date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}, ${hh}:${mm}`;
}
