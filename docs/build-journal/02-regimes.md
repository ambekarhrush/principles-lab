# Step 2 — Regime engine

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Label every month since 2008 as one of four growth × inflation environments, using only data published at the time (P2, P3). Then test whether each asset behaved as the environment map in P4 says it should. All Weather is organised around these environments, and labels built with hindsight would make every later result look better than it was.

## Decisions

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| How the publication lag is enforced | By publication dates, plus a check that a label never uses a figure for its own month | An extra one-month shift on top | Vintages already record when each value was known; an extra shift would only make labels staler |
| Which returns a label is compared with | Month t's returns against the label known at the end of month t | Next month's returns | All Weather does not time environments, so the table describes behaviour rather than testing a signal |
| Ties and gaps | A tie is falling (P3's wording); missing data leaves the month unlabelled | Treat missing as falling | A gap is not evidence that growth or inflation fell |
| How P4 is tested | One axis at a time: rising against falling growth, rising against falling inflation | Quadrant averages | P4's baskets are halves of each axis, not quadrants |
| Sensitivity | Five fixed alternatives written into P3 and `plab/config.py` before the first run | Choose the best-fitting definition | Picking the definition that fits best would be fitting the back-test to its data |

## What was built

- `plab/regimes.py`: point-in-time readers for vintage and market series, `classify_regimes`, monthly returns, the 60/40 benchmark, returns by quadrant and by axis, the P4 axis test, sensitivity agreement, and `make regimes`.
- `tests/test_regimes.py`: 26 tests on small hand-checked data.
- `reports/regimes/cf6160b6d859a91b.*`: report, monthly labels with the values behind each one, and return tables.
- P3 rules written before the code; a regime section in `METHODOLOGY.md`.

## How it was verified

- `make check` passes; see the harness log for counts.
- Hand-checked examples:
  - −0.9 to −0.5 is rising growth; a tie is falling.
  - CPI from 100 to 103 is 3.0% year on year.
  - Month-end prices 100, 110, 99 give returns of +10% and −10%.
  - 60/40 with +10% and −5% gives +4%.
- Look-ahead tests:
  - A revision published after the month-end does not change that month's label.
  - A figure for the month being labelled is never used.
  - October 2008, built from the release archive alone, is labelled falling growth (−1.78 against −0.96).
- On real data the labels match known history: inflation rising through 2021–22 and turning in October 2022; growth falling through late 2008.
- 227 months: 225 labelled and 2 unlabelled. The unlabelled ones need the October 2025 CPI, never published because of the government shutdown.

## Results

- **The P4 axis test: 10 of 18 links hold.**
  - Growth axis: 7 of 10 hold. The three that fail are close (EMB −0.6, IEF −0.4, TIP −2.0 points).
  - Inflation axis: 3 of 8 hold. Every asset held for rising inflation (TIP, EMB, GLD, DBC) did worse when inflation was labelled rising. September–October 2008 and 2022 explain most of the TIP and DBC gaps but only about a third of the EMB and GLD gaps; all four still fail without those periods.
- **Sensitivity:** the alternative definitions agree with the base labels in 65–76% of months.

[METHODOLOGY.md](../../METHODOLOGY.md#regime-classification) has the full explanation. The map was not changed.

The reviewer found no look-ahead and confirmed the counts. It found three explanations that claimed more than the data shows. My first draft said 2008 and 2022 explained "most" of the inflation failures; they explain about a third for EMB and GLD. All three were corrected with the recomputed figures.

## The AI engineer's view

This step produced a result the plan did not expect, and the principles decided in advance how to handle it. Changing the definition or the map until the table looked right would have been easy, and would have made the platform worthless as evidence. Instead, P3 fixed the definition and the alternatives before the first run, and the report publishes the exceptions next to the explanation. The same discipline applies later to the AI analyst: a system is only as trustworthy as its willingness to report the results that don't fit.

## Limitations and next

- P3 measures the realised direction of published data; its "Because" speaks of surprises. The 10-year breakeven agrees with the CPI label in only 70% of months.
- **Decision for Hrush, not blocking Step 3:** whether P4's rising-inflation basket should be revisited on economic grounds. Environment risk parity does not use the labels, so weights are unaffected either way.
- **Next: Step 3, construction engine.** It must decide how covariance is estimated for 2008–2010, before three years of EMB history exist.
