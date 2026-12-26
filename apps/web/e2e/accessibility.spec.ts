import { test, expect } from "@playwright/test";

test("narrow viewport exposes repository navigation and keyboard graph inspection", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#token=test-only-not-for-real-data-1234");

  const sidebar = page.getByRole("button", { name: "Toggle sidebar" });
  const repository = page.getByRole("combobox", { name: "Repository" });
  await expect(sidebar).toHaveAttribute("aria-expanded", "false");
  await expect(repository).not.toBeVisible();
  await sidebar.focus();
  await page.keyboard.press("Enter");
  await expect(sidebar).toHaveAttribute("aria-expanded", "true");
  await expect(repository).toBeVisible();

  await page
    .getByRole("navigation", { name: "Workspace navigation" })
    .getByRole("button", { name: "Import repository" })
    .click();
  await sidebar.click();
  await page.getByRole("button", { name: "Analyze example" }).click();
  await expect(
    page.getByRole("heading", { name: "Harbor · Example" }),
  ).toBeVisible({ timeout: 25000 });
  const architecture = page
    .getByRole("navigation")
    .getByRole("button", { name: "Architecture" });
  await architecture.click();
  await expect(architecture).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".node").first()).toBeVisible();

  const labels = page.getByRole("button", { name: "Edge labels" });
  await expect(labels).toHaveAttribute("aria-pressed", "true");
  await labels.click();
  await expect(labels).toHaveAttribute("aria-pressed", "false");

  const list = page.getByRole("button", { name: "Node list" });
  await list.focus();
  await page.keyboard.press("Enter");
  await expect(list).toHaveAttribute("aria-pressed", "true");
  await page
    .getByRole("textbox", { name: "Filter graph by name" })
    .fill("server/");
  const results = page.locator(".graph-list .result");
  await expect(results).toHaveCount(6);
  await results.first().focus();
  await page.keyboard.press("Enter");
  await expect(results.first()).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("heading", { name: "Inspector" })).toBeVisible();
  await page.getByRole("button", { name: "Close inspector" }).click();
  await expect(
    page.getByRole("heading", { name: "Inspector" }),
  ).not.toBeVisible();
  await list.click();
  await expect(page.locator(".node")).toHaveCount(6);
});
