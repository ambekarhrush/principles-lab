// What every action on this page cost, added up from the requests the server recorded (P17).
import type { Run, Step } from "./desk";
import type { Exchange, Split } from "./exchanges";

/** One recorded run. `opened`: it was already on the server when the page loaded, so it is not this
    reader's. `replay`: the saved run shown in its place, which was paid for earlier. */
export interface Recorded { run: Run; question?: boolean; opened?: boolean; replay?: Run }

export interface Spent {
  calls: number;
  tokens: number;
  cost: number;
  /** Part of the cost is not known: a request came back without a bill, or contact was lost. */
  unknown: boolean;
  /** A request is out now, and is not in the figures yet. */
  running: boolean;
  /** Null when the service did not say which kind some of the tokens were. */
  split: Split | null;
}
export interface Row extends Spent { action: string; model: string | null; replayed: boolean }

const NOTHING: Split = { cached: 0, new: 0, thinking: 0, answer: 0 };
const plus = (a: Split | null, b: Split | null): Split | null =>
  a && b && { cached: a.cached + b.cached, new: a.new + b.new, thinking: a.thinking + b.thinking, answer: a.answer + b.answer };
const NO_COST: Spent = { calls: 0, tokens: 0, cost: 0, unknown: false, running: false, split: NOTHING };
const sum = (all: Spent[]): Spent => all.reduce<Spent>((a, b) => ({
  calls: a.calls + b.calls, tokens: a.tokens + b.tokens, cost: a.cost + b.cost, unknown: a.unknown || b.unknown, running: a.running || b.running, split: plus(a.split, b.split),
}), NO_COST);

const one = (e: Exchange): Spent =>
  ({ calls: 1, tokens: e.tokens, cost: e.cost, unknown: !e.tokens, running: false, split: e.split ?? (e.tokens ? null : NOTHING) });

/** One step. The server lists its requests when it ends, so until then, or if contact was lost, a step
    that asks a model has none to show although it may have sent some. */
const ofStep = (s: Step): Spent => {
  const silent = s.kind === "ai" && !s.exchanges?.length;
  return sum([...(s.exchanges ?? []).map(one), { ...NO_COST, running: silent && s.status === "running", unknown: silent && s.status === "failed" }]);
};

/** "deepseek-flash, thinking on" -> "deepseek-flash" */
function models(run: Run): string | null {
  const used = run.steps.filter((s) => s.exchanges?.length).flatMap((s) => s.facts.filter(([name]) => name === "Model").map(([, m]) => m.split(",")[0]));
  return [...new Set(used)].join(", ") || null;
}

export function ledger(runs: Recorded[]): { rows: Row[]; total: Spent } {
  const rows = runs.filter((r) => !r.opened).map(({ run, replay }): Row => ({
    ...sum(run.steps.map(ofStep)), action: run.action, model: models(run), replayed: !!replay,
  }));
  return { rows: rows.toReversed(), total: sum(rows) };
}
