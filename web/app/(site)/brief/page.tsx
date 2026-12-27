import type { Metadata } from "next";
import { AnswerCard } from "@/components/ask";
import type { Answer, BriefItem } from "@/lib/data";
import { load } from "@/lib/data";
import { cost, plural } from "@/lib/format";

export const metadata: Metadata = { title: "Morning brief" };

const STATUS: Record<string, [string, string]> = {
  verified: ["brief written by the research agent", "briefs written by the research agent"],
  error: ["run that stopped on an error", "runs that stopped on an error"],
  facts_only: ["facts-only brief", "facts-only briefs"],
  no_brief: ["day with no brief", "days with no brief"],
  no_new_data: ["run with no new close", "runs with no new close"],
};
const TRIGGER: Record<string, string> = { schedule: "scheduled", workflow_dispatch: "started by hand on GitHub", local: "run locally" };

function asAnswer(b: BriefItem): Answer {
  return {
    question: `Morning brief, ${b.date}`, text: b.text, verdict: null, status: b.status,
    matched: b.matched ?? [], calls: b.calls ?? [], snapshot_hash: b.snapshot,
  };
}

function Badges({ b }: { b: BriefItem }) {
  return (
    <div className="badges">
      {b.status === "verified" ? (
        <span className="badge ok">✓ Written by the research agent: {b.numbers_traced} numbers traced to a tool result</span>
      ) : (
        <span className="badge warn">! Facts only: {b.reason}</span>
      )}
      <span className="badge">Snapshot {b.snapshot}</span>
      <span className="badge">Prices to {b.date}</span>
    </div>
  );
}

function Card({ b }: { b: BriefItem }) {
  if (b.status === "no_brief") {
    return (
      <div className="chat">
        <div className="q">Morning brief, {b.date}</div>
        <p className="err">No brief today: {b.reason}.</p>
      </div>
    );
  }
  return (
    <>
      {b.correction ? (
        <p className="correction" role="note">
          <b>Correction, {b.correction.date}.</b> {b.correction.text} The original text is unchanged.
        </p>
      ) : null}
      <AnswerCard answer={asAnswer(b)} stored snapshot={b.snapshot} badges={<Badges b={b} />} />
    </>
  );
}

export default function BriefPage() {
  const d = load("brief");
  const [latest, ...older] = d.briefs;
  const r = d.runs;
  return (
    <section className="band top" style={{ minHeight: "80vh" }}>
      <div className="wrap">
        <p className="eyebrow">Morning brief · each US close, briefed the next morning</p>
        <h1>What changed at the latest close, in under {r.max_words} words</h1>
        <p className="lede">
          {r.scheduled ? "A scheduled job runs" : "A scheduled job is set up to run"} the morning after each US
          close: it downloads fresh data, reruns every validation check and engine, and the research agent writes a short
          brief from five fixed tool calls. Its numbers are checked like any answer. If the check fails,
          a facts-only brief written by code from the same results is published instead, and says so. If the data
          fails validation, the day says &ldquo;no brief&rdquo; and why.
        </p>
        {r.total ? (
          <p className="sub">
            {plural(r.total, "run")} from {r.first} to {r.last} (
            {Object.entries(r.by_trigger).map(([k, n]) => `${n} ${TRIGGER[k] ?? k}`).join(", ")}):{" "}
            {Object.entries(r.by_status).map(([k, n]) => (STATUS[k] ? plural(n, ...STATUS[k]) : `${n} ${k}`)).join(", ")}.
            Model cost so far {cost(r.cost_usd)}.{" "}
            {r.scheduled ? null : "No scheduled run yet: the job starts once the repository's workflow is switched on. "}
            The repository&apos;s Actions history lists every run, including any that could not write this log.
          </p>
        ) : (
          <p className="sub">
            No run has happened yet. The job starts once the repository&apos;s workflow is switched on, and this page
            fills in from then.
          </p>
        )}
        {latest ? <Card b={latest} /> : null}
        {older.length ? (
          <>
            <h2 style={{ marginTop: 40 }}>Earlier briefs</h2>
            {older.map((b) => (
              <details key={b.date}>
                <summary>
                  <b>{b.date}</b> · {b.status === "no_brief" ? `No brief: ${b.reason}` : b.headline}
                  {b.status === "facts_only" ? " (facts only)" : ""}
                  {b.correction ? " (corrected)" : ""}
                </summary>
                <Card b={b} />
              </details>
            ))}
          </>
        ) : null}
        <p className="sub" style={{ marginTop: 24 }}>
          Briefs use the latest data, so their snapshot can be newer than the one behind the other pages, which stay
          on the reviewed snapshot until it is updated on purpose. Back-test results, not live returns.
        </p>
      </div>
    </section>
  );
}
