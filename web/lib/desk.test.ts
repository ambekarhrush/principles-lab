import { describe, expect, it } from "vitest";
import {
  cashLeft, cutOff, mainStep, mostWeight, nextSort, parseWeight, reasonOf, sortRows, splitStep, stoppedStep, withStep, type Holding, type Run, type Step,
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

describe("a question's run", () => {
  const toolError = step(1, { status: "failed", detail: "no such holding" });

  it("goes on after a failed step, so that step is not why it stopped", () => {
    expect(reasonOf(run({ steps: [toolError, step(2)] }))).toBeNull();
    const refused = run({ status: "refused", steps: [toolError, step(2, { status: "refused", detail: "no key" })] });
    expect(reasonOf(refused)).toBe("no key");
    expect(stoppedStep(refused)?.id).toBe(2);
    const outside = run({ status: "refused", summary: "too many rounds", steps: [toolError] });
    expect(reasonOf(outside)).toBe("too many rounds");
    expect(stoppedStep(outside)).toBeUndefined();
    const unknown = run({ status: "failed", steps: [toolError, step(2)] });
    expect(reasonOf(unknown)).toContain("did not say why"); // and does not blame the tool
  });

  it("opens its latest step, not the first one that used a model", () => {
    const asked = step(1, { exchanges: [{ title: "", sent: "", received: "", ok: true, note: "", ms: 1, tokens: 1, cost: 0 }] });
    expect(mainStep(run({ status: "running", steps: [asked, step(2, { status: "running" })] }), true)?.id).toBe(2);
    expect(mainStep(run({ steps: [asked, toolError, step(3)] }), true)?.id).toBe(3);
    // At the end that is the check, also when the verdict line was asked for after it.
    expect(mainStep(run({ steps: [asked, step(2, { kind: "check" }), step(3, { kind: "ai" })] }), true)?.id).toBe(2);
  });

  it("is not left running when its stream breaks off", () => {
    const cut = cutOff(run({ status: "running", ms: null, steps: [step(1), step(2, { status: "running" })] }));
    expect(cut.steps.map((s) => s.status)).toEqual(["ok", "failed"]);
    expect(reasonOf(cut)).toContain("lost contact");
    expect(reasonOf(cutOff(run({ status: "running", steps: [step(1)] })))).toContain("lost contact");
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

describe("choosing a weight", () => {
  it("shows the cash that would be left", () => {
    expect(cashLeft(0.05, 0.06, 0.02)).toBeCloseTo(0.09);
    expect(cashLeft(0.05, 0, 0.07)).toBeCloseTo(-0.02); // the server refuses it, and says why
  });
  it("ends the slider where the cash ends, on a step of 0.05", () => {
    expect(mostWeight(0.0498, 0.0027)).toBe(5.25);
    expect(mostWeight(0.05, 0.06)).toBe(11); // 0.05 + 0.06 is a hair under 0.11 in binary
    expect(mostWeight(0, 0)).toBe(0.05); // a slider needs some length
  });
});
