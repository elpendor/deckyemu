import { steamInputWanted } from "./backend";
import { turnOnSteamInput } from "./steam";
import { logError } from "./logError";

/**
 * Turn Steam Input on for the games added before DeckyEmu did it itself.
 *
 * Only on a desktop (the backend answers nothing on a Deck), and only for
 * games Steam left on its default: one somebody turned off stays off. Every
 * emulator there binds Steam's virtual pads, which need it.
 */
export async function repairSteamInput(): Promise<number> {
  let wanted: number[];
  try {
    wanted = (await steamInputWanted()).app_ids ?? [];
  } catch (error) {
    logError("could not check which games need Steam Input", error);
    return 0;
  }
  let turned = 0;
  // Not filtered through `shortcutExists`: the ids come from Steam's own
  // shortcuts file, and at Steam's start its overviews may not be there yet,
  // which skipped every game.
  for (const appId of wanted) {
    if (turnOnSteamInput(appId)) turned += 1;
  }
  if (turned) console.info(`[deckyemu] turned Steam Input on for ${turned} game(s)`);
  return turned;
}
