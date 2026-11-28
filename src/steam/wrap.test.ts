import { describe, expect, it } from "vitest";

import { wrapMethod } from "./wrap";

describe("wrapMethod", () => {
  it("wraps, and puts the original back on undo", () => {
    const store = { get: (x: number) => x };
    const undo = wrapMethod(store, "get", (original) => (x: number) => original(x) + 1)!;
    expect(store.get(1)).toBe(2);
    undo();
    expect(store.get(1)).toBe(1);
  });

  it("leaves a later plugin's wrapper in place, with ours passing through", () => {
    const store = { get: (x: number) => x };
    const undo = wrapMethod(store, "get", (original) => (x: number) => original(x) + 1)!;
    const ours = store.get;
    store.get = (x: number) => ours(x) * 10; // another plugin, after us
    undo();
    expect(store.get(1)).toBe(10);
  });

  it("refuses a method that isn't there unless told it may be missing", () => {
    const proto: Record<string, unknown> = {};
    expect(wrapMethod(proto, "componentWillUnmount", (o) => o)).toBeNull();
    const undo = wrapMethod(proto, "componentWillUnmount", (o) => o, true)!;
    expect(typeof proto.componentWillUnmount).toBe("function");
    undo();
    expect("componentWillUnmount" in proto).toBe(false);
  });
});
