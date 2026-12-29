import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import type { Run, Step } from "./desk";
import { STAGES, stageOf, strip, type PageName } from "./strip";

const step = (title: string, over: Partial<Step> = {}): Step =>
  ({ id: 1, title, kind: "maths", status: "ok", detail: "", ms: 2, facts: [], checks: [], ...over });
const run = (action: string, steps: Step[], over: Partial<Run> = {}): Run =>
  ({ action, started: "", status: "ok", summary: "", ms: 4, ai_calls: 0, steps: steps.map((s, i) => ({ ...s, id: i + 1 })), ...over });
const check = (passed: boolean) => ({ name: "50%", found: "", passed });
const asked = (ok = true, tokens = 10) => ({ title: "Request", sent: "", received: "", ok, note: "", ms: 1, tokens, cost: 0.001 });
const lost = () => ({ ...asked(false, 0), note: "no reply in time; its cost is not known", cost: 0 });
const lines = (page: PageName, r: Run | undefined, outcome?: string) =>
  Object.fromEntries(strip(page, r, outcome).map((s) => [s.id, s.line]));
const states = (page: PageName, r: Run | undefined, outcome?: string) =>
  Object.fromEntries(strip(page, r, outcome).map((s) => [s.id, s.state]));

describe("the strip and the server", () => {
  // The names are read from the server's code, so a step that is renamed there cannot vanish here.
  const titles = (file: string) =>
    [...readFileSync(`../${file}`, "utf8").matchAll(/run\.step\("([^"]+)"/g)].map((m) => m[1]);
  it("has a stage for every step the server can record", () => {
    const news = [...titles("plab/desk.py"), ...titles("agent/collect.py")];
    expect(news.length).toBeGreaterThan(12);
    for (const title of news) expect(stageOf("news", title), title).not.toBeNull();
    const source = readFileSync("../agent/desk_agent.py", "utf8");
    for (const title of [...titles("agent/desk_agent.py"), "Ask the model", "Give the model the results", "Ask for a correction", "Ask for the verdict", "Check the numbers and quotes", "Check the correction"]) {
      expect(source).toContain(`"${title}"`);
      expect(stageOf("ask", title), title).not.toBeNull();
    }
    expect(stageOf("ask", "T12 · search_docs")).toBe("tools");
    expect(stageOf("ask", "Test: no such step")).toBeNull();
  });
  it("only sends steps to stages that exist, and says what each stage is", () => {
    for (const page of ["ask", "news"] as const) {
      const ids = STAGES[page].map((s) => s.id);
      expect(new Set(ids).size).toBe(ids.length);
      for (const s of STAGES[page]) expect(s.about.length).toBeGreaterThan(30);
    }
  });
});

describe("before anything has run", () => {
  it("claims no time, count or result", () => {
    for (const page of ["ask", "news"] as const) {
      for (const s of strip(page, undefined)) {
        expect(s.state).toBe("idle");
        expect(s.step).toBeNull();
        expect(s.line).not.toMatch(/\d+ (ms|s)\b|passed|match|verified|accepted/);
      }
    }
  });
});

describe("a question", () => {
  const steps = [
    step("Hold the screen still"), step("Ask the model", { ms: 800, exchanges: [asked()] }), step("T1 · get_holdings"), step("T2 · get_holdings"),
    step("T3 · explain_rank"), step("Give the model the results", { ms: 1200, exchanges: [asked()] }),
  ];
  const draft = step("Check the numbers and quotes", { checks: [check(true), check(true)] });

  it("adds up what each stage did", () => {
    expect(lines("ask", run("Ask: Why?", [...steps, draft]), "verified")).toEqual({
      q: "Why?", ctx: "2.00 ms", llm: "2 calls · 2.00 s", tools: "get_holdings ×2, explain_rank", num: "2 of 2 match", fix: "not needed", out: "verified",
    });
  });
  it("lights only the stage that is running, and does not guess the rest", () => {
    const now = run("Ask: Why?", [steps[0], step("Ask the model", { status: "running", ms: 0 })], { status: "running" });
    expect(states("ask", now)).toEqual({ q: "ok", ctx: "ok", llm: "running", tools: "idle", num: "idle", fix: "idle", out: "idle" });
    expect(lines("ask", now)).toMatchObject({ llm: "running", tools: "", num: "", fix: "", out: "" });
  });
  it("shows a failed check, and the last one after a correction", () => {
    const wrong = { ...draft, status: "failed" as const, checks: [check(true), check(false)] };
    expect(strip("ask", run("Ask: Why?", [...steps, wrong]), "flagged").find((s) => s.id === "num")).toMatchObject({ line: "1 of 2 match", state: "failed" });
    const fixed = run("Ask: Why?", [...steps, wrong, step("Ask for a correction", { ms: 900, exchanges: [asked()] }), { ...draft, title: "Check the correction" }]);
    expect(lines("ask", fixed, "verified")).toMatchObject({ num: "2 of 2 match", fix: "900 ms" });
    expect(states("ask", fixed, "verified").num).toBe("ok");
  });
  it("does not call an unanswered question verified", () => {
    const stopped = run("Ask: Why?", [steps[0], step("Ask the model", { status: "refused", exchanges: [lost()] })], { status: "refused" });
    expect(lines("ask", stopped)).toMatchObject({ llm: "1 call · 2.00 ms", tools: "not used", num: "not reached", fix: "not reached", out: "no answer" });
    expect(states("ask", stopped)).toMatchObject({ llm: "failed", out: "failed" });
  });
  it("says what an answer's status is, and nothing when it is not known", () => {
    const whole = run("Ask: Why?", [...steps, draft]);
    expect(states("ask", whole, "verified").out).toBe("ok");
    expect(states("ask", whole, "flagged").out).toBe("failed");
    expect(strip("ask", whole).find((s) => s.id === "out")).toMatchObject({ state: "idle", line: "" });
    const stopped = run("Ask: Why?", [steps[0], step("Ask the model", { status: "refused" })], { status: "refused" });
    expect(lines("ask", stopped, "verified").out).toBe("no answer");
  });
  it("dims what an answered question did not need, but not what a stopped one never reached", () => {
    const off = (r: Run) => strip("ask", r).filter((s) => s.off).map((s) => s.id);
    expect(off(run("Ask: Hi", [steps[0], steps[1], draft]))).toEqual(["tools", "fix"]);
    expect(off(run("Ask: Hi", [steps[0], step("Ask the model", { status: "refused" })], { status: "refused" }))).toEqual([]);
    expect(off(run("Ask: Hi", [steps[0]], { status: "running" }))).toEqual([]);
  });
  it("counts a request for the verdict line with the others, and no correction was needed", () => {
    for (const status of ["ok", "refused"] as const) {
      const all = run("Ask: Why?", [...steps, draft, step("Ask for the verdict", { status, ms: 500, exchanges: [asked()] })]);
      expect(lines("ask", all, "verified")).toMatchObject({ llm: "3 calls · 2.50 s", fix: "not needed" });
      expect(states("ask", all, "verified")).toMatchObject({ llm: "ok", fix: "idle" });
    }
  });
  it("counts the requests that were sent, not the steps that would have sent one", () => {
    const late = step("Give the model the results", { status: "refused", ms: 0 });
    const out = run("Ask: Why?", [...steps.slice(0, 3), late], { status: "refused" });
    expect(lines("ask", out).llm).toBe("1 call · 800 ms");
    expect(states("ask", out).llm).toBe("failed");
    expect(lines("ask", run("Ask: Why?", [steps[0], step("Ask the model", { status: "failed", ms: 40 })], { status: "failed" })).llm).toBe("40 ms"); // contact lost: how many is not known
  });
  it("says so when there was no number to check", () => {
    expect(lines("ask", run("Ask: Hi", [steps[0], step("Ask the model"), step("Check the numbers and quotes")]), "verified")).toMatchObject({ num: "no numbers", tools: "not used" });
  });
});

describe("the news page", () => {
  const priced = [
    step("Reprice the portfolio", { detail: "36 holdings = $100,084,173", ms: 12 }), step("Check the result", { checks: [check(true), check(true)] }),
    step("Rank the headlines", { detail: "63 headlines, each against 36 holdings", ms: 9 }), step("Check the ranking", { checks: [check(true)] }),
  ];
  const edit = run("Set Gold to 2.00%", [step("Check the edit"), step("Move the cash", { ms: 3 }), ...priced]);

  it("after an edit, uses the lower lane and dims the reading", () => {
    expect(lines("news", edit)).toMatchObject({ edit: "Gold to 2.00%", allowed: "passed", price: "36 holdings · 15 ms", rank: "63 headlines · 9.00 ms", test: "3 of 3 passed" });
    expect(strip("news", edit).filter((s) => s.off).map((s) => s.id)).toEqual(["ingest", "embed", "read", "schema"]);
  });
  it("after a refresh of the news, uses the upper lane and counts the replies that were accepted", () => {
    const fetched = run("Refresh the news", [
      step("Look for new files"), step("Fetch the headlines", { detail: "2 files" }), step("Keep what could matter", { detail: "40 new stories to read, from 9,120 headlines" }),
      step("Read each new story", { detail: "39 of 40 stories read", ms: 8000, exchanges: [asked(), asked(false), asked()] }), priced[2], priced[3],
    ]);
    expect(lines("news", fetched)).toMatchObject({ ingest: "2 files", embed: "40 of 9,120 kept", read: "39 of 40 stories read", schema: "2 of 3 replies accepted" });
    expect(strip("news", fetched).filter((s) => s.off).map((s) => s.id)).toEqual(["edit", "allowed", "price"]);
  });
  it("counts only replies that arrived, and claims no check when there were none", () => {
    const reading = (exchanges: ReturnType<typeof asked>[], status: Run["status"]) => run("Refresh the news", [
      step("Look for new files"), step("Fetch the headlines"), step("Keep what could matter"), step("Read each new story", { status, exchanges })], { status });
    expect(lines("news", reading([asked(), asked(false), lost()], "ok")).schema).toBe("1 of 2 replies accepted");
    const none = strip("news", reading([lost(), lost(), lost()], "refused")).find((s) => s.id === "schema");
    expect(none).toMatchObject({ state: "idle", line: "not reached", step: null });
  });
  it("does not say anything was repriced when there were no newer prices", () => {
    const same = run("Refresh prices", [step("Fetch quotes", { ms: 900 }), step("Check them against saved closes")]);
    expect(strip("news", same).find((s) => s.id === "price")).toMatchObject({ state: "idle", line: "not needed", off: true });
    expect(strip("news", same).every((s) => s.off)).toBe(true);
    const down = run("Refresh prices", [step("Fetch quotes", { status: "refused" })], { status: "refused" });
    expect(strip("news", down).find((s) => s.id === "price")).toMatchObject({ state: "failed", off: false });
    expect(strip("news", down).filter((s) => s.off).map((s) => s.id)).toEqual(["ingest", "embed", "read", "schema", "edit", "allowed"]);
  });
  it("dims every stage that a price refresh, a reset or an empty news refresh did not use", () => {
    const off = (r: Run) => strip("news", r).filter((s) => s.off).map((s) => s.id);
    const others = ["ingest", "embed", "read", "schema", "edit", "allowed"];
    expect(off(run("Refresh prices", [step("Reuse the last quotes"), step("Check them against saved closes"), ...priced]))).toEqual(others);
    expect(off(run("Reset to the starting portfolio", priced))).toEqual(others);
    const empty = run("Refresh the news", [step("Look for new files", { detail: "Nothing new since the last refresh" }), priced[2], priced[3]]);
    expect(off(empty)).toEqual(["embed", "read", "schema", "edit", "allowed", "price"]);
  });
  it("says that a stage was not reached only if it comes after the one that stopped the run", () => {
    const stopped = run("Refresh the news", [step("Look for new files"), priced[2], step("Check the ranking", { status: "failed" })], { status: "failed" });
    expect(lines("news", stopped)).toMatchObject({ embed: "drops the noise", read: "one call per headline" });
  });
  it("a refused edit stops at the guardrail", () => {
    const refused = run("Set Gold to 90.00%", [step("Check the edit", { status: "refused", detail: "not enough cash" })], { status: "refused" });
    expect(strip("news", refused).find((s) => s.id === "allowed")).toMatchObject({ line: "refused", state: "failed" });
    expect(lines("news", refused)).toMatchObject({ rank: "not reached", test: "not reached" });
  });
  it("dims neither lane when the page opens", () => {
    expect(strip("news", run("Open the portfolio", [step("Load saved market data"), step("Set the units"), ...priced])).some((s) => s.off)).toBe(false);
  });
});
