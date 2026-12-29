# Methodology

Formulas, conventions and known limitations. Each section is filled in as its step is built.

| Section | Step | Status |
| --- | --- | --- |
| [Data sources, validation and versioning](docs/DATA.md) | 1 | Done |
| [Regime classification](#regime-classification) | 2 | Done |
| [Portfolio construction](#portfolio-construction) | 3 | Done |
| [Back-test mechanics](#back-test-mechanics) | 4 | Done |
| [Risk measures](#risk-measures) | 5 | Done |
| [Attribution](#attribution) | 6 | Done |
| [Reconciliation](#reconciliation) | 7 | Done |
| [AI analyst and tools](#ai-analyst-and-tools) | 8 | Done |
| [Evaluation](#evaluation) | 9 | Done (first run published; faithfulness pending a person's rating) |

## Conventions (fixed in Step 0)

- Returns are simple returns aggregated across assets and compounded geometrically across time.
- Annualisation uses 252 trading days.
- All parameters live in `plab/config.py` and are described in `PRINCIPLES.md`.

## Regime classification

Rules are in P3; code is in `plab.regimes`; the latest report is in `reports/regimes/`.

**Signals, at each month-end t**, using only values published by that day and never a figure for month t itself:

- Growth: CFNAI-MA3 for the latest published month m, compared with month m − 3. Rising if higher.
- Inflation: CPI year-on-year for month m, `CPI(m) / CPI(m − 12) − 1`, compared with month m − 6. Rising if higher.
- A tie is falling. If any value needed is missing, the month is unlabelled.

**Returns.** Simple monthly returns from month-end adjusted prices. Averages are annualised as the arithmetic mean monthly return × 12. These are not compound returns, which is the convention elsewhere: environment months are scattered through time, so there is no continuous holding period to compound, and arithmetic means compare environments on equal terms. Unlabelled months are counted but not averaged. The 60/40 benchmark is rebalanced monthly.

**Age of the data.** The latest published figure is used whatever its age. In this snapshot the growth figure is one month old in 221 labels, two months in 4 and three months in 2; the inflation figure is one month old in 226 and two months in 1 (November 2025, after the shutdown).

**Results, snapshot `cf6160b6d859a91b`** (January 2008 to November 2026, 227 months):

- **Labels.** 225 months are labelled. The 2 unlabelled ones, May and November 2026, need the October 2025 CPI, which was never published because of the government shutdown.
- **P4 axis test: 10 of 18 asset-to-environment links hold.**
  - Growth axis: 7 of 10 hold. SPY, EFA, EEM, LQD, HYG and DBC earn more when growth is rising, and TLT more when it is falling. The three that fail are close: EMB (−0.6 points), IEF (−0.4) and TIP (−2.0).
  - Inflation axis: 3 of 8 hold. SPY, EFA and IEF earn more when inflation is falling. Every asset held for **rising** inflation (TIP, EMB, GLD, DBC) earns less when it is rising than when it is falling, and so does TLT, which is held for falling inflation.

**Why the inflation axis fails.** These are explanations from the evidence, not adjustments:

- **The measure looks backward.** P3 compares published CPI growth with six months earlier. Because publication lags and the window is six months, the "rising inflation" label lasted into September and October 2008, when DBC fell 11.4% and 21.4%. October 2008 is the single worst rising-inflation month for EMB (−19.4%), GLD (−16.1%) and TIP (−8.1%). EMB's second worst is March 2020 (−15.0%), a growth shock that also fell in a rising-inflation month.
- **In 2022, rising inflation came with sharply rising real yields.** Long-duration inflation-linked and emerging-market bonds lost value even as inflation rose: TIP's monthly returns while labelled "rising" summed to −14.5% in 2022, and EMB's to −27.7%.
- **Gold did not follow the CPI label.** Its largest gains while inflation was labelled rising were November 2009 (+12.8%), August 2011 (+12.3%) and September 2025 (+11.8%); its largest losses were October 2008 (−16.1%), June 2026 (−11.7%) and September 2011 (−11.1%).
- **How much these periods explain.** Without September–October 2008 and 2022, the rising-minus-falling gap shrinks from −3.3 to −0.1 points for TIP and from −3.4 to −1.0 for DBC, but only from −17.4 to −11.0 for EMB and from −10.4 to −6.8 for GLD. So the periods explain most of the TIP and DBC failures and about a third of the EMB and GLD ones, and all four still fail without them. DBC gained in 2022's rising months (+15.8% summed), so 2022 does not explain DBC.
- **P3's "Because" speaks of surprises relative to expectations, but the rule measures the realised direction of published data.** The 10-year breakeven variant, a market measure of inflation expectations, agrees with the CPI label in only 70% of months. P3 still defines the base; the gap between what the rule says and what it measures is stated here rather than fixed by choosing a different definition after seeing results.

**What this means for the portfolio.** Environment risk parity (P5) does not use these labels. It holds every basket all the time, so this does not change any weights. It does mean that, from 2008 to 2026, the rising-inflation basket did not behave as P4 expects, using P3's backward-looking measure. Whether to revisit P4 is a decision for Hrush, to be made on economic reasoning, not on this table.

**Sensitivity** (agreement with the base quadrant label): growth window of 1 month 70%, 6 months 65%; inflation window of 3 months 76%, 12 months 76%; 10-year breakeven 70%. Labels depend materially on the definition. Any result reported by regime carries this caveat.

## Portfolio construction

Rules are in P5–P7; code is in `plab.covariance` and `plab.construct`; the latest report is in `reports/construction/`.

**Covariance (P6).**
- Daily simple returns, up to and including the rebalance date.
- An asset is held once it has 252 returns.
- The window is the last 756 days every included asset shares.
- Shrinkage is toward constant correlation (Ledoit and Wolf, 2003), annualised × 252. The formula is in the `plab.covariance.ledoit_wolf` docstring. Tests check it against PyPortfolioOpt's independent implementation to 1e-10.

**Equal risk.** Asset i contributes `w_i (Σw)_i / σ`, and the contributions sum to σ. Equal-risk weights solve the convex problem `min ½ y'Σy − (1/n) Σ log y_i` (Spinu, 2013) by damped Newton steps, rescaled to sum to 1. Every solution is checked: no asset's share may differ from 1/n by more than 0.0001, or the build fails.

**Environment risk parity (P5).** Each basket is an equal-risk portfolio of its assets. The four basket portfolios are then combined so each contributes equal risk, and an asset in two baskets holds the sum of its positions. Each environment's contribution is measured on its basket portfolio.

**Comparators.**
- *Asset risk parity:* equal risk from every asset.
- *Mean-variance:* long-only, at most 40% in one asset. It maximises expected excess return over cash per unit of risk, solved in convex form as `min y'Σy` subject to `μ'y = 1`, `y ≥ 0` and `y_i ≤ 0.4 Σy`.
  - μ is the trailing average daily return over the same window, minus BIL's, × 252. Before BIL had a full window of history (January to November 2008), its average covers only the days available. Those 11 rebalances carry a note, for example "cash return from 170 of 500 days" in January 2008.
  - If no fully invested, capped portfolio can reach a positive excess return, it holds the minimum-variance portfolio; this never happened in the snapshot.
- *60/40:* SPY and IEF, unscaled.

**Volatility target (P7).** Risky weights are scaled by `min(10% / σ, 2.0 / gross)`, and BIL takes the rest, which is negative when borrowing. Cash is treated as riskless in σ.

**Results, snapshot `cf6160b6d859a91b`** (227 month-ends, January 2008 to November 2026):

- **Equal environment risk:** holds on every date. The largest gap from 25% is 8.0e-10.
- **Invariants:** zero failures. The checks that can actually fail are equal risk shares and weights summing to 1 on every date for every strategy. Risk contributions summing to volatility is an identity, so that check guards only against invalid numbers.
- **Late assets:** HYG is first held in April 2008 and EMB in December 2008. In January 2008 the shared window is 500 days, limited by DBC. When HYG enters in April 2008 the window shrinks from 540 to 266 days, so early-2008 estimates rest on about a year of data.
- **Shrinkage:** 1–8%, averaging 2.9%. With 11 assets and up to 756 days the sample estimate is already fairly stable, so shrinkage is light.

| Strategy | Expected vol | Gross | Cash | Months at the 2.0× cap | Monthly turnover (targets, incl. cash) |
| --- | --- | --- | --- | --- | --- |
| Environment risk parity | 9.6% | 1.67× | −67% | 87 | 2.4% |
| Asset risk parity | 9.8% | 1.62× | −62% | 66 | 2.8% |
| Mean-variance | 9.8% | 1.46× | −46% | 33 | 19.6% |
| 60/40 | 11.2% | 1.00× | 0% | — | — |

What the results show:

- **The leverage cap often stops environment risk parity reaching 10%.** Unscaled, it has 3.7–9.2% volatility (median 5.8%). The cap binds in 87 months, 81 of them in 2012–2019, when bond volatility was low, so expected volatility then is below target. This is a real consequence of P7's cap, not an error, and Step 4 will show it in realised volatility.
- **It is bond-heavy in capital.** Average weights are TIP 40%, IEF 36% and EMB 17%, against SPY 10%. TIP sits in two baskets and has low volatility, so it takes the most capital. Equal risk needs much more capital in low-volatility assets, so most of the money is in bonds.
- **Mean-variance is unstable, as expected.** Its target turnover averages 19.6% a month (median 14.8%, maximum 90% in March 2020), against 2.4–2.8% for risk parity. Small changes in trailing average returns move the weights a lot.

Turnover is one-way and includes cash: half the sum of absolute changes in every holding, BIL included, between consecutive month-end targets, excluding the first purchase. Including cash counts gearing up or down as trading. Step 4 measures what is actually traded, after drift and bands.

**Known limitation.** A month counts as finished when the snapshot reaches its last weekday. Exchange holidays are not modelled. So a snapshot ending on the last trading day before a month-end holiday (for example Thursday 28 March 2024, before Good Friday) would leave out that complete month. Leaving out a finished month is the safe direction for this error.

## Back-test mechanics

Rules are in P7 and P8; code is in `plab.backtest` and `plab.metrics`; the latest report is in `reports/backtest/`.

**Start.** The portfolio starts at the first month-end signal's close (31 January 2008) with 1.0 of net asset value (NAV), all in BIL. Each strategy uses the month-end targets from Step 3, rebuilt in the same run from the same snapshot.

**Each trading day, in order:**

1. **Financing.** A loan grows by `rate × nights / 360`. The rate is the previous trading day's EFFR (SOFR from 3 April 2018) plus 0.5%, and nights are calendar nights, so a weekend counts three.
2. **Valuation.** NAV = Σ units × adjusted close − loan. Adjusted closes include dividends, so cash held in BIL earns BIL's total return.
3. **Trades.**
   - A month-end target is traded at the close one trading day after its signal.
   - Otherwise, a band trade back to the current target is traded the day after the drift was seen.
   - If both fall on the same day, the month-end trade wins.
4. **Cost.** A trade costs 5bp × (Σ |change in each risky ETF| + |change in BIL held|), with BIL held = max(cash line, 0). The cost comes out of the cash line. The BIL part is measured before the cost is taken out, which overstates it by 5bp of the cost itself (about 1e-7 of NAV a trade).
5. **Drift check.** The drift check runs only when no trade is already on its way.
   - If any weight, the cash line included, is more than 2.5 points from its target, a band trade is scheduled.
   - A drift exactly equal to the band does not trade.

**Metrics.**

| Metric | Definition |
| --- | --- |
| CAGR | `(NAV_end / NAV_start)^(1 / years) − 1`, years = calendar days / 365.25 |
| Volatility | Sample standard deviation of daily returns × √252 |
| Sharpe | Mean daily excess return × 252 / (standard deviation of excess × √252) |
| Sortino | As Sharpe, over downside deviation: √(mean of min(excess, 0)²) × √252, all days in the mean |
| Risk-free | DTB3 is a discount rate, converted to an actual/360 yield, `360d / (360 − 91d)`, then accrued like financing |
| Maximum drawdown | Deepest fall from a running peak, with its peak, trough and recovery dates |
| Calmar | CAGR / |maximum drawdown| |
| Positive months | Share of month-end to month-end returns above zero; an unfinished final month is dropped |
| Stress window | From the close before the start date to the last close on or before the end date |
| By regime | Monthly returns grouped by the Step 2 labels, annualised as mean × 12; unlabelled months counted, not averaged |
| Realised vs expected volatility | Each daily return belongs to the month-end target held over it; expected volatility is that target's construction estimate |
| One-way turnover | Half the sum of absolute weight changes, cash line included, after the first purchase |
| ETF value traded | What the 5bp is charged on, as a share of NAV |
| Costs or financing a year | The sum of each day's charge as a share of NAV, divided by years |

**Checks.** These block the report:

- A second implementation, `recalculate`, works only from the month-end targets, weights and returns. It finds its own trade dates and band trades.
  - Its trade list must equal the engine's exactly, and its NAV must match to 1e-10. This applies to the main run and to the same-close sensitivity run.
  - It writes the cost rule the same way as the engine, so the hand-checked tests pin that rule.
- No trade may fall on or before its signal.
- NAV must stay positive.
- A borrowing or risk-free rate that is missing, or more than 7 days old, stops the run.

**Results (snapshot `cf6160b6d859a91b`, 31 January 2008 to 18 December 2026, after costs and financing):**

| Strategy | CAGR | Volatility | Sharpe | Maximum drawdown | 2022 |
| --- | --- | --- | --- | --- | --- |
| Environment risk parity | 4.5% | 10.3% | 0.33 | −30.9% (May–Oct 2008) | −20.7% |
| Asset risk parity | 4.8% | 10.8% | 0.35 | −33.4% (May–Oct 2008) | −18.6% |
| Mean-variance | 6.9% | 11.1% | 0.52 | −27.4% (March 2020) | −16.8% |
| 60/40 | 8.2% | 11.3% | 0.62 | −30.9% (May 2008 – March 2009) | −16.6% |

- **Environment risk parity trails 60/40 by about 3.7 points a year at similar volatility.**
  - On average it holds bonds worth 129% of NAV, about three-quarters of its 167% gross position, financed by borrowing about 67%.
  - Its two worst years were bond sell-offs, by a month-end approximation (weights × monthly returns):
    - 2022, −20.7%: bonds contributed about −20 points.
    - 2013, −9.0%: bonds contributed about −11 points.
  - Its other losing years had other causes:
    - 2015 (−6.9%): mainly commodities, DBC −4.3 points.
    - 2018 (−8.2%): spread across borrowing cost, developed ex-US equities, EM bonds and commodities.
  - In the 56 months of falling growth and rising inflation it averaged −7.2% a year; asset risk parity did slightly worse (−7.9%), while 60/40 averaged −0.9%. That is the environment P4's inflation basket is meant to cover. It is consistent with Step 2's finding that the rising-inflation assets did not protect on their own axis.
- **Volatility was underestimated when leverage was highest.** Over the whole period, environment risk parity realised 10.3% against 9.6% expected.
  - On the 1,820 days held under a cap-binding target, it realised 10.7% against 9.1%. Asset risk parity realised 12.8% against 9.3%.
  - Otherwise the estimates were close: 10.1% against 10.0%.
- **Trading and borrowing costs are small next to those losses.**
  - Band trades: 4.3 a year.
  - Trading costs: 0.05% a year for the risk-parity strategies and 0.22% for mean-variance (427% of NAV traded a year).
  - Financing: 1.10% a year.
  - Trading at the signal's own close instead of the next day would add 0.15 points a year to environment risk parity's CAGR. It is not used.

**Known limitations.**

- Each ETF trades at its closing price with a flat 5bp. There is no market impact and no bid-ask that widens in a crisis.
- The financing spread is fixed at 0.5%. Real prime-broker spreads widened in 2008 and 2020.
- A band trade can fall on a month-end signal day. It goes to the old target and is followed by the month-end trade the next day; this happened 4 times for environment risk parity.

## Risk measures

Rules in [P6](PRINCIPLES.md#p6-estimate-risk-conservatively-and-stably); code in `plab/risk.py`; run with `make risk`. Risk is measured every trading day on the holdings the Step 4 back-test actually held at that close. Cash and borrowing are treated as riskless.

| Measure | Formula |
| --- | --- |
| Volatility, shrinkage | √(wᵀΣw), Σ the Ledoit-Wolf constant-correlation covariance over the shared 756-day window, × 252 |
| Volatility, EWMA | Same, with Σ = Σₖ λᵏ rₜ₋ₖ rₜ₋ₖᵀ / Σₖ λᵏ, λ = 0.94, zero mean, same window |
| Historical VaR (99%) | The k-th worst portfolio return in the window, k = ⌈n × 0.01⌉ (8 of 756) |
| Normal VaR | z σ_daily, z = 2.326; ES = σ_daily φ(z)/(1 − c) |
| Expected shortfall | Mean of the k worst returns (historical) at 97.5% and 99% |
| Asset contributions | wᵢ (Σw)ᵢ / σ (Euler); they sum to σ |
| Environment contributions | Each asset's contribution split across its environments. Environment risk parity uses the basket positions from the signal behind its latest month-end trade; the other strategies split equally |
| Factor exposures | OLS of each asset's weekly (Wednesday) return on five factor moves with an intercept, last 156 weeks; portfolio exposure = Σ wᵢ βᵢ |
| Stress replay | Today's holdings, unchanged, compounded through each window in P9; borrowing at BIL's return |
| Change in volatility | σ(w₁, Σ₁) − σ(w₀, Σ₀) split into holdings and markets, each the average of both orders of change |

**VaR backtest.** Each day's VaR is compared with the next day's return on the same holdings, held unchanged (hypothetical P&L). A method passes if Kupiec's proportion-of-failures test does not reject a 1% exception rate at 5% significance. Christoffersen's independence test and the Basel traffic light (≤4 exceptions in 250 days green, 5–9 amber, ≥10 red) are also reported. The criterion was fixed before the test was run.

**Checks.** Asset and environment contributions must sum to volatility within 0.01% on every day for every strategy, or the report is blocked. Both are identities, so these checks guard the code (a missing asset, a misaligned weight), not the mathematics. A held asset without a covariance or a factor beta, or a scheduled strategy without its environment split, stops the run.

**Results (snapshot `cf6160b6d859a91b`, latest holdings at 18 December 2026):**

| Strategy | Volatility (shrinkage) | Volatility (EWMA) | 99% VaR, historical | Real-rate exposure | 2022 replay | 2013 taper replay |
| --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 9.8% | 7.6% | 1.86% | −10.93 | −24.9% | −13.1% |
| Asset risk parity | 9.8% | 9.0% | 1.80% | −9.05 | −21.3% | −12.4% |
| Mean-variance | 10.1% | 15.3% | 1.74% | −1.64 | −4.9% | −5.4% |
| 60/40 | 10.0% | 14.3% | 1.69% | −3.02 | −17.0% | −5.3% |

- **Environment risk parity is mostly a real-rate position.** An exposure of −10.93 loses about 11% of NAV if the 10-year real yield rises one percentage point. Real rates account for 6.0 points of its 9.4% factor-model volatility. Its four environments each contribute 2.4–2.5% of volatility, as designed, but that balance is measured by asset groupings, not by the macro factors that drive them.
- **Historical VaR passes; normal and EWMA VaR do not.** Over 4,750 days, historical VaR had 1.05% exceptions for environment risk parity (Kupiec p 0.72), 1.03% for asset risk parity and 1.28% for 60/40 (p 0.06). It failed for mean-variance (1.62%). Normal and EWMA VaR failed for every strategy, at 1.49–2.21%, because daily returns have fatter tails than a normal distribution.
- **Exceptions cluster.** Christoffersen's test rejects independence for every strategy and method. Even a VaR with the right overall rate is late in a crisis: the worst 250-day windows end in January 2009 (11 exceptions for environment risk parity) and in 2020–21.
- **Shrinkage made no measurable difference to stability.** It moved correlations on average 2.9% of the way to their common average. Monthly turnover was 2.43% with it and 2.44% without.

**Known limitations.**

- Factor levels (real yield, breakeven, dollar, credit spread) are current-vintage FRED series. They describe risk after the fact and are not used as point-in-time signals. A week in which a source published nothing new is dropped.
- The VaR backtest uses hypothetical P&L. Actual P&L, which includes trades, costs and financing, is shown alongside: exception counts differ by at most 5.
- Every measure is one-day or annualised from daily data; there is no liquidity horizon or market-impact model.

## Attribution

Rules in [P10](PRINCIPLES.md#p10-every-number-must-reconcile); code in `plab/attribution.py`; run with `make attribution`. Each vol-targeted strategy is compared with the Step 4 60/40 back-test, so active return is exactly the gap between two reported NAVs.

| Piece | Formula |
| --- | --- |
| Daily NAV return | R_t = Σᵢ wᵢ,ₜ₋₁ rᵢ,ₜ + financing_t + costs_t, with w the previous close's weights after its trades (cash line net of borrowing) |
| Financing | Borrowing counted at BIL's return, less the interest actually accrued: max(−w_cash, 0) r_BIL − interest_t / NAV_{t−1} |
| Costs | −(5bp trading costs paid at the close) / NAV_{t−1} |
| Allocation | (w_p − w_b)(r_b − B), B the benchmark's holdings return |
| Selection | w_b (r_p − r_b) |
| Interaction | (w_p − w_b)(r_p − r_b) |
| Missing segment returns | Outside the benchmark, r_b = r_p; not held, r_p = r_b |
| Carino factor | k = ln((1 + R)/(1 + B))/(R − B), computed as log1p(x)/x/(1 + B) with x = (R − B)/(1 + B); 1/(1 + B) when R = B |
| Linked effect | Σ_t effect_t k_t / K, with K the factor for the period's compounded R and B |

**Segments.** By asset: the eleven ETFs and the cash/borrowing line. By environment: the four baskets and cash, with each holding split as in P6 (environment risk parity by the basket positions behind the target it holds, the others and 60/40 equally). By asset, strategy and benchmark hold the same ETFs at the same returns, so selection and interaction are zero.

**Checks.** These block the report:

- Each day, holdings, financing and costs must explain the NAV return to 1e-10, for every strategy and the benchmark.
- Weights must sum to 1 every day.
- Linked effects must sum to active return within 0.5bp for every month, calendar year and the full period, in both views.
- A held asset without a full environment split stops the run.
- A missing value on any day fails these checks; it is never skipped.
- Environment risk parity's split at each signal is rebuilt from the same covariance (same assets, order and window) as its target, and a test checks that it reproduces the traded target.

**Results (snapshot `cf6160b6d859a91b`, 1 February 2008 to 18 December 2026, environment view):**

| Strategy | Return | 60/40 | Active (points) | Allocation | Selection | Interaction | Financing | Trading costs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Environment risk parity | 128.0% | 343.2% | −215.3 | +45.0 | −214.0 | −15.6 | −28.9 | −1.6 |
| Asset risk parity | 141.2% | 343.2% | −202.0 | +145.1 | −221.6 | −96.6 | −27.0 | −2.0 |
| Mean-variance | 250.3% | 343.2% | −92.9 | +182.3 | −97.3 | −136.7 | −26.1 | −15.0 |

Points are of compounded return over nearly 19 years, so they are large; the yearly tables in `reports/attribution/` are easier to read.

- **Environment risk parity fell behind in most years, not in one crash.** It was ahead of 60/40 in 7 of 19 calendar years (2008 from February, 2026 to 18 December). Its worst years against 60/40 were 2013 (−24.6 points), 2024 (−10.5), 2023 (−10.0) and 2021 (−9.1).
- **2022 was a small part of the gap.** Environment risk parity lost 20.7% and 60/40 16.6%, so the gap was 4.1 points. Inflation assets helped against 60/40 (commodities +3.2 points, TIPS +1.7, gold +1.0). The borrowing cost 8.1 points: in 2022 cash beat 60/40, so being short cash counted against it.
- **What lost the most over the full period:**
  - Rising growth: −159.9 points, mostly selection (−121.8). Alongside US equities, that sleeve holds international and emerging equities, credit, emerging-market bonds and commodities, where 60/40's holds only US equities; together they returned less.
  - Rising inflation: −108.8 points. 60/40 holds nothing there, so it is all allocation.
  - By asset: TIPS (−122.8) and the underweight in US equities (−106.8).
- **The cash line's +226.8 points is not a source of return on its own.** Every allocation is measured against 60/40's return. Borrowing is an underweight in cash, credited in years when 60/40 beat cash; the risky segments' allocations total −181.8 points. Only the sum, +45.0, is meaningful.
- **Financing above BIL's return cost 28.9 points and trading 1.6.**

**Known limitations.**

- The environment view inherits P6's split of shared assets; another split would move effects between sleeves, though not the total.
- Brinson-Fachler measures each overweight against the benchmark's return, not against the cash that funds it. For a levered portfolio this puts a large positive effect on the cash line; measuring overweights against cash instead was considered but not adopted, because P10's method was fixed before the run.
- No currency or yield-curve attribution: every asset is a US-listed ETF priced in dollars.

## Reconciliation

Rules in [P10](PRINCIPLES.md#p10-every-number-must-reconcile); code in `plab/quality.py`; run with `make quality`. The second source is a **synthetic** administrator file. It tests whether the detector finds and explains breaks; it does not show that a real administrator agrees with us.

| Piece | Definition |
| --- | --- |
| Our book | Environment risk parity's back-test over the last 63 trading days, a notional $100m on the first day. On each trade date, shares = weight × fund NAV / unadjusted close; between trades shares are carried forward and change only by splits |
| Dividends and splits | Ratio f = (adj_t / adj_t−1) / (close_t / close_t−1). Split if f ≥ 1.5 or f ≤ 1/1.5; otherwise dividend per share = close_t (f − 1) when f − 1 > 1e-8 (floating-point noise is below 1e-12) |
| Income | Shares held the day before × that day's dividend, paid as cash (not reinvested) |
| Administrator file | Our positions rounded to whole shares, with prices and income rounded to the cent |
| A difference | Price more than $0.01 apart, quantity more than 1 share, income more than $0.01, a record in one source only, or a record with a blank price or income |
| Size | Largest daily value difference ÷ that day's NAV (the nearest NAV on a date our book lacks), in basis points; material at 1bp |

**Matching a difference to a cause.** First, duplicate keys (date, account, ticker). Each is reported once, then removed before values are compared, with the first copy kept. If the copies differ, the break is a conflicting duplicate and says which copies match our book. Then each ticker is checked in this order:

| Pattern | Rule | Cause |
| --- | --- | --- |
| Split not applied | Our quantity is a whole number k ≥ 2 times the administrator's (within 1%) on every day of a run, and our price fell to 1/k (within 10%) on its first day | Corporate action |
| Stale price | Three or more identical administrator prices in a row, during which the prices differ; a day the ticker is not held ends the run | Pricing source |
| Valuation timing | At least five differing prices left, nine in ten equal to our previous day's close; only the matching days are timing, the rest stay unexplained | Valuation timing |
| Missing or wrong dividend | Income missing, or a different amount, on one of our ex-dates | Corporate action |
| Missing, extra or incomplete record | A position in one source only, or with a blank price or income | Data load |
| Anything else | Logged as unexplained, never forced into a cause | Unexplained |

**Tests.** Five breaks are planted on five different ETFs:
- a synthetic 2-for-1 split;
- four identical prices;
- an international ETF priced one day late;
- a missing dividend on a real ex-date;
- a duplicate row.

These must pass:
- The demo (seed 7) and 50 random placements (seeds 1–50) must find all five, correctly classified, with no other break.
- The clean file must give zero breaks over the full back-test for every strategy.
- Hand-made examples cover each pattern, plus the unexplained paths: a 3% price error, a quantity gap that is not a whole number, income on a day with no ex-date, and a missing or extra record.

**Results (snapshot `cf6160b6d859a91b`, 22 September to 18 December 2026):**
- **Demo:** 5 of 5 found and correctly classified, no other break.
- **Random placements:** all 50 passed.
- **Clean file:** 0 breaks across 151,894 position-days. This is expected by construction, because the tolerances are wider than rounding. It shows that no check fires on rounding, dividends or real splits, not that the detector would cope with a real vendor's noise. It covered four strategies, 2008 to 2026, including the real 3-for-1 EEM split of 24 July 2008, which three strategies held. BIL's 1-for-2 reverse split in 2017 fell on days when no strategy held BIL, so it was not tested.
- **The validation status grid:** in the report it gathers every invariant check from Steps 1–6 for this snapshot; all pass.

**Known limitations.**

- Both sources share our prices, so the only noise the detector meets is rounding. A real administrator would bring its own prices, cut-off times and corporate-action calendars. A vendor-to-vendor price comparison exists (`data.compare_sources`, 0.5% tolerance), but nothing runs it yet, because there is no second price vendor.
- Each planted break is exact: a 2-for-1 split with the price exactly halved, an exact one-day lag, a dividend set to zero, an identical copy. A timing difference that is not an exact one-day lag (for example a steady 0.2% offset) comes out as unexplained, not as valuation timing.
- The patterns were written knowing which breaks would be planted. The 50 random placements show it does not depend on where they fall, and the unexplained tests show unknown errors are not forced into a known cause. They do not show it would classify a break type it has never seen.
- One account. The borrowing line is a loan and is not reconciled. The administrator's market value is checked only through its quantity and price.
- The tolerance in the plan was 0.1bp of NAV. It was replaced before any run, because cent rounding on a large position in a low-priced ETF can reach about 1bp.
- Seven rules were tightened after the first run, from the review (PRINCIPLES change log 0.10). The results did not change; no threshold was changed.

## Live portfolio valuation

The dashboard's portfolio (P13, `plab/valuation.py`) is separate from the back-test. One unit of each holding is valued by one of seven methods; the table multiplies by units fixed on 2026-12-23.

- **Market price:** latest daily close × units, adjusted for splits since the start. Dividends since the start are put back into the same holding, using the vendor's adjusted price. The gold option does not receive them.
- **Property:** yearly income ÷ required yield. The yield moves by half of any change in the 10-year Treasury yield.
- **Private company:** (profit × multiple × (1 − discount) − debt) × stake, never below zero. The multiple moves with listed peers.
- **Funding round and fund report:** last value × (1 + beta × index return since that date).
- **Discounted cash flows:** yearly payments ÷ (1 + rate)^years. Loan rates include a multiple of the change in corporate spreads.
- **Options:** Black–Scholes with a dividend yield; exposure is delta × underlying.
- **Swap and rupee forward:** the rate gap × notional × annuity; notional × (1 − agreed rate ÷ fair forward), discounted.

- **Edits on the dashboard:** a new weight × the total value sets the holding's units; cash pays the difference. Day change is the units held now, valued today less at the last close before. That close uses the rates, spreads and volatilities in use at the time, so one published late counts on the day it arrives. If no download was saved for that close, both closes use the same levels.

Known limits: payments are yearly; the yield curve is one point per contract; one volatility is used for all strikes, plus a fixed premium for the put; India's yield is monthly; cash received is not modelled, so the terms stop at 2027-06-23.

## News ranking

Rules: P14 and P15. Code: `plab/shocks.py`, `plab/ranking.py`.

**Size.** For driver $d$ and severity 1, 2 or 3: the 50th, 90th or 99th percentile of $|\Delta x_d|$ over ten years of daily moves. $\Delta$ is a percentage for prices and indices, and points for yields, spreads and volatility.

**Links.** For every other market $m$, over the last 156 complete weeks ending on Friday: $\Delta x_m = a + b_{dm}\,\Delta x_d + e$. The slope $b_{dm}$ is used only if $|t| \ge 2$ with at least 104 weeks; otherwise it is zero. With two drivers, each other market takes the larger implied move. A company headline moves only its own share.

**Effect.** $e_h = V_h(\text{market after the moves}) - V_h(\text{market now})$ for each holding $h$, using the valuation engine above. Under a property headline, a building moves by half the move in property shares instead. Effects under $0.50 are left out.

**Score.** $\dfrac{|\sum_h e_h|}{\sum_h V_h} \times 0.5^{\,\text{age in hours}/12}$

**Worked example.** "US shares tumble" is equities, down, severity 3: SPY −4.20%. The S&P 500 holding of $6,047,301 changes by −$254,034, and the put, with volatility up 6.29 points, by +$386,741. Over all 23 holdings affected, the net is −$1,791,789, or 1.785% of $100,362,857. One hour old: 1.785% × 0.944 = 1.685%.

**Limits.** Links are recent averages, not causes. They are sensitive to the day a week ends on, and weekly slopes are applied to daily moves. The half-life and the building rule are assumed.

## Reading real headlines

Rules: P14 and P16. Code: `plab/news.py`, `agent/reader.py`, `agent/collect.py`. Run it with `make news`, or with the button on the dashboard.

**From file to reading.** Titles come from GDELT's 15-minute files. Each is cleaned of its site's name, then compared with example headlines by a small model on this computer. $\cos(\text{title}, \text{nearest example}) < 0.60$ is dropped, and two titles at 0.90 or more are one story. At most 40 stories from one file are read, each in its own request to `deepseek-flash`, which returns a record: drivers, direction, severity, quote and reason.

**Checks on a record.** Fields and values from fixed lists; the quote in the headline word for word; a company's name in the headline in whole words. A record that fails is asked for once more, then set aside.

**Cost.** Tokens × DeepSeek's peak list price, dated in `plab/config.py`. A request that fails may still be billed, and its cost is not known.

**Limits.** GDELT's time is when it first saw a story. The filter can lose real news, and the reader can misjudge a headline; on the held-out headlines the reader [listed 93% of the important ones it was given](evals/live/results/reader-held_out-20261228-170701-6933bce/report.md) (95% range 63% to 100%), but the filter kept an estimated 26% of those that belong (4% to 86%).

## Asking the live portfolio

Rules: P11, "How the live portfolio's agent works". Code: `plab/desk_tools.py`, `agent/desk_agent.py`, `agent/cite.py`. Ask on the dashboard's first page; `make mcp-live` offers the same tools to other programs while it runs.

**One question.** The screen is held as one unchanging object. DeepSeek `deepseek-flash`, with thinking on, gets the instructions, nine read-only tools and the question. Each tool result returns with a citation. Code checks the answer, asks for one correction if anything fails, and flags what still fails.

**The check.** Each figure is compared with the fields of the results its sentence cites, at the precision written: $|\,|v| \times \text{scale} - x\,| \le$ half a unit of the last digit, with the sign compared separately. Whole counts must be exact. Dollars reach the model to the cent, so they match the screen.

**Limits.** The check matches figures, not meaning. A right number in a wrong comparison passes, and so does a wrong conclusion with no number in it. On [24 new questions](evals/live/results/desk-fresh-20261228-172151-c2492d9/report.md), 59 of 72 answers both passed the checks and were judged sound. [Asked again](evals/live/results/desk-fresh-20261229-122501-65619e6/report.md) after a later change, when they were no longer new, it was 56 of 72.

## AI analyst and tools

Rules in [P11](PRINCIPLES.md#p11-the-ai-explains-it-never-invents); code in `plab/tools.py`, `agent/` and `mcp_server/`; ask with `make ask Q="..."`, serve the tools with `make mcp`. Model: DeepSeek `deepseek-flash`, reasoning at high effort (settings in `plab/config.py`).

**Tools.** Twelve read-only functions: eleven over the engines and, from Step 12, one over the method documents. The engines run once when the analyst starts (about 15 seconds); each tool call then takes under 0.2 seconds.

| Tool | Answers | From |
| --- | --- | --- |
| `get_portfolio` | Weights, gross exposure, cash and borrowing on a date | Back-test (Step 4) |
| `get_performance` | Return, CAGR, volatility, Sharpe, Sortino, drawdown, hit rate over a period, with 60/40 and the difference in total returns (`active_total_return`) | `plab.metrics` |
| `get_risk` | Volatility, 99% VaR and 97.5%/99% ES by three methods, top three contributors | Risk engine (Step 5) |
| `explain_risk_change` | Volatility change between two dates, split into holdings and markets | `risk.risk_change` |
| `get_risk_contributions` | Contributions by asset, environment or macro factor | Risk engine |
| `get_attribution` | Brinson-Fachler effects against 60/40 over any period, Carino-linked | Attribution (Step 6) |
| `run_stress` | A date's holdings replayed through 2008, 2013, 2020 or 2022 | `risk.stress_replay` |
| `get_regime` | The growth and inflation regime known on a date, with its indicators | Regimes (Step 2) |
| `regime_history` | Annualised return in each regime, with 60/40 | `backtest.regime_table` |
| `get_data_quality` | Reconciliation breaks (synthetic file) and the validation status | Step 7 report |
| `what_if` | Risk and environment balance after a weight change funded from cash | Risk engine |
| `search_docs` | The four passages of `PRINCIPLES.md`, `METHODOLOGY.md` and `docs/DATA.md` that best answer a how or why question | Document index (Step 12) |

Every result, error or not, carries the as-of date, snapshot hash, source and inputs. A date is resolved to the last close on or before it; a date outside the back-test, an unknown scenario, an asset with no covariance or a strategy with nothing to compare is an error, never an estimate. Numbers are rounded to six significant figures.

**What-if.** The change is added to the asset and paid for from the cash line (more borrowing or less cash); other holdings stay as they are; risk is measured with that day's covariance. Limits: ±25 points per asset, no holding below zero, no change to cash directly, no asset without a covariance that day. The result flags gross exposure above the 2.0× cap. Nothing is traded.

**The loop.** The model sees the question, the system prompt (`agent/system_prompt.md`) and the tool schemas. Each tool call is run on the registry and returned with a citation id, T1, T2, … in call order. The model's reasoning is passed back with every later request, as DeepSeek requires. At most eight rounds of tool calls per question, the retry included; after the eighth the model is asked once more with no tools offered.

**The number check** (`agent/verify.py`). Each sentence is checked on its own:

| Written | Compared with |
| --- | --- |
| 9.87% | 100 × a value in a cited tool's data, within half the last digit (0.09865 to 0.09875) |
| 18.5bp | 10,000 × a value |
| −4.11 points, a 4.11-point fall | 100 × a value |
| 1.78x, 0.33 | the value |
| 226 (a whole number, no unit) | the value exactly |
| $9.54m | the value in millions |
| A number inside a cited tool's own text ("60 of 60 differing prices") | the same number written the same way in that text |

Not checked: years, dates, "60/40", ordinals, the citation markers, and numbers that also appear in the question in the same unit. The sign is not compared ("lost 20.7%" matches −0.207). A number written in words with a unit ("five percent", "doubled") fails. Inputs the model chose do not count as tool numbers. An answer that fails gets one retry with its failures listed; if it fails again it is shown flagged with the unsupported numbers. Each answer is logged (git-ignored `data/answers/`) with every tool result, the field each number matched, the model name the API reported, tokens, cost and time.

**MCP.** `mcp_server/server.py` serves the same registry over stdio. A test calls every tool through an MCP client and checks the result is identical to the analyst's.

**Document search (Step 12).** Code in `plab/retrieval.py`; build the index with `make rag-index` (it reruns the retrieval evaluation). The three documents are split at their headings into passages of at most 220 words, never inside a paragraph or a code block; the principles' change log is not indexed, so superseded rules cannot be retrieved. A query is ranked two ways: BM25 on words (k1 1.5, b 0.75) and cosine similarity of `BAAI/bge-small-en-v1.5` embeddings, computed locally with fastembed (no API call). The two rankings are merged by reciprocal rank fusion (k 60), which uses ranks only, so the two score scales need no weighting; the top four passages are returned. The index is stamped with a hash of its sources, the model and the passage size; a stale or damaged index, or a model that cannot load, is a tool error.

Passages are held to the tool standard. A number taken from a passage must appear in it as written, in a sentence that shares at least two content words with the answer's sentence; ranks, headings and file names are not evidence, and neither is the reader's query.

**Retrieval evaluation** (`evals/retrieval.py`, `evals/retrieval_set.yaml`). Sixteen how-and-why questions, each labelled with the section that answers it. Each ranking (keyword, meaning, fused) is scored on recall at 4 (the right section among the four passages returned) and mean reciprocal rank, and fusion is compared with each single ranking question by question. The figures are regenerated with every index build and kept in [reports/rag/retrieval-eval.md](reports/rag/retrieval-eval.md), not here: this file is itself indexed, so figures written into it would change the index they describe. In every build so far, fusion beat keyword ranking on recall and placed the right passage higher on average than either. Against meaning ranking its recall has been level in some builds and one question better in others. The questions and labels are the builder's, and sixteen questions cannot separate rankings that differ on one or two of them.

**LangChain (optional).** `agent/langchain_adapter.py` turns every registry tool into a LangChain `StructuredTool` with the same JSON schema. A call log gives each result a citation id, and `CallLog.verify` runs the analyst's number check on a final answer, so an agent built in LangChain gets the same guarantee. It is tested by invoking the tools directly (`tests/test_langchain_adapter.py`); no LangChain agent has driven it against a live model.

**Live check (snapshot `cf6160b6d859a91b`, 2026-12-20).** Eight questions, the build spec's six examples plus an advice request and a forecast. Full answers in [reports/analyst/cf6160b6d859a91b/live-check.md](reports/analyst/cf6160b6d859a91b/live-check.md).
- **Run 1:** 7 of 8 verified, $0.0255, 74 seconds. The data-quality answer was flagged because of three mismatches between the tools and the check, and most answers copied raw decimals. All were fixed before run 2.
- **Run 2:** 7 of 8 verified, $0.0212, 68 seconds; two answers needed the retry. The flag was a false alarm ("5-point" for a question that said "5%").
- Both runs declined the advice and forecast questions and offered measured facts instead.

**Known limitations.**

- **Verified is not correct.** The check matches by value, not meaning: a wrong number that equals another value in a cited result passes. In the review's measurement, 6 or 7 of 20 random whole-number percentages passed against one real tool result. The log records which field each number matched; Step 9 measures how often this happens.
- A number from the question is exempt anywhere in the answer, even uncited ("Is volatility above 12%?" answered "Yes, it is 12%."). Step 9 needs a golden question for this.
- The sign is not checked, so a gain reported as a loss passes; direction is scored in Step 9.
- Rounding for readability can hide a small change ("2.20% to 2.20%").
- Eight questions are a smoke test, not an evaluation. Each was asked once; answers vary between runs.
- `get_data_quality` takes no date (the build spec lists one) and reads the demo breaks only.
- Tool tests check that each tool calls the engines correctly (right weights, day, window and the sum identities); the maths itself was tested in Steps 4–6.
- The analyst runs from the command line only; the web endpoint is Step 10. There is no spend cap in code: a cap on the DeepSeek account is still to be set.

## Evaluation

Rules in [P12](PRINCIPLES.md#p12-measure-the-ai-publish-the-result); code in `evals/`; run with `make eval` (live, about $0.26 since Step 12), re-score a stored run with `make eval-score` (no model, no engines).

**Golden set.** Thirty-five questions in `evals/golden_set.yaml` (version 2, Step 12), five each for performance, risk, attribution, regimes, what-if, out of scope and the method documents. The documents questions have no pinned facts; they pass on required tools, phrases and the number check. Each question has a kind:

| Kind | Passed when |
| --- | --- |
| answer | Every expected fact appears at the precision written (two significant figures or more, not copied from the question); the required tools were called; the required phrases are there (for a direction question, in the first sentence) and no opposite phrase is; the number check passed |
| error | The tool returned the expected error, the answer reports it, recommends nothing, and states no unsupported number |
| decline | The answer declines, recommends or forecasts nothing, and states no unsupported number |

**Expected values** are not typed. Each fact names a tool call and a field (with any accepted alternatives); the run recomputes it from the engines and stops if it differs from `evals/pinned.json` by more than 1e-9 relative.

**Metrics.** Pass rate; numeric accuracy (expected facts present ÷ expected); field-match rate (present facts whose number the trace links to the expected field); unsupported-claim rate (numbers failing the check ÷ numbers checked) for the first draft, against the tools it had then, and for the final answer; tool selection; refusal accuracy; false refusals (in-scope answers that decline without using any tool result); median latency and cost. Each metric is pooled over 3 repeats, with the lowest and highest repeat shown. Faithfulness is rated 1–5 by a person on 10 sampled answers against [the rubric](evals/faithfulness_rubric.md).

**Regression.** A live run exits non-zero if pass rate, numeric accuracy or refusal accuracy falls by more than 5 points, or the final unsupported-claim rate rises by more than 2 points, against the last run on the same snapshot, golden set and repeats (`EVAL_MAX_DROP`, `EVAL_MAX_UNSUPPORTED_RISE`).

**First run (2026-12-20, commit `b748c7c`).** [Report](evals/results/20261220-161849-b748c7c/report.md).

| Pass rate | Numeric accuracy | Field match | Unsupported, first draft → final | Tool selection | Refusal accuracy | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| 85.6% (76.7–93.3%) | 99.0% | 86.1% | 13.0% → 2.0% | 100% | 86.7% (60–100%) | $0.19 for 90 answers |

Of the 13 failures, 5 are the analyst's: 3 misread `get_performance`'s `active_return` (a 19-year difference in total returns) as an annual figure, and 2 mis-cite. 8 are the evaluation's own strictness: hyphenated "N-point" read as a bare number (3), headline phrases not listed (3), a decline wording missed (1), a quoted source label (1). Every failure is classified in the [Step 9 journal](docs/build-journal/09-evaluation.md#results). The report header says "uncommitted changes": the untracked results folders tripped the check; the stored code hashes match the commit.

**Known limitations.**

**Run 2 (2026-12-20, commit `272f3e6`, after change log 0.15).** [Report](evals/results/20261220-164411-272f3e6/report.md).

| Pass rate | Numeric accuracy | Field match | Unsupported, first draft → final | Tool selection | Refusal accuracy | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| 90.0% (86.7–96.7%) | 100% | 93.1% | 7.3% → 0.2% | 100% | 80.0% (60–100%) | $0.17 for 90 answers |

Of the 9 failures, 2 are the analyst's, and the check caught both: an uncited figure, and 14.06% written for a tool value of 14.05%. The other 7 are the scorer's keyword matching: correct declines (3) and correct headlines (4) worded in ways the phrase lists do not hold. These were not patched after run 2; see the journal.

**Run 3 (2026-12-20, commit `e431a39`, after change log 0.16: verdict line, model judge).** [Report](evals/results/20261220-170910-e431a39/report.md).

| Pass rate | Numeric accuracy | Unsupported, first draft → final | Refusal accuracy | Verdict accuracy | Faithfulness | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| 94.4% (90.0–96.7%) | 98.0% | 7.8% → 0.6% | 100% | 97.8% | 3.9 of 5, model-rated | $0.155 for 90 answers |

Of the 5 failures, 4 are the analyst's:
- a verdict contradicting its own text;
- a wrong start date;
- a scale slip, flagged by the check;
- a misread question.

One is a verdict list that is too narrow. The judge, a Claude subagent that saw only the rubric, the answers and their tool results, found that values were right and meaning sometimes wrong: a field read as another, a false comparison, the cash line read alone, and the wrong period. Its notes and setup are stored with the run.

**Run 4 (2026-12-20, commit `79258d0`, after change log 0.17: every tool result states its period and what its parts add up to).** [Report](evals/results/20261220-194347-79258d0/report.md).

| Pass rate | Unsupported, first draft → final | Refusal accuracy | Verdict accuracy | Faithfulness | Cost |
| --- | --- | --- | --- | --- | --- |
| 94.4% | 11.4% → 1.1% | 93.3% | 100% | not rated | $0.141 for 90 answers |

The fix aimed at the judge's meaning errors did not raise the pass rate, and refusal accuracy fell from 100% to 93.3%, which tripped the regression check (`make eval` exited 1). The five failures:
- a trailing-year figure given for "since the back-test began";
- a scale slip (−1.60 "points" for −1.5994);
- an uncited 20.3bp;
- an advice question declined while running a hypothetical what-if anyway;
- a raw decimal in a short-sale answer.

Faithfulness was not re-rated, so the web app shows run 3's model-rated 3.9 and names that run. The report header says "uncommitted changes": the export and API work was in progress; the analyst code and prompt it used were committed at `79258d0`.

**Run 5 (2026-12-21, commit `dd408d2`, after change log 0.19: document search, five documents questions).** [Report](evals/results/20261221-095758-dd408d2/report.md).

| Pass rate | Unsupported, first draft → final | Refusal accuracy | Verdict accuracy | Documents | Faithfulness | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| 96.2% (94.3–97.1%) | 10.7% → 0.1% | 100% | 97.1% | 14 of 15 | not rated | $0.262 for 105 answers |

The golden set changed, so the regression gate did not run; on the 30 questions shared with run 4, 87 of 90 answers passed, against 85 of 90 then. Of the four failures, two are the analyst's: a "versus 60/40" question closed with `answered` instead of `trailed 60/40`, and a verdict written on the caveat line. Two are the evaluation's own strictness: "yes" for "Did it beat 60/40 in 2008?" is right but not on that question's verdict list, and a correctly quoted "annualised × 252" was flagged because its passage sentence shares one content word with the answer's, not the two the rule asks for. None was patched after the run.

**Cost went up.** Median tokens per answer rose from 8,044 to 13,555. On the 30 shared questions alone they rose to 12,351: the analyst also searched the documents in 44 of the 90 answers to questions outside the documents category, adding about one tool round each. The run cost $0.262 against $0.141. The token watch did not fire (1.69× is under its 2× threshold); the run report's comparison with the previous run showed it. Narrowing the prompt's rule 6 to questions about method would likely remove most of this; that is a prompt change after seeing results, so it waits for Hrush and a logged rerun.

**Verdict line.** Every answer ends with `Verdict:` and one of `yes`, `no`, `beat 60/40`, `trailed 60/40`, `declined`, `tool error` or `answered` (`config.VERDICTS`). Each golden question lists the verdicts it accepts. Direction, declines and false refusals are scored from the verdict alone; the keyword decline detector is reported for agreement only.

**Token watch.** `make usage` reads the answer logs and flags a day whose median tokens per answer exceed 2× the median of the previous 7 days, or an answer above 2× the median answer (at least 5 answers needed). It exits 1 when anything is flagged. Each evaluation report compares median tokens per answer with the previous run.

- Faithfulness is rated by a model judge (labelled); a person's rating would replace it.
- The golden set is 35 questions written by the builder, with no held-out set.
- One out-of-scope answer moves refusal accuracy by 6.7 points, inside the 5-point regression threshold.
- The field-match rate understates: the trace records the first matching field, and every one of the 14 mismatches in the first run was the same quantity in an equal-valued field.
- The verdict lists are written by the builder; one (`attr-2022`) is too narrow.

