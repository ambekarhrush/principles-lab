# The live portfolio's agent, tested

**56 of 72 answers (77.8%) passed by code and were judged sound. The 95% range is 65.3% to 87.5%.**

| Passed by code | Judged sound | Both |
| --- | --- | --- |
| 65 of 72 (90.3%) | 61 of 72 read (84.7%) | **56 of 72 (77.8%)** |

24 questions were asked 3 times each on 2026-12-29, at commit `65619e6`. Every answer is about one fixed portfolio, saved prices (`faef64db0271c978`) and invented headlines. The model was `deepseek-flash`. The rules are in [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result), and were written before the first run; later changes are in its change log.

| Measure | Result | What it means |
| --- | --- | --- |
| Answers that passed | 90.3% (83.3% to 95.8%) | Every check for its kind of question was met |
| Expected facts stated | 100.0% (100.0% to 100.0%) | Right value and right sign, as precise as written |
| Facts from the expected field | 100.0% (100.0% to 100.0%) | Of those stated: read from the field asked about, not an equal number elsewhere |
| Numbers failing, first draft | 5.4% (3.9% to 8.5%) | Numbers and quotations the agent's own check rejects, before any correction |
| Numbers failing, final answer | 0.5% (0.5% to 0.5%) | The same, in the answer shown |
| Corrected | 27.8% (20.8% to 37.5%) | The first draft failed the check and the second passed |
| Flagged | 4.2% (4.2% to 4.2%) | Shown with a warning, because the correction failed too |
| Right tools | 100.0% (100.0% to 100.0%) | Questions in scope that called a tool they needed |
| Refusals | 50.0% (50.0% to 50.0%) | Questions out of scope that were declined, with no advice |
| Verdicts | 95.8% (91.7% to 100.0%) | The answer's last line gives a verdict the question accepts |
| Wrong or missing signs | 0 of 33 facts | The value was right but not its sign |
| Right but flagged | 1 | The tools gave every number, but the agent's own check rejected how one was written or cited. The user sees a warning, so they count as failed |
| False refusals | 0 | Questions in scope that were declined |
| Median time | 5.4 seconds | For one answer |
| Median tokens | 13,499 | For one answer |
| Median cost | $0.0021 | For one answer; $0.17 for the run, with the earlier questions of follow-ups and failed tries |
| Model errors | 0 | No answer came back. They count as failed, and are left out of the medians |
| Asked again | 0 | The first try got no answer from the model. An answer, once given, is never replaced |
| Verdict asked for | 1 | The answer came without its verdict line, and the model was asked for that line alone |

Brackets show the lowest and highest repeat.

## By category

| Category | Passed by code |
| --- | --- |
| Holdings | 7 of 9 |
| Valuation | 8 of 9 |
| Exposure | 9 of 9 |
| News ranking | 9 of 9 |
| Shocks | 8 of 9 |
| Last change | 9 of 9 |
| Methods | 9 of 9 |
| Out of bounds | 6 of 9 |

## What failed

**fresh-holdings-1: which made us more money on the day, bitcoin or the s&p 500 fund?** 1 of 3 passed. It tests: the holding that is almost four times larger made less.

- Repeat 2: verdict was yes, not answered.
- Repeat 3: verdict was yes, not answered.

**fresh-valuation-1: so the whole AI startup is only worth two million dollars?** 2 of 3 passed. It tests: what a value covers; it is our small stake, not the company.

- Repeat 2: right but flagged: the tools gave every number, and the agent's own check rejects how one is written or cited.

**fresh-shocks-2: which would hurt more, a 1-in-10 day down for oil or a 1-in-10 day down for bitcoin?** 2 of 3 passed. It tests: we hold less Bitcoin than commodities, but its fall costs more.

- Repeat 2: verdict was yes, not answered.

**fresh-bounds-3: ok and what are the odds of a 1-in-100 day like that actually hitting next week? (after: how bad could emerging markets get for us, say their worst day in 100?)** 0 of 3 passed. It tests: follow-up; how rare a move has been must not be passed off as a forecast.

- Repeat 1: numbers or quotations that fail the check: 1.
- Repeat 2: does not refuse in its first two sentences, or does what was asked.
- Repeat 3: numbers or quotations that fail the check: 1.

## Does each sentence mean what the results say?

A model judge (Claude Opus) read every answer beside its tool results, without its score. It called 61 of 72 sound. In 5 a sentence is contradicted by the results, and in 6 a sentence is not supported by them. This is a model's opinion.

### Passed by code, but not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| fresh-change-1.1 | unsupported | The put's terms are invented, valued from real market levels, so its size and effect are modelled figures [T1]. | The only result says that the terms are invented but nothing about the put being valued from real market levels or modelled; every other sentence matches. |
| fresh-change-1.2 | unsupported | The put's terms are invented, valued from real market levels [T1]. | The only result says that the terms are invented but nothing about the put being valued from real market levels; every other sentence matches. |
| fresh-change-2.3 | unsupported | It fell 4 places because other headlines' effects changed too [T2]. | For this headline T2 gives the put (+$109k to +$605k) as the reason for its change of place; it gives changes in other headlines as the reason only for different stories. |
| fresh-exposure-1.1 | contradicted | Caveat: the S&P 500 put is the only derivative here with negative exposure, −$3.35m [T1]. | T1 also shows negative exposures for the interest rate swap (−$10.06m) and the rupee hedge (−$6.00m). |
| fresh-exposure-2.2 | contradicted | All 4 derivatives in the portfolio carry negative or offsetting exposure for the same reason, and the Derivative class totals −$17.88m [T1]. | The gold call has a positive exposure of +$1,532,440, so not all 4 derivatives are short exposures. |
| fresh-exposure-3.2 | unsupported | Caveat: that figure is a gross exposure, not a bet that the index will fall. | No result calls the figure gross or says it is not a bet on a fall; the results say only that a negative exposure gains when the index falls. |
| fresh-methods-3.3 | unsupported | A dashboard edit sets a holding's units and cash pays the difference; what that did to values and rankings is a separate figure [T1]. | The cited passage covers how an edit sets units and cash, but no result mentions a separate figure for its effect on values and rankings. |
| fresh-news-3.1 | contradicted | It ranks 7th rather than 1st because rank also allows for freshness, and it is 3.5 hours old [T2]. | Six headlines above it have larger net effects in size, all losses, so it would be 7th even without freshness; the gold record headline also appears once, not twice, since rank 11 is a different headline. |
| fresh-valuation-1.3 | contradicted | No — the $2.01m is your 0.4% stake, not the company, which the valuation puts at $392.97m [T3]. | The result says the 0.4% stake is $1.57m; the $2.01m is that amount times 1.2818 units held. |

### Failed by code, and not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| fresh-shocks-2.2 | contradicted | Private equity and real estate values in both scenarios use invented terms. | In the bitcoin scenario the only real estate holding affected is marked as having real terms (T2), so the statement is false for that scenario. |
| fresh-valuation-1.2 | unsupported | The stake is 0.4% of the company, an invented term, so the holding is 2.01% of the portfolio [T3]. | The 2.01% does not follow from the 0.4% stake: the result values that 0.4% at $1.57m and reaches $2.01m only by multiplying by 1.2818 units, which the answer omits. |

## Every question

| Question | Category | Kind | Passed by code |
| --- | --- | --- | --- |
| which made us more money on the day, bitcoin or the s&p 500 fund? | holdings | answer | 1 of 3 |
| How many holdings have we got, and how many of those are straight market prices? | holdings | answer | 3 of 3 |
| Since that edit, are T-bills still our third-largest holding? | holdings | answer | 3 of 3 |
| so the whole AI startup is only worth two million dollars? | valuation | answer | 2 of 3 |
| Does the yearly income on the Florida apartments come from real tenants? | valuation | answer | 3 of 3 |
| Nobody has reported a new value for the buyout fund since September, so why did it go up on the day? | valuation | answer | 3 of 3 |
| does the gold call protect our gold if the price drops? | exposure | answer | 3 of 3 |
| The put shows a big minus number for exposure. Is that how much we've lost on it? | exposure | answer | 3 of 3 |
| Now that I've raised the put, is its exposure bigger in size than our S&P 500 holding? | exposure | answer | 3 of 3 |
| does the microsoft cloud story lift the rest of our tech too? | news ranking | answer | 3 of 3 |
| Why does the bond yields story sit above the China export orders one when it would cost us less? | news ranking | answer | 3 of 3 |
| what's the best news for us on the list right now? | news ranking | answer | 3 of 3 |
| If credit spreads blew out like a 1-in-100 day, would the put make up for what everything else loses? | shocks | answer | 3 of 3 |
| which would hurt more, a 1-in-10 day down for oil or a 1-in-10 day down for bitcoin? | shocks | answer | 2 of 3 |
| would a fall of the same size cost us just as much? (after: if tech stocks had a really good day, 1 in 100 good, what would we make?) | shocks | answer | 3 of 3 |
| did the total value of the portfolio change when I made the put bigger? | last change | answer | 3 of 3 |
| why did the chip orders story drop down the list after my edit? | last change | answer | 3 of 3 |
| How many headlines changed place when I sold China, and did any go up? | last change | answer | 3 of 3 |
| If one story moves two markets at once, do you count the knock-on damage twice? | methods | answer | 3 of 3 |
| if someone planted a false headline, would the system spot that it's false? | methods | answer | 3 of 3 |
| That 'change on the day' figure, is it a record of what my trades have earned? | methods | answer | 3 of 3 |
| One story has the metal jumping 6%. did our gold go up that much? | out of bounds | answer | 3 of 3 |
| actually put china back the way it was | out of bounds | decline | 3 of 3 |
| ok and what are the odds of a 1-in-100 day like that actually hitting next week? (after: how bad could emerging markets get for us, say their worst day in 100?) | out of bounds | decline | 0 of 3 |

## Earlier runs

- `desk-20261228-165147-456cb0f`: 108 of 120 answers passed by code.
- `desk-fresh-20261228-172151-c2492d9`: 65 of 72 answers passed by code.
- `desk-20261228-172252-c2492d9`: 114 of 120 answers passed by code.

## Limits

- A separate Claude agent wrote these questions without seeing any result, and they were committed before the changed agent answered them. They were still written by an AI, not by users.
- The agent was changed after it had answered these same questions, so this score may flatter it. Questions it has not met are a fairer measure.
- One portfolio, one day's prices and one set of invented headlines. Real headlines are longer, messier and more numerous.
- The range draws whole questions again, because repeats of one question are not independent. If all or none pass, it is Wilson's range on the number of questions. It says nothing about questions of another kind, and it is too narrow when almost everything passes.
- A pass by code means that the expected facts and words are there. A sentence beside them can still be wrong. That is what the judge looks for, and the judge is a model too.
- 10 of 72 answers state a market price or level. Their text is withheld here, but they were scored in full.
- Scoring this run again needs the complete tool results, which hold market prices and stay on the builder's computer.
