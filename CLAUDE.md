# CLAUDE.md — working agreement for Principles Lab

You are helping Hrush Ambekar build Principles Lab: a public, All Weather-style multi-asset analytics platform with an AI analyst that cites every number. It is a portfolio project for an Investment Associate – Analytics / Investment AI Specialist role at the Dalio Family Office, so it must be accurate, explainable, tested and well documented. How it was built (this harness included) is part of what we show.

## Read first, every session

1. `PRINCIPLES.md` — the rules the system follows. The code must implement them exactly.
2. `docs/BUILD_SPEC.md` — the 12-step plan, data, engines, AI layer, evaluation, front end.
3. `docs/HANDOFF.md` — context and decisions carried over from planning.
4. `docs/build-journal/` — what has been built so far and why.

## Non-negotiable rules

- **Principles before code.** If a step needs a new rule or parameter, add it to `PRINCIPLES.md` (with Rule / Because / Code / Evidence / Status) and `plab/config.py` first, in the same change. Never hard-code a parameter outside `plab/config.py`.
- **Tests before code.** For every calculation, write a test from a hand-checked example first (see `.claude/agents/test-writer.md`), then implement. Invariants must hold: weights sum to 1, risk contributions sum to portfolio volatility, attribution effects sum to active return (tolerances in `plab/config.py`).
- **Numbers come from code.** The AI analyst never computes numbers; it calls tools and cites them (P11).
- **Point-in-time only.** No look-ahead: macro data from ALFRED vintages with the publication lag (P2).
- **Public and synthetic data only.** Never use, reference or imitate anything from Hrush's employer. Never commit API keys; read them from `.env`.
- **Honesty over flattery.** Report back-test failures (2022 especially) and evaluation failures plainly. Never tune parameters to improve back-test results.
- **Hrush must understand every line.** Explain non-obvious choices in docstrings and in the journal; prefer clear code over clever code.

## Workflow per step

1. `/step <n>` — plan the step from `docs/BUILD_SPEC.md`, list files and tests, wait for Hrush's go-ahead.
2. Build with tests first; run `make check` until green.
3. Ask the `principles-reviewer` subagent to review the step against `PRINCIPLES.md`; fix findings.
4. `/journal <n>` — write the build-journal entry and append to `docs/build-journal/HARNESS.md`.
5. `/check` — final lint, tests, coverage; summarise what changed for Hrush to review.
6. Stop. Hrush reviews before the next step.

## Conventions

- Python 3.11+, package `plab`, one module per engine, pure typed functions with docstrings.
- Simple returns across assets, geometric compounding across time, 252 trading days per year.
- pandas DataFrames indexed by date; tickers as columns; decimals, not percentages, internally.
- Ruff for lint (`make lint`), pytest for tests (`make test`), coverage target 85% on `plab`.
- Commit messages: `step-<n>: <what>`; one logical change per commit.

## Commands

- `make setup` · `make check` · `make data` (Step 1) · `make backtest` (Step 4) · `make eval` (Step 9) · `make app` (Step 10)
