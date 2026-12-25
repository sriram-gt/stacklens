import { expect, test } from "vitest";
import { distribution, indexed } from "./metrics";
test("language distribution uses actual counts", () => {
  expect(distribution({ JSX: 1, Python: 4 }).map((x) => x.value)).toEqual([
    4, 1,
  ]);
  expect(distribution({})).toEqual([]);
});
test("skipped binaries and unsupported files are not indexed", () => {
  expect(
    indexed({ analyzed: 4, indexed: 2, failed: 1, binary: 9, unsupported: 3 }),
  ).toBe(7);
});
