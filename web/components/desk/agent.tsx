"use client";
// "Ask the portfolio": the chat. It holds what is being typed; the questions and answers are in
// use-ask.ts, so they are still there after a look at the news.
import { useEffect, useRef, useState } from "react";
import { MAX_QUESTION, checkWords } from "@/lib/answer";
import { answerBlocks } from "@/lib/answer-text";
import type { Item } from "@/lib/news";
import { Entry } from "./answer";
import { seen } from "./use-runs";
import type { Asked, useAsk } from "./use-ask";
import type { Runs } from "./use-runs";

const LAST_CHANGE = "What did my last change do?";
const STARTERS = ["What are the three largest holdings?", "Which holdings are valued on invented terms?"];
const ABOUT_NEWS = ["Why is the top story first?", "What would a sharp rise in interest rates do to the portfolio?"];

export const QUESTION = "question";
/** What "Ask why" beside a headline asks. A long headline is cut to what a question may hold. */
export const whyRanked = ({ rank, headline }: Item) => `Why is this headline ranked ${rank}: "${headline.slice(0, MAX_QUESTION - 60)}"?`;

interface Props {
  agent: ReturnType<typeof useAsk>;
  runs: Runs["runs"];
  version: number;
  newsAsOf: string | undefined;
  /** The listed headlines, to link the ones that are named. */
  items: Item[];
  /** The last action was an edit, so there is a change to ask about. */
  edited: boolean;
  /** This page is on screen. Hidden, it keeps the answers and what is half typed. */
  shown: boolean;
  /** Something is open on top, so this cannot be seen or reached. */
  covered: boolean;
  open: (run: number, step: number | null) => void;
}

export function Agent({ agent, runs, version, newsAsOf, items, edited, shown, covered, open }: Props) {
  const { asked, busy } = agent;
  const [text, setText] = useState("");
  const box = useRef<HTMLTextAreaElement>(null), log = useRef<HTMLDivElement>(null);

  // The newest question goes to the top of the chat, so its answer is read from the start.
  const last = asked.at(-1), settled = !!(last?.answer || last?.problem);
  useEffect(() => {
    const newest = log.current?.querySelector<HTMLElement>(".entries > li:last-child");
    if (newest) log.current!.scrollTop = newest.offsetTop;
  }, [last?.key, settled, shown]);

  function ask(question: string, instead?: number) {
    if (busy) return;
    void agent.ask(question, instead);
    box.current?.focus(); // the button that was pressed may be gone
  }
  function send() {
    if (busy || !text.trim()) return;
    ask(text);
    setText("");
  }

  // Offered after an edit, until it has been asked about the portfolio now on screen.
  const explained = asked.some((a) => a.question === LAST_CHANGE && (a.answer ? a.answer.version === version : !a.problem));
  const change = edited && !explained ? [LAST_CHANGE] : [];
  const offers = asked.length ? change : [...change, ...STARTERS, ...(newsAsOf ? ABOUT_NEWS : [])];

  return (
    <section className="agent" aria-labelledby="agent" hidden={!shown} data-covered={covered || undefined} data-empty={!asked.length || undefined}>
      {asked.length ? (
        <header>
          <h2 id="agent">Ask the portfolio</h2>
          <button className="btn small" aria-disabled={busy} onClick={() => { if (!busy) { agent.clear(); box.current?.focus(); } }}>Clear</button>
        </header>
      ) : null}
      <div ref={log} className="log" role="region" aria-label="Questions and answers" tabIndex={0}>
        {asked.length ? (
          <ol className="entries">
            {asked.map((a) => (
              <Entry key={a.key} asked={a} run={runs[a.key] && seen(runs[a.key])} version={version} newsAsOf={newsAsOf} items={items} busy={busy}
                ask={ask} replay={agent.replay} open={(step) => open(a.key, step)} />
            ))}
          </ol>
        ) : (
          <><h2 id="agent">Ask the portfolio</h2><p className="soft">A model answers from this portfolio&apos;s own figures and names the source of each. Code then checks the numbers. It gives no investment advice.</p></>
        )}
        {offers.length ? (
          <ul className="offers" aria-label="Questions to try">
            {offers.map((q) => <li key={q}><button aria-disabled={busy} onClick={() => ask(q)}>{q}</button></li>)}
          </ul>
        ) : null}
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(); }}>
        <textarea ref={box} id={QUESTION} rows={2} maxLength={MAX_QUESTION} value={text} aria-label="Your question" aria-describedby="ask-keys"
          placeholder="Ask about a holding, a headline or a change" onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // Enter that picks a word from an input method's list must not send.
            if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
            e.preventDefault();
            send();
          }} />
        <p className="quiet" id="ask-keys">
          {text.length > MAX_QUESTION - 100 ? `${text.length} of ${MAX_QUESTION} characters` : "Shift+Enter for a new line"}
        </p>
        <button className="btn main" aria-disabled={busy || !text.trim()}>{busy ? "Answering" : "Ask"}</button>
      </form>
      <p className="sr" role="status">{last ? spoken(last) : ""}</p>
    </section>
  );
}

/** What a screen reader says when a question is settled: the outcome and the first lines. */
function spoken({ answer, problem, saved, replayed }: Asked): string {
  if (problem) return problem.answered ? `Not answered: ${problem.detail}${saved ? ". A recorded answer is available" : ""}` : "Not answered: the server stopped answering.";
  if (!answer) return "";
  const first = answerBlocks(answer.text, answer.calls.map((c) => c.id))[0]?.items[0] ?? [];
  return `${replayed ? "Recorded answer" : "Answer ready"}. ${first.filter((p) => !p.cite).map((p) => p.text).join("")} ${checkWords(answer)}.`;
}
