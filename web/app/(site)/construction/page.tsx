import type { Metadata } from "next";
import { WeightsMultiples } from "@/components/charts";
import { Head, Kpi, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { label, pct, ratio } from "@/lib/format";

export const metadata: Metadata = { title: "Construction" };
const ERP = "environment_risk_parity";

export default function Construction() {
  const d = load("construction");
  const s = d.strategies[ERP], latest = d.latest[ERP];
  return (
    <>
      <section className="band top">
        <div className="wrap">
          <p className="eyebrow">Construction · how each month&apos;s weights are set</p>
          <h1>{d.headline.title}</h1>
          <p className="lede">
            All Weather gives each of four economic environments (rising and falling growth, rising and falling
            inflation) an equal share of risk, then scales the whole book to a {pct(d.vol_target, 0)} volatility
            target, borrowing at the T-bill rate when it needs more than its capital, up to {ratio(d.gross_cap, 0)}.
          </p>
          <div className="kpis four">
            <Kpi name="Average gross exposure" value={ratio(s.mean_gross)} sub={`cap ${ratio(d.gross_cap, 0)}`} />
            <Kpi name="Months the cap bound" value={String(s.months_cap_binding)} sub="month-end rebalances" />
            <Kpi name="Average monthly turnover" value={pct(s.mean_monthly_turnover)} />
            <Kpi name="Expected volatility" value={pct(s.mean_expected_vol)} sub={`target ${pct(d.vol_target, 0)}`} />
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <Head eyebrow="Weights over time" title="Each ETF's weight, month by month" />
          <p className="sub">Choose a strategy. Each panel is one ETF&apos;s weight as a share of capital.</p>
          <WeightsMultiples data={d.weights} names={d.meta.names} />
        </div>
      </section>

      <section className="band">
        <div className="wrap two">
          <div>
            <Head eyebrow={`Latest rebalance · ${latest.date}`} title="Why the weights are what they are" />
            <p>Each environment&apos;s share of risk: {latest.environment_risk?.replace(/[a-z]+_[a-z]+/g, label)}.</p>
            <p>Largest risk contributions: {latest.top_risk}.</p>
            <p>Largest weight changes this month: {latest.largest_changes ?? "none"}.</p>
            <p className="sub">Gross {ratio(latest.gross)}, cash {pct(latest.cash)} (negative is borrowing), turnover {pct(latest.turnover)}.{latest.note ? ` Note: ${latest.note}` : ""}</p>
          </div>
          <div>
            <h3>Which ETFs sit in which environment</h3>
            <Table head={["Environment", "ETFs"]}
              rows={Object.entries(d.environments as Record<string, string[]>).map(([k, v]) => [label(k), v.join(", ")])} />
            <p className="sub">An ETF can sit in two environments. Funds join when their history allows: {Object.entries(d.first_held).map(([k, v]) => `${k} from ${v}`).join(", ")}.</p>
          </div>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <Head eyebrow="Four strategies, same rules" title="The four strategies side by side" />
          <p className="sub">Averages over all month-end rebalances.</p>
          <Table head={["Strategy", "Expected volatility", "Gross", "Cash", "Months cap bound", "Monthly turnover"]}
            rows={Object.entries(d.strategies).map(([k, v]) => [d.meta.names[k], pct(v.mean_expected_vol), ratio(v.mean_gross), pct(v.mean_cash), String(v.months_cap_binding), pct(v.mean_monthly_turnover)])} />
          <p className="note" style={{ marginTop: 20 }}>
            A sensitivity grid (volatility target and covariance window) was planned for this page. It is not built
            yet: the construction engine reads both as fixed settings, so the grid needs the engine to accept them as
            inputs first. No parameter was tuned to improve these results.
          </p>
        </div>
      </section>
    </>
  );
}
