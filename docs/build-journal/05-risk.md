# Step 5 — Risk engine

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Measure, every trading day, the risk of what each strategy actually held: volatility two ways, VaR and expected shortfall three ways, where the risk comes from (assets, environments, macro factors), and how today's holdings would have fared in past crises. Then test the VaR against what happened next, and test P6's claim that shrinkage makes weights more stable (P6, P9, P10).

## Decisions

Hrush approved all six in the plan, before the engine was run.

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| VaR methods | Historical, normal with shrinkage, normal with EWMA; 99% VaR, ES at 97.5% and 99% | One method only | Comparing methods shows where a single model would mislead |
| VaR pass criterion | Kupiec at 5% significance; Christoffersen and the Basel traffic light reported alongside | Traffic light only | Fixed in advance, so a failing method is reported, not re-tuned |
| Macro factors | Real yield, breakeven, trade-weighted dollar, Baa spread, SPY; weekly, 156 weeks | Nominal yields; daily data | Nominal yield = real + breakeven, so it would duplicate them; weekly data avoid holiday and time-zone mismatches |
| Stress windows | 2008, 2020 and 2022 from P9, plus the 2013 taper tantrum | The three from P9 only | Added because Step 4 showed 2013 as a loss year. That is a choice made after seeing results, so it is recorded in the change log |
| Risk-change split | Holdings and markets, each averaged over both orders | Holdings first, then markets | The order-free version sums exactly and does not favour either part |
| Shrinkage check | Rebuild environment risk parity with the plain sample covariance and compare turnover | No check | P6 claimed a benefit that had never been measured |

## What was built

- **`plab/risk.py`:**
  - VaR and ES (historical, normal), EWMA covariance, and environment splits: equal, or from environment risk parity's basket positions.
  - Weekly factor moves and regressions, exposures and factor contributions.
  - Stress replay, the risk-change split, and the Kupiec, Christoffersen and traffic-light tests.
  - A daily engine that estimates each day's covariance once and measures all four strategies on it, plus the report and `make risk`.
- **`plab/covariance.py`:** `sample_covariance`, used only for the stability check.
- **`plab/construct.py`:** `build_targets` takes the covariance estimator as an argument.
- **`plab/config.py`:** confidence levels, the backtest significance, the traffic-light zones, the factor set and window, and the 2013 stress window.
- **Tests:** `tests/test_risk.py`, 31 tests.
- **Output:** `reports/risk/cf6160b6d859a91b/`: daily risk for each strategy, month-end factor exposures and the summary.

## How it was verified

- **Hand-checked examples**, each with its arithmetic in the test:
  - **Normal VaR and ES** at σ = 1%: 2.326% and 2.665%.
  - **k for historical VaR:** 8 of 756 at 99%, and 19 at 97.5%. The count is rounded first, so float noise cannot add one.
  - **Environment contributions:** two assets, one split 25/75, summing to volatility.
  - **Factors:** a regression recovers known betas exactly, and factor contributions sum to √0.06.
  - **Stress replay:** 1.5× an asset that falls 10%, financed at BIL's return, loses 15.05%.
  - **Risk change:** 0.20 = 0.125 + 0.075.
  - **Kupiec:** 10 exceptions in 250 days gives a likelihood ratio of 12.96.
- **Look-ahead:** changing prices after a date leaves every earlier risk number unchanged. A factor model on a Monday ignores a shock on the Tuesday of the same week.
- **Invariants on the real data:** asset and environment contributions sum to volatility on every day for every strategy; the largest gap is 5.6e-17.
- **Rerun:** byte-identical files.
- **Independent review** (`principles-reviewer`, run as a general-purpose agent) found nothing critical.
  - **Its own recomputation:** VaR and ES, EWMA volatility, exception counts, factor exposures and stress replays, all matching.
  - **One important finding:** the stability check showed no difference, yet P6 and the report still said shrinkage gives "much more stability".
  - **Eight minor findings:**
    - the dollar index ends a week before the prices, so its last week counted as no change;
    - factor inputs are current-vintage, which was not disclosed;
    - a held asset missing from the factor model counted as zero;
    - a missing environment split silently became the equal split;
    - an empty backtest would have "passed";
    - the stability check skipped one month;
    - the environment check needed the same "identity" caveat as the asset check;
    - the VaR caption did not say how borrowing was charged.

  All were fixed with a test first where code changed. Dropping the stale dollar weeks moved environment risk parity's real-rate exposure from −11.05 to −10.93.

## The AI engineer's view

The agent built the stability check because P6 claimed something nobody had measured, and the check came back flat: 2.43% turnover with shrinkage against 2.44% without. The agent's first report still printed the old claim above the table that contradicted it. The review caught it. The fix was to state the result, not to look for a setting that would make shrinkage look useful, which would have been tuning to a story.

The silent fallbacks were the other lesson. A missing split or a missing beta produced a plausible number instead of an error. Every one of them now stops the run.

Hrush said "do it yourself and continue" at the end of the step, so the agent made two calls without the usual stop: keep shrinkage (cheap, does no harm, now honestly described), and keep the rising-inflation basket as written (changing it after seeing results would break P8).

## Results

Snapshot `cf6160b6d859a91b`, holdings at 18 December 2026; backtest 2008–2026.

| Strategy | Volatility (shrinkage / EWMA) | Historical VaR backtest | Real-rate exposure | 2022 replay |
| --- | --- | --- | --- | --- |
| Environment risk parity | 9.8% / 7.6% | 1.05% exceptions, pass | −10.93 | −24.9% |
| Asset risk parity | 9.8% / 9.0% | 1.03%, pass | −9.05 | −21.3% |
| Mean-variance | 10.1% / 15.3% | 1.62%, fail | −1.64 | −4.9% |
| 60/40 | 10.0% / 14.3% | 1.28%, pass | −3.02 | −17.0% |

- **Balanced by environment, concentrated by factor.** Environment risk parity's four environments each contribute about 2.4% of volatility, yet real rates explain 6.0 points of its 9.4% factor-model volatility. Today's holdings would lose 24.9% in a replay of 2022, more than 60/40's 17.0%.
- **Normal and EWMA VaR fail for every strategy**, at 1.49–2.21% exceptions against 1% expected. Historical VaR passes for three of four.
- **Exceptions cluster** for every strategy and method (Christoffersen), so even the passing VaR is late in a crisis.
- **Shrinkage made no measurable difference** to weight stability on this data.

No parameter was changed after seeing these results.

## Limitations and next

- Factor levels are current-vintage and describe risk; they are not point-in-time signals.
- The VaR backtest uses hypothetical P&L; actual P&L exception counts are shown alongside and differ by at most 5.
- No liquidity horizon or market-impact model.
- **Next: Step 6, attribution:** Brinson-Fachler against 60/40 by asset and by environment, linked across time, with effects that sum to active return within 0.5bp.
