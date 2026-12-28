# Step 16 (D4): Real headlines, read by a model

*2026-12-28 · headlines from GDELT, 27 and 28 December 2026 · prices as of 2026-12-24*

## Goal

Replace the invented headlines with real ones. A model reads each once, code checks what it says, and the ranking from Step 15 does the rest (P14, P16, P17).

## Status: built, run live and tested, on the branch `triage`; not merged

How often the reader is right has **not** been measured. That is Step D6.

## From the internet to a rank

1. **Fetch.** GDELT publishes a file of the world's news every 15 minutes.
2. **Filter, free.** A small model on this computer keeps titles close to our example headlines and joins copies of the same story.
3. **Read, paid.** Each new story goes to DeepSeek alone, with the rulebook. The model never sees the portfolio and has no tools.
4. **Check.** Every field must have an allowed value. The quote and any company name must be in the headline. A bad record is asked for once more, then set aside.
5. **Rank.** Ordinary maths, as before. Changing a holding makes no AI calls.

The Mechanism panel shows each step. Every request can be opened to see what was sent, what came back and whether it was accepted.

## Results

| Run | Headlines | Read by the model | Could move a market | Cost at list price | Time |
| --- | --- | --- | --- | --- | --- |
| A full day, first rulebook | 45,696 | 878 | 74 | $0.1168 | 1 min 45 s |
| The same stories, corrected rulebook | already fetched | 878 | 17 | $0.1007 | 18.5 s of reading |
| One click, one new file | 438 | 5 | 0 | $0.0005 | 5.5 s |

**An edit on real headlines.** Raise the S&P 500 put from 0.27% to 1.50%: 13 of the 17 headlines change place in about 10 milliseconds. A headline about US shares rising falls from 5 to 9, because the put now loses $214k when shares rise, against $39k before. Real headlines are not quoted here: their wording stays out of the repository (P14).

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Read each headline without the portfolio | Ask the model what matters to this portfolio | One reading serves every edit, and the ranking can be reproduced |
| One request for each story | Many headlines in one request | A hostile headline cannot affect how another is read |
| Filter on this computer first | Send every title to the model | It cut 45,696 titles to 878 |
| Show the company's name as the headline writes it | Show what the model typed | Nothing the model invents can reach that line |

## What went wrong

- **The first rulebook gave poor results.** A Qatari property report ranked first, and full-year moves were read as 1-in-100 days. The rules were corrected once and logged (change log 0.26), before any scoring. The headlines of 27 and 28 December can therefore not be used to score the reader.
- **The review found two ways to lose paid readings.** One malformed reply, or half a character in one, stopped the whole batch from being saved. One bad story now costs only itself, and readings are saved every 160 stories.
- **The page said things that were not true.** After a restart, days-old news still read "seen 15 min ago". It also said every story was read "once" by today's model. Ages now have a stated time, and the note names whoever did the reading.
- **A damaged file stopped the dashboard from opening.** It now opens on the invented headlines and says why. A single damaged record is set aside.
- **The company check could be passed with punctuation or half a word.** It now needs whole words, in order.
- **A click after the fixes showed one more.** GDELT names files a few minutes ahead, so the page claimed news from the future.

## How it was verified

The review made 48 deliberate breaks. The tests now also catch the ones it reported as missed that affect counts, times and records. All Python tests pass (97% coverage), as do 57 unit tests of the page's code and 195 browser tests, which use made-up data. The live runs were checked by hand on screen.

## Limitations and next

- **The reader makes mistakes.** One example is on screen today: a headline about Israel's market is read as US shares.
- The filter can drop real news. Neither error rate is known yet.
- `make news` and the button should not run at the same time: both could pay for the same stories, and one result would be lost.
- While news is being refreshed, a reload of the page waits for it to finish.
- News about a company we do not price is listed with no effect.
- A failed request may still be billed. The page says its cost is not known.

Next, D5: the agent on the left, answering questions about the portfolio on screen.
