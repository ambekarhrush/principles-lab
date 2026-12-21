"use client";
// The home page's replay of one real answer from the latest evaluation run (config HOME_REPLAY):
// the question, the tool calls, the first draft the checker sent back, and the verified answer.
// Every line is copied from the run's record by plab/export.py; nothing here is simulated.
// The steps appear one after another with CSS animation delays, so the whole answer is in the
// page without JavaScript, in print and with reduced motion; the button only restarts it.
import { useState } from "react";
import type { Home } from "@/lib/data";

const REASON: Record<string, string> = {
  "not in cited tools": "no cited tool returned this number",
  uncited: "given without a citation",
};

/** The words around the flagged number, so a long sentence still fits the card. */
function excerpt(sentence: string, number: string) {
  const s = sentence.replace(/^[-•]\s*/, "");
  const at = s.indexOf(number);
  if (at < 0) return { before: s, after: "" };
  let start = Math.max(0, at - 80);
  if (start > 0) start = s.indexOf(" ", start) + 1;
  const end = at + number.length;
  const stop = Math.min(s.length, end + 24);
  return {
    before: (start > 0 ? "…" : "") + s.slice(start, at),
    after: s.slice(end, stop) + (stop < s.length ? "…" : ""),
  };
}

/** Citation markers such as [T1, T2] become small chips. */
function Cited({ text }: { text: string }) {
  const parts = text.split(/(\[T\d+(?:,\s*T\d+)*\])/g);
  return (
    <>
      {parts.map((p, i) =>
        /^\[T/.test(p)
          ? p.slice(1, -1).split(/,\s*/).map((id) => <span key={`${i}${id}`} className="cite">{id}</span>)
          : <span key={i}>{p}</span>,
      )}
    </>
  );
}

const args = (inputs: Record<string, unknown>) =>
  Object.entries(inputs).map(([k, v]) => `${k}: ${String(v)}`).join(", ");

export function Replay({ replay: r }: { replay: Home["replay"] }) {
  const [round, setRound] = useState(0);
  const headline = r.text.split(/\n\s*\n/)[0].replace(/\*\*/g, "").trim();
  const runDate = r.run.slice(0, 8).replace(/(\d{4})(\d{2})(\d{2})/, "$1-$2-$3");
  return (
    <figure className="replay" aria-label="Replay of a real answer from the latest evaluation run">
      <div className="replay-head">
        <span>A real answer from the evaluation run of {runDate}</span>
        <button type="button" onClick={() => setRound((n) => n + 1)}>↻ Replay</button>
      </div>
      <ol key={round} className="steps">
        <li style={{ ["--i" as string]: 0 }}>
          <p className="step-label">Question</p>
          <p className="question">{r.question}</p>
        </li>
        <li style={{ ["--i" as string]: 1 }}>
          <p className="step-label">Tool calls</p>
          <ul className="calls">
            {r.calls.map((c) => (
              <li key={c.id}><span className="cite">{c.id}</span><code>{c.tool}</code><span className="args">{args(c.inputs)}</span></li>
            ))}
          </ul>
        </li>
        <li style={{ ["--i" as string]: 2 }} className="flag">
          <p className="step-label">First draft · sent back by the checker</p>
          <ul className="issues">
            {r.first_issues.map((x) => {
              const e = excerpt(x.sentence, x.number);
              return (
                <li key={x.number} className={x.reason === "uncited" ? "uncited" : "unsupported"}>
                  <q><Cited text={e.before} /><mark>{x.number}</mark><Cited text={e.after} /></q>
                  <span className="why">✕ {REASON[x.reason] ?? x.reason}</span>
                </li>
              );
            })}
          </ul>
        </li>
        <li style={{ ["--i" as string]: 3 }} className="pass">
          <p className="step-label">Final answer · verified</p>
          <p className="final"><Cited text={headline} /></p>
          <p className="ok">✓ {r.numbers_traced} numbers traced to tool results · {r.passed ? "passed" : "failed"} its evaluation checks</p>
        </li>
      </ol>
    </figure>
  );
}
