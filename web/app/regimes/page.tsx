import type { Metadata } from "next";
import { AsTable, Head, Quadrant, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { label, pct, signedPct, signedPoints } from "@/lib/format";

export const metadata: Metadata = { title: "Regimes" };
const ERP = "environment_risk_parity", SF = "sixty_forty";

/** One strip per axis, one hue each (growth teal, inflation amber): strong for rising, pale for falling. */
function Strip({ timeline, axis }: { timeline: { month: string; regime: string | null }[]; axis: "growth" | "inflation" }) {
  const colour = axis === "growth" ? "var(--grow)" : "var(--infl)";
  return (
    <div>
      <p className="sub" style={{ margin: "14px 0 6px" }}>
        <i style={{ display: "inline-block", width: 10, height: 10, borderRadius: 2, background: colour, marginRight: 6 }} />
        {label(axis)} rising
        <i style={{ display: "inline-block", width: 10, height: 10, borderRadius: 2, background: `color-mix(in srgb, ${colour} 22%, var(--bg))`, margin: "0 6px 0 18px" }} />
        {axis} falling
      </p>
      <div className="strip" role="img" aria-label={`${label(axis)} rising or falling each month`}>
        {timeline.map((t) => {
          const rising = t.regime ? t.regime.includes(`${axis} rising`) : null;
          return (
            <span key={t.month} data-tip={`${t.month}\n${t.regime ?? "not labelled"}`}
              style={{ background: rising === null ? "var(--line)" : rising ? colour : `color-mix(in srgb, ${colour} 22%, var(--bg))` }} />
          );
        })}
      </div>
    </div>
  );
}

export default function Regimes() {
  const d = load("regimes");
  const regimes = Object.keys(d.by_regime).filter((k) => k.startsWith("growth"));
  const cells = Object.fromEntries(regimes.map((k) => [k, {
    months: d.by_regime[k].months, strategy: d.by_regime[k][ERP] as number, bench: d.by_regime[k][SF] as number,
  }]));
  const assets = Object.keys(d.asset_returns[0]).filter((k) => k !== "Unnamed: 0" && k !== "months");
  const heatMax = Math.max(...d.asset_returns.flatMap((r) => assets.map((a) => Math.abs(Number(r[a]) || 0))));
  const tl = d.timeline;
  return (
    <>
      <section className="band top">
        <div className="wrap two">
          <div>
            <p className="eyebrow">Regimes · growth × inflation</p>
            <h1>{d.headline.title}</h1>
            <p className="lede">
              Each month is labelled with data published by its last day, so there is no look-ahead. Figures are
              annualised mean monthly returns: All Weather large, 60/40 beneath.
            </p>
            <p className="sub">This describes how the portfolio behaved in each environment. It is not a trading signal.</p>
          </div>
          <div>
            <Quadrant cells={cells} />
            <AsTable head={["Regime", "Months", ...Object.keys(d.meta.names).map((k) => d.meta.names[k].replace(" (environment risk parity)", ""))]}
              rows={Object.entries(d.by_regime).map(([k, r]) => [k, String(r.months), ...Object.keys(d.meta.names).map((s) => signedPct(r[s] as number | null))])} />
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <Head eyebrow="Month by month" title="Which regime each month was in" />
          <Strip timeline={tl} axis="growth" />
          <Strip timeline={tl} axis="inflation" />
          <div className="strip-axis"><span>{tl[0].month}</span><span>{tl[tl.length - 1].month}</span></div>
        </div>
      </section>

      <section className="band">
        <div className="wrap">
          <Head eyebrow="Assets in each regime" title="Annualised mean return of each ETF in each regime" />
          <p className="sub">Blue for gains, red for losses; stronger colour, larger number. Months here count every labelled month ({d.months_labelled}); the strategy figures above count {d.months_with_returns}, because the back-test&apos;s first month, {tl[0].month}, has no return yet.</p>
          <div className="tbl heat" tabIndex={0} role="region" aria-label="Annualised mean return of each ETF in each regime">
            <table>
              <thead><tr><th scope="col">Regime</th><th scope="col">Months</th>{assets.map((a) => <th key={a} scope="col">{a}</th>)}</tr></thead>
              <tbody>
                {d.asset_returns.map((r) => (
                  <tr key={String(r["Unnamed: 0"])}>
                    <td>{String(r["Unnamed: 0"])}</td>
                    <td>{String(r.months)}</td>
                    {assets.map((a) => {
                      const v = Number(r[a]);
                      const ok = r[a] !== null && Number.isFinite(v);
                      return (
                        <td key={a} style={ok ? { background: `color-mix(in srgb, var(--${v < 0 ? "loss" : "gain"}) ${Math.round((Math.abs(v) / heatMax) * 40)}%, transparent)` } : undefined}>
                          {ok ? signedPct(v) : "–"}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap two">
          <div>
            <Head eyebrow="Does the map hold?" title={d.axis_chart.title} />
            <p className="sub">Each ETF is placed in an environment because it should do better there than in the opposite one. This checks that against what happened.</p>
            <Table head={["ETF", "Environment", "There", "Opposite", "Difference, points", "Holds"]}
              rows={d.axis_check.map((c) => [c.asset, label(c.environment), signedPct(c.in_environment), signedPct(c.in_opposite), signedPoints(c.difference, 1), c.holds ? "yes" : "no"])} />
          </div>
          <div>
            <Head eyebrow="Sensitivity" title="How many months keep their label under other definitions" />
            <p className="sub">Each row changes one choice in the regime definition and compares the labels with the base case.</p>
            <Table head={["Alternative", "Regime", "Growth", "Inflation"]}
              rows={Object.entries(d.sensitivity).map(([k, v]) => [k, pct(v.regime.share_agreeing, 0), pct(v.growth.share_agreeing, 0), pct(v.inflation.share_agreeing, 0)])} />
          </div>
        </div>
      </section>
    </>
  );
}
