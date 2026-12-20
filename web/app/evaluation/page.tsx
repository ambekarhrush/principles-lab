import type { Metadata } from "next";
import { Head, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { label, num, pct } from "@/lib/format";

export const metadata: Metadata = { title: "Evaluation" };
const CATS: Record<string, string> = {
  performance: "Performance", risk: "Risk", attribution: "Attribution", regimes: "Regimes",
  "what-if": "What-if", "out-of-scope": "Out of scope",
};

export default function Evaluation() {
  const d = load("evaluation");
  const m = d.metrics, h = d.history, f = d.faithfulness;
  const drops: [string, number, string][] = [
    ["First draft", m.unsupported_first, "#f0a3a3"], ["Final answer", m.unsupported_final, "#9fe0a8"],
  ];
  return (
    <>
      <section className="band deep top">
        <div className="wrap">
          <p className="eyebrow">Evaluation · {d.run.questions} golden questions × {d.run.repeats} repeats · run {d.run.id} · model {d.run.model}</p>
          <h1 style={{ color: "#fff" }}>{d.headline.title}</h1>
          <div className="big">
            <div><b>{pct(m.pass_rate)}</b><span>Pass rate</span></div>
            <div><b>{pct(m.verdict_accuracy)}</b><span>Verdict accuracy</span></div>
            <div><b>{pct(m.refusal_accuracy)}</b><span>Forecast and advice questions correctly declined</span></div>
            <div><b>{f ? `${num(f.mean, 1)} / 5` : "–"}</b><span>{f ? `Faithfulness, ${f.label}, run ${f.run}` : "Faithfulness not rated"}</span></div>
          </div>
          <div className="two">
            <div>
              <p style={{ color: "#fff", fontWeight: 600, marginBottom: 10 }}>Unsupported numbers, first draft → final answer</p>
              {drops.map(([n, v, c]) => (
                <div className="drop" key={n}>
                  <span>{n}</span>
                  <div className="t"><span style={{ width: `${Math.max(1, (v / m.unsupported_first) * 100)}%`, background: c }} /></div>
                  <span className="num">{pct(v)}</span>
                </div>
              ))}
              <p>The number check rejects any figure it cannot trace to a tool result and sends the draft back once. Run cost: ${num(m.total_cost)} for {m.answers} answers.</p>
            </div>
            <div>
              <p style={{ color: "#fff", fontWeight: 600, marginBottom: 0 }}>Pass rate by category</p>
              <div className="cat">
                {Object.entries(m.by_category).map(([k, v]) => <div key={k}><b>{pct(v, 0)}</b>{CATS[k] ?? label(k)}</div>)}
              </div>
            </div>
          </div>
          <p className="sub" style={{ marginTop: 22 }}>{d.faithfulness_note}</p>
        </div>
      </section>

      <section className="band">
        <div className="wrap">
          <Head eyebrow="Every run" title={d.history_chart.title} />
          <p className="sub">Each run is the same golden set against the same snapshot. Changes between runs are listed in the principles change log.</p>
          <Table head={["Run", "Commit", "Pass rate", "Unsupported, first draft", "Unsupported, final", "Verdict accuracy", "Refusal accuracy", "Cost"]}
            rows={h.map((r) => [r.id, r.commit, pct(r.pass_rate), pct(r.unsupported_first), pct(r.unsupported_final), pct(r.verdict_accuracy), pct(r.refusal_accuracy), `$${num(r.total_cost)}`])} />
          <p className={d.regression.length ? "note" : "sub"} style={{ marginTop: 16 }}>{d.regression_note}</p>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap two">
          <div>
            <Head eyebrow="What failed" title={`${d.failures.length} answers failed in the latest run`} />
            <Table head={["Question", "Repeat", "Category", "Status", "Verdict"]}
              rows={d.failures.map((x) => [x.id, String(x.repeat), CATS[x.category] ?? x.category, x.status, x.verdict ?? "–"])} />
            <p className="sub">A verified answer can still fail: every number traced, but for a different period than the question asked.</p>
          </div>
          <div>
            {f ? (
              <>
                <Head eyebrow={`Faithfulness notes · run ${f.run}`} title="What the judge marked down" />
                <Table head={["Question", "Rating", "Note"]}
                  rows={f.items.map((i) => [i.id, `${i.rating} / 5`, <span key={i.id} style={{ whiteSpace: "normal", display: "block", minWidth: "24ch", textAlign: "left" }}>{i.note}</span>])} />
              </>
            ) : null}
          </div>
        </div>
      </section>
    </>
  );
}
