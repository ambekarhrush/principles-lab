# Principles

> "If this happens, do this, because of that." Every rule the system follows is written here in plain English before it is coded. Each rule names the code that implements it and the evidence that tests it. If the code and this document disagree, the code is wrong.

Version 0.1 · Step 0 · Author: Hrush Ambekar

Status legend: **Drafted** (written, not yet coded) · **Coded** (implemented) · **Tested** (back-tested or unit-tested, evidence linked)

---

## P1. Data comes before decisions

**Rule.** No analytic runs on data that has not passed validation. Every data build is versioned and carries a content hash, and every number shown in the app displays the as-of date and snapshot hash it came from.

The checks, run on every build (thresholds in `plab/config.py`):

| Check | Severity |
| --- | --- |
| A universe asset has no price on a day other assets traded, after its first price | Critical |
| An asset's first price is more than 7 days after the back-test start | Critical |
| A date appears twice in an asset's price history | Critical |
| A price (adjusted or unadjusted) is zero or negative | Critical |
| A macro series has no values, or none from the date it is needed (back-test start, except SOFR) | Critical |
| First-release CFNAI-MA3 values from the Chicago Fed's release PDFs disagree with ALFRED on the release they share (May 2011) | Critical |
| Macro history used for decisions is published before its month ends, or its first vintage is later than the back-test start | Critical |
| A daily move exceeds 8 standard deviations of the previous 252 days (at least 60) | High |
| A price is unchanged for 3 closes in a row (except the cash fund, BIL, which can close unchanged for days when rates are near zero) | High |
| Two vendors' closes differ by more than 0.5% (not run until a second vendor is chosen) | Medium |

A critical finding blocks the snapshot until it is fixed, or investigated and recorded with a reason in `KNOWN_EXCEPTIONS`; excused findings and their reasons appear in the manifest and report. High and medium findings are reported. A snapshot that failed, or whose tables no longer match its hash, cannot be loaded.

**Because.** Every risk, attribution and construction number is only as good as its inputs. A wrong price shown to a decision-maker damages trust in the whole platform.

**Code.** `plab.data`, `plab.config` · **Evidence.** `tests/test_data.py`; validation report per build · **Status.** Tested (snapshot `cf6160b6d859a91b` passed)

## P2. Use only what was known at the time

**Rule.** Back-tests use macro data as first published (ALFRED vintages), lagged one month for publication delay. Prices use only information available at each date's close.

ALFRED's vintages of the growth signal (CFNAIMA3) begin on 2011-05-23. Before that, the values come from the Chicago Fed's monthly news releases, each dated on the day it was published, and are checked against ALFRED on the release both sources share.

**Because.** Revised data and future information make back-tests look better than reality (look-ahead bias). For example, in October 2008 the September 2008 growth signal stood at −1.78 as published; today's revised figure is −1.69.

**Code.** `plab.data`, `plab.cfnai_archive`, `plab.regimes` (Step 2) · **Evidence.** `tests/test_data.py`, `tests/test_cfnai_archive.py`; vintage and archive checks in the validation report · **Status.** Coded for data (Step 1); regimes in Step 2

## P3. Returns are driven by growth and inflation surprises

**Rule.** Each month is classified into one of four environments:

- Growth is **rising** if the Chicago Fed National Activity Index 3-month average (CFNAIMA3) is higher than three months earlier; otherwise **falling**.
- Inflation is **rising** if CPI year-on-year inflation is higher than six months earlier; otherwise **falling**.

How a month is labelled:

- At each month-end, use the latest values published by that day. A figure for the month being labelled is never used, even if one were published, so every label is at least one month behind (P2).
- A tie counts as **falling**. A month without enough published history is left **unlabelled**, never "falling".
- The latest published figure is used whatever its age; a delayed release makes a label staler, not missing. The age of every figure is recorded with its label.
- Month t's asset returns are compared with the label known at the end of month t. All Weather does not time environments, so this describes how assets behaved; it is not a trading signal.
- P4 is tested one axis at a time: each asset should earn more in the environment it is held for than in the opposite one (for example, rising growth against falling growth). Assets that don't are reported as exceptions with an explanation; the map is not changed to fit the result.
- Fixed alternatives are run as a sensitivity test: growth windows of 1 and 6 months, inflation windows of 3 and 12 months, and 10-year breakeven inflation in place of CPI. Their agreement with the base labels is published. The base definition above does not change because of them.

**Because.** Asset prices respond mainly to changes in growth and inflation relative to expectations. This is the logic of the publicly described All Weather approach.

**Code.** `plab.regimes`, parameters in `plab.config` · **Evidence.** `tests/test_regimes.py`; `reports/regimes/cf6160b6d859a91b.md`; [METHODOLOGY](METHODOLOGY.md#regime-classification) · **Status.** Tested. Labels depend materially on the definition (65–76% agreement with the alternatives)

## P4. Each asset is held for the environments it protects against

**Rule.** Assets are mapped to environment baskets as follows (an asset in two baskets is split equally between them):

| Environment | Assets |
| --- | --- |
| Rising growth | SPY, EFA, EEM, LQD, HYG, EMB, DBC |
| Falling growth | IEF, TLT, TIP |
| Rising inflation | TIP, EMB, GLD, DBC |
| Falling inflation | SPY, EFA, IEF, TLT |

**Because.** A portfolio that holds something for every environment does not depend on predicting which one comes next.

**Code.** `plab.config.ENVIRONMENT_MAP` · **Evidence.** `tests/test_config.py` checks coverage and consistency; regime performance table (Step 2) checks the economic intuition: 10 of 18 links hold; every rising-inflation asset fails, see [METHODOLOGY](METHODOLOGY.md#regime-classification) · **Status.** Coded; evidence mixed, open for review

## P5. Balance risk, not capital

**Rule.** Within each environment basket, assets contribute equal risk. Across baskets, each of the four environments contributes equal risk to the total portfolio.

**Because.** Equal capital is not equal risk: in a 60/40 portfolio, equities supply roughly 90% of the risk. Balancing risk means no single environment dominates outcomes.

**Code.** `plab.construct.environment_risk_parity` (Step 3) · **Evidence.** Risk contributions per environment equal within tolerance on every rebalance date · **Status.** Drafted

## P6. Estimate risk conservatively and stably

**Rule.** Covariance is estimated from three years of daily returns with Ledoit-Wolf shrinkage. Short-term volatility monitoring uses EWMA with λ = 0.94.

**Because.** Raw sample covariance is noisy and makes allocations unstable. Shrinkage trades a little bias for much more stability.

**Code.** `plab.risk`, parameters in `plab.config` · **Evidence.** Weight stability across estimation windows · **Status.** Drafted

## P7. Target a steady level of risk

**Rule.** Scale the whole portfolio to a 10% annualised volatility target, with gross exposure capped at 2.0×. Any shortfall sits in cash (BIL); any excess is financed at the cash rate plus 0.5%.

**Because.** A constant risk level makes outcomes comparable over time and with a balanced portfolio. The cap limits the damage when volatility estimates are wrong.

**Code.** `plab.construct.vol_target` (Step 3) · **Evidence.** Realised vs target volatility in the back-test · **Status.** Drafted

## P8. Rebalance on a schedule, and when drift matters

**Rule.** Rebalance at each month-end, or sooner if any weight drifts more than 2.5 percentage points from target. Trades cost 5bp one way.

**Because.** Rebalancing keeps risk balanced. Bands avoid paying costs for trades too small to matter.

**Code.** `plab.backtest` (Step 4) · **Evidence.** Turnover and cost reports · **Status.** Drafted

## P9. Test every principle where it is likely to fail

**Rule.** Every strategy is back-tested from 2008 with costs and financing, and results are shown by regime and for named stress periods (2008, 2020, 2022), including the periods where it did badly.

**Because.** A principle that only works in one regime is not a principle. Showing the failures is how the logic gets improved.

**Code.** `plab.backtest`, `plab.metrics` (Step 4) · **Evidence.** Back-test report · **Status.** Drafted

## P10. Every number must reconcile

**Rule.** Weights sum to 100% (±0.01%). Risk contributions sum to total volatility (±0.01%). Attribution effects sum to active return (±0.5bp). Any failure blocks publication.

**Because.** Numbers that don't add up mean something upstream is wrong, even if each number looks plausible.

**Code.** `plab.quality` (Step 7) and invariant tests across all engines · **Evidence.** Test suite and validation report · **Status.** Drafted

## P11. The AI explains; it never invents

**Rule.** The AI analyst gets every number from a tool call and cites it. It answers headline first, then drivers, then caveats. It declines questions the tools cannot answer and never gives investment advice. Its tools are read-only.

**Because.** AI is useful as a partner that explains its reasoning and can be challenged, not as an oracle. Trust requires being able to check every claim.

**Code.** `mcp_server/`, `agent/` (Step 8) · **Evidence.** Evaluation results (Step 9) · **Status.** Drafted

## P12. Measure the AI, publish the result

**Rule.** The AI is tested against a golden set of questions with verified answers on every change to prompts, tools or model version. Results are published in the app, including failures.

**Because.** "It seems to work" is not evidence. Measured quality, honestly reported, is.

**Code.** `evals/` (Step 9) · **Evidence.** Evaluation page and results by commit · **Status.** Drafted

---

## Change log

| Version | Date | Change |
| --- | --- | --- |
| 0.1 | 2026-12-19 | First draft of P1–P12 (Step 0) |
| 0.2 | 2026-12-19 | P1: validation checks, thresholds and blocking rule written down (Step 1) |
| 0.3 | 2026-12-19 | P1: cash fund exempt from the stale-price check; archive reconciliation check. P2: first-release growth data before 2011 from Chicago Fed releases. Credit factor uses BAA10Y (FRED now keeps only three years of the ICE BofA high-yield spread) |
| 0.4 | 2026-12-19 | P3: how months are labelled, ties, gaps, the axis test of P4 and the sensitivity variants written down before coding (Step 2) |
