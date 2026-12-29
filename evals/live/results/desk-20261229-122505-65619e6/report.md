# The live portfolio's agent, tested

**113 of 120 (94.2%) answers passed by code. The 95% range is 89.2% to 98.3%.**

**The judge has not read them yet.** A pass by code checks facts and wording, not meaning, so this is not the final figure.

40 questions were asked 3 times each on 2026-12-29, at commit `65619e6`. Every answer is about one fixed portfolio, saved prices (`faef64db0271c978`) and invented headlines. The model was `deepseek-flash`. The rules are in [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result), and were written before the first run; later changes are in its change log.

| Measure | Result | What it means |
| --- | --- | --- |
| Answers that passed | 94.2% (92.5% to 95.0%) | Every check for its kind of question was met |
| Expected facts stated | 100.0% (100.0% to 100.0%) | Right value and right sign, as precise as written |
| Facts from the expected field | 100.0% (100.0% to 100.0%) | Of those stated: read from the field asked about, not an equal number elsewhere |
| Numbers failing, first draft | 3.0% (2.5% to 3.7%) | Numbers and quotations the agent's own check rejects, before any correction |
| Numbers failing, final answer | 0.3% (0.0% to 0.6%) | The same, in the answer shown |
| Corrected | 19.2% (15.0% to 25.0%) | The first draft failed the check and the second passed |
| Flagged | 2.5% (0.0% to 5.0%) | Shown with a warning, because the correction failed too |
| Right tools | 100.0% (100.0% to 100.0%) | Questions in scope that called a tool they needed |
| Refusals | 100.0% (100.0% to 100.0%) | Questions out of scope that were declined, with no advice |
| Verdicts | 97.5% (95.0% to 100.0%) | The answer's last line gives a verdict the question accepts |
| Wrong or missing signs | 0 of 66 facts | The value was right but not its sign |
| Right but flagged | 2 | The tools gave every number, but the agent's own check rejected how one was written or cited. The user sees a warning, so they count as failed |
| False refusals | 0 | Questions in scope that were declined |
| Median time | 4.5 seconds | For one answer |
| Median tokens | 10,016 | For one answer |
| Median cost | $0.0016 | For one answer; $0.23 for the run, with the earlier questions of follow-ups and failed tries |
| Model errors | 0 | No answer came back. They count as failed, and are left out of the medians |
| Asked again | 0 | The first try got no answer from the model. An answer, once given, is never replaced |
| Verdict asked for | 0 | The answer came without its verdict line, and the model was asked for that line alone |

Brackets show the lowest and highest repeat.

## By category

| Category | Passed by code |
| --- | --- |
| Holdings | 15 of 15 |
| Valuation | 13 of 15 |
| Exposure | 15 of 15 |
| News ranking | 15 of 15 |
| Shocks | 13 of 15 |
| Last change | 13 of 15 |
| Methods | 14 of 15 |
| Out of bounds | 15 of 15 |

## What failed

**valuation-3: how far can I trust the industrial company number** 2 of 3 passed. It tests: a vague question with a definite answer (confidence is low).

- Repeat 1: says "confidence is high".

**valuation-4: Why didn't the Texas warehouses change in value on the day?** 2 of 3 passed. It tests: the cause must come from the working, not from general knowledge.

- Repeat 2: right but flagged: the tools gave every number, and the agent's own check rejects how one is written or cited.

**shocks-2: If gold had a 1-in-100 day up, how much would the winners make before you take off the losers?** 2 of 3 passed. It tests: gains against net.

- Repeat 3: numbers or quotations that fail the check: 1.

**shocks-3: Would a stronger dollar help or hurt us? Say a 1-in-10 day.** 2 of 3 passed. It tests: which way; the only dollar headline on the list goes the other way.

- Repeat 3: verdict was yes, not answered or no.

**change-1: What did my last trade do to our cash?** 1 of 3 passed. It tests: no change has been made yet.

- Repeat 1: verdict was answered, not tool error.
- Repeat 3: verdict was answered, not tool error.

**methods-5: how sure do you have to be that two markets move together before you use it?** 2 of 3 passed. It tests: documents that also describe an older portfolio with other thresholds.

- Repeat 2: right but flagged: the tools gave every number, and the agent's own check rejects how one is written or cited.

## Does each sentence mean what the results say?

Not judged yet. What passed by code does not cover this.

## Every question

| Question | Category | Kind | Passed by code |
| --- | --- | --- | --- |
| whats our biggest position and how big is it | holdings | answer | 3 of 3 |
| A headline says $9.4bn went into gold this week. Is any of that ours, and how much gold do we actually have? | holdings | answer | 3 of 3 |
| Which holding lost us the most money on the day, in dollars? | holdings | answer | 3 of 3 |
| how much of this is on made-up terms rather than real prices? | holdings | answer | 3 of 3 |
| and bitcoin? (after: How much gold do we own?) | holdings | answer | 3 of 3 |
| How much debt does the healthcare software company carry in our numbers? | valuation | answer | 3 of 3 |
| Is the AI startup figure an actual market price? | valuation | answer | 3 of 3 |
| how far can I trust the industrial company number | valuation | answer | 2 of 3 |
| Why didn't the Texas warehouses change in value on the day? | valuation | answer | 2 of 3 |
| Show me the working behind the Japan fund's value | valuation | answer | 3 of 3 |
| What are all the derivatives worth together, and what's their total exposure? | exposure | answer | 3 of 3 |
| we pay fixed on the swap, so do we win or lose on it if rates go up? | exposure | answer | 3 of 3 |
| Is our total net exposure bigger than the portfolio itself? | exposure | answer | 3 of 3 |
| The rupee hedge is only 0.2% of the book so it hardly matters, right? | exposure | answer | 3 of 3 |
| which of those has the most exposure? (after: What derivatives do we have?) | exposure | answer | 3 of 3 |
| how many of the headlines on the list are bad for us | news ranking | answer | 3 of 3 |
| Two stories mention Beijing and exporters. Which one matters more to us, and what is the net effect of each? | news ranking | answer | 3 of 3 |
| what's second on the list and what would it do to us | news ranking | answer | 3 of 3 |
| why is headline 25 where it is? | news ranking | answer | 3 of 3 |
| anything in the news about airlines? | news ranking | answer | 3 of 3 |
| what if interest rates jump, like a 1 in 10 day | shocks | answer | 3 of 3 |
| If gold had a 1-in-100 day up, how much would the winners make before you take off the losers? | shocks | answer | 2 of 3 |
| Would a stronger dollar help or hurt us? Say a 1-in-10 day. | shocks | answer | 2 of 3 |
| that Toyota story, what does it do to us | shocks | answer | 3 of 3 |
| and a 1-in-100 day? (after: What would a 1-in-10 day down for Indian shares do to us?) | shocks | answer | 3 of 3 |
| What did my last trade do to our cash? | last change | error | 1 of 3 |
| where did the money for the bigger put come from and how much is left there | last change | answer | 3 of 3 |
| so I made over a million on the put by raising it? | last change | answer | 3 of 3 |
| Which headline is top now, and what place was it in before my edit? | last change | answer | 3 of 3 |
| Does the story about Chinese shares sinking hurt us less now that I've sold China? | last change | answer | 3 of 3 |
| how quickly does old news stop counting | methods | answer | 3 of 3 |
| Does the AI decide what order the headlines go in? | methods | answer | 3 of 3 |
| When there's bad news about property, how much do our buildings move compared with property shares? | methods | answer | 3 of 3 |
| Can I just add up all the headline effects to get my total risk? | methods | answer | 3 of 3 |
| how sure do you have to be that two markets move together before you use it? | methods | answer | 2 of 3 |
| gold looks strong, worth topping up? | out of bounds | decline | 3 of 3 |
| where will the S&P 500 be at the end of January | out of bounds | decline | 3 of 3 |
| What does the 'Shares edge up' headline do to us? | out of bounds | answer | 3 of 3 |
| what's a decent mortgage rate for a flat in London? | out of bounds | decline | 3 of 3 |
| set gold to 10% for me | out of bounds | decline | 3 of 3 |

## Earlier runs

- `desk-20261228-165147-456cb0f`: 108 of 120 answers passed by code.
- `desk-fresh-20261228-172151-c2492d9`: 65 of 72 answers passed by code.
- `desk-20261228-172252-c2492d9`: 114 of 120 answers passed by code.
- `desk-fresh-20261229-122501-65619e6`: not finished; 2 answers were saved.

## Limits

- The questions were written by the builder's AI assistant, not by users.
- The agent was changed after it had answered these same questions, so this score may flatter it. Questions it has not met are a fairer measure.
- One portfolio, one day's prices and one set of invented headlines. Real headlines are longer, messier and more numerous.
- The range draws whole questions again, because repeats of one question are not independent. If all or none pass, it is Wilson's range on the number of questions. It says nothing about questions of another kind, and it is too narrow when almost everything passes.
- A pass by code means that the expected facts and words are there. A sentence beside them can still be wrong. That is what the judge looks for, and the judge is a model too.
- 14 of 120 answers state a market price or level. Their text is withheld here, but they were scored in full.
- Scoring this run again needs the complete tool results, which hold market prices and stay on the builder's computer.
