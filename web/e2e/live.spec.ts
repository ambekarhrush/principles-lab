// The dashboard in a browser, against test data: no Python server is needed (see live.fixture.ts).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import {
  ANSWER_TEXT, ASKED, BECAUSE, EDIT_NEWS_STREAM, EDIT_STREAM, HOSTILE, LIMIT, LIVE_NEWS_STREAM, NEWS_REASON, OLD_NEWS_STREAM, OPENED, OPENED_NEWS, REASON,
  REFUSED_NEWS_STREAM, REFUSED_STREAM, RULES, TOOL_ERROR, withRecording,
} from "./live.fixture";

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
  await page.getByRole("button", { name: "Hide this column" }).click(); // the questions take the room of two columns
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

// --- real headlines, and the requests to the model -----------------------------------------------

/** The page with invented news, then `stream` in answer to "Refresh news" once `answer` is called. */
async function serveNews(page: Page, stream: string) {
  let answer = () => {};
  const asked = new Promise<void>((done) => { answer = done; });
  const posted: string[] = [];
  await serve(page, true);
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
  const working = page.getByRole("button", { name: "Reading news" });
  await expect(working).toHaveAttribute("aria-disabled", "true");
  await expect(working).toBeFocused();
  // Forced, because Playwright itself waits for a blocked button.
  await page.getByRole("button", { name: "Refresh prices" }).click({ force: true });
  await working.click({ force: true });
  answer();
  await expect(stories(page).getByRole("button")).toHaveText([/headline five/, /onerror/, /headline six/]);
  expect(posted).toEqual(["/live/news"]);

  const first = stories(page).first();
  for (const text of ["wire.example", "seen 2h ago", "+5 sources"]) await expect(first).toContainText(text);
  await expect(stories(page).nth(1)).not.toContainText("+");
  await expect(newsPanel(page).locator(".tag.fake, .label, .moved")).toHaveCount(0);
  await expect(newsPanel(page)).toContainText("212 stories read, 64 could move a market, 3 shown, 2 set aside.");
  await expect(newsPanel(page).getByRole("link")).toHaveAttribute("href", "https://credit.example/");
});

test("a refused news refresh gives the reason and keeps the headlines", async ({ page }) => {
  await refreshNews(page, REFUSED_NEWS_STREAM);
  await expect(page.locator(".notice.bad")).toContainText(`Nothing was changed. ${NEWS_REASON}`);
  await expect(mechanism(page)).toContainText("Refused");
  await expect(stories(page).first()).toContainText("headline one");
  await expect(page.getByRole("button", { name: "Refresh news" })).toHaveAttribute("aria-disabled", "false");
});

test("a real headline names its reader and links to its article; the title does not leave the page", async ({ page }) => {
  await refreshNews(page);
  await stories(page).first().getByRole("button").click();
  await expect(why(page)).toContainText("first seen by GDELT 2 hours ago, +5 sources");
  await expect(why(page)).toContainText("Read by test-model");
  await expect(why(page).locator("mark")).toHaveText("headline five");
  const link = why(page).getByRole("link", { name: /Article on wire\.example/ });
  await expect(link).toHaveAttribute("href", "https://www.wire.example/five");
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer nofollow");
  expect(page.context().pages()).toHaveLength(1);
});

test("a hostile title stays text and a script link is left out", async ({ page }) => {
  const dialogs: string[] = [];
  page.on("dialog", (d) => { dialogs.push(d.message()); void d.dismiss(); });
  await refreshNews(page);
  await stories(page).nth(1).getByRole("button").click();
  await expect(why(page).locator(".told")).toHaveText(HOSTILE);
  await expect(why(page)).toContainText("Its link is not an ordinary web address");
  await expect(why(page).getByRole("link")).toHaveCount(0);
  await expect(why(page).locator("blockquote")).toHaveText("“not in it”"); // not in the headline, so shown on its own
  await mechanism(page).getByRole("button", { name: /onerror/ }).click();
  await expect(requests(page).getByRole("heading", { level: 3 })).toHaveText(HOSTILE);
  await expect(page.locator("img, a[href^='javascript']")).toHaveCount(0);
  expect(dialogs).toEqual([]);
});

test("shows each request to the model in full, by keyboard, and Esc gives the focus back", async ({ page }) => {
  await refreshNews(page);
  const panel = page.locator("#step-record"); // the reading is open without a click
  await expect(panel).toContainText("sent the rules and one headline at a time, never the portfolio");
  await expect(panel).toContainText("8 requests, 7 accepted, 11,864 tokens, $0.0015");
  await expect(mechanism(page)).toContainText("AI calls:8");

  await stories(page).first().getByRole("button").click(); // a card is open behind the dialog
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
  await expect(why(page)).toBeVisible(); // Esc closed one thing, not two
});

test("lists only what was not accepted, and shows the full instructions", async ({ page }) => {
  await refreshNews(page);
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
  await stories(page).first().getByRole("button").click();
  await expect(why(page).getByRole("link")).toHaveCount(0);
  await expect(mechanism(page)).toContainText("Rank the test headlines");
});

test("real headlines, their explanation and the requests pass an axe check", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the dashboard is made for a laptop or a projector");
  await refreshNews(page);
  await expect(stories(page).first()).toContainText("headline five");
  expect(await axe(page)).toEqual([]);
  await stories(page).first().getByRole("button").click();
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
    await stories(page).nth(1).getByRole("button").click();
    await noSideways(page);
    await mechanism(page).getByRole("button", { name: /onerror/ }).click();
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

test("shows the steps that are running, in both places, as they arrive", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("Sending the question");
  await expect(mechanism(page)).toContainText("Open the test portfolio"); // nothing has begun yet
  const all = ASKED.verified("Test question");
  await send(page, "/live/ask", lines(all.slice(0, 3)));
  const doing = entries(page).locator(".doing li");
  await expect(doing).toHaveText([/Hold the screen still/, /Ask the model.*Running/]);
  await expect(mechanism(page)).toContainText("Ask: Test question");
  await expect(record(page)).toContainText("2. Ask the model");
  await send(page, "/live/ask", lines(all.slice(3, 5)));
  await expect(doing).toHaveCount(3);
  await expect(record(page)).toContainText("3. T1 · get_holdings"); // follows the step that is running
  // Another question can be typed but not sent; a second one would be refused by the server.
  await askFor(page, "Next");
  await expect(entries(page)).toHaveCount(1);
  await expect(box(page)).toHaveValue("Next");
  await send(page, "/live/ask", lines(all.slice(5)));
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(doing).toHaveCount(0);
  await expect(record(page)).toContainText("Check the numbers and quotes");
});

test("a citation opens what the tool returned; Esc goes back to the answer", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await askFor(page, "Test question");
  const cite = entries(page).getByRole("button", { name: "T1: see what get_holdings returned" }).first();
  await cite.focus();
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
  await mechanism(page).getByRole("button", { name: /get_valuation/ }).click();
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
  await expect(record(page)).toContainText("What was wrong: 1 number was not matched");
});

test("a corrected answer says that its first draft was wrong", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "corrected");
  await askFor(page, "Test question");
  await expect(entries(page)).toContainText("The first draft had 1 number that did not match; corrected.");
  await expect(entries(page).locator(".flagged, .unmatched")).toHaveCount(0);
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
  await expect(mechanism(page)).toContainText("Set Test alpha to 40.00%");
  await expect(entries(page)).toContainText("Out of date. This is about an earlier portfolio.");
  await agent(page).getByRole("button", { name: "What did my last change do?" }).click();
  await expect(entries(page)).toHaveCount(2);
  await entries(page).first().getByRole("button", { name: "Ask again" }).click();
  await expect(entries(page)).toHaveCount(3);
  expect(posted.map((p) => p.earlier)).toEqual([[], ["a1"], ["a1", "a2"]]);

  await setWeight(page, "Test beta", "10"); // its run takes the panel, and the answer can take it back
  await expect(mechanism(page)).toContainText("Set Test alpha to 40.00%");
  await entries(page).last().getByRole("button", { name: "How this was answered" }).click();
  await expect(mechanism(page)).toContainText("Ask: What are the three largest holdings?");

  await agent(page).getByRole("button", { name: "Clear" }).click();
  await expect(entries(page)).toHaveCount(0);
  await expect(box(page)).toBeFocused();
});

test("a question can be asked and answered while an edit is running", async ({ page }) => {
  await serveAsk(page, ["/live/weight"]);
  await answerWith(page, "verified");
  await setWeight(page, "Test alpha", "40");
  await expect(page.getByRole("button", { name: "Refresh prices" })).toHaveAttribute("aria-disabled", "true");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await send(page, "/live/weight", EDIT_NEWS_STREAM);
  await expect(row(page, "Test alpha")).toContainText("40.00%");
  await expect(entries(page)).toContainText("Out of date.");
});

test("an edit can be made while a question is being answered; the panel shows what began last", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  const all = ASKED.verified("Test question");
  await send(page, "/live/ask", lines(all.slice(0, 3)));
  await expect(mechanism(page)).toContainText("Ask: Test question");
  await setWeight(page, "Test alpha", "40");
  await expect(row(page, "Test alpha")).toContainText("40.00%");
  await expect(mechanism(page)).toContainText("Set Test alpha to 40.00%");
  await send(page, "/live/ask", lines(all.slice(3)));
  await expect(entries(page).locator(".words")).toBeVisible();
  await expect(mechanism(page)).toContainText("Set Test alpha to 40.00%"); // the question began first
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
  await expect(mechanism(page)).toContainText("No answer");
  await expect(record(page)).toContainText(`Why it stopped: ${LIMIT}`);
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
  await expect(mechanism(page)).toContainText("No answer");
  await entries(page).getByRole("button", { name: "Show the recorded answer from 2 January 2000, 10:05 UTC" }).click();
  await expect(entries(page)).toContainText("Recorded 2 January 2000, 10:05 UTC. The model gave no answer this time.");
  await expect(entries(page).locator(".words")).toBeVisible();
  for (const width of [1920, 1440, 1100, 375]) { // seen, not only in the page: P17
    await page.setViewportSize({ width, height: 900 });
    await expect(mechanism(page).locator("header").getByText("2 January 2000, 10:05 UTC")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await expect(mechanism(page).locator("header")).not.toContainText("Started");
  expect(await axe(page)).toEqual([]);

  recording = false; // the connection is back
  await entries(page).getByRole("button", { name: "Ask it now" }).click();
  await expect(entries(page)).toHaveCount(1);
  await expect(entries(page)).not.toContainText("Recorded");
  await expect(mechanism(page).locator("header")).toContainText("Started");
});

test("a stream that breaks off leaves nothing running", async ({ page }) => {
  await serveAsk(page, ["/live/ask"]);
  await askFor(page, "Test question");
  await send(page, "/live/ask", lines(ASKED.verified("Test question").slice(0, 3)));
  await expect(mechanism(page)).toContainText("Ask: Test question");
  await end(page, "/live/ask");
  await expect(entries(page)).toContainText("The server stopped answering.");
  await expect(mechanism(page)).toContainText("Failed");
  await expect(mechanism(page)).not.toContainText("Running");
  await expect(record(page)).toContainText("the page lost contact with the server during this step");
});

test("the column folds to a bar and back, keeping the answers and the focus", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await box(page).fill("half a question");
  await agent(page).getByRole("button", { name: "Hide this column" }).click();
  await expect(box(page)).toBeHidden();
  const bar = agent(page).getByRole("button", { name: "Ask the portfolio" });
  await expect(bar).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(box(page)).toBeFocused();
  await expect(box(page)).toHaveValue("half a question");
  await expect(entries(page).locator(".words")).toBeVisible();
});

test("a request of a question is shown as words and tools, not as a failed record", async ({ page }) => {
  await serve(page, true);
  await answerWith(page, "verified");
  await askFor(page, "Test question");
  await expect(entries(page).locator(".words")).toBeVisible();
  await mechanism(page).getByRole("button", { name: /Give the model the results/ }).click();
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
  await mechanism(page).getByRole("button", { name: /Ask the model/ }).click();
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
  await agent(page).getByRole("button", { name: "Hide this column" }).click();
  expect(await axe(page)).toEqual([]);
});

for (const width of [390, 1024, 1280, 1512, 1920]) {
  test(`questions, portfolio and news fit side by side at ${width}`, async ({ page }, info) => {
    test.skip(info.project.name !== "desktop", "sets its own width");
    await page.setViewportSize({ width, height: 900 });
    await serve(page, true);
    await answerWith(page, "flagged");
    await askFor(page, "x".repeat(300));
    await entries(page).getByRole("button", { name: /^T1/ }).first().click();
    await expect(record(page).getByRole("table")).toBeVisible();
    await noSideways(page);
    // Wide enough for its own content: nothing is cut off in the column or in the table.
    for (const part of width > 1000 ? [".log", ".scroller", ".stories", ".agent form"] : [".log", ".stories", ".agent form"]) {
      expect(await page.locator(part).evaluate((e) => e.scrollWidth <= e.clientWidth), part).toBe(true);
    }
    const left = async (part: string) => (await page.locator(part).boundingBox())!;
    const [a, h, n] = [await left(".agent"), await left(".holdings"), await left(".side")];
    if (width > 1000) expect([a.x < h.x, h.x < n.x]).toEqual([true, true]);
    else expect([h.y < a.y, a.y < n.y]).toEqual([true, true]); // on a phone the portfolio comes first
  });
}
