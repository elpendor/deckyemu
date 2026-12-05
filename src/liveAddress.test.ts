import { describe, expect, it } from "vitest";

import { parseAddress } from "./liveAddress";

describe("parseAddress", () => {
  it("reads the address the sending device shows", () =>
    expect(parseAddress(" 192.168.0.119:42681 ")).toEqual({
      address: "192.168.0.119",
      port: 42681,
    }));
  it("needs the port", () => expect(parseAddress("192.168.0.119")).toBeNull());
  it("refuses a port out of range", () =>
    expect(parseAddress("192.168.0.1:70000")).toBeNull());
  it("refuses anything else", () =>
    expect(parseAddress("steamdeck")).toBeNull());
});
