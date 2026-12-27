// The dashboard in a browser, against test data: no Python server is needed (see live.fixture.ts).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { BECAUSE, EDIT_NEWS_STREAM, EDIT_STREAM, OPENED, OPENED_NEWS, REASON, REFUSED_STREAM } from "./live.fixture";

const isApi = (url: URL) => url.port !== "3100" && url.pathname.startsWith("/live");

/** Answer for the server. `sent` collects what the page posted. */
async function serve(page: Page, withNews = false) {
  const sent: unknown[] = [];
  await page.route(isApi, async (route) => {
    const headers = { "Access-Control-Allow-Origin": "*" };
    if (route.request().method() === "GET") return route.fulfill({ json: withNews ? OPENED_NEWS : OPENED, headers });
    const body = route.request().postDataJSON();
    sent.push(body);
    return route.fulfill({ contentType: "application/x-ndjson", headers, body: body.weight > 0.5 ? REFUSED_STREAM : withNews ? EDIT_NEWS_STREAM : EDIT_STREAM });
  });
  await page.goto("/live/");
  await expect(page.getByRole("heading", { name: "Holdings" })).toBeVisible();
  return sent;
}

const row = (page: Page, name: string) => page.getByRole("row").filter({ has: page.getByRole("button", { name, exact: true }) });
const mechanism = (page: Page) => page.getByRole("region", { name: "Mechanism" });
const axe = async (page: Page) => (await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze()).violations.map((v) => v.id);

async function setWeight(page: Page, name: string, weight: string) {
  await page.getByRole("button", { name, exact: true }).click();
  await page.keyboard.press("e");
  await page.keyboard.type(weight);
  await page.keyboard.press("Enter");
}

test("loads the portfolio and the run that opened it, without the site's frame", async ({ page }) => {
  await serve(page);
  await expect(page.locator(".figures")).toContainText("$1,000");
  await expect(page.locator(".figures")).toContainText("since the close of 1999-12-31");
  await expect(page.locator(".holdings tbody tr")).toHaveCount(4);
  await expect(row(page, "Test put")).toContainText("invented");
  await expect(mechanism(page)).toContainText("Open the test portfolio");
  await expect(mechanism(page)).toContainText("AI calls:0");
  await expect(page.getByText("It represents no real investor")).toBeVisible();
  await expect(page.locator("footer.trust, header.top")).toHaveCount(0);
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll).toBeLessThanOrEqual(client);
});

test("applies an edit from the keyboard, and marks the row and the cash", async ({ page }) => {
  const sent = await serve(page);
  await setWeight(page, "Test alpha", "40");
  await expect(row(page, "Test alpha")).toContainText("40.00%");
  await expect(row(page, "Test alpha")).toContainText("was 50.00%");
  await expect(row(page, "Test cash")).toContainText("was 20.00%");
  await expect(page.getByRole("textbox", { name: /New weight/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Test alpha", exact: true })).toBeFocused();
  await expect(mechanism(page)).toContainText("Test alpha is now 40.00%");
  expect(sent).toEqual([{ holding: "alpha", weight: 0.4 }]);
});

test("explains a refused edit beside the row and in the mechanism, and changes nothing", async ({ page }) => {
  await serve(page);
  await setWeight(page, "Test alpha", "90");
  await expect(page.locator("tr.refused")).toContainText(REASON);
  await expect(mechanism(page)).toContainText(REASON);
  await expect(mechanism(page)).toContainText("Refused");
  await expect(page.getByRole("textbox", { name: /New weight of Test alpha/ })).toHaveAttribute("aria-invalid", "true");
  await page.keyboard.press("Escape");
  await expect(page.locator("tr.refused")).toHaveCount(0);
  await expect(row(page, "Test alpha")).toContainText("50.00%");
});

test("does not send a weight that is not a number, or edit the cash", async ({ page }) => {
  const sent = await serve(page);
  await setWeight(page, "Test alpha", "lots");
  await expect(page.getByText("Type a number, such as 8.5")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Test cash", exact: true }).click();
  await page.keyboard.press("e");
  await expect(page.getByRole("textbox", { name: /New weight/ })).toHaveCount(0);
  expect(sent).toEqual([]);
});

test("opens a step to show what it found and checked", async ({ page }) => {
  await serve(page);
  await expect(mechanism(page)).toContainText("Test weights add up"); // the last step is open at first
  const load = page.getByRole("button", { name: /Load test data/ });
  await load.click();
  await expect(load).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#step-record")).toContainText("Test finding");
});

test("the table keeps to six plain columns; the card says how good the estimate is", async ({ page }) => {
  await serve(page);
  await expect(page.getByRole("columnheader")).toHaveText(
    ["Holding", "Class", "Weight", "Value", "Day change", "How it is valued", "Input and source", "Type", "Figure"]);
  await expect(page.locator(".trust")).toHaveText(/^(Market price|Good estimate|Rough estimate)\. /);
  await page.getByRole("button", { name: "Test put", exact: true }).click();
  await expect(page.locator(".exposure")).toContainText("−$500"); // a contract's exposure is in its card
});

test("sorts, filters by class, and moves the selection with the arrow keys", async ({ page }) => {
  await serve(page);
  await page.getByRole("button", { name: "Weight", exact: true }).click();
  await expect(page.getByRole("columnheader", { name: "Weight" })).toHaveAttribute("aria-sort", "descending");
  await expect(page.locator(".holdings tbody tr").last()).toContainText("Test put");
  await page.getByRole("button", { name: /^Test shares/ }).click();
  await expect(page.locator(".holdings tbody tr")).toHaveCount(2);
  await page.getByRole("button", { name: "Test alpha", exact: true }).click();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("complementary").getByRole("heading", { name: "Test beta" })).toBeVisible();
});

test("says so when the server is down, with the command to run", async ({ page }) => {
  await page.route(isApi, (route) => route.abort());
  await page.goto("/live/");
  await expect(page.getByRole("heading", { name: "The dashboard's server is not running" })).toBeVisible();
  await expect(page.getByText("make dashboard")).toBeVisible();
  await expect(page.locator("table")).toHaveCount(0); // never sample figures
  expect(await axe(page)).toEqual([]);
});

test("passes on the server's own words when it cannot open the portfolio", async ({ page }) => {
  await page.route(isApi, (route) => route.fulfill({
    status: 503, json: { detail: "Test reason: no saved data" }, headers: { "Access-Control-Allow-Origin": "*" },
  }));
  await page.goto("/live/");
  await expect(page.getByText("Test reason: no saved data")).toBeVisible();
});

test("passes an axe check, also with an edit refused", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the dashboard is made for a laptop or a projector");
  await serve(page);
  expect(await axe(page)).toEqual([]);
  await setWeight(page, "Test alpha", "90");
  await expect(page.locator("tr.refused")).toBeVisible();
  expect(await axe(page)).toEqual([]);
});

// --- the ranked news ----------------------------------------------------------------------------

const newsPanel = (page: Page) => page.getByRole("region", { name: "News", exact: true });
const stories = (page: Page) => newsPanel(page).getByRole("listitem");
const why = (page: Page) => page.getByRole("region", { name: /^Why this is number/ });
const hits = (page: Page) => page.locator(".holdings tr[data-hit] .name");

test("shows the news in the server's order, marked as invented at the top and on every row", async ({ page }) => {
  await serve(page, true);
  await expect(stories(page).getByRole("button")).toHaveText([/headline one/, /headline two/, /headline three/]);
  await expect(newsPanel(page)).toContainText("Invented headlines. Test note");
  for (const story of await stories(page).all()) await expect(story).toContainText("invented");
  await expect(stories(page).first()).toContainText("Test rates rise");
  await expect(stories(page).first()).toContainText("−$400k");
  await expect(stories(page).first()).toContainText("−40.00%");
  await expect(newsPanel(page).locator(".moved")).toHaveCount(0); // nothing to compare with yet
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(scroll).toBeLessThanOrEqual(client);
});

test("shows both sides of a hedged headline, and its text only ever as text", async ({ page }) => {
  await serve(page, true);
  await expect(stories(page).nth(1)).toContainText("Losses −$310k, gains +$95k");
  await expect(stories(page).nth(1)).toContainText("−$215k");
  // Nothing in a row is cut off at the edge of the narrow column.
  expect(await page.locator(".stories").evaluate((list) => list.scrollWidth <= list.clientWidth)).toBe(true);
  await expect(stories(page).first()).not.toContainText("Losses"); // nothing offsets it
  await expect(stories(page).nth(1)).toContainText("<img src=x");
  await expect(page.locator("img")).toHaveCount(0);
});

for (const reducedMotion of ["no-preference", "reduce"] as const) {
  test(`an edit re-orders the news and says why (motion: ${reducedMotion})`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion });
    await serve(page, true);
    // The edit starts with the holding's card open over the news; applying it uncovers the news.
    await setWeight(page, "Test alpha", "40");
    await expect(stories(page).getByRole("button")).toHaveText([/headline two/, /headline one/, /headline three/]);
    if (reducedMotion === "reduce") expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    await expect(stories(page).nth(0).locator(".moved")).toHaveText("▲1, up 1 place, was number 2");
    await expect(stories(page).nth(1).locator(".moved")).toHaveText("▼1, down 1 place, was number 1");
    // The page joins the minus sign to its amount with an invisible character.
    await expect(stories(page).nth(1).locator(".because")).toHaveText("Effect on " + BECAUSE.replaceAll("−$", "−\u2060$"));
    await expect(stories(page).nth(2).locator(".moved, .because")).toHaveCount(0);
  });
}

test("adding a holding leaves the re-ordered news in view, even if a card was open", async ({ page }) => {
  await serve(page, true);
  await page.getByRole("button", { name: "Test beta", exact: true }).click();
  await page.getByLabel("Holding to add").selectOption("extra");
  await page.getByLabel("Its weight, in percent").fill("2");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(stories(page).getByRole("button")).toHaveText([/headline two/, /headline one/, /headline three/]);
});

test("a headline opens why it has its rank and marks its holdings; Esc goes back", async ({ page }) => {
  await serve(page, true);
  const second = stories(page).nth(1).getByRole("button");
  await second.focus();
  await page.keyboard.press("Enter");
  await expect(why(page).getByRole("heading", { level: 2 })).toHaveText("Why this is number 2");
  await expect(page.getByRole("button", { name: "All news" })).toBeFocused();
  for (const text of ["invented", "“headline two”", "a 1-in-100 day", "+0.16 points", "Direct", "−1.6%", "Measured",
    "−$310,000", "+$95,000", "−$215,000", "21.500%", "× 0.50", "10.750%"]) await expect(why(page)).toContainText(text);
  await expect(hits(page)).toHaveText(["Test beta", "Test put"]);
  await expect(row(page, "Test beta")).toContainText("−$310k");
  await expect(mechanism(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(why(page)).toHaveCount(0);
  await expect(hits(page)).toHaveCount(0);
  await expect(second).toBeFocused();
});

test("a holding's card leads to only the headlines that affect it, and back to all", async ({ page }) => {
  await serve(page, true);
  await page.getByRole("button", { name: "Test beta", exact: true }).click();
  await expect(newsPanel(page)).toHaveCount(0); // covered by the card
  await page.getByRole("button", { name: "See the 1 headline affecting this" }).click();
  await expect(stories(page)).toHaveCount(1);
  await expect(stories(page)).toContainText("−$310k on Test beta");
  const filter = page.getByRole("button", { name: /Only what affects Test beta/ });
  await expect(filter).toBeFocused();
  await filter.click();
  await expect(stories(page)).toHaveCount(3);
});

test("without news from the server there is no news column, only the card", async ({ page }) => {
  await serve(page);
  await expect(page.getByRole("heading", { name: /^News/ })).toHaveCount(0);
  await expect(page.getByRole("complementary").getByRole("heading", { name: "Test alpha" })).toBeVisible();
  await expect(page.getByRole("button", { name: "All news" })).toHaveCount(0);
});

test("passes an axe check with the news, and with an explanation open", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the dashboard is made for a laptop or a projector");
  await serve(page, true);
  expect(await axe(page)).toEqual([]);
  await stories(page).first().getByRole("button").click();
  await page.getByText("How strong the measured links are").click();
  await expect(why(page)).toContainText("t = −3.1");
  expect(await axe(page)).toEqual([]);
});
