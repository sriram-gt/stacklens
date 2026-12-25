import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
test("full-stack evidence and incremental changes", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const root = path.resolve("../../.local/harbor-e2e");
  fs.cpSync("../../examples/harbor", root, { recursive: true });
  const extra = path.join(root, "extension.py");
  fs.writeFileSync(extra, "def original(): pass");
  await page.goto("/#token=test-only-not-for-real-data-1234");
  const nav = (name: string) =>
    page.locator("nav").getByTitle(name, { exact: true }).click();
  await nav("Import");
  await page.getByLabel("Location").fill(root);
  await page.getByText("Import and analyze").click();
  await expect(page.getByText("Analysis summary")).toBeVisible({
    timeout: 25000,
  });
  await expect(page.getByText("server/main.py")).toBeVisible();
  await page.screenshot({ path: "../../docs/overview.png" });
  await nav("Architecture");
  await expect(page.locator(".node").first()).toBeVisible();
  await page.getByPlaceholder("Filter by name…").fill("server/");
  await expect(page.locator(".node")).toHaveCount(6);
  await page.waitForTimeout(450);
  await page.screenshot({ path: "../../docs/architecture.png" });
  await nav("API Explorer");
  await page.getByLabel("Method").selectOption("DELETE");
  await expect(page.getByText("No matching results.")).toBeVisible();
  await page.getByLabel("Method").selectOption("GET");
  await page
    .getByText("/api/v1/shop/orders/{order_id}", { exact: true })
    .click();
  await page.getByText("View source").click();
  await expect(page.getByText("server/orders.py · L7")).toBeVisible();
  await expect(page.locator(".monaco-editor").first()).toBeVisible({
    timeout: 12000,
  });
  await nav("Database");
  await expect(page.locator(".node")).toHaveCount(4);
  await page.waitForTimeout(350);
  await page.screenshot({ path: "../../docs/database.png" });
  await page.locator(".node").getByText("Order", { exact: true }).click();
  await page.getByText("Explore impact").click();
  await page.getByRole("spinbutton").fill("5");
  await expect(
    page.locator(".node").getByText("get_order", { exact: true }),
  ).toBeVisible();
  await nav("Documentation");
  const file = page.waitForEvent("download");
  await page.getByText("markdown", { exact: true }).click();
  expect(fs.readFileSync(await (await file).path(), "utf8")).toContain(
    "get_order",
  );
  await nav("Search");
  await page.getByPlaceholder("Search repository…").fill("original");
  await expect(page.locator(".result")).toHaveCount(1);
  fs.writeFileSync(extra, "def revised(): pass");
  await page.getByText("Reanalyze").click();
  await expect(page.getByText("Analysis summary")).toBeVisible({
    timeout: 20000,
  });
  await nav("Search");
  await page.getByPlaceholder("Search repository…").fill("revised");
  await expect(page.locator(".result")).toHaveCount(1);
  await page.getByPlaceholder("Search repository…").fill("original");
  await expect(page.getByText("No matching results.")).toBeVisible();
  await nav("Import");
  await page.getByText("Analyze example").click();
  await expect(
    page.getByRole("heading", { name: "Harbor · Example", level: 1 }),
  ).toBeVisible();
  await page
    .getByLabel("Repository", { exact: true })
    .selectOption({ label: "harbor-e2e" });
  await expect(page.getByRole("heading", { name: "harbor-e2e" })).toBeVisible();
  expect(errors).toEqual([]);
});
