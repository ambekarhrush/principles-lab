# Risk, snapshot cf6160b6d859a91b

Holdings at the 2026-12-18 close, from the Step 4 back-test. One-day 99% VaR and ES, as a share of NAV. Volatility is annualised. Cash and borrowing are treated as riskless.

## Latest snapshot

| Strategy | Volatility (shrinkage) | Volatility (EWMA) | VaR historical | VaR normal | VaR EWMA | ES 97.5% historical | ES 99% historical |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 9.8% | 7.6% | 1.86% | 1.44% | 1.12% | 1.79% | 2.20% |
| Asset risk parity | 9.8% | 9.0% | 1.80% | 1.44% | 1.31% | 1.81% | 2.24% |
| Mean-variance | 10.1% | 15.3% | 1.74% | 1.48% | 2.25% | 1.87% | 2.45% |
| 60/40 | 10.0% | 14.3% | 1.69% | 1.46% | 2.09% | 1.77% | 2.32% |

## Risk by environment (shrinkage covariance)

| Strategy | rising_growth | falling_growth | rising_inflation | falling_inflation |
| --- | --- | --- | --- | --- |
| Environment risk parity | 2.4% | 2.4% | 2.4% | 2.5% |
| Asset risk parity | 4.5% | 1.3% | 2.2% | 1.8% |
| Mean-variance | 3.0% | 0.0% | 5.0% | 2.2% |
| 60/40 | 4.7% | 0.3% | 0.0% | 5.0% |

Each environment's contribution to annualised volatility. A holding in two baskets is split by environment risk parity's basket positions for that strategy, and equally for the others. Contributions sum to volatility.

## Macro factors

| Strategy | real_rates exposure | inflation exposure | usd exposure | credit exposure | equity exposure | real_rates risk | inflation risk | usd risk | credit risk | equity risk | specific risk |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | -10.93 | -2.97 | -0.36 | -2.92 | +0.22 | 6.0% | 0.2% | 0.9% | 0.1% | 1.6% | 0.7% |
| Asset risk parity | -9.05 | -1.06 | -0.50 | -3.26 | +0.27 | 4.4% | 0.0% | 1.3% | 0.2% | 2.2% | 1.1% |
| Mean-variance | -1.64 | +5.03 | -0.72 | -0.18 | +0.40 | 0.3% | 0.3% | 1.7% | 0.0% | 3.9% | 2.8% |
| 60/40 | -3.02 | -2.78 | +0.00 | +0.18 | +0.59 | 0.9% | 0.0% | -0.0% | -0.0% | 7.6% | 0.0% |

Exposures are NAV-weighted betas from weekly regressions over the last 156 weeks. For real rates, breakeven inflation and credit, an exposure of -5 loses 5% of NAV when the level rises one percentage point; for the dollar and equities it is per unit return. SPY's equity beta is 1 by construction. Risk columns are contributions to the factor model's own volatility. Factor levels are today's published values (current vintage), used to describe risk, not as point-in-time signals; a week in which a source published nothing new is left out rather than counted as no change.

## Stress replays (today's holdings, unchanged)

| Strategy | gfc_2008 (2008-09-01 to 2009-03-31) | taper_2013 (2013-05-22 to 2013-06-24) | covid_2020 (2020-02-19 to 2020-03-23) | inflation_2022 (2022-01-01 to 2022-12-31) |
| --- | --- | --- | --- | --- |
| Environment risk parity | -14.1% | -13.1% | -14.6% | -24.9% |
| Asset risk parity | -20.2% | -12.4% | -19.9% | -21.3% |
| Mean-variance | -19.1% | -5.4% | -18.5% | -4.9% |
| 60/40 | -17.7% | -5.3% | -17.3% | -17.0% |

## VaR backtest

Each day's 99% VaR against the next day's return on the same holdings, held unchanged; this hypothetical P&L, like the stress replays, charges borrowing at BIL's return. A method passes if Kupiec's test does not reject a 1% exception rate at 5% significance; this criterion was fixed before the test was run.

| Strategy | Method | Days | Exceptions | Rate | Kupiec p | Result | Clustering p | Worst 250 days | Red windows | Exceptions, actual P&L |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | historical | 4750 | 50 | 1.05% | 0.718 | pass | 0.000 | 11 (to 2009-01-28) | 6% | 48 |
| Environment risk parity | normal | 4750 | 71 | 1.49% | 0.001 | **fail** | 0.000 | 13 (to 2009-01-28) | 9% | 71 |
| Environment risk parity | ewma | 4750 | 92 | 1.94% | 0.000 | **fail** | 0.000 | 10 (to 2021-02-12) | 1% | 94 |
| Asset risk parity | historical | 4750 | 49 | 1.03% | 0.828 | pass | 0.000 | 11 (to 2009-01-28) | 8% | 50 |
| Asset risk parity | normal | 4750 | 73 | 1.54% | 0.001 | **fail** | 0.000 | 15 (to 2009-01-28) | 13% | 73 |
| Asset risk parity | ewma | 4750 | 96 | 2.02% | 0.000 | **fail** | 0.000 | 11 (to 2021-01-05) | 3% | 98 |
| Mean-variance | historical | 4750 | 77 | 1.62% | 0.000 | **fail** | 0.000 | 16 (to 2020-11-06) | 9% | 78 |
| Mean-variance | normal | 4750 | 104 | 2.19% | 0.000 | **fail** | 0.000 | 16 (to 2026-12-09) | 17% | 105 |
| Mean-variance | ewma | 4750 | 105 | 2.21% | 0.000 | **fail** | 0.000 | 13 (to 2021-02-12) | 7% | 110 |
| 60/40 | historical | 4750 | 61 | 1.28% | 0.059 | pass | 0.000 | 18 (to 2009-01-28) | 9% | 61 |
| 60/40 | normal | 4750 | 93 | 1.96% | 0.000 | **fail** | 0.000 | 21 (to 2009-01-28) | 18% | 93 |
| 60/40 | ewma | 4750 | 104 | 2.19% | 0.000 | **fail** | 0.035 | 12 (to 2020-03-11) | 5% | 104 |

Clustering p is Christoffersen's test that exceptions are independent from one day to the next. Red windows is the share of 250-day windows with 10 or more exceptions. Actual P&L includes trades, costs and financing.

## Change in volatility since the last month-end

| Strategy | Since | Then | Now | Change (points) | Holdings | Markets |
| --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 2026-11-30 | 9.8% | 9.8% | -0.03 | +0.18 | -0.21 |
| Asset risk parity | 2026-11-30 | 9.9% | 9.8% | -0.08 | +0.07 | -0.15 |
| Mean-variance | 2026-11-30 | 10.3% | 10.1% | -0.17 | -0.28 | +0.11 |
| 60/40 | 2026-11-30 | 9.9% | 10.0% | +0.11 | +0.02 | +0.09 |

Holdings and markets each average both orders of change, so they sum to the total.

## Does shrinkage make weights more stable? (P6)

Environment risk parity rebuilt with the plain sample covariance, all else equal.

| Covariance | Mean monthly turnover | Mean largest monthly move | Largest move | Mean gross |
| --- | --- | --- | --- | --- |
| shrinkage | 2.43% | 1.00% | 20.6% | 1.67x |
| sample | 2.44% | 1.00% | 20.8% | 1.67x |

Mean monthly turnover is 2.43% with shrinkage and 2.44% without (-0.2%). Shrinkage moved the correlations on average 2.9% of the way to their common average, so on this data it changes the weights very little; the result neither supports nor refutes a stability benefit at higher intensities.

## Checks (P10)

- Asset contributions sum to volatility on every day: largest gap 5.6e-17. Euler contributions sum to volatility by construction, so this check guards the code (missing assets, misaligned weights), not the mathematics.
- Environment contributions sum to volatility on every day: largest gap 5.6e-17. Each holding's contribution is split across environments by shares that sum to 1, so this too guards the code, not the mathematics.
- Failures: 0.
