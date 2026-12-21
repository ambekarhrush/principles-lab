import type { Metadata } from "next";
import { LineChart } from "@/components/charts";
import { AsTable, Head, Kpi, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { num, pct, signedPoints } from "@/lib/format";

const ERP = "environment_risk_parity", SF = "sixty_forty";

export const metadata: Metadata = { title: "Portfolio results" };

/** Calendar-year difference as columns either side of zero, drawn with CSS. */
function YearBars({ years, a, b, gap }: { years: string[]; a: Record<string, number>; b: Record<string, number>; gap: Record<string, number> }) {
  const diff = years.map((y) => gap[y]);
  const m = Math.max(...diff.map(Math.abs));
  return (
    <div role="img" aria-label="Calendar-year return difference, All Weather minus 60/40"
      style={{ display: "grid", gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))`, gap: 3, height: 200, marginTop: 10 }}>
      {years.map((y, i) => {
        const v = diff[i], h = (Math.abs(v) / m) * 50;
        return (
          <div key={y} data-tip={`${y}\nAll Weather ${pct(a[y])}\n60/40 ${pct(b[y])}\nDifference ${signedPoints(v, 1)} points`}
            style={{ position: "relative", height: "100%" }}>
            <div style={{ position: "absolute", left: 0, right: 0, top: "50%", borderTop: "1px solid var(--axis)" }} />
            <div style={{
              position: "absolute", left: "12%", right: "12%", height: `${Math.max(h, 0.6)}%`,
              top: v > 0 ? `${50 - h}%` : "50%", background: v > 0 ? "var(--gain)" : "var(--loss)",
              borderRadius: v > 0 ? "3px 3px 0 0" : "0 0 3px 3px",
            }} />
            {i % 3 === 0 ? (
              <span style={{ position: "absolute", bottom: -20, left: "50%", transform: "translateX(-50%)", fontSize: 12, color: "var(--mute)" }}>{y}</span>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

export default function Portfolio() {
  const d = load("overview");
  const E = d.performance[ERP], S = d.performance[SF];
  const YE = d.calendar_years[ERP], YS = d.calendar_years[SF];
  const years = Object.keys(YE);
  const scen = d.meta.scenarios;
  const short = (k: string) => (scen[k] ?? k).replace(/^the /, "");
  return (
    <>
      <section className="band top">
        <div className="wrap">
          <div className="hero">
            <div>
              <p className="eyebrow">All Weather-style environment risk parity against a 60/40 portfolio, back-tested after costs and financing</p>
              <h1>{d.hero.title}</h1>
              <p className="lede">{d.lede.title}.</p>
            </div>
            <div className="kpis">
              <Kpi name="Annual return (CAGR)" value={pct(E.cagr)} sub={`60/40: ${pct(S.cagr)}`} />
              <Kpi name="Sharpe ratio" value={num(E.sharpe)} sub={`60/40: ${num(S.sharpe)}`} />
              <Kpi name="Worst fall" value={pct(E.max_drawdown)} sub={`60/40: ${pct(S.max_drawdown)}`} />
              <Kpi name="Volatility" value={pct(E.volatility)} sub={`60/40: ${pct(S.volatility)}`} />
            </div>
          </div>
          <div className="legend">
            <span><i style={{ background: "var(--erp)" }} />{d.meta.names[ERP]}</span>
            <span><i style={{ background: "var(--sf)" }} />60/40</span>
          </div>
          <h2 style={{ fontSize: "clamp(18px,2vw,24px)", marginTop: 10 }}>{d.drawdown.title}</h2>
          <LineChart dates={d.drawdown.dates} ticks={[0, -0.1, -0.2, -0.3]} format="pct"
            events={d.events.map((e) => [e.label, e.date] as [string, string])} label="Drawdown from previous peak, weekly, All Weather and 60/40"
            lines={[
              { key: SF, name: "60/40", colour: "var(--sf)", values: d.drawdown.series[SF], width: 1.5 },
              { key: ERP, name: "All Weather", colour: "var(--erp)", values: d.drawdown.series[ERP], fill: true },
            ]} />
          <p className="sub">Fall from the previous peak, deepest point in each week. Markers show where each stress period begins. All Weather&apos;s worst fall ran from {E.drawdown_peak} to {E.drawdown_trough} and recovered on {E.drawdown_recovery}. Hover or tap for values.</p>
          <AsTable head={["Strategy", "Worst fall", "Peak", "Trough", "Recovered"]}
            rows={Object.entries(d.performance).map(([k, p]) => [d.meta.names[k], pct(p.max_drawdown), p.drawdown_peak, p.drawdown_trough, p.drawdown_recovery ?? "not yet"])} />
        </div>
      </section>

      <section className="band alt">
        <div className="wrap two">
          <div>
            <Head eyebrow="Growth of one dollar" title={d.growth.title} />
            <p className="sub">Weekly, after trading costs and the cost of borrowing to reach the volatility target.</p>
            <LineChart dates={d.growth.dates} ticks={[1, 2, 3, 4]} zero={1} format="money"
              height={260} label="Growth of one dollar, All Weather and 60/40"
              lines={[
                { key: SF, name: "60/40", colour: "var(--sf)", values: d.growth.series[SF], width: 1.5 },
                { key: ERP, name: "All Weather", colour: "var(--erp)", values: d.growth.series[ERP] },
              ]} />
          </div>
          <div>
            <Head eyebrow="Calendar years" title={d.years_chart.title} />
            <p className="sub">All Weather minus 60/40, percentage points. Above the line: All Weather did better.</p>
            <YearBars years={years} a={YE} b={YS} gap={d.year_differences} />
            <div style={{ height: 24 }} />
            <AsTable head={["Year", "All Weather", "60/40", "Difference, points"]}
              rows={years.map((y) => [y, pct(YE[y]), pct(YS[y]), signedPoints(d.year_differences[y], 1)])} />
          </div>
        </div>
      </section>

      <section className="band">
        <div className="wrap">
          <Head eyebrow="Stress periods" title={d.stress_chart.title} />
          <p className="sub">Return over each period as it happened in the back-test, with the worst fall inside it.</p>
          <Table head={["Strategy", ...Object.keys(d.stress_periods).map(short)]}
            rows={Object.entries(d.stress).map(([k, row]) => [
              d.meta.names[k],
              ...Object.keys(d.stress_periods).map((p) => `${pct(row[p].return)} (worst ${pct(row[p].max_drawdown)})`),
            ])} />
          <p className="sub">Periods: {Object.entries(d.stress_periods).map(([k, [a, b]]) => `${scen[k] ?? k}, ${a} to ${b}`).join("; ")}.</p>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <Head eyebrow="All four strategies" title="Risk parity, mean-variance and 60/40 on the same data, costs and rules" />
          <Table head={["Strategy", "CAGR", "Volatility", "Sharpe", "Sortino", "Worst fall", "Calmar", "Months up"]}
            rows={Object.entries(d.performance).map(([k, p]) => [d.meta.names[k], pct(p.cagr), pct(p.volatility), num(p.sharpe), num(p.sortino), pct(p.max_drawdown), num(p.calmar), pct(p.hit_rate, 0)])} />
        </div>
      </section>
    </>
  );
}
