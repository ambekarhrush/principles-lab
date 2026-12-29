import { describe, expect, it } from "vitest";
import type { Run, Step } from "./desk";
import type { Exchange } from "./exchanges";
import { ledger } from "./ledger";

const split = { cached: 100, new: 50, thinking: 20, answer: 30 };
const exchange = (over: Partial<Exchange> = {}): Exchange =>
  ({ title: "Request 1", sent: "", received: "", ok: true, note: "", ms: 1, tokens: 200, cost: 0.001, split, ...over });
const ai = (exchanges: Exchange[], model = "test-model"): Step =>
  ({ id: 1, title: "Ask the model", kind: "ai", status: "ok", detail: "", ms: 1, facts: [["Model", model]], checks: [], exchanges });
const run = (action: string, steps: Step[]): Run => ({ action, started: "", status: "ok", summary: "", ms: 1, ai_calls: 0, steps });

describe("the ledger", () => {
  it("adds up every action, newest first", () => {
    const { rows, total } = ledger([
      { run: run("Set Gold to 2.00%", []) },
      { run: run("Ask: Why?", [ai([exchange()]), ai([exchange({ tokens: 300, split: { ...split, new: 150 } })])]) },
    ]);
    expect(rows.map((r) => [r.action, r.model, r.calls, r.tokens])).toEqual([["Ask: Why?", "test-model", 2, 500], ["Set Gold to 2.00%", null, 0, 0]]);
    expect(rows[0].split).toEqual({ cached: 200, new: 200, thinking: 40, answer: 60 });
    expect(total).toMatchObject({ calls: 2, tokens: 500, unknown: false, running: false });
    expect(total.cost).toBeCloseTo(0.002);
  });
  it("leaves out the run that was already on the server, and what a recorded answer once cost", () => {
    const { rows, total } = ledger([
      { run: run("Refresh the news", [ai([exchange()])]), opened: true },
      { run: run("Ask: Why?", []), replay: run("Ask: Why?", [ai([exchange()])]) },
    ]);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ calls: 0, tokens: 0, replayed: true });
    expect(total.cost).toBe(0);
  });
  it("does not call an action free while it is asking, after contact was lost, or without a bill", () => {
    const one = (step: Partial<Step>) => ledger([{ run: run("Ask: Why?", [ai([exchange()]), { ...ai([]), ...step }]) }]).rows[0];
    expect(one({ status: "running", facts: [] })).toMatchObject({ calls: 1, running: true, unknown: false, model: "test-model" });
    expect(one({ status: "failed", facts: [] })).toMatchObject({ calls: 1, running: false, unknown: true }); // the page lost contact
    expect(one({ status: "refused", facts: [] })).toMatchObject({ calls: 1, running: false, unknown: false }); // out of time: nothing was sent
    expect(one({ exchanges: [exchange({ tokens: 0, cost: 0, split: null })] })).toMatchObject({ calls: 2, unknown: true });
    expect(ledger([{ run: run("Set Gold to 2.00%", [{ ...ai([]), kind: "check", status: "failed" }]) }]).rows[0].unknown).toBe(false);
  });
  it("counts a refused reply in full: it was paid for", () => {
    const { total } = ledger([{ run: run("Refresh the news", [ai([exchange({ ok: false }), exchange()])]) }]);
    expect(total).toMatchObject({ calls: 2, tokens: 400, unknown: false });
  });
  it("does not split tokens the service did not split, nor call a lost request free", () => {
    const { rows, total } = ledger([{ run: run("Ask: Why?", [ai([exchange({ split: undefined }), exchange({ ok: false, tokens: 0, cost: 0, split: null })])]) }]);
    expect(ledger([{ run: run("Ask: Why?", [ai([exchange(), exchange({ ok: false, tokens: 0, cost: 0, split: null })])]) }]).total.split).toEqual(split);
    expect(rows[0]).toMatchObject({ split: null, tokens: 200, calls: 2, unknown: true });
    expect(total).toMatchObject({ split: null, unknown: true });
  });
  it("names the model without its settings, and each one once", () => {
    const { rows } = ledger([{ run: run("Refresh the news", [ai([exchange()], "test-model, thinking on"), ai([exchange()]), ai([exchange()], "other-model"), ai([], "never-asked")]) }]);
    expect(rows[0].model).toBe("test-model, other-model");
  });
  it("starts at nothing", () => {
    expect(ledger([])).toEqual({ rows: [], total: { calls: 0, tokens: 0, cost: 0, unknown: false, running: false, split: { cached: 0, new: 0, thinking: 0, answer: 0 } } });
  });
});
