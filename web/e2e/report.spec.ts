import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

// The research note (/report/) is printed to PDF; these checks guard what a print would hide.
const META = JSON.parse(readFileSync(join(__dirname, "..", "public", "data", "overview.json"), "utf8")).meta;

test.describe("/report/", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/report/");
  });

  test("has five A4 sheets, each carrying the snapshot", async ({ page }) => {
    const sheets = page.locator("section.sheet");
    await expect(sheets).toHaveCount(5);
    for (const folio of await page.locator("footer.folio").all()) await expect(folio).toContainText(META.snapshot);
  });

  test("no sheet's content runs past its page", async ({ page }) => {
    const over = await page.$$eval(".sheet-body", (bodies) =>
      bodies.map((b, i) => ({ page: i + 1, over: b.scrollHeight - b.clientHeight })).filter((s) => s.over > 1));
    expect(over).toEqual([]);
  });

  test("site styles do not reshape the note's charts or tables", async ({ page }) => {
    // A global class once forced every bar to 9px and turned tables into grids: the drawn
    // geometry must be the geometry the code computed.
    const bad = await page.$$eval(".report svg rect", (rects) =>
      (rects as SVGRectElement[]).filter((r) => {
        const svg = r.ownerSVGElement!;
        const scale = svg.getBoundingClientRect().height / svg.viewBox.baseVal.height;
        return Math.abs(r.getBoundingClientRect().height / scale - Number(r.getAttribute("height"))) > 0.5;
      }).length);
    expect(bad).toBe(0);
    const displays = await page.$$eval(".report table", (ts) => ts.map((t) => getComputedStyle(t).display));
    expect(displays.every((d) => d === "table")).toBe(true);
  });

  test("shows the example answer in full, caveat and verdict included", async ({ page }) => {
    const box = page.locator(".example");
    await expect(box).toContainText(/Caveats?:/);
    await expect(box).toContainText("Verdict:");
    await expect(box).not.toContainText("**");
  });
});
