# Principles Lab

**A multi-asset analytics platform that balances risk across economic environments, explains every number, and includes an AI analyst that cites its sources.**

Built by Hrush Ambekar as a public demonstration of investment analytics, systematic portfolio construction and trustworthy applied AI.

> Status: **Step 7 of 12 — reconciliation built. Against a synthetic administrator file with five planted breaks (a missed split, a stale price, one-day-late pricing, a missing dividend, a duplicate record), it found and correctly classified all five, in the demo and in 50 random placements, with no false alarms on 151,894 clean position-days. Earlier steps: from 2008 to 2026, after costs and financing, environment risk parity returned 4.5% a year against 8.2% for 60/40.** See the [build journal](docs/build-journal/) for how each step was built and why.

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
cp .env.example .env   # then add your FRED and Tiingo keys
make data    # download, validate and snapshot
```

## Disclaimer

A research demonstration using public data. Not investment advice. Not affiliated with Bridgewater Associates or the Dalio Family Office; it implements publicly described ideas.
