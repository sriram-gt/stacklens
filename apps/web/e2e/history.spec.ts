import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("browse retained metadata and reset selection when switching repositories", async ({
  page,
}) => {
  const root = fs.mkdtempSync(path.resolve("../../.local/snapshot-history-"));
  fs.writeFileSync(path.join(root, "first.py"), "def first(): pass");
  const other = fs.mkdtempSync(path.resolve("../../.local/snapshot-other-"));
  fs.writeFileSync(path.join(other, "elsewhere.py"), "def elsewhere(): pass");

  await page.goto("/#token=test-only-not-for-real-data-1234");
  const nav = (name: string) =>
    page.locator("nav").getByTitle(name, { exact: true }).click();
  const importRepo = async (directory: string) => {
    await nav("Import");
    await page.getByLabel("Location").fill(directory);
    await page.getByText("Import and analyze").click();
    await expect(page.getByText("Analysis summary")).toBeVisible({
      timeout: 25000,
    });
    await nav("Diagnostics");
  };

  await importRepo(root);
  const panel = page.getByRole("region", { name: "Retained snapshots" });
  const chooser = panel.getByRole("combobox", { name: "Retained snapshot" });
  const added = panel.getByRole("region", { name: "Added paths" });
  await expect(chooser.locator("option")).toHaveCount(1);
  await expect(added.getByText("first.py", { exact: true })).toBeVisible();
  const first = await chooser.inputValue();

  fs.writeFileSync(path.join(root, "second.py"), "def second(): pass");
  await page.getByRole("button", { name: "Reanalyze" }).click();
  await expect(page.getByText("Analysis summary")).toBeVisible({
    timeout: 25000,
  });
  await nav("Diagnostics");
  await expect(chooser.locator("option")).toHaveCount(2);
  await expect(added.getByText("second.py", { exact: true })).toBeVisible();
  await expect(chooser).not.toHaveValue(first);
  const latest = await chooser.inputValue();

  await chooser.selectOption(first);
  await expect(added.getByText("first.py", { exact: true })).toBeVisible();
  await expect(added.getByText("second.py", { exact: true })).not.toBeVisible();
  await expect(panel.getByText(/Metadata only/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "second.py · Explore impact" }),
  ).toBeVisible();

  await importRepo(other);
  await expect(chooser.locator("option")).toHaveCount(1);
  await expect(added.getByText("elsewhere.py", { exact: true })).toBeVisible();
  await page.getByLabel("Repository", { exact: true }).selectOption({
    label: path.basename(root),
  });
  await nav("Diagnostics");
  await expect(chooser).toHaveValue(latest);
  await expect(added.getByText("second.py", { exact: true })).toBeVisible();
});
