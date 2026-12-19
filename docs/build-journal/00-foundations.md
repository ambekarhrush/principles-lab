# Step 0 — Foundations and written principles

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Set up a project that can grow into a production-quality platform, and write down the rules it will follow **before** writing any analytics.

This mirrors the method Ray Dalio describes for DFO: write cause-and-effect principles, back-test them, then automate them, so an AI can apply them and explain itself. It also serves the JD's demand for outputs that are "accurate, auditable and explainable".

## Decisions

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| Where rules live | `PRINCIPLES.md` (plain English) + `plab/config.py` (parameters) | Rules scattered in code; a YAML config | Plain English is reviewable by investors; one Python module gives type checking and a single source of truth for engineers |
| Rule format | "Rule / Because / Code / Evidence / Status" | Free text | Forces every rule to have a reason, an implementation and a test, so nothing is unexplained |
| Language | Python 3.11 | R, Julia | Industry standard for investment analytics; best AI and data ecosystem |
| Package layout | One installable package `plab`, one module per engine | Notebooks; one large script | Testable, importable by the API and MCP server, no copy-paste between layers |
| Testing from day 0 | Config consistency tests now | Add tests later | Tests written first define "correct" before the code exists; CI catches drift between the principles and the config |
| CI | GitHub Actions running lint and tests on every push | None | Every commit is checked; the green badge is visible evidence of discipline |
| Build journal | One markdown entry per step | A single long README | Shows the reasoning at each step; becomes the "how it was built" walkthrough later |

## What was built

- `PRINCIPLES.md` — twelve principles (P1–P12) covering data, regimes, construction, risk, rebalancing, testing, reconciliation and AI behaviour.
- `plab/config.py` — every parameter named in the principles, in one place: universe, environment map, regime rules, risk estimation, volatility target, leverage cap, rebalancing bands, costs, back-test dates, stress periods, tolerances, benchmark.
- `tests/test_config.py` — 14 tests checking the configuration is internally consistent and matches `PRINCIPLES.md`.
- `pyproject.toml`, `Makefile`, `.github/workflows/ci.yml`, `README.md`, `METHODOLOGY.md`, this journal.
- Empty folders for later steps: `data/`, `mcp_server/`, `agent/`, `evals/`, `api/`, `web/`.

## How it was verified

- `make check` passes: lint clean, all tests pass.
- The tests check, among other things, that every environment has at least two assets, every non-cash asset protects against at least one environment, cash is in no basket, the benchmark sums to 100%, and every asset in the config is named in `PRINCIPLES.md`. A change to one without the other fails CI.

## The AI engineer's view

The most important design choice in this step is the separation of **what the system believes** (principles), **how it's parameterised** (config) and **how it computes** (engines, from Step 1). Later, the AI analyst will be able to read the principles and cite them alongside numbers — so when someone asks "why is the portfolio 40% in bonds?", the answer can point to P5 and P7 *and* to the computed risk contributions. That is what makes the AI's reasoning challengeable rather than a black box.

## Limitations and next

- The environment map (P4) follows the public description of All Weather; Step 2's regime performance table will test whether each asset actually behaves as mapped, and the map may change.
- Parameters are reasonable defaults, not optimised. Step 4 will include sensitivity tests rather than tuning to the back-test (which would overfit).
- **Next: Step 1 — data layer.** Needs a decision on the price data provider.
