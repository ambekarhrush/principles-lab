// The project summary (Step 23, P10): four A4 sheets to attach to a résumé, for a reader who
// skims. Both tools are shown in diagrams, and each skill sits beside what was built with it and
// a measured result. Printed by `scripts/pdf.mjs --note summary`; figures come from the export.
import type { Metadata } from "next";
import type { ReactNode } from "react";
import shot from "@/assets/live-portfolio.png";
import { Arrow, Heads, Node } from "@/components/diagram";
import { load } from "@/lib/data";
import { cost, pct } from "@/lib/format";
import "../report/report.css";
import "../engineering/engineering.css";
import "./summary.css";

export const metadata: Metadata = { title: "Project summary" };

const SHEETS = 4;
const SITE = "https://ambekarhrush.github.io/principles-lab/";
const q = (n: number) => n.toLocaleString("en-GB");
const whole = (x: number) => pct(x, 0);
const day = (iso: string) => new Date(iso.slice(0, 10)).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

function Sheet({ n, airy = false, children }: { n: number; airy?: boolean; children: ReactNode }) {
  return (
    <section className={`sheet ${airy ? "airy" : ""}`} aria-label={`Page ${n} of ${SHEETS}`}>
      <div className="sheet-body">{children}</div>
      <footer className="folio">
        <span>Hrush Ambekar · Principles Lab</span>
        <span>Public data and invented holdings; no real investor</span>
        <span>{n} / {SHEETS}</span>
      </footer>
    </section>
  );
}

function Roles() {
  return (
    <p className="roles">
      <span><i className="model" />AI model</span><span><i />Code</span>
      <span><i className="warn" />Guardrail</span><span><i className="pass" />What the user gets</span>
    </p>
  );
}

/** Both tools on one page: sources, the shared base, each tool's own system, and the outputs. */
function Whole({ tools, deskTools, holdings, passages }:
  { tools: number; deskTools: number; holdings: number; passages: number }) {
  const id = "all";
  const sources: [string, string][] = [["Tiingo", "market prices"], ["FRED, ALFRED", "economic data"], ["Chicago Fed", "growth releases"], ["GDELT", "world news"]];
  const uses: [number, string, string][] = [
    [0, "Website, daily brief", "checked text"], [130, "MCP, LangChain", "tools for other AI apps"],
    [268, "Live dashboard", "on my computer"], [398, "MCP server", "tools for other AI apps"]];
  return (
    <svg viewBox="0 0 520 359" role="img" aria-label="Both tools: four data sources feed a shared base of checked data, pricing code and searchable documents; the research agent and the live portfolio dashboard are built on it">
      <Heads id={id} />
      {sources.map(([t, l], i) => (
        <g key={t}>
          <Node x={i * 132} y={0} w={124} h={36} title={t} lines={[l]} />
          <path d={`M${i * 132 + 62},36 L${i * 132 + 62},43`} className="arrow" />
        </g>
      ))}
      <path d="M62,43 L458,43" className="arrow" />
      <Arrow id={id} d="M260,43 L260,53" />
      <rect x={0} y={54} width={520} height={52} rx={6} className="panelbox" />
      <Node x={8} y={61} w={162} h={38} tone="warn" title="Checked data" lines={["bad data stops the run"]} />
      <Node x={179} y={61} w={162} h={38} title="Pricing and risk code" lines={["every number is computed here"]} />
      <Node x={350} y={61} w={162} h={38} title="Searchable documents" lines={[`the project's own, ${passages} passages`]} />
      <Arrow id={id} d="M126,106 L126,122" />
      <Arrow id={id} d="M394,106 L394,122" />

      <rect x={0} y={124} width={252} height={178} rx={6} className="panelbox" />
      <text x={10} y={141} className="ptitle">1  Research agent</text>
      <text x={10} y={154} className="psub">Answers questions about a back-tested portfolio</text>
      <Node x={10} y={168} w={100} h={48} tone="model" title="AI agent" lines={["picks its own tools,", "then writes"]} />
      <Node x={142} y={168} w={100} h={48} title={`${tools} tools`} lines={["performance, risk,", "stress, search"]} />
      <Arrow id={id} both d="M112,192 L140,192" />
      <Node x={10} y={244} w={100} h={48} tone="warn" title="Number check" lines={["each figure must", "match a source"]} />
      <Node x={142} y={244} w={100} h={48} tone="pass" title="Cited answer" lines={["or shown with", "a warning"]} />
      <Arrow id={id} d="M48,216 L48,242" />
      <Arrow id={id} tone="fail" d="M78,244 L78,218" />
      <text x={84} y={233} className="al fail">fails: try again</text>
      <Arrow id={id} tone="pass" d="M110,268 L140,268" />

      <rect x={268} y={124} width={252} height={178} rx={6} className="panelbox" />
      <text x={278} y={141} className="ptitle">2  Live portfolio dashboard</text>
      <text x={278} y={154} className="psub">Ranks news and answers questions on {holdings} holdings</text>
      <Node x={278} y={168} w={70} h={48} title="Filter" lines={["on this", "computer"]} />
      <Node x={359} y={168} w={70} h={48} tone="model" title="AI reader" lines={["one call per", "headline"]} />
      <Node x={440} y={168} w={70} h={48} tone="pass" title="Ranked" lines={["by effect", "in dollars"]} />
      <Arrow id={id} d="M348,192 L357,192" />
      <Arrow id={id} d="M429,192 L438,192" />
      <Node x={278} y={244} w={70} h={48} tone="model" title="AI agent" lines={[`${deskTools} tools,`, "live portfolio"]} />
      <Node x={359} y={244} w={70} h={48} tone="warn" title="Checks" lines={["numbers", "and quotes"]} />
      <Node x={440} y={244} w={70} h={48} tone="pass" title="Answer" lines={["cited, with", "its cost"]} />
      <Arrow id={id} d="M348,268 L357,268" />
      <Arrow id={id} d="M429,268 L438,268" />
      <Arrow id={id} tone="soft" d="M475,216 L475,224 L313,224 L313,242" />
      <text x={394} y={236} className="al" textAnchor="middle">the agent can read the ranking</text>

      {uses.map(([x, t, l]) => (
        <g key={x}>
          <Node x={x} y={322} w={122} h={36} tone="pass" title={t} lines={[l]} />
          <Arrow id={id} d={`M${x + 61},302 L${x + 61},320`} />
        </g>
      ))}
    </svg>
  );
}

/** The research agent's loop, with the failure path in red. */
function Harness({ tools, rounds, model }: { tools: number; rounds: number; model: string }) {
  const id = "har";
  return (
    <svg viewBox="0 0 520 176" role="img" aria-label="The agent loop: question and context go to the model, which calls tools; code checks each number; a failure goes back once and is then shown flagged">
      <Heads id={id} />
      <Node x={0} y={12} w={104} h={58} title="Context" lines={["the question, 7 rules,", `${tools} tool descriptions`]} />
      <Node x={134} y={12} w={112} h={58} tone="model" title="AI model" lines={[model, "reasoning on"]} />
      <Node x={276} y={12} w={112} h={58} tone="warn" title="Number check" lines={["code compares each", "figure to its source"]} />
      <Node x={418} y={12} w={102} h={58} tone="pass" title="Answer" lines={["every figure cited,", "ends with a verdict"]} />
      <Arrow id={id} d="M104,41 L132,41" />
      <Arrow id={id} d="M246,41 L274,41" />
      <Arrow id={id} tone="pass" d="M388,41 L416,41" />
      <Node x={134} y={114} w={112} h={58} title={`${tools} read-only tools`} lines={["it chooses which,", `up to ${rounds} rounds`]} />
      <Arrow id={id} d="M176,70 L176,112" />
      <Arrow id={id} d="M204,114 L204,72" />
      <text x={171} y={95} className="al" textAnchor="end">asks</text>
      <text x={209} y={95} className="al">results</text>
      <Node x={276} y={114} w={112} h={58} tone="fail" title="Sent back once" lines={["with a list of the", "figures that failed"]} />
      <Node x={418} y={114} w={102} h={58} tone="fail" title="Shown flagged" lines={["the reader sees", "what failed"]} />
      <Arrow id={id} tone="fail" d="M332,70 L332,112" />
      <text x={337} y={95} className="al fail">a figure fails</text>
      <Arrow id={id} tone="fail" d="M276,143 C254,143 262,84 240,72" />
      <Arrow id={id} tone="fail" d="M388,143 L416,143" />
      <text x={402} y={137} className="al fail" textAnchor="middle">again</text>
    </svg>
  );
}

/** Document search, and how often each ranking put the right passage in the top results. */
function Rag({ passages, k, recall, hits }: { passages: number; k: number; recall: [string, number][]; hits: (v: number) => string }) {
  const id = "rag";
  const x0 = 100, full = 372;
  return (
    <svg viewBox="0 0 520 164" role="img" aria-label={`Document search in five boxes, then the share of questions where the right passage was in the top ${k}: ${recall.map(([n, v]) => `${n} ${hits(v)}`).join(", ")}`}>
      <Heads id={id} />
      <Node x={0} y={18} w={96} h={48} title="Documents" lines={["split into", `${passages} passages`]} />
      <Node x={128} y={0} w={116} h={38} title="Search by keyword" lines={["BM25"]} />
      <Node x={128} y={46} w={116} h={38} tone="model" title="Search by meaning" lines={["local embedding model"]} />
      <Node x={276} y={18} w={104} h={48} title="Combine" lines={["reciprocal", "rank fusion"]} />
      <Node x={412} y={18} w={108} h={48} tone="pass" title={`Top ${k} passages`} lines={["cited by the agent", "like any other tool"]} />
      <Arrow id={id} d="M96,36 L126,21" />
      <Arrow id={id} d="M96,48 L126,63" />
      <Arrow id={id} d="M244,21 L274,36" />
      <Arrow id={id} d="M244,63 L274,48" />
      <Arrow id={id} d="M380,42 L410,42" />
      {recall.map(([name, v], i) => (
        <g key={name}>
          <text x={x0 - 8} y={114 + i * 20} className="tick" textAnchor="end">{name}</text>
          <rect x={x0} y={105 + i * 20} width={full * v} height={12} rx={2} className={`col ${i === recall.length - 1 ? "recall" : "mrr"}`} />
          <text x={x0 + full * v + 6} y={114.5 + i * 20} className="val">{hits(v)}</text>
        </g>
      ))}
      <line x1={x0} x2={x0} y1={100} y2={162} className="axis" />
    </svg>
  );
}

/** The one tool registry and the four things that call it. */
function Ways({ tools }: { tools: number }) {
  const id = "way";
  const ways: [string, string[]][] = [["Research agent", ["the loop above"]], ["MCP server", ["tools for any MCP client"]], ["LangChain", ["check available to use"]], ["Daily brief", ["code picks the tools"]]];
  return (
    <svg viewBox="0 0 520 88" role="img" aria-label={`${tools} tools serve the research agent, an MCP server, a LangChain adapter and the daily brief`}>
      <Heads id={id} />
      <Node x={0} y={0} w={520} h={28} title={`${tools} read-only tools over the pricing and risk code`} />
      {ways.map(([t, l], i) => (
        <g key={t}>
          <Node x={i * 133} y={48} w={121} h={38} tone={i === 0 ? "model" : "pass"} title={t} lines={l} />
          <Arrow id={id} d={`M${i * 133 + 60},28 L${i * 133 + 60},46`} />
        </g>
      ))}
    </svg>
  );
}

/** The headline reader: how many are left at each stage, and who does the work. */
function News({ found, read, moved, workers }: { found: number; read: number; moved: number; workers: number }) {
  const id = "news";
  return (
    <svg viewBox="0 0 520 124" role="img" aria-label={`News workflow: ${q(found)} headlines found, ${read} read by the model, ${moved} could move a market, ranked by dollar effect`}>
      <Heads id={id} />
      <text x={49} y={18} className="big" textAnchor="middle">{q(found)}</text>
      <text x={156} y={18} className="big" textAnchor="middle">{q(read)}</text>
      <text x={364} y={18} className="big" textAnchor="middle">{moved}</text>
      <text x={49} y={31} className="psub" textAnchor="middle">headlines found</text>
      <text x={156} y={31} className="psub" textAnchor="middle">stories to read</text>
      <text x={364} y={31} className="psub" textAnchor="middle">could move a market</text>
      <Node x={0} y={40} w={98} h={62} title="Find" lines={["a day of world", "news from GDELT"]} />
      <Node x={107} y={40} w={98} h={62} title="Filter" lines={["on this computer,", "no charge"]} />
      <Node x={214} y={40} w={92} h={62} tone="model" title="Read" lines={["one call each,", `${workers} at a time`]} />
      <Node x={315} y={40} w={98} h={62} tone="warn" title="Check" lines={["allowed values,", "exact quotes"]} />
      <Node x={422} y={40} w={98} h={62} tone="pass" title="Rank" lines={["dollar effect on", "each holding"]} />
      {[98, 205, 306, 413].map((x) => <Arrow key={x} id={id} d={`M${x},71 L${x + 8},71`} />)}
      <Arrow id={id} tone="soft" d="M500,122 L500,104" />
      <text x={494} y={119} className="al" textAnchor="end">change a holding: ranked again by code, with no AI call</text>
    </svg>
  );
}

/** A fixed path beside a chosen one: the two ways the dashboard uses a model. */
function Paths({ tools, rounds, seconds }: { tools: number; rounds: number; seconds: number }) {
  const id = "pth";
  return (
    <svg viewBox="0 0 250 104" role="img" aria-label={`Workflow: fixed steps with one model call. Agent: the model chooses among ${tools} tools for up to ${rounds} rounds and ${seconds} seconds`}>
      <Heads id={id} />
      <text x={0} y={19} className="tick">Workflow</text>
      <Node x={56} y={2} w={52} h={26} title="Filter" />
      <Node x={122} y={2} w={52} h={26} tone="model" title="Read" />
      <Node x={188} y={2} w={60} h={26} title="Rank" />
      <Arrow id={id} d="M108,15 L120,15" />
      <Arrow id={id} d="M174,15 L186,15" />
      <text x={0} y={67} className="tick">Agent</text>
      <Node x={56} y={49} w={74} h={30} tone="model" title="AI model" />
      <Node x={174} y={49} w={74} h={30} title={`${tools} tools`} />
      <Arrow id={id} both d="M132,64 L172,64" />
      <text x={152} y={96} className="al" textAnchor="middle">up to {rounds} rounds, {seconds} seconds in all</text>
    </svg>
  );
}

type Rate = { value: number; range: [number, number] };

/** Shares with their 95% ranges, one row each, on an axis from 0 to 100%. */
function Ranges({ rows, label }: { rows: { name: string; rate: Rate; muted?: boolean; group?: string }[]; label: string }) {
  const L = 78, R = 34, W = 250, rh = 21;
  const x = (v: number) => L + v * (W - L - R);
  const h = rows.length * rh;
  return (
    <svg viewBox={`0 0 ${W} ${h + 18}`} role="img" aria-label={`${label}: ${rows.map((r) => `${r.name} ${whole(r.rate.value)}`).join(", ")}`}>
      {[0, 0.5, 1].map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={0} y2={h} className="grid" />
          <text x={x(t)} y={h + 12} className="tick" textAnchor="middle">{whole(t)}</text>
        </g>
      ))}
      {rows.map((r, i) => {
        const y = i * rh + rh / 2;
        return (
          <g key={r.name}>
            <text x={L - 8} y={y + 3} className="tick" textAnchor="end">{r.name}</text>
            <line x1={x(r.rate.range[0])} x2={x(r.rate.range[1])} y1={y} y2={y} className={`whisker ${r.muted ? "b" : ""}`} />
            <circle cx={x(r.rate.value)} cy={y} r={4.2} className={`dot ${r.muted ? "b" : "final"}`} />
            <text x={W} y={y + 3} className="val" textAnchor="end">{whole(r.rate.value)}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** Two or more columns of horizontal bars from zero, with the value at the end of each. */
function Bars({ rows, max, label }: { rows: { name: string; value: number; text: string; muted?: boolean }[]; max: number; label: string }) {
  const L = 78, R = 44, W = 250, rh = 21;
  return (
    <svg viewBox={`0 0 ${W} ${rows.length * rh}`} role="img" aria-label={`${label}: ${rows.map((r) => `${r.name} ${r.text}`).join(", ")}`}>
      {rows.map((r, i) => {
        const w = (r.value / max) * (W - L - R);
        return (
          <g key={r.name}>
            <text x={L - 8} y={i * rh + 13} className="tick" textAnchor="end">{r.name}</text>
            <rect x={L} y={i * rh + 4} width={w} height={12} rx={2} className={`col ${r.muted ? "mrr" : "recall"}`} />
            <text x={L + w + 6} y={i * rh + 13.5} className="val">{r.text}</text>
          </g>
        );
      })}
      <line x1={L} x2={L} y1={0} y2={rows.length * rh} className="axis" />
    </svg>
  );
}

/** How each step was built with Claude Code: approval, parallel subagents, a hostile review. */
function Build() {
  const id = "bld";
  return (
    <svg viewBox="0 0 520 146" role="img" aria-label="How it was built: a plan Hrush approves, rules and tests first, subagents in parallel, a reviewer agent that tries to break it, a scored run, a journal entry">
      <Heads id={id} />
      <Node x={0} y={36} w={82} h={46} tone="warn" title="Plan" lines={["approved", "by me"]} />
      <Node x={98} y={36} w={82} h={46} title="Rules, tests" lines={["written before", "the code"]} />
      {["Subagent: data", "Subagent: screen", "Main agent: core"].map((t, i) => (
        <g key={t}>
          <Node x={204} y={6 + i * 38} w={104} h={30} tone="model" title={t} />
          <Arrow id={id} d={`M180,59 L202,${21 + i * 38}`} />
          <Arrow id={id} d={`M308,${21 + i * 38} L330,${49 + i * 10}`} />
        </g>
      ))}
      <Node x={332} y={36} w={88} h={46} tone="model" title="Reviewer agent" lines={["tries to break", "the work"]} />
      <Node x={438} y={36} w={82} h={46} title="Score, record" lines={["evaluation run,", "journal, commit"]} />
      <Arrow id={id} d="M82,59 L96,59" />
      <Arrow id={id} d="M420,59 L436,59" />
      <Arrow id={id} tone="fail" d="M376,82 C376,142 139,142 139,84" />
      <text x={258} y={140} className="al fail" textAnchor="middle">each fault becomes a failing test, then a fix</text>
    </svg>
  );
}

function Skill({ name, got, unit, children }: { name: string; got: string; unit: string; children: ReactNode }) {
  return <div className="skill"><h4>{name}</h4><p>{children}</p><p className="got"><b>{got}</b>{unit}</p></div>;
}

export default function Summary() {
  const eng = load("engineering"), ev = load("evaluation"), home = load("home"), brief = load("brief");
  const d = load("dashboard"), s = load("summary");
  const { settings: set, retrieval: rag, tokens: t, build: b } = eng;
  const saving = 1 - t.cost / t.cost_uncached;
  const f = home.headline.facts, replay = home.replay, n = s.news;
  const last = d.runs[d.runs.length - 1];
  const opening = replay.text.split("\n")[0].replaceAll("**", "").replace(/\s*\[T[\d, T]+\]/g, "");
  const first = d.runs.filter((r) => r.set === "first"), later = d.runs.filter((r) => r.set === "later");
  const recall: [string, number][] = [["Keyword", rag.methods.keyword.recall], ["Meaning", rag.methods.meaning.recall], ["Combined", rag.methods.fused.recall]];
  const hits = (v: number) => `${Math.round(v * rag.count)} of ${rag.count}`;
  const repo = home.links.repo;

  return (
    <>
    <p className="doc-bar">
      <span>The project summary, as printed. Every figure is read from the exported reports.</span>
    </p>
    <div className="report eng sum">
      {/* 1 ── both tools, and the skills behind them */}
      <Sheet n={1}>
        <p className="top"><b>Hrush Ambekar</b><span><a href={SITE}>Website</a> &nbsp;·&nbsp; <a href={repo}>Code on GitHub</a></span></p>
        <h1>Principles Lab</h1>
        <p className="lead">Two AI tools for a multi-asset portfolio. One answers research questions. The other ranks live news by its effect on the holdings. In both, code computes the figures and checks the AI&apos;s answers.</p>
        <figure data-figure="system"><Whole tools={eng.tools.length} deskTools={d.tools} holdings={d.holdings} passages={rag.passages} /></figure>
        <Roles />
        <h3>What I built, and the result</h3>
        <div className="skills">
          <Skill name="Agent harness" got={`${f.passed} of ${f.answers}`} unit="answers passed">My own tool loop, with read-only tools, step limits and one self-correction.</Skill>
          <Skill name="Dynamic workflows" got={`${n.seconds} s`} unit={`to read ${n.read} headlines`}>Agents choose their own steps. The news reader follows fixed ones, {n.workers} calls at once.</Skill>
          <Skill name="Guardrails" got={`${f.first} → ${f.final}`} unit="failed the check">Code traces each figure to its source and sends failures back.</Skill>
          <Skill name="Evaluation" got={`${s.agent_runs}`} unit="scored agent runs published">Each question asked three times and scored in code. A second AI model judges the dashboard&apos;s answers.</Skill>
          <Skill name="Document search (RAG)" got={hits(rag.methods.fused.recall)} unit="passages found">Keyword and meaning search combined, scored on whether the right passage is in the top {rag.k}.</Skill>
          <Skill name="Token optimisation" got={`${whole(saving)} less`} unit="than with no caching">A fixed prompt start that the model provider can cache, and flags for token spikes.</Skill>
          <Skill name="APIs and automation" got={`${brief.runs.by_status.verified} of ${brief.runs.total}`} unit="daily briefs passed checks">Prices, economic data, news and a model API, run on a schedule by GitHub Actions.</Skill>
          <Skill name="Models" got={cost(last.median_cost)} unit="median dashboard answer">DeepSeek for reasoning, a local embedding model for search, Claude as the judge.</Skill>
          <Skill name="Front end" got={`${last.median_seconds.toFixed(1)} s`} unit="median dashboard answer">Next.js and React over FastAPI. The screen shows each step the AI took.</Skill>
        </div>
      </Sheet>

      {/* 2 ── the research agent */}
      <Sheet n={2}>
        <h2>1. The research agent</h2>
        <p className="lead">Ask about the portfolio&apos;s returns, risk or losses in plain English. The AI decides which tools to use, and code checks the answer before anyone reads it.</p>
        <h3>The agent harness</h3>
        <figure data-figure="agent-harness"><Harness tools={eng.tools.length} rounds={set.max_tool_rounds} model={replay.model ?? set.model} /></figure>
        <Roles />
        <h3>One real answer, caught and corrected</h3>
        <div className="stages" data-figure="corrected-answer">
          <div className="stage"><h4>Question</h4><p>{replay.question}</p></div>
          <div className="stage"><h4>Tools it chose</h4>{replay.calls.map((c) => <p key={c.id}><span className="chip" style={{ marginLeft: 0 }}>{c.id}</span> {c.tool}</p>)}</div>
          <div className="stage bad"><h4>First draft: {replay.first_issues.length} figures rejected</h4>{replay.first_issues.map((i) => <p key={i.number}><b>{i.number}</b> {i.reason === "uncited" ? "had no citation" : "was not in the source it cited"}</p>)}</div>
          <div className="stage good"><h4>Final: {replay.numbers_traced} figures traced</h4><p>{opening}</p></div>
        </div>
        <h3>Document search (RAG)</h3>
        <p className="cap">For questions about method. The bars show how often the right passage was in the top {rag.k}, on {rag.count} test questions.</p>
        <figure data-figure="document-search"><Rag passages={rag.passages} k={rag.k} recall={recall} hits={hits} /></figure>
        <h3>One set of tools, four ways to use it</h3>
        <p className="cap">Each tool is written once. The same definitions serve all four.</p>
        <figure><Ways tools={eng.tools.length} /></figure>
      </Sheet>

      {/* 3 ── the live dashboard */}
      <Sheet n={3}>
        <h2>2. The live portfolio dashboard</h2>
        <p className="lead">A model portfolio of {d.holdings} holdings in {d.classes} asset classes. Change a holding, and the values, the news ranking and the answers change with it.</p>
        <figure>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className="shot" src={shot.src} width={shot.width} height={shot.height} alt="The dashboard: holdings on the left, a cited answer about interest rates on the right, and the steps the agent took along the bottom" />
        </figure>
        <p className="cap" style={{ marginTop: "1.5mm" }}>A real answer from 29 December 2026. The row at the bottom shows each step the agent took. {d.invented} holdings have invented terms, marked on screen.</p>
        <h3>The news workflow</h3>
        <p className="cap">One day of real headlines, {day(n.date)}. The AI reads each headline without seeing the portfolio, so one reading serves every later change. All {n.read} readings cost {cost(n.cost)}.</p>
        <figure data-figure="news-workflow"><News found={n.found} read={n.read} moved={n.could_move} workers={n.workers} /></figure>
        <Roles />
        <div className="half" style={{ marginTop: "6mm" }}>
          <div>
            <h3>Important headlines caught</h3>
            <p className="cap">AI reader against keyword rules, on {d.reader.headlines} headlines kept aside for the test. Bands are 95% ranges.</p>
            <Ranges label="Important headlines caught" rows={[{ name: "AI reader", rate: d.reader.model }, { name: "Keyword rules", rate: d.reader.keyword, muted: true }]} />
          </div>
          <div>
            <h3>Why a workflow and an agent</h3>
            <p className="cap"><b>News needs the same steps each time,</b> so code sets the order. <b>A question can need anything,</b> so the agent chooses.</p>
            <Paths tools={d.tools} rounds={s.desk.tool_rounds} seconds={s.desk.seconds} />
          </div>
        </div>
      </Sheet>

      {/* 4 ── evaluation, cost, and how it was built */}
      <Sheet n={4} airy>
        <h2>3. Tests, cost and how it was built</h2>
        <p className="lead">Runs that did not improve are included. One early run, made before review, was set aside.</p>
        <div className="half">
          <div>
            <h3>Research agent: answers that passed</h3>
            <p className="cap">Five runs. {ev.history[0].answers} answers each at first, {ev.history[ev.history.length - 1].answers} in the last. Checked in code. Questions and scoring changed between runs.</p>
            <Bars label="Answers that passed" max={1} rows={ev.history.map((r, i) => ({ name: `Run ${i + 1}`, value: r.pass_rate, text: pct(r.pass_rate) }))} />
          </div>
          <div>
            <h3>Dashboard agent: a stricter test</h3>
            <p className="cap">An answer must pass the code checks and be judged sound by a second AI model. Invented headlines; bands are 95% ranges.</p>
            <Ranges label="Dashboard answers that passed both checks" rows={[
              ...first.map((r, i) => ({ name: `Set A, run ${i + 1}`, rate: { value: r.rate, range: r.range } })),
              ...later.map((r, i) => ({ name: `Set B, run ${i + 1}`, rate: { value: r.rate, range: r.range } }))]} />
          </div>
        </div>
        <div className="half" style={{ marginTop: "10mm" }}>
          <div>
            <h3>Figures that failed the check</h3>
            <p className="cap">Research agent, latest run: before and after the guardrail sends an answer back.</p>
            <Bars label="Figures that failed the check" max={ev.history[ev.history.length - 1].unsupported_first} rows={[
              { name: "First draft", value: ev.history[ev.history.length - 1].unsupported_first, text: f.first, muted: true },
              { name: "Final answer", value: ev.history[ev.history.length - 1].unsupported_final, text: f.final }]} />
          </div>
          <div>
            <h3>Token cost of one full run</h3>
            <p className="cap">{whole(t.hit_share)} of {(( t.cache_hit + t.cache_miss) / 1e6).toFixed(1)} million prompt tokens came from the provider&apos;s cache. Both bars price the same tokens.</p>
            <Bars label="Cost of one run" max={t.cost_uncached} rows={[
              { name: "No cache", value: t.cost_uncached, text: cost(t.cost_uncached), muted: true },
              { name: "As run", value: t.cost, text: cost(t.cost) }]} />
          </div>
        </div>
        <h3 style={{ marginTop: "11mm" }}>How I built it with Claude Code</h3>
        <p className="cap">I set the direction and approved the main plans. Agents wrote and reviewed the code, and hooks ran the tests after file edits. The picture shows the later steps. Earlier ones used one coding agent and the reviewer.</p>
        <figure data-figure="build-process"><Build /></figure>
        <Roles />
        <p className="cap" style={{ marginTop: "3mm" }}><b>What the reviewer caught.</b> The first data code passed its own 44 tests, yet accepted shortened price histories and duplicate dates. Each fix started with a failing test. The reviewer ran {b.reviews} times in the first 12 steps.</p>
        <p className="limits-line"><b>Limits.</b> The number check confirms figures, not meaning: an answer can pass it and still be wrong. The test questions were written for this project, and there are no outside users yet. Set B was new to the agent only in its first run. The headline test had {d.reader.important} important headlines, labelled by an AI model, so its ranges are wide. It covers only headlines that passed the free filter, which kept an estimated {whole(d.reader.kept.value)} of those that could move a market ({whole(d.reader.kept.range[0])} to {whole(d.reader.kept.range[1])}). For important ones the estimate is {whole(d.reader.kept_important.value)}, from too few examples to rely on. The dashboard runs on my computer; the website shows stored results.</p>
        <p className="top links" style={{ margin: "3mm 0 0" }}><span><a href={SITE}>ambekarhrush.github.io/principles-lab</a></span><span><a href={repo}>github.com/ambekarhrush/principles-lab</a></span></p>
      </Sheet>
    </div>
    </>
  );
}
