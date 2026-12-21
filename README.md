# Principles Lab

**A multi-asset analytics platform that balances risk across economic environments, explains every number, and includes an AI analyst that cites its sources.**

Built by Hrush Ambekar as a public demonstration of investment analytics, systematic portfolio construction and trustworthy applied AI.

> Status: **Step 11 of 12 — the site and the morning brief are built and tested locally; the repository is not yet on GitHub, so the site is not published and no scheduled run has happened. Ten pages show every engine with titles written from the data, each chart with a table view, and every page stamped with its data snapshot. The AI analyst answers by calling eleven read-only tools, and code checks every number before an answer is shown; the site is static, so the Ask page shows all 30 evaluation questions with their stored answers and the tool call behind each cited number. In the latest evaluation run, 85 of 90 answers passed, 1.1% of numbers in final answers were unsupported (11.4% in first drafts, before the retry) and 14 of 15 out-of-scope questions were declined, down from 15 of 15 in the run before; every failure is [listed](METHODOLOGY.md). One local run of the morning brief passed its number check (cost $0.0024). From 2008 to 2026, after costs and financing, environment risk parity returned 4.5% a year against 8.2% for 60/40.** See the [build journal](docs/build-journal/) for how each step was built and why.

## What it will do

- Build an All Weather-style portfolio from public ETF data, balancing risk across four growth and inflation environments.
- Back-test it from 2008 against 60/40 and other approaches, including the periods where it fails.
- Monitor risk (expected shortfall, risk contributions, stress tests) and explain what changed and why.
- Attribute performance against a 60/40 benchmark.
- Reconcile data from two sources and explain every break.
- Answer plain-English questions through an AI analyst that gets every number from the analytics engine and cites it.
- Publish measured data quality and AI quality, including failures.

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
make ask Q="What drove performance versus 60/40 in 2022?"   # the AI analyst, cited answer
make mcp     # serve the analyst's eleven tools to any MCP client (stdio)
make app     # the web app on http://localhost:3000, built from the committed reports
make api     # in a second terminal: the live "Ask the portfolio" endpoint on :8000
make web-test   # unit tests, production build and browser tests (Playwright)
make brief      # refresh data, rerun the engines and write the morning brief (needs all three keys)
```

The web app's pages are static files built from `reports/` and `briefs/` by `make export`; the public site is that static build on GitHub Pages. Only live questions, a local feature, need `make api` and a DeepSeek key.

## Disclaimer

A research demonstration using public data. Not investment advice. Not affiliated with Bridgewater Associates or the Dalio Family Office; it implements publicly described ideas.
