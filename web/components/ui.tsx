// Chart pieces drawn with HTML and CSS, as in the approved preview, plus the table every chart
// offers as an alternative view. No hooks here, so both server pages and client components
// can use them. Hover text goes in data-tip and is shown by TipLayer.
import type { ReactNode } from "react";
import { label, pct, signedPct, signedPoints } from "@/lib/format";

export const NAMES: Record<string, string> = {
  rising_growth: "Rising growth",
  falling_growth: "Falling growth",
  rising_inflation: "Rising inflation",
  falling_inflation: "Falling inflation",
  cash: "Cash and borrowing",
  financing_costs: "Financing and costs",
};
export const nameOf = (key: string) => NAMES[key] ?? label(key);

export function Kpi({ name, value, sub }: { name: string; value: string; sub?: string }) {
  return (
    <div className="kpi">
      <span>{name}</span>
      <b>{value}</b>
      {sub ? <i>{sub}</i> : null}
    </div>
  );
}

export function Head({ eyebrow, title, children }: { eyebrow: string; title: string; children?: ReactNode }) {
  return (
    <>
      <p className="eyebrow">{eyebrow}</p>
      <h2>{title}</h2>
      {children}
    </>
  );
}

/** A plain table. Rows are already formatted strings; the first column is the label. */
export function Table({ head, rows, caption, name }: { head: string[]; rows: ReactNode[][]; caption?: string; name?: string }) {
  // A scrolling region must be reachable by keyboard (WCAG 2.1.1), so it takes focus and a name.
  return (
    <div className="tbl" tabIndex={0} role="region" aria-label={name ?? caption ?? `Table: ${head.join(", ")}`}>
      <table>
        {caption ? <caption className="sub" style={{ textAlign: "left", paddingBottom: 6 }}>{caption}</caption> : null}
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** "View as table" under a chart (P10: every chart has a table view). */
export function AsTable(props: { head: string[]; rows: ReactNode[][] }) {
  return (
    <details>
      <summary>View as table</summary>
      <Table {...props} />
    </details>
  );
}

/** Attribution waterfall: each bar starts where the last ended; the total is the active return. */
export function Waterfall({ bars, total, totalName = "Active return" }:
  { bars: { key: string; value: number }[]; total: number; totalName?: string }) {
  const ends0 = bars.reduce<number[]>((acc, b) => [...acc, (acc.at(-1) ?? 0) + b.value], []);
  const spans = bars.map((b, i) => [i ? ends0[i - 1] : 0, ends0[i]] as const);
  const ends = spans.flat();
  const lo = Math.min(0, total, ...ends), hi = Math.max(0, total, ...ends);
  const sc = (v: number) => ((v - lo) / (hi - lo || 1)) * 100;
  const row = (key: string, name: string, a: number, b: number, v: number, colour: string, cls = "wfr") => (
    <div className={cls} key={key} data-tip={`${name}\n${signedPoints(v)} percentage points`}>
      <span>{name}</span>
      <div className="trk">
        <div className="zero" style={{ left: `${sc(0)}%` }} />
        <span style={{ left: `${sc(Math.min(a, b))}%`, width: `${Math.max(0.6, Math.abs(sc(b) - sc(a)))}%`, background: colour }} />
      </div>
      <span className="v num">{signedPoints(v)}</span>
    </div>
  );
  return (
    <div className="wf" role="img" aria-label={`Waterfall: ${bars.map((b) => `${nameOf(b.key)} ${signedPoints(b.value)}`).join(", ")}; ${totalName} ${signedPoints(total)} points`}>
      {bars.map((b, i) => row(b.key, nameOf(b.key), spans[i][0], spans[i][1], b.value, b.value < 0 ? "var(--loss)" : "var(--gain)"))}
      {row("total", totalName, 0, total, total, "var(--ink)", "wfr tot")}
    </div>
  );
}

/** Two bars per item (e.g. capital share and risk share), scaled to the largest value. */
export function PairRows({ items, first, second }: {
  items: { key: string; a: number; b: number }[];
  first: [string, string]; second: [string, string];
}) {
  const max = Math.max(...items.flatMap((i) => [i.a, i.b]), 1e-9);
  return (
    <>
      <div className="legend">
        <span><i style={{ background: first[1] }} />{first[0]}</span>
        <span><i style={{ background: second[1] }} />{second[0]}</span>
      </div>
      <div className="rows">
        {items.map((s) => (
          <div className="row" key={s.key} data-tip={`${s.key}\n${first[0]} ${pct(s.a)}\n${second[0]} ${pct(s.b)}`}>
            <b>{s.key}</b>
            <div className="bars">
              <div className="bar" style={{ width: `${(s.a / max) * 100}%`, background: first[1] }} />
              <div className="bar" style={{ width: `${(s.b / max) * 100}%`, background: second[1] }} />
            </div>
            <div className="v">{pct(s.a)}<br />{pct(s.b)}</div>
          </div>
        ))}
      </div>
    </>
  );
}

/** Horizontal bars that can go either side of zero, with the value at the end. */
export function DivergingRows({ items, format = signedPct }:
  { items: { key: string; name: string; value: number; tip?: string }[]; format?: (x: number) => string }) {
  const m = Math.max(...items.map((i) => Math.abs(i.value)), 1e-9);
  const hasNeg = items.some((i) => i.value < 0);
  const lo = hasNeg ? -m : 0;
  const sc = (v: number) => ((v - lo) / (m - lo)) * 100;
  return (
    <div className="wf">
      {items.map((i) => (
        <div className="wfr" key={i.key} data-tip={i.tip ?? `${i.name}\n${format(i.value)}`}>
          <span>{i.name}</span>
          <div className="trk">
            <div className="zero" style={{ left: `${sc(0)}%` }} />
            <span style={{ left: `${sc(Math.min(0, i.value))}%`, width: `${Math.max(0.6, Math.abs(sc(i.value) - sc(0)))}%`, background: i.value < 0 ? "var(--loss)" : "var(--gain)" }} />
          </div>
          <span className="v num">{format(i.value)}</span>
        </div>
      ))}
    </div>
  );
}

type Cell = { months: number; strategy: number; bench: number };
/** Growth x inflation map. Cell colour: the strategy's return, blue for gains, red for losses. */
export function Quadrant({ cells }: { cells: Record<string, Cell> }) {
  const key = (g: string, f: string) => `growth ${g}, inflation ${f}`;
  const mx = Math.max(...Object.values(cells).map((c) => Math.abs(c.strategy)), 1e-9);
  const cell = (g: string, f: string) => {
    const c = cells[key(g, f)];
    if (!c) return <div className="cell" />;
    const a = 0.12 + (0.38 * Math.abs(c.strategy)) / mx;
    return (
      <div className="cell"
        data-tip={`Growth ${g}, inflation ${f}\n${c.months} months\nAll Weather ${signedPct(c.strategy)} a year\n60/40 ${signedPct(c.bench)} a year`}
        style={{ background: `color-mix(in srgb, var(--${c.strategy < 0 ? "loss" : "gain"}) ${Math.round(a * 100)}%, var(--bg))` }}>
        <small>Growth {g}, inflation {f} · {c.months} months</small>
        <div><b>{signedPct(c.strategy)}</b><br /><em>60/40 {signedPct(c.bench)}</em></div>
      </div>
    );
  };
  return (
    <div className="quad" role="img" aria-label="Annualised return in each growth and inflation regime">
      <div className="ylab">Growth rising</div>{cell("rising", "falling")}{cell("rising", "rising")}
      <div className="ylab">Growth falling</div>{cell("falling", "falling")}{cell("falling", "rising")}
      <div /><div className="xlab"><span>Inflation falling</span><span>Inflation rising</span></div>
    </div>
  );
}
