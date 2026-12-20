"use client";
// The charts that need the browser: a line chart with a crosshair, the weights small multiples
// with a strategy selector, and the attribution year selector. Everything they show was
// computed by plab/export.py; these components only draw it.
import { useEffect, useRef, useState } from "react";
import type { AttrYear } from "@/lib/data";
import { money, pct, signedPoints } from "@/lib/format";
import { AsTable, Waterfall, nameOf } from "./ui";

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

// Formats are named, not passed as functions: a server page cannot hand a function to a client one.
const TICK = { pct: (v: number) => (v ? pct(v, 0) : "0%"), money: (v: number) => `$${v}` };

export type Line = { key: string; name: string; colour: string; values: number[]; fill?: boolean; width?: number };

/** A time series chart with one y-axis, a crosshair and a tooltip listing every line. */
export function LineChart({ dates, lines, ticks, format, height = 300, events = [], label, zero = 0 }: {
  dates: string[]; lines: Line[]; ticks: number[]; format: keyof typeof TICK; height?: number;
  events?: [string, string][]; label: string; zero?: number;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const tick = TICK[format];
  const n = dates.length;
  const t = dates.map((d) => Date.parse(d));
  const t0 = t[0], t1 = t[n - 1];
  const all = lines.flatMap((l) => l.values).concat(ticks);
  const lo = Math.min(...all), hi = Math.max(...all);
  const L = 48, R = 10, T = events.length ? 24 : 10, B = 24, H = height;
  const x = (tt: number) => L + ((tt - t0) / (t1 - t0)) * (W - L - R);
  const y = (v: number) => T + ((hi - v) / (hi - lo || 1)) * (H - T - B);
  const path = (vals: number[]) => vals.map((v, i) => `${i ? "L" : "M"}${x(t[i]).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const firstYear = new Date(t0).getUTCFullYear() + 1, lastYear = new Date(t1).getUTCFullYear();
  const step = W < 520 ? 6 : 4;
  const years: number[] = [];
  for (let yr = firstYear + ((step - (firstYear % step)) % step); yr <= lastYear; yr += step) years.push(yr);

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.ownerSVGElement!.getBoundingClientRect();
    const tt = t0 + ((e.clientX - r.left - L) / (W - L - R)) * (t1 - t0);
    let i = Math.round(((tt - t0) / (t1 - t0)) * (n - 1));
    i = Math.max(0, Math.min(n - 1, i));
    setHover(i);
  };
  const tipText = hover === null ? undefined
    : [`Week of ${dates[hover]}`, ...lines.map((l) => `${l.name} ${format === "pct" ? pct(l.values[hover]) : money(l.values[hover])}`)].join("\n");

  return (
    <div className="chart" ref={ref}>
      <svg height={H} role="img" aria-label={label}>
        {W > 0 && (
          <>
            {ticks.map((v) => (
              <g key={v}>
                <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke={v === zero ? "var(--axis)" : "var(--line)"} />
                <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="12" fill="var(--mute)">{tick(v)}</text>
              </g>
            ))}
            {years.map((yr) => (
              <text key={yr} x={x(Date.UTC(yr, 0, 1))} y={H - 4} textAnchor="middle" fontSize="12" fill="var(--mute)">{yr}</text>
            ))}
            {lines.filter((l) => l.fill).map((l) => (
              <path key={`f${l.key}`} d={`${path(l.values)}L${x(t1)},${y(zero)}L${x(t0)},${y(zero)}Z`} fill="var(--erpfill)" />
            ))}
            {lines.map((l) => (
              <path key={l.key} d={path(l.values)} fill="none" stroke={l.colour} strokeWidth={l.width ?? 2} strokeLinejoin="round" />
            ))}
            {events.filter((_, i) => W >= 560 || i === 0 || i === events.length - 1).map(([name, d]) => { /* narrow: first and last only, so labels never collide */
              const xx = x(Date.parse(d));
              return (
                <g key={name}>
                  <text x={xx} y={T - 10} textAnchor="middle" fontSize="12" fill="var(--mute)">{name}</text>
                  <line x1={xx} x2={xx} y1={T - 6} y2={T + 2} stroke="var(--axis)" />
                </g>
              );
            })}
            {hover !== null && (
              <g>
                <line x1={x(t[hover])} x2={x(t[hover])} y1={T} y2={H - B} stroke="var(--axis)" />
                {[...lines].reverse().map((l) => (
                  <circle key={l.key} cx={x(t[hover])} cy={y(l.values[hover])} r={4} fill={l.colour} stroke="var(--bg)" strokeWidth={2} />
                ))}
              </g>
            )}
            <rect x={L} y={0} width={Math.max(0, W - L - R)} height={H} fill="transparent"
              data-tip={tipText} onPointerMove={onMove} onPointerDown={onMove} onPointerLeave={() => setHover(null)} />
          </>
        )}
      </svg>
    </div>
  );
}

/** Small multiples of each asset's weight over time, one scale for all, one colour. */
export function WeightsMultiples({ data, names }: {
  data: Record<string, { dates: string[]; assets: string[]; rows: number[][] }>;
  names: Record<string, string>;
}) {
  const keys = Object.keys(data);
  const [s, setS] = useState(keys[0]);
  const w = data[s];
  const n = w.dates.length;
  // The risky ETFs share one scale; BIL (cash, negative when borrowing) is far larger, so it
  // gets its own scale and says so, rather than flattening every other panel.
  const CASH = "BIL";
  const risky = w.rows.flatMap((r) => r.filter((_, j) => w.assets[j] !== CASH));
  const hi = Math.max(...risky, 0.01);
  const VW = 200, VH = 64;
  const last = w.rows[n - 1];
  return (
    <div>
      <div className="controls" role="group" aria-label="Strategy">
        <div className="seg">
          {keys.map((k) => (
            <button key={k} type="button" aria-pressed={k === s} onClick={() => setS(k)}>
              {names[k].replace(" (environment risk parity)", "")}
            </button>
          ))}
        </div>
      </div>
      <div className="cards" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))", marginTop: 8 }}>
        {w.assets.map((a, j) => {
          const vals = w.rows.map((r) => r[j]);
          const own = a === CASH;
          const top = own ? Math.max(0, ...vals) : hi, bottom = own ? Math.min(0, ...vals) : 0;
          const y = (v: number) => ((top - v) / (top - bottom || 1)) * VH;
          const d = vals.map((v, i) => `${i ? "L" : "M"}${((i / (n - 1)) * VW).toFixed(1)},${y(v).toFixed(1)}`).join("");
          const max = Math.max(...vals), min = Math.min(...vals);
          return (
            <div key={a} className="card" style={{ padding: 12 }}
              data-tip={`${a}\nLatest ${pct(last[j])} of capital\nRange ${pct(min)} to ${pct(max)}`}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                <b>{a}{own ? <span className="sub" style={{ fontWeight: 400, fontSize: 12 }}> · own scale</span> : null}</b><span className="num" style={{ color: "var(--mute)" }}>{pct(last[j])}</span>
              </div>
              <svg viewBox={`0 0 ${VW} ${VH}`} preserveAspectRatio="none" style={{ width: "100%", height: 56, display: "block", marginTop: 6 }} aria-hidden="true">
                <line x1={0} x2={VW} y1={y(0)} y2={y(0)} stroke="var(--axis)" vectorEffect="non-scaling-stroke" />
                <path d={`${d}L${VW},${y(0)}L0,${y(0)}Z`} fill={min < 0 ? "color-mix(in srgb, var(--loss) 22%, transparent)" : "var(--erpfill)"} />
                <path d={d} fill="none" stroke={min < 0 ? "var(--loss)" : "var(--erp)"} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
              </svg>
            </div>
          );
        })}
      </div>
      <p className="sub">Target weights at each rebalance, {w.dates[0]} to {w.dates[n - 1]}, risky ETFs on one scale (0% to {pct(hi, 0)}). BIL is cash: a negative weight is borrowing, drawn on its own scale.</p>
      <AsTable head={["Month", ...w.assets]}
        rows={w.rows.map((r, i) => [w.dates[i], ...r.map((v) => pct(v))]).reverse()} />
    </div>
  );
}

/** Pick a year; the waterfall, title and table follow. Titles were written by the export. */
export function AttributionYears({ years }: { years: Record<string, AttrYear> }) {
  const list = Object.keys(years);
  const [y, setY] = useState(list.includes("2022") ? "2022" : list[list.length - 1]);
  const yr = years[y];
  return (
    <div className="two">
      <div>
        <div className="controls">
          <label htmlFor="year" className="sub">Year</label>
          <select id="year" value={y} onChange={(e) => setY(e.target.value)}>
            {list.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <h3 aria-live="polite">{yr.title}</h3>
        <p className="sub">{yr.start} to {yr.end}. All Weather returned {pct(yr.return)}, 60/40 {pct(yr.benchmark)}. Daily effects linked across the year, in percentage points; they sum to the active return.</p>
      </div>
      <div>
        <Waterfall bars={yr.bars} total={yr.active} />
        <AsTable head={["Effect", "Points"]}
          rows={[...yr.bars.map((b) => [nameOf(b.key), signedPoints(b.value)]), ["Active return", signedPoints(yr.active)]]} />
      </div>
    </div>
  );
}
