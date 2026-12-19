# Construction report, snapshot cf6160b6d859a91b

227 month-end rebalances, 2008-01-31 to 2026-11-30, each using prices up to that close. Invariant failures: **0**.

## Strategies on average

| Strategy | Expected vol | Gross | Cash | Months at the leverage cap | Monthly turnover | Months with a note |
| --- | --- | --- | --- | --- | --- | --- |
| environment_risk_parity | 9.6% | 1.67x | -67.3% | 87 | 2.4% | 0 |
| asset_risk_parity | 9.8% | 1.62x | -61.9% | 66 | 2.8% | 0 |
| mean_variance | 9.8% | 1.46x | -46.0% | 33 | 19.6% | 11 |
| sixty_forty | 11.2% | 1.00x | 0.0% | 0 | 0.0% | 0 |

Turnover is one-way and includes cash: half the sum of absolute changes in every holding from one month-end target to the next, before any drift. Step 4 measures what is actually traded.

## Latest targets

| Strategy | BIL | DBC | EEM | EFA | EMB | GLD | HYG | IEF | LQD | SPY | TIP | TLT |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| environment_risk_parity | -78.1% | 13.9% | 2.6% | 8.9% | 22.3% | 4.7% | 10.0% | 32.6% | 9.5% | 9.6% | 48.4% | 15.7% |
| asset_risk_parity | -69.5% | 17.5% | 6.6% | 8.1% | 15.5% | 7.4% | 23.5% | 23.6% | 17.3% | 9.1% | 29.6% | 11.4% |
| mean_variance | 14.9% | 16.4% | 0.0% | 1.9% | 8.7% | 24.0% | 0.0% | 0.0% | 0.0% | 34.0% | 0.0% | 0.0% |
| sixty_forty | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 40.0% | 0.0% | 60.0% | 0.0% | 0.0% |

Environment risk on 2026-11-30: rising_growth 25.0%; falling_growth 25.0%; rising_inflation 25.0%; falling_inflation 25.0%. Largest gap from an equal share on any date: 8.03e-10 (tolerance 1e-04).

## Assets held only once they had a year of history

- EMB: first held 2008-12-31
- HYG: first held 2008-04-30

Average shrinkage toward constant correlation: 2.9%.

Every rebalance, with the reasons behind it, is in `explanations.csv`.
