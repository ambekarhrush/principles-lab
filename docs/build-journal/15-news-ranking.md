# Step 15 (D3): Ranking the news against the portfolio

*2026-12-27 · live market data `faef64db0271c978`, prices as of 2026-12-24*

## Goal

Change a holding and see the news change order, with the reason for every move (P14, P15).

## Status: built and tested, on the branch `triage`; not merged

The 16 headlines are **invented** and labelled so on screen. Their records were written by hand, by the rules a model will follow in Step D4. The prices, sizes and links are real.

## How a headline gets its place

1. **Record.** Which market it is about, up or down, how severe, and the words that say so.
2. **Moves.** Severity picks a size from ten years of daily moves. Reliable links from the last 156 weeks move the other markets.
3. **Effect.** Every holding is valued again on those moves. The difference is the effect.
4. **Score.** Size of the net effect ÷ portfolio × freshness.

No step calls a model. An edit reprices and ranks everything again in about 8 to 14 milliseconds.

## An example that shows it

Raise the S&P 500 put from 0.27% to 1.50%:

| | Before | After |
| --- | --- | --- |
| "US shares tumble in heaviest selling of the year" | Number 1 | Number 13 |
| Net effect | −$1.79m | −$35k |
| Losses, gains | −$2.18m, +$0.39m | −$2.18m, +$2.14m |

The losses are the same. The hedge now offsets them, so this news matters less to this portfolio. Both sides stay on screen.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Reprice every holding for every headline | Keep a table of sensitivities | The same engine values and stresses the portfolio, so options react as they should |
| Two drivers: take the larger implied move | Add them | The two links partly measure the same thing |
| Say why each headline moved | Show the new order only | The reason is the useful part |
| Work out scores and listed effects a second way before showing them | Trust the engine | A check that repeats the same code cannot catch its mistakes |

## How it was verified

Rules and settings were committed before the code. Two subagents then worked in parallel, one on the measurements and one on the screen, while the main agent built the ranking. All 624 links were recomputed with separate code and agree. A reviewer who had not written the code worked eight results out by hand from the raw files, and all eight match.

After the fixes, 62 of 68 deliberate breaks are caught; the other six change nothing that matters or only a boundary case. In 1,226 accepted random edits on real prices, all 1,835 explanations that name a holding hold up.

## What went wrong

- **The explanation could be false.** About 7% of the explanations that named a holding named the wrong cause. One headline rose a place while its own effect shrank, and the screen credited the put. Only the reviewer's random edits found it. A holding is now named only if it pushed the headline the way it went.
- **One check could not fail.** It confirmed that a list just sorted was sorted. It now works the scores out again.
- **The quote check accepted parts of words.** This would have mattered once a model writes the quote.
- **The move behind an option could be missing from the explanation.** The inputs are now found by watching what the valuation reads, not from a list kept by hand.
- **An approved table was measured differently from the code.** It used weeks ending on Wednesday; the code uses Friday. On Friday weeks, gold's link to interest rates is not reliable, so it is zero. [INPUTS.md](../triage/INPUTS.md) carries a dated correction.

## The AI engineer's view

The model's job is kept small on purpose: turn a headline into a record that code can check. Everything after that is reproducible, so changing the portfolio costs no tokens. The reviewer earned its place here: the first tests all passed while the explanations were sometimes wrong.

## Limitations and next

- **Company news is narrow.** *Changed 2026-12-28 by Hrush's decision.* A company headline now moves only its own shares. Before, it also moved other markets through measured links, and only $54k of the Microsoft headline's $387k was Microsoft. A real knock-on to other companies is therefore not counted.
- **Links are weak evidence.** 201 of 624 change between reliable and not with the day a week ends on. With this many links, some pass the test by chance. They are averages, not causes.
- Weekly links are applied to daily moves. Crypto has 741 days of history, not ten years.
- A net effect near zero ranks low even when large gains and losses offset each other. The two sides are shown for that reason.
- One headline with a move that no price can take would refuse an edit. Measured sizes are far from this; Step D4 should set such a headline aside.

Next, D4: real headlines, read by a model.
