# Harness log

How Principles Lab is being built with an AI coding agent. This is the raw material for the final "how it was built" visual and PDF.

## The harness

| Piece | File | Role |
| --- | --- | --- |
| Working agreement | `CLAUDE.md` | Standing rules: principles before code, tests before code, numbers from code, point-in-time data, public data only, honesty |
| Plan a step | `.claude/commands/step.md` | Plans each step from the spec and waits for approval |
| Document a step | `.claude/commands/journal.md` | Writes the journal entry and this log |
| Check everything | `.claude/commands/check.md` | Lint, tests, coverage, evals, summary |
| Independent reviewer | `.claude/agents/principles-reviewer.md` | A sceptical second-line review against the principles; does not edit |
| Test writer | `.claude/agents/test-writer.md` | Writes tests from hand-checked examples before the code exists |
| Guardrail hook | `.claude/settings.json` | Runs lint and tests after every edit; blocks reading `.env` |
| CI | `.github/workflows/ci.yml` | Same checks on every push |

The design mirrors the platform itself: write the principles, test them, automate, and keep a separate checker from the builder.

## Log

| Date | Step | Tools used | What the agent got wrong or Hrush corrected | Fix |
| --- | --- | --- | --- | --- |
| 2026-12-19 | 0 | Planning in Claude chat; repo, principles, config, tests and CI generated; harness files added | Spec's mockup quoted a 2000–2026 back-test, but several ETFs only launched in 2007 | Back-test start set to 2008 in `PRINCIPLES.md` and `plab/config.py` |
| 2026-12-19 | 1 | Plan mode; tests written before code; `principles-reviewer` subagent | First draft passed its own 44 tests but let truncated price histories, empty macro series, duplicate dates and edited snapshots through, and its hash changed on every download. A ten-point review caught all of it | Each fix landed with a failing test first (60 tests now). The `Makefile` now uses `.venv`, so `make check` runs the project's Python |
| 2026-12-19 | 1 | First real download; web search for the Chicago Fed release archive; second `principles-reviewer` pass | Validation blocked the first real build exactly where the planning flagged risk (growth vintages from 2011, high-yield spread from 2023). The agent proposed fixes and Hrush chose them; no finding was excused to get a green build. Hrush had pasted keys into the tracked `.env.example`; the agent moved them to `.env` before any commit | First-release archive from 53 Chicago Fed PDFs, reconciled with ALFRED; BAA10Y; BIL exempt from the stale check, reason in P1 |
| 2026-12-19 | 2 | `/step 2` plan approved by Hrush; tests before code; `principles-reviewer` subagent | The code had no look-ahead, but three written explanations claimed more than the data showed ("most" of the inflation failures came from 2008 and 2022; the worst-month and gold claims). The agent also misreported the test count to Hrush (130, actually 104) | Each claim recomputed independently and rewritten with exact figures; data age recorded and stated in P3; unlabelled months no longer averaged; test count corrected |
| 2026-12-19 | 3 | `/step 3` plan approved by Hrush; tests first; PyPortfolioOpt as an independent check; `principles-reviewer` subagent | The build's own invariant checks caught a solver tolerance set too tight (4 failed dates). The review found five measurement errors, including a misleading turnover definition and an initial purchase reported as maximum turnover | Expected returns rescaled (weights provably unchanged, tested); turnover includes cash; cash-window shortfall noted on 11 rebalances; capped infeasibility falls back to minimum variance; CSV keeps 10 significant figures |
| 2026-12-19 | 4 | `/step 4` plan approved by Hrush (five decisions); tests first; second implementation as a check; `principles-reviewer` run as a general-purpose agent with its own instructions (the named agent was not registered in this session) | The agent's first "independent recalculation" reused the engine's own trade list, so it could not catch a wrong schedule or band trigger, and the report overstated it as independent. It also left a duplicated config block, and its first written results claimed bond losses caused 2015 and 2018 (they were commodities and a mix) | The recalculation now finds its own trades and must match the trade list as well as NAV; lag-0 band path tested and checked; stale rates stop the run; DTB3 converted from discount to yield; every claim in the results recomputed by asset before it was written |
| 2026-12-19 | 5 | `/step 5` plan approved by Hrush (six decisions); tests first; stability check written to test a principle, not a result; `principles-reviewer` run as a general-purpose agent | The stability check found shrinkage changed nothing (2.43% vs 2.44% turnover), yet the agent's report and P6 still claimed "much more stability". Four silent fallbacks (stale factor weeks as zero change, missing betas as zero, missing environment split as equal, empty backtest as a pass). Hrush then said "do it yourself and continue", waiving the stop: the agent kept shrinkage and the rising-inflation basket unchanged and went on to Step 6 | P6 rewritten to state the measured result; every fallback now raises or is shown as missing, each with a test first; factor inputs disclosed as current-vintage |
