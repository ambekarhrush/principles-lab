import type { Metadata } from "next";
import { AsTable, DivergingRows, Head, Kpi, PairRows, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { label, num, pct } from "@/lib/format";

export const metadata: Metadata = { title: "Risk room" };
const ERP = "environment_risk_parity";
const FACTORS: Record<string, string> = {
  real_rates: "Real rates", inflation: "Inflation", usd: "US dollar", credit: "Credit",
  equity: "Equity", specific: "Unexplained by the factors",
};

export default function Risk() {
  const d = load("risk");
  const L = d.latest[ERP];
  const shares = Object.keys(L.capital_share)
    .map((k) => ({ key: k, a: L.capital_share[k], b: L.risk_share[k] }))
    .sort((x, y) => y.b - x.b);
  const scen = d.meta.scenarios;
  const scenarios = Object.keys(d.stress[ERP]);
  const short = (k: string) => (scen[k] ?? k).replace(/^the /, "");
  return (
    <>
      <section className="band top">
        <div className="wrap">
          <p className="eyebrow">Risk room · All Weather&apos;s holdings at the {L.date} close</p>
          <h1>{d.headline.title}</h1>
          <p className="lede">
            Risk parity sizes each holding by the risk it adds, not by its capital. These figures use the holdings
            on {L.date} and the covariance the engine estimates from past returns.
          </p>
          <div className="kpis four">
            <Kpi name="Volatility, a year" value={pct(L.volatility)} sub={`EWMA estimate ${pct(L.volatility_ewma)}`} />
            <Kpi name={`One-day VaR, ${pct(d.settings.var_confidence, 0)}`} value={pct(L.var.historical, 2)} sub="historical method" />
            <Kpi name={`Expected shortfall, ${pct(d.settings.es_confidences[0])}`} value={pct(L.es975, 2)} sub={`${pct(d.settings.es_confidences[1], 0)}: ${pct(L.es990, 2)}`} />
            <Kpi name="Gross exposure" value={`${num(L.gross)}x`} sub={`cash ${pct(L.cash)}`} />
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap two">
          <div>
            <Head eyebrow="Capital against risk" title="Capital share and risk share for each ETF" />
            <p>Each ETF&apos;s share of the risky holdings, and its share of portfolio volatility. The risk shares sum to the total. Sorted by risk share.</p>
          </div>
          <div>
            <PairRows items={shares} first={["Share of capital", "var(--sf)"]} second={["Share of risk", "var(--erp)"]} />
            <AsTable head={["ETF", "Capital share", "Risk share"]} rows={shares.map((s) => [s.key, pct(s.a), pct(s.b)])} />
          </div>
        </div>
      </section>

      <section className="band">
        <div className="wrap two">
          <div>
            <Head eyebrow="By environment" title={d.environment_chart.title} />
            <p className="sub">Each environment&apos;s contribution to annual volatility. Equal contributions are the design goal.</p>
            <DivergingRows format={(v) => pct(v)} items={Object.entries(L.by_environment).map(([k, v]) => ({ key: k, name: label(k), value: v }))} />
          </div>
          <div>
            <Head eyebrow="By factor" title="Risk by factor" />
            <p className="sub">Contribution to annual volatility from a {d.settings.factor_window_weeks}-week regression on {Object.keys(L.factor_exposure).length} factors, plus what they leave unexplained.</p>
            <DivergingRows format={(v) => pct(v)} items={Object.entries(L.by_factor).map(([k, v]) => ({ key: k, name: FACTORS[k] ?? label(k), value: v }))} />
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap two">
          <div>
            <Head eyebrow="Does VaR hold up?" title={d.var_chart.title} />
            <p className="sub">Days the loss exceeded the {pct(d.settings.var_confidence, 0)} one-day VaR, against the expected 1%. Kupiec test at the {pct(d.settings.significance, 0)} level.</p>
            <Table head={["Strategy", "Method", "Exceptions", "Rate", "p-value", "Result"]}
              rows={Object.entries(d.var_backtest).flatMap(([k, m]) => Object.entries(m).map(([meth, t]) => [
                d.meta.names[k].replace(" (environment risk parity)", ""), meth === "ewma" ? "EWMA" : label(meth),
                `${t.exceptions} of ${t.days}`, pct(t.rate, 2), num(t.kupiec_p, 3), t.passes ? "pass" : "fail",
              ]))} />
          </div>
          <div>
            <Head eyebrow="Stress replay" title={d.stress_chart.title} />
            <p className="sub">The {L.date} holdings, revalued with each period&apos;s actual asset returns.</p>
            <DivergingRows format={(v) => pct(v)} items={scenarios.map((k) => ({ key: k, name: short(k), value: d.stress[ERP][k] }))} />
            <AsTable head={["Strategy", ...scenarios.map(short)]}
              rows={Object.entries(d.stress).map(([k, r]) => [d.meta.names[k], ...scenarios.map((s) => pct(r[s]))])} />
          </div>
        </div>
      </section>
    </>
  );
}
