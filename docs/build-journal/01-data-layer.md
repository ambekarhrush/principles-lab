# Step 1 — Data layer

Date: 2026-12-19 · Author: Hrush Ambekar

## Goal

Build the data that every later number depends on. Each build must be validated, carry a content hash, and keep macro data as it was first published (P1, P2). The JD's top theme is accurate, validated, auditable data.

## Decisions

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| Price source | Tiingo (adjusted and unadjusted close) | Stooq, Alpha Vantage | Clean API with adjusted prices and a free tier. It needs a licence to redistribute, so derived data is checked against its terms before publishing |
| Macro history | Every ALFRED vintage for the two series that drive regimes; latest values for the rest | Vintages for everything | Only the regime inputs make decisions in the back-test; the rest describe risk factors |
| What blocks a build | Critical findings, unless recorded with a reason | Warn only | P1: no analytic runs on unvalidated data. Recorded exceptions keep the audit trail |
| What the hash covers | Cleaned values only, not FRED's download-day stamp | Hash the raw files | The same values must give the same version, whichever day they were downloaded |
| Raw storage | JSON exactly as received, with its own hash in the manifest | Parquet, as the spec said | Byte-for-byte originals are easier to audit |
| Growth data before May 2011 | First-release values from the Chicago Fed's 53 monthly release PDFs (2007 to May 2011), checked against ALFRED on the release they share | Revised data, disclosed; start the back-test in 2011 | Revised data would put look-ahead into the 2008 regimes; a 2011 start would lose the 2008 crisis, the case P9 most needs |
| Credit spread | Moody's Baa minus 10-year Treasury (BAA10Y) | ICE BofA high-yield spread; HYG minus IEF returns | FRED now keeps only three years of the ICE BofA series; BAA10Y is a credit spread with full history |
| Stale check on cash | BIL exempt, reason written into P1 | Keep it, raise the threshold | 356 of the first download's 410 findings were BIL closing unchanged at near-zero rates: noise that hides real findings. This changes a data check, not a strategy setting |
| HTTP | Python standard library | `requests` | One fewer dependency; the key travels in a header for Tiingo and is removed from every error message |

## What was built

- `plab/data.py`: download, parse, validate, build a snapshot and load it.
- `plab/cfnai_archive.py`: reads the growth signal as first published from the Chicago Fed's release PDFs; `data/reference/cfnai_ma3_releases.csv` (371 values from 53 releases, source URL on every row). Also `as_of_series`, which returns a macro series as it looked on a given date.
- `plab/config.py`: sources, validation thresholds, required start date for each macro series, and known exceptions.
- `tests/test_data.py` and `tests/test_cfnai_archive.py`: tests on small hand-checkable data. None of them uses the network.
- `docs/DATA.md` (data dictionary), the P1 check table in `PRINCIPLES.md`, and `make data` (`ARGS=--offline` rebuilds from the latest download).

## How it was verified

- `make check` passes: lint is clean, all 78 tests pass, and coverage on `plab` is 96%.
- Look-ahead tests: making later prices crash does not change outlier flags on earlier dates, and `as_of_series` returns only values published by the given date.
- Building the same raw files twice gives the same hash.
- An independent review by the `principles-reviewer` subagent found 2 critical and 5 important problems. All were fixed, each with a test written first:
  - A truncated price history passed validation. It is now critical.
  - Most macro series and the unadjusted close were not validated.
  - The hash changed on every download.
  - Edited tables still loaded.
  - Duplicate dates were not detected.
  - A withdrawn macro value could come back.
  - Excused findings left no trace.
- **First real snapshot, `cf6160b6d859a91b`** (prices to 2026-12-18): passed, 0 blocking, 52 high findings.
  - The first download blocked on the two expected problems: growth vintages starting in 2011 and the high-yield spread starting in 2023. Both were fixed by the decisions above, not by excusing them.
  - All 38 large daily moves fall on real market events, for example Lehman week, 13 October 2008, March 2020 and 9 April 2025.
  - Rebuilding offline from the same raw files gives the same hash.
  - A second review found no look-ahead and no misread values; its four gaps were fixed. Every release is now checked for the expected months, a shifted month in the shared release blocks, and the manifest records what was compared.
  - The archive matches the January 2008 release by hand (December 2007: −0.67) and agrees with ALFRED on all seven values of the shared May 2011 release.

## The AI engineer's view

The useful part of this step was the review, not the first draft. The draft passed 44 of its own tests and still let a truncated price history through. That is exactly how a back-test silently drops an asset. The tests checked what the code did, not what the principle required. A separate reviewer, briefed to find problems rather than approve, read the code against P1 and found the gap. This is the same builder-and-checker split the platform uses for its AI analyst.

## Limitations and next

- **Open: covariance warm-up.** P6 needs three years of returns before the first rebalance. EMB starts in December 2007, so Step 3 must decide how the 2008–2010 estimates are made.
- The second-source price check is written but not run, because no second vendor has been chosen.
- Before May 2011 the growth series holds only the months the releases printed (about three years back from each date), not the full history. The P3 rule needs only three months, but Step 2 must not reach further back, and must test a 2008 date.
- **Next:** Step 2, the regime engine.
