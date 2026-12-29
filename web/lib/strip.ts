// The mechanism strip: the stages of each page's system, and what the last run did in each. The
// words describe the design; every time, count and result comes from a step the server recorded (P17).
import type { Run, Step } from "./desk";
import { replied } from "./exchanges";
import { duration, plural } from "./format";

export type PageName = "ask" | "news";
/** What does the work: ordinary code, a check in code, the paid model, or the small local one. */
export type Worker = "code" | "guard" | "ai" | "local";
export interface Stage {
  id: string;
  worker: Worker;
  name: string;
  /** The engineer's name for it. */
  term: string;
  about: string;
  /** Shown until a run has used it: what it is for, never a result. */
  idle: string;
}

const stage = (id: string, worker: Worker, name: string, idle: string, term: string, about: string): Stage => ({ id, worker, name, idle, term, about });

export const STAGES: Record<PageName, Stage[]> = {
  ask: [
    stage("q", "code", "Question", "yours", "User prompt", "Your question, about one frozen copy of the portfolio, so an edit made meanwhile cannot mix two versions."),
    stage("ctx", "code", "Context", "rules and tools", "Context engineering", "The model gets its rules, a list of nine tools and, as background, any earlier answers. It gets no other portfolio figures, and has to look every number up again, so each one has a source."),
    stage("llm", "ai", "LLM", "chooses the tools", "Agent loop", "The model decides which tools it needs, reads the results, and either calls more or writes the answer. Choosing its own steps is what makes this an agent."),
    stage("tools", "code", "Tools", "nine, read-only", "Tool calling and RAG", "Nine read-only tools fetch figures. Two search by meaning as well as words: one the headlines, one the project's method notes (RAG). None can change the portfolio."),
    stage("num", "guard", "Guardrail", "checks every number", "Grounding check", "Code compares each number, sign and quote with the tool result it cites. This is not a second AI giving an opinion."),
    stage("fix", "ai", "Self-correction", "one retry", "Self-correction loop", "If a number fails, the model is told which one and why, and gets one more try."),
    stage("out", "code", "Answer", "cited or flagged", "Cited output", "Every number that was looked up links to its source. If one still fails the check, the answer is shown with a warning."),
  ],
  news: [
    stage("ingest", "code", "Ingest", "from GDELT", "Data ingestion", "Code downloads the newest world news files from GDELT, one for every 15 minutes. No AI yet."),
    stage("embed", "local", "Embedding filter", "drops the noise", "Embeddings, on this computer", "A small local model, bge-small, turns each headline into numbers that capture its meaning. Only those close to known market-moving examples go on, so nothing is paid to read sport and gossip."),
    stage("read", "ai", "LLM readers", "one call per headline", "Parallel LLM calls, structured output", "Up to 32 headlines are read at once, each in its own call, so none influences another. The reply has a fixed format: what moves, which way, how hard, and the words that say so. The model never sees the portfolio."),
    stage("schema", "guard", "Guardrail", "one retry", "Schema and quote check", "Code refuses a reply with an unknown market, a missing field, or quoted words that are not in the headline. After one retry the headline is set aside."),
    stage("edit", "code", "Weight change", "click a weight", "User input", "You set a new weight and cash pays for it, so the total stays the same."),
    stage("allowed", "guard", "Guardrail", "enough cash?", "Input check", "An edit that needs more cash than there is gets refused, with the reason."),
    stage("price", "code", "Reprice", "every holding", "Deterministic code", "Every holding is valued again. The same input always gives the same result."),
    stage("rank", "code", "Rank", "by effect and freshness", "Deterministic scoring, no tokens", "The model read each headline as a set of market moves. Code works out what they would do to every holding, and ranks by net effect and freshness. An edit uses the same readings, so the model is not asked again and it costs nothing."),
    stage("test", "guard", "Tests", "before you see it", "Runtime tests", "Holdings with a market price, the effects on them and every score are worked out a second way and must agree. If a check fails, the old screen stays."),
  ],
};
/** The two ways into the ranking: reading new headlines, and changing the portfolio. */
export const READING = ["ingest", "embed", "read", "schema"], CHANGING = ["edit", "allowed", "price"];

const STEPS: Record<PageName, [title: RegExp, stage: string][]> = {
  ask: [
    [/^Hold the screen still$/, "ctx"], [/^(Ask the model|Give the model the results|Ask for the verdict)$/, "llm"], [/^T\d+ · /, "tools"],
    [/^Check the (numbers and quotes|correction)$/, "num"], [/^Ask for a correction$/, "fix"],
  ],
  news: [
    [/^(Look for new files|Fetch the headlines)$/, "ingest"], [/^Keep what could matter$/, "embed"], [/^Read each new story$/, "read"],
    [/^Check the edit$/, "allowed"],
    [/^(Move the cash|Set the units|Load saved market data|Reuse the last quotes|Fetch quotes|Check them against saved closes|Reprice the portfolio)$/, "price"],
    [/^(Measure the shocks|Rank the headlines)$/, "rank"], [/^Check the (result|records|ranking)$/, "test"],
  ],
};
/** The stage a recorded step belongs to, by the title the server gave it. */
export const stageOf = (page: PageName, title: string): string | null => STEPS[page].find(([is]) => is.test(title))?.[1] ?? null;

export interface Shown extends Stage {
  state: "idle" | "running" | "ok" | "failed";
  line: string;
  /** The last action did not use it. */
  off: boolean;
  /** The step to open for the whole record, if one step stands behind this stage. */
  step: number | null;
}

/** Every stage with what `run` did in it. `outcome` is the status of the answer, for a question. */
export function strip(page: PageName, run: Run | undefined, outcome?: string): Shown[] {
  const did = new Map<string, Step[]>();
  for (const s of run?.steps ?? []) {
    const id = stageOf(page, s.title);
    if (id) did.set(id, [...(did.get(id) ?? []), s]);
  }
  // These two have no step of their own: the check is made inside the reading, and the edit is what was checked.
  const read = did.get("read"), edit = did.get("allowed");
  if (read?.some((s) => s.exchanges?.some(replied))) did.set("schema", read);
  if (edit) did.set("edit", edit);

  // Which lane the action took. Opening the page is nobody's action, so it dims nothing.
  const ran = (title: string) => !!run?.steps.some((s) => s.title === title), opening = ran("Set the units");
  const way = opening ? null : edit ? CHANGING : READING.some((id) => did.has(id)) ? READING : did.has("price") ? ["price"] : null;
  const ended = !!run && run.status !== "running", stopped = ended && run.status !== "ok";
  const last = Math.max(...STAGES[page].map((s, at) => did.has(s.id) ? at : -1));
  return STAGES[page].map((s, at): Shown => {
    const steps = did.get(s.id) ?? [];
    // Newer quotes were looked for and there were none, so nothing was repriced.
    const same = s.id === "price" && !!steps.length && steps.every((x) => x.status === "ok") && !ran("Reprice the portfolio");
    const otherLane = !!way && !way.includes(s.id) && [...READING, ...CHANGING].includes(s.id);
    const off = s.id !== "q" && s.id !== "out" && !opening && (same ? ended : !steps.length && (otherLane || (ended && !stopped)));
    const here = { ...s, off, step: steps.at(-1)?.id ?? null };
    if (same) return { ...here, state: "idle", line: ended ? "not needed" : "" };
    if (!run || (off && page === "news")) return { ...here, state: "idle", line: s.idle };
    if (s.id === "q") return { ...here, state: "ok", line: run.action.replace(/^Ask: /, "") };
    if (s.id === "out") {
      if (stopped) return { ...here, state: "failed", line: "no answer" };
      return ended && outcome ? { ...here, state: outcome === "verified" ? "ok" : "failed", line: outcome } : { ...here, state: "idle", line: "" };
    }
    if (!steps.length) {
      const line = !ended ? "" : s.id === "tools" ? "not used" : stopped && (page === "ask" || at > last) ? "not reached" : s.id === "fix" ? "not needed" : s.idle;
      return { ...here, state: "idle", line };
    }
    if (steps.at(-1)!.status === "running") return { ...here, state: "running", line: "running" };
    // An answer stands without its verdict line, so a request for that line alone cannot fail the stage.
    const main = steps.filter((x) => x.title !== "Ask for the verdict").at(-1);
    const bad = !!main && main.status !== "ok" && s.id !== "tools"; // a question goes on after a tool error
    return { ...here, state: bad ? "failed" : "ok", line: words(s.id, steps, run) };
  });
}

/** What one stage did, in a few words, from its steps. */
function words(id: string, steps: Step[], run: Run): string {
  const took = duration(steps.reduce((sum, s) => sum + s.ms, 0)), last = steps.at(-1)!;
  const passes = (checks: Step["checks"]) => `${checks.filter((c) => c.passed).length} of ${checks.length}`;
  switch (id) {
    case "llm": { // the last step may have run out of time before it sent anything
      const sent = steps.flatMap((s) => s.exchanges ?? []).length;
      return sent ? `${plural(sent, "call")} · ${took}` : took;
    }
    case "tools": {
      const names = steps.map((s) => s.title.split(" · ")[1]);
      const times = (name: string) => names.filter((n) => n === name).length;
      return [...new Set(names)].map((name) => times(name) > 1 ? `${name} ×${times(name)}` : name).join(", ");
    }
    case "num": return last.checks.length ? `${passes(last.checks)} match` : "no numbers";
    case "ingest": case "read": return last.detail || took;
    case "embed": return last.detail.replace(/^([\d,]+) new stories to read, from ([\d,]+) headlines$/, "$1 of $2 kept") || took;
    case "schema": {
      const replies = steps.flatMap((s) => s.exchanges ?? []).filter(replied);
      return `${replies.filter((e) => e.ok).length} of ${plural(replies.length, "reply", "replies")} accepted`;
    }
    case "edit": return run.action.replace(/^Set /, "");
    case "allowed": return last.status === "ok" ? "passed" : "refused";
    case "price": case "rank": {
      const what = /^[\d,]+ (?:holdings?|headlines?)\b/.exec(last.detail)?.[0];
      return what ? `${what} · ${took}` : took;
    }
    case "test": return `${passes(steps.flatMap((s) => s.checks))} passed`;
    default: return took;
  }
}
