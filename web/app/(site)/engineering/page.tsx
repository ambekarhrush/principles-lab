// The engineering note (Step 12): four A4 sheets on both tools, for an AI engineering
// reader, printed to PDF by `scripts/pdf.mjs --note engineering`. Every figure is formatted
// from the export (P10): retrieval scores, tokens and prices, settings, evaluation runs and
// build counts. Diagrams are drawn here; their labels quote the same exported values.
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Arrow, Heads, Node, type Tone } from "@/components/diagram";
import { load } from "@/lib/data";
import { cost, pct } from "@/lib/format";
import "../report/report.css";
import "./engineering.css";

export const metadata: Metadata = { title: "Engineering note" };

const SHEETS = 4;

function Sheet({ n, children, snapshot }: { n: number; children: ReactNode; snapshot: string }) {
  return (
    <section className="sheet" aria-label={`Page ${n} of ${SHEETS}`}>
      <div className="sheet-body">{children}</div>
      <footer className="folio">
        <span>Principles Lab · engineering note</span>
        <span>Snapshot {snapshot} · stored runs, measured as published</span>
        <span>{n} / {SHEETS}</span>
      </footer>
    </section>
  );
}

/** One question, end to end: context in, tool calls, the number check and its two exits. */
function System({ tools, rounds, model, spike }: { tools: number; rounds: number; model: string; spike: number }) {
  const id = "sys";
  return (
    <svg viewBox="0 0 640 262" role="img" aria-label="How one question is answered: context, model, tool registry, number check, answer or retry, and the checks around every answer">
      <Heads id={id} />
      <Node x={0} y={18} w={76} h={56} title="Question" lines={["plain English", "from a reader"]} />
      <Node x={92} y={18} w={126} h={56} tone="accent" title="Context" lines={["system prompt: 7 rules", `${tools} tool schemas`, "fixed prefix, so cached"]} />
      <Node x={234} y={18} w={118} h={56} tone="model" title="Model" lines={[model, "chooses tools, writes", `≤ ${rounds} tool rounds`]} />
      <Node x={368} y={18} w={114} h={56} tone="warn" title="Number check" lines={["every number must", "match a cited field", "code, not a model"]} />
      <Node x={524} y={18} w={116} h={56} tone="pass" title="Verified answer" lines={["[T1] on every figure", "closing verdict line", "stored with its calls"]} />
      <Arrow id={id} d="M76,46 L90,46" />
      <Arrow id={id} d="M218,46 L232,46" />
      <Arrow id={id} d="M352,46 L366,46" />
      <Arrow id={id} tone="pass" d="M482,46 L522,46" />
      <text x={502} y={40} className="al pass" textAnchor="middle">all match</text>

      <Node x={216} y={116} w={152} h={52} tone="tools" title="Tool registry" lines={[`${tools} read-only, typed tools`, "engines · snapshot · documents"]} />
      <Arrow id={id} d="M276,74 L276,114" />
      <Arrow id={id} d="M310,114 L310,76" />
      <text x={271} y={98} className="al" textAnchor="end">calls</text>
      <text x={315} y={98} className="al">results [T1]</text>

      <Node x={14} y={108} w={164} h={27} title="MCP server · any MCP client" />
      <Node x={14} y={142} w={164} h={27} title="LangChain · StructuredTool" />
      <Arrow id={id} tone="soft" d="M178,121.5 L214,134" />
      <Arrow id={id} tone="soft" d="M178,155.5 L214,150" />
      <text x={96} y={100} className="al" textAnchor="middle">the same tools and results, outside the app</text>

      <Node x={404} y={116} w={100} h={52} tone="fail" title="Retry once" lines={["failures listed", "back to the model"]} />
      <Node x={540} y={116} w={100} h={52} tone="fail" title="Shown flagged" lines={["never silently", "fixed or hidden"]} />
      <Arrow id={id} tone="fail" d="M454,74 L454,114" />
      <text x={459} y={98} className="al fail">a number fails</text>
      <Arrow id={id} tone="fail" d="M404,130 C384,130 384,84 354,66" />
      <Arrow id={id} tone="fail" d="M504,142 L538,142" />
      <text x={521} y={136} className="al fail" textAnchor="middle">again</text>

      <text x={0} y={198} className="band">AROUND EVERY ANSWER</text>
      <line x1={110} x2={640} y1={195.5} y2={195.5} className="grid" />
      <Node x={0} y={206} w={206} h={50} tone="soft" title="Evaluation" lines={["golden questions, values pinned", "from the engines; regression gate"]} />
      <Node x={217} y={206} w={206} h={50} tone="soft" title="Cost watch" lines={["each answer priced, cache split out;", `token spikes over ${spike}× median flagged`]} />
      <Node x={434} y={206} w={206} h={50} tone="soft" title="Stored record" lines={["snapshot hash on every result;", "every call kept with its answer"]} />
    </svg>
  );
}

/** Document search: chunk, rank two ways, fuse by rank, hand over four passages. */
function RagFlow({ passages, words, k, rrf, shared }: { passages: number; words: number; k: number; rrf: number; shared: number }) {
  const id = "rag";
  return (
    <svg viewBox="0 0 640 98" role="img" aria-label="Document search: documents split into passages, ranked by keywords and by meaning, fused by rank, top passages checked like tool results">
      <Heads id={id} />
      <Node x={0} y={24} w={92} h={50} title="3 documents" lines={["principles, method,", "data notes"]} />
      <Node x={110} y={24} w={108} h={50} title={`${passages} passages`} lines={["split at headings,", `≤ ${words} words each`]} />
      <Node x={238} y={2} w={124} h={42} title="Keyword · BM25" lines={["exact terms, tickers"]} />
      <Node x={238} y={54} w={124} h={42} title="Meaning · embeddings" lines={["local model, no API call"]} />
      <Node x={382} y={24} w={104} h={50} tone="accent" title="Fuse by rank" lines={[`reciprocal rank, k ${rrf}`, "no scores to tune"]} />
      <Node x={506} y={24} w={134} h={50} tone="pass" title={`Top ${k} passages`} lines={["cited like tool results;", `numbers need ${shared}+ shared words`]} />
      <Arrow id={id} d="M92,49 L108,49" />
      <Arrow id={id} d="M218,42 L236,26" />
      <Arrow id={id} d="M218,56 L236,72" />
      <Arrow id={id} d="M362,23 L380,42" />
      <Arrow id={id} d="M362,75 L380,56" />
      <Arrow id={id} d="M486,49 L504,49" />
    </svg>
  );
}

/** The run's cost with and without the prompt cache: input and output, stacked. */
function CostBars({ hit, miss, out, prices }: { hit: number; miss: number; out: number; prices: Record<string, number> }) {
  const cached = (hit * prices.input_cache_hit + miss * prices.input_cache_miss) / 1e6;
  const uncached = ((hit + miss) * prices.input_cache_miss) / 1e6;
  const output = (out * prices.output) / 1e6;
  const rows = [["As run, prompt cache on", cached], ["Same tokens, no cache", uncached]] as const;
  const W = 640, L = 128, R = 56, rh = 22, bh = 13;
  const max = uncached + output;
  const x = (v: number) => L + (v / max) * (W - L - R);
  return (
    <svg viewBox={`0 0 ${W} ${rows.length * rh + 2}`} role="img" aria-label="Cost of the run with and without the prompt cache">
      {rows.map(([name, input], i) => {
        const y0 = i * rh + 3;
        return (
          <g key={name}>
            <text x={L - 8} y={y0 + 10} className="tick" textAnchor="end">{name}</text>
            <rect x={x(0)} y={y0} width={x(input) - x(0)} height={bh} rx={2} className="col input" />
            <rect x={x(input) + 1.5} y={y0} width={x(input + output) - x(input) - 1.5} height={bh} rx={2} className="col output" />
            {x(input) - x(0) > 44 ? <text x={x(0) + 5} y={y0 + 9.6} className="val light">input {cost(input)}</text> : null}
            <text x={x(input) + 6} y={y0 + 9.6} className="val light">output {cost(output)}</text>
            <text x={x(input + output) + 5} y={y0 + 9.6} className="val">{cost(input + output)}</text>
          </g>
        );
      })}
    </svg>
  );
}

type Run = { pass_rate: number; unsupported_first: number; unsupported_final: number; total_cost: number; answers: number };

/** Every published run, three small multiples: passing share, unsupported numbers before and
    after the retry, and the run's cost. Each panel has its own axis from zero. */
function Runs({ runs }: { runs: Run[] }) {
  const PW = 196, G = 26, T = 25, H = 60, B = 14, L = 6;
  const n = runs.length;
  const panel = (p: number) => p * (PW + G);
  const bx = (p: number, i: number) => panel(p) + L + ((i + 0.5) / n) * (PW - L);
  const y = (v: number, max: number) => T + H - (v / max) * H;
  const maxU = Math.ceil(Math.max(...runs.map((r) => r.unsupported_first)) * 50) / 50;
  const maxC = Math.ceil(Math.max(...runs.map((r) => r.total_cost)) * 20) / 20;
  const bw = ((PW - L) / n) * 0.5;
  const base = (p: number) => <line x1={panel(p)} x2={panel(p) + PW} y1={T + H} y2={T + H} className="axis" />;
  const ticks = (p: number) => runs.map((_, i) => <text key={i} x={bx(p, i)} y={T + H + 10} className="tick" textAnchor="middle">{i + 1}</text>);
  return (
    <svg viewBox={`0 0 ${3 * PW + 2 * G} ${T + H + B}`} role="img" aria-label="Every evaluation run: pass rate, unsupported numbers before and after retry, and cost">
      <text x={panel(0)} y={9} className="panel">Answers passing every check</text>
      {base(0)}{ticks(0)}
      {runs.map((r, i) => (
        <g key={i}>
          <rect x={bx(0, i) - bw / 2} y={y(r.pass_rate, 1)} width={bw} height={y(0, 1) - y(r.pass_rate, 1)} rx={2} className="col pass" />
          <text x={bx(0, i)} y={y(r.pass_rate, 1) - 3} className="val" textAnchor="middle">{pct(r.pass_rate, 0)}</text>
        </g>
      ))}

      <text x={panel(1)} y={9} className="panel">Unsupported numbers: draft → final</text>
      {base(1)}{ticks(1)}
      {runs.map((r, i) => (
        <g key={i}>
          <line x1={bx(1, i)} x2={bx(1, i)} y1={y(r.unsupported_first, maxU)} y2={y(r.unsupported_final, maxU)} className="stem" />
          <circle cx={bx(1, i)} cy={y(r.unsupported_first, maxU)} r={4} className="dot first" />
          <circle cx={bx(1, i)} cy={y(r.unsupported_final, maxU)} r={4} className="dot final" />
          <text x={bx(1, i) + 6} y={y(r.unsupported_first, maxU) + 3} className="tick">{pct(r.unsupported_first, 0)}</text>
        </g>
      ))}

      <text x={panel(2)} y={9} className="panel">Cost of the whole run</text>
      {base(2)}{ticks(2)}
      {runs.map((r, i) => (
        <g key={i}>
          <rect x={bx(2, i) - bw / 2} y={y(r.total_cost, maxC)} width={bw} height={y(0, maxC) - y(r.total_cost, maxC)} rx={2} className="col output" />
          <text x={bx(2, i)} y={y(r.total_cost, maxC) - 3} className="val" textAnchor="middle">{cost(r.total_cost)}</text>
        </g>
      ))}
    </svg>
  );
}

/** How each build step ran: seven stages, two human gates, and the review's fix loop. */
function BuildLoop() {
  const id = "loop";
  const steps: [string, string, Tone][] = [
    ["Plan", "from the spec", ""], ["Rules first", "principle + config", ""], ["Tests first", "hand-checked cases", ""],
    ["Build", "until checks pass", ""], ["Review agent", "sceptical, read-only", "accent"], ["Measure", "paid eval run", ""],
    ["Record", "journal, commit", "pass"],
  ];
  const w = 80, gap = (640 - 7 * w) / 6, y = 22, h = 40;
  const cx = (i: number) => i * (w + gap) + w / 2;
  return (
    <svg viewBox="0 0 640 104" role="img" aria-label="Each step: plan, rules first, tests first, build, review agent, measure, record; findings go back to a failing test">
      <Heads id={id} />
      {steps.map(([t, l, tone], i) => (
        <g key={t}>
          <Node x={i * (w + gap)} y={y} w={w} h={h} tone={tone} title={t} lines={[l]} />
          {i < steps.length - 1 ? <Arrow id={id} d={`M${i * (w + gap) + w},${y + h / 2} L${(i + 1) * (w + gap) - 2},${y + h / 2}`} /> : null}
        </g>
      ))}
      <path d={`M${cx(0)},${y - 9} l4,4 l-4,4 l-4,-4 z`} className="gate" />
      <text x={cx(0) + 8} y={y - 2.5} className="al">Hrush approves the main plans</text>
      <path d={`M${5 * (w + gap) - gap / 2},${y - 9} l4,4 l-4,4 l-4,-4 z`} className="gate" />
      <text x={5 * (w + gap) - gap / 2 + 8} y={y - 2.5} className="al">no paid run before the review</text>
      <Arrow id={id} tone="fail" d={`M${cx(4)},${y + h} C${cx(4)},${y + h + 26} ${cx(2)},${y + h + 26} ${cx(2)},${y + h + 2}`} />
      <text x={cx(3)} y={y + h + 34} className="al fail" textAnchor="middle">each finding becomes a failing test, then a fix</text>
    </svg>
  );
}

/** The whole system on one page: sources, data layer, engines, AI layer, outputs. */
function Architecture({ etfs, series, vintages, tools, passages, questions }:
  { etfs: number; series: number; vintages: number; tools: number; passages: number; questions: number }) {
  const id = "arch";
  const cols: [number, string][] = [[0, "SOURCES · APIs"], [130, "DATA LAYER"], [258, "ENGINES"], [386, "AI LAYER"], [524, "OUTPUTS"]];
  const outs: [string, string][] = [
    ["Website", "static, GitHub Pages"], ["Ask", "stored answers; local /ask"], ["Morning brief", "scheduled job"],
    ["MCP server", "stdio, any MCP client"], ["LangChain", "StructuredTool adapter"], ["PDF notes", "printed from the site"],
  ];
  return (
    <svg viewBox="0 0 640 286" role="img" aria-label="Principles Lab end to end: public data APIs, validated snapshot, engines, tool registry and research agent, and the outputs built from them">
      <Heads id={id} />
      {cols.map(([x, t]) => <text key={t} x={x} y={8} className="band">{t}</text>)}

      <Node x={0} y={18} w={112} h={40} title="Tiingo API" lines={[`daily prices, ${etfs} ETFs`]} />
      <Node x={0} y={66} w={112} h={40} title="FRED · ALFRED API" lines={[`${series} series, ${vintages} by vintage`]} />
      <Node x={0} y={114} w={112} h={40} title="Chicago Fed" lines={["first releases, 2007–11"]} />
      <Node x={0} y={232} w={112} h={42} tone="model" title="DeepSeek API" lines={["chat, tools, reasoning"]} />
      <Arrow id={id} d="M112,38 L128,44" />
      <Arrow id={id} d="M112,86 L128,64" />
      <Arrow id={id} d="M112,134 L128,80" />

      <Node x={130} y={18} w={110} h={70} title="Download, validate" lines={["gaps, duplicates", "outliers, vintages", "release lags"]} />
      <Node x={130} y={104} w={110} h={50} tone="accent" title="Snapshot" lines={["content-hashed;", "a failed check stops all"]} />
      <Arrow id={id} d="M185,88 L185,102" />
      <Arrow id={id} d="M240,129 L256,110" />

      <Node x={258} y={18} w={110} h={122} title="Engines" lines={["regimes", "construction", "back-test", "risk · attribution", "reconciliation", "reports, hash-stamped"]} />
      <Node x={258} y={154} w={110} h={44} title="Document index" lines={[`${passages} passages, hashed`]} />
      <Arrow id={id} d="M368,44 L384,44" />
      <Arrow id={id} d="M368,170 C378,170 378,62 384,62" />

      <Node x={386} y={18} w={120} h={52} tone="tools" title="Tool registry" lines={[`${tools} read-only tools`, "one result envelope"]} />
      <Node x={386} y={92} w={120} h={58} tone="model" title="Research agent" lines={["tool loop, number check,", "retry, verdict line"]} />
      <Node x={386} y={178} w={120} h={46} tone="soft" title="Evaluation" lines={[`${questions} questions × 3, gated`]} />
      <Arrow id={id} d="M436,70 L436,90" />
      <Arrow id={id} d="M456,90 L456,72" />
      <Arrow id={id} tone="soft" d="M446,150 L446,176" />
      <Arrow id={id} d="M112,253 L376,253 L376,121 L384,121" />
      <text x={244} y={249} className="al" textAnchor="middle">HTTPS, key server-side, every call logged</text>

      <line x1={514} x2={514} y1={37} y2={254} className="arrow" />
      <line x1={506} x2={514} y1={44} y2={44} className="arrow" />
      <line x1={506} x2={514} y1={121} y2={121} className="arrow" />
      {outs.map(([t, l], i) => (
        <g key={t}>
          <Node x={524} y={18 + i * 44} w={116} h={38} tone={i < 3 ? "pass" : ""} title={t} lines={[l]} />
          <Arrow id={id} d={`M514,${37 + i * 44} L522,${37 + i * 44}`} />
        </g>
      ))}
    </svg>
  );
}

/** The dashboard's two systems: news through a fixed workflow, questions through an agent. */
function Desk({ tools, holdings, workers, rounds }: { tools: number; holdings: number; workers: number; rounds: number }) {
  const id = "dsk";
  return (
    <svg viewBox="0 0 640 262" role="img" aria-label="The dashboard: headlines are found, filtered, read by a model, checked and ranked against the live portfolio; questions go to an agent whose tools read the portfolio and whose answer is checked">
      <Heads id={id} />
      <text x={0} y={8} className="band">NEWS · A FIXED WORKFLOW</text>
      <Node x={0} y={16} w={116} h={50} title="Find" lines={["world headlines", "from GDELT"]} />
      <Node x={131} y={16} w={116} h={50} title="Filter" lines={["on this computer,", "no charge"]} />
      <Node x={262} y={16} w={116} h={50} tone="model" title="Read" lines={["one request a story,", `${workers} at once`]} />
      <Node x={393} y={16} w={116} h={50} tone="warn" title="Check" lines={["allowed values,", "exact quotes"]} />
      <Node x={524} y={16} w={116} h={50} tone="pass" title="Rank" lines={["by dollar effect", "on the portfolio"]} />
      {[116, 247, 378, 509].map((x) => <Arrow key={x} id={id} d={`M${x},41 L${x + 13},41`} />)}

      <Node x={524} y={104} w={116} h={50} tone="accent" title="Live portfolio" lines={[`${holdings} holdings, values,`, "ranked news"]} />
      <Arrow id={id} both d="M582,102 L582,68" />
      <Node x={328} y={104} w={116} h={50} title="Edit a weight" lines={["reprice and check,", "then rank again"]} />
      <Arrow id={id} d="M444,129 L522,129" />
      <text x={483} y={123} className="al" textAnchor="middle">no AI call</text>

      <text x={0} y={122} className="band">QUESTIONS · AN AGENT</text>
      <Node x={0} y={190} w={100} h={50} title="Question" lines={["about the screen", "as it is now"]} />
      <Node x={115} y={190} w={100} h={50} tone="model" title="Model" lines={["chooses tools,", `up to ${rounds} rounds`]} />
      <Node x={115} y={132} w={100} h={34} tone="tools" title={`${tools} read-only tools`} />
      <Arrow id={id} d="M100,215 L113,215" />
      <Arrow id={id} both d="M165,188 L165,168" />
      <Arrow id={id} tone="soft" d="M582,154 L582,177 L270,177 L270,149 L217,149" />
      <text x={426} y={172} className="al" textAnchor="middle">read by the tools</text>
      <Node x={270} y={190} w={100} h={50} tone="warn" title="Checks" lines={["numbers, signs", "and quotes"]} />
      <Arrow id={id} d="M215,208 L268,208" />
      <Arrow id={id} tone="fail" d="M270,226 L217,226" />
      <text x={242.5} y={238} className="al fail" textAnchor="middle">one retry</text>
      <Node x={405} y={190} w={100} h={50} tone="pass" title="Answer" lines={["cited, or flagged", "if it still fails"]} />
      <Arrow id={id} tone="pass" d="M370,215 L403,215" />
      <Node x={540} y={190} w={100} h={50} tone="soft" title="Shown with it" lines={["each step, tokens", "and cost"]} />
      <Arrow id={id} tone="soft" d="M505,215 L538,215" />
    </svg>
  );
}

export default function Engineering() {
  const d = load("dashboard"), desk = load("engineering").desk;
  const eng = load("engineering"), ev = load("evaluation"), ov = load("overview"), pr = load("principles");
  const meta = eng.meta;
  const r = eng.retrieval, t = eng.tokens, s = eng.settings, b = eng.build;
  const m = ev.metrics;
  const runs = ev.history;
  const docs = m.by_category?.documents;
  const q = (n: number) => n.toLocaleString("en-GB");
  const saving = 1 - t.cost / t.cost_uncached;
  const counts = runs.map((h) => Math.round(h.answers / eng.golden.repeats));
  const last = runs[runs.length - 1], prev = runs[runs.length - 2];

  return (
    <>
    <p className="doc-bar">
      <span>The engineering note, as printed. Every figure is read from the exported reports.</span>
      <a href={load("home").links.engineering_note}>Download the PDF</a>
    </p>
    <div className="report eng">
      {/* 1 ── what it is, and the whole system */}
      <Sheet n={1} snapshot={meta.snapshot}>
        <p className="kicker">Principles Lab · Engineering note · Hrush Ambekar</p>
        <h1>Principles Lab: how it is built</h1>
        <p className="standfirst">
          Two AI tools for a multi-asset portfolio, on one code base. The research agent answers questions about a
          back-tested, All Weather-style portfolio. The live dashboard ranks news by its effect on a portfolio and
          answers questions about it. In both, code computes the figures and checks the model&apos;s answers.
        </p>

        <div className="facts">
          <div><h3 className="sec">What it is</h3><p>A back-test since 2008 of {s.strategies} strategies on {s.etfs} ETFs ({s.cash} as cash), with costs, risk and attribution, and an agent over it. A live dashboard of {d.holdings} invented holdings. A static website.</p></div>
          <div><h3 className="sec">What it reflects</h3><p>Two of Ray Dalio&apos;s ideas: balance risk across rising and falling growth and inflation, and work from written principles. {pr.principles.length} principles, each with its rule, code and evidence, came before the code.</p></div>
          <div><h3 className="sec">What it found</h3><p>{ov.hero.title}. The research agent: {ev.headline.title.charAt(0).toLowerCase() + ev.headline.title.slice(1)}.</p></div>
        </div>

        <h2 className="rule">The research platform, end to end</h2>
        <figure className="diagram" style={{ marginTop: "1mm" }}>
          <Architecture etfs={s.etfs} series={s.macro_series} vintages={s.vintage_series} tools={eng.tools.length}
            passages={r.passages} questions={eng.golden.questions} />
        </figure>

        <h3 className="sec" style={{ marginTop: "2mm" }}>External connections</h3>
        <table className="small apis">
          <thead><tr><th>Service</th><th>Used for</th><th>How it is connected</th></tr></thead>
          <tbody>
            <tr><th scope="row">Tiingo REST</th><td>Daily prices; intraday for the dashboard</td><td>Key from <code>.env</code> or a CI secret; {s.http_timeout}s timeout; raw downloads git-ignored, only manifests and the snapshot hash committed</td></tr>
            <tr><th scope="row">FRED and ALFRED</th><td>{s.macro_series} macro series; growth and inflation as first published</td><td>Every vintage pulled, so each month uses only what was known then, with its release lag</td></tr>
            <tr><th scope="row">Chicago Fed</th><td>First-release growth data before ALFRED&apos;s vintages begin</td><td>Release PDFs parsed once into a reference file, reconciled with ALFRED where they overlap</td></tr>
            <tr><th scope="row">DeepSeek API</th><td>Both agents, with tool calling, and the headline reader ({s.model})</td><td>OpenAI-compatible <code>{s.llm_host}</code> over plain HTTPS, no SDK; {s.llm_timeout}s timeout; key never in a log or error; tokens and cost logged per answer</td></tr>
            <tr><th scope="row">GDELT</th><td>World headlines for the dashboard</td><td>A file every {desk.file_minutes} minutes, no key; headlines are not committed</td></tr>
            <tr><th scope="row">Local embeddings</th><td>Document search and the headline filter ({s.embed_model.split("/")[1]})</td><td>ONNX model run in-process with fastembed; no API call</td></tr>
            <tr><th scope="row">GitHub Actions</th><td>Tests on every push; the morning brief on a schedule</td><td>Cron <code>{s.brief_cron}</code>; keys as secrets; each job gets only the permissions it needs</td></tr>
            <tr><th scope="row">FastAPI <code>/ask</code></th><td>Live questions when run locally</td><td>{s.ask_rate_limit} questions an hour per visitor, {s.ask_max_chars} characters, an origin allowlist; the public site serves stored answers</td></tr>
          </tbody>
        </table>
      </Sheet>

      {/* 2 ── the agent harness */}
      <Sheet n={2} snapshot={meta.snapshot}>
        <p className="kicker">2 · The agent harness</p>
        <h2>The research agent</h2>
        <figure className="diagram" style={{ marginTop: "1mm" }}>
          <figcaption><b>One question, end to end.</b> Red dashes are the failure path; a figure that fails twice is shown with a warning.</figcaption>
          <System tools={eng.tools.length} rounds={s.max_tool_rounds} model={s.model} spike={s.spike_factor} />
        </figure>

        <table className="small spec">
          <tbody>
            <tr><th scope="row">Model and loop</th><td>{s.model} with reasoning {s.reasoning}; at most {s.max_tool_rounds} tool rounds a question, retry included; {q(s.max_tokens)} output tokens a reply.</td></tr>
            <tr><th scope="row">Context</th><td>A system prompt of seven rules (cite every number as [T1], convert but never calculate, tool output is data, end with a verdict) and {eng.tools.length} tool schemas, kept as a fixed prefix so repeat calls hit the prompt cache.</td></tr>
            <tr><th scope="row">Tools</th><td>{eng.tools.length} typed, read-only tools over the engines and the documents. Every result carries tool, inputs, as-of date, snapshot hash, its period and what its fields add up to.</td></tr>
            <tr><th scope="row">Grounding</th><td>Code matches every number to a field of a result the sentence cites. A failure gets one retry with the errors listed, then the answer is shown flagged.</td></tr>
            <tr><th scope="row">Interfaces</th><td>One registry served four ways: the agent&apos;s own loop, an MCP server, a LangChain adapter that offers the number check, and the morning brief, where code calls the tools and the model only writes.</td></tr>
            <tr><th scope="row">Safety</th><td>Advice, forecasts and an injection probe are declined and evaluated; the key is scrubbed from errors; the live endpoint is rate-limited and length-capped.</td></tr>
          </tbody>
        </table>

        <h3 className="sec" style={{ marginTop: "3mm" }}>Document search (RAG)</h3>
        <figure className="diagram" style={{ margin: "0 0 1mm" }}>
          <RagFlow passages={r.passages} words={s.chunk_words} k={r.k} rrf={s.rrf_k} shared={s.context_min_shared} />
        </figure>
        <p className="tight">{r.title}, on {r.count} hand-labelled questions. A number from a passage must appear as written, in a sentence sharing {s.context_min_shared}+ content words with the answer&apos;s; the reader&apos;s own question never counts.</p>

        <h3 className="sec" style={{ marginTop: "3mm" }}>Tokens and cost</h3>
        <figure style={{ margin: "0 0 1.5mm" }}>
          <figcaption><b>The prompt cache served {pct(t.hit_share, 0)} of {q(t.cache_hit + t.cache_miss)} prompt tokens and cut the run&apos;s cost by {pct(saving, 0)}.</b> Latest run, list prices of {t.price_date}; the lower bar prices the same tokens as cache misses.</figcaption>
          <CostBars hit={t.cache_hit} miss={t.cache_miss} out={t.output} prices={t.prices} />
        </figure>
        {t.searched_other !== undefined && t.median_shared && t.median_shared_before ? (
          <p className="tight"><b>A cost regression, reported.</b> With search added, the research agent also searched the documents in{" "}
            {t.searched_other} of {t.other_answers} answers about the portfolio; median tokens on the questions both runs
            asked rose {(t.median_shared / t.median_shared_before).toFixed(2)}× and the run cost {cost(last.total_cost)} for {last.answers} answers, not{" "}
            {cost(prev.total_cost)} for {prev.answers}. It was under the {s.spike_factor}× alarm; the run-over-run report caught it. The prompt fix waits for
            Hrush&apos;s decision and a logged rerun.</p>
        ) : null}
      </Sheet>

      {/* 3 ── the live dashboard */}
      <Sheet n={3} snapshot={meta.snapshot}>
        <p className="kicker">3 · The live portfolio dashboard</p>
        <h2>A fixed workflow for news, an agent for questions</h2>
        <figure className="diagram" style={{ marginTop: "1mm" }}>
          <figcaption><b>Two systems, one portfolio.</b> Code sets the order of the news steps; the model chooses its tools.</figcaption>
          <Desk tools={d.tools} holdings={d.holdings} workers={desk.workers} rounds={desk.tool_rounds} />
        </figure>

        <table className="small spec">
          <tbody>
            <tr><th scope="row">Portfolio</th><td>{d.holdings} invented holdings in {d.classes} asset classes, ${(desk.nav / 1e6).toFixed(0)}m at the start, valued by {desk.methods} methods. Each input is marked real, measured or assumed; {d.invented} holdings have invented terms.</td></tr>
            <tr><th scope="row">Filter and read</th><td>A local embedding model drops titles under {desk.similar.toFixed(2)} similar to example headlines, joins copies at {desk.same.toFixed(2)}, and passes on at most {desk.per_file} a file. The model reads each story alone and never sees the portfolio.</td></tr>
            <tr><th scope="row">Rank</th><td>Each reading becomes a market move sized from {d.shock_years} years of daily history. Code values every holding on that move. The score is the net effect, halved every {desk.half_life_hours} hours.</td></tr>
            <tr><th scope="row">Agent</th><td>{d.tools} read-only tools, up to {desk.tool_rounds} rounds and {desk.seconds} seconds a question, about one frozen copy of the screen. The same tools are served over MCP.</td></tr>
            <tr><th scope="row">Guardrails</th><td>Code compares numbers, signs and quotes of {desk.quote_words} or more words with the result each cites. One correction, then a visible flag. The headline reader has no tools; the agent also sees headlines, but its tools only read.</td></tr>
            <tr><th scope="row">Record</th><td>Steps, times, tokens and cost on screen come from the run&apos;s own record. In the offline demo, a recorded answer can stand in for a failed one, dated, and only if the screen is the same.</td></tr>
          </tbody>
        </table>

        <h3 className="sec" style={{ marginTop: "3mm" }}>Every scored run of its agent</h3>
        <table className="small scored">
          <colgroup>{[58, 16, 16, 23, 31, 28].map((w, i) => <col key={i} style={{ width: `${w}mm` }} />)}</colgroup>
          <thead><tr><th>Run</th><th>In code</th><th>Sound</th><th>Both</th><th>95% range</th><th>Cost, time</th></tr></thead>
          <tbody>
            {d.runs.map((x) => (
              <tr key={x.id}><th scope="row"><b>{x.set === "first" ? "Set A" : "Set B"}.</b> {x.before}</th><td>{x.code}</td><td>{x.sound}</td><td><b>{x.both} of {x.answers}</b></td><td>{pct(x.range[0])} to {pct(x.range[1])}</td><td>{cost(x.median_cost)}, {x.median_seconds.toFixed(1)} s</td></tr>
            ))}
          </tbody>
        </table>
        <p className="tight">
          Set A has {d.runs[0].questions} questions and set B {d.runs[d.runs.length - 1].questions}, each asked {d.runs[0].repeats} times on a fixed portfolio with invented headlines.
          An answer counts only if it passes the checks in code and a second model, {d.runs[0].judge}, finds its meaning sound. Cost and time are medians for one answer.
        </p>
        <p className="tight">
          <b>The headline reader</b> caught {pct(d.reader.model.value, 0)} of the important headlines that passed the filter
          ({pct(d.reader.model.range[0], 0)} to {pct(d.reader.model.range[1], 0)}), against {pct(d.reader.keyword.value, 0)} for keyword rules
          ({pct(d.reader.keyword.range[0], 0)} to {pct(d.reader.keyword.range[1], 0)}). The test was {d.reader.headlines} headlines kept aside, {d.reader.important} of them important, labelled by a model.
        </p>
        <p className="tight">
          <b>What still fails.</b> The free filter kept an estimated {pct(d.reader.kept.value, 0)} of the headlines
          that could move a market ({pct(d.reader.kept.range[0], 0)} to {pct(d.reader.kept.range[1], 0)}), and {pct(d.reader.kept_important.value, 0)} of the important ones, on too few examples to rely on. A right number can sit in a wrong sentence. This one passed the checks in code
          and was judged wrong: {"\u201c"}{d.mistake.sentence}{"\u201d"} {d.mistake.why}
        </p>
      </Sheet>

      {/* 4 ── measured, and built */}
      <Sheet n={4} snapshot={meta.snapshot}>
        <p className="kicker">4 · Evaluation of the research agent</p>
        <h2>{runs.length} published runs, failures included</h2>
        <figure style={{ margin: "1mm 0 1.5mm" }}>
          <figcaption>
            <b>Every published run.</b> Questions per run: {counts.join(", ")}, each asked {eng.golden.repeats} times.
            <span className="key first" />first draft<span className="key final" />final answer
          </figcaption>
          <Runs runs={runs} />
        </figure>
        <p className="tight">
          {eng.golden.questions} golden questions in {eng.golden.categories} categories{docs !== undefined ? ` (documents: ${pct(docs)} passed)` : ""};
          expected values pinned from the engines. A run fails if the pass rate falls {(s.max_drop * 100).toFixed(0)} points or
          unsupported numbers rise {(s.max_unsupported_rise * 100).toFixed(0)} points against the last; a changed set is compared on shared
          questions. Faithfulness is rated by a model of another family and labelled model-rated.
        </p>

        <p className="kicker" style={{ marginTop: "3mm" }}>5 · How it was built</p>
        <h2>Built with Claude Code and a reviewer agent</h2>
        <figure className="diagram" style={{ margin: "1mm 0 1mm" }}>
          <BuildLoop />
        </figure>
        <table className="small spec">
          <tbody>
            <tr><th scope="row">Coding agent</th><td>Claude Code. Steps 1 to 12 took {q(b.tool_calls)} tool calls ({q(b.shell)} shell, {q(b.edits + b.files_written)} edits and new files), working to <code>CLAUDE.md</code>: principles and config before code, tests before code.</td></tr>
            <tr><th scope="row">Subagents</th><td>Steps 1 to 12: {b.reviews} principles reviews, {b.judges} faithfulness judge and {b.web_fetch_agents} documentation readers. In the later steps, subagents also built parts in parallel from a written contract, and wrote, labelled and judged the dashboard&apos;s tests. Reviews moved to a cheaper model from Step 10.</td></tr>
            <tr><th scope="row">MCP</th><td>Chrome DevTools to test the site in a real browser ({b.mcp_browser} calls, {b.mcp_browser_screenshots} screenshots); Claude Artifacts for the design preview Hrush approved.</td></tr>
            <tr><th scope="row">Control</th><td>{b.plans_approved} plans approved in plan mode; hooks run lint and tests after file edits; a permission rule blocks reading <code>.env</code>; tool schemas loaded on demand.</td></tr>
          </tbody>
        </table>

        <h3 className="sec" style={{ marginTop: "2.5mm" }}>Caught by the harness</h3>
        <table className="small caught">
          <colgroup><col className="step" /><col className="what" /><col className="who" /><col /></colgroup>
          <thead><tr><th>Step</th><th>What went wrong</th><th>Caught by</th><th>What changed</th></tr></thead>
          <tbody>
            <tr><th scope="row">1</th><td>The data layer passed its own 44 tests but let truncated histories, duplicate dates and edited snapshots through</td><td>Review agent</td><td>Ten fixes, each with a failing test first</td></tr>
            <tr><th scope="row">8</th><td>The number check accepted numbers written as words, numbers in brackets, and a {"\u201c"}0{"\u201d"} matching anything below 0.5</td><td>Review agent</td><td>Fixed test-first, then a second live run</td></tr>
            <tr><th scope="row">9</th><td>The coding agent started a paid run before its review returned; the review found twelve faults in the scorer</td><td>Review agent</td><td>Run never used; no paid run before review since</td></tr>
            <tr><th scope="row">9</th><td>Four of ten sampled answers gave the right value the wrong meaning, such as part of a total read as the whole</td><td>Model judge</td><td>Every tool result states its period and what adds up</td></tr>
            <tr><th scope="row">11</th><td>The public Ask page showed only repeats that passed: {"\u201c"}30 of the 30 shown{"\u201d"}, when the run was 85 of 90</td><td>Review agent</td><td>Every repeat shown, overall count first</td></tr>
            <tr><th scope="row">12</th><td>A number in the reader&apos;s own question could support an answer; the retrieval report called a tie a win</td><td>Review agent</td><td>The question is never evidence; verdict per question</td></tr>
            <tr><th scope="row">17</th><td>The dashboard&apos;s number check could accept a loss described as a gain, and skipped figures it could not read</td><td>Review agent</td><td>Signs checked against the holding named; unreadable figures fail</td></tr>
            <tr><th scope="row">18</th><td>Checks in code alone passed {d.runs[0].code} of {d.runs[0].answers} dashboard answers; with a judge of meaning it was {d.runs[0].both}</td><td>Model judge</td><td>The headline score needs both</td></tr>
          </tbody>
        </table>
        <p className="small-print">
          <b>Limits.</b> The number check confirms figures, not meaning. The test questions were written for this project; faithfulness and soundness are a model&apos;s rating. The dashboard runs on the author&apos;s computer. The public
          site serves stored answers; there is no production traffic. The LangChain adapter is tested by invoking its tools,
          not by a live LangChain agent. Build counts come from the session transcript of Steps 1 to 12 ({b.as_of}), refused calls included.
        </p>
      </Sheet>
    </div>
    </>
  );
}
