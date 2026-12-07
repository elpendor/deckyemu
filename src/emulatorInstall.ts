import { installEmulator } from "./backend";
import { addEventListener, removeEventListener } from "./host";

/**
 * Install a catalog emulator and wait for it to finish.
 *
 * The install reports its end by event rather than by the call's answer, so
 * the listeners are set up before it starts and taken down when it ends. One
 * function for every place that installs an emulator on someone's behalf --
 * adding a game, and changing a game's emulator in its editor -- so the two
 * cannot drift in how they wait.
 */
export async function installAndWait(
  id: string,
  onProgress: (text: string, percent: number) => void = () => {},
): Promise<{ ok: boolean; message: string }> {
  let stop = () => {};
  const finished = new Promise<{ ok: boolean; message: string }>((resolve) => {
    const progress = addEventListener<[string, string, number]>(
      "emulator_install_progress", (one, text, percent) => {
        if (one === id) onProgress(text, percent);
      });
    const done = addEventListener<[string, boolean, string]>(
      "emulator_install_done", (one, ok, message) => {
        if (one !== id) return;
        stop();
        resolve({ ok, message });
      });
    stop = () => {
      removeEventListener("emulator_install_progress", progress);
      removeEventListener("emulator_install_done", done);
    };
  });
  let started: Awaited<ReturnType<typeof installEmulator>>;
  try {
    started = await installEmulator(id);
  } catch (error) {
    stop();
    throw error;
  }
  if (!started.ok) {
    stop();
    return { ok: false, message: started.error ?? "Could not start the install." };
  }
  const { ok, message } = await finished;
  return { ok, message: ok ? "" : message || "The install did not complete." };
}
