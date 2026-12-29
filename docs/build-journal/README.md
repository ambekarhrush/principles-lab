# Build journal

How Principles Lab was built, one entry per step, written from an AI engineer's point of view.

Each entry answers the same five questions so a reader can follow the reasoning, not just the result:

1. **Goal** — what this step had to achieve, and which principle or JD requirement it serves.
2. **Decisions** — the choices made, the alternatives considered, and why.
3. **What was built** — files, functions and tests.
4. **How it was verified** — the evidence that it works.
5. **What I'd do differently / next** — limitations and what the next step builds on.

| Step | Entry | Status |
| --- | --- | --- |
| 0 | [Foundations and written principles](00-foundations.md) | Done |
| 1 | [Data layer](01-data-layer.md) | Done |
| 2 | [Regime engine](02-regimes.md) | Done |
| 3 | [Construction engine](03-construction.md) | Done |
| 4 | [Back-test engine](04-backtest.md) | Done |
| 5 | [Risk engine](05-risk.md) | Done |
| 6 | [Attribution engine](06-attribution.md) | Done |
| 7 | [Data quality and reconciliation](07-reconciliation.md) | Done |
| 8 | [MCP server and AI analyst](08-analyst.md) | Done |
| 9 | [Evaluation harness](09-evaluation.md) | Done |
| 10 | [Front end](10-front-end.md) | Done |
| 11 | [Morning brief](11-morning-brief.md) | Built; the week of unattended runs has not started (no GitHub remote yet) |
| 12 | [Document search, run 5 and the notes](12-document-search.md) | Built and evaluated (101 of 105); public since 2026-12-21 |
| 13 | [The live portfolio and its valuations](13-live-portfolio.md) | Built |
| 14 | [The dashboard and its mechanism panel](14-dashboard.md) | Built |
| 15 | [Ranking the news against the portfolio](15-news-ranking.md) | Built, with invented headlines |
| 16 | [Real headlines, read by a model](16-real-headlines.md) | Built and run live; its accuracy is measured in step 18 |
| 17 | [The agent that answers about the portfolio on screen](17-live-agent.md) | Built and run live; its accuracy is measured in step 18 |
| 18 | [How often the live portfolio's two models are right](18-live-evaluation.md) | Measured: 59 of 72 answers to new questions; 93% of important headlines listed |
| 19 | [The dashboard without a connection](19-offline-demo.md) | Built |
| 20 | [Two pages, and the mechanism in one row](20-two-pages.md) | Built |
| 21 | [The missing verdict line, and a second retest](21-missing-verdict.md) | Measured: the fault is fixed, the score did not improve |
| 22 | [The dashboard on the public site](22-public-page.md) | Published |
| 23 | [A project summary to attach to a résumé](23-project-summary.md) | Published; one label corrected in step 24 |
| 24 | [The README and the engineering note, brought up to date](24-readme-and-engineering-note.md) | Reviewed and tested |

The agent harness used to build it, and a log of what the agent got wrong and how it was corrected, is in [HARNESS.md](HARNESS.md).

At the end of the project these entries become a visual "how it was built" walkthrough in the app and a PDF.
