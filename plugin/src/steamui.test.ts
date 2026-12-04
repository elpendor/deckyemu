import { beforeEach, describe, expect, it, vi } from "vitest";

/*
 * The plugin's Quick Access class names, against a loader that has none.
 *
 * Loader 3.2.9 on a Steam built with Vite exports `quickAccessMenuClasses` as
 * `undefined`, and the title row read `.Title` straight off it: a TypeError on
 * every render of the Quick Access tab. These pin the fallback.
 */

const loader: { quickAccessMenuClasses: Record<string, string> | undefined } = {
  quickAccessMenuClasses: undefined,
};
const own: Record<string, string> = {};

vi.mock("@decky/ui", () => ({
  get quickAccessMenuClasses() {
    return loader.quickAccessMenuClasses;
  },
}));
vi.mock("../../src/steamui/quickAccessClasses", () => ({
  quickAccessMenuClasses: new Proxy({}, { get: (_target, key: string) => own[key] ?? "" }),
}));
vi.mock("../../src/ui", () => ({}));
vi.mock("../../src/steamui/sound", () => ({ playNavSound: () => undefined }));

const { quickAccessMenuClasses } = await import("./steamui");

describe("quickAccessMenuClasses", () => {
  beforeEach(() => {
    loader.quickAccessMenuClasses = undefined;
    for (const key of Object.keys(own)) delete own[key];
  });

  it("does not throw when the loader has no map", () => {
    expect(() => quickAccessMenuClasses.Title).not.toThrow();
  });

  it("falls back to our own lookup", () => {
    own.Title = "vite_title_class";
    expect(quickAccessMenuClasses.Title).toBe("vite_title_class");
  });

  it("is an empty string when neither has it", () => {
    expect(quickAccessMenuClasses.Title).toBe("");
  });

  it("prefers the loader's map when it has one", () => {
    own.Title = "ours";
    loader.quickAccessMenuClasses = { Title: "loaders" };
    expect(quickAccessMenuClasses.Title).toBe("loaders");
  });

  it("reads the loader on each access, not once at import", () => {
    expect(quickAccessMenuClasses.Title).toBe("");
    loader.quickAccessMenuClasses = { Title: "late" };
    expect(quickAccessMenuClasses.Title).toBe("late");
  });
});
