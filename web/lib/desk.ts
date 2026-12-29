// What the dashboard's server sends (plab/desk.py, plab/runlog.py, api/live.py), and the few pure
// functions the page needs to show it. The news has its own file, news.ts, and requests to a model
// have theirs, exchanges.ts. No portfolio maths here: values, weights and changes are the server's;
// the page sorts, filters and formats them. The one exception is cashLeft, a preview while a
// slider is being dragged; the server's own figure replaces it on release.

import type { Exchange } from "./exchanges";
import type { News } from "./news";

export type Kind = "data" | "maths" | "check" | "ai";
export type Status = "running" | "ok" | "refused" | "failed";

export interface Step {
  id: number;
  title: string;
  kind: Kind;
  status: Status;
  detail: string;
  ms: number;
  facts: [string, string][];
  checks: { name: string; found: string; passed: boolean }[];
  /** Only for a step that calls a model: the instructions that every request carried. */
  prompt?: string;
  /** One for each request to a model. */
  exchanges?: Exchange[];
  /** Only for a tool the model called: its whole result, as the model received it. */
  output?: string;
}

/** One action, as the server recorded it. `ms` and `ai_calls` are null until the run has ended. */
export interface Run {
  action: string;
  started: string;
  status: Status;
  summary: string;
  ms: number | null;
  ai_calls: number | null;
  steps: Step[];
  /** When it ran, if this is a saved run shown because the model could not be reached (P17). */
  recorded?: string;
}

export interface Input {
  label: string;
  value: number;
  unit: string;
  kind: "real" | "assumed";
  source: string;
  as_of: string | null;
}

export interface Holding {
  id: string;
  name: string;
  asset_class: string;
  units: number;
  value: number;
  weight: number;
  exposure: number;
  exposure_to: string;
  day_change: number | null;
  day_return: number | null;
  method: string;
  confidence: "high" | "medium" | "low";
  terms: "real" | "invented";
  inputs: Input[];
  steps: string[];
  cash: boolean;
  edited: boolean;
}

export interface AssetClass { asset_class: string; value: number; weight: number }
export interface Candidate { id: string; name: string; asset_class: string }

export interface Portfolio {
  version: number;
  as_of: string;
  compared_with: string | null;
  snapshot: string;
  total: number;
  day_change: number | null;
  day_return: number | null;
  cash: number;
  market_priced: number;
  classes: AssetClass[];
  rows: Holding[];
  available: Candidate[];
  edited: boolean;
  warnings: string[];
}

/** `news` is left out by a server that has none to rank; the page then shows no news column. */
export interface Payload { run: Run; portfolio: Portfolio; news?: News | null }

/** The lines of an action's stream. */
export type Line =
  | { type: "step"; action: string; started: string; step: Step }
  | ({ type: "done" } & Payload);

/**
 * Add one announced step to the run on screen. The server announces a step twice, when it starts
 * and when it ends, so the second replaces the first.
 */
export function withStep(run: Run | null, line: { action: string; started: string; step: Step }): Run {
  const steps = (run?.steps ?? []).filter((s) => s.id !== line.step.id);
  return {
    action: line.action, started: line.started, status: "running", summary: "", ms: null, ai_calls: null,
    steps: [...steps, line.step].sort((a, b) => a.id - b.id),
  };
}

const stopped = (thing: { status: Status }) => thing.status === "refused" || thing.status === "failed";

/**
 * The step that ended a run early, if one did. A failed step is not always the end: a question goes
 * on after a tool error or a wrong first draft. What ends a run is its last step, or else a reason
 * given outside every step, which the server puts in the summary.
 */
export function stoppedStep(run: Run): Step | undefined {
  const last = run.steps.at(-1);
  return stopped(run) && !run.summary && last && stopped(last) ? last : undefined;
}

/** Why a run did not go through, in the server's words; null if it did. */
export function reasonOf(run: Run): string | null {
  if (!stopped(run)) return null;
  return run.summary || stoppedStep(run)?.detail || "the server did not say why; its log has the detail";
}

/**
 * The step to open first: what stopped the run, or else where a model was used, or else the last. A
 * question uses a model in several steps, so there it is the last one: the step running now, and
 * at the end the check of the answer.
 */
export function mainStep(run: Run, question = false): Step | undefined {
  const stop = stoppedStep(run);
  if (stop) return stop;
  const main = !question ? run.steps.find((s) => s.exchanges?.length)
    : run.status === "running" ? undefined : run.steps.findLast((s) => s.kind === "check");
  return main ?? run.steps.at(-1);
}

/** A run whose stream broke off: the page does not know how it ended, so nothing stays "running". */
export const cutOff = (run: Run): Run => ({
  ...run, status: "failed",
  steps: run.steps.map((s) => s.status === "running" ? { ...s, status: "failed", detail: "the page lost contact with the server during this step" } : s),
  summary: run.steps.some((s) => s.status === "running") ? "" : "the page lost contact with the server",
});

/**
 * A typed percentage as the share the server expects: "8.5%" -> 0.085. Null if it is not a number.
 * The range is not checked here: the server refuses 140% itself, and says why.
 */
export function parseWeight(text: string): number | null {
  const cleaned = text.trim().replace(/\s*%$/, "").replace(/^[−–]/, "-");
  return /^-?(\d+\.?\d*|\.\d+)$/.test(cleaned) ? Number(cleaned) / 100 : null;
}

/** The cash that would be left at a new weight, while it is still being chosen: cash pays for it. */
export const cashLeft = (cash: number, now: number, wanted: number): number => cash + now - wanted;

/** The most a weight can be, in percent: all the cash spent on it, rounded down to a step of 0.05. */
export const mostWeight = (cash: number, now: number): number => Math.max(0.05, Math.floor(Math.max(0, cash + now) * 2000 + 1e-6) / 20);

/**
 * Split a line of working into the sum and its answer, so answers can line up on the right:
 * "Business: $0.4m × 9.27 = $3.7m" -> ["Business: $0.4m × 9.27", "$3.7m"].
 */
export function splitStep(step: string): [work: string, answer: string | null] {
  const at = step.lastIndexOf(" = ");
  const [work, answer] = at > 0 ? [step.slice(0, at), step.slice(at + 3)] : [step, null];
  const price = answer === null ? work.match(/^(Latest close of [^:]+): (\$[\d,.]+)$/) : null;
  const [w, a] = price ? [price[1], price[2]] : [work, answer];
  return [w.charAt(0).toUpperCase() + w.slice(1), a];
}

export type SortKey =
  | "name" | "asset_class" | "weight" | "value" | "day_return";
export interface Sort { key: SortKey; down: boolean }

/** Sorted copy; no sort keeps the server's order (by asset class). Missing figures go last. */
export function sortRows(rows: Holding[], sort: Sort | null): Holding[] {
  if (!sort) return rows;
  const of = (r: Holding) => r[sort.key];
  return [...rows].sort((a, b) => {
    const x = of(a), y = of(b);
    if (x === null || y === null) return Number(x === null) - Number(y === null);
    const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
    return sort.down ? -order : order;
  });
}

/** First click sorts (figures from the largest), the second reverses, the third restores the order. */
export function nextSort(now: Sort | null, key: SortKey): Sort | null {
  const first = !["name", "asset_class"].includes(key);
  if (now?.key !== key) return { key, down: first };
  return now.down === first ? { key, down: !first } : null;
}
