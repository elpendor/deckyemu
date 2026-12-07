import { describe, expect, it } from "vitest";

import { onlyOnAnotherDevice, shortcutExists } from "./shortcuts";

// Steam lists the account's other devices' shortcuts too, as installed there.
// One of those is not a shortcut on this machine: counted as one, a game
// moved from a Deck kept the Deck's id and was never added back here.
const overviews: Record<number, unknown> = {
  1: { per_client_data: [{ clientid: "0" }] },
  2: { per_client_data: [{ clientid: "4279873260904112509" }] },
  3: {
    per_client_data: [{ clientid: "4279873260904112509" }, { clientid: "0" }],
  },
  4: {},
};

describe("shortcutExists", () => {
  (globalThis as any).window = globalThis;
  (globalThis as any).appStore = {
    GetAppOverviewByAppID: (id: number) => overviews[id] ?? null,
  };

  it("counts a shortcut on this machine", () =>
    expect(shortcutExists(1)).toBe(true));
  it("not one only on another device", () =>
    expect(shortcutExists(2)).toBe(false));
  it("counts one on both", () => expect(shortcutExists(3)).toBe(true));
  it("counts one an older Steam reports without clients", () =>
    expect(shortcutExists(4)).toBe(true));
  it("not one Steam doesn't know", () => expect(shortcutExists(5)).toBe(false));
});

describe("onlyOnAnotherDevice", () => {
  it("is a game Steam knows only from another device", () =>
    expect(onlyOnAnotherDevice(2)).toBe(true));
  it("not one with a shortcut here too", () => {
    expect(onlyOnAnotherDevice(1)).toBe(false);
    expect(onlyOnAnotherDevice(3)).toBe(false);
  });
  // A shortcut deleted here is gone from every list: not ours to add back.
  it("not one Steam doesn't know, or reports without clients", () => {
    expect(onlyOnAnotherDevice(5)).toBe(false);
    expect(onlyOnAnotherDevice(4)).toBe(false);
  });
});
