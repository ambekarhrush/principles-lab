# Step 4 — Back-test engine

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Simulate each strategy day by day from 2008, after drift, rebalancing bands, trading costs and the cost of borrowing. Show where it fails as well as where it works (P8, P9). Measure whether the 10% volatility target was actually delivered (P7).

## Decisions

All five were decided in the plan, before the back-test was run.

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| When trades happen | At the close one trading day after the signal, for month-end and band trades alike | At the signal's own close | No trade may use a price that was not yet known (P2). The same-close run is reported as a sensitivity only: it would add 0.15 points a year |
| What the band covers | Every weight, including the cash/borrowing line | Risky weights only | With 67% borrowed, a fall in the portfolio raises leverage; that is risk drifting |
| Financing | EFFR until SOFR is published (April 2018), then SOFR, plus 0.5%, actual/360 on calendar nights; cash held earns BIL's return | EFFR throughout | The spec's choice, and the market's current benchmark rate |
| What costs 5bp | Every ETF bought or sold, BIL included; borrowing changes are free; first purchase charged | Risky assets only | BIL is an ETF and costs to trade; a loan balance does not |
| Metrics | Sharpe and Sortino over DTB3; hit rate = share of positive months; months grouped by the Step 2 labels | Over BIL's return | The spec names DTB3; using Step 2's labels keeps the regime view consistent across reports |

## What was built

- **`plab/backtest.py`:**
  - The engine, `run_backtest`, tracks ETF units and a loan balance in dollars. It logs every trade with its signal date, reason, drift, turnover, value traded and cost.
  - A second implementation, `recalculate`, works from weights and returns alone.
  - `reconcile` compares the two.
  - Plus the rate series (EFFR then SOFR, and DTB3 converted to a yield), realised against expected volatility, the report, and `make backtest`.
- **`plab/metrics.py`:** CAGR, volatility, Sharpe, Sortino, drawdowns, Calmar, stress windows, calendar years and hit rate.
- **`plab/config.py`:** the trade delay, financing series, risk-free series, day count, rate-age limit and recalculation tolerance.
- **Tests:** `tests/test_backtest.py` and `tests/test_metrics.py`.
- **Output:** `reports/backtest/cf6160b6d859a91b/`: daily NAV, every trade, month-end weights and the summary.
- **Also changed:** Step 3's weight files are now written at full precision, so the back-test can be reproduced from them to 1e-10.

## How it was verified

- **Hand-checked examples**, each with its arithmetic in the test:
  - **Drift, no costs:** a 50/50 portfolio drifts to 1.05 and then 1.055.
  - **Costs:** the first purchase out of BIL trades 2.0× NAV and costs 0.001.
  - **Weekend financing:** a 0.5 loan over a weekend at 4.5% costs 0.5 × 0.045 × 3/360.
  - **Cash in BIL:** earns BIL's return and pays no financing.
  - **The band:**
    - A drift of 2.38 points holds, and 4.75 points trades the next day.
    - A drift of exactly 2.5 points holds.
    - With no delay, the band trade happens at the same close.
    - Borrowing alone can trip it: a 4% fall moves the loan 3.2 points while each risky weight moves 1.6.
  - **Rates:** EFFR switches to SOFR on SOFR's first print.
  - **T-bill yield:** a 5% discount is a 360 × 0.05 / (360 − 4.55) yield.
  - **Metrics:** each checked against a short series computed by hand.
- **Second implementation:**
  - On the real data, the two agree on every trade for all four strategies, with and without the delay, and on NAV to 8.4e-14.
  - A test shows that the comparison catches a different trade list.
- **Look-ahead:** changing prices after a date leaves every earlier NAV unchanged, and no trade happens on or before its signal.
- **Rough monthly check:** holding each month-end target unchanged through the month, without costs, spread or delay, tracks the engine with 0.999 monthly correlation. The remaining gap is about what the spread, costs and delay should take.
- **Rerun:** byte-identical files.
- **Independent review** (`principles-reviewer`) found nothing critical.
  - **Its own simulator:** it wrote one that shares no code with the engine. That simulator reproduced every trade date and reason (309, 316, 324 and 252 trades) and the NAV.
  - **Metrics and regimes:** it recomputed CAGR, volatility, Sharpe, hit rate, 2022, the COVID window, costs, turnover and the regime grouping.
  - **Two important findings:**
    - The in-repo recalculation took the engine's trade list as given, so it could not catch a scheduling bug, yet the report called it independent.
    - The same-close sensitivity's band path had no test and no checks.
  - **Ten minor findings:**
    - a duplicated config block;
    - the DTB3 discount basis;
    - no limit on how stale a rate could be;
    - two turnover measures that weren't distinguished;
    - several wording slips.

  All were fixed. The recalculation now finds its own trades. The risk-free fix lowered each Sharpe by about 0.001.

## The AI engineer's view

The step looked done before the review: every test passed and the check matched to 1e-14. But a check that is given the answer's trade list can only prove the bookkeeping, not the decisions. The review was right that "independent" overstated it, and the fix made the claim true rather than rewording it.

The agent also wrote a results paragraph from memory: "losses in 2013, 2015, 2018 and 2022, all years when bonds fell". Splitting each year by asset showed:

- **2013 and 2022** were bond losses (about −11 and −20 points from bonds).
- **2015** was mainly commodities.
- **2018** was a mix.

That paragraph had already gone to Hrush in the first progress message. It was rewritten with the split and corrected in the next message.

## Results

Snapshot `cf6160b6d859a91b`, 31 January 2008 to 18 December 2026, after costs and financing.

| Strategy | CAGR | Volatility | Sharpe | Max drawdown | 2022 |
| --- | --- | --- | --- | --- | --- |
| Environment risk parity | 4.5% | 10.3% | 0.33 | −30.9% | −20.7% |
| Asset risk parity | 4.8% | 10.8% | 0.35 | −33.4% | −18.6% |
| Mean-variance | 6.9% | 11.1% | 0.52 | −27.4% | −16.8% |
| 60/40 | 8.2% | 11.3% | 0.62 | −30.9% | −16.6% |

- **The headline principle did not beat the benchmark over this period.** Environment risk parity trailed 60/40 by 3.7 points a year at similar volatility. It holds bonds worth about 129% of NAV, so a long period of falling bond prices hurt it most.
- **Months of falling growth and rising inflation were the worst for both risk-parity strategies:** −7.2% a year for environment risk parity and −7.9% for asset risk parity, against −0.9% for 60/40. The inflation basket did not protect in the environment it was chosen for. Step 2 had already found this asset by asset.
- **Volatility was underestimated when leverage was highest.** Under cap-binding targets, environment risk parity realised 10.7% against 9.1% expected. Otherwise it realised 10.1% against 10.0%.
- **Costs are not the problem:** 0.05% a year in trading and 1.10% in financing.

No parameter was changed after seeing these results.

## Limitations and next

- Trades are at the closing price with a flat 5bp. There is no market impact and no wider spreads in a crisis.
- The financing spread is fixed at 0.5%. Real spreads widened in 2008 and 2020.
- A band trade can fall on a month-end signal day and go to the old target before the month-end trade the next day. This happened 4 times for environment risk parity. It follows from the delay rule and costs very little.
- **Next: Step 5, risk engine:**
  - EWMA and shrinkage volatility;
  - VaR and expected shortfall, with a backtest of VaR exceptions;
  - risk contributions;
  - macro factor exposures and stress replays.
