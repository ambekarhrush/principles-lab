// TEST DATA for e2e/live.spec.ts. Round, made-up figures in the shape api/live.py sends; every name
// says "Test". The real server is not needed, and nothing here is ever shown by the app itself.
import type { Item, News } from "../lib/news";
import type { Holding, Line, Payload, Portfolio, Run, Step } from "../lib/desk";

const holding = (id: string, name: string, asset_class: string, weight: number, over: Partial<Holding> = {}): Holding => ({
  id, name, asset_class, weight, units: weight * 100, value: weight * 1000, exposure: weight * 1000, exposure_to: "TEST",
  day_change: 1, day_return: 0.01, method: "Market price", confidence: "high", terms: "real",
  inputs: [{ label: "TEST close", value: 10, unit: "money", kind: "real", source: "Test source", as_of: "2000-01-03" }],
  steps: ["Latest close of TEST: $10.00", `× ${weight * 100} units held = $${weight * 1000}.00`],
  cash: false, edited: false, ...over,
});

const PUT: Partial<Holding> = {
  exposure: -500, exposure_to: "Test index", day_change: -2, day_return: null, method: "Standard pricing formula",
  confidence: "medium", terms: "invented",
  inputs: [{ label: "Test strike", value: 7000, unit: "number", kind: "assumed", source: "our terms", as_of: null }],
  steps: ["Test formula = $10.00 per unit", "× 10 units held = $100.00"],
};

const portfolio = (rows: Holding[], over: Partial<Portfolio> = {}): Portfolio => ({
  version: 1, as_of: "2000-01-03", compared_with: "1999-12-31", snapshot: "test-fixture", total: 1000,
  day_change: 5, day_return: 0.005, cash: 200, market_priced: 0.9,
  classes: [...new Set(rows.map((r) => r.asset_class))].map((c) => {
    const weight = rows.filter((r) => r.asset_class === c).reduce((sum, r) => sum + r.weight, 0);
    return { asset_class: c, weight, value: weight * 1000 };
  }),
  rows, available: [{ id: "extra", name: "Test extra", asset_class: "Test shares" }], edited: false, warnings: [], ...over,
});

const step = (id: number, title: string, over: Partial<Step> = {}): Step =>
  ({ id, title, kind: "maths", status: "ok", detail: `Test detail ${id}`, ms: 0.25, facts: [], checks: [], ...over });
const run = (action: string, steps: Step[], over: Partial<Run> = {}): Run =>
  ({ action, started: "2000-01-03T12:00:00+00:00", status: "ok", summary: "", ms: 0.5, ai_calls: 0, steps, ...over });

export const OPENED: Payload = {
  run: run("Open the test portfolio", [
    step(1, "Load test data", { kind: "data", facts: [["Test fact", "Test finding"]] }),
    step(2, "Check the test result", { kind: "check", checks: [{ name: "Test weights add up", found: "100%", passed: true }] }),
  ], { summary: "4 test holdings" }),
  portfolio: portfolio([
    holding("alpha", "Test alpha", "Test shares", 0.5), holding("beta", "Test beta", "Test shares", 0.2),
    holding("put", "Test put", "Test contracts", 0.1, PUT), holding("cash", "Test cash", "Test cash class", 0.2, { cash: true }),
  ]),
};

const EDITED: Payload = {
  run: run("Set Test alpha to 40.00%", [
    step(1, "Check the edit", { kind: "check" }),
    step(2, "Move the cash", { facts: [["Test cash, units", "20 → 30"]] }),
  ], { summary: "Test alpha is now 40.00%" }),
  portfolio: portfolio([
    holding("alpha", "Test alpha", "Test shares", 0.4, { edited: true }), holding("beta", "Test beta", "Test shares", 0.2),
    holding("put", "Test put", "Test contracts", 0.1, PUT),
    holding("cash", "Test cash", "Test cash class", 0.3, { cash: true, edited: true }),
  ], { version: 2, cash: 300, edited: true }),
};

export const REASON = "this test edit needs $400 and there is $200 of cash";
const REFUSED: Payload = {
  run: run("Set Test alpha to 90.00%", [step(1, "Check the edit", { kind: "check", status: "refused", detail: REASON })], { status: "refused" }),
  portfolio: OPENED.portfolio,
};

/** The stream the server would send: each step started, then ended, then the last line. */
function stream(payload: Payload): string {
  const { action, started, steps } = payload.run;
  const lines: Line[] = steps.flatMap((s) => [
    { type: "step", action, started, step: { ...s, status: "running", detail: "", ms: 0, facts: [], checks: [] } },
    { type: "step", action, started, step: s },
  ]);
  return [...lines, { type: "done", ...payload }].map((l) => JSON.stringify(l) + "\n").join("");
}

export const EDIT_STREAM = stream(EDITED), REFUSED_STREAM = stream(REFUSED);

// --- the ranked news. The figures are round and made up; only their order and signs matter.
const effect = (id: string, change: number) => ({ id, name: `Test ${id}`, change, share: change / 1e6 });
const headline = (id: string, rank: number, net: number, over: Partial<Item> = {}): Item => ({
  id, rank, previous_rank: null, headline: `Test headline ${id}`, source: "Test wire", published: "2000-01-03T00:00:00Z",
  age_hours: 12, invented: true, drivers: [{ driver: "rates", name: "Test rates", direction: "up", text: "Test rates rise" }],
  severity: 3, severity_text: "a 1-in-100 day", quote: `headline ${id}`, reason: `Test reason ${id}.`, read_by: "Written by hand",
  net, net_share: net / 1e6, gains: Math.max(net, 0), losses: Math.min(net, 0), freshness: 0.5, score: Math.abs(net) / 2e6,
  moves: [
    { input: "yield", name: "Test yield", size: 0.0016, unit: "points", kind: "direct", t: null, weeks: null },
    { input: "gold", name: "Test metal", size: -0.016, unit: "percent", kind: "measured", t: -3.1, weeks: 156 },
  ],
  effects: [effect("alpha", net)], because: null, ...over,
});

/** Its gains hide most of its losses; the headline text is also an attempt to add markup (P16). */
const HEDGED: Partial<Item> = {
  headline: "Test headline two <img src=x onerror=alert(1)>", gains: 95_000, losses: -310_000,
  drivers: [
    { driver: "rates", name: "Test rates", direction: "up", text: "Test interest rates rise" },
    { driver: "equities", name: "Test shares", direction: "down", text: "Test company shares fall" },
  ],
  effects: [effect("beta", -310_000), effect("put", 95_000)],
};
const news = (items: Item[]): News => ({
  source: "sample", label: "Invented headlines", note: "Test note: written by hand to test the ranking.",
  as_of: "2000-01-03T12:00:00Z", half_life_hours: 12, items,
});

export const BECAUSE = "Test alpha: −$400k → −$100k";
export const OPENED_NEWS: Payload = {
  ...OPENED, news: news([headline("one", 1, -400_000), headline("two", 2, -215_000, HEDGED), headline("three", 3, 50_000)]),
};
export const EDIT_NEWS_STREAM = stream({
  ...EDITED,
  news: news([
    headline("two", 1, -215_000, { ...HEDGED, previous_rank: 2, because: { id: null, name: null, before: 0, after: 0, text: "Test: its own effect did not change." } }),
    headline("one", 2, -100_000, { previous_rank: 1, because: { id: "alpha", name: "Test alpha", before: -400_000, after: -100_000, text: BECAUSE } }),
    headline("three", 3, 50_000, { previous_rank: 3 }),
  ]),
});
