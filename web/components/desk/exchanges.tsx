"use client";
// What a step sent to a model and what came back, word for word. The panel shows the first few
// requests; the dialog shows all of them, and one in full. Everything here is rendered as text (P16).
import { useEffect, useRef, useState } from "react";
import type { Step } from "@/lib/desk";
import { isRetry, laidOut, onlyHeadlines, totals, type Exchange } from "@/lib/exchanges";
import { count, duration, plural, smallCost } from "@/lib/format";

const FIRST = 5;

/** What the reader should take away. It is only said when the record itself bears it out. */
const lead = (exchanges: Exchange[]): string => onlyHeadlines(exchanges)
  ? "The model was sent the rules and one headline at a time, never the portfolio. It returned a small record, which code then checked."
  : "Everything the model was sent in this step, and what it returned.";

/** In the mechanism panel: the point, the totals and the first few requests. */
export function ExchangeSummary({ exchanges, show }: { exchanges: Exchange[]; show: (request: number) => void }) {
  const sum = totals(exchanges);
  return (
    <>
      <p className="lead">{lead(exchanges)}</p>
      <p className="sum">
        <span><b>{plural(exchanges.length, "request")}</b>, {count(sum.accepted)} accepted, {count(sum.tokens)} tokens, {smallCost(sum.cost)}</span>
        <button className="link" onClick={() => show(0)}>See them in full</button>
      </p>
      <Requests rows={exchanges.slice(0, FIRST).map((exchange, at) => ({ exchange, at }))} choose={show} />
      {exchanges.length > FIRST ? <p className="quiet">The first {FIRST} of {exchanges.length}.</p> : null}
    </>
  );
}

interface RequestsProps {
  rows: { exchange: Exchange; at: number }[];
  choose: (at: number) => void;
  /** In the dialog, the one shown in full. Only it is in the Tab order; the arrow keys reach the others. */
  current?: number;
}

function Requests({ rows, choose, current }: RequestsProps) {
  const list = useRef<HTMLOListElement>(null);
  function onKeyDown(event: React.KeyboardEvent) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step || current === undefined) return;
    event.preventDefault(); // the choice moves, not the scroll position
    const next = rows.findIndex((r) => r.at === current) + step;
    if (!rows[next]) return;
    choose(rows[next].at);
    list.current?.querySelectorAll("button")[next].focus();
  }
  return (
    <div className="exchanges">
      <p className="heads" aria-hidden="true">
        <span /><span>Headline</span><span className="fig">Time</span><span className="fig">Tokens</span><span className="fig">Cost</span>
      </p>
      <ol ref={list} onKeyDown={onKeyDown}>
        {rows.map(({ exchange: e, at }) => (
          <li key={at}>
            <button onClick={() => choose(at)} aria-current={at === current || undefined}
              tabIndex={current === undefined || at === current ? 0 : -1}>
              <span className={e.ok ? "good" : "bad-mark"}><span aria-hidden="true">{e.ok ? "✓" : "✕"}</span><span className="sr">{e.ok ? "Accepted" : "Not accepted"}: </span></span>
              <span className="title">{e.title}</span>
              <span className="fig">{duration(e.ms)}</span>
              <span className="fig">{count(e.tokens)}<span className="sr"> tokens</span></span>
              <span className="fig">{smallCost(e.cost)}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Every request of one step, over the page. The browser's own dialog keeps the focus inside,
    closes on Esc and gives the focus back to what opened it. */
export function ExchangeDialog({ step, first, closed }: { step: Step; first: number; closed: () => void }) {
  const exchanges = step.exchanges ?? [];
  const [at, setAt] = useState(first);
  const [refusedOnly, setRefusedOnly] = useState(false);
  const [rules, setRules] = useState(false); // kept while going from one request to the next
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (dialog.current?.open) return;
    dialog.current?.showModal();
    dialog.current?.querySelector<HTMLElement>("[aria-current]")?.focus();
  }, []);

  const sum = totals(exchanges);
  const rows = exchanges.map((exchange, at) => ({ exchange, at })).filter((r) => !refusedOnly || !r.exchange.ok);
  function filter(on: boolean) {
    setRefusedOnly(on);
    if (on && exchanges[at].ok) setAt(exchanges.findIndex((e) => !e.ok));
  }

  return (
    <dialog ref={dialog} className="requests" aria-labelledby="requests" onClose={closed}
      onKeyDown={(e) => e.stopPropagation() /* or Esc would also close the card behind */}>
      <header>
        <div className="top">
          <h2 id="requests">What the model was sent, and what came back</h2>
          <button className="btn small" onClick={() => dialog.current?.close()}>Close</button>
        </div>
        <p className="lead">{lead(exchanges)}</p>
        <dl className="totals">
          <div><dt>Requests</dt><dd>{count(exchanges.length)}</dd></div>
          <div><dt>Accepted</dt><dd>{count(sum.accepted)}</dd></div>
          <div><dt>Not accepted</dt><dd>{count(sum.refused)}</dd></div>
          <div><dt>Tokens</dt><dd>{count(sum.tokens)}</dd></div>
          <div><dt>Cost</dt><dd>{smallCost(sum.cost)}</dd></div>
          <div><dt>Time for the step</dt><dd>{duration(step.ms)}</dd></div>
        </dl>
      </header>
      <div className="all">
        {sum.refused ? (
          <div className="which" role="group" aria-label="Which requests to list">
            <button aria-pressed={!refusedOnly} onClick={() => filter(false)}>All {count(exchanges.length)}</button>
            <button aria-pressed={refusedOnly} onClick={() => filter(true)}>Not accepted {count(sum.refused)}</button>
          </div>
        ) : null}
        <Requests rows={rows} choose={setAt} current={at} />
      </div>
      <InFull key={at} exchange={exchanges[at]} retry={isRetry(exchanges, at)} prompt={step.prompt ?? ""} rules={rules} setRules={setRules}
        checked={onlyHeadlines(exchanges) ? "Every field has an allowed value, and the quote is in the headline word for word." : ""} />
    </dialog>
  );
}

interface InFullProps {
  exchange: Exchange;
  retry: boolean;
  prompt: string;
  rules: boolean;
  setRules: (on: boolean) => void;
  /** What it means that code accepted this answer (P16). */
  checked: string;
}

function InFull({ exchange: e, retry, prompt, rules, setRules, checked }: InFullProps) {
  const record = laidOut(e.received);
  return (
    <div className="one" role="region" aria-label="The request in full" tabIndex={0}>
      <h3>{e.title}</h3>
      <div className="pair">
        <section>
          <h4><i>1</i>Sent to the model</h4>
          <p className="part">
            <b>Instructions, the same for every request</b>
            {prompt ? <button className="link" aria-expanded={rules} onClick={() => setRules(!rules)}>{rules ? "Hide" : "Show"} all {count(prompt.length)} characters</button>
              : <span>Not recorded</span>}
          </p>
          {prompt && rules ? <pre className="rules" role="region" aria-label="Instructions" tabIndex={0}>{prompt}</pre> : null}
          <p className="part"><b>{retry ? "Second try: added to the first request and its answer" : "This request, word for word"}</b></p>
          <pre>{e.sent}</pre>
        </section>
        <section>
          <h4><i>2</i>Came back</h4>
          <p className="part"><b>{record ? "One record" : e.received ? "Not a readable record" : "No answer"}</b>{e.received ? <span>{record ? "Only the spacing is changed" : "Word for word"}</span> : null}</p>
          <pre>{record ?? (e.received || "(nothing)")}</pre>
        </section>
      </div>
      <section className="outcome">
        <h4><i>3</i>Checked by code</h4>
        <p><b className={e.ok ? "good" : "bad-mark"}><span aria-hidden="true">{e.ok ? "✓" : "✕"}</span> {e.ok ? "Accepted" : "Not accepted"}</b>{e.note || (e.ok ? checked : "")}</p>
        <p className="quiet">{duration(e.ms)}, {count(e.tokens)} tokens, {smallCost(e.cost)}</p>
      </section>
    </div>
  );
}
