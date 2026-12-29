// The page about the live dashboard (P17). The dashboard needs a server, so this page describes
// it, shows one dated picture of it, and publishes every scored run. Figures come from the export.
import type { Metadata } from "next";
import shot from "@/assets/live-portfolio.png";
import { Head, Table } from "@/components/ui";
import { load } from "@/lib/data";
import { cost, num, pct } from "@/lib/format";

export const metadata: Metadata = { title: "Live dashboard" };

const day = (iso: string) => new Date(iso.slice(0, 10)).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const range = (r: { range: [number, number] }) => `${pct(r.range[0], 0)} to ${pct(r.range[1], 0)}`;

export default function Dashboard() {
  const d = load("dashboard"), { repo } = load("home").links;
  const r = d.reader, x = d.mistake, last = d.runs[d.runs.length - 1];
  const report = (id: string) => `${repo}/blob/main/evals/live/results/${id}/report.md`;
  const [first, later] = [d.runs.filter((n) => n.set === "first"), d.runs.filter((n) => n.set === "later")];
  return (
    <>
      <section className="band top">
        <div className="wrap stack">
          <div>
            <p className="eyebrow">A second tool</p>
            <h1>The live portfolio dashboard</h1>
            <p className="lede">
              It ranks real headlines by their effect on a model portfolio of{" "}
              {d.holdings} holdings, and an agent answers questions about it. Code checks the agent&apos;s figures against their sources and flags any that do not match.
            </p>
            <div className="actions">
              <a className="btn" href={`${repo}#the-live-portfolio-dashboard`}>See it on GitHub</a>
              <a className="btn ghost" href="#results">Test results</a>
            </div>
          </div>
          <figure className="shot">
            <a href={shot.src} aria-label="Open the picture at full size">
              {/* A static export has no image server, so next/image would add nothing here. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={shot.src} width={shot.width} height={shot.height}
                alt="The dashboard. On the left, the holdings with their values and weights. On the right, the question 'What would a sharp rise in interest rates do to the portfolio?' and its answer: a loss of $292,852, or 0.29%, with sources marked and 12 of 12 numbers matching. Along the bottom, the steps the agent took." />
            </a>
            <figcaption>
              A picture of a real answer, asked on 29 December 2026 with prices of 24 December. The dashboard needs a server and
              API keys, so it runs on the presenter&apos;s computer and not on this site. The property loss in this answer also rests on
              invented terms, which the answer does not mention.
            </figcaption>
          </figure>
        </div>
      </section>

      <section className="band alt" id="how">
        <div className="wrap">
          <Head eyebrow="How it works" title="A workflow ranks the news, and an agent answers questions">
            <p className="sub">In the workflow, code decides every step. In the agent, the model decides which tools to call.</p>
          </Head>
          <div className="split systems">
            <div>
              <h3>News ranker</h3>
              <ol className="system">
                <li><span>Headlines come from GDELT, a free public news index. A small model on the same computer drops those unlike any example of market news.</span></li>
                <li><span>Repeats of a story are merged. A language model then reads each headline once, up to a limit for each news file. It records which market moves, which way and how unusually, and never sees the portfolio.</span></li>
                <li><span>Code checks each record, and refuses one that misquotes its headline.</span></li>
                <li><span>Code sizes the move from {d.shock_years} years of daily history, revalues every holding and ranks the headlines by net effect and freshness.</span></li>
              </ol>
              <p className="sub">Changing a weight ranks them again with no AI call, because the headlines have already been read.</p>
            </div>
            <div>
              <h3>Ask the portfolio</h3>
              <ol className="system">
                <li><span>The question is answered about one fixed copy of the portfolio and its news.</span></li>
                <li><span>The model chooses from {d.tools} read-only tools. It cannot change anything.</span></li>
                <li><span>Code compares the figures in the draft with the tool results they cite.</span></li>
                <li><span>If something does not match, the model may correct it once. What still does not match is flagged on screen.</span></li>
              </ol>
              <p className="sub">In the latest run of the later {last.questions} questions, the median time was {num(last.median_seconds, 1)} seconds and the median cost {cost(last.median_cost)}.</p>
            </div>
          </div>
        </div>
      </section>

      <section className="band" id="results">
        <div className="wrap stack">
          <div>
            <Head eyebrow="Test results" title={d.headline.title}>
              <p>
                An answer counts only if it passes the checks in code and a separate model, {last.judge}, finds no
                sentence that the results contradict or do not support. The tests use a fixed portfolio, saved prices and
                invented headlines, so that they can be published and repeated.
              </p>
              <p>
                The later questions were written by an agent that had seen no results. Their first run is the fairest
                figure here, because the agent was then changed again. Every scored run is listed.
              </p>
            </Head>
            <Table name="Every scored run of the agent"
              head={["Questions", "Run", "Passed by code", "Judged sound", "Both", "95% range"]}
              rows={[...first, ...later].map((n) => [
                <span key="q" className="run-of">{n.set === "first" ? "First" : "Later"} {n.questions}, asked {n.repeats} times<small>{n.before}</small></span>,
                <a key="r" href={report(n.id)}>{day(n.started)}, {n.commit.slice(0, 7)}</a>,
                `${n.code} of ${n.answers}`, `${n.sound} of ${n.answers}`,
                <b key="b">{`${n.both} of ${n.answers} (${pct(n.rate, 0)})`}</b>, range(n),
              ])} />
          </div>
          <div>
            <h3>The headline reader</h3>
            <p>
              Tested once on {r.headlines} real headlines that had passed the first filter, held back until its settings were final. Other AI
              agents had labelled them under a written rulebook. Only {r.important} were important, so the ranges are wide.
            </p>
            <Table name="The headline reader against keywords" head={["Important headlines it listed", "Share", "95% range"]}
              rows={[["Language model", <b key="m">{pct(r.model.value, 0)}</b>, range(r.model)], ["Keyword search", pct(r.keyword.value, 0), range(r.keyword)]]} />
            <p className="links"><a href={report(r.id)}>The reader&apos;s full report →</a></p>
          </div>
        </div>
      </section>

      <section className="band alt" id="wrong">
        <div className="wrap split systems">
          <div>
            <Head eyebrow="What it gets wrong" title="Some answers put a right number in a wrong sentence">
              <p>
                Code can check that a number exists. It cannot check that the sentence around it is true. The sentence
                shown is from an answer that passed every check in code. The judge caught it.
              </p>
              <p>
                The first filter is also weak: it kept an estimated {pct(r.kept.value, 0)} of the headlines that could
                move a market ({range(r.kept)}). The language model cannot find what the filter has dropped.
              </p>
            </Head>
          </div>
          <blockquote className="mistake">
            <p className="sub">Asked: “{x.question}” Part of the answer:</p>
            <p className="said">{x.sentence}</p>
            <p><b>{x.verdict === "contradicted" ? "Contradicted by the results." : "Not supported by the results."}</b> {x.why}</p>
            <p className="sub">T1 is the first tool result behind the answer.</p>
          </blockquote>
        </div>
      </section>

      <section className="band">
        <div className="wrap">
          <p className="note">
            The portfolio is invented and represents no real investor. Listed holdings use real market prices.{" "}
            {d.invented} of the {d.holdings} holdings have invented terms, valued from real market levels, and are marked. A headline&apos;s effect is what a move of that size has usually meant for these
            holdings, not a forecast. The snapshot in the footer belongs to the back-tested portfolio on the other pages.
          </p>
          <p className="links">
            <a href={`${repo}/blob/main/docs/build-journal/20-two-pages.md`}>How the dashboard was built →</a>
            <a href={`${repo}/blob/main/docs/build-journal/18-live-evaluation.md`}>How it was tested →</a>
            <a href={`${repo}/blob/main/METHODOLOGY.md#news-ranking`}>The formulas →</a>
          </p>
        </div>
      </section>
    </>
  );
}
