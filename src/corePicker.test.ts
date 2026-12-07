import { describe, expect, it } from "vitest";

import { type Core, type InstallableCore, type RomProbe } from "./backend";
import {
  coreLabel,
  coreOptions,
  defaultSystem,
  editorSystem,
  installableOptions,
  isEmulatorId,
  pickerOptions,
  pinnedLabel,
  runnersPhrase,
  systemOptions,
  withCurrentCore,
} from "./corePicker";

const core = (id: string, display_name: string, system_name = ""): Core =>
  ({ id, display_name, system_name } as Core);

const installable = (id: string, display_name: string, system_name = ""): InstallableCore =>
  ({ id, display_name, system_name } as InstallableCore);

/** Group headings only; a flat list has none. */
const headings = (options: ReturnType<typeof coreOptions>) =>
  options.filter((o) => "options" in o).map((o) => (o as { label: string }).label);

describe("coreOptions", () => {
  it("separates emulators from cores when both are present", () => {
    const options = coreOptions([
      core("snes9x", "Snes9x", "Super Nintendo"),
      core("emu:rpcs3", "RPCS3", "PlayStation 3"),
    ]);
    // Emulators first: an emulator is the specific answer for a system, where
    // the core list is long and mostly beside the point for any one file.
    expect(headings(options)).toEqual(["Emulators", "RetroArch cores"]);
  });

  // A heading over a list where everything is the same kind is a row of noise,
  // and with one emulator installed and no cores that is the normal case.
  it("stays flat when only one kind is present", () => {
    expect(headings(coreOptions([core("snes9x", "Snes9x")]))).toEqual([]);
    expect(headings(coreOptions([core("emu:rpcs3", "RPCS3")]))).toEqual([]);
    expect(headings(coreOptions([]))).toEqual([]);
  });

  it("gives a port its own group, above the emulators", () => {
    const options = coreOptions([
      core("snes9x", "Snes9x", "Super Nintendo"),
      core("emu:dolphin", "Dolphin", "GameCube"),
      { ...core("emu:dusklight", "Dusklight", "GameCube"), port: true } as Core,
    ]);
    // A port is here because this file is the one game it plays, where the two
    // groups below it claim the file's format.
    expect(headings(options)).toEqual(["Ports", "Emulators", "RetroArch cores"]);
  });

  it("stays flat when a port is the only thing offered", () => {
    const only = [{ ...core("emu:dusklight", "Dusklight"), port: true } as Core];
    expect(headings(coreOptions(only))).toEqual([]);
  });

  it("shortens inside the groups too", () => {
    // The grouped path builds its options separately, so it can drift from the
    // flat one -- which is the drift this module exists to prevent.
    const groups = coreOptions([
      core("emu:dolphin", "Dolphin", "GameCube/Wii"),
      core("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
    ]) as { label: string; options: { label: string }[] }[];
    expect(groups.map((g) => g.options.map((o) => o.label))).toEqual([
      ["Dolphin"],
      ["Gambatte"],
    ]);
  });

  it("loses nothing when it groups", () => {
    const cores = [
      core("snes9x", "Snes9x"),
      core("emu:rpcs3", "RPCS3"),
      core("genesis_plus_gx", "Genesis Plus GX"),
    ];
    const flat = coreOptions(cores).flatMap((o) => o.options ?? [o]);
    expect(flat.map((o) => o.data).sort()).toEqual(
      ["emu:rpcs3", "genesis_plus_gx", "snes9x"],
    );
  });

  it("shows the core's own name, not libretro's system prefix", () => {
    // The system used to be appended here. It reads well until the dropdown
    // truncates the value to half a Quick Access row, at which point the half
    // that survives is the "Nintendo - ..." every option shares.
    // One kind at a time, so the list stays flat and these are options rather
    // than group headings.
    const [libretro] = coreOptions([
      core("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
    ]) as { label: string }[];
    expect(libretro.label).toBe("Gambatte");
    // A standalone emulator has no bracketed name to take, so it is untouched.
    const [emulator] = coreOptions([
      core("emu:dolphin", "Dolphin", "GameCube/Wii"),
    ]) as { label: string }[];
    expect(emulator.label).toBe("Dolphin");
  });
});

describe("installableOptions", () => {
  it("leads with the part that differs between the options", () => {
    // Every core for one system shares the system half of its name, and the
    // dropdown truncates the value to half the row -- so the shared half is
    // all that survives and every option reads the same until it is opened.
    const labels = (installableOptions([
      installable("DoubleCherryGB", "Nintendo - Game Boy / Color (DoubleCherryGB)", "Game Boy"),
      installable("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
      installable("mesen-s", "Nintendo - SNES / SFC / Game Boy / Color (Mesen-S)", "Game Boy"),
    ]) as { label: string }[]).map((o) => o.label);
    expect(labels).toEqual(["DoubleCherryGB", "Gambatte", "Mesen-S"]);
  });

  it("offers every suggestion, in the order the backend ranked them", () => {
    // The buttons this replaced showed only the first four, silently. A
    // dropdown has room for all of them, and the backend's order is its answer
    // to "which of these is most likely right".
    const options = installableOptions([
      installable("a", "A"),
      installable("b", "B"),
      installable("c", "C"),
      installable("d", "D"),
      installable("e", "E"),
    ]);
    expect(options.map((o) => o.data)).toEqual(["a", "b", "c", "d", "e"]);
  });

  it("stays flat when a core has no system to file it under", () => {
    // A blank heading is a row that says nothing and cannot be read as anything.
    const options = installableOptions([
      installable("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
      installable("mystery", "Mystery Core"),
    ]);
    expect(options.some((o) => "options" in o)).toBe(false);
  });

  it("keeps brackets that belong to the core's own name", () => {
    // One core called "bsnes C++98 (v085)". Matching the innermost bracket
    // would label it "v085", which names a version and no core at all.
    const [a] = installableOptions([
      installable("bsnes_cplusplus98", "Nintendo - SNES / SFC (bsnes C++98 (v085))"),
    ]) as { label: string }[];
    expect(a.label).toBe("bsnes C++98 (v085)");
  });

  it("leaves a name that has no system prefix alone", () => {
    const [a] = installableOptions([installable("romcleaner", "ROM Cleaner")]) as { label: string }[];
    expect(a.label).toBe("ROM Cleaner");
  });

  it("stays flat when every core is for the same system", () => {
    // A heading over a list where everything is the same kind is a row of noise.
    const options = installableOptions([
      installable("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
      installable("sameboy", "Nintendo - Game Boy / Color (SameBoy)", "Game Boy"),
    ]);
    expect(options.some((o) => "options" in o)).toBe(false);
  });

  it("groups by system when more than one is offered", () => {
    // Ten of the twenty cores offered for a .gbc ROM are SNES cores, which
    // claim the extension because they emulate the Super Game Boy. The short
    // name gives no hint of that; the heading is what puts it back.
    const options = installableOptions([
      installable("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
      installable("bsnes", "Nintendo - SNES / SFC (bsnes)", "Super Nintendo"),
    ]) as { label: string; options: { label: string }[] }[];
    expect(options.map((o) => o.label)).toEqual(["Game Boy", "Super Nintendo"]);
    expect(options[1].options.map((o) => o.label)).toEqual(["bsnes"]);
  });

  it("keeps the backend's order rather than sorting the headings", () => {
    // The catalog is already ordered by system, and that order is its answer to
    // which of these is most likely the right one for the file.
    const options = installableOptions([
      installable("bsnes", "Nintendo - SNES / SFC (bsnes)", "Super Nintendo"),
      installable("gambatte", "Nintendo - Game Boy / Color (Gambatte)", "Game Boy"),
    ]) as { label: string }[];
    expect(options.map((o) => o.label)).toEqual(["Super Nintendo", "Game Boy"]);
  });
});

describe("isEmulatorId", () => {
  it("keys on the namespace the backend applies", () => {
    expect(isEmulatorId("emu:rpcs3")).toBe(true);
    expect(isEmulatorId("snes9x")).toBe(false);
    // Not a substring test: a core whose name merely contains the prefix is a
    // core, and treating it as an emulator would file it under the wrong group.
    expect(isEmulatorId("nemu:thing")).toBe(false);
    expect(isEmulatorId("")).toBe(false);
  });
});

describe("withCurrentCore", () => {
  const c = (id: string) => ({ id });

  it("puts the game's core back when the filter dropped it", () => {
    // A Vita game's path is .../eboot.bin, so the extension is bin and the
    // matching cores are DuckStation, PCSX2 and RPCS3. Vita3K claims vpk, zip
    // and pkg -- installed, the thing the game runs on, and not in the list.
    // Something matched, so "show everything" stayed off, and the emulator was
    // hidden from its own game's editor.
    const matching = [c("duckstation"), c("pcsx2"), c("rpcs3")];
    const all = [...matching, c("emu:vita3k")];
    expect(withCurrentCore(matching, all, "emu:vita3k").map((x) => x.id)).toEqual([
      "emu:vita3k", "duckstation", "pcsx2", "rpcs3",
    ]);
  });

  it("leaves the list alone when the core is already in it", () => {
    const list = [c("gambatte"), c("sameboy")];
    expect(withCurrentCore(list, list, "gambatte")).toBe(list);
  });

  it("cannot invent a core that is not installed", () => {
    // An uninstalled core is in no list at all. Adding a fake entry would let
    // it be re-selected, which would write a launcher pointing at nothing.
    const list = [c("gambatte")];
    expect(withCurrentCore(list, list, "mupen64plus_next").map((x) => x.id)).toEqual([
      "gambatte",
    ]);
  });

  it("does nothing when no core is set", () => {
    const list = [c("gambatte")];
    expect(withCurrentCore(list, list, "")).toBe(list);
  });
});

describe("pinnedLabel", () => {
  const c = (id: string) => ({ id });

  it("names a core that is no longer installed", () => {
    // Uninstalling RetroArch takes its cores with it, and every game that ran
    // on one keeps a core_id naming something absent. Blank reads as a broken
    // editor; this reads as the thing that actually happened.
    expect(pinnedLabel([c("gambatte")], "mupen64plus_next"))
      .toBe("mupen64plus_next (not installed)");
  });

  it("drops the namespace from an emulator id, which is ours and not a name", () => {
    expect(pinnedLabel([c("gambatte")], "emu:vita3k")).toBe("vita3k (not installed)");
  });

  it("says nothing when the core is there", () => {
    // Steam shows this only when nothing is selected, so an unnecessary one
    // would sit where a real core name belongs.
    expect(pinnedLabel([c("gambatte")], "gambatte")).toBe("");
    expect(pinnedLabel([c("gambatte")], "")).toBe("");
  });
});

/**
 * The system row: which of a multi-system core's systems a game is.
 *
 * Six of the seven cores installed on the device this was written for cover
 * more than one, libretro lists them alphabetically, and before this row the
 * answer was inferred from whichever system's cover art matched the filename
 * first -- which put three Mega Drive games on a Game Gear shelf.
 */
const sega = {
  id: "genesis_plus_gx",
  databases: [
    "Sega - Game Gear",
    "Sega - Master System - Mark III",
    "Sega - Mega Drive - Genesis",
  ],
  database_labels: ["Game Gear", "Master System", "Genesis"],
} as Core;

const snes = {
  id: "bsnes",
  databases: ["Nintendo - Super Nintendo Entertainment System"],
  database_labels: ["SNES"],
} as Core;

describe("systemOptions", () => {
  it("offers each system a core covers, under the name people use", () => {
    expect(systemOptions(sega)).toEqual([
      { data: "Sega - Game Gear", label: "Game Gear" },
      { data: "Sega - Master System - Mark III", label: "Master System" },
      { data: "Sega - Mega Drive - Genesis", label: "Genesis" },
    ]);
  });

  // The row draws itself off this: a question with one answer is not a
  // question, and every single-system core would otherwise gain a row.
  it("says nothing for a core covering one system", () => {
    expect(systemOptions(snes)).toEqual([]);
    expect(systemOptions(null)).toEqual([]);
  });

  // A label the backend's table has never seen comes through empty; the option
  // still has to be pickable, so it falls back to the full name.
  it("falls back to the database name when no label came with it", () => {
    const odd = { databases: ["Sega - PICO", "Sega - SG-1000"], database_labels: [] } as unknown as Core;
    expect(systemOptions(odd).map((o) => (o as { label: string }).label)).toEqual([
      "Sega - PICO",
      "Sega - SG-1000",
    ]);
  });
});

describe("defaultSystem", () => {
  it("starts on what the file says it is", () => {
    expect(defaultSystem(sega, "Sega - Mega Drive - Genesis")).toBe(
      "Sega - Mega Drive - Genesis",
    );
  });

  /*
   * The core's first system is the wrong answer and the reason this exists:
   * alphabetical order makes it Game Gear. It is still where the row has to
   * start when the file says nothing -- a `.cue` names a medium, not a system
   * -- because the dropdown has to show something, and this is what the game
   * would have been filed as anyway.
   */
  it("falls back to the core's first system when the file says nothing", () => {
    expect(defaultSystem(sega, "")).toBe("Sega - Game Gear");
  });

  // The editor's case: the game is already filed somewhere, and that is what
  // the row should show until somebody changes it.
  it("keeps where a game is already filed", () => {
    expect(defaultSystem(sega, "Sega - Mega Drive - Genesis", "Sega - Game Gear")).toBe(
      "Sega - Game Gear",
    );
  });

  /*
   * A stale answer from another core must not survive a core change: a
   * DropdownItem whose selectedOption is in none of its options draws nothing
   * at all, so the row would go blank rather than wrong.
   */
  it("ignores a system the core does not claim", () => {
    expect(defaultSystem(sega, "Nintendo - Game Boy", "Sony - PlayStation")).toBe(
      "Sega - Game Gear",
    );
  });

  it("answers nothing for a core with one system", () => {
    expect(defaultSystem(snes, "Nintendo - Super Nintendo Entertainment System")).toBe("");
  });
});

describe("editorSystem", () => {
  // Fire Emblem on Azahar opened its editor saying "Unsaved: system".
  it("keeps a one-system core's stored system on the game's own core", () => {
    expect(editorSystem(snes, "", "Nintendo - Super Nintendo Entertainment System", true))
      .toBe("Nintendo - Super Nintendo Entertainment System");
  });

  it("drops it once the game moves to another core", () => {
    expect(editorSystem(snes, "", "Sega - Game Gear", false)).toBe("");
  });

  it("leaves a multi-system core's choice to defaultSystem", () => {
    expect(editorSystem(sega, "", "Sega - Mega Drive - Genesis", true))
      .toBe("Sega - Mega Drive - Genesis");
  });
});

describe("coreLabel", () => {
  /*
   * What the editor's save toast calls the thing a game now runs on.
   *
   * It used to name the *platform*, which is what does not change when you
   * switch core: swapping snes9x for bsnes said "now runs on Super Nintendo",
   * reporting the one fact the change had not touched.
   */
  const CORES = [
    {
      id: "bsnes_libretro",
      short_name: "bsnes",
      display_name: "Nintendo - SNES / SFC (bsnes)",
    },
    // A core whose .info had no `corename`, so the backend left short_name
    // empty and the name is only in the display name.
    { id: "odd_libretro", short_name: "", display_name: "Sega - MS (BlastEm)" },
    { id: "emu:rpcs3", short_name: "RPCS3", display_name: "RPCS3" },
  ];

  it("prefers the core's own name", () => {
    expect(coreLabel(CORES, "bsnes_libretro")).toBe("bsnes");
  });

  it("names a standalone emulator without its id prefix", () => {
    expect(coreLabel(CORES, "emu:rpcs3")).toBe("RPCS3");
  });

  it("falls back to trimming the display name, as the picker does", () => {
    expect(coreLabel(CORES, "odd_libretro")).toBe("BlastEm");
  });

  // A core uninstalled since the game was added is in no list, and the id is
  // the only name left. `emu:` is machinery, not part of a name.
  it("falls back to the id for something not in the list", () => {
    expect(coreLabel(CORES, "gone_libretro")).toBe("gone_libretro");
    expect(coreLabel(CORES, "emu:vita3k")).toBe("vita3k");
  });

  it("has nothing to say about no core", () => {
    expect(coreLabel(CORES, "")).toBe("");
  });

  it("survives an empty list, which is what a failed probe leaves", () => {
    expect(coreLabel([], "bsnes_libretro")).toBe("bsnes_libretro");
  });
});

describe("runnersPhrase", () => {
  const port = { ...core("emu:dusklight", "Dusklight"), port: true } as Core;
  const emulator = core("emu:quill", "Quill");
  const libretro = core("snes9x", "Nintendo - SNES / SFC (Snes9x)");

  // A port is not an emulator; counting it as one is what this is for.
  it("counts ports, emulators and cores as their own kinds", () => {
    expect(runnersPhrase([port, emulator])).toBe("1 port and 1 emulator");
    expect(runnersPhrase([port, emulator, libretro, libretro])).toBe(
      "1 port, 1 emulator and 2 RetroArch cores",
    );
    expect(runnersPhrase([emulator, emulator])).toBe("2 emulators");
  });
});

describe("pickerOptions", () => {
  const core = (id: string, databases: string[], port = false) =>
    ({ id, display_name: id.replace("emu:", ""), databases, port }) as Core;
  const dolphin = core("emu:dolphin", ["Nintendo - GameCube", "Nintendo - Wii"]);
  const pcsx2 = core("emu:pcsx2", ["Sony - PlayStation 2"]);
  const ppsspp = core("emu:ppsspp", ["Sony - PlayStation Portable"]);
  const waiting = (id: string, port: boolean) => ({
    core_id: `emu:${id}`, emulator_id: id, name: id, port, plays: "", system: "",
  });
  const twilight = {
    matching_cores: [dolphin, pcsx2, ppsspp], all_cores: [dolphin, pcsx2, ppsspp],
    file_systems: ["Nintendo - GameCube"],
    uninstalled_emulators: [waiting("dusklight", true), waiting("primehack", false)],
  } as unknown as RomProbe;
  const ids = (probe: RomProbe, everything = false, current = "") =>
    pickerOptions(probe, everything, current).options.map((one) => one.data);

  it("puts the port that plays this disc first, installed or not", () => {
    expect(ids(twilight)[0]).toBe("emu:dusklight");
  });
  it("shows the disc's own system, then what installs for it", () => {
    expect(ids(twilight)).toEqual(["emu:dusklight", "emu:dolphin", "emu:primehack"]);
  });
  it("keeps other systems behind the switch, and counts them for it", () => {
    expect(pickerOptions(twilight, false).hidden).toBe(2);
    expect(ids(twilight, true)).toEqual(
      ["emu:dusklight", "emu:dolphin", "emu:primehack", "emu:pcsx2", "emu:ppsspp"]);
  });
  it("lists a core once, though the probe sends it in two lists", () => {
    // The probe's lists are separate copies: the same core, two objects.
    const copy = (list: Core[]) => list.map((one) => ({ ...one }));
    const copies = { ...twilight, all_cores: copy(twilight.all_cores) } as RomProbe;
    expect(ids(copies, false, "emu:dolphin")).toEqual(["emu:dusklight", "emu:dolphin", "emu:primehack"]);
    expect(ids(copies, true)).toEqual(
      ["emu:dusklight", "emu:dolphin", "emu:primehack", "emu:pcsx2", "emu:ppsspp"]);
  });

  it("always shows what the game is set to", () => {
    expect(ids(twilight, false, "emu:pcsx2")).toContain("emu:pcsx2");
  });
  it("where the file names no system, lists all that open its format", () => {
    const unknown = { ...twilight, file_systems: [], uninstalled_emulators: [] } as RomProbe;
    expect(ids(unknown)).toEqual(["emu:dolphin", "emu:pcsx2", "emu:ppsspp"]);
    expect(pickerOptions(unknown, false).hidden).toBe(0);
  });
  it("where nothing installed plays its system, still lists the format", () => {
    const wiiU = { ...twilight, file_systems: ["Nintendo - Wii U"] } as RomProbe;
    expect(ids(wiiU)).toEqual(
      ["emu:dusklight", "emu:dolphin", "emu:pcsx2", "emu:ppsspp", "emu:primehack"]);
  });
});
