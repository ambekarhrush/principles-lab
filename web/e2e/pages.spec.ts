import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

// The page budget lives in plab/config.py (P10); read it rather than repeat it here.
const CONFIG = readFileSync(join(__dirname, "..", "..", "plab", "config.py"), "utf8");
const BUDGET_MS = Number(CONFIG.match(/APP_PAGE_BUDGET_SECONDS[^=]*=\s*([\d.]+)/)![1]) * 1000;
const DATA = (name: string) => JSON.parse(readFileSync(join(__dirname, "..", "public", "data", `${name}.json`), "utf8"));
const META = DATA("overview").meta;

const PAGES = ["/", "/portfolio/", "/brief/", "/construction/", "/risk/", "/regimes/", "/attribution/", "/quality/", "/ask/", "/evaluation/", "/principles/", "/dashboard/"];

for (const path of PAGES) {
  test.describe(path, () => {
    test("loads within the budget, with no console errors", async ({ page }) => {
      const errors: string[] = [];
      page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
      page.on("pageerror", (e) => errors.push(e.message));
      const start = Date.now();
      await page.goto(path, { waitUntil: "load" });
      expect(Date.now() - start).toBeLessThan(BUDGET_MS);
      await expect(page.locator("h1")).toBeVisible();
      expect(errors).toEqual([]);
    });

    test("shows the trust footer with this snapshot and date", async ({ page }) => {
      await page.goto(path);
      const footer = page.locator("footer.trust");
      await expect(footer).toContainText(META.snapshot);
      await expect(footer).toContainText(META.as_of);
      await expect(footer).toContainText("not live returns");
    });

    test("never scrolls sideways", async ({ page }) => {
      await page.goto(path);
      const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
      expect(scroll).toBeLessThanOrEqual(client);
    });

    for (const scheme of ["light", "dark"] as const) {
      test(`passes an axe check in ${scheme} mode`, async ({ page }) => {
        await page.emulateMedia({ colorScheme: scheme });
        await page.goto(path);
        const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
        expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`)).toEqual([]);
      });
    }
  });
}

test("the navigation marks the section, and the portfolio row marks the page", async ({ page }) => {
  await page.goto("/risk/");
  await expect(page.getByRole("navigation", { name: "Sections" }).locator('a[aria-current="page"]')).toHaveText("Portfolio");
  await expect(page.getByRole("navigation", { name: "Portfolio pages" }).locator('a[aria-current="page"]')).toHaveText("Risk");
  await page.goto("/ask/");
  await expect(page.getByRole("navigation", { name: "Sections" }).locator('a[aria-current="page"]')).toHaveText("Research agent");
  await expect(page.getByRole("navigation", { name: "Portfolio pages" })).toHaveCount(0);
});

test("the home page replays the configured answer as the run recorded it", async ({ page }) => {
  const r = DATA("home").replay;
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const card = page.locator("figure.replay");
  await expect(card).toContainText(r.question);
  for (const c of r.calls) await expect(card.locator(".calls")).toContainText(c.tool);
  for (const x of r.first_issues) await expect(card.locator(".issues mark", { hasText: x.number })).toBeVisible();
  await expect(card.locator(".ok")).toContainText(`${r.numbers_traced} numbers traced`);
  await card.getByRole("button", { name: /Replay/ }).click();
  await expect(card.locator(".final")).toBeVisible();
});

test("the home page figures are the evaluation's own", async ({ page }) => {
  const ev = DATA("evaluation");
  await page.goto("/");
  const figs = page.locator("dl.figures");
  await expect(figs).toContainText(`${ev.headline.facts.passed} of ${ev.headline.facts.answers}`);
  await expect(figs).toContainText(`${ev.headline.facts.first} → ${ev.headline.facts.final}`);
  await expect(page.locator(".runs [role=row]")).toHaveCount(ev.history.length + 1);
});

test("choosing a year redraws the attribution waterfall and its title", async ({ page }) => {
  await page.goto("/attribution/");
  await page.selectOption("#year", "2008");
  await expect(page.locator("h3[aria-live]")).toHaveText(DATA("attribution").years["2008"].title);
});

test("a citation opens the tool call behind it", async ({ page }) => {
  await page.goto("/ask/");
  const chip = page.locator("button.chip").first();
  await chip.click();
  await expect(chip).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator(".src")).toContainText("get_");
});

test("the static site has no live question box and says how to ask one", async ({ page }) => {
  await page.goto("/ask/");
  await expect(page.locator("#question")).toHaveCount(0);
  await expect(page.locator("main")).toContainText("This site is static");
});

test("every stored answer can be reached, failures included", async ({ page }) => {
  const ask = DATA("ask");
  await page.goto("/ask/");
  const topics = page.getByRole("group", { name: "Topics" }).getByRole("button");
  let seen = 0;
  for (let i = 0; i < (await topics.count()); i++) {
    await topics.nth(i).click();
    seen += await page.locator(".pick.qs button").count();
  }
  expect(seen).toBe(ask.question_count);
  expect(await page.locator(".pick.reps button").count()).toBe(ask.repeats);
  // A failed repeat is one click away and says so.
  type Q = { id: string; category: string; answers: { passed: boolean; repeat: number }[] };
  const qs = ask.questions as Q[];
  const failed = qs.find((q) => q.answers.some((a) => !a.passed));
  expect(failed).toBeTruthy();
  const cats = [...new Set(qs.map((q) => q.category))];
  await topics.nth(cats.indexOf(failed!.category)).click();
  const inCat = qs.filter((q) => q.category === failed!.category);
  await page.locator(".pick.qs button").nth(inCat.indexOf(failed!)).click();
  const rep = failed!.answers.findIndex((a) => !a.passed);
  await page.locator(".pick.reps button").nth(rep).click();
  await expect(page.locator(".pick.reps button").nth(rep)).toContainText("failed");
  await expect(page.locator(".chat .badges")).toContainText("Failed its evaluation checks");
  await expect(page.locator("main")).toContainText(`${ask.passed} of the ${ask.total} answers passed`);
});

test("the dashboard page lists every scored run, a real mistake, and no control that looks live", async ({ page }) => {
  const d = DATA("dashboard");
  await page.goto("/dashboard/");
  const rows = page.getByRole("region", { name: "Every scored run of the agent" }).locator("tbody tr");
  await expect(rows).toHaveCount(d.runs.length);
  for (const [i, r] of d.runs.entries()) await expect(rows.nth(i)).toContainText(`${r.both} of ${r.answers}`);
  for (const [i, r] of d.runs.entries()) await expect(rows.nth(i)).toContainText(r.before);
  // On a desktop the last columns hold the headline figures, so none may be cut off.
  if ((page.viewportSize()?.width ?? 0) >= 1000) {
    const table = page.getByRole("region", { name: "Every scored run of the agent" });
    expect(await table.evaluate((t) => t.scrollWidth - t.clientWidth)).toBeLessThanOrEqual(0);
  }
  await expect(page.locator(".mistake")).toContainText(d.mistake.sentence);
  await expect(page.locator("main")).toContainText("not on this site");
  await expect(page.locator("main button, main input, main textarea")).toHaveCount(0);
  const shot = page.locator(".shot img");
  expect(await shot.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth > 0)).toBe(true);
});
