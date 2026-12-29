"use client";
// One question and what became of it: the steps while it is being answered, then the answer with
// what the server's check found. The answer's words are a model's, so they are only text (P16).
import { amount, checkWords, draftFaults, faultWords, outOfDate, sentence, stepOf, type Answer } from "@/lib/answer";
import { answerBlocks, type Part } from "@/lib/answer-text";
import type { Run } from "@/lib/desk";
import { count, duration, moment, smallCost } from "@/lib/format";
import { withArticles, type Item } from "@/lib/news";
import { Hint } from "./hint";
import { StatusMark } from "./parts";
import type { Asked } from "./use-ask";

interface Props {
  asked: Asked;
  run: Run | undefined;
  /** What is on screen now, to tell whether the answer still applies. */
  version: number;
  newsAsOf: string | undefined;
  items: Item[];
  busy: boolean;
  ask: (question: string, instead?: number) => void;
  replay: (asked: Asked) => void;
  /** Open the record of this question's run, at a step or at its result. */
  open: (step: number | null) => void;
}

export function Entry(props: Props) {
  const { asked, run, items, busy, ask } = props;
  return (
    <li>
      <h3><Linked text={asked.question} items={items} /></h3>
      {asked.answer ? <Answered {...props} answer={asked.answer} /> : asked.problem ? (
        <>
          <p className="told-off">
            <b>{asked.problem.answered ? "Not answered." : "The server stopped answering."}</b>{" "}
            {asked.problem.answered ? sentence(asked.problem.detail) : <>Start it again with <code>make dashboard</code>.</>}
          </p>
          {asked.saved ? (
            <p><button className="btn small" onClick={() => props.replay(asked)}>Show the recorded answer<span className="sr"> from {moment(asked.saved.recorded)}</span></button></p>
          ) : null}
          <p className="after">
            <button className="link" aria-disabled={busy} onClick={() => ask(asked.question, asked.key)}>Try again</button>
            {run ? <button className="link" onClick={() => props.open(null)}>What happened</button> : null}
          </p>
        </>
      ) : run ? (
        <ol className="doing" aria-label="Steps so far">
          {run.steps.map((s) => (
            <li key={s.id}><StatusMark status={s.status} /><span>{s.title}</span><span className="ms">{s.status === "running" ? "Running" : duration(s.ms)}</span></li>
          ))}
        </ol>
      ) : <p className="quiet">Sending the question.</p>}
    </li>
  );
}

const SOURCES = 6; // as many as the box beside a citation names

/** Text in which a listed headline, repeated word for word, leads to its article. */
export function Linked({ text, items }: { text: string; items: Item[] }) {
  return withArticles(text, items).map((p, at) => p.href
    ? <a key={at} className="article" href={p.href} target="_blank" rel="noopener noreferrer nofollow">{p.text}<span className="sr"> (opens in a new tab)</span></a> : p.text);
}

const VERDICT: Record<string, string> = {
  yes: "Yes.", no: "No.", declined: "Declined: outside what the tools cover.", "tool error": "A tool could not give an answer.",
};

function Answered({ answer: a, asked, run, version, newsAsOf, items, busy, ask, open }: Props & { answer: Answer }) {
  const old = outOfDate(a, version, newsAsOf);
  const faults = a.retried ? draftFaults(run) : [];
  const cite = (id: string) => {
    const tool = a.calls.find((c) => c.id === id)?.tool ?? "the tool", from = a.numbers.filter((n) => n.citation === id);
    return (
      <Hint className="cite" onClick={() => open(stepOf(run, id))} aria-label={`${id}: see what ${tool} returned`}
        content={<><b>{tool}</b>{from.slice(0, SOURCES).map((n, at) => <p key={at}>{n.text}: {n.source}</p>)}
          {from.length > SOURCES ? <p>and {from.length - SOURCES} more</p> : null}<small>Click for the whole result.</small></>}>{id}</Hint>
    );
  };
  return (
    <>
      {asked.replayed && asked.saved ? (
        <p className="old"><b>Recorded {moment(asked.saved.recorded)}.</b> The model gave no answer this time. This is its earlier answer to the same question about the same portfolio and headlines.{" "}
          <button className="link" aria-disabled={busy} onClick={() => ask(asked.question, asked.key)}>Ask it now</button></p>
      ) : null}
      {old ? (
        <p className="old"><b>Out of date.</b> This is about {old}.{" "}
          <button className="link" aria-disabled={busy} onClick={() => ask(asked.question)}>Ask again</button></p>
      ) : null}
      {a.verdict && VERDICT[a.verdict] ? <p className="says">{VERDICT[a.verdict]}</p> : null}
      <Words answer={a} items={items} cite={cite} />

      {a.status === "incomplete" ? <p className="flagged"><b>Incomplete.</b> The model did not finish this answer.</p> : null}
      {a.issues.length ? (
        <div className="flagged">
          <p><b>{amount(a.issues.map((i) => i.number))} could not be matched to a source:</b></p>
          <ul>{a.issues.map((i, at) => <li key={at}><b>{i.number}</b> {faultWords(i.reason)}</li>)}</ul>
        </div>
      ) : a.status === "flagged" ? <p className="flagged"><b>Flagged.</b> This answer did not pass its check.</p> : null}
      {a.numbers.length ? (
        <details className="sources">
          <summary>{a.status === "verified" ? <span className="good" aria-hidden="true">✓ </span> : null}{checkWords(a)}</summary>
          <ul>
            {a.numbers.map((n, at) => <li key={at}><b>{n.text}</b><span>{n.source}</span>{cite(n.citation)}</li>)}
          </ul>
        </details>
      ) : a.issues.length ? null : <p className="quiet">{checkWords(a)}.</p>}
      {a.repeated?.length ? <p className="quiet">Repeated from your question, not checked: {[...new Set(a.repeated)].join(", ")}.</p> : null}
      {a.retried ? (
        <p className="quiet">
          {faults.length ? `The first draft had ${amount(faults)} that did not match` : "The first draft did not pass its check"}
          {a.status === "verified" ? "; corrected." : ". One correction was tried."}
        </p>
      ) : null}
      <p className="after">
        <button className="link" onClick={() => open(null)}>How this was answered</button>
        <span className="quiet">{duration(a.seconds * 1000)}, {count(a.tokens)} tokens, {smallCost(a.cost)}</span>
      </p>
    </>
  );
}

function Words({ answer, items, cite }: { answer: Answer; items: Item[]; cite: (id: string) => React.ReactNode }) {
  const blocks = answerBlocks(answer.text, answer.calls.map((c) => c.id), answer.issues);
  // A full stop after a citation stays on its line.
  const stop = (p: Part | undefined) => /^[.,;:)]/.exec(p?.text ?? "")?.[0] ?? "";
  const part = (p: Part, at: number, all: Part[]) => {
    const text = all[at - 1]?.cite && !p.cite ? p.text.slice(stop(p).length) : p.text;
    const inner = p.cite ? <span className="kept">{cite(p.text)}{all[at + 1]?.cite ? null : stop(all[at + 1])}</span>
      : p.wrong ? <span className="unmatched">{text}<span className="sr"> (not matched to a source)</span></span> : <Linked text={text} items={items} />;
    return p.bold ? <b key={at}>{inner}</b> : <span key={at}>{inner}</span>;
  };
  return (
    <div className="words">
      {blocks.map((b, i) => b.kind === "list"
        ? <ul key={i}>{b.items.map((item, j) => <li key={j}>{item.map(part)}</li>)}</ul>
        : <p key={i}>{b.items[0].map(part)}</p>)}
    </div>
  );
}
