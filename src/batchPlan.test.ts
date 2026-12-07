import { describe, expect, it } from "vitest";

import type { ResolvedGame, RomProbe } from "./backend";
import { classify, classifyProbe, forFileSystem } from "./batchPlan";

/**
 * Where each file lands on the batch review. What starts ticked is what gets
 * added if nobody looks, so the defaults are the part worth pinning.
 */

function probe(extra: Partial<RomProbe> = {}): RomProbe {
  return {
    extension: "sfc",
    match_extension: "sfc",
    what: ".sfc",
    can_unpack: false,
    unpack_kind: "zip",
    archived_content: "",
    save_backup: null,
    already_added: null,
    disc_set: [],
    disc_playlist: "",
    disc_folder_warning: "",
    track_warning: "",
    is_archive: false,
    provisional_title: "Harbor Dash",
    matching_cores: [],
    all_cores: [],
    suggested_core_id: "snes9x_libretro",
    unsupported_extension: false,
    system_for_core: {},
    ...extra,
  } as RomProbe;
}

function resolved(extra: Partial<ResolvedGame> = {}): ResolvedGame {
  return {
    title: "Harbor Dash",
    system: "Nintendo - Super Nintendo Entertainment System",
    matched_name: "Harbor Dash (USA)",
    match_kind: "exact",
    title_source: "libretro",
    art: {},
    art_source: "libretro",
    art_game_name: "",
    core_id: "snes9x_libretro",
    rom_path: "/inbox/Harbor Dash.sfc",
    ...extra,
  } as ResolvedGame;
}

describe("classifyProbe", () => {
  it("leaves an ordinary ROM to the lookup", () => {
    expect(classifyProbe(probe())).toBeNull();
  });

  describe("a file nothing installed plays, with something that would", () => {
    const port = { core_id: "emu:p", emulator_id: "p", name: "Portly", port: true, plays: "x", system: "" };
    const emu = { core_id: "emu:e", emulator_id: "e", name: "Emmy", port: false, plays: "", system: "" };
    const nothing = (list: typeof port[]) => probe({ suggested_core_id: "", uninstalled_emulators: list });

    it("installs the port that is its game, even where a core could be installed", () => {
      expect(classifyProbe(nothing([emu, port]), 3)?.reason).toBe("Installs Portly on Add");
    });
    it("installs an emulator only where no core could", () => {
      expect(classifyProbe(nothing([emu]), 0)?.reason).toBe("Installs Emmy on Add");
      expect(classifyProbe(nothing([emu]), 3)?.reason).toBe("Installs a core first");
    });
    it("ticked, with the install as its step", () => {
      const verdict = classifyProbe(nothing([port]))!;
      expect([verdict.include, verdict.step, verdict.blocked]).toEqual([true, "emulator", undefined]);
    });
  });

  it("puts what belongs to a game under Other files, never ticked", () => {
    for (const [extra, kind] of [
      [{ save_backup: [] }, "save"],
      [{ rom_patch: { kind: "ips" } }, "patch"],
      [{ game_content: { label: "Update 1.1", app_id: 0, title: "" } }, "content"],
    ] as [Partial<RomProbe>, string][]) {
      expect(classifyProbe(probe(extra))).toMatchObject({ bucket: "other", other: kind, include: false });
    }
  });

  it("gives a package the step it needs, the emulator first", () => {
    const pkg = { installed: false, title_id: "", emulator_ready: true, emulator_id: "x", emulator_name: "X" };
    expect(classifyProbe(probe({ ps4_package: pkg } as Partial<RomProbe>)))
      .toMatchObject({ bucket: "check", step: "package", include: true });
    expect(classifyProbe(probe({ ps4_package: { ...pkg, emulator_ready: false } } as Partial<RomProbe>)))
      .toMatchObject({ step: "emulator", reason: "X installs on Add, then the game" });
  });

  it("says when a Vita package has no key for it, before anything installs", () => {
    const pkg = { installed: false, title_id: "", emulator_ready: false, emulator_id: "x",
      emulator_name: "X", licence: false, licence_candidates: ["other.zrif"] };
    expect(classifyProbe(probe({ vita_package: pkg } as unknown as Partial<RomProbe>)))
      .toMatchObject({ include: false, reason: "The key here is for another game" });
    expect(classifyProbe(probe({ vita_package: { ...pkg, licence_candidates: [] } } as unknown as Partial<RomProbe>)))
      .toMatchObject({ include: false, reason: "Needs its licence key", blocked: true });
  });

  it("blocks a PS3 package without its .rap only when the package needs one", () => {
    const pkg = { installed: false, title_id: "", emulator_ready: true, emulator_id: "rpcs3",
      emulator_name: "RPCS3", content_id: "UP0000-NPUB00000_00-HARBORDASH000000",
      licence_state: "", licence_needed: true };
    const verdict = (extra: object) =>
      classifyProbe(probe({ ps3_package: { ...pkg, ...extra } } as unknown as Partial<RomProbe>));
    expect(verdict({})).toMatchObject({ reason: "Needs its licence key", blocked: true });
    expect(verdict({ licence_needed: false })).toMatchObject({ include: true, step: "package" });
    expect(verdict({ licence_needed: null })).toMatchObject({ include: true, step: "package" });
    expect(verdict({ licence_state: "waiting" })).toMatchObject({ include: true, step: "package" });
  });

  it("unpacks what nothing can open as it is", () => {
    const xenia = { id: "emu:xenia", extensions: ["stfs"] } as unknown as RomProbe["all_cores"][number];
    expect(classifyProbe(probe({ can_unpack: true, archived_content: "stfs", suggested_core_id: "",
      all_cores: [xenia] }))).toMatchObject({ step: "unpack", include: false, blocked: true });
  });

  it("blocks a zipped Xbox 360 package when nothing installed runs one", () => {
    expect(classifyProbe(probe({ can_unpack: true, archived_content: "stfs", suggested_core_id: "",
      all_cores: [] }))).toMatchObject({ blocked: true, reason: expect.stringContaining("Xbox 360") });
  });

  it("blocks an .nsz when nothing installed runs what it unpacks to", () => {
    const nsz = { can_unpack: true, unpack_kind: "nsz" as const, suggested_core_id: "" };
    expect(classifyProbe(probe({ ...nsz, all_cores: [] })))
      .toMatchObject({ blocked: true, include: false });
    const runsNsp = { id: "emu:x", extensions: ["nsp"] } as unknown as RomProbe["all_cores"][number];
    expect(classifyProbe(probe({ ...nsz, all_cores: [runsNsp] })))
      .toMatchObject({ step: "unpack", include: false, blocked: true });
  });

  it("offers a core, or RetroArch first, when one could run the file", () => {
    expect(classifyProbe(probe({ suggested_core_id: "" }), 2, true))
      .toMatchObject({ step: "core", include: true });
    expect(classifyProbe(probe({ suggested_core_id: "" }), 2, false))
      .toMatchObject({ step: "retroarch", include: false });
  });

  it("says which files nothing runs at all", () => {
    expect(classifyProbe(probe({ suggested_core_id: "", what: ".n64" }))?.reason).toBe(
      "Nothing runs .n64 files",
    );
    expect(classifyProbe(probe({ suggested_core_id: "", unsupported_extension: true }))?.bucket).toBe("cant");
  });

  it("lets an emulator be picked when something is installed", () => {
    const installed = { all_cores: [{ id: "emu:custom" } as unknown as RomProbe["all_cores"][number]] };
    expect(classifyProbe(probe({ suggested_core_id: "", what: ".n64", ...installed })))
      .toMatchObject({ bucket: "check", blocked: true, pick: true, include: false });
    expect(classifyProbe(probe({ suggested_core_id: "", unsupported_extension: true, ...installed })))
      .toMatchObject({ pick: true });
  });
});

describe("classify", () => {
  it("puts an exact match in Ready, ticked", () => {
    expect(classify(probe(), resolved())).toEqual({ bucket: "ready", reason: "", include: true });
  });

  it("leaves a game already in the library unticked", () => {
    const verdict = classify(
      probe({ already_added: { app_id: "1", name: "Harbor Dash", same_file: true } }),
      resolved(),
    );
    expect(verdict).toMatchObject({ bucket: "check", include: false });
  });

  it("leaves a warned-about dump unticked, with the warning's first sentence", () => {
    const verdict = classify(
      probe({ track_warning: "This is one track of a disc. Send the .cue too." }),
      resolved(),
    );
    expect(verdict).toMatchObject({ bucket: "check", reason: "This is one track of a disc.", include: false });
  });

  it("ticks a name it could not confirm, and says so", () => {
    expect(classify(probe(), resolved({ title_source: "filename", match_kind: "none" })))
      .toMatchObject({ bucket: "check", include: true });
    expect(classify(probe(), null)).toMatchObject({ bucket: "check", include: true });
  });

  it("names the game a loose artwork match is for", () => {
    expect(
      classify(probe(), resolved({ match_kind: "index", title_source: "steamgriddb", art_game_name: "Harbor Dash 2" }))
        .reason,
    ).toBe("Artwork is for Harbor Dash 2");
  });

  it("does not repeat the title when the loose match named it", () => {
    expect(
      classify(probe(), resolved({ match_kind: "index", title_source: "libretro", art_game_name: "Harbor Dash" }))
        .reason,
    ).toBe("Close match");
  });
});

describe("forFileSystem", () => {
  const psp = { id: "psp_core", databases: ["Sony - PlayStation Portable"] };
  const xbox = { id: "xbox_core", databases: ["Microsoft - Xbox"] };
  const unknown = { id: "any_core", databases: [] as string[] };

  it("keeps only the cores for the system the file names", () => {
    expect(forFileSystem(probe({ file_systems: ["Microsoft - Xbox"] }), [psp, xbox, unknown])
      .map((core) => core.id)).toEqual(["xbox_core", "any_core"]);
  });

  it("so an Xbox disc with only other systems' cores offers its emulator", () => {
    const disc = probe({
      suggested_core_id: "", file_systems: ["Microsoft - Xbox"],
      uninstalled_emulators: [{ emulator_id: "xemu", name: "xemu", system: "Microsoft - Xbox" } as never],
    });
    expect(classifyProbe(disc, forFileSystem(disc, [psp]).length)?.reason).toBe("Installs xemu on Add");
  });

  it("keeps them all when the file names no system", () => {
    expect(forFileSystem(probe(), [psp, xbox])).toHaveLength(2);
  });
});

describe("the core Add installs", () => {
  it("is named on the row", () => {
    const none = probe({ suggested_core_id: "", all_cores: [] });
    expect(classifyProbe(none, 1, true, "xemu")?.reason).toBe("Installs the xemu core on Add");
  });
});
