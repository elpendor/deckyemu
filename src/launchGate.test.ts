import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * The panel half of the launch gate.
 *
 * The launcher script is what stops a second game; this side collects that
 * decision and asks about it. So what matters here is *deference*: it must not
 * put a dialog up for a launch that was not stopped, must not stop one that was
 * never ours, and must not launch on approval it did not get. Each of those
 * shows up on a device as either a dialog over a running game or a game that
 * will not start, and neither reads as a bug in this file.
 *
 * `./LaunchConflictModal` is mocked because it renders and `react` is not an
 * installed package here; `./backend` because its `callable()` bindings run at
 * import time. `./steam` is real, against the fake Steam globals the rest of the
 * suite uses.
 */

const showLaunchConflict = vi.fn();
const launchBounced = vi.fn();
const approveLaunch = vi.fn();
const addedGame = vi.fn();
const launchNoticesForGame = vi.fn();
const showFixNotice = vi.fn();
const showMissingPiece = vi.fn();
const launchMissing = vi.fn();
const showGameModeSetup = vi.fn();
const showDriverUpdate = vi.fn();
const showMissingFirmware = vi.fn();
const showSteamInputOff = vi.fn();

vi.mock("./LaunchConflictModal", () => ({
  showLaunchConflict: (...args: unknown[]) => showLaunchConflict(...args),
}));
// Same boundary, same reason: this module renders, so it cannot be imported
// here -- and the decision to open it is what is being tested, not the dialog.
vi.mock("./FixNoticeModal", () => ({
  showFixNotice: (...args: unknown[]) => showFixNotice(...args),
}));
// Same boundary again: the dialog that says a game's file or emulator has gone.
vi.mock("./MissingPieceModal", () => ({
  showMissingPiece: (...args: unknown[]) => showMissingPiece(...args),
}));
// And the one that says a BIOS or key DeckyEmu installed is gone.
vi.mock("./MissingFirmwareModal", () => ({
  showMissingFirmware: (...args: unknown[]) => showMissingFirmware(...args),
}));
// And the one a desktop shows when Steam Input is off for the game.
vi.mock("./SteamInputOffModal", () => ({
  showSteamInputOff: (...args: unknown[]) => showSteamInputOff(...args),
}));
// And the one that offers the NVIDIA driver update.
vi.mock("./DriverUpdateModal", () => ({
  showDriverUpdate: (...args: unknown[]) => showDriverUpdate(...args),
}));
// And for the question a desktop asks when Steam is outside Game Mode.
vi.mock("./GameModeSetupModal", () => ({
  showGameModeSetup: (...args: unknown[]) => showGameModeSetup(...args),
}));
vi.mock("./backend", () => ({
  launchBounced: (...args: unknown[]) => launchBounced(...args),
  launchMissing: (...args: unknown[]) => launchMissing(...args),
  approveLaunch: (...args: unknown[]) => approveLaunch(...args),
  launchNoticesForGame: (...args: unknown[]) => launchNoticesForGame(...args),
}));
vi.mock("./addedGames", () => ({ addedGame: (...args: unknown[]) => addedGame(...args) }));
vi.mock("./logError", () => ({ logError: vi.fn() }));

const { watchLaunches, namedFromIds } = await import("./launchGate");

const OURS = { app_id: 100, title: "Donkey Kong Country", core_id: "emu:shadps4" };

/** A Steam with `running` up, recording every launch it is asked for. */
let steamInput: [number, number][] = [];

function installSteam(running: { appid: number; display_name: string }[] = []) {
  const launched: string[] = [];
  steamInput = [];
  (globalThis as Record<string, unknown>).appStore = {
    GetAppOverviewByAppID: (appId: number) => ({ appid: appId, gameid: `gid-${appId}` }),
    GetAppOverviewByGameID: (gameId: string) => ({ appid: Number(gameId.replace("gid-", "")) }),
  };
  (globalThis as Record<string, unknown>).SteamUIStore = { RunningApps: running };
  (globalThis as Record<string, unknown>).SteamClient = {
    Apps: {
      RunGame: (gameId: string) => launched.push(gameId),
      SetThirdPartyControllerConfiguration: (appId: number, setting: number) =>
        steamInput.push([appId, setting]),
      RegisterForGameActionStart: (cb: (a: number, g: string, s: string) => void) => {
        fire = cb;
        return { unregister: () => (fire = null) };
      },
    },
  };
  return launched;
}

let fire: ((actionId: number, gameId: string, action: string) => void) | null = null;

/** Let the polling loop and its awaits run. */
const settle = async () => {
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
};

beforeEach(() => {
  for (const spy of [showLaunchConflict, launchBounced, approveLaunch, addedGame,
                     launchNoticesForGame, showFixNotice, showMissingPiece,
                     launchMissing, showGameModeSetup, showDriverUpdate, showSteamInputOff]) {
    spy.mockReset();
  }
  addedGame.mockReturnValue(undefined);
  launchBounced.mockResolvedValue({ bounced: false, others: "" });
  // Every launch that is not bounced now goes on to ask whether the game is
  // still complete, so the default has to answer that too.
  launchMissing.mockResolvedValue({ missing: "" });
  approveLaunch.mockResolvedValue({ ok: true });
  launchNoticesForGame.mockResolvedValue({ notices: [] });
});

afterEach(() => {
  fire = null;
  for (const key of ["SteamClient", "appStore", "SteamUIStore"]) {
    delete (globalThis as Record<string, unknown>)[key];
  }
});

describe("watchLaunches", () => {
  it("ignores a game this plugin did not add", async () => {
    // Somebody else's launcher, which we neither gate nor get to comment on.
    installSteam([{ appid: 7, display_name: "PARANORMASIGHT" }]);
    watchLaunches();
    fire!(1, "gid-7", "LaunchApp");
    await settle();
    expect(launchBounced).not.toHaveBeenCalled();
    expect(showLaunchConflict).not.toHaveBeenCalled();
  });

  /**
   * The notice about a fix the emulator no longer needs.
   *
   * Said as the game starts because that is where it is read: the same words in
   * a settings page reach only people who were already going to open it, and
   * they are not the ones still running a retired fix.
   */
  it("says so when a game launches with a fix its emulator has retired", async () => {
    installSteam();
    addedGame.mockReturnValue({ ...OURS, core_id: "emu:retired" });
    const notice = {
      id: "motion",
      name: "Motion controls",
      state: "retired",
      note: "The emulator has this fixed now. You can switch it off.",
    };
    launchNoticesForGame.mockResolvedValue({ notices: [notice] });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    // The sentence comes from the backend and is passed through untouched --
    // the row, the Emulators tab and this dialog all show that one string, so
    // none of them can word the same fact differently.
    expect(showFixNotice).toHaveBeenCalledWith([notice]);

    // Once per emulator, not once per launch. A dialog every time is how a
    // notice becomes something people dismiss without reading -- and this one
    // stands in front of a game somebody just pressed play on.
    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showFixNotice).toHaveBeenCalledTimes(1);
  });

  /**
   * The mirror case, and the one that is otherwise invisible: the switch says
   * on, the emulator behaves as though it were off, and without this nothing
   * anywhere says why.
   */
  it("says so when a fix could not be applied to the installed build", async () => {
    installSteam();
    addedGame.mockReturnValue({ ...OURS, core_id: "emu:unpatched" });
    launchNoticesForGame.mockResolvedValue({
      notices: [{
        id: "vita-motion",
        name: "Motion controls",
        state: "unavailable",
        note: "This build of the emulator would not take the fix, so it is not running.",
      }],
    });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showFixNotice).toHaveBeenCalledTimes(1);
    expect(showFixNotice.mock.calls[0][0][0]).toMatchObject({
      id: "vita-motion",
      state: "unavailable",
    });
  });

  it("says nothing when there is nothing to report", async () => {
    installSteam();
    addedGame.mockReturnValue({ ...OURS, core_id: "emu:quiet" });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showFixNotice).not.toHaveBeenCalled();
  });

  // A launch is not ours to fail. The game is starting either way, and a notice
  // that could stop it would be a worse bug than the one it mentions.
  it("still gates the launch when the notice cannot be fetched", async () => {
    installSteam();
    addedGame.mockReturnValue({ ...OURS, core_id: "emu:broken" });
    launchNoticesForGame.mockRejectedValue(new Error("backend is down"));
    launchBounced.mockResolvedValue({ bounced: true, others: "77" });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showLaunchConflict).toHaveBeenCalledTimes(1);
  });

  it("says nothing when our game launched normally", async () => {
    // The whole point of asking the launcher instead of working it out here: no
    // note means nothing was stopped, so a dialog would be over a running game.
    installSteam();
    addedGame.mockReturnValue(OURS);
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showLaunchConflict).not.toHaveBeenCalled();
  });

  it("asks once the launcher says it refused", async () => {
    installSteam([{ appid: 7, display_name: "PARANORMASIGHT" }]);
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: true, others: "7" });
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showLaunchConflict).toHaveBeenCalledTimes(1);
    const asked = showLaunchConflict.mock.calls[0][0];
    expect(asked.title).toBe("Donkey Kong Country");
    expect(asked.running.map((g: { title: string }) => g.title)).toEqual(["PARANORMASIGHT"]);
  });

  it("falls back to the ids the launcher saw when Steam's list is empty", async () => {
    // The two are read a moment apart. The dialog puts running[0] into a
    // sentence, so it must never open with nothing behind it.
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: true, others: "7 9" });
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showLaunchConflict.mock.calls[0][0].running).toHaveLength(2);
  });

  it("approves before relaunching, so the second attempt is not stopped too", async () => {
    const launched = installSteam([{ appid: 7, display_name: "PARANORMASIGHT" }]);
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: true, others: "7" });
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();

    showLaunchConflict.mock.calls[0][0].onLaunch();
    await settle();
    expect(approveLaunch).toHaveBeenCalledWith(100);
    expect(launched).toEqual(["gid-100"]);
  });

  it("does not relaunch when the approval could not be written", async () => {
    // The token is what gets past the gate. Launching without it bounces again,
    // which is a loop with no way out -- better that nothing starts.
    const launched = installSteam([{ appid: 7, display_name: "PARANORMASIGHT" }]);
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: true, others: "7" });
    approveLaunch.mockRejectedValue(new Error("no"));
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();

    showLaunchConflict.mock.calls[0][0].onLaunch();
    await settle();
    expect(launched).toEqual([]);
  });

  it("gives up quietly when the backend cannot answer", async () => {
    // Nothing here can improve on a decision the launcher already made.
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchBounced.mockRejectedValue(new Error("gone"));
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showLaunchConflict).not.toHaveBeenCalled();
  });

  it("stops listening when the plugin unmounts", async () => {
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: true, others: "7" });
    watchLaunches()();
    expect(fire).toBeNull();
  });
});

describe("namedFromIds", () => {
  it("turns the launcher's list into something the dialog can show", () => {
    expect(namedFromIds("7 9")).toEqual([
      { appId: 7, title: "another game", gameId: "7" },
      { appId: 9, title: "another game", gameId: "9" },
    ]);
  });

  it("survives an empty note", () => {
    expect(namedFromIds("")).toEqual([]);
  });
});

describe("a game whose file or emulator has gone", () => {
  it("says which, instead of the game failing silently", async () => {
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchMissing.mockResolvedValue({ missing: "emulator", name: "shadPS4" });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    // The name comes from the launcher, which recorded it when it was written.
    expect(showMissingPiece).toHaveBeenCalledWith("emulator", OURS.title, "shadPS4");
    expect(showLaunchConflict).not.toHaveBeenCalled();
  });

  it("names the missing BIOS, and Start anyway gets past the check", async () => {
    const launched = installSteam();
    addedGame.mockReturnValue(OURS);
    launchMissing.mockResolvedValue({ missing: "firmware", name: "PCSX2", what: "PS2 BIOS" });
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();

    expect(showMissingPiece).not.toHaveBeenCalled();
    const said = showMissingFirmware.mock.calls[0][0];
    expect([said.title, said.emulator, said.what]).toEqual([OURS.title, "PCSX2", "PS2 BIOS"]);
    said.onStartAnyway();
    await settle();
    expect(approveLaunch).toHaveBeenCalledWith(100);
    expect(launched).toEqual(["gid-100"]);
  });

  it("offers the driver update when flatpak's driver copy is behind", async () => {
    const launched = installSteam();
    addedGame.mockReturnValue(OURS);
    launchMissing.mockResolvedValue({ missing: "driver", name: "620.73.04" });
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();

    expect(showMissingPiece).not.toHaveBeenCalled();
    const offer = showDriverUpdate.mock.calls[0][0];
    expect([offer.title, offer.driver]).toEqual([OURS.title, "620.73.04"]);

    // Once the driver is in, the game starts as any launch does.
    offer.onLaunch();
    await settle();
    expect(approveLaunch).not.toHaveBeenCalled();
    expect(launched).toEqual(["gid-100"]);

    // Start anyway gets past the launcher's check once.
    offer.onStartAnyway();
    await settle();
    expect(approveLaunch).toHaveBeenCalledWith(100);
    expect(launched).toEqual(["gid-100", "gid-100"]);
  });

  it("offers to turn Steam Input on when a desktop's pad is not Steam's", async () => {
    const launched = installSteam();
    addedGame.mockReturnValue(OURS);
    launchMissing.mockResolvedValue({ missing: "steaminput", name: "Dolphin" });
    watchLaunches();
    fire!(1, "gid-100", "LaunchApp");
    await settle();

    expect(showMissingPiece).not.toHaveBeenCalled();
    const offer = showSteamInputOff.mock.calls[0][0];
    expect([offer.title, offer.emulator]).toEqual([OURS.title, "Dolphin"]);

    // Turned on for this game, as Steam's own menu does, then started.
    offer.onTurnOn();
    await settle();
    expect(steamInput).toEqual([[100, 2]]);
    expect(approveLaunch).not.toHaveBeenCalled();
    expect(launched).toEqual(["gid-100"]);

    // Start anyway gets past the launcher's check once, and changes nothing.
    offer.onStartAnyway();
    await settle();
    expect(approveLaunch).toHaveBeenCalledWith(100);
    expect(steamInput).toEqual([[100, 2]]);
  });

  it("stays quiet when nothing is missing", async () => {
    installSteam();
    addedGame.mockReturnValue(OURS);
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showMissingPiece).not.toHaveBeenCalled();
  });

  // Both notes are asked for together -- the launcher writes one or the other
  // and which is not knowable in advance -- so what must hold is that only one
  // dialog ever belongs to a launch, not that only one question was asked.
  it("yields to the conflict dialog when that is what stopped the launch", async () => {
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: true, others: "7" });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showLaunchConflict).toHaveBeenCalledTimes(1);
    expect(showMissingPiece).not.toHaveBeenCalled();
  });

  // Same rule as the notice above: a backend that is down costs the message,
  // never the session.
  it("survives a backend that throws", async () => {
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchMissing.mockRejectedValue(new Error("backend is down"));
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showMissingPiece).not.toHaveBeenCalled();
  });
});

describe("a desktop whose Steam is outside Game Mode", () => {
  it("asks about Game Mode, not about other games", async () => {
    installSteam();
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: false, others: "", game_mode: true });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(showGameModeSetup).toHaveBeenCalledTimes(1);
    expect(showGameModeSetup.mock.calls[0][0]).toBe(OURS.title);
    expect(showLaunchConflict).not.toHaveBeenCalled();
    expect(showMissingPiece).not.toHaveBeenCalled();
  });

  it("starts nothing by itself", async () => {
    const launched = installSteam();
    addedGame.mockReturnValue(OURS);
    launchBounced.mockResolvedValue({ bounced: false, others: "", game_mode: true });
    watchLaunches();

    fire!(1, "gid-100", "LaunchApp");
    await settle();
    expect(launched).toEqual([]);
  });
});
