# Step 13 (D0 and D1): The live portfolio and its valuations

*2026-12-26 · live market data `faef64db0271c978`, prices as of 2026-12-24*

## Goal

Start the second part of the project: one dashboard where a portfolio, the news and the research agent share the same holdings, with the mechanism visible (`docs/triage/DESIGN.md`). This step fixes the inputs and values all 36 holdings, each showing where its number comes from (P13).

## Status: built and tested, on the branch `triage`; not merged

There is no screen yet. The portfolio prints as a table with `make live`.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| One invented $100m portfolio in one table | Separate private and public books | 1% is about $1m, and one table is easier to follow (Hrush's choice) |
| Seven methods for 36 holdings | A model per holding | Enough to explain each asset type, few enough to know well |
| Units fixed at the start date | Weights fixed every day | Values and weights then move as they would in reality |
| GDELT's 15-minute files | Its search API | Three of four spaced requests were refused; sample files held 464 to 1,429 headlines |
| Shock sizes from ten years of moves | Sizes chosen by hand | The first hand-picked rate shock (0.50 points) was three times a 1-in-100 day (0.16) |
| Half of a rate move reaches buildings and projects | All of it, or none | Appraised values react slowly; it is an assumption and is labelled as one |

## What was built

- `plab/market.py`: downloads 30 price histories and 12 market levels, validates them, saves them under a content hash and refuses an edited copy. Vendor prices stay out of Git.
- `plab/valuation.py`: the seven methods. Each returns a value, its inputs (real or assumed, with source and date), the working in words, exposure and confidence.
- `plab/holdings.py`: units, values, weights and the table.
- P13 to P17 in `PRINCIPLES.md`, and the approved inputs in `plab/config.py`.

## How it was verified

Every method has a hand-worked example in `tests/test_valuation.py`. The options match Hull's textbook example and put–call parity. The reviewer recomputed ten holdings independently and matched the code.

On real data, all 36 holdings start exactly at their target weights and $100.00m, and stood at $100.36m on 24 December. With shares up 0.8% that day, the S&P 500 holding gained $47,000 and the put lost $28,000, as a partial hedge should.

## What went wrong

- **The vendor sent prices for Christmas Day.** Every ticker had a row with zero volume and the previous close. The first real run was dated 25 December. Days with no trading are now dropped, and one ticker missing on a real trading day blocks the data.
- **The first split check could never have fired.** It compared two prices the vendor always makes equal, and its test shared the mistake. The review then found that the corrected version could block the portfolio permanently. Splits now multiply the units.
- **The put lagged the holding it protects.** The index level is published a day after share prices. It is now moved with SPY to the same close.
- **Expired contracts kept repricing and loan repayments vanished.** The portfolio is now refused after 23 June 2027 until new terms are set.
- **The price source limits requests per hour.** Two full refreshes used it up. A failed refresh keeps the saved data and says so. The dashboard needs a lighter price update.

## The AI engineer's view

Valuation is a pure function of terms and market levels: no files, network or clock. That is what will let one headline be tested against 36 holdings by changing a few levels and calling the same code again, with no model involved. The model reads news; it never prices anything (P14).

## Limitations and next

- Private holdings and contracts are invented. Their values are estimates and are labelled so.
- Prices are daily closes. Levels carry different dates, all shown.
- The AI startup and buyout fund hold 1.28 and 1.05 units, because their index moves since September were applied before scaling to the target weight.
- The $100.36m total is one day's movement, not a performance record.

Next, D2: the dashboard itself, with live editing and the mechanism panel.
