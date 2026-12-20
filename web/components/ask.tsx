"use client";
// Ask the portfolio. Stored answers from the latest evaluation run are shown first and labelled
// as stored; a live question goes to the FastAPI /ask endpoint, which holds the model key
// (P11). Answers are rendered as React text, never as HTML, so nothing in them can run.
import { Fragment, useState, type ReactNode } from "react";
import type { Answer } from "@/lib/data";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** **bold** and [T1] citation chips inside one line of answer text. */
function inline(text: string, open: string | null, toggle: (id: string) => void): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\[T\d+\])/g).filter(Boolean).map((part, i) => {
    const bold = part.match(/^\*\*(.+)\*\*$/);
    if (bold) return <strong key={i}>{bold[1]}</strong>;
    const cite = part.match(/^\[(T\d+)\]$/);
    if (cite) {
      return (
        <button key={i} type="button" className="chip" aria-expanded={open === cite[1]}
          aria-label={`Show tool call ${cite[1]}`} onClick={() => toggle(cite[1])}>{cite[1]}</button>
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

export function AnswerCard({ answer, stored, snapshot }: { answer: Answer; stored: boolean; snapshot: string }) {
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (id: string) => setOpen((o) => (o === id ? null : id));
  const call = answer.calls.find((c) => c.id === open);
  const matches = answer.matched.filter((m) => m[1] === open);
  const verified = answer.status === "verified";
  return (
    <div className="chat">
      <div className="q">{answer.question}</div>
      <Body text={answer.text} open={open} toggle={toggle} />
      <div className="badges">
        {verified ? (
          <span className="badge ok">✓ Verified: {answer.matched.length} numbers traced to a tool result</span>
        ) : (
          <span className="badge warn">! Flagged: {answer.issues?.length ? answer.issues.join("; ") : "the number check did not pass"}</span>
        )}
        {answer.verdict ? <span className="badge">Verdict: {answer.verdict}</span> : null}
        <span className="badge">Snapshot {answer.snapshot_hash ?? snapshot}</span>
        {stored ? <span className="badge">Stored answer{answer.run ? `, run ${answer.run}` : ""}</span> : <span className="badge">Live answer</span>}
      </div>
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

function errorText(status: number, retry: string | null, detail: string): string {
  if (status === 429) {
    // Retry-After says how long; the limit's window is shown under the box.
    const mins = retry ? Math.ceil(Number(retry) / 60) : null;
    return `You have reached the question limit.${mins ? ` Try again in about ${mins} minute${mins === 1 ? "" : "s"}.` : ""}`;
  }
  if (status === 413) return "That question is too long.";
  if (status === 400) return "Please type a question first.";
  return detail || "The analyst could not answer just now. Please try again later.";
}

/** 3600 -> "an hour", 1800 -> "30 minutes". */
export const windowText = (seconds: number) =>
  seconds === 3600 ? "an hour" : seconds % 3600 === 0 ? `${seconds / 3600} hours` : `${Math.round(seconds / 60)} minutes`;

export function AskPanel({ stored, maxChars, rateLimit, windowSeconds, snapshot }:
  { stored: Answer[]; maxChars: number; rateLimit: number; windowSeconds: number; snapshot: string }) {
  const [pick, setPick] = useState(0);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);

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
      setError("The analyst server is not reachable. Locally, start it with make api; the stored answers above still work.");
    } finally {
      setBusy(false);
    }
  }

  const left = maxChars - q.length;
  return (
    <>
      <div className="pick" role="group" aria-label="Stored questions">
        {stored.map((a, i) => (
          <button key={a.id ?? i} type="button" aria-pressed={!live && i === pick} onClick={() => { setPick(i); setLive(null); }}>
            {a.question}
          </button>
        ))}
      </div>
      {live ? <AnswerCard answer={live} stored={false} snapshot={snapshot} />
        : stored[pick] ? <AnswerCard key={pick} answer={stored[pick]} stored snapshot={snapshot} /> : null}

      <form className="ask" onSubmit={submit}>
        <label htmlFor="question"><b>Ask your own question</b> <span className="sub">about performance, risk, attribution, regimes or a what-if. The analyst declines forecasts and advice.</span></label>
        <textarea id="question" value={q} maxLength={maxChars} onChange={(e) => setQ(e.target.value)}
          placeholder="How did All Weather do in 2022 against 60/40, and why?" aria-describedby="count" />
        <div className="bar-row">
          <span id="count" className="sub" aria-live="polite">{left} characters left · {rateLimit} questions per {windowText(windowSeconds).replace(/^an /, "")}</span>
          <button className="btn" type="submit" disabled={busy || !q.trim()}>{busy ? "Asking…" : "Ask"}</button>
        </div>
        {busy ? <p className="sub" aria-live="polite">The analyst is calling tools and checking every number; this can take up to a minute.</p> : null}
        {error ? <p className="err" role="alert">{error}</p> : null}
      </form>
    </>
  );
}
