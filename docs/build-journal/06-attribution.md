# Step 6 — Attribution engine

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Explain where each strategy's return differed from 60/40, by asset and by environment, with effects that sum to the active return in every month, year and over the full period (P10).

## Decisions

Hrush said "do it yourself and continue" at the end of Step 5, so the agent made these calls without the usual plan approval. Each was written into P10 before the engine was run.

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| Benchmark | Step 4's own 60/40 back-test, with its bands, costs and financing | A 60/40 rebalanced daily without costs | Active return is then exactly the gap between two NAVs already reported |
| Frequency | Daily Brinson-Fachler, linked with Carino into months, years and the full period | Monthly holdings only | Holdings change daily with drift and band trades; monthly effects would leave an unexplained residual |
| Financing and costs | Segments of their own, taken from the back-test's records | Folded into the cash segment | Keeps leverage costs visible and lets each day's NAV return be checked exactly |
| Environment view | Holdings split as in P6: environment risk parity by its basket positions, the others and 60/40 equally | Equal split for everyone | Uses each target's own logic; the same split as the risk report |
| Segments with no weight on one side | Outside the benchmark, r_b = r_p; not held, r_p = r_b | Leave them out | Their effect then shows entirely as allocation, and the effects still sum |
| What allocation is measured against | The benchmark's return B (standard Brinson-Fachler) | The cash rate that funds the overweights | Fixed in P10 before the run; see Limitations |

## What was built

- **`plab/attribution.py`:**
  - `daily_parts` splits each day's NAV return into holdings, financing and trading costs.
  - `environment_segments` divides holdings into the four environment sleeves and cash.
  - `brinson_fachler` and `carino_factor` / `link_carino` compute and link the effects.
  - The P10 checks, the report and `make attribution`.
- **`plab/construct.py`:** `risky_assets`, so attribution rebuilds each target's covariance from exactly the same assets in the same order.
- **`plab/risk.py`:** `active_split` made public so attribution reuses it.
- **`plab/config.py`:** the benchmark, the strategies attributed, the strategy whose split defines the environment view, the linking periods and the decomposition tolerance.
- **Tests:** `tests/test_attribution.py`, 17 tests.
- **Output:** `reports/attribution/cf6160b6d859a91b/`: linked monthly effects for each strategy and the summary.

## How it was verified

- **Hand-checked examples**, each with its arithmetic in the test:
  - **The textbook case:** 60/40 at 10% and 2% against 50/50 at 8% and 4%, giving allocation .004, selection 0 and interaction .004.
  - **A segment outside the benchmark** is all allocation; one the strategy does not hold has no selection.
  - **Carino:** k = ln(1.10/1.05)/.05 = .93040. The limit 1/(1 + R) holds when R = B, and when they differ by one rounding step.
  - **Linking:** a two-day example links allocation to .008039. Linked effects sum to −2.6%, the compounded active return.
  - **The daily NAV split:** 1.5× an asset that rises 10%, with 0.5 borrowed over one night at 5%.
- **On an engine run** with costs and borrowing, holdings, financing and costs explain the NAV return to 1e-14 every day.
- **On the real data:**
  - Effects sum to active return within 1.6e-13 for every month, year and the full period, in both views.
  - Yearly and full-period active returns match Step 4's NAV file exactly.
- **Rerun:** byte-identical files.
- **Independent review** (`principles-reviewer`, run as a general-purpose agent) found nothing critical.
  - **Its own code** reproduced the daily NAV split (largest gap 9e-16) and the 2008, 2013 and 2022 effects by environment (to 1e-11). It also reproduced the full-period allocations by asset and the split behind each traded target.
  - **Four important findings:**
    - The report's note said the risky overweights carry a "matching" negative allocation to the cash line. They do not: +226.8 against −181.8 for environment risk parity.
    - A missing value would be silently skipped by the P10 checks.
    - The environment split was rebuilt by a second path, with assets in a different order and no test that it matched.
    - The checks' failure branches had no tests.
  - **Four minor findings:**
    - "Exactly zero" overstated a falling-inflation allocation of 0.001 points;
    - several hard-coded names, periods and the "19 years" text;
    - partial first and last years unlabelled;
    - a docstring.

  All were fixed with tests: a missing BIL price on a borrowing day now fails the check, and the split is shown to reproduce the traded targets. A new target's split is now used from the day after its trade, and a forced failure blocks the report.

## The AI engineer's view

The numbers were right from the first run. What the review caught was the explanation. The cash line showed +227 points, so the agent wrote a note to stop readers from taking that as value added. But the note claimed the risky overweights carried a "matching" loss, which nothing in the formula guarantees. The fix was to print both figures and say that only their sum means anything.

The agent also wrote checks that pandas would quietly pass on missing data, because `max()` and `sum()` skip NaN. A reconciliation check that cannot see missing data guards nothing. It now fails on any missing value.

## Results

Snapshot `cf6160b6d859a91b`, 1 February 2008 to 18 December 2026, environment view, points of compounded return.

| Strategy | Return | 60/40 | Active | Allocation | Selection | Interaction | Financing | Costs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 128.0% | 343.2% | −215.3 | +45.0 | −214.0 | −15.6 | −28.9 | −1.6 |
| Asset risk parity | 141.2% | 343.2% | −202.0 | +145.1 | −221.6 | −96.6 | −27.0 | −2.0 |
| Mean-variance | 250.3% | 343.2% | −92.9 | +182.3 | −97.3 | −136.7 | −26.1 | −15.0 |

- **The gap built up over many years.** Environment risk parity was ahead of 60/40 in only 7 of 19 calendar years. Its worst years against 60/40 were 2013 (−24.6 points), 2024 (−10.5), 2023 (−10.0) and 2021 (−9.1).
- **2022 is a small part of the story:** a 4.1-point gap. Commodities (+3.2), TIPS (+1.7) and gold (+1.0) helped against 60/40; being short cash in a year when cash beat 60/40 cost 8.1 points.
- **What lost over the full period:**
  - **Rising growth sleeve: −159.9 points, mostly selection.** Its mix of international and emerging equities, credit, emerging-market bonds and commodities returned less than 60/40's US equities.
  - **Rising inflation sleeve: −108.8 points.** 60/40 holds nothing there.
  - **By asset:** TIPS (−122.8) and the underweight in US equities (−106.8).
- **Leverage costs:** financing above BIL's return cost 28.9 points, trading 1.6.

No parameter was changed after seeing these results.

## Limitations and next

- Brinson-Fachler measures every overweight against the benchmark's return, not against the cash that funds it. For a levered portfolio this puts a large positive effect on the cash line, which is meaningful only added to the risky segments. Measuring against cash was considered but not adopted, because P10 fixed the method before the run.
- The environment view inherits P6's split of shared assets; another split would move effects between sleeves, not the total.
- **Next: Step 7, data quality and reconciliation:** a second synthetic source with planted breaks, each detected, classified and explained.
