import type { Metadata } from "next";
import { AttributionYears } from "@/components/charts";
import { Head, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { label, pct, signedPoints } from "@/lib/format";

export const metadata: Metadata = { title: "Attribution" };

export default function Attribution() {
  const d = load("attribution");
  const segs = ["rising_growth", "falling_growth", "rising_inflation", "falling_inflation", "cash"];
  return (
    <>
      <section className="band top">
        <div className="wrap">
          <p className="eyebrow">Attribution · against 60/40, Brinson-Fachler, linked daily</p>
          <h1>{d.headline.title}</h1>
          <p className="lede">
            Daily allocation and selection effects for each environment segment, linked across time so they sum
            exactly to the active return. Borrowing counts as an underweight in cash.
          </p>
          <p className="note">
            Read the bars together. In a year when 60/40 fell further than cash earned, the cash line scores negative
            and the risky segments partly offset it.
          </p>
        </div>
      </section>

      <section className="band alt">
        <div className="wrap">
          <AttributionYears years={d.years} />
        </div>
      </section>

      <section className="band">
        <div className="wrap">
          <Head eyebrow="Whole period" title="Each strategy's active return against 60/40, by segment" />
          <p className="sub">Cumulative effects in percentage points over the whole back-test.</p>
          <Table head={["Strategy", "Return", "60/40", "Active", ...segs.map(label), "Financing", "Trading costs"]}
            rows={Object.entries(d.full_period).map(([k, a]) => [
              d.meta.names[k], pct(a.return), pct(a.benchmark), signedPoints(a.active),
              ...segs.map((s) => signedPoints(a.segments[s])), signedPoints(a.financing), signedPoints(a.trading_costs),
            ])} />
        </div>
      </section>
    </>
  );
}
