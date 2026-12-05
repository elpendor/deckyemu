import { describe, expect, it } from "vitest";

import { failedHeading } from "./launchFailure";

describe("the failure dialog's heading", () => {
  it("says it closed right after starting", () => {
    expect(failedHeading("Golden Sun")).toBe("Golden Sun closed right after starting");
  });
});
