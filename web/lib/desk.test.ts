import { describe, expect, it } from "vitest";
import {
  mainStep, nextSort, parseWeight, reasonOf, sortRows, splitStep, withStep, type Holding, type Run, type Step,
} from "./desk";

const step = (id: number, over: Partial<Step> = {}): Step =>
  ({ id, title: `Step ${id}`, kind: "check", status: "ok", detail: "", ms: 0.1, facts: [], checks: [], ...over });
const run = (over: Partial<Run>): Run =>
  ({ action: "Test", started: "", status: "ok", summary: "", ms: 1, ai_calls: 0, steps: [], ...over });

describe("a run", () => {
  it("replaces a started step with its finished record", () => {
    const at = { action: "Test", started: "t" };
    let r = withStep(null, { ...at, step: step(1, { status: "running" }) });
    r = withStep(r, { ...at, step: step(1) });
    r = withStep(r, { ...at, step: step(2, { status: "running" }) });
    expect(r.steps.map((s) => [s.id, s.status])).toEqual([[1, "ok"], [2, "running"]]);
    expect(r.status).toBe("running");
    expect(r.ms).toBeNull(); // the total is the server's, never added up here
  });

  it("gives the reason and opens the step that stopped it", () => {
    const refused = run({ status: "refused", steps: [step(1, { status: "refused", detail: "not enough cash" })] });
    expect(reasonOf(refused)).toBe("not enough cash");
    expect(reasonOf({ ...refused, steps: [], summary: "no news reader" })).toBe("no news reader");
    expect(mainStep(refused)?.id).toBe(1);
    const ok = run({ steps: [step(1), step(2)] });
    expect(reasonOf(ok)).toBeNull();
    expect(mainStep(ok)?.id).toBe(2);
    expect(mainStep(run({}))).toBeUndefined();
  });

  it("opens the step that used a model, unless something stopped the run", () => {
    const read = step(1, { exchanges: [{ title: "", sent: "", received: "", ok: true, note: "", ms: 1, tokens: 1, cost: 0 }] });
    expect(mainStep(run({ steps: [read, step(2)] }))?.id).toBe(1);
    expect(mainStep(run({ steps: [step(1, { exchanges: [] }), step(2)] }))?.id).toBe(2);
    expect(mainStep(run({ status: "refused", steps: [read, step(2, { status: "refused" })] }))?.id).toBe(2);
  });
});

describe("parseWeight", () => {
  it("reads a percentage as a share", () => {
    expect(parseWeight("8")).toBe(0.08);
    expect(parseWeight(" 8.5 % ")).toBe(0.085);
    expect(parseWeight(".5")).toBe(0.005);
    expect(parseWeight("0")).toBe(0);
  });
  it("passes an impossible weight on, for the server to refuse", () => {
    expect(parseWeight("140")).toBe(1.4);
    expect(parseWeight("-1")).toBe(-0.01);
  });
  it("rejects what is not a number", () => {
    for (const bad of ["", "%", "abc", "8,5", "1e3", "."]) expect(parseWeight(bad)).toBeNull();
  });
});

describe("splitStep", () => {
  it("separates the sum from its answer", () => {
    expect(splitStep("$240,000.00 ÷ 6.00% = $4.00m")).toEqual(["$240,000.00 ÷ 6.00%", "$4.00m"]);
    expect(splitStep("Latest close of SPY: $740.23")).toEqual(["Latest close of SPY", "$740.23"]);
  });
  it("leaves a line without an answer whole", () => {
    expect(splitStep("the S&P 500 at 7,436.61, strike 7,000.00")).toEqual(["The S&P 500 at 7,436.61, strike 7,000.00", null]);
  });
});

describe("sorting", () => {
  const row = (name: string, day_return: number | null) => ({ name, day_return }) as Holding;
  const rows = [row("B", 0.01), row("A", null), row("C", -0.02)];
  const names = (r: Holding[]) => r.map((x) => x.name).join("");

  it("sorts figures and words, with missing figures last either way", () => {
    expect(names(sortRows(rows, { key: "day_return", down: true }))).toBe("BCA");
    expect(names(sortRows(rows, { key: "day_return", down: false }))).toBe("CBA");
    expect(names(sortRows(rows, { key: "name", down: false }))).toBe("ABC");
    expect(sortRows(rows, null)).toBe(rows);
  });

  it("cycles: sorted, reversed, original order", () => {
    const one = nextSort(null, "value"), two = nextSort(one, "value");
    expect(one).toEqual({ key: "value", down: true });
    expect(two).toEqual({ key: "value", down: false });
    expect(nextSort(two, "value")).toBeNull();
    expect(nextSort(two, "name")).toEqual({ key: "name", down: false });
  });
});
