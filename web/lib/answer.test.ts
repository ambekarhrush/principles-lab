import { describe, expect, it } from "vitest";
import { amount, checkWords, draftFaults, faultWords, outOfDate, sentence, stepOf, type Answer } from "./answer";
import type { Run, Step } from "./desk";

const answer = (over: Partial<Answer> = {}): Answer => ({
  id: "a1", question: "Q", text: "A", status: "verified", verdict: null, numbers: [], issues: [], calls: [],
  version: 3, news_as_of: "t1", as_of: "2000-01-03", model: "m", seconds: 1, tokens: 1, cost: 0, retried: false, ...over,
});
const call = (tool: string) => ({ id: "T1", tool, inputs: {}, error: null });
const number = (text: string) => ({ text, citation: "T1", source: "Gold, weight" });
const issue = (number: string) => ({ number, sentence: "", reason: "uncited" });
const step = (id: number, title: string, over: Partial<Step> = {}): Step =>
  ({ id, title, kind: "check", status: "ok", detail: "", ms: 1, facts: [], checks: [], ...over });
const run = (steps: Step[]): Run => ({ action: "Ask: Q", started: "", status: "ok", summary: "", ms: 1, ai_calls: 1, steps });

describe("outOfDate", () => {
  it("compares the portfolio always, and the headlines only if a news tool was used", () => {
    expect(outOfDate(answer(), 3, "t1")).toBeNull();
    expect(outOfDate(answer(), 4, "t1")).toBe("an earlier portfolio");
    expect(outOfDate(answer({ calls: [call("get_holdings")] }), 3, "t2")).toBeNull();
    expect(outOfDate(answer({ calls: [call("search_news")] }), 3, "t2")).toBe("older headlines");
    expect(outOfDate(answer({ calls: [call("get_last_change")] }), 4, "t2")).toBe("an earlier portfolio and older headlines");
  });
  it("does not judge the headlines when the page has none", () => {
    expect(outOfDate(answer({ calls: [call("search_news")] }), 3, undefined)).toBeNull();
  });
});

describe("checkWords", () => {
  it("counts what matched, out of everything that was checked", () => {
    expect(checkWords(answer({ numbers: [number("1%"), number("2%")] }))).toBe("2 of 2 numbers match their source");
    expect(checkWords(answer({ numbers: [number("1%")] }))).toBe("1 of 1 number matches its source");
    expect(checkWords(answer({ numbers: [number("1%")], issues: [issue("3%")] }))).toBe("1 of 2 numbers matches its source");
    expect(checkWords(answer({ numbers: [number("1%"), number("“four words of it”")] }))).toBe("2 of 2 numbers and quotes match their source");
    expect(checkWords(answer())).toBe("The check found no numbers in this answer");
  });
});

describe("amount", () => {
  it("speaks of quotes only if there are any", () => {
    expect(amount(["1%"])).toBe("1 number");
    expect(amount(["1%", "2%"])).toBe("2 numbers");
    expect(amount(["“some quoted words here”"])).toBe("1 quote");
    expect(amount(["1%", '"quoted"'])).toBe("2 numbers and quotes");
  });
});

describe("reasons", () => {
  it("are plain words, or else the server's own", () => {
    expect(faultWords("uncited")).toBe("has no source beside it");
    expect(faultWords("cites T9, which was never called")).toBe("(cites T9, which was never called)");
    expect([sentence("no key"), sentence("Wait."), sentence("")]).toEqual(["No key.", "Wait.", "."]);
  });
});

describe("draftFaults", () => {
  it("lists what failed in the first check only", () => {
    const failed = { name: "1%", found: "not in cited tools", passed: false };
    const first = step(5, "Check the numbers and quotes", { status: "failed", checks: [failed, { ...failed, passed: true }] });
    expect(draftFaults(run([first, step(7, "Check the correction", { checks: [] })]))).toEqual(["1%"]);
    expect(draftFaults(run([step(5, "Check", {})]))).toEqual([]);
    expect(draftFaults(undefined)).toEqual([]);
  });
});

describe("stepOf", () => {
  it("finds a tool's step by its whole id", () => {
    const steps = [step(3, "T1 · get_holdings"), step(4, "T10 · get_exposure")];
    expect(stepOf(run(steps), "T10")).toBe(4);
    expect(stepOf(run(steps), "T1")).toBe(3);
    expect(stepOf(run(steps), "T2")).toBeNull();
    expect(stepOf(undefined, "T1")).toBeNull();
  });
});

it("does not take T10 for T1", () => {
  const steps = [step(3, "T10 · get_holdings"), step(4, "T1 · get_exposure")];
  expect(stepOf({ action: "", started: "", status: "ok", summary: "", ms: 1, ai_calls: 1, steps }, "T1")).toBe(4);
});
