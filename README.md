# Principles Lab

**A multi-asset research platform that balances risk across economic environments, explains every number, and includes an AI research agent that cites its sources.**

Built by Hrush Ambekar as a public demonstration of investment analytics, systematic portfolio construction and trustworthy applied AI.

| Read | What it is |
| --- | --- |
| [Project summary (PDF, 4 pages)](docs/principles-lab-summary.pdf) | Both tools in diagrams: the agent harness, guardrails, document search, the news workflow, evaluation and cost |
| [Research note (PDF, 5 pages)](docs/principles-lab-research-note.pdf) | The portfolio, what the back-test found, risk, data integrity and the research agent's evaluation |
| [Engineering note (PDF, 3 pages)](docs/principles-lab-agent-harness.pdf) | The system end to end: data and model APIs, the agent harness, retrieval, evaluation, cost, and how it was built |

> Status: **the platform's 12 steps are built, tested and [published](https://ambekarhrush.github.io/principles-lab/).** From 2008 to 2026, after costs and financing, the All Weather-style portfolio returned 4.5% a year against 8.2% for 60/40, with the same −30.9% worst fall. The research agent answers by calling twelve read-only tools, and code checks every number before an answer is shown. In the latest evaluation (35 questions, 3 times each) 101 of 105 answers passed and 0.1% of numbers in final answers were unsupported (10.7% in first drafts, before the retry); every failure is [listed](METHODOLOGY.md#evaluation). Adding document search raised the run's cost from $0.14 to $0.26, reported rather than hidden. The morning brief runs on a schedule from GitHub Actions. See the [build journal](docs/build-journal/) for how each step was built and why.

## What it does

- Builds an All Weather-style portfolio from public ETF data, balancing risk across four growth and inflation environments.
- Back-tests it from 2008 against 60/40 and two other designs, including the periods where it fails.
- Monitors risk (expected shortfall, risk contributions, stress tests) and explains what changed and why.
- Attributes performance against a 60/40 benchmark.
- Reconciles its book against a synthetic administrator file and explains every break.
- Answers plain-English questions through an AI research agent that gets every number from the engines, and every method from the project's own documents, and cites it.
- Publishes measured data quality and AI quality, including failures.

## The live portfolio dashboard

A second tool in the same repository. It ranks real headlines by their effect on a portfolio, and answers questions about that portfolio. It runs on your own computer, because it needs a server and API keys. The public site [describes it](https://ambekarhrush.github.io/principles-lab/dashboard/).

![The dashboard: 36 holdings on the left, a cited answer about interest rates on the right, and the steps behind it along the bottom](web/assets/live-portfolio.png)

*A real answer, asked on 29 December 2026 with prices of 24 December. Its property loss also rests on invented terms, which the answer does not mention. The portfolio is invented and represents no real investor.*

- **News ranker.** A language model reads each headline once and records which market moves, which way and how unusually. It never sees the portfolio. Code then revalues all 36 holdings and ranks the headlines. Changing a weight ranks them again with no AI call.
- **Ask the portfolio.** An agent chooses from nine read-only tools. Code compares the figures with their sources, allows one correction, and flags what still does not match.
- **Working shown.** Private holdings and derivatives show each input and whether it is real, measured or assumed. 16 of the 36 have invented terms and are marked.

The agent's tests use a fixed portfolio, saved prices and invented headlines. The reader's use real ones.

| Tested on | Result | 95% range |
| --- | --- | --- |
| Agent: 24 questions it was not tuned on, asked 3 times each | [59 of 72](evals/live/results/desk-fresh-20261228-172151-c2492d9/report.md) answers passed the checks in code and were judged sound | 71% to 92% |
| The same questions, asked again after a later change | [56 of 72](evals/live/results/desk-fresh-20261229-122501-65619e6/report.md) | 65% to 88% |
| Headline reader: 200 held-out headlines, labelled by AI | [93%](evals/live/results/reader-held_out-20261228-170701-6933bce/report.md) of the important ones that passed the first filter, against 48% for keywords | 63% to 100% |

The main weaknesses are answers with a right number in a wrong sentence, and a free filter that drops relevant headlines before the model reads them. Both are measured in [step 18](docs/build-journal/18-live-evaluation.md); the design is in [docs/triage](docs/triage/DESIGN.md).

## How it's built

| Document | What it covers |
| --- | --- |
| [PRINCIPLES.md](PRINCIPLES.md) | Every rule the system follows, written in plain English before it was coded |
| [METHODOLOGY.md](METHODOLOGY.md) | Formulas, conventions and limitations |
| [Build journal](docs/build-journal/) | Step-by-step record of how it was built, from an AI engineer's point of view |
| [Build spec](docs/BUILD_SPEC.md) | The 12-step plan, architecture, data, engines, AI layer and evaluation |
| [Agent harness](docs/build-journal/HARNESS.md) | How it is built with an AI coding agent (`CLAUDE.md`, commands, subagents, hooks) and what was corrected along the way |

Built with Claude Code as the coding agent, with every step planned, reviewed and approved by Hrush Ambekar.

## Run it

```bash
make setup   # install
make check   # lint and tests
cp .env.example .env   # then add your FRED, Tiingo and DeepSeek keys
make data    # download, validate and snapshot
make ask Q="What drove performance versus 60/40 in 2022?"   # the research agent, cited answer
make rag-index   # build the document index and rerun the retrieval evaluation
make mcp     # serve the agent's twelve tools to any MCP client (stdio)
make app     # the web app on http://localhost:3000, built from the committed reports
make api     # in a second terminal: the live "Ask the portfolio" endpoint on :8000
make web-test   # unit tests, production build and browser tests (Playwright)
make brief      # refresh data, rerun the engines and write the morning brief (needs all three keys)
make pdf        # print the three PDFs from the site

# the live portfolio dashboard, on http://localhost:3000/live
make live        # download prices and value the portfolio
make news        # fetch and read a day of headlines
make dashboard   # the page and its server
```

The web app's pages are static files built from `reports/` and `briefs/` by `make export`; the public site is that static build on GitHub Pages. Only live questions, a local feature, need `make api` and a DeepSeek key.

## Disclaimer

A research demonstration using public data. Not investment advice. Not affiliated with Bridgewater Associates or the Dalio Family Office; it implements publicly described ideas.
