# Data: sources, dictionary and versioning

## Sources

| Data | Source | How |
| --- | --- | --- |
| Daily prices, 12 ETFs, from 2000 where available | Tiingo | `close` and dividend/split `adjClose` |
| CFNAIMA3, CPIAUCSL | ALFRED | Every vintage, so each date can be read as it looked then |
| CFNAIMA3 first releases, 2007 to May 2011 | Chicago Fed news release PDFs | `make cfnai-archive` writes `data/reference/cfnai_ma3_releases.csv` (committed, source URL on every row) |
| T10YIE, DTB3, EFFR, SOFR, DGS10, DFII10, DTWEXBGS, BAA10Y | FRED | Latest values |

Vendor responses and cleaned tables are not committed to git. Tiingo requires a licence to redistribute its data, so check its current terms before publishing anything derived from it.

## Tables in a snapshot (`data/clean/<hash>/`)

| Table | Index | Columns | Units |
| --- | --- | --- | --- |
| `prices_adjusted` | trading date | one per ticker | USD, adjusted for dividends and splits |
| `prices_close` | trading date | one per ticker | USD, unadjusted |
| `macro_<series>` (CFNAIMA3, CPIAUCSL) | row number | `date` (period), `published`, `value`, `source` | as published by FRED |
| `macro_<series>` (others) | row number | `date`, `value` | as published by FRED |

The other series have no `published` column: FRED stamps it with the download day, which says nothing about when a value was first known and would change the hash on every download.

## Versioning

`data/raw/<download time>/` holds the responses exactly as received. The snapshot hash is a SHA-256 (first 16 characters) of the cleaned table contents; loading recomputes it and refuses tables that no longer match. Raw files stay in JSON as the vendor sent them (the spec said Parquet; JSON keeps them byte-for-byte), and the manifest records their own hash. Each build writes `data/manifests/<hash>.json` (as-of date, download time, sources, row counts, pass or fail, excused findings) and `<hash>.md` (validation report). `make data ARGS=--offline` rebuilds from the latest raw download.

## Validation

The checks and their severities are listed under P1 in [PRINCIPLES.md](../PRINCIPLES.md).

## Limitations

- A day on which every asset is missing is not detected, because trading days are inferred from the prices themselves.
- The second-source price check is written but not run: no second vendor has been chosen.
- Release PDFs print CFNAI-MA3 to two decimals, the same precision as ALFRED.
- The first real snapshot (`cf6160b6d859a91b`, prices to 2026-12-18) passed with 52 high findings. The 38 large moves all fall on real market events (September–October 2008, May 2010, August 2011, April 2013, February 2018, March 2020, April 2025). The 14 stale prices are reported, not blocking.
