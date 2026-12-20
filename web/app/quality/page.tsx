import type { Metadata } from "next";
import { Head, Kpi, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { bp, label } from "@/lib/format";

export const metadata: Metadata = { title: "Data quality" };

export default function Quality() {
  const d = load("quality");
  const w = d.window;
  const cause = (b: { cause: string; kind: string }) => {
    const kind = b.kind.replace(/_/g, " ");
    return b.cause.toLowerCase() === kind ? b.cause : `${b.cause}: ${kind}`;
  };
  return (
    <>
      <section className="band top">
        <div className="wrap">
          <p className="eyebrow">Data quality · reconciliation against a synthetic administrator file</p>
          <h1>{d.headline.title}</h1>
          <p className="lede">
            The administrator file is built from our own book with errors planted on purpose, so this tests the
            detector, not a real vendor. Window {w.first} to {w.last}: {w.days} days, {w.positions.toLocaleString("en-US")} positions.
          </p>
          <div className="kpis four">
            <Kpi name="Planted breaks found" value={`${d.score.detected} of ${d.score.planted}`} />
            <Kpi name="Correctly classified" value={`${d.score.classified} of ${d.score.planted}`} />
            <Kpi name="False alarms" value={String(d.score.false_alarms)} />
            <Kpi name="Random placements passed" value={`${d.scenarios.passed} of ${d.scenarios.count}`} sub={`${d.scenarios.false_alarms} false alarms`} />
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <Head eyebrow="The planted breaks" title="What each break was, how it was caught and what to do" />
          <div className="breaks">
            {d.breaks.map((b) => (
              <div className="card brk" key={b.break_id}>
                <span className="sub">{b.break_id} · {b.check} check</span><br />
                <b>{b.ticker}</b>
                <div className="tag">✓ Found and classified</div>
                <p><strong>{cause(b)}</strong>, {bp(Number(b.materiality_bp) / 1e4)} of NAV, {b.first === b.last ? b.first : `${b.first} to ${b.last}`}.</p>
                <p>{b.evidence}</p>
                <p><strong>Action:</strong> {b.action}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="band">
        <div className="wrap two">
          <div>
            <Head eyebrow="The control" title={d.clean_chart.title} />
            <p className="sub">The same checks run against a file with nothing planted, over each strategy&apos;s whole history. A detector that cried wolf would show up here.</p>
            <Table head={["Strategy", "Days", "Position-days", "Breaks"]}
              rows={Object.entries(d.clean.full_period).map(([k, v]) => [d.meta.names[k], v.days.toLocaleString("en-US"), v.positions.toLocaleString("en-US"), String(v.breaks)])} />
          </div>
          <div>
            <Head eyebrow="Every check in the build" title="Status of the checks behind these pages" />
            <ul className="status" style={{ display: "grid", gap: 10 }}>
              {d.status.map((s) => (
                <li key={s.check} className={s.status === "pass" ? undefined : "fail"}>
                  <strong>{s.check}</strong> · {label(s.status)} · <span className="sub">{s.detail}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </>
  );
}
