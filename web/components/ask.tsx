"use client";
// Ask the portfolio. The public site is static, so it shows stored answers from the latest
// evaluation run: every golden-set question, failures included, labelled as stored. A live
// question box appears only in a build given NEXT_PUBLIC_API_URL (locally, `make app` with
// `make api`), because the model key stays on a server (P11). Answers are rendered as React
// text, never as HTML, so nothing in them can run.
import { Fragment, useState, type ReactNode } from "react";
import type { Answer, Question } from "@/lib/data";
import { errorText, windowText } from "@/lib/ask-text";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";

/** **bold** and [T1] citation chips inside one line of answer text. */
function inline(text: string, open: string | null, toggle: (id: string) => void): ReactNode[] {
  // A citation is [T1] or several at once, [T1, T2]; each id becomes its own chip.
  return text.split(/(\*\*[^*]+\*\*|\[T\d+(?:,\s*T\d+)*\])/g).filter(Boolean).map((part, i) => {
    const bold = part.match(/^\*\*(.+)\*\*$/);
    if (bold) return <strong key={i}>{bold[1]}</strong>;
    if (/^\[T\d+(?:,\s*T\d+)*\]$/.test(part)) {
      return (
        <Fragment key={i}>
          {part.slice(1, -1).split(/,\s*/).map((id) => (
            <button key={id} type="button" className="chip" aria-expanded={open === id}
              aria-label={`Show tool call ${id}`} onClick={() => toggle(id)}>{id}</button>
          ))}
        </Fragment>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

function Body({ text, open, toggle }: { text: string; open: string | null; toggle: (id: string) => void }) {
  const lines = text.split("\n").filter((l) => l.trim() && !/^verdict:/i.test(l.trim()));
  const out: ReactNode[] = [];
  let items: ReactNode[] = [];
  const flush = () => {
    if (items.length) out.push(<ul key={`u${out.length}`}>{items}</ul>);
    items = [];
  };
  lines.forEach((l, i) => {
    if (/^\s*[-*] /.test(l)) items.push(<li key={i}>{inline(l.replace(/^\s*[-*] /, ""), open, toggle)}</li>);
    else { flush(); out.push(<p key={i}>{inline(l, open, toggle)}</p>); }
  });
  flush();
  return <div className="a">{out}</div>;
}

/** One answer with its citation chips. `badges` replaces the answer badges (the morning brief
 * uses its own labels). */
export function AnswerCard({ answer, stored, snapshot, badges }:
  { answer: Answer; stored: boolean; snapshot: string; badges?: ReactNode }) {
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (id: string) => setOpen((o) => (o === id ? null : id));
  const call = answer.calls.find((c) => c.id === open);
  const matches = answer.matched.filter((m) => m[1] === open);
  const verified = answer.status === "verified";
  return (
    <div className="chat">
      <div className="q">{answer.question}</div>
      <Body text={answer.text} open={open} toggle={toggle} />
      {badges ?? <div className="badges">
        {verified && answer.kind === "decline" ? (
          <span className="badge ok">✓ Declined: outside what the tools cover</span>
        ) : verified ? (
          <span className="badge ok">✓ Verified: {answer.numbers_traced ?? answer.matched.length} numbers traced to a tool result</span>
        ) : (
          <span className="badge warn">! Flagged: {answer.issues?.length ? answer.issues.join("; ") : "the number check did not pass"}</span>
        )}
        {answer.passed === undefined ? null : answer.passed
          ? <span className="badge ok">✓ Passed its evaluation checks</span>
          : <span className="badge warn">! Failed its evaluation checks</span>}
        {answer.verdict ? <span className="badge">Verdict: {answer.verdict}</span> : null}
        <span className="badge">Snapshot {answer.snapshot_hash ?? snapshot}</span>
        {stored ? <span className="badge">Stored answer{answer.run ? `, run ${answer.run}` : ""}{answer.repeat ? `, repeat ${answer.repeat}` : ""}</span> : <span className="badge">Live answer</span>}
      </div>}
      {call ? (
        <div className="src" aria-live="polite">
          <b>{call.id} · <code>{call.tool}</code></b> <code>{JSON.stringify(call.inputs)}</code>
          {matches.length ? (
            <div className="tbl" style={{ marginTop: 8 }} tabIndex={0} role="region" aria-label="Numbers in the answer and the tool fields they match">
              <table>
                <thead><tr><th scope="col">In the answer</th><th scope="col">Tool field</th></tr></thead>
                <tbody>{matches.map((m, i) => <tr key={i}><td>{m[0]}</td><td><code>{m[2]}</code></td></tr>)}</tbody>
              </table>
            </div>
          ) : null}
          {call.error ? <p className="err">Tool error: {call.error}</p> : null}
          <details>
            <summary>Full tool result</summary>
            <pre tabIndex={0} aria-label="Full tool result">{JSON.stringify(call.result, null, 2)}</pre>
          </details>
        </div>
      ) : null}
    </div>
  );
}

const TOPICS: Record<string, string> = {
  performance: "Performance", risk: "Risk", attribution: "Attribution", regimes: "Regimes",
  "what-if": "What-if", "out-of-scope": "Out of scope", documents: "Documents",
};
const topicOf = (c?: string) => (c && TOPICS[c]) || c || "Other";

export function AskPanel({ questions, maxChars, rateLimit, windowSeconds, snapshot }:
  { questions: Question[]; maxChars: number; rateLimit: number; windowSeconds: number; snapshot: string }) {
  const topics = [...new Set(questions.map((q) => q.category))];
  const [topic, setTopic] = useState(topics[0]);
  const [pick, setPick] = useState(0);
  const [rep, setRep] = useState(0);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inTopic = questions.filter((x) => x.category === topic);
  const shown = inTopic[pick] ?? inTopic[0];
  const answer = shown?.answers[rep] ?? shown?.answers[0];

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!q.trim() || q.length > maxChars) return;
    setBusy(true); setError(null);
    try {
      const res = await fetch(`${API}/ask`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setError(errorText(res.status, res.headers.get("Retry-After"), typeof body.detail === "string" ? body.detail : ""));
      } else {
        setLive(await res.json());
      }
    } catch {
      setError("The research agent's server is not reachable. Locally, start it with make api; the stored answers above still work.");
    } finally {
      setBusy(false);
    }
  }

  const left = maxChars - q.length;
  return (
    <>
      <div className="pick topics" role="group" aria-label="Topics">
        {topics.map((t) => (
          <button key={t} type="button" aria-pressed={!live && t === topic}
            onClick={() => { setTopic(t); setPick(0); setRep(0); setLive(null); }}>
            {topicOf(t)} <span className="sub">{questions.filter((x) => x.category === t).length}</span>
          </button>
        ))}
      </div>
      <div className="pick qs" role="group" aria-label={`${topicOf(topic)} questions`}>
        {inTopic.map((x, i) => (
          <button key={x.id} type="button" aria-pressed={!live && x === shown}
            onClick={() => { setPick(i); setRep(0); setLive(null); }}>
            {x.question}
          </button>
        ))}
      </div>
      {!live && shown ? (
        <div className="pick reps" role="group" aria-label="Repeats of this question">
          <span className="sub reps-label">Asked {shown.answers.length} times; each answer as given:</span>
          {shown.answers.map((a, i) => (
            <button key={a.repeat ?? i} type="button" aria-pressed={i === rep} onClick={() => setRep(i)}>
              Repeat {a.repeat} · {a.passed ? "✓ passed" : "✗ failed"}
            </button>
          ))}
        </div>
      ) : null}
      {live ? <AnswerCard answer={live} stored={false} snapshot={snapshot} />
        : answer ? <AnswerCard key={`${shown.id}-${rep}`} answer={answer} stored snapshot={snapshot} /> : null}

      {API ? (
        <form className="ask" onSubmit={submit}>
          <label htmlFor="question"><b>Ask your own question</b> <span className="sub">about performance, risk, attribution, regimes or a what-if. The research agent declines forecasts and advice.</span></label>
          <textarea id="question" value={q} maxLength={maxChars} onChange={(e) => setQ(e.target.value)}
            placeholder="How did All Weather do in 2022 against 60/40, and why?" aria-describedby="count" />
          <div className="bar-row">
            <span id="count" className="sub" aria-live="polite">{left} characters left · {rateLimit} questions per {windowText(windowSeconds).replace(/^an /, "")}</span>
            <button className="btn" type="submit" disabled={busy || !q.trim()}>{busy ? "Asking…" : "Ask"}</button>
          </div>
          {busy ? <p className="sub" aria-live="polite">The research agent is calling tools and checking every number; this can take up to a minute.</p> : null}
          {error ? <p className="err" role="alert">{error}</p> : null}
        </form>
      ) : null}
    </>
  );
}
