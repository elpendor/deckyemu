import { describe, expect, it } from "vitest";

import { failedHeading } from "./launchFailure";

describe("the failure dialog's heading", () => {
  it("says right after starting only for a game that closed at once", () => {
    expect(failedHeading("Golden Sun", "start")).toBe("Golden Sun closed right after starting");
    expect(failedHeading("Golden Sun", "crash")).toBe("Golden Sun crashed");
  });
});
