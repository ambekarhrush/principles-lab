import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

// The project summary (/summary/) is printed to PDF; these checks guard what a print hides.
const load = (name: string) => JSON.parse(readFileSync(join(__dirname, "..", "public", "data", `${name}.json`), "utf8"));
const [S, D, ENG, EV, HOME] = ["summary", "dashboard", "engineering", "evaluation", "home"].map(load);

test.describe("/summary/", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/summary/");
  });

  test("has four A4 sheets and none runs past its page", async ({ page }) => {
    await expect(page.locator("section.sheet")).toHaveCount(4);
    const over = await page.$$eval(".sheet-body", (bodies) =>
      bodies.map((b, i) => ({ page: i + 1, over: b.scrollHeight - b.clientHeight })).filter((s) => s.over > 1));
    expect(over).toEqual([]);
  });

  test("no label in a diagram runs out of its box or the drawing", async ({ page }) => {
    const bad = await page.$$eval(".sum svg", (svgs) => svgs.flatMap((svg) => {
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

  test("shows each skill with its exported result", async ({ page }) => {
    const got = await page.locator(".skill .got b").allTextContents();
    const last = D.runs[D.runs.length - 1], t = ENG.tokens, f = HOME.headline.facts;
    expect(got).toEqual([
      `${f.passed} of ${f.answers}`, `${S.news.seconds} s`, `${f.first} → ${f.final}`, `${S.agent_runs}`,
      `${Math.round(ENG.retrieval.methods.fused.recall * ENG.retrieval.count)} of ${ENG.retrieval.count}`,
      `${Math.round((1 - t.cost / t.cost_uncached) * 100)}% less`,
      expect.stringMatching(/^\d+ of \d+$/), `$${last.median_cost.toFixed(4)}`, `${last.median_seconds.toFixed(1)} s`,
    ]);
  });

  test("charts every scored run and states the limits", async ({ page }) => {
    const sheet = page.locator(".sheet").nth(3);
    for (const r of EV.history) await expect(sheet).toContainText(`${(r.pass_rate * 100).toFixed(1)}%`);
    await expect(sheet.locator(".whisker")).toHaveCount(D.runs.length);
    await expect(sheet.locator(".limits-line")).toContainText(`${Math.round(D.reader.kept.value * 100)}% of those that could move a market`);
    await expect(sheet.locator(".limits-line")).toContainText(`the estimate is ${Math.round(D.reader.kept_important.value * 100)}%`);
  });
});
