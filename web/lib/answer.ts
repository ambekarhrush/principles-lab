// What the agent answered (agent/desk_agent.py), and the pure functions that put its checks in words.
// The page never judges an answer itself: it repeats what the server's check found (P11).
import type { Run } from "./desk";

export interface Answer {
  id: string;
  question: string;
  /** Light markdown from a model: only ever shown through answerBlocks. */
  text: string;
  status: "verified" | "flagged" | "incomplete";
  verdict: "yes" | "no" | "answered" | "declined" | "tool error" | null;
  /** Every number and quotation that matched, in reading order, and what it matched. */
  numbers: { text: string; citation: string; source: string }[];
  /** Numbers that only repeat the question. Nothing confirms them. */
  repeated?: string[];
  issues: { number: string; sentence: string; reason: string }[];
  calls: { id: string; tool: string; inputs: Record<string, unknown>; error: string | null }[];
  /** The portfolio and the headlines the answer is about. */
  version: number;
  news_as_of: string;
  as_of: string;
  model: string;
  seconds: number;
  tokens: number;
  cost: number;
  /** The first draft failed the check, so the model was asked once more. */
  retried: boolean;
}

/** An answer kept for when the model cannot be reached, given only if it fits this screen (P17). */
export interface Saved { recorded: string; run: Run; answer: Answer }

/** The lines of a question's stream. The answer is null if the run was refused or failed. */
export type AskLine =
  | { type: "step"; action: string; started: string; step: Run["steps"][number] }
  | { type: "answer"; run: Run; answer: Answer | null; recorded?: Saved | null };

export const MAX_QUESTION = 500;
/** The tools whose results change with the headlines (NEWS_TOOLS in plab/desk_tools.py). */
const NEWS_TOOLS = ["get_ranked_news", "explain_rank", "search_news", "get_last_change"];

/** What an answer is about that is no longer on screen, or null if it is up to date. */
export function outOfDate(answer: Answer, version: number, newsAsOf: string | undefined): string | null {
  const older = [
    ...(answer.version !== version ? ["an earlier portfolio"] : []),
    ...(newsAsOf && answer.news_as_of !== newsAsOf && answer.calls.some((c) => NEWS_TOOLS.includes(c.tool)) ? ["older headlines"] : []),
  ];
  return older.length ? older.join(" and ") : null;
}

/** The server's reasons are phrases, "no key"; on their own line they read as sentences. */
export const sentence = (reason: string): string =>
  reason.charAt(0).toUpperCase() + reason.slice(1) + (/[.!?]$/.test(reason) ? "" : ".");

const isQuote = (text: string) => /^["“]/.test(text);

/** What was checked, by name: "2 numbers", "1 quote", "3 numbers and quotes". */
export function amount(checked: string[]): string {
  const quotes = checked.filter(isQuote).length, one = checked.length === 1;
  const words = !quotes ? (one ? "number" : "numbers") : quotes === checked.length ? (one ? "quote" : "quotes") : "numbers and quotes";
  return `${checked.length} ${words}`;
}

/** "7 of 7 numbers match their source": what the check can say, which is not that they are correct. */
export function checkWords({ numbers, issues }: Pick<Answer, "numbers" | "issues">): string {
  const all = [...numbers.map((n) => n.text), ...issues.map((i) => i.number)];
  if (!all.length) return "The check found no numbers in this answer";
  return `${numbers.length} of ${amount(all)} ${numbers.length === 1 ? "matches its" : "match their"} source`;
}

const FAULTS: Record<string, string> = {
  uncited: "has no source beside it",
  "not in cited tools": "is not in the source it names",
  "not word for word in cited tools": "is not word for word in the source it names",
  "number in words": "is written in words, so it cannot be checked",
  "a change needs its sign": "is a change written without its sign",
  "it is not a change: no plus sign": "has a plus sign but is not a change",
  "the verb and the sign disagree": "has a sign that contradicts the words before it",
  "cannot be read as a number": "is written in a way that cannot be checked",
};

/** Why one number failed, after the number itself. A reason not listed here is the server's own words. */
export const faultWords = (reason: string): string => FAULTS[reason] ?? `(${reason})`;

/** The numbers and quotations of the first draft that failed, from the run's own record. */
export const draftFaults = (run: Run | undefined): string[] =>
  run?.steps.find((s) => s.kind === "check" && s.status === "failed")?.checks.filter((c) => !c.passed).map((c) => c.name) ?? [];

/** The step in which a cited tool ran. Its title starts with the citation: "T1 · get_holdings". */
export const stepOf = (run: Run | undefined, citation: string): number | null =>
  run?.steps.find((s) => s.title.split(" ")[0] === citation)?.id ?? null;
