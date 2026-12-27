# Step 14 (D2): The dashboard and its mechanism panel

*2026-12-27 · live market data `faef64db0271c978`, prices as of 2026-12-24*

## Goal

Put the portfolio on one screen, let Hrush change it live, and show every step the system takes (P13, P17).

## Status: built and tested, on the branch `triage`; not merged

Run `make live` once, then `make dashboard`, and open http://localhost:3000/live. It runs on the presenter's machine only. The public site's build leaves it out.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| The mechanism panel draws the run's own record | Write messages for the screen | A step exists only if its code ran, so the panel cannot describe something that did not happen |
| Steps are streamed as they start and end | Send the result at the end | A slow step is seen running; nothing is animated |
| Cash takes the other side of every edit | Scale the other holdings | One change moves one holding, and the total stays the same |
| Work on a copy, replace after the last check | Edit in place | A refused or failed action leaves the portfolio exactly as it was |
| One quote request for all 30 tickers | 30 daily downloads | 0.16 seconds instead of most of the hourly limit |
| The browser does no portfolio maths | Recalculate in the page | One source for every number |

## What was built

- `plab/runlog.py`: a run, its steps, times, facts and checks.
- `plab/desk.py`: open, edit, refresh and reset. Six checks after an edit, worked out separately from the pricing engine where possible.
- `plab/market.py`: quotes for the day, used only if the ticker has traded and its previous close matches ours.
- `api/live.py`: the endpoints. An action answers with one line per step.
- `web/app/(desk)/live`: the screen. The public pages moved to `web/app/(site)`; their addresses did not change.

## How it was verified

Tests came before the code. A separate reviewer then broke copies of the code on purpose; eight of those breaks passed the first tests. After the fixes, ten deliberate breaks were all caught. The reviewer also ran 2,636 random edits on real data: the total never moved by a cent and cash never went meaningfully negative.

In the browser the screen was checked against the real server, plus two prepared cases: cash at exactly $0, and a day when shares fall 3%. A refresh with real new prices has not been seen yet, because markets were closed.

## What went wrong

- **The record could say something untrue.** After a rejected refresh, the next click reported that prices had been "reused". Another message could claim there had been no trading since a day that had been overtaken. These broke P17, the rule this step exists for.
- **Some checks could not fail.** One confirmed that weights add up to 100%, which is true by construction. They were replaced with comparisons that can fail.
- **Spending exactly all the cash was refused** for 8 of 35 holdings, because of rounding.
- **The Christmas prices reached the public site.** The main project's brief of 26 December described a day when markets were closed. The obvious fix, dropping any price with no volume, would have blocked every later brief: two funds each had one quiet day years ago. A day is now dropped only if no fund traded, and the published brief carries a dated correction.

- **The first table was too busy.** Hrush did not know what the confidence column meant. The table went from nine columns to six; dollar change, exposure and a plain sentence on how good the estimate is moved to the card.

## The AI engineer's view

This step makes no AI call, and the panel says so. The same record will carry the prompt, the tool calls and the checks once the news and the agent arrive, so they will be shown on the same terms as the maths. Two subagents worked in parallel: one built the screen from the server's written contract, the other attacked the server without having written it.

## Limitations and next

- One portfolio per server, held in memory. A restart returns to the starting portfolio.
- Day change uses the holdings on screen, so an edit changes it. It is not a trading record.
- Repricing usually takes a few milliseconds, but has taken over 100 while the development server was busy.

Next, D3: shocks and ranking, using a small set of invented headlines labelled as such.
