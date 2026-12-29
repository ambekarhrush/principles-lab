// The home page: what Principles Lab is, in one screen, then how it works, whether it works,
// what it analyses and how it was built. Every figure is read from the export (P10).
import Link from "next/link";
import { LineChart } from "@/components/charts";
import { Replay } from "@/components/replay";
import { load } from "@/lib/data";
import { num, pct } from "@/lib/format";

const ERP = "environment_risk_parity", SF = "sixty_forty";

export default function Home() {
  const home = load("home"), ev = load("evaluation"), eng = load("engineering"), ov = load("overview");
  const f = home.headline.facts, m = ev.metrics, runs = ev.history, t = eng.tokens, b = eng.build;
  const E = ov.performance[ERP], S = ov.performance[SF];
  const before = runs.length > 1 ? runs[runs.length - 2] : null;
  const layers: [string, string, string][] = [
    ["Data", "Public prices and macro data",
      `Daily prices for ${eng.settings.etfs} ETFs from Tiingo; macro series from FRED and ALFRED as first published, so nothing uses data that was not yet known. Validated, then frozen into a hashed snapshot.`],
    ["Engines", "Tested Python calculations",
      "Portfolio construction, back-test, risk, regimes, attribution and reconciliation, each tested against hand-checked examples before it was written."],
    ["Research agent", `${eng.settings.model}, ${eng.tools.length} read-only tools`,
      "It answers by calling the engines and searching the project's own documents. It never works a number out itself."],
    ["Checker", "Code, not a model",
      `Every number in a draft must match a tool result it cites. If one does not, the draft goes back ${eng.settings.retries === 1 ? "once" : `${eng.settings.retries} times`}; anything still unsupported is flagged on screen.`],
  ];
  return (
    <>
      <section className="band home-hero">
        <div className="wrap hero-grid">
          <div className="hero-copy">
            <p className="eyebrow">Principles Lab · Hrush Ambekar</p>
            <h1>A research agent for a multi-asset portfolio that cannot make numbers up</h1>
            <p className="lede">
              Ask it about returns, risk or attribution. It answers by calling tested engines, and code checks every
              number against what the tools returned before the answer is shown. Public data, open code.
            </p>
            <div className="actions">
              <Link className="btn" href="/ask">Ask the portfolio</Link>
              <Link className="btn ghost" href="/engineering">How it&apos;s built</Link>
              <a className="btn ghost" href={home.links.repo}>GitHub</a>
            </div>
          </div>
          <Replay replay={home.replay} />
        </div>
        <div className="wrap">
          <dl className="figures">
            <div><dt>Answers that passed</dt><dd>{f.passed} of {f.answers}</dd><dd className="fine">{ev.run.questions} questions, asked {ev.run.repeats} times each</dd></div>
            <div><dt>Unsupported numbers</dt><dd>{f.first} → {f.final}</dd><dd className="fine">first draft → final answer</dd></div>
            <div><dt>Out-of-scope questions declined</dt><dd>{pct(home.refusal_accuracy, 0)}</dd><dd className="fine">forecasts and advice</dd></div>
            <div><dt>Cost of the whole run</dt><dd>${num(m.total_cost)}</dd><dd className="fine">{m.answers} answers, {pct(t.hit_share, 0)} of input from cache</dd></div>
          </dl>
        </div>
      </section>

      <section className="band" id="how">
        <div className="wrap">
          <p className="eyebrow">How it works</p>
          <h2>Four layers, and the model is only one of them</h2>
          <ol className="layers">
            {layers.map(([name, sub, text], i) => (
              <li key={name}>
                <span className="n">{i + 1}</span>
                <h3>{name}</h3>
                <p className="layer-sub">{sub}</p>
                <p>{text}</p>
              </li>
            ))}
          </ol>
          <p className="sub">
            The same tools serve this site, a scheduled morning brief, an MCP server and a LangChain adapter.{" "}
            <Link href="/engineering">See the full system →</Link>
          </p>
        </div>
      </section>

      <section className="band alt" id="evidence">
        <div className="wrap split">
          <div>
            <p className="eyebrow">Does it work?</p>
            <h2>Measured on a fixed question set, with every failure published</h2>
            <p>
              {ev.run.questions} questions, each asked {ev.run.repeats} times and scored by code: the right numbers, the right
              tools, a clear verdict, and declining forecasts and advice. {runs.length} runs so far.
            </p>
            {before && t.searched_other !== undefined ? (
              <p className="note">
                Run {runs.length} added document search. The pass rate rose, but the agent also searched documents in{" "}
                {t.searched_other} of {t.other_answers} answers that did not need it, and the run cost went from $
                {num(before.total_cost)} to ${num(m.total_cost)}. The run report caught it; it is published, not hidden.
              </p>
            ) : null}
            <p className="links">
              <Link href="/ask">Read every stored answer, failures included →</Link>
              <Link href="/evaluation">Evaluation details →</Link>
            </p>
          </div>
          <div className="runs" role="table" aria-label="Pass rate and unsupported numbers in final answers, by run">
            <div role="row" className="runs-head">
              <span role="columnheader">Run</span><span role="columnheader">Pass rate</span><span role="columnheader">Unsupported, final</span>
            </div>
            {runs.map((r, i) => (
              <div role="row" key={r.id}>
                <span role="cell">{i + 1}</span>
                <span role="cell" className="meter"><i style={{ width: `${r.pass_rate * 100}%` }} /><b>{pct(r.pass_rate)}</b></span>
                <span role="cell" className="num">{pct(r.unsupported_final)}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="band" id="portfolio">
        <div className="wrap split">
          <div>
            <p className="eyebrow">What it analyses</p>
            <h2>{ov.hero.title}</h2>
            <p>
              An All Weather-style portfolio that spreads risk evenly across rising and falling growth and inflation,
              back-tested from {ov.lede.facts.start} against 60/40 after trading and borrowing costs. It trailed 60/40,
              and the site says so first.
            </p>
            <dl className="mini">
              <div><dt>Annual return</dt><dd>{pct(E.cagr)}</dd><dd className="fine">60/40 {pct(S.cagr)}</dd></div>
              <div><dt>Sharpe ratio</dt><dd>{num(E.sharpe)}</dd><dd className="fine">60/40 {num(S.sharpe)}</dd></div>
              <div><dt>Worst fall</dt><dd>{pct(E.max_drawdown)}</dd><dd className="fine">60/40 {pct(S.max_drawdown)}</dd></div>
            </dl>
            <p className="links"><Link href="/portfolio">Portfolio results, risk and attribution →</Link></p>
          </div>
          <div>
            <p className="chart-title">{ov.growth.title}</p>
            <div className="legend">
              <span><i style={{ background: "var(--erp)" }} />All Weather</span>
              <span><i style={{ background: "var(--sf)" }} />60/40</span>
            </div>
            <LineChart dates={ov.growth.dates} ticks={[1, 2, 3, 4]} zero={1} format="money" height={240}
              label="Growth of one dollar, All Weather and 60/40"
              lines={[
                { key: SF, name: "60/40", colour: "var(--sf)", values: ov.growth.series[SF], width: 1.5 },
                { key: ERP, name: "All Weather", colour: "var(--erp)", values: ov.growth.series[ERP] },
              ]} />
          </div>
        </div>
      </section>

      <section className="band alt" id="built">
        <div className="wrap split">
          <div>
            <p className="eyebrow">How it was built</p>
            <h2>Built with Claude Code, checked by a separate reviewer agent</h2>
            <p>
              Each step was planned and approved by Hrush, built tests first, then reviewed by a separate agent against
              the project&apos;s written principles before it was committed. The build journal records what went wrong
              as well as what worked.
            </p>
            <p className="links">
              <a href={home.links.engineering_note}>Engineering note (PDF) →</a>
              <a href={`${home.links.repo}/tree/main/docs/build-journal`}>Build journal →</a>
              <Link href="/principles">The principles →</Link>
            </p>
          </div>
          <dl className="mini">
            <div><dt>Tool calls by the coding agent</dt><dd>{b.tool_calls.toLocaleString("en-GB")}</dd></div>
            <div><dt>Subagents run</dt><dd>{b.subagents}</dd></div>
            <div><dt>Principle reviews by the reviewer agent</dt><dd>{b.reviews}</dd></div>
          </dl>
        </div>
      </section>

      <section className="band read">
        <div className="wrap">
          <h2>Read more</h2>
          <ul className="reads">
            <li><a href={home.links.engineering_note}><b>Engineering note</b><span>PDF, 4 pages. The system, the agent harness, retrieval, the live dashboard, evaluation and cost.</span></a></li>
            <li><a href={home.links.research_note}><b>Research note</b><span>PDF, 5 pages. The portfolio, what the back-test found, and how the agent was tested.</span></a></li>
            <li><Link href="/dashboard"><b>Live dashboard</b><span>A second tool: real headlines ranked against a portfolio, and an agent that answers about it.</span></Link></li>
            <li><a href={home.links.repo}><b>Code on GitHub</b><span>Every engine, test, evaluation run and journal entry.</span></a></li>
          </ul>
        </div>
      </section>
    </>
  );
}
