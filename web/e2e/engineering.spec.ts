import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

// The engineering note (/engineering/) is printed to PDF; these checks guard what a print hides.
const DATA = join(__dirname, "..", "public", "data");
const ENG = JSON.parse(readFileSync(join(DATA, "engineering.json"), "utf8"));
const DASH = JSON.parse(readFileSync(join(DATA, "dashboard.json"), "utf8"));

test.describe("/engineering/", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/engineering/");
  });

  test("has four A4 sheets, each carrying the snapshot", async ({ page }) => {
    await expect(page.locator("section.sheet")).toHaveCount(4);
    for (const folio of await page.locator("footer.folio").all()) await expect(folio).toContainText(ENG.meta.snapshot);
  });

  test("no sheet's content runs past its page", async ({ page }) => {
    const over = await page.$$eval(".sheet-body", (bodies) =>
      bodies.map((b, i) => ({ page: i + 1, over: b.scrollHeight - b.clientHeight })).filter((s) => s.over > 1));
    expect(over).toEqual([]);
  });

  test("no table cell is cut off or runs into the next", async ({ page }) => {
    const bad = await page.$$eval(".eng td, .eng th", (cells) =>
      cells.filter((c) => c.scrollWidth > c.clientWidth + 1).map((c) => c.textContent));
    expect(bad).toEqual([]);
    const wide = await page.$$eval(".eng table", (tables) => tables.map((t) =>
      t.getBoundingClientRect().right - t.closest(".sheet-body")!.getBoundingClientRect().right).filter((x) => x > 1));
    expect(wide).toEqual([]);
  });

  test("site and note styles do not reshape diagram boxes or bars", async ({ page }) => {
    // A legend-key class once turned highlighted diagram boxes into small circles: every rect
    // must be drawn at the width and height the code computed.
    const bad = await page.$$eval(".eng svg rect", (rects) =>
      (rects as SVGRectElement[]).filter((r) => {
        const svg = r.ownerSVGElement!;
        const box = svg.getBoundingClientRect();
        const sx = box.width / svg.viewBox.baseVal.width, sy = box.height / svg.viewBox.baseVal.height;
        const b = r.getBoundingClientRect();
        return Math.abs(b.width / sx - Number(r.getAttribute("width"))) > 0.5
          || Math.abs(b.height / sy - Number(r.getAttribute("height"))) > 0.5;
      }).length);
    expect(bad).toBe(0);
    const displays = await page.$$eval(".eng table", (ts) => ts.map((t) => getComputedStyle(t).display));
    expect(displays.every((d) => d === "table")).toBe(true);
  });

  test("no label in a diagram runs out of its box or the drawing", async ({ page }) => {
    const bad = await page.$$eval(".eng svg", (svgs) => svgs.flatMap((svg) => {
      const out: string[] = [], edge = svg.getBoundingClientRect();
      for (const t of svg.querySelectorAll("text")) {
        const b = t.getBoundingClientRect();
        const box = t.matches(".nt, .nl") ? t.parentElement!.querySelector("rect.node") : null;
        const inside = box ? box.getBoundingClientRect() : edge;
        if (b.left < inside.left - 0.5 || b.right > inside.right + 0.5) out.push(t.textContent!);
      }
      return out;
    }));
    expect(bad).toEqual([]);
  });

  test("lists every scored run of the dashboard's agent, and one of its mistakes", async ({ page }) => {
    const rows = page.locator("table.scored tbody tr");
    await expect(rows).toHaveCount(DASH.runs.length);
    for (const [i, r] of DASH.runs.entries()) await expect(rows.nth(i)).toContainText(`${r.both} of ${r.answers}`);
    await expect(page.locator(".eng")).toContainText(DASH.mistake.sentence);
  });

  test("quotes the retrieval verdict and the tool count from the export", async ({ page }) => {
    await expect(page.locator(".eng")).toContainText(ENG.retrieval.title);
    await expect(page.locator(".eng")).toContainText(`${ENG.tools.length} read-only tools`);
  });
});
