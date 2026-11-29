import { describe, expect, it } from "vitest";

import { steamShape, type RaAchievement } from "./achievements";

const ach = (id: number, earned: boolean): RaAchievement => ({
  id,
  title: `Pop ${id}`,
  description: "Pop a balloon.",
  earned,
  earned_at: earned ? 1788060970 : 0,
  badge: `https://media.example/Badge/${id}.png`,
  rarity: 12.5,
});

describe("steamShape", () => {
  const list = [ach(1, true), ach(2, false)];

  it("puts each unlock's own id inside it, which Steam's full page reads", () => {
    const user = steamShape("user_achievements", 7, "765", list) as any;
    expect(user.achievements).toEqual({ "1": { internal_key: 1, unlocked: true, unlock_time: 1788060970 } });
    expect(user.groups["0"]).toMatchObject({ completed_achievements: 1, is_completed: false });
  });

  it("gives the schema both badges and the rarity by id", () => {
    const schema = steamShape("schema", 7, "765", list) as any;
    expect(schema.groups[0].achievements[1]).toMatchObject({
      internal_key: 2,
      icon_achieved: "https://media.example/Badge/2.png",
      icon_unachieved: "https://media.example/Badge/2_lock.png",
    });
    expect(steamShape("globalpercentages", 7, "765", list)).toEqual({ percentages: { "1": 12.5, "2": 12.5 } });
  });

  it("answers the newer client's schema_v2 with the same schema", () => {
    expect(steamShape("schema_v2", 7, "765", list)).toEqual(steamShape("schema", 7, "765", list));
  });

  it("answers as Steam does for a game with none, so the section stays hidden", () => {
    expect((steamShape("schema", 7, "765", null) as any).groups).toEqual([]);
    expect((steamShape("schema_v2", 7, "765", null) as any).groups).toEqual([]);
    expect((steamShape("user_achievements", 7, "765", []) as any).achievements).toEqual({});
  });
});
