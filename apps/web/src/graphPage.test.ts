import { describe, expect, it } from "vitest";
import { pageOffset } from "./graphPage";

describe("graph page jumps", () => {
  it("includes the partial last page and excludes the page after a full one", () => {
    expect(pageOffset("1", 25, 51)).toBe(0);
    expect(pageOffset("3", 25, 51)).toBe(50);
    expect(pageOffset("3", 25, 50)).toBeNull();
    expect(pageOffset("2", 100, 100)).toBeNull();
    expect(pageOffset("1", 60, 0)).toBeNull();
  });

  it("rejects invalid offsets instead of querying them", () => {
    for (const value of [
      "",
      "x",
      "Infinity",
      "0",
      "-1",
      "1.5",
      "9999999999999",
    ])
      expect(pageOffset(value, 60, 240)).toBeNull();
  });
});
