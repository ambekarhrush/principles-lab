import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

// The page budget lives in plab/config.py (P10); read it rather than repeat it here.
const CONFIG = readFileSync(join(__dirname, "..", "..", "plab", "config.py"), "utf8");
const BUDGET_MS = Number(CONFIG.match(/APP_PAGE_BUDGET_SECONDS[^=]*=\s*([\d.]+)/)![1]) * 1000;
const DATA = (name: string) => JSON.parse(readFileSync(join(__dirname, "..", "public", "data", `${name}.json`), "utf8"));
const META = DATA("overview").meta;

const PAGES = ["/", "/construction/", "/risk/", "/regimes/", "/attribution/", "/quality/", "/ask/", "/evaluation/", "/principles/"];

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

test("the current page is marked in the navigation", async ({ page }) => {
  await page.goto("/risk/");
  await expect(page.locator('nav a[aria-current="page"]')).toHaveText("Risk room");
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

test("asking with no server running says so plainly", async ({ page }) => {
  await page.route("**/ask", (route) => route.abort());
  await page.goto("/ask/");
  await page.fill("#question", "How did All Weather do in 2022?");
  await page.click("button[type=submit]");
  await expect(page.locator("p.err")).toContainText("not reachable");
});

test("the rate-limit reply says when to try again", async ({ page }) => {
  await page.route("**/ask", (route) => route.fulfill({
    status: 429, body: "{}",
    headers: { "Retry-After": "600", "Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "Retry-After" },
  }));
  await page.goto("/ask/");
  await page.fill("#question", "What is the Sharpe ratio?");
  await page.click("button[type=submit]");
  await expect(page.locator("p.err")).toContainText("Try again in about 10 minutes");
});
