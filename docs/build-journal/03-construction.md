# Step 3 — Construction engine

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Turn the principles about balance into weights. At every month-end since January 2008, using only prices up to that close, build target weights for:

- environment risk parity (P5);
- asset risk parity, mean-variance and 60/40, as comparators.

Scale the first three to a 10% volatility target within a 2.0× gross cap (P7), and record why each rebalance looks the way it does.

## Decisions

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| How baskets combine | Equal risk within each basket portfolio, then equal risk across the four basket portfolios; an asset in two baskets holds both positions | Split each asset's weight half-and-half first | The done-when check, equal risk per environment, holds exactly rather than approximately |
| Assets launched in 2007 | Held once they have a year of returns; window is the shared last three years | Proxy history before launch; start the back-test in 2009 | Proxies can't be verified, and a 2009 start loses the crisis that tests the principles hardest |
| Shrinkage target | Constant correlation | Identity (scaled) | The identity target pulls every volatility toward the average, which directly distorts risk parity |
| Mean-variance | Textbook: trailing average returns, long-only, 40% cap | Implied returns (Black-Litterman) | The comparison is meant to show what goes wrong with naive mean-variance |
| What is vol-targeted | The three constructed strategies; 60/40 is the unscaled benchmark | Scale 60/40 too | A benchmark should be what an investor would actually hold |
| Targets | Month-end only | Daily | P8 rebalances monthly; drift and bands belong to Step 4 |

## What was built

- **`plab/covariance.py`:** estimation windows, the minimum-history rule and Ledoit-Wolf shrinkage. It is shared with Step 5.
- **`plab/construct.py`:**
  - risk contributions and the equal-risk solver;
  - the four strategies and the volatility target;
  - `build_targets`, which checks every invariant on every date;
  - `make construct`.
- **Tests:** `tests/test_covariance.py` and `tests/test_construct.py`.
- **Output:** `reports/construction/cf6160b6d859a91b/`: weights per strategy, a row of reasons for every rebalance, and a summary.

## How it was verified

- **Hand-checked examples:**
  - 60/40 with 15% and 5% volatility and 0.2 correlation has 9.60% volatility, and equities supply 91.8% of the risk.
  - Two assets at 15% and 5% get 25% and 75% at any correlation.
  - The volatility target at 20%, 5% and 4% gives scales of 0.5, 2.0 and 2.0, the last with the cap binding.
  - Mean-variance gives 75/25 for a 6:2 excess-return example, and 40/30/30 once the cap binds.
- **Shrinkage** matches PyPortfolioOpt, which implements the same paper independently, to 1e-10.
- **Look-ahead:** changing prices after a date leaves that date's weights unchanged. They agree to 1e-12; the last digits vary only with pandas' memory layout.
- **On real data:** all four environments contribute equal risk on all 227 dates (largest gap 8.0e-10), with zero invariant failures. Rebuilding gives byte-identical files.
- **Independent review** (`principles-reviewer`) found nothing critical and recomputed the quoted figures from the CSVs. It found:
  - The "80% maximum turnover" was really the initial purchase.
  - Turnover ignored the cash leg, so gearing up was half-counted.
  - The 2008 cash rate covered fewer days than the asset returns, without saying so.
  - The capped mean-variance problem could be infeasible even with a positive expected return.
  - The solver-gap column rounded to zero in the CSV.

  All were fixed with tests. Turnover figures rose from 1.5–1.8% to 2.4–2.8% for risk parity, and from 16.5% to 19.6% for mean-variance.

## The AI engineer's view

The build's own checks caught the one real bug. The first run failed on four dates: the mean-variance solver's tolerance was tighter than its problem's scale allowed. Because every date is checked and any failure blocks the report, the bug surfaced instead of silently leaving four months of weights wrong. The fix was to rescale expected returns, which provably leaves the weights unchanged. A test now pins that property.

## Results worth knowing before the back-test

- **The leverage cap binds in 87 of 227 months**, almost all in 2012–2019. Expected volatility is below 10% then. Step 4 will show whether realised volatility follows.
- **Environment risk parity is mostly bonds in capital terms:** TIP 40% and IEF 36% on average, against SPY 10%.
- **Mean-variance target turnover averages 19.6% a month,** against 2.4–2.8% for the risk-parity strategies (one-way, cash included).

## Limitations and next

- Cash is treated as riskless in expected volatility. BIL's own volatility is tiny but not zero.
- For BIL's first months (it launched in May 2007), the cash return used in mean-variance is averaged over the days available; the 11 affected rebalances are noted.
- Exchange holidays are not modelled when deciding whether the final month is finished.
- **Next: Step 4, back-test.** Simulate drift, the ±2.5-point bands, 5bp trading costs and financing on borrowed cash, and compare realised volatility with the target.
