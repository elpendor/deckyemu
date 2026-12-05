import { describe, expect, it } from "vitest";

import { pickedOrAll, systemsOf } from "./restorePick";

const game = (id: string, platform: string) => ({
  id,
  title: id,
  platform,
  bytes: 1,
});

describe("picking what to restore", () => {
  it("groups games by system, keeping their order", () => {
    const systems = systemsOf([
      game("a", "NES"),
      game("b", "NES"),
      game("c", "PS2"),
    ]);
    expect(systems.map((system) => [system.name, system.games.length])).toEqual(
      [
        ["NES", 2],
        ["PS2", 1],
      ],
    );
  });

  it("sends null for a list that is all of it, so a full restore stays one", () => {
    const contents = {
      parts: [
        { id: "roms", bytes: 1 },
        { id: "saves", bytes: 1 },
      ],
      games: [game("a", "NES")],
    };
    expect(pickedOrAll(contents, ["roms", "saves"], ["a"])).toEqual([
      null,
      null,
    ]);
    expect(pickedOrAll(contents, ["saves"], ["a"])).toEqual([["saves"], null]);
    expect(pickedOrAll(contents, ["roms", "saves"], [])).toEqual([null, []]);
  });
});
