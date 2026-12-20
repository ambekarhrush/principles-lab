# Principles Lab

**A multi-asset analytics platform that balances risk across economic environments, explains every number, and includes an AI analyst that cites its sources.**

Built by Hrush Ambekar as a public demonstration of investment analytics, systematic portfolio construction and trustworthy applied AI.

> Status: **Step 9 of 12 — AI analyst built and evaluated. It answers questions by calling eleven read-only tools over the engines and cites every number; code checks each number against the cited tool's data before the answer is shown. On a 30-question golden set asked three times, 85 of 90 answers passed every check in the latest run, all 15 out-of-scope questions were declined, and 0.6% of numbers in final answers were unsupported (7.8% in first drafts, before the retry), at a median $0.0014 an answer. An LLM judge rated faithfulness 3.9 of 5: values right, meaning sometimes wrong. Three runs and every failure are [classified in the journal](docs/build-journal/09-evaluation.md#results). Earlier steps: from 2008 to 2026, after costs and financing, environment risk parity returned 4.5% a year against 8.2% for 60/40.** See the [build journal](docs/build-journal/) for how each step was built and why.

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
```

## Disclaimer

A research demonstration using public data. Not investment advice. Not affiliated with Bridgewater Associates or the Dalio Family Office; it implements publicly described ideas.
