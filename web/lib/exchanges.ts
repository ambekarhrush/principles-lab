// Requests to a model, as the server recorded them (plab/runlog.py), and the pure functions that
// help to show them. What was sent and received is outside text: the page shows it, nothing more (P16).

/** A request's tokens by kind (agent/usage.py): from the service's cache, new, spent thinking, and the answer. */
export interface Split { cached: number; new: number; thinking: number; answer: number }

export interface Exchange {
  /** For a news story, its headline; for a question to the agent, "Request 1". */
  title: string;
  sent: string;
  received: string;
  /** Did code accept the answer? If not, `note` says why. */
  ok: boolean;
  note: string;
  ms: number;
  tokens: number;
  cost: number;
  /** Missing from older records, null if the service gave none. */
  split?: Split | null;
}

/** Did a reply arrive? One with nothing in it was still billed. */
export const replied = (e: Exchange): boolean => !!e.received || e.tokens > 0;

/** Added up over a step. Time is left out: requests can overlap, so the step's own time is the true one. */
export const totals = (exchanges: Exchange[]) => ({
  accepted: exchanges.filter((e) => e.ok).length,
  refused: exchanges.filter((e) => !e.ok).length,
  tokens: exchanges.reduce((sum, e) => sum + e.tokens, 0),
  cost: exchanges.reduce((sum, e) => sum + e.cost, 0),
});

/**
 * Is this a second try at the same headline? Then the conversation so far went with it, and
 * `sent` holds only the message that was added.
 */
export const isRetry = (exchanges: Exchange[], at: number): boolean =>
  at > 0 && !exchanges[at - 1].ok && exchanges[at - 1].title === exchanges[at].title;

function parsed(text: string): object | null {
  try {
    const value: unknown = JSON.parse(text);
    return typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

/**
 * JSON laid out over several lines, or null if the text is not a JSON object. Only the spacing
 * between its parts changes. Parsing and writing it again would also drop a repeated field and
 * rewrite numbers, and then it would no longer be what the model sent.
 */
export function laidOut(text: string): string | null {
  if (!parsed(text)) return null;
  const parts = text.match(/"(?:\\.|[^"\\])*"|[{}[\],:]|[^\s{}[\],:"]+/g) ?? [];
  let depth = 0;
  const newLine = () => "\n" + "  ".repeat(Math.min(depth, 20)); // absurdly deep nesting stays small
  return parts.map((part, i) => {
    if (part === "{" || part === "[") {
      depth += 1;
      return /^[}\]]$/.test(parts[i + 1]) ? part : part + newLine();
    }
    if (part === "}" || part === "]") {
      depth -= 1;
      return /^[{[]$/.test(parts[i - 1]) ? part : newLine() + part;
    }
    return part === "," ? part + newLine() : part === ":" ? ": " : part;
  }).join("");
}

/** The most a request may add to its headline and still be called "only a headline". */
const WRAPPING = 600;

/**
 * Were these requests for reading headlines, with nothing else in them? The page says that the
 * portfolio was not sent, so it looks at the record first: an accepted answer is a news record,
 * and no request is much longer than its headline. 600 characters leave room for a second try
 * with its reason, but not for a portfolio.
 */
export const onlyHeadlines = (exchanges: Exchange[]): boolean =>
  exchanges.some((e) => e.ok && "severity" in (parsed(e.received) ?? {}))
  && exchanges.every((e) => e.sent.length <= e.title.length + WRAPPING);

/** Did the model answer with calls to tools? The server records them as {"tool_calls": [...]}. */
export function asksForTools(received: string): boolean {
  const reply = parsed(received) as { tool_calls?: unknown } | null;
  return Array.isArray(reply?.tool_calls) && reply.tool_calls.length > 0;
}

/** What to call the thing that came back. "Not readable" is only for text where a record was due. */
export function replyName(exchange: Exchange, question: boolean): string {
  if (!exchange.received) return "No answer";
  if (question && asksForTools(exchange.received)) return "Tools it asked for";
  if (parsed(exchange.received)) return "One record";
  return question || exchange.ok ? "A reply in words" : "Not a readable record";
}
