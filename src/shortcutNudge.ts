/**
 * The line the panel shows when Steam has shortcuts of ours that the registry
 * cannot account for.
 *
 * This class of problem cannot be found by looking. A shortcut whose launcher
 * script and registry entry were both deleted appears in Steam as an ordinary
 * game that happens to do nothing when pressed, and the cleanup screen that can
 * fix it is somewhere nobody visits without already suspecting trouble. The
 * only reason the twenty that prompted this were ever noticed is that one of
 * them happened to be a visible duplicate.
 *
 * So the panel says it. The counts decide the wording, because "3 shortcuts
 * need attention" is worth interrupting somebody for and "3 games you added
 * before are still playable but untracked" is not the same sentence.
 */

export interface ShortcutCounts {
  unknown: number;
  dead: number;
  duplicate: number;
  orphan: number;
  /** Games whose record names another device's Steam id. */
  moved?: number;
  /** Games on the list whose ROM file is gone. */
  no_rom?: number;
  /** BIOS files and keys DeckyEmu installed that are gone. */
  firmware?: MissingFirmware[];
}

export interface Nudge {
  label: string;
  description: string;
}

/**
 * What to say, or null to say nothing.
 *
 * Null rather than an empty string: the caller renders no row at all, and a
 * blank row in a panel this short is worse than the problem it describes.
 */
export function shortcutNudge(counts: ShortcutCounts | null | undefined): Nudge | null {
  const noRom = counts?.no_rom ?? 0;
  if (!counts || (counts.unknown <= 0 && noRom <= 0)) return null;

  const parts: string[] = [];
  if (counts.dead > 0) {
    parts.push(
      `${counts.dead} cannot start — the launcher ${counts.dead === 1 ? "script is" : "scripts are"} gone`,
    );
  }
  if (counts.duplicate > 0) {
    // Noun rather than verb. "N duplicates a game" is right for one and wrong
    // for two, and "N duplicate a game" is the reverse -- the plural rule
    // inverts between the two readings, which is how this came out backwards
    // the first time.
    parts.push(
      counts.duplicate === 1
        ? "1 is a duplicate of a game you already have"
        : `${counts.duplicate} are duplicates of games you already have`,
    );
  }
  if ((counts.moved ?? 0) > 0) {
    const moved = counts.moved ?? 0;
    parts.push(
      `${moved} ${moved === 1 ? "game still points" : "games still point"} at another device's shortcut`,
    );
  }
  if (counts.orphan > 0) {
    parts.push(`${counts.orphan} still ${counts.orphan === 1 ? "plays" : "play"} but ${counts.orphan === 1 ? "is" : "are"} no longer tracked`);
  }

  if (noRom > 0) {
    parts.push(
      noRom === 1 ? "1 game's ROM file is missing" : `${noRom} games' ROM files are missing`,
    );
  }

  return {
    // Deliberately not "error" or "problem". A shortcut that still plays is
    // neither, and one wording has to cover all three kinds.
    label:
      counts.unknown > 0
        ? `${counts.unknown} Steam shortcut${counts.unknown === 1 ? "" : "s"} need${counts.unknown === 1 ? "s" : ""} attention`
        : `${noRom} game${noRom === 1 ? "" : "s"} can't start`,
    description: `${parts.join("; ")}. Library tab, Check the library.`,
  };
}

/** A BIOS or key DeckyEmu installed that is no longer where it put it. */
export interface MissingFirmware {
  /** The emulator's id, or "retroarch". */
  id: string;
  emulator: string;
  requirement: string;
  label: string;
  /** Games of this emulator, or of the cores that read the file. */
  games: number;
}

export interface FirmwareNudge extends Nudge {
  /** Where it is installed again. */
  tab: "emulators" | "retroarch";
}

/**
 * What to say about missing firmware, or null.
 *
 * Its own line, not a part of the shortcut one: that one sends people to the
 * library check, and this is fixed in an emulator's firmware.
 */
export function firmwareNudge(
  missing: MissingFirmware[] | null | undefined,
): FirmwareNudge | null {
  if (!missing?.length) return null;

  // Counted once per emulator: two files missing for one emulator stop the
  // same games, not twice as many.
  const perEmulator = new Map<string, number>();
  for (const item of missing) {
    perEmulator.set(item.id, Math.max(perEmulator.get(item.id) ?? 0, item.games));
  }
  const games = [...perEmulator.values()].reduce((sum, count) => sum + count, 0);
  const stopped = `${games} game${games === 1 ? "" : "s"} can't start`;
  const retroarch = missing.every((item) => item.id === "retroarch");
  const tab = retroarch ? "retroarch" : "emulators";
  const where = retroarch ? "the RetroArch tab" : "the Emulators tab";

  if (missing.length === 1) {
    const [item] = missing;
    return {
      tab,
      label: `${item.label} is missing`,
      description:
        `${item.emulator}'s ${item.label} is gone from where DeckyEmu ` +
        `installed it, so ${stopped}. Send it again and install it from ` +
        `${item.emulator}'s firmware in ${where}.`,
    };
  }
  return {
    tab,
    label: `${missing.length} BIOS files or keys are missing`,
    description:
      `${missing.map((item) => `${item.label} for ${item.emulator}`).join(", ")}. ` +
      `${stopped} until they're installed again from each emulator's ` +
      `firmware in ${where}.`,
  };
}
