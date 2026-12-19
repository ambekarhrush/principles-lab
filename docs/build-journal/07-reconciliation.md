# Step 7 — Data quality and reconciliation

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Show that the platform can investigate discrepancies between two data sources: find each break, name its root cause, size it, and raise nothing on clean data (P10). The second source is a synthetic administrator file with five breaks planted on purpose.

## Decisions

Hrush approved the plan's six recommendations. One was changed before any run (see the tolerance row).

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| What is reconciled | Environment risk parity's back-test positions, last 63 trading days, a notional $100m | A longer window | A quarter is readable and has 26 real dividend payments |
| The second source | Our book rounded as an administrator reports it (whole shares, cents), then five breaks planted | Independent random noise | Rounding is the noise a real file always has; random noise would be invented |
| Tolerance | One cent of price, one share, one cent of income; size in bp of NAV, material at 1bp | 0.1bp of NAV on market value (the plan) | Checked before any run: cent rounding on a $40m position in a $20 ETF alone moves value by about 1bp, so the plan's tolerance would have flagged clean data |
| Order of checks | Duplicate keys first, removed before values are compared | Compare everything at once | One duplicate is one break, not a duplicate plus a value break |
| Anything no pattern fits | Logged as unexplained | Nearest known cause | Forcing a cause would hide what needs investigating |
| Evidence of generality | 50 random placements plus the clean file over the full back-test for all four strategies | The one demo | Five out of five on one fixed demo shows little |
| What is committed | Break register, scenarios and summary only; the administrator file stays in git-ignored `data/quality/` | Commit it all | It is built from Tiingo prices, which cannot be redistributed |
| Validation status grid | Built now, from the data manifest and each step's report summary | Leave it to Step 10 | It is the data-quality page's main table and costs little |

## What was built

- **`plab/quality.py`:**
  - `corporate_actions` reads dividends and splits from adjusted against unadjusted closes.
  - `book_positions` and `administrator_file` build the two sources.
  - `plant_*` and `plant_breaks` place the five synthetic breaks.
  - `reconcile`, `find_duplicates`, `detect_breaks` and `classify_break` find each break and name its cause.
  - `score` compares what was found with what was planted.
  - `register` is the break register; `validation_status` is the status grid.
  - The report, and `make quality`.
- **`plab/data.py`:** `load_close`, the unadjusted closes.
- **`plab/config.py`:** the reconciliation section (strategy, fund size, window, tolerances, materiality, pattern thresholds, what is planted, seeds).
- **Tests:** `tests/test_quality.py`, 42 tests.
- **Output:** `reports/quality/cf6160b6d859a91b/` holds the summary, the break register and the 50 scenarios.

## How it was verified

- **Hand-checked examples:**
  - **A dividend:** closes 100 then 99, adjusted flat, give $1.00 per share. A 3-for-1 split and a 1-for-2 reverse split are not dividends, and noise of 1e-12 is not a dividend.
  - **A position:** 0.25 of a $120m fund at $50 is 600,000 shares. A $0.50 dividend on the previous day's 500,000 shares is $250,000. Borrowing is not a position, and a short position stops the run.
  - **A size:** 1,000 shares at $50 on a $120m NAV is 4.17bp.
  - **Each pattern alone** on a six-ETF, ten-day book, with its dates and size. Then the paths that must not be forced into a cause: a 3% price error, a quantity gap that is not a whole number, income on a day with no ex-date, and a missing or extra record. Plus a cash fund closing flat for ten days, which is not stale.
- **On the real data:**
  - The demo found all five, correctly classified, with no other break.
  - All 50 random placements passed.
  - The clean file gave zero breaks over 151,894 position-days across four strategies, 2008 to 2026, including the real 3-for-1 EEM split of July 2008.
- **The status grid:** every earlier check on this snapshot passes.
- **Rerun:** byte-identical files.

- **Independent review** (`principles-reviewer`, run as a general-purpose agent) found nothing critical.
  - **What it reproduced:**
    - It re-ran the demo and all 50 seeds; every run gave exactly five breaks.
    - It recomputed the TIP dividend by hand: 441,403.02 shares × $0.444651 = $196,270.30, which is 20.67bp of NAV.
    - It confirmed the administrator file is git-ignored and that no price series reaches `reports/`.
  - **Six important findings:**
    - A blank price or income in the administrator file passed silently (any comparison with a missing value is false).
    - The timing rule labelled every differing day as timing once nine in ten matched. Five unrelated 4% price errors disappeared inside it.
    - The book recomputed shares every day from weight × NAV, which reinvested each dividend and also counted it as income. Detection was unaffected, since both sources came from the same book, but against a real administrator every ex-date would have looked like a quantity break.
    - A whole-number quantity gap was called a split even when our own prices showed none.
    - The clean-data result holds by construction, and each planted break is exact; the report did not say so.
    - Duplicate copies that differ were handled silently.
  - **Minor findings:**
    - an extra record on a date our book lacks got no size;
    - a lenient scorer;
    - hard-coded values;
    - wrong wording when the administrator holds more shares;
    - stale runs bridging days the ticker was not held;
    - a missing close silently zeroing a dividend;
    - untested branches.

  All were fixed, each with a test written first, and P10 was updated with a change-log row saying the rules changed after the first run. The results did not change: 5 of 5 in the demo, 50 of 50 placements (each with exactly five breaks), 0 breaks on clean data. No threshold was changed.

## The AI engineer's view

The first run passed everything, which is a reason for suspicion, not comfort. The administrator file is built from our own book, so the detector never meets a second vendor's noise. Its patterns were also written knowing what would be planted. What the tests do show is narrower but real:
- rounding never triggers a break;
- where the breaks fall does not matter;
- an error no pattern fits is reported as unexplained instead of being forced into a cause.

The review then showed the detector was looser than its tests: a missing field, an error hidden under a timing break and a "split" with no split in our prices all went through without a test catching them. The book was also wrong in a way the demo could not see, because both sources came from the same book. Each fix began with a test that failed.

Two claims in the agent's own first draft of the method notes were wrong:
- That the clean run had covered BIL's 2017 reverse split. No strategy held BIL then, so it was not tested.
- That P1 already compared a second price vendor. The function exists, but nothing runs it.

Both were checked against the data and corrected before the review.

## Results

Snapshot `cf6160b6d859a91b`, 22 September to 18 December 2026, environment risk parity, a notional $100m.

| ID | ETF | Dates | Cause | Size, bp of NAV |
| --- | --- | --- | --- | --- |
| B01 | EEM | 23 Sep to 18 Dec | Valuation timing: priced one day late (60 of 60 differing prices) | 18.5 |
| B02 | SPY | 12 Oct | Data load: duplicate record | 980.4 |
| B03 | HYG | 27 Nov to 1 Dec | Pricing source: stale price, four identical prices | 3.7 |
| B04 | LQD | 10 to 18 Dec | Corporate action: 2-for-1 split not applied (synthetic split) | 484.4 |
| B05 | TIP | 18 Dec | Corporate action: missing dividend ($196,270) | 20.7 |

- 50 of 50 random placements found and classified all five, with no other break.
- The clean file gave 0 breaks in the window and 0 over the full back-test for each strategy.

No threshold was changed after seeing these results.

## Limitations and next

- Both sources share our prices, so this shows the detector works, not that a real administrator agrees with us.
- The patterns were written knowing what would be planted; a break type never seen before would land in "unexplained" at best.
- Each planted break is exact. A timing difference that is not an exact one-day lag comes out as unexplained.
- One account. The borrowing line and the administrator's market-value field are not reconciled on their own.
- **Next: Step 8, the MCP server and AI analyst.** It must call tools for every number and cite them. First, confirm that DeepSeek's reasoning model supports tool calling.
