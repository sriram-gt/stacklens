import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
test("local import to graph", async ({ page }) => {
  const root = path.resolve("../../.local/project");
  fs.mkdirSync(root, { recursive: true });
  fs.writeFileSync(
    path.join(root, "service.py"),
    "from billing import charge\ndef run(): return charge()",
  );
  fs.writeFileSync(path.join(root, "billing.py"), "def charge(): pass");
  page.on("pageerror", (e) => console.error(e));
  await page.goto("/#token=test-only-not-for-real-data-1234");
  await page.locator("nav").getByTitle("Import", { exact: true }).click();
  await page.getByLabel("Location").fill(root);
  await page.getByText("Import and analyze").click();
  await expect(page.getByText("Analysis summary")).toBeVisible({
    timeout: 25000,
  });
  await page.getByText("Explore architecture").click();
  await expect(page.locator(".node")).toHaveCount(2);
  await page.getByPlaceholder("Filter by name…").fill("billing");
  await expect(page.locator(".node")).toHaveCount(1);
});
