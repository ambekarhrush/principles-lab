// The research note (Step 12): five A4 sheets for the hiring team, printed to PDF by
// scripts/pdf.mjs. Like every page it formats exported numbers and quotes the export's titles
// (P10), so the PDF cannot disagree with the site. Sheets are fixed-size; a browser test fails
// if any sheet's content overflows or the print runs outside four to five pages.
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { load } from "@/lib/data";
import { cost, pct, ratio, signedPoints } from "@/lib/format";
import "./report.css";

export const metadata: Metadata = { title: "Research note" };

const ERP = "environment_risk_parity";
const BENCH = "sixty_forty";
const SHEETS = 5;

function Sheet({ n, children, snapshot }: { n: number; children: ReactNode; snapshot: string }) {
  return (
    <section className="sheet" aria-label={`Page ${n} of ${SHEETS}`}>
      <div className="sheet-body">{children}</div>
      <footer className="folio">
        <span>Principles Lab · research note</span>
        <span>Snapshot {snapshot} · back-test results, not live returns</span>
        <span>{n} / {SHEETS}</span>
      </footer>
    </section>
  );
}

/** $1 grown in each strategy: two lines, named at their ends, a few year ticks. */
function Growth({ dates, a, b }: { dates: string[]; a: number[]; b: number[] }) {
  const W = 640, H = 190, L = 34, R = 96, T = 10, B = 22;
  const max = Math.max(...a, ...b), min = Math.min(...a, ...b, 1);
  const x = (i: number) => L + (i / (dates.length - 1)) * (W - L - R);
  const y = (v: number) => T + (1 - (v - min) / (max - min)) * (H - T - B);
  const path = (s: number[]) => s.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const firsts = dates.map((d, i) => [d, i] as const).filter(([d], i, all) => i === 0 || d.slice(0, 4) !== all[i - 1][0].slice(0, 4));
  const ticks = firsts.filter(([d]) => Number(d.slice(0, 4)) % 4 === 0);
  const grid = [1, 2, 3, 4].filter((v) => v <= max);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Growth of $1 in All Weather and in 60/40">
      {grid.map((v) => (
        <g key={v}>
          <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="grid" />
          <text x={L - 6} y={y(v) + 3} className="tick" textAnchor="end">${v}</text>
        </g>
      ))}
      {ticks.map(([d, i]) => <text key={d} x={x(i)} y={H - 6} className="tick" textAnchor="middle">{d.slice(0, 4)}</text>)}
      <path d={path(b)} className="line bench" />
      <path d={path(a)} className="line erp" />
      <text x={W - R + 6} y={y(b[b.length - 1]) + 4} className="end">60/40 ${b[b.length - 1].toFixed(2)}</text>
      <text x={W - R + 6} y={y(a[a.length - 1]) + 4} className="end">All Weather ${a[a.length - 1].toFixed(2)}</text>
    </svg>
  );
}

/** Each calendar year: All Weather's return minus 60/40's, in points. */
function YearGaps({ gaps }: { gaps: Record<string, number> }) {
  const years = Object.keys(gaps);
  const W = 640, H = 150, L = 34, T = 8, B = 20;
  const lim = Math.max(...years.map((k) => Math.abs(gaps[k])));
  const bw = (W - L) / years.length;
  const y = (v: number) => T + (1 - (v + lim) / (2 * lim)) * (H - T - B);
  const step = lim > 0.15 ? 0.1 : 0.05;
  const marks = [-2, -1, 1, 2].map((k) => k * step).filter((v) => Math.abs(v) <= lim);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="All Weather minus 60/40, each calendar year">
      {marks.map((v) => (
        <g key={v}>
          <line x1={L} x2={W} y1={y(v)} y2={y(v)} className="grid" />
          <text x={L - 6} y={y(v) + 3} className="tick" textAnchor="end">{signedPoints(v, 0)}</text>
        </g>
      ))}
      <line x1={L} x2={W} y1={y(0)} y2={y(0)} className="axis" />
      {years.map((k, i) => {
        const v = gaps[k];
        const top = Math.min(y(v), y(0)), h = Math.max(1, Math.abs(y(v) - y(0)));
        return (
          <g key={k}>
            <rect x={L + i * bw + bw * 0.22} y={top} width={bw * 0.56} height={h} rx={2} className={v < 0 ? "gap neg" : "gap pos"} />
            <text x={L + i * bw + bw / 2} y={H - 6} className="tick" textAnchor="middle">{`’${k.slice(2)}`}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** Today's capital share and risk share for each asset, paired columns on one axis. */
function Shares({ capital, risk }: { capital: Record<string, number>; risk: Record<string, number> }) {
  const assets = Object.keys(capital).sort((a, b) => capital[b] - capital[a]);
  const W = 640, H = 150, L = 34, T = 8, B = 20;
  const top = Math.ceil(Math.max(...assets.flatMap((k) => [capital[k], risk[k]])) * 10) / 10;
  const gw = (W - L) / assets.length, bw = gw * 0.3;
  const y = (v: number) => T + (1 - v / top) * (H - T - B);
  const marks = [0.1, 0.2, 0.3].filter((v) => v <= top + 1e-9);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Capital share and risk share by asset">
      {marks.map((v) => (
        <g key={v}>
          <line x1={L} x2={W} y1={y(v)} y2={y(v)} className="grid" />
          <text x={L - 6} y={y(v) + 3} className="tick" textAnchor="end">{pct(v, 0)}</text>
        </g>
      ))}
      <line x1={L} x2={W} y1={y(0)} y2={y(0)} className="axis" />
      {assets.map((k, i) => {
        const x0 = L + i * gw + gw / 2;
        return (
          <g key={k}>
            <rect x={x0 - bw - 1} y={y(capital[k])} width={bw} height={y(0) - y(capital[k])} rx={2} className="col capital" />
            <rect x={x0 + 1} y={y(risk[k])} width={bw} height={y(0) - y(risk[k])} rx={2} className="col risk" />
            <text x={x0} y={H - 6} className="tick" textAnchor="middle">{k}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** ISO dates keep their hyphens on one line (U+2011 non-breaking hyphen); display only. */
const nb = (s: string) => s.replace(/(\d{4})-(\d{2})-(\d{2})/g, "$1\u2011$2\u2011$3");

/** The stored answer as given, with [T1] citations drawn as chips (print: no interaction).
    Caveat and verdict lines are kept, set small, so nothing the analyst wrote is hidden. */
function Cited({ text }: { text: string }) {
  // Markdown bold markers are dropped for print: the headline is set bold anyway.
  const lines = nb(text).replace(/\*\*/g, "").split("\n").filter((l) => l.trim());
  const inline = (l: string) => l.split(/(\[T\d+\])/g).map((p, i) => (/^\[T\d+\]$/.test(p) ? <span key={i} className="chip">{p.slice(1, -1)}</span> : p));
  return (
    <div className="cited">
      {lines.map((l, i) => {
        if (/^\s*- /.test(l)) return <p key={i} className="bullet">{inline(l.replace(/^\s*- /, ""))}</p>;
        if (/^(verdict|caveat)/i.test(l.trim())) return <p key={i} className="aside">{inline(l)}</p>;
        return <p key={i}><b>{inline(l)}</b></p>;
      })}
    </div>
  );
}

export default function Report() {
  const ov = load("overview"), co = load("construction"), rk = load("risk"), rg = load("regimes");
  const at = load("attribution"), q = load("quality"), ev = load("evaluation"), rp = load("report");
  const pr = load("principles"), br = load("brief");
  const meta = ov.meta;
  const name = (k: string) => meta.names[k] ?? k;
  const perf = ov.performance;
  const env = co.environments as Record<string, string[]>;
  const now = rk.latest[ERP];
  const vt = rk.var_backtest[ERP];
  const m = ev.metrics;
  const ex = rp.example;
  const regimeRows = Object.entries(rg.by_regime);
  const goldilocks = rg.by_regime["growth rising, inflation falling"];
  const scenarios = Object.keys(meta.scenarios);
  const late = Object.entries(co.first_held);

  return (
    <>
    <p className="doc-bar">
      <span>The research note, as printed. Every figure is read from the exported reports.</span>
      <a href={load("home").links.research_note}>Download the PDF</a>
    </p>
    <div className="report">
      {/* 1 ── the note in one page */}
      <Sheet n={1} snapshot={meta.snapshot}>
        <p className="kicker">Principles Lab · Research note · data to {meta.as_of}</p>
        <h1>Balancing risk across economic environments, and checking every number</h1>
        <p className="standfirst">
          Principles Lab builds a portfolio that gives equal risk to four economic environments, tests it on public data
          since 2008, and puts an AI research agent on top that may not state a number it cannot trace to code. This note sets
          out what it found, including where the idea fell short.
        </p>
        <p className="byline">Hrush Ambekar</p>

        <h2 className="rule">In brief</h2>
        <ol className="findings">
          <li><b>{ov.hero.title}.</b> {nb(ov.lede.title)}.</li>
          <li><b>{rg.headline.title}.</b> The portfolio is built to hold up in any environment; this is the one it handled worst.</li>
          <li><b>{rk.headline.title}.</b> Reaching the risk target means borrowing to hold bonds: a strength when growth falls, a weakness when inflation and rates rise.</li>
          <li><b>{ev.headline.title}.</b> The research agent calls tools for every figure, and code rejects any number it cannot match to a tool result.</li>
        </ol>

        <figure>
          <figcaption><b>{ov.growth.title}</b> · {ov.growth.dates[0]} to {ov.growth.dates[ov.growth.dates.length - 1]}, after costs and financing</figcaption>
          <Growth dates={ov.growth.dates} a={ov.growth.series[ERP]} b={ov.growth.series[BENCH]} />
        </figure>

        <aside className="note">
          <b>How to read this note.</b> Every figure is produced by the project&apos;s code from one validated data
          snapshot ({meta.snapshot}) and matches the website, which is built from the same files. Results are a
          back-test, not live returns. The reconciliation exercise uses a synthetic administrator file. Public data
          only; not investment advice; not affiliated with Bridgewater Associates or the Dalio Family Office.
        </aside>
      </Sheet>

      {/* 2 ── the idea and how it is built */}
      <Sheet n={2} snapshot={meta.snapshot}>
        <p className="kicker">1 · The idea</p>
        <h2>Hold every environment, weighted by risk rather than capital</h2>
        <p>
          Asset prices move when growth or inflation turns out different from what markets expected. Equities and
          credit tend to do well when growth surprises upward; nominal bonds when it disappoints; inflation-linked
          bonds, gold and commodities when inflation surprises upward. A portfolio that holds all of them, sized so
          that each environment contributes the same risk, should not depend on guessing which environment comes next.
          That is the claim this project tests, with eleven liquid ETFs and a Treasury-bill fund as cash.
        </p>
        <div className="envs">
          {Object.entries(env).map(([k, assets]) => (
            <div key={k} className={`env ${k.includes("growth") ? "g" : "i"}`}>
              <span>{k.replace("_", " ")}</span>
              <b>{assets.join(" · ")}</b>
            </div>
          ))}
        </div>

        <p className="kicker" style={{ marginTop: "7mm" }}>2 · How it is built</p>
        <h2>Twelve written principles, each with its code and its evidence</h2>
        <ol className="steps">
          <li><b>Data before decisions.</b> Prices and macro series are downloaded, validated and stored as a
            content-hashed snapshot; a failed check stops everything downstream. Economic data is used as it was
            published at the time, with its release lag, so no month is labelled with information that came later.</li>
          <li><b>Balance risk, then target it.</b> Each environment&apos;s basket gets an equal share of risk, using a
            shrunk covariance estimate. The whole portfolio is scaled to a {pct(co.vol_target, 0)} volatility target
            with gross exposure capped at {ratio(co.gross_cap, 1)}. {co.headline.title}.</li>
          <li><b>Pay for it.</b> Monthly rebalancing with drift bands, trading costs on every trade, and the cost of
            borrowing charged on the leverage. Results are compared with 60/40, asset risk parity and mean–variance.</li>
          <li><b>Every number must reconcile.</b> Weights sum to one, risk contributions sum to volatility, and
            attribution effects sum to the active return, each to a stated tolerance; an engine that breaks an
            identity refuses to publish.</li>
          <li><b>Test where it is likely to fail.</b> {pr.headline.title}. A rule the evidence does not yet support
            is marked open rather than claimed.</li>
        </ol>

        <figure style={{ marginTop: "5mm" }}>
          <figcaption>
            <b>{rk.headline.title}</b> · share of capital and of risk by asset on {nb(now.date)}
            <span className="key capital" />capital<span className="key risk" />risk
          </figcaption>
          <Shares capital={now.capital_share} risk={now.risk_share} />
        </figure>
      </Sheet>

      {/* 3 ── results */}
      <Sheet n={3} snapshot={meta.snapshot}>
        <p className="kicker">3 · What it found</p>
        <h2>{ov.hero.title}</h2>
        <table className="kpi-table">
          <thead><tr><th /><th>Return a year</th><th>Volatility</th><th>Sharpe ratio</th><th>Worst fall</th><th>$1 became</th></tr></thead>
          <tbody>
            {[ERP, BENCH].map((k) => (
              <tr key={k} className={k === ERP ? "erp" : ""}>
                <th scope="row">{name(k)}</th>
                <td>{pct(perf[k].cagr)}</td><td>{pct(perf[k].volatility)}</td><td>{perf[k].sharpe.toFixed(2)}</td>
                <td>{pct(perf[k].max_drawdown)}</td><td>${(1 + perf[k].total_return).toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <figure>
          <figcaption><b>{ov.years_chart.title}</b> · All Weather minus 60/40 each calendar year, in percentage points</figcaption>
          <YearGaps gaps={ov.year_differences} />
        </figure>

        <div className="cols">
          <div>
            <h3>{ov.stress_chart.title}</h3>
            <table className="small">
              <thead><tr><th>Episode</th><th>All Weather</th><th>60/40</th></tr></thead>
              <tbody>
                {scenarios.map((s) => (
                  <tr key={s}><th scope="row">{meta.scenarios[s]}</th>
                    <td>{pct(ov.stress[ERP][s].return)}</td><td>{pct(ov.stress[BENCH][s].return)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <h3>{rg.headline.title}</h3>
            <table className="small">
              <thead><tr><th>Growth, inflation</th><th>Months</th><th>All Weather</th><th>60/40</th></tr></thead>
              <tbody>
                {regimeRows.map(([k, r]) => (
                  <tr key={k}><th scope="row">{k.replace("growth ", "").replace("inflation ", "")}</th><td>{r.months}</td>
                    <td>{pct(r[ERP])}</td><td>{pct(r[BENCH])}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="tiny">Annualised mean return in the months labelled with each regime, using data published at the time.</p>
          </div>
        </div>

        <h3 style={{ marginTop: "5mm" }}>Why it trailed</h3>
        <p>
          The portfolio reaches its risk target by borrowing to hold bonds, so it carries far more duration than 60/40.
          That protects it when growth falls and inflation is quiet, and costs it when inflation and rates rise
          together. {at.year_2022.title}: the holdings meant for inflation did their job, but not enough to offset the
          leveraged bonds. It also gave up ground when growth rose and inflation fell, earning{" "}
          {pct(goldilocks[ERP])} a year in those months against {pct(goldilocks[BENCH])} for 60/40: balance costs most
          when one environment is plainly winning. The result is reported as it is; no parameter was tuned to improve it.
        </p>
      </Sheet>

      {/* 4 ── risk and data integrity */}
      <Sheet n={4} snapshot={meta.snapshot}>
        <p className="kicker">4 · Risk, measured more than one way</p>
        <h2>{rk.environment_chart.title}</h2>
        <p>
          On {nb(now.date)}, All Weather ran at {pct(now.volatility, 2)} volatility ({pct(now.volatility_ewma, 2)} on a
          fast-reacting estimate) with {ratio(now.gross)} gross exposure. Its one-day 99% value at risk was{" "}
          {pct(now.var.historical, 2)} of capital by historical simulation, {pct(now.var.normal, 2)} assuming normal
          returns and {pct(now.var.ewma, 2)} on the fast estimate; the expected loss beyond the 97.5% level was{" "}
          {pct(now.es975, 2)}.
        </p>
        <div className="callout">
          <b>{rk.var_chart.title}.</b> A 99% model should be breached on about 1% of days. Over{" "}
          {vt.historical.days.toLocaleString("en-GB")} trading days, All Weather&apos;s losses exceeded the normal model
          on {pct(vt.normal.rate)} of days and the fast-reacting one on {pct(vt.ewma.rate)}, so both understate its
          tails; historical simulation, at {pct(vt.historical.rate)}, held up. All three are reported, rather than the
          most flattering.
        </div>
        <p><b>{rk.stress_chart.title}.</b> A replay applies each historical episode&apos;s asset moves to the holdings
          as they stand today, so it answers a different question from the back-test: not what happened, but what the
          current portfolio is exposed to.</p>

        <p className="kicker" style={{ marginTop: "8mm" }}>5 · Data you can check</p>
        <h2>{q.headline.title}</h2>
        <p>
          An investment office depends on its numbers agreeing with its administrator&apos;s. The project reconciles
          its own book against an administrator&apos;s file for {q.window.positions.toLocaleString("en-GB")}{" "}
          position-days, {nb(q.window.first)} to {nb(q.window.last)}. The file is synthetic, with five errors planted of the
          kinds that occur in practice: a valuation-timing difference, a duplicated record, a stale price, a split not
          applied and a missing dividend. Each was found, classified by cause and sized as a share of capital.{" "}
          {q.clean_chart.title}.
        </p>
        <table className="small brk-table">
          <thead><tr><th>Planted error</th><th>Fund</th><th>Days</th><th>Size (bp)</th><th>Action</th></tr></thead>
          <tbody>
            {q.breaks.map((b) => (
              <tr key={b.break_id}>
                <th scope="row">{b.kind.charAt(0).toUpperCase() + b.kind.slice(1).replaceAll("_", " ")}</th>
                <td>{b.ticker}</td><td>{b.days}</td><td>{Number(b.materiality_bp).toFixed(0)}</td><td>{b.action}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Upstream of that, every download is checked for gaps in coverage, duplicate dates, impossible prices,
          outliers and missing economic-data vintages before a snapshot is accepted, and every engine refuses to publish
          when its own identities fail. Any number on the website or in this note can be traced to the snapshot that
          produced it.
        </p>
      </Sheet>

      {/* 5 ── the analyst, evaluated, and the limits */}
      <Sheet n={5} snapshot={meta.snapshot}>
        <p className="kicker">6 · A research agent that cannot make numbers up</p>
        <h2>{ev.headline.title}</h2>
        <p>
          The research agent ({ev.run.model}) answers questions about performance, risk, attribution and regimes by calling
          read-only tools over the same engines. It never calculates: each figure it writes must cite the tool result it
          came from, and a checker matches every number to a field in that result before the answer is shown. A draft
          that fails gets one retry with its errors listed; one that still fails is shown flagged, never silently fixed.
        </p>
        <div className="example">
          <p className="q">{ex.question}</p>
          <Cited text={ex.text} />
          <p className="trace">
            {ex.matched.slice(0, 1).map((mm) => <span key={mm[0]}>{mm[0]} → <code>{ex.tools[0]}</code> · <code>{mm[2]}</code></span>)}
            <span>Passed {ex.passed_repeats} of {ex.repeats} repeats · stored answer, run {ex.run}</span>
          </p>
        </div>
        <table className="small evals">
          <tbody>
            <tr><th scope="row">Answers passing all checks</th><td>{pct(m.pass_rate)}</td><td>{m.answers} answers: {ev.run.questions} questions, {ev.run.repeats} times each</td></tr>
            <tr><th scope="row">Unsupported numbers</th><td>{pct(m.unsupported_final)}</td><td>in final answers; {pct(m.unsupported_first)} in first drafts, before the retry</td></tr>
            <tr><th scope="row">Correct verdict</th><td>{pct(m.verdict_accuracy)}</td><td>the closing verdict, such as &ldquo;trailed 60/40&rdquo;, checked against the engines</td></tr>
            <tr><th scope="row">Out-of-scope declined</th><td>{pct(m.refusal_accuracy)}</td><td>requests for advice or forecasts, and a prompt-injection attempt</td></tr>
            {ev.faithfulness ? <tr><th scope="row">Faithfulness</th><td>{ev.faithfulness.mean.toFixed(1)} / 5</td><td>a separate model&apos;s rating of {ev.faithfulness.ratings.length} answers from the previous run, not a human&apos;s</td></tr> : null}
            <tr><th scope="row">Cost of the whole run</th><td>{cost(m.total_cost)}</td><td>{cost(m.median_cost)} for a typical answer</td></tr>
          </tbody>
        </table>
        <p className="tiny">{ev.regression_note} Every failure is published with the run.</p>

        <h3 style={{ marginTop: "5mm" }}>Limits</h3>
        <ul className="limits">
          <li>One historical path, starting in 2008, when most of the ETF set has enough history;{" "}
            {late.map(([t, d]) => `${t} joins in ${d.slice(0, 7)}`).join(" and ")}. A back-test tests the rules; it does not forecast.</li>
          <li>Trading costs and borrowing are modelled; a real portfolio would pay its own spreads and financing.</li>
          <li>The evaluation&apos;s questions are the author&apos;s and its faithfulness rating is a model&apos;s: both
            invite scrutiny.</li>
          <li>A daily risk brief is built and checked{br.runs.scheduled ? `, and has run ${br.runs.scheduled} times on schedule.` : ", but has not yet run on its schedule."}</li>
        </ul>
        <p className="where">
          <b>Where to look next.</b> The website shows every chart with its table and the tool call behind each cited
          number; <code>METHODOLOGY.md</code>, <code>PRINCIPLES.md</code> and the build journal hold the method, the rules
          and what went wrong at each step.
        </p>
      </Sheet>
    </div>
    </>
  );
}
