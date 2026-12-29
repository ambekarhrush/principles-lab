// The dashboard in a browser, against test data: no Python server is needed (see live.fixture.ts).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import {
  ANSWER_TEXT, ASKED, BECAUSE, EDIT_NEWS_STREAM, EDIT_STREAM, HOSTILE, keeper, LIMIT, LIVE_NEWS_STREAM, NEWS_REASON, OLD_NEWS_STREAM, OPENED, OPENED_NEWS, REASON,
  REFUSED_NEWS_STREAM, REFUSED_STREAM, RULES, TOOL_ERROR, withRecording,
} from "./live.fixture";

const isApi = (url: URL) => url.port !== "3100" && url.pathname.startsWith("/live");

/** Answer for the server. `sent` collects what the page posted. */
async function serve(page: Page, withNews = false, on: "ask" | "news" = "ask") {
  const sent: unknown[] = [];
  await page.route(isApi, async (route) => {
    const headers = { "Access-Control-Allow-Origin": "*" };
    if (route.request().method() === "GET") return route.fulfill({ json: withNews ? OPENED_NEWS : OPENED, headers });
    const body = route.request().postDataJSON();
    sent.push(body);
    return route.fulfill({ contentType: "application/x-ndjson", headers, body: body.weight > 0.5 ? REFUSED_STREAM : withNews ? EDIT_NEWS_STREAM : EDIT_STREAM });
  });
  await page.goto(on === "news" ? "/live/#news" : "/live/");
  await expect(page.getByRole("heading", { name: "Holdings" })).toBeVisible();
  return sent;
}

const row = (page: Page, name: string) => page.getByRole("row").filter({ has: page.getByRole("button", { name, exact: true }) });
/** The strip at the foot of the page, one of its stages, and the whole record behind it. */
const mechanism = (page: Page) => page.getByRole("region", { name: "Mechanism" });
const stage = (page: Page, name: string, at = 0) => mechanism(page).locator(".stage").filter({ has: page.locator("b", { hasText: new RegExp(`^${name}$`) }) }).nth(at);
const whole = (page: Page) => page.getByRole("dialog", { name: "What the system did, step by step" });
async function openRecord(page: Page) {
  await mechanism(page).getByRole("button", { name: "Full record" }).click();
  await expect(whole(page)).toBeVisible();
}
const goTo = (page: Page, name: "Ask the portfolio" | "News ranker") => page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name }).click();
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
  await goTo(page, "News ranker");
  await openRecord(page);
  await expect(whole(page)).toContainText("Open the test portfolio");
  await expect(whole(page)).toContainText("AI calls:0");
  await page.keyboard.press("Escape");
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
  await goTo(page, "News ranker");
  await expect(stage(page, "Weight change")).toContainText("Test alpha to 40.00%");
  await openRecord(page);
  await expect(whole(page)).toContainText("Test alpha is now 40.00%");
  expect(sent).toEqual([{ holding: "alpha", weight: 0.4 }]);
});

test("explains a refused edit under the row and in the mechanism, and changes nothing", async ({ page }) => {
  await serve(page);
  await setWeight(page, "Test alpha", "90");
  await expect(page.locator("tr.refused")).toContainText(REASON);
  await expect(page.getByRole("textbox", { name: /New weight of Test alpha/ })).toHaveAttribute("aria-invalid", "true");
  await page.keyboard.press("Escape");
  await expect(page.locator("tr.refused")).toHaveCount(0);
  await expect(row(page, "Test alpha")).toContainText("50.00%");
  await expect(page.getByRole("button", { name: /^Undo/ })).toHaveAttribute("aria-disabled", "true"); // nothing to take back
  await goTo(page, "News ranker");
  await expect(stage(page, "Guardrail", 1)).toContainText("refused");
  await expect(stage(page, "Rank")).toContainText("not reached");
  await stage(page, "Guardrail", 1).click();
  await expect(whole(page)).toContainText(REASON);
  await expect(whole(page)).toContainText("Refused");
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
  await goTo(page, "News ranker");
  await openRecord(page);
  await expect(whole(page)).toContainText("Test weights add up"); // the last step is open at first
  const load = page.getByRole("button", { name: /Load saved market data/ });
  await load.click();
  await expect(load).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#step-record")).toContainText("Test finding");
});

test("the table keeps to a few plain columns; the card says how good the estimate is", async ({ page }, info) => {
  await serve(page);
  await expect(page.locator(".holdings thead th:visible")).toHaveText(info.project.name === "phone" ? ["Holding", "Day change", "Weight"] : ["Holding", "Value", "Day change", "Weight"]);
  await page.getByRole("button", { name: "Test put", exact: true }).click();
  await expect(page.locator(".trust")).toHaveText(/^(Market price|Good estimate|Rough estimate)\. /);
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
const titles = (page: Page) => stories(page).locator("h3");
const working = (page: Page, at: number) => stories(page).nth(at).getByRole("button", { name: /was worked out/ });
const why = (page: Page) => page.getByRole("region", { name: /^Why this is number/ });
const hits = (page: Page) => page.locator(".holdings tr[data-hit] .name");

test("shows the news in the server's order, marked as invented at the top and on every row", async ({ page }) => {
  await serve(page, true, "news");
  await expect(titles(page)).toHaveText([/headline one/, /headline two/, /headline three/]);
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
  await serve(page, true, "news");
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
    await serve(page, true, "news");
    // The edit starts with the holding's card open over the news; applying it uncovers the news.
    await setWeight(page, "Test alpha", "40");
    await expect(titles(page)).toHaveText([/headline two/, /headline one/, /headline three/]);
    if (reducedMotion === "reduce") expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    await expect(stories(page).nth(0).locator(".moved")).toHaveText("▲1, up 1 place, was number 2");
    await expect(stories(page).nth(1).locator(".moved")).toHaveText("▼1, down 1 place, was number 1");
    // The page joins the minus sign to its amount with an invisible character.
    await expect(stories(page).nth(1).locator(".because")).toHaveText("Effect on " + BECAUSE.replaceAll("−$", "−\u2060$"));
    await expect(stories(page).nth(2).locator(".moved, .because")).toHaveCount(0);
  });
}

test("adding a holding leaves the re-ordered news in view, even if a card was open", async ({ page }) => {
  await serve(page, true, "news");
  await page.getByRole("button", { name: "Test beta", exact: true }).click();
  await page.getByLabel("Holding to add").selectOption("extra");
  await page.getByLabel("Its weight, in percent").fill("2");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(titles(page)).toHaveText([/headline two/, /headline one/, /headline three/]);
});

test("a headline's effect opens why it has its rank and marks its holdings; Esc goes back", async ({ page }) => {
  await serve(page, true, "news");
  const second = working(page, 1);
  await second.focus();
  await page.keyboard.press("Enter");
  await expect(why(page).getByRole("heading", { level: 2 })).toHaveText("Why this is number 2");
  await expect(page.getByRole("button", { name: "All news" })).toBeFocused();
  for (const text of ["invented", "a 1-in-100 day", "+0.16 points", "Direct", "−1.6%", "Measured",
    "−$310,000", "+$95,000", "−$215,000", "21.500%", "× 0.50", "10.750%"]) await expect(why(page)).toContainText(text);
  await expect(why(page).locator("blockquote mark")).toHaveText("headline two"); // the quote, inside its headline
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
  await page.getByRole("button", { name: "Test beta", exact: true }).click(); // from the other page
  await expect(agent(page)).toHaveCount(0); // covered by the card
  await page.getByRole("button", { name: "See the 1 headline affecting this" }).click();
  await expect(stories(page)).toHaveCount(1);
  await expect(stories(page)).toContainText("−$310k on Test beta");
  const filter = page.getByRole("button", { name: /Only what affects Test beta/ });
  await expect(filter).toBeFocused();
  await filter.click();
  await expect(stories(page)).toHaveCount(3);
});

test("without news from the server the news page says so, and the rest works", async ({ page }) => {
  await serve(page, false, "news");
  await expect(page.getByRole("heading", { name: /^News/ })).toHaveCount(0);
  await expect(page.getByText("The server has no headlines to rank.")).toBeVisible();
  await page.getByRole("button", { name: "Test alpha", exact: true }).click();
  await expect(page.getByRole("complementary").getByRole("heading", { name: "Test alpha" })).toBeVisible();
  await page.getByRole("button", { name: "All news" }).click();
  await expect(page.getByRole("complementary")).toHaveCount(0);
});

test("passes an axe check with the news, and with an explanation open", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the dashboard is made for a laptop or a projector");
  await serve(page, true, "news");
  expect(await axe(page)).toEqual([]);
  await working(page, 0).click();
  await page.getByText("How strong the measured links are").click();
  await expect(why(page)).toContainText("t = −3.1");
  expect(await axe(page)).toEqual([]);
});

// --- real headlines, and the requests to the model -----------------------------------------------

/** The page with invented news, then `stream` in answer to "Refresh news" once `answer` is called. */
async function serveNews(page: Page, stream: string) {
  let answer = () => {};
  const asked = new Promise<void>((done) => { answer = done; });
  const posted: string[] = [];
  await serve(page, true, "news");
  await page.route((url) => isApi(url) && url.pathname !== "/live", async (route) => {
    posted.push(new URL(route.request().url()).pathname);
    await asked;
    await route.fulfill({ contentType: "application/x-ndjson", headers: { "Access-Control-Allow-Origin": "*" }, body: stream });
  });
  return { answer, posted };
}
async function refreshNews(page: Page, stream = LIVE_NEWS_STREAM) {
  const { answer } = await serveNews(page, stream);
  answer();
  await page.getByRole("button", { name: "Refresh news" }).click();
}
const requests = (page: Page) => page.getByRole("dialog", { name: "What the model was sent, and what came back" });
const noSideways = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

test("refreshing the news shows it is running, blocks other actions, then lists real headlines", async ({ page }) => {
  const { answer, posted } = await serveNews(page, LIVE_NEWS_STREAM);
  await page.getByRole("button", { name: "Refresh news" }).click();
  const reading = page.getByRole("button", { name: "Reading news" });
  await expect(reading).toHaveAttribute("aria-disabled", "true");
  await expect(reading).toBeFocused();
  // Forced, because Playwright itself waits for a blocked button.
  await page.getByRole("button", { name: "Refresh prices" }).click({ force: true });
  await reading.click({ force: true });
  answer();
  await expect(titles(page)).toHaveText([/headline five/, /onerror/, /headline six/]);
  expect(posted).toEqual(["/live/news"]);

  const first = stories(page).first();
  for (const text of ["wire.example", "seen 2h ago", "+5 sources"]) await expect(first).toContainText(text);
  await expect(stories(page).nth(1)).not.toContainText("+");
  await expect(newsPanel(page).locator(".tag.fake, .label, .moved")).toHaveCount(0);
  await expect(newsPanel(page)).toContainText("212 stories read, 64 could move a market, 3 shown, 2 set aside.");
  await expect(newsPanel(page).locator(".origins").getByRole("link")).toHaveAttribute("href", "https://credit.example/");
  await expect(stage(page, "LLM readers")).toContainText("8 requests");
  await expect(stage(page, "Guardrail")).toContainText("7 of 8 replies accepted");
});

test("a refused news refresh gives the reason and keeps the headlines", async ({ page }) => {
  await refreshNews(page, REFUSED_NEWS_STREAM);
  await expect(page.locator(".notice.bad")).toContainText(`Nothing was changed. ${NEWS_REASON}`);
  await openRecord(page);
  await expect(whole(page)).toContainText("Refused");
  await page.keyboard.press("Escape");
  await expect(stories(page).first()).toContainText("headline one");
  await expect(page.getByRole("button", { name: "Refresh news" })).toHaveAttribute("aria-disabled", "false");
});

test("a real headline links to its article, in a new tab, and names its reader", async ({ page }) => {
  await refreshNews(page);
  const title = titles(page).first().getByRole("link", { name: /headline five/ });
  await expect(title).toHaveAttribute("href", "https://www.wire.example/five");
  await expect(title).toHaveAttribute("target", "_blank");
  await expect(title).toHaveAttribute("rel", "noopener noreferrer nofollow");
  await working(page, 0).click();
  await expect(why(page)).toContainText("first seen by GDELT 2 hours ago, +5 sources");
  await expect(why(page)).toContainText("Read by test-model");
  await expect(why(page).locator("mark")).toHaveText("headline five");
  const link = why(page).getByRole("link", { name: /Article on wire\.example/ });
  await expect(link).toHaveAttribute("href", "https://www.wire.example/five");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer nofollow");
});

test("a hostile title stays text and a script link is left out", async ({ page }) => {
  const dialogs: string[] = [];
  page.on("dialog", (d) => { dialogs.push(d.message()); void d.dismiss(); });
  await refreshNews(page);
  await expect(titles(page).nth(1)).toHaveText(HOSTILE);
  await expect(titles(page).nth(1).getByRole("link")).toHaveCount(0);
  await working(page, 1).click();
  await expect(why(page).locator(".told")).toHaveText(HOSTILE);
  await expect(why(page)).toContainText("Its link is not an ordinary web address");
  await expect(why(page).getByRole("link")).toHaveCount(0);
  await expect(why(page).locator("blockquote")).toHaveText("“not in it”"); // not in the headline, so shown on its own
  await openRecord(page);
  await whole(page).getByRole("button", { name: /onerror/ }).click();
  await expect(requests(page).getByRole("heading", { level: 3 })).toHaveText(HOSTILE);
  await expect(page.locator("img, a[href^='javascript']")).toHaveCount(0);
  expect(dialogs).toEqual([]);
});

test("shows each request to the model in full, by keyboard, and Esc gives the focus back", async ({ page }) => {
  await refreshNews(page);
  await working(page, 0).click(); // a card is open behind the record
  await openRecord(page);
  const panel = page.locator("#step-record"); // the reading is open without a click
  await expect(panel).toContainText("sent the rules and one headline at a time, never the portfolio");
  await expect(panel).toContainText("8 requests, 7 accepted, 11,864 tokens, $0.0015");
  await expect(whole(page)).toContainText("AI calls:8");
  const opener = panel.getByRole("button", { name: /headline five/ });
  await opener.focus();
  await page.keyboard.press("Enter");
  const box = requests(page);
  await expect(box.getByRole("button", { name: /headline five/ })).toBeFocused();
  await expect(box.locator("pre")).toHaveText(['{"headline":"Test headline five"}', /"severity": 2,\n {2}"drivers": \[\n/]);
  await expect(box).toContainText("✓ AcceptedEvery field has an allowed value");

  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await expect(box.getByRole("button", { name: /^Not accepted: Test headline six/ })).toBeFocused();
  await expect(box.getByRole("heading", { level: 3 })).toHaveText("Test headline six");
  await expect(box).toContainText("✕ Not accepted" + "the quote is not in the headline");
  await expect(box.locator("pre").last()).toHaveText("Sorry, <b>no</b> record.");
  await expect(box).toContainText("<$0.0001");

  await page.keyboard.press("ArrowDown");
  await expect(box.locator(".pair")).toContainText("Second try: added to the first request and its answer");

  await page.keyboard.press("Escape");
  await expect(box).toHaveCount(0);
  await expect(opener).toBeFocused();
  await expect(whole(page)).toBeVisible(); // Esc closed one thing, not three
  await page.keyboard.press("Escape");
  await expect(whole(page)).toHaveCount(0);
  await expect(why(page)).toBeVisible();
});

test("lists only what was not accepted, and shows the full instructions", async ({ page }) => {
  await refreshNews(page);
  await stage(page, "LLM readers").click(); // each stage opens the step behind it
  await page.getByRole("button", { name: "See them in full" }).click();
  const box = requests(page);
  await expect(box.getByRole("listitem")).toHaveCount(8);
  await box.getByRole("button", { name: "Not accepted 1" }).click();
  await expect(box.getByRole("listitem")).toHaveCount(1);
  await expect(box.getByRole("heading", { level: 3 })).toHaveText("Test headline six");
  await box.getByRole("button", { name: /^Show all [\d,]+ characters/ }).click();
  expect(await box.getByRole("region", { name: "Instructions" }).textContent()).toBe(RULES);
  await box.getByRole("button", { name: "Close" }).click();
  await expect(box).toHaveCount(0);
});

test("real headlines without the newer fields still work", async ({ page }) => {
  await refreshNews(page, OLD_NEWS_STREAM);
  await expect(stories(page)).toHaveCount(3);
  await expect(newsPanel(page)).toContainText("Real headlines. Test note");
  await expect(newsPanel(page)).not.toContainText("stories read");
  await working(page, 0).click();
  await expect(why(page).getByRole("link")).toHaveCount(0);
  await openRecord(page);
  await expect(whole(page)).toContainText("Rank the headlines");
});

test("real headlines, their explanation and the requests pass an axe check", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the dashboard is made for a laptop or a projector");
  await refreshNews(page);
  await expect(stories(page).first()).toContainText("headline five");
  expect(await axe(page)).toEqual([]);
  await working(page, 0).click();
  await openRecord(page);
  expect(await axe(page)).toEqual([]);
  await page.getByRole("button", { name: "See them in full" }).click();
  await requests(page).getByRole("button", { name: /^Show all/ }).click();
  expect(await axe(page)).toEqual([]);
});

for (const width of [375, 1280, 1440, 1920]) {
  test(`nothing scrolls sideways at ${width}, even with unbroken text`, async ({ page }, info) => {
    test.skip(info.project.name !== "desktop", "sets its own width");
    await page.setViewportSize({ width, height: 900 });
    await refreshNews(page);
    await expect(stories(page).first()).toContainText("headline five");
    await noSideways(page);
    expect(await page.locator(".stories").evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true);
    await working(page, 1).click();
    await noSideways(page);
    await openRecord(page);
    await noSideways(page);
    await whole(page).getByRole("button", { name: /onerror/ }).click();
    await noSideways(page);
    for (const part of [".requests", ".requests .one", ".requests .all ol"]) {
      expect(await page.locator(part).evaluate((e) => e.scrollWidth <= e.clientWidth), part).toBe(true);
    }
  });
}

// --- questions to the agent -----------------------------------------------------------------------

/** Streams the test sends line by line: `page.route` can only answer all at once. */
async function serveAsk(page: Page, slow: string[] = []) {
  await page.addInitScript((slow) => {
    const real = window.fetch, held: Record<string, ReadableStreamDefaultController<Uint8Array>> = {};
    window.fetch = async (input, init) => {
      const path = new URL(String(input), location.href).pathname;
      if (!slow.includes(path)) return real(input, init);
      return new Response(new ReadableStream({ start: (c) => { held[path] = c; } }));
    };
    Object.assign(window, {
      send: (path: string, text: string) => held[path].enqueue(new TextEncoder().encode(text)),
      end: (path: string) => held[path].close(),
    });
  }, slow);
  await serve(page, true);
}
const lines = (all: object[]) => all.map((l) => JSON.stringify(l) + "\n").join("");
const send = (page: Page, path: string, text: string) =>
  page.evaluate(([path, text]) => (window as unknown as { send: (p: string, t: string) => void }).send(path, text), [path, text]);
const end = (page: Page, path: string) => page.evaluate((path) => (window as unknown as { end: (p: string) => void }).end(path), path);

type Kind = keyof typeof ASKED;
/** Answer each question at once, one kind after the other. Returns what the page posted. */
async function answerWith(page: Page, ...kinds: Kind[]) {
  const posted: { question: string; earlier: string[] }[] = [];
  await page.route((url) => isApi(url) && url.pathname === "/live/ask", (route) => {
    const body = route.request().postDataJSON();
    const kind = kinds[Math.min(posted.length, kinds.length - 1)];
    posted.push(body);
    const all = ASKED[kind](body.question).map((l) => l.type === "answer" && l.answer ? { ...l, answer: { ...l.answer, id: `a${posted.length}` } } : l);
    return route.fulfill({ contentType: "application/x-ndjson", headers: { "Access-Control-Allow-Origin": "*" }, body: lines(all) });
  });
  return posted;
}
const agent = (page: Page) => page.getByRole("region", { name: "Ask the portfolio" });
const box = (page: Page) => page.getByRole("textbox", { name: "Your question" });
const entries = (page: Page) => agent(page).locator(".entries > li");
const record = (page: Page) => page.locator("#step-record");
async function askFor(page: Page, question: string) {
  await box(page).fill(question);
  await box(page).press("Enter");
}

test("asks from the keyboard, answers as plain text, and says where each number came from", async ({ page }) => {
  await serve(page, true);
  const posted = await answerWith(page, "verified");
  await box(page).pressSequentially("Line one");
  await box(page).press("Shift+Enter");
  await box(page).pressSequentially("line two");
  expect(posted).toEqual([]);
  await box(page).press("Enter");
  await expect(entries(page).locator(".words")).toContainText("The largest holding is Test alpha, at 50.00%");
  expect(posted).toEqual([{ question: "Line one\nline two", earlier: [] }]);
  await expect(box(page)).toHaveValue("");
  await expect(box(page)).toBeFocused();
  await expect(entries(page).locator(".words")).toContainText("<img src=x onerror=alert(1)> [a link](javascript:alert(1))");
  await expect(agent(page).locator("img, a")).toHaveCount(0);
  await expect(agent(page).getByRole("status")).toContainText("Answer ready. The largest holding is Test alpha");

  const sources = entries(page).locator(".sources");
  await expect(sources.getByRole("listitem")).toHaveCount(0); // closed at first
  await sources.getByText("2 of 2 numbers match their source").click();
  await expect(sources.getByRole("listitem")).toHaveText([/50\.00%\s*Test alpha, weight\s*T1/, /20\.00%\s*Test beta, weight\s*T1/]);
  await expect(agent(page)).not.toContainText(/\bcorrect\b/i);
});

test("shows the steps that are running, in the chat and in the strip, as they arrive", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("Sending the question");
  await expect(stage(page, "LLM")).toContainText("chooses the tools"); // nothing has begun yet
  const all = ASKED.verified("Test question");
  await send(page, "/live/ask", lines(all.slice(0, 3)));
  const doing = entries(page).locator(".doing li");
  await expect(doing).toHaveText([/Hold the screen still/, /Ask the model.*Running/]);
  await expect(stage(page, "Question")).toContainText("Test question");
  await expect(stage(page, "LLM")).toHaveAttribute("data-state", "running");
  await expect(mechanism(page).locator("[data-state='running']")).toHaveCount(1);
  await openRecord(page);
  await expect(record(page)).toContainText("2. Ask the model");
  await send(page, "/live/ask", lines(all.slice(3, 5)));
  await expect(record(page)).toContainText("3. T1 · get_holdings"); // follows the step that is running
  await page.keyboard.press("Escape");
  await expect(doing).toHaveCount(3);
  await expect(stage(page, "Tools")).toHaveAttribute("data-state", "running");
  // Another question can be typed but not sent; a second one would be refused by the server.
  await askFor(page, "Next");
  await expect(entries(page)).toHaveCount(1);
  await expect(box(page)).toHaveValue("Next");
  await send(page, "/live/ask", lines(all.slice(5)));
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(doing).toHaveCount(0);
  for (const [name, did] of [["LLM", "2 calls"], ["Tools", "get_holdings, get_valuation"], ["Guardrail", "2 of 2 match"], ["Self-correction", "not needed"], ["Answer", "verified"]])
    await expect(stage(page, name)).toContainText(did);
  await expect(mechanism(page).locator("[data-state='running']")).toHaveCount(0);
});

test("a citation opens what the tool returned; Esc goes back to the answer", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await askFor(page, "Test question");
  const cite = entries(page).getByRole("button", { name: "T1: see what get_holdings returned" }).first();
  await cite.focus();
  await expect(page.getByRole("tooltip")).toContainText("50.00%: Test alpha, weight"); // before it is opened
  await page.keyboard.press("Enter");
  await expect(record(page)).toBeFocused();
  await expect(record(page)).toContainText("3. T1 · get_holdings");
  await expect(record(page).getByRole("row")).toHaveText([/Name.*Weight.*Value.*Method/, /Test alpha0\.5500Market price/, /Test beta0\.2200Market price/]);
  await expect(record(page)).toContainText("<img src=x onerror=alert(1)>");
  await expect(page.locator("img")).toHaveCount(0);
  await record(page).getByRole("button", { name: "Show as the model received it" }).click();
  await expect(record(page).locator("pre")).toContainText('"weight": 0.5,');
  await page.keyboard.press("Escape");
  await expect(cite).toBeFocused();
  // A tool error did not end the run, so it does not say that it did.
  await openRecord(page);
  await whole(page).getByRole("button", { name: /get_valuation/ }).click();
  await expect(record(page)).toContainText(`Why it failed: ${TOOL_ERROR}`);
});

test("a flagged answer names and marks the number that could not be matched", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "flagged");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".flagged")).toContainText("1 number could not be matched to a source:");
  await expect(entries(page).locator(".flagged")).toContainText("30.00% is not in the source it names");
  await expect(entries(page).locator(".unmatched")).toHaveText("30.00% (not matched to a source)");
  await expect(entries(page)).toContainText("1 of 2 numbers matches its source");
  await expect(stage(page, "Guardrail")).toContainText("1 of 2 match");
  await stage(page, "Guardrail").click();
  await expect(record(page)).toContainText("What was wrong: 1 number was not matched");
});

test("a corrected answer says that its first draft was wrong", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "corrected");
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("The first draft had 1 number that did not match; corrected.");
  await expect(entries(page).locator(".flagged, .unmatched")).toHaveCount(0);
  await expect(stage(page, "Self-correction")).toContainText("1.20 s");
  await stage(page, "Guardrail").click();
  await expect(record(page)).toContainText("Check the correction");
});

test("a declined answer says so, and claims no check", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "declined");
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("Declined: outside what the tools cover.");
  await expect(entries(page)).toContainText("The check found no numbers in this answer.");
});

test("an edit marks the answer out of date and offers to ask again, and about the change", async ({ page }) => {
  await serve(page, true);
  const posted = await answerWith(page, "verified");
  await expect(agent(page).getByRole("list", { name: "Questions to try" }).getByRole("button")).toHaveCount(4);
  await agent(page).getByRole("button", { name: "What are the three largest holdings?" }).click();
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(box(page)).toBeFocused();
  await expect(agent(page).getByText("Out of date.")).toHaveCount(0);
  await setWeight(page, "Test alpha", "40");
  await expect(entries(page)).toContainText("Out of date. This is about an earlier portfolio.");
  await agent(page).getByRole("button", { name: "What did my last change do?" }).click();
  await expect(entries(page)).toHaveCount(2);
  await entries(page).first().getByRole("button", { name: "Ask again" }).click();
  await expect(entries(page)).toHaveCount(3);
  expect(posted.map((p) => p.earlier)).toEqual([[], ["a1"], ["a1", "a2"]]);

  await entries(page).nth(1).getByRole("button", { name: "How this was answered" }).click(); // an older answer's own run
  await expect(whole(page)).toContainText("Ask: What did my last change do?");
  await page.keyboard.press("Escape");

  await agent(page).getByRole("button", { name: "Clear" }).click();
  await expect(entries(page)).toHaveCount(0);
  await expect(box(page)).toBeFocused();
});

test("a question can be asked and answered while an edit is running", async ({ page }) => {
  await serveAsk(page, ["/live/weight"]);
  await answerWith(page, "verified");
  await page.getByRole("button", { name: /change the weight of Test alpha/ }).click(); // no card over the chat
  await page.keyboard.type("40");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Refresh prices" })).toHaveAttribute("aria-disabled", "true");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await send(page, "/live/weight", EDIT_NEWS_STREAM);
  await expect(row(page, "Test alpha")).toContainText("40.00%");
  await expect(entries(page)).toContainText("Out of date.");
});

test("an edit can be made while a question is being answered; each page shows its own run", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  const all = ASKED.verified("Test question");
  await send(page, "/live/ask", lines(all.slice(0, 3)));
  await expect(stage(page, "Question")).toContainText("Test question");
  await setWeight(page, "Test alpha", "40");
  await expect(row(page, "Test alpha")).toContainText("40.00%");
  await expect(stage(page, "Question")).toContainText("Test question");
  await goTo(page, "News ranker");
  await expect(stage(page, "Weight change")).toContainText("Test alpha to 40.00%");
  await send(page, "/live/ask", lines(all.slice(3)));
  await goTo(page, "Ask the portfolio");
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(entries(page)).toContainText("Out of date.");
});

test("says why there is no answer, and tries again in its place", async ({ page }) => {
  await serve(page, true);
  let status = 409;
  await page.route((url) => isApi(url) && url.pathname === "/live/ask", (route) => status
    ? route.fulfill({ status, json: { detail: "another test question is being answered" }, headers: { "Access-Control-Allow-Origin": "*" } })
    : route.abort());
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("Not answered. Another test question is being answered.");
  await expect(entries(page).getByRole("button", { name: "What happened" })).toHaveCount(0); // no run was made
  status = 0;
  await entries(page).getByRole("button", { name: "Try again" }).click();
  await expect(entries(page)).toContainText("The server stopped answering. Start it again with make dashboard.");
  await expect(page.locator(".notice")).toHaveCount(0); // the portfolio itself is still fine
  await page.unrouteAll();
  await answerWith(page, "refused", "verified");
  await entries(page).getByRole("button", { name: "Try again" }).click();
  await expect(entries(page)).toContainText(`Not answered. ${LIMIT.replace("the", "The")}.`);
  await expect(stage(page, "Answer")).toContainText("no answer");
  await openRecord(page);
  await expect(whole(page)).toContainText("No answer");
  await expect(record(page)).toContainText(`Why it stopped: ${LIMIT}`);
  await page.keyboard.press("Escape");
  await entries(page).getByRole("button", { name: "Try again" }).click();
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(entries(page)).toHaveCount(1);
});

test("offers a recorded answer when the model cannot be reached, and dates it", async ({ page }) => {
  await serve(page, true);
  let recording = true;
  await page.route((url) => isApi(url) && url.pathname === "/live/ask", (route) => route.fulfill({
    contentType: "application/x-ndjson", headers: { "Access-Control-Allow-Origin": "*" },
    body: lines(recording ? withRecording("Test question") : ASKED.verified("Test question")),
  }));
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("Not answered."); // the reason comes before the offer
  await expect(entries(page).locator(".words")).toHaveCount(0);
  await expect(stage(page, "Answer")).toContainText("no answer");
  await entries(page).getByRole("button", { name: "Show the recorded answer from 2 January 2000, 10:05 UTC" }).click();
  await expect(entries(page)).toContainText("Recorded 2 January 2000, 10:05 UTC. The model gave no answer this time.");
  await expect(entries(page).locator(".words")).toBeVisible();
  // What a recorded answer cost was paid when it was recorded.
  await expect(page.locator(".spend")).toContainText("0 tokens · $0");
  await openRecord(page);
  for (const width of [1920, 1440, 1100, 375]) { // seen, not only in the page: P17
    await page.setViewportSize({ width, height: 900 });
    await expect(mechanism(page)).toContainText("Recorded 2 January 2000, 10:05 UTC");
    await expect(whole(page).locator("header").getByText("2 January 2000, 10:05 UTC")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await expect(whole(page).locator("header")).not.toContainText("Started");
  expect(await axe(page)).toEqual([]);
  await page.keyboard.press("Escape");

  recording = false; // the connection is back
  await entries(page).getByRole("button", { name: "Ask it now" }).click();
  await expect(entries(page)).toHaveCount(1);
  await expect(entries(page)).not.toContainText("Recorded");
  await expect(mechanism(page)).not.toContainText("Recorded");
});

test("a stream that breaks off leaves nothing running", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  await send(page, "/live/ask", lines(ASKED.verified("Test question").slice(0, 3)));
  await expect(stage(page, "LLM")).toContainText("running");
  await end(page, "/live/ask");
  await expect(entries(page)).toContainText("The server stopped answering.");
  await expect(mechanism(page)).not.toContainText("running");
  await openRecord(page);
  await expect(whole(page)).toContainText("Failed");
  await expect(whole(page)).not.toContainText("Running");
  await expect(record(page)).toContainText("the page lost contact with the server during this step");
});

test("both pages keep their place: answers, half a question, and Back in the browser", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await expect(page.getByRole("link", { name: "Ask the portfolio" })).toHaveAttribute("aria-current", "page");
  await expect(newsPanel(page)).toHaveCount(0);
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await box(page).fill("half a question");
  await goTo(page, "News ranker");
  await expect(newsPanel(page)).toBeVisible();
  await expect(agent(page)).toHaveCount(0);
  await expect(page.locator(".holdings")).toBeVisible(); // the portfolio is on both
  await page.goBack();
  await expect(box(page)).toHaveValue("half a question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await page.goForward();
  await expect(newsPanel(page)).toBeVisible();
  await page.reload();
  await expect(newsPanel(page)).toBeVisible(); // each page has an address of its own
});

test("an edit says on the way to the news how much of it moved", async ({ page }) => {
  await serve(page, true);
  const link = page.getByRole("link", { name: /^News ranker/ });
  await expect(link).toContainText("3 headlines");
  await setWeight(page, "Test alpha", "40");
  await expect(link).toContainText("2 headlines moved");
});

test("Ask why puts a headline to the agent, and its name leads to the article", async ({ page }) => {
  await refreshNews(page);
  await expect(titles(page).first()).toContainText("headline five");
  const posted = await answerWith(page, "verified");
  await stories(page).first().getByRole("button", { name: "Ask why this is number 1" }).click();
  await expect(box(page)).toBeFocused();
  await expect(entries(page).locator(".words")).toBeVisible();
  expect(posted.map((p) => p.question)).toEqual(['Why is this headline ranked 1: "Test headline five"?']);
  await expect(entries(page).locator("h3").getByRole("link", { name: /Test headline five/ })).toHaveAttribute("href", "https://www.wire.example/five");
});

test("the slider, − and +, and Undo change a weight, and one edit follows another", async ({ page }) => {
  const sent = await serve(page);
  await page.getByRole("button", { name: /change the weight of Test alpha/ }).click();
  const editor = page.getByRole("form", { name: "Weight of Test alpha" }), slider = editor.getByRole("slider"), figure = editor.getByRole("textbox");
  await expect(figure).toHaveValue("50.00");
  await expect(figure).toBeFocused();
  await expect(slider).toHaveAttribute("max", "70"); // all the cash
  await slider.evaluate((e: HTMLInputElement) => { // a drag that has not ended
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(e, "45");
    e.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await expect(figure).toHaveValue("45.00");
  await expect(editor).toContainText("Cash left 25.00%");
  expect(sent).toEqual([]);
  await slider.evaluate((e) => e.dispatchEvent(new Event("change", { bubbles: true })));
  await expect(figure).toHaveValue("40.00"); // the server's own figure, once it has answered
  expect(sent).toEqual([{ holding: "alpha", weight: 0.45 }]);
  await editor.getByRole("button", { name: "Less of Test alpha" }).click();
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[1]).toEqual({ holding: "alpha", weight: 0.3995 });
  await editor.getByRole("button", { name: "Done" }).click();
  await expect(editor).toHaveCount(0);
  const undo = page.getByRole("button", { name: /^Undo/ });
  await undo.click();
  await expect.poll(() => sent.length).toBe(3);
  await undo.click();
  await expect.poll(() => sent.length).toBe(4);
  expect(sent.slice(2)).toEqual([{ holding: "alpha", weight: 0.4 }, { holding: "alpha", weight: 0.5 }]);
  await expect(undo).toHaveAttribute("aria-disabled", "true");
  await expect(undo).toHaveClass(/spent/); // and it looks it
});

/** A server that keeps its weights. `hold` delays each edit until it is called. */
async function serveKept(page: Page, slow = false) {
  const kept = keeper(), sent: number[] = [], waiting: (() => void)[] = [];
  await serve(page);
  await page.route((url) => isApi(url) && url.pathname !== "/live", async (route) => {
    const what = new URL(route.request().url()).pathname, body = route.request().postDataJSON();
    if (what === "/live/weight") sent.push(Number(body.weight.toFixed(6)));
    if (slow && what === "/live/weight") await new Promise<void>((go) => { waiting.push(go); });
    await route.fulfill({
      contentType: "application/x-ndjson", headers: { "Access-Control-Allow-Origin": "*" },
      body: what === "/live/weight" ? kept.set(body.holding, body.weight) : what === "/live/reset" ? kept.reset() : kept.refresh(),
    });
  });
  const undo = page.getByRole("button", { name: /^Undo/ }), weight = (name: string) => row(page, name).getByRole("button", { name: /change the weight/ });
  return { kept, sent, undo, weight, answer: async () => { await expect.poll(() => waiting.length).toBeGreaterThan(0); waiting.shift()!(); } };
}

test("Undo goes back through every weight, also after quick presses that were sent as one", async ({ page }) => {
  const { sent, undo, weight, answer } = await serveKept(page, true);
  await weight("Test alpha").click();
  const less = page.getByRole("button", { name: "Less of Test alpha" });
  for (let press = 0; press < 3; press++) await less.click(); // the first is still on its way
  expect(sent).toEqual([0.4995]);
  await answer();
  await expect.poll(() => sent).toEqual([0.4995, 0.4985]);
  await answer();
  await expect(page.getByText("Cash left 20.15%")).toBeVisible();
  await expect(page.getByRole("button", { name: "Refresh prices" })).toHaveAttribute("aria-disabled", "false");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(weight("Test alpha")).toContainText("49.85%");
  await expect(row(page, "Test alpha")).toContainText("was 49.95%"); // what the last edit replaced
  await undo.click();
  await undo.dispatchEvent("click"); // still busy: this press does nothing
  await answer();
  await expect(weight("Test alpha")).toContainText("49.95%");
  await undo.click();
  await answer();
  await expect(weight("Test alpha")).toContainText("50.00%");
  expect(sent).toEqual([0.4995, 0.4985, 0.4995, 0.5]);
  await expect(undo).toHaveClass(/spent/);
});

test("Undo brings back a removed holding and takes out an added one, and a refused one does not block the rest", async ({ page }) => {
  const { kept, undo, weight } = await serveKept(page);
  await page.getByRole("button", { name: "Test beta", exact: true }).click();
  await page.getByRole("button", { name: /^Remove/ }).click();
  await expect(row(page, "Test beta")).toHaveCount(0);
  await page.locator(".holdings select").selectOption("extra");
  await page.getByLabel("Its weight, in percent").fill("4");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(row(page, "Test extra")).toHaveCount(1);
  kept.set("extra", 0); // changed from another window
  await undo.click();
  await expect(page.locator(".notice")).toContainText("Nothing was changed. Test extra is already at 0.00%");
  await undo.click();
  await expect(weight("Test beta")).toContainText("20.00%");
  await expect(undo).toHaveClass(/spent/);
});

test("a reset ends what Undo can take back; a refresh that changed nothing does not", async ({ page }) => {
  const { undo, weight } = await serveKept(page);
  await setWeight(page, "Test alpha", "40");
  await expect(weight("Test alpha")).toContainText("40.00%");
  await page.getByRole("button", { name: "Refresh prices" }).click();
  await expect(page.getByRole("button", { name: "Refresh prices" })).toHaveAttribute("aria-disabled", "false");
  await expect(undo).not.toHaveClass(/spent/);
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(weight("Test alpha")).toContainText("50.00%");
  await expect(undo).toHaveClass(/spent/);
});

test("the suggested change is offered until it is made", async ({ page }) => {
  let weight = 0.1;
  await page.route(isApi, (route) => {
    const rows = OPENED.portfolio.rows.map((r) => r.id === "put" ? { ...r, id: "sp500_put", weight } : r);
    return route.fulfill({ json: { ...OPENED, portfolio: { ...OPENED.portfolio, rows } }, headers: { "Access-Control-Allow-Origin": "*" } });
  });
  await page.goto("/live/");
  const offer = page.getByRole("button", { name: "Try: Test put to 1.50%" });
  await expect(offer).toBeVisible();
  weight = 0.015;
  await page.reload();
  await expect(row(page, "Test put")).toBeVisible();
  await expect(offer).toHaveCount(0);
});

test("Done on a weight that was not touched sends nothing", async ({ page }) => {
  const { sent, weight } = await serveKept(page);
  await weight("Test alpha").click();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("form", { name: "Weight of Test alpha" })).toHaveCount(0);
  expect(sent).toEqual([]);
});

test("a weight chosen while the news is being read is put back, and says why", async ({ page }) => {
  await serveNews(page, LIVE_NEWS_STREAM);
  await page.getByRole("button", { name: /change the weight of Test alpha/ }).click();
  await page.getByRole("button", { name: "Refresh news" }).click();
  await page.getByRole("button", { name: "Less of Test alpha" }).click();
  await expect(page.getByText("Not changed: wait until the other action ends")).toBeVisible();
  await expect(page.getByRole("textbox", { name: /New weight of Test alpha/ })).toHaveValue("50.00");
});

test("AI used lists every action by model and kind of token, by pointer or keyboard", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  const spend = page.locator(".spend"), table = page.getByRole("region", { name: "What every action cost" });
  await expect(spend).toContainText("0 tokens · $0");
  await setWeight(page, "Test alpha", "40");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(spend).toContainText("1,800 tokens · $0.0008");
  await spend.focus();
  await page.keyboard.press("Enter");
  await expect(table.locator("tbody tr")).toHaveText([/Ask: Test question\s*test-model\s*2\s*1,200\s*400\s*80\s*120\s*\$0\.0008/, /Set Test alpha to 40\.00%\s*none, code only\s*0\s*0\s*0\s*0\s*0\s*\$0/]);
  await expect(table.locator("tfoot")).toContainText("Since you opened this page");
  await page.keyboard.press("Escape");
  await expect(table).toHaveCount(0);
  await expect(spend).toBeFocused();
});

test("Clear removes the answers, not what the last run did or cost", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await askFor(page, "Test question");
  await expect(stage(page, "Answer")).toHaveText(/verified, done/);
  await page.getByRole("button", { name: "Clear" }).click();
  await expect(entries(page)).toHaveCount(0);
  await expect(stage(page, "Answer")).toHaveText(/verified, done/);
  await expect(page.locator(".spend")).toContainText("1,800 tokens · $0.0008");
});

test("AI used is not a bare zero while the model is asked, or after contact was lost", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  await send(page, "/live/ask", lines(ASKED.verified("Test question").slice(0, 3)));
  await expect(page.locator(".spend")).toContainText("0 tokens · $0 so far");
  await end(page, "/live/ask");
  await expect(page.locator(".spend")).toContainText("0 tokens · cost not known");
  await noSideways(page);
  await page.locator(".spend").click();
  const table = page.getByRole("region", { name: "What every action cost" });
  await expect(table.locator("tbody tr")).toContainText("no reply");
  await expect(table).toContainText("the page lost contact before it ended");
  await page.getByRole("heading", { name: "Holdings" }).click(); // anywhere else
  await expect(table).toHaveCount(0);
});

test("Ask why waits while another question is being answered", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  await goTo(page, "News ranker");
  const why = stories(page).first().getByRole("button", { name: /^Ask why/ });
  await expect(why).toHaveAttribute("aria-disabled", "true");
  await why.dispatchEvent("click");
  await expect(newsPanel(page)).toBeVisible(); // no jump to a question that was never asked
});

test("a stage explains itself in engineering terms, and Esc closes only that", async ({ page }) => {
  await serve(page, true, "news");
  await working(page, 0).click();
  await stage(page, "Embedding filter").hover();
  await expect(page.getByRole("tooltip")).toContainText("Embeddings, on this computer");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await expect(why(page)).toBeVisible();
  await goTo(page, "Ask the portfolio");
  await stage(page, "Tools").hover();
  await expect(page.getByRole("tooltip")).toContainText("Tool calling and RAG");
});

test("a request of a question is shown as words and tools, not as a failed record", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await openRecord(page);
  await whole(page).getByRole("button", { name: /Give the model the results/ }).click();
  await expect(record(page)).toContainText("Each request repeats the conversation so far.");
  await expect(record(page).locator(".heads")).toContainText("Request");
  await expect(record(page)).toContainText("1 request, 900 tokens, $0.0004");
  await record(page).getByRole("button", { name: "See it in full" }).click();
  await expect(requests(page)).toContainText("A reply in words");
  await expect(requests(page)).toContainText("Instructions and the list of tools");
  await expect(requests(page)).toContainText("Code checked the numbers and quotes in this reply");
  await expect(requests(page)).not.toContainText(/readable record|Headline|Accepted|every request/);
  await expect(requests(page).locator("pre").last()).toHaveText(ANSWER_TEXT);
  await page.keyboard.press("Escape");
  await whole(page).getByRole("button", { name: /Ask the model/ }).click();
  await record(page).getByRole("button", { name: "See it in full" }).click();
  await expect(requests(page)).toContainText("Tools it asked for");
});

test("questions, answers and a tool's result pass an axe check", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the dashboard is made for a laptop or a projector");
  await serve(page, true);
  await answerWith(page, "flagged", "corrected", "refused");
  for (const n of [1, 2, 3]) {
    await askFor(page, `Test question ${n}`);
    await expect(entries(page).nth(n - 1).getByRole("button", { name: n === 3 ? "Try again" : "How this was answered" })).toBeVisible();
  }
  await setWeight(page, "Test alpha", "40");
  await expect(entries(page).first()).toContainText("Out of date.");
  await entries(page).nth(1).locator("summary").click();
  await entries(page).first().getByRole("button", { name: /^T1/ }).first().click();
  await expect(record(page).getByRole("table")).toBeVisible();
  expect(await axe(page)).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(whole(page)).toHaveCount(0);
  await page.getByRole("button", { name: /change the weight of Test alpha/ }).click();
  await page.locator(".spend").click();
  await expect(page.getByRole("region", { name: "What every action cost" })).toBeVisible();
  expect(await axe(page)).toEqual([]);
});

for (const width of [390, 1024, 1280, 1512, 1920]) {
  test(`the portfolio sits beside each page at ${width}, and nothing is cut off`, async ({ page }, info) => {
    test.skip(info.project.name !== "desktop", "sets its own width");
    await page.setViewportSize({ width, height: 900 });
    await serve(page, true);
    // As long as the real names and amounts get, or a table that cuts off the weights would pass.
    const rows = OPENED_NEWS.portfolio.rows.map((r) => ({ ...r, value: 60_047_301, day_return: -0.0948, asset_class: "Infrastructure", edited: !r.cash, terms: "invented",
      name: r.id === "alpha" ? r.name : `${r.name} emerging-market bonds` }));
    await page.route((url) => isApi(url) && url.pathname === "/live", (route) =>
      route.fulfill({ json: { ...OPENED_NEWS, portfolio: { ...OPENED_NEWS.portfolio, rows } }, headers: { "Access-Control-Allow-Origin": "*" } }));
    await page.reload();
    await expect(row(page, "Test alpha")).toContainText("$60,047,301");
    await answerWith(page, "flagged");
    await askFor(page, "x".repeat(300));
    await expect(entries(page).locator(".words")).toBeVisible();
    const fits = async (...parts: string[]) => {
      await noSideways(page);
      for (const part of parts) expect(await page.locator(part).evaluate((e) => e.scrollWidth <= e.clientWidth), part).toBe(true);
    };
    // Measured in one go: an answer that is still settling could move them in between.
    const places = () => page.evaluate(() => [".holdings", ".side", ".mechanism"].map((part) => {
      const { x, y, height } = document.querySelector(part)!.getBoundingClientRect();
      return { x, y, height };
    }));
    const beside = async () => {
      const [h, s, m] = await places();
      if (width > 1000) expect([h.x < s.x, Math.abs(h.y - s.y) < 1, m.y >= s.y + s.height - 1, m.y + m.height <= 900]).toEqual([true, true, true, true]);
      else expect([h.y < s.y, s.y < m.y]).toEqual([true, true]); // one under the other: the portfolio first
    };
    await beside();
    await fits(".log", ".agent form", ".scroller");
    const weight = row(page, "Test alpha").getByRole("button", { name: /change the weight/ });
    await weight.scrollIntoViewIfNeeded(); // on a phone the page itself scrolls
    await expect(weight).toBeInViewport({ ratio: 1 });
    await page.getByRole("button", { name: /change the weight of Test alpha/ }).click();
    await fits(".scroller", ".editor");
    await goTo(page, "News ranker");
    await beside();
    await fits(".stories", ".scroller");
    if (width > 1000) expect((await places())[2].height).toBeLessThan(width > 1700 ? 140 : 115); // it stays a strip
  });
}
