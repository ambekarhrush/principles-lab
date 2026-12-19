# Reconciliation against a synthetic administrator

Snapshot `cf6160b6d859a91b` · environment risk parity, account PL-ERP-01, a notional 100m USD on 2026-09-22 · 63 trading days to 2026-12-18 · 693 position-days, 26 dividend payments.

**Synthetic data.** The administrator file is built from our own book, rounded as an administrator reports it (whole shares, cents), with five breaks planted on purpose. The split is invented: no ETF in the universe split in this window (real splits found: 0). This tests the detector, not a real vendor.

## Result

- Demo: 5 of 5 planted breaks found, 5 correctly classified, 0 other breaks.
- 50 of 50 random placements (seeds 1 to 50) found and classified all five with no other break. The placements vary tickers and dates; each break is planted exactly as the generator defines it (an exact 2-for-1 split, an exact one-day lag, a dividend set to zero, an identical copy).
- Clean file: 0 breaks in the window; over the full back-test, 0 breaks across 151,894 position-days and 4 strategies. This is expected by construction: the tolerances are wider than rounding. It shows that no check fires on rounding, dividends or real splits over 18 years, not that the detector copes with a real vendor's noise.

## Break register

| ID | ETF | Dates | Caught by | Cause | Size, bp of NAV | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| B01 | EEM | 2026-09-23 to 2026-12-18 | price | Valuation timing | 18.47 (material) | 60 of 60 differing prices equal our previous day's close: the administrator values this fund one day late |
| B02 | SPY | 2026-10-12 | duplicate key | Data load: duplicate record | 980.35 (material) | key (2026-10-12, PL-ERP-01, SPY) appears 2 times; summing the rows would add 9.54m USD |
| B03 | HYG | 2026-11-27 to 2026-12-01 | price | Pricing source: stale price | 3.67 (material) | administrator price unchanged for 4 days in a row (2026-11-25 to 2026-12-01) while ours moved up to 0.37% |
| B04 | LQD | 2026-12-10 to 2026-12-18 | quantity | Corporate action: split not applied | 484.43 (material) | our quantity is 2 times the administrator's on all 7 days from 2026-12-10; our price fell to 1/2 that day: a split not applied to the position |
| B05 | TIP | 2026-12-18 | income | Corporate action: missing dividend | 20.67 (material) | our income 196,270.30 USD on this ex-date; administrator recorded none |

Suggested fixes:

- B01: Agree a common valuation point; the administrator uses the prior close.
- B02: Remove the duplicate row and check the load's de-duplication.
- B03: Ask which pricing source was used; re-price from the exchange close.
- B04: Ask the administrator to apply the split to the position from that date.
- B05: Ask the administrator to book the dividend; confirm ex-date and rate.

## What was planted

| Break | ETF | Dates |
| --- | --- | --- |
| missing dividend | TIP | 2026-12-18 |
| valuation timing | EEM | 2026-09-23 to 2026-12-18 |
| split not applied | LQD | 2026-12-10 to 2026-12-18 |
| stale price | HYG | 2026-11-27 to 2026-12-01 |
| duplicate record | SPY | 2026-10-12 |

## Clean file over the full back-test

| Strategy | Days | Position-days | Breaks |
| --- | --- | --- | --- |
| environment_risk_parity | 4752 | 51,968 | 0 |
| asset_risk_parity | 4752 | 51,968 | 0 |
| mean_variance | 4752 | 38,455 | 0 |
| sixty_forty | 4752 | 9,503 | 0 |

## Validation status across the build

| Check | Status | Detail |
| --- | --- | --- |
| Data build (P1) | pass | 0 blocking findings, 0 excused |
| Construction invariants (P5-P7) | pass | 0 failures |
| Back-test recalculation (P10) | pass | 0 failures; largest NAV gap 8.4e-14 |
| Risk contributions sum (P10) | pass | 0 failures; largest gap 5.6e-17 |
| Attribution sums (P10) | pass | 0 failures; largest gap 1.6e-13 |

## How to read this

- A difference is anything rounding cannot explain: price more than one cent apart, quantity more than one share, income more than one cent, or a record in one source only.
- Size is the largest daily value difference in basis points of that day's NAV; 1bp or more is material. A small break is still a break: it is wrong, just not large.
- Limitations: one account; the borrowing line is a loan and is not reconciled; the administrator's market value is checked only through its quantity and price; both sources share our prices, so this shows the detector works, not that a real administrator agrees with us.
