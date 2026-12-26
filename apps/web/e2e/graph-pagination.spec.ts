import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("large graph pages stay navigable by keyboard and export only visible nodes", async ({
  page,
}) => {
  // This is an inert input fixture for the real local indexer, not a mocked API.
  const work = path.resolve("../../.local");
  fs.mkdirSync(work, { recursive: true });
  const root = fs.mkdtempSync(path.join(work, "paged-graph-"));
  try {
    const symbol = (i: number) => "graph_unit_" + String(i).padStart(3, "0");
    fs.writeFileSync(
      path.join(root, "specimen.py"),
      Array.from(
        { length: 130 },
        (_, i) =>
          `def ${symbol(i)}():\n    return ${i ? symbol(i - 1) + "()" : "0"}\n`,
      ).join("\n"),
    );
    await page.goto("/#token=test-only-not-for-real-data-1234");
    const nav = page.getByRole("navigation", { name: "Workspace navigation" });
    await nav.getByRole("button", { name: "Import repository" }).click();
    await page.getByLabel("Location").fill(root);
    await page.getByRole("button", { name: "Import and analyze" }).click();
    await expect(
      page.getByRole("heading", { name: path.basename(root) }),
    ).toBeVisible({ timeout: 25000 });
    await nav.getByRole("button", { name: "Architecture" }).click();
    await page.getByRole("button", { name: "Node list" }).click();
    await page.getByLabel("Graph mode").selectOption("all");
    const filter = page.getByLabel("Filter graph by name");
    await filter.fill("graph_unit_");
    const status = page.locator(".canvas footer").getByRole("status");
    await expect(status).toContainText("Nodes 1–60 of 130");
    const rows = page.locator(".graph-list .result");
    await expect(rows).toHaveCount(60);
    await rows.first().click();
    await expect(
      page.getByRole("heading", { name: "Inspector" }),
    ).toBeVisible();

    const jump = page.getByRole("spinbutton", { name: "Page", exact: true });
    await jump.fill("3");
    await jump.press("Enter");
    await expect(status).toContainText("Nodes 121–130 of 130");
    await expect(jump).toBeFocused();
    await expect(rows).toHaveCount(10);
    await expect(page.getByRole("heading", { name: "Inspector" })).toHaveCount(
      0,
    );
    await expect(page.getByLabel("Next graph page")).toBeDisabled();
    await jump.fill("4");
    await jump.press("Enter");
    expect(
      await jump.evaluate((el: HTMLInputElement) => el.validity.rangeOverflow),
    ).toBe(true);
    await expect(rows).toHaveCount(10);

    const names = await rows.locator("strong").allTextContents();
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "SVG", exact: true }).click();
    const svg = fs.readFileSync(await (await download).path(), "utf8");
    expect(svg.match(/<rect /g)).toHaveLength(10);
    for (const name of names) expect(svg).toContain(">" + name + "</text>");

    await page.getByLabel("Previous graph page").click();
    await expect(status).toContainText("Nodes 61–120 of 130");
    await page.getByLabel("Nodes per page").selectOption("100");
    await expect(status).toContainText("Nodes 1–100 of 130");
    await page.getByLabel("Next graph page").click();
    await expect(status).toContainText("Nodes 101–130 of 130");
    await filter.fill("graph_unit_017");
    await expect(status).toContainText("Nodes 1–1 of 1");
    await expect(rows).toHaveCount(1);
    await expect(jump).toBeHidden();
    await page.getByRole("button", { name: "Node list" }).click();
    await expect(page.locator(".node")).toHaveCount(1);
    await expect(page.locator(".node")).toContainText("graph_unit_017");
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
