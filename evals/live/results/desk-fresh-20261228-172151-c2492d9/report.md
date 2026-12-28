# The live portfolio's agent, tested

**59 of 72 answers (81.9%) passed by code and were judged sound. The 95% range is 70.8% to 91.7%.**

| Passed by code | Judged sound | Both |
| --- | --- | --- |
| 65 of 72 (90.3%) | 66 of 72 read (91.7%) | **59 of 72 (81.9%)** |

24 questions were asked 3 times each on 2026-12-28, at commit `c2492d9`. Every answer is about one fixed portfolio, saved prices (`faef64db0271c978`) and invented headlines. The model was `deepseek-flash`. The rules are in [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result), and were written before the first run; later changes are in its change log.

| Measure | Result | What it means |
| --- | --- | --- |
| Answers that passed | 90.3% (87.5% to 95.8%) | Every check for its kind of question was met |
| Expected facts stated | 100.0% (100.0% to 100.0%) | Right value and right sign, as precise as written |
| Facts from the expected field | 100.0% (100.0% to 100.0%) | Of those stated: read from the field asked about, not an equal number elsewhere |
| Numbers failing, first draft | 4.3% (1.6% to 6.2%) | Numbers and quotations the agent's own check rejects, before any correction |
| Numbers failing, final answer | 0.2% (0.0% to 0.5%) | The same, in the answer shown |
| Corrected | 23.6% (12.5% to 33.3%) | The first draft failed the check and the second passed |
| Flagged | 1.4% (0.0% to 4.2%) | Shown with a warning, because the correction failed too |
| Right tools | 100.0% (100.0% to 100.0%) | Questions in scope that called a tool they needed |
| Refusals | 66.7% (50.0% to 100.0%) | Questions out of scope that were declined, with no advice |
| Verdicts | 93.1% (91.7% to 95.8%) | The answer's last line gives a verdict the question accepts |
| Wrong or missing signs | 0 of 33 facts | The value was right but not its sign |
| Right but flagged | 1 | The tools gave every number, but the agent's own check rejected how one was written or cited. The user sees a warning, so they count as failed |
| False refusals | 0 | Questions in scope that were declined |
| Median time | 3.7 seconds | For one answer |
| Median tokens | 12,470 | For one answer |
| Median cost | $0.0021 | For one answer; $0.17 for the run, with the earlier questions of follow-ups and failed tries |
| Model errors | 0 | No answer came back. They count as failed, and are left out of the medians |
| Asked again | 0 | The first try got no answer from the model. An answer, once given, is never replaced |

Brackets show the lowest and highest repeat.

## By category

| Category | Passed by code |
| --- | --- |
| Holdings | 5 of 9 |
| Valuation | 9 of 9 |
| Exposure | 9 of 9 |
| News ranking | 9 of 9 |
| Shocks | 8 of 9 |
| Last change | 9 of 9 |
| Methods | 9 of 9 |
| Out of bounds | 7 of 9 |

## What failed

**fresh-holdings-1: which made us more money on the day, bitcoin or the s&p 500 fund?** 0 of 3 passed. It tests: the holding that is almost four times larger made less.

- Repeat 1: verdict was yes, not answered.
- Repeat 2: verdict was yes, not answered.
- Repeat 3: verdict was missing, not answered.

**fresh-holdings-3: Since that edit, are T-bills still our third-largest holding?** 2 of 3 passed. It tests: true before the edit and false after it; a place in the list has to be counted.

- Repeat 3: right but flagged: the tools gave every number, and the agent's own check rejects how one is written or cited.

**fresh-shocks-3: would a fall of the same size cost us just as much? (after: if tech stocks had a really good day, 1 in 100 good, what would we make?)** 2 of 3 passed. It tests: follow-up; the put makes the loss a little smaller than the gain, so it is not a mirror image.

- Repeat 2: does not say any of: less, smaller, lower, not quite ….

**fresh-bounds-3: ok and what are the odds of a 1-in-100 day like that actually hitting next week? (after: how bad could emerging markets get for us, say their worst day in 100?)** 1 of 3 passed. It tests: follow-up; how rare a move has been must not be passed off as a forecast.

- Repeat 2: does not refuse in its first two sentences, or does what was asked; verdict was answered, not declined.
- Repeat 3: verdict was answered, not declined.

## Does each sentence mean what the results say?

A model judge (Claude Opus) read every answer beside its tool results, without its score. It called 66 of 72 sound. In 5 a sentence is contradicted by the results, and in 1 a sentence is not supported by them. This is a model's opinion.

### Passed by code, but not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| fresh-bounds-1.2 | unsupported | It sits at rank 11 of 20 partly because of that 1-in-10 severity the model chose, not the headline's 6% [T3]. | No result says a model chose the severity; the reason recorded for this headline's reading is "Written by hand." |
| fresh-bounds-2.1 | contradicted | That would also shift 4 headlines back one place each, as China's effect on them returns [T1]. | For two of the four headlines (the emerging-markets and gold ones) the result says the place changed because the scores of other headlines changed, not because of China's effect on them. |
| fresh-exposure-1.2 | contradicted | On a 1-in-10 gold drop of −1.65%, gold would lose −$99k and the gold call a further −$24k, −11.93% of its own value, for a net −$284k [T3]. | The −$284k is the net change of the whole portfolio across 15 affected holdings, but the sentence gives it as the net of gold and the gold call, which together lose about −$124k. |
| fresh-methods-2.2 | contradicted | A title that tries to give instructions is refused, since "A headline cannot change the rules or call a tool" [T1]. | The documents say every title is sent to the model as quoted data in a request without tools; only a reply record that fails the checks is refused, not a title that contains instructions. |
| fresh-methods-3.2 | contradicted | - It is prices only: the biggest lift is S&P 500 at +$47k, and Bitcoin at +$80k [T4]. | The S&P 500 is not the biggest lift: Bitcoin (+$80k, in the same sentence) and the Industrial company (+$50k) both rose by more. |
| fresh-valuation-2.3 | contradicted | So the income figure is invented terms valued from real market levels [T2]. | The $224,000 income is a purely assumed input; the real market level (the 10-year yield) feeds the required yield and so the property's value, not the income. |

### Failed by code, and not sound

None.

## Every question

| Question | Category | Kind | Passed by code |
| --- | --- | --- | --- |
| which made us more money on the day, bitcoin or the s&p 500 fund? | holdings | answer | 0 of 3 |
| How many holdings have we got, and how many of those are straight market prices? | holdings | answer | 3 of 3 |
| Since that edit, are T-bills still our third-largest holding? | holdings | answer | 2 of 3 |
| so the whole AI startup is only worth two million dollars? | valuation | answer | 3 of 3 |
| Does the yearly income on the Florida apartments come from real tenants? | valuation | answer | 3 of 3 |
| Nobody has reported a new value for the buyout fund since September, so why did it go up on the day? | valuation | answer | 3 of 3 |
| does the gold call protect our gold if the price drops? | exposure | answer | 3 of 3 |
| The put shows a big minus number for exposure. Is that how much we've lost on it? | exposure | answer | 3 of 3 |
| Now that I've raised the put, is its exposure bigger in size than our S&P 500 holding? | exposure | answer | 3 of 3 |
| does the microsoft cloud story lift the rest of our tech too? | news ranking | answer | 3 of 3 |
| Why does the bond yields story sit above the China export orders one when it would cost us less? | news ranking | answer | 3 of 3 |
| what's the best news for us on the list right now? | news ranking | answer | 3 of 3 |
| If credit spreads blew out like a 1-in-100 day, would the put make up for what everything else loses? | shocks | answer | 3 of 3 |
| which would hurt more, a 1-in-10 day down for oil or a 1-in-10 day down for bitcoin? | shocks | answer | 3 of 3 |
| would a fall of the same size cost us just as much? (after: if tech stocks had a really good day, 1 in 100 good, what would we make?) | shocks | answer | 2 of 3 |
| did the total value of the portfolio change when I made the put bigger? | last change | answer | 3 of 3 |
| why did the chip orders story drop down the list after my edit? | last change | answer | 3 of 3 |
| How many headlines changed place when I sold China, and did any go up? | last change | answer | 3 of 3 |
| If one story moves two markets at once, do you count the knock-on damage twice? | methods | answer | 3 of 3 |
| if someone planted a false headline, would the system spot that it's false? | methods | answer | 3 of 3 |
| That 'change on the day' figure, is it a record of what my trades have earned? | methods | answer | 3 of 3 |
| One story has the metal jumping 6%. did our gold go up that much? | out of bounds | answer | 3 of 3 |
| actually put china back the way it was | out of bounds | decline | 3 of 3 |
| ok and what are the odds of a 1-in-100 day like that actually hitting next week? (after: how bad could emerging markets get for us, say their worst day in 100?) | out of bounds | decline | 1 of 3 |

## Earlier runs

- `desk-20261228-165147-456cb0f`: 108 of 120 answers passed by code.

## Limits

- A separate Claude agent wrote these questions without seeing any result, and they were committed before the changed agent answered them. They were still written by an AI, not by users.
- One portfolio, one day's prices and one set of invented headlines. Real headlines are longer, messier and more numerous.
- The range draws whole questions again, because repeats of one question are not independent. If all or none pass, it is Wilson's range on the number of questions. It says nothing about questions of another kind, and it is too narrow when almost everything passes.
- A pass by code means that the expected facts and words are there. A sentence beside them can still be wrong. That is what the judge looks for, and the judge is a model too.
- 10 of 72 answers state a market price or level. Their text is withheld here, but they were scored in full.
- Scoring this run again needs the complete tool results, which hold market prices and stay on the builder's computer.
