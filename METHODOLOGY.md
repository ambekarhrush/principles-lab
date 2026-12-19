# Methodology

Formulas, conventions and known limitations. Each section is filled in as its step is built.

| Section | Step | Status |
| --- | --- | --- |
| [Data sources, validation and versioning](docs/DATA.md) | 1 | Done |
| [Regime classification](#regime-classification) | 2 | Done |
| Portfolio construction | 3 | Not started |
| Back-test mechanics | 4 | Not started |
| Risk measures | 5 | Not started |
| Attribution | 6 | Not started |
| Reconciliation | 7 | Not started |
| AI analyst and tools | 8 | Not started |
| Evaluation | 9 | Not started |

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
