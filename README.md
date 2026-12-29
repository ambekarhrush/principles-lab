# Principles Lab

**Two AI tools for a multi-asset portfolio. One answers research questions. The other ranks live news by its effect on the holdings. In both, code computes the figures and checks the AI's answers.**

Built by Hrush Ambekar · [Website](https://ambekarhrush.github.io/principles-lab/) · [Project summary (PDF, 4 pages)](docs/principles-lab-summary.pdf) · [Engineering note (PDF, 4 pages)](docs/principles-lab-agent-harness.pdf) · [Research note (PDF, 5 pages)](docs/principles-lab-research-note.pdf)

![Four data sources feed a shared base of checked data, pricing code and searchable documents. The research agent and the live portfolio dashboard are both built on it.](docs/images/system.png)

*In every diagram: black is an AI model, white is code, amber is a guardrail and green is what the user gets.*

## What was built, and the result

| Skill | What was built | Result |
| --- | --- | --- |
| Agent harness | A tool loop with read-only tools, step limits and one self-correction | Research agent: 101 of 105 answers passed |
| Dynamic workflows | Agents choose their own steps; the news reader follows fixed ones, 32 calls at once | 878 headlines read in 18.5 seconds |
| Guardrails | Code traces each figure to its source and sends failures back | Research agent: figures that failed fell from 10.7% to 0.1% |
| Evaluation | Each question asked three times and scored in code; a second AI model judges the dashboard's answers | 10 scored agent runs published; one, made before review, set aside |
| Document search (RAG) | Keyword and meaning search, combined by rank | Right passage in the top 4 for 15 of 16 questions |
| Token optimisation | A fixed prompt start that the provider can cache, and flags for token spikes | Research agent: 58% less than with no caching |
| APIs and automation | Prices, economic data, news and a model API; a daily brief on GitHub Actions | [Every scheduled run is logged](briefs/runs.csv) |
| Models | DeepSeek for reasoning, a local embedding model for search, Claude as the judge | $0.0016 to $0.0021 for a median dashboard answer |
| Front end | Next.js and React over FastAPI; the screen shows each step the AI took | 4.5 to 5.4 seconds for a median dashboard answer |

## 1. The research agent

Ask about a back-tested portfolio's returns, risk or losses in plain English. The AI chooses from 12 read-only tools, and code checks the answer before anyone reads it. [Read stored answers](https://ambekarhrush.github.io/principles-lab/ask/).

![The agent loop: context goes to the model, which calls tools. Code compares each figure with its source. A failed draft goes back once, and an answer that fails again is shown flagged.](docs/images/agent-harness.png)

**One real answer, caught and corrected**

![A question about the portfolio, the tools the agent chose, the figures rejected in its first draft, and the final answer with every figure traced](docs/images/corrected-answer.png)

**Document search (RAG).** For questions about method, the agent searches 112 passages of the project's own documents. Combined search found the right passage for 15 of 16 test questions, against 13 of 16 for keywords and 14 of 16 for meaning alone.

![Document search: documents are split into passages, searched by keyword and by meaning, combined, and the top four are cited](docs/images/document-search.png)

The same tools are also served through an MCP server, a LangChain adapter and the daily brief.

## 2. The live portfolio dashboard

A model portfolio of 36 holdings in ten asset classes. Change a holding, and the values, the news ranking and the answers change with it. It runs on your own computer, because it needs a server and API keys. The website [describes it](https://ambekarhrush.github.io/principles-lab/dashboard/).

![The dashboard: holdings on the left, a cited answer about interest rates on the right, and the steps behind it along the bottom](web/assets/live-portfolio.png)

*A real answer, asked on 29 December 2026 with prices of 24 December. Its property loss also rests on invented terms, which the answer does not mention. The portfolio is invented and represents no real investor; 16 of the 36 holdings have invented terms and are marked.*

**The news workflow.** One day of real headlines, 28 December 2026: 45,696 found, 878 read by the AI, 17 that could move a market. (Headlines are not committed, so these counts cannot be reproduced from the repository.) The AI reader never sees the portfolio, so changing a holding ranks the news again with no AI call.

![The news workflow: find, filter, read, check, rank](docs/images/news-workflow.png)

**Questions.** A second agent chooses from 9 read-only tools, and code checks its figures and quotes.

## 3. How well it works

Every scored run of the dashboard's agent, oldest first in each set. An answer counts only if it passes the checks in code *and* a second AI model finds its meaning sound.

| Questions | Run | Passed both | 95% range |
| --- | --- | --- | --- |
| Set A, 40 questions asked 3 times | First run | [80 of 120](evals/live/results/desk-20261228-165147-456cb0f/report.md) | 57.5% to 75% |
| | After a fix written from the first run | [100 of 120](evals/live/results/desk-20261228-172252-c2492d9/report.md) | 77% to 89% |
| | After a repair for missing verdict lines | [99 of 120](evals/live/results/desk-20261229-122505-65619e6/report.md) | 74% to 90% |
| Set B, 24 questions asked 3 times | New to the agent | [59 of 72](evals/live/results/desk-fresh-20261228-172151-c2492d9/report.md) | 71% to 92% |
| | Asked again after the repair | [56 of 72](evals/live/results/desk-fresh-20261229-122501-65619e6/report.md) | 65% to 88% |

**The headline reader** caught [93%](evals/live/results/reader-held_out-20261228-170701-6933bce/report.md) of the important headlines that passed the first filter (range 63% to 100%), against 48% for keyword rules, on 200 headlines kept aside for the test, 16 of them important.

**The research agent** went from 86% to 96% of answers passed over five runs, while its questions and scoring also changed. With document search, the median answer to the same questions used 1.54 times as many tokens. Every failure is [listed](METHODOLOGY.md#evaluation).

### Limits

- The number check confirms figures, not meaning: an answer can pass it and still be wrong.
- The test questions were written for this project, and there are no outside users yet.
- The free filter before the headline reader is weak. It kept an estimated 26% of the headlines that could move a market (4% to 86%). It kept 8% of the important ones, an estimate from too few examples to rely on.
- The headline labels and the judgements of meaning come from an AI model, not a person.

## 4. How it was built

Built with Claude Code. Hrush set the direction and approved the main plans; agents wrote and reviewed the code. Rules and tests came before the code, and a separate reviewer agent tried to break each step.

![The build process of the later steps: an approved plan, rules and tests first, subagents in parallel, a reviewer agent, then scoring and a journal entry](docs/images/build-process.png)

| Document | What it covers |
| --- | --- |
| [PRINCIPLES.md](PRINCIPLES.md) | The rules the system follows, in plain English |
| [METHODOLOGY.md](METHODOLOGY.md) | Formulas, conventions and limitations |
| [Build journal](docs/build-journal/) | Each step: what was built, what went wrong and why |
| [Agent harness log](docs/build-journal/HARNESS.md) | How the coding agent was directed, and what was corrected |
| [Build spec](docs/BUILD_SPEC.md) | The original 12-step plan |
| [Dashboard design](docs/triage/DESIGN.md) | The plan for the live dashboard |

## The portfolio behind the research agent

An All Weather-style portfolio of public ETFs that balances risk across four growth and inflation environments. From 2008 to 2026, after costs and financing, it returned 4.5% a year against 8.2% for 60/40, with the same −30.9% worst fall. The [research note](docs/principles-lab-research-note.pdf) explains why, and covers risk, attribution and a reconciliation exercise.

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
