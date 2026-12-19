# Back-test, snapshot cf6160b6d859a91b

From 2008-01-31 to 2026-12-18. Trades at the close 1 trading day after the signal; rebalancing when any weight, cash included, drifts more than 2.5 percentage points from target; 5bp per ETF trade; borrowing at EFFR then SOFR + 0.5%. Sharpe and Sortino are over DTB3. Every figure is after costs and financing.

## Performance

| Strategy | CAGR | Volatility | Sharpe | Sortino | Max drawdown | Peak → trough | Recovered | Calmar | Positive months |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 4.5% | 10.3% | 0.33 | 0.45 | -30.9% | 2008-05-20 → 2008-10-27 | 2010-10-05 | 0.14 | 60% |
| Asset risk parity | 4.8% | 10.8% | 0.35 | 0.48 | -33.4% | 2008-05-20 → 2008-10-27 | 2010-10-06 | 0.14 | 60% |
| Mean-variance | 6.9% | 11.1% | 0.52 | 0.72 | -27.4% | 2020-03-06 → 2020-03-19 | 2020-07-28 | 0.25 | 64% |
| 60/40 | 8.2% | 11.3% | 0.62 | 0.89 | -30.9% | 2008-05-19 → 2009-03-09 | 2010-09-20 | 0.27 | 67% |

## Stress periods (return; deepest drawdown within)

Each window runs from the close before its start date to its end date.

| Strategy | gfc_2008 (2008-09-01 to 2009-03-31) | taper_2013 (2013-05-22 to 2013-06-24) | covid_2020 (2020-02-19 to 2020-03-23) | inflation_2022 (2022-01-01 to 2022-12-31) |
| --- | --- | --- | --- | --- |
| Environment risk parity | -15.7%; -26.1% | -14.6%; -14.6% | -17.4%; -26.7% | -20.7%; -25.6% |
| Asset risk parity | -15.6%; -27.3% | -14.7%; -14.7% | -22.1%; -27.6% | -18.6%; -23.9% |
| Mean-variance | -5.9%; -17.1% | -14.1%; -14.1% | -20.1%; -27.4% | -16.8%; -19.8% |
| 60/40 | -19.0%; -27.2% | -5.3%; -5.3% | -19.2%; -19.4% | -16.6%; -20.8% |

## Calendar years

2008 starts at the 2008-01-31 close, fully in cash (BIL), with the first trade the next day; the last year is to date.

| Year | Environment risk parity | Asset risk parity | Mean-variance | 60/40 |
| --- | --- | --- | --- | --- |
| 2008 | -14.2% | -15.8% | -0.3% | -16.2% |
| 2009 | 4.5% | 6.3% | -4.2% | 13.2% |
| 2010 | 13.3% | 13.9% | 14.4% | 13.5% |
| 2011 | 17.2% | 15.2% | 13.1% | 7.9% |
| 2012 | 16.6% | 16.7% | 17.5% | 11.3% |
| 2013 | -9.0% | -8.4% | -2.9% | 15.6% |
| 2014 | 9.4% | 7.7% | 23.9% | 11.9% |
| 2015 | -6.9% | -8.7% | -3.9% | 1.8% |
| 2016 | 10.8% | 12.0% | 4.7% | 7.7% |
| 2017 | 14.9% | 17.6% | 18.8% | 13.7% |
| 2018 | -8.2% | -9.0% | -13.5% | -1.9% |
| 2019 | 25.2% | 27.5% | 29.4% | 21.8% |
| 2020 | 13.1% | 10.1% | 8.8% | 16.7% |
| 2021 | 5.9% | 4.8% | 5.5% | 15.1% |
| 2022 | -20.7% | -18.6% | -16.8% | -16.6% |
| 2023 | 6.8% | 8.0% | 6.9% | 16.8% |
| 2024 | 3.7% | 5.7% | 16.6% | 14.2% |
| 2025 | 14.9% | 17.9% | 29.3% | 14.2% |
| 2026 | 0.1% | 1.2% | -2.9% | 4.2% |

## Realised against expected volatility (P7)

Expected is the construction estimate for the month being held, averaged over the days in each group. The target is 10%; it is out of reach when the leverage cap binds.

| Strategy | Days held under | Days | Realised | Expected |
| --- | --- | --- | --- | --- |
| Environment risk parity | all | 4750 | 10.3% | 9.6% |
| Environment risk parity | cap binding | 1820 | 10.7% | 9.1% |
| Environment risk parity | cap not binding | 2930 | 10.1% | 10.0% |
| Asset risk parity | all | 4750 | 10.8% | 9.8% |
| Asset risk parity | cap binding | 1381 | 12.8% | 9.3% |
| Asset risk parity | cap not binding | 3369 | 9.8% | 10.0% |
| Mean-variance | all | 4750 | 11.1% | 9.8% |
| Mean-variance | cap binding | 691 | 13.9% | 8.8% |
| Mean-variance | cap not binding | 4059 | 10.5% | 10.0% |

## Trading, costs and financing (P8)

| Strategy | Month-end trades | Band trades | Band trades a year | One-way turnover a year | ETF value traded a year | Costs a year | Financing a year | Average borrowing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 226 | 82 | 4.3 | 60% | 76% | 0.05% | 1.10% | 67% |
| Asset risk parity | 226 | 89 | 4.7 | 66% | 85% | 0.05% | 1.02% | 62% |
| Mean-variance | 226 | 97 | 5.1 | 253% | 427% | 0.22% | 0.60% | 50% |
| 60/40 | 226 | 25 | 1.3 | 14% | 28% | 0.02% | 0.00% | 0% |

One-way turnover is half the sum of absolute weight changes, the cash/borrowing line included, as in Step 3. ETF value traded is what the 5bp is charged on: buys plus sells of every ETF (BIL included when held), not changes in borrowing. Both count every trade after the first purchase. Costs and financing a year are the sum of each day's charge as a share of NAV, divided by the years; costs include the first purchase.

A band trade can fall on a month-end signal day: it goes to the old target, and the month-end trade follows the next day. This follows from trading only after a signal is seen.

## By regime (annualised mean monthly return)

Months are labelled exactly as in the Step 2 regime report. Unlabelled months (2026-05-31, 2026-11-30) are counted, not averaged.

| Regime | Months | Environment risk parity | Asset risk parity | Mean-variance | 60/40 |
| --- | --- | --- | --- | --- | --- |
| growth rising, inflation rising | 59 | 6.8% | 6.8% | 7.2% | 7.9% |
| growth rising, inflation falling | 44 | 5.6% | 6.6% | 8.7% | 11.1% |
| growth falling, inflation rising | 56 | -7.2% | -7.9% | -3.1% | -0.9% |
| growth falling, inflation falling | 65 | 14.2% | 15.3% | 16.1% | 15.1% |
| unlabelled | 2 | n/a | n/a | n/a | n/a |

## Sensitivity: trading at the signal's own close

Not used for any result above; it shows what a one-day delay costs or adds.

| Strategy | CAGR, next close | CAGR, same close | Sharpe, next close | Sharpe, same close |
| --- | --- | --- | --- | --- |
| Environment risk parity | 4.46% | 4.61% | 0.333 | 0.347 |
| Asset risk parity | 4.77% | 4.91% | 0.351 | 0.364 |
| Mean-variance | 6.87% | 7.18% | 0.523 | 0.551 |
| 60/40 | 8.21% | 8.22% | 0.625 | 0.624 |

## Checks (P10)

- Second implementation (`recalculate`): works from the month-end targets and weights alone, finds its own trade dates and band trades, and must match the engine's trade list exactly and its NAV to within 1e-10, for the main run and the same-close sensitivity. Largest NAV gap 8.4e-14. It writes the cost rule the same way as the engine, so that rule is pinned by hand-checked tests instead.
- Failures: 0.
