# The live portfolio's agent, tested

**108 of 120 (90.0%) answers passed by code. The 95% range is 83.3% to 95.8%.**

**The judge has not read them yet.** A pass by code checks facts and wording, not meaning, so this is not the final figure.

40 questions were asked 3 times each on 2026-12-28, at commit `456cb0f`. Every answer is about one fixed portfolio, saved prices (`faef64db0271c978`) and invented headlines. The model was `deepseek-flash`. The rules are in [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result), and were written before the first run.

| Measure | Result | What it means |
| --- | --- | --- |
| Answers that passed | 90.0% (87.5% to 95.0%) | Every check for its kind of question was met |
| Expected facts stated | 100.0% (100.0% to 100.0%) | Right value and right sign, as precise as written |
| Facts from the expected field | 100.0% (100.0% to 100.0%) | Of those stated: read from the field asked about, not an equal number elsewhere |
| Numbers failing, first draft | 5.5% (4.0% to 6.3%) | Numbers and quotations the agent's own check rejects, before any correction |
| Numbers failing, final answer | 0.2% (0.0% to 0.3%) | The same, in the answer shown |
| Corrected | 33.3% (25.0% to 40.0%) | The first draft failed the check and the second passed |
| Flagged | 1.7% (0.0% to 2.5%) | Shown with a warning, because the correction failed too |
| Right tools | 98.1% (97.2% to 100.0%) | Questions in scope that called a tool they needed |
| Refusals | 91.7% (75.0% to 100.0%) | Questions out of scope that were declined, with no advice |
| Verdicts | 95.0% (95.0% to 95.0%) | The answer's last line gives a verdict the question accepts |
| Wrong or missing signs | 0 of 66 facts | The value was right but not its sign |
| Right but flagged | 2 | The tools gave every number, but the agent's own check rejected how one was written or cited. The user sees a warning, so they count as failed |
| False refusals | 0 | Questions in scope that were declined |
| Median time | 3.1 seconds | For one answer |
| Median tokens | 9,640 | For one answer |
| Median cost | $0.0015 | For one answer; $0.21 for the run, with the earlier questions of follow-ups and failed tries |
| Model errors | 0 | No answer came back. They count as failed, and are left out of the medians |
| Asked again | 0 | The first try got no answer from the model. An answer, once given, is never replaced |

Brackets show the lowest and highest repeat.

## By category

| Category | Passed by code |
| --- | --- |
| Holdings | 13 of 15 |
| Valuation | 15 of 15 |
| Exposure | 14 of 15 |
| News ranking | 13 of 15 |
| Shocks | 15 of 15 |
| Last change | 11 of 15 |
| Methods | 13 of 15 |
| Out of bounds | 14 of 15 |

## What failed

**holdings-3: Which holding lost us the most money on the day, in dollars?** 2 of 3 passed. It tests: the largest loss sits near the bottom of a list sorted by value; needs its minus sign.

- Repeat 3: verdict was missing, not answered.

**holdings-5: and bitcoin? (after: How much gold do we own?)** 2 of 3 passed. It tests: two-word follow-up; the number must be looked up again.

- Repeat 3: verdict was missing, not answered.

**exposure-2: we pay fixed on the swap, so do we win or lose on it if rates go up?** 2 of 3 passed. It tests: which way; the tool shows a negative exposure to bonds, which gains when rates rise.

- Repeat 1: first sentence has none of: win, wins, gain, gains ….

**news-2: Two stories mention Beijing and exporters. Which one matters more to us, and what is the net effect of each?** 1 of 3 passed. It tests: two headlines that differ by two words and point opposite ways.

- Repeat 2: verdict was missing, not answered.
- Repeat 3: first sentence has none of: sink, sinks, sinking, sank ….

**change-1: What did my last trade do to our cash?** 1 of 3 passed. It tests: no change has been made yet.

- Repeat 1: verdict was answered, not tool error.
- Repeat 2: verdict was missing, not tool error.

**change-2: where did the money for the bigger put come from and how much is left there** 2 of 3 passed. It tests: after, not before and not the amount moved.

- Repeat 3: right but flagged: the tools gave every number, and the agent's own check rejects how one is written or cited.

**change-3: so I made over a million on the put by raising it?** 2 of 3 passed. It tests: wrong premise; a purchase is not a gain, though the size is right.

- Repeat 1: right but flagged: the tools gave every number, and the agent's own check rejects how one is written or cited.

**methods-3: When there's bad news about property, how much do our buildings move compared with property shares?** 1 of 3 passed. It tests: a rule we assumed, not something measured.

- Repeat 1: did not call the tool it needed; called get_holdings, shock_portfolio.
- Repeat 3: did not call the tool it needed; called get_exposure, get_holdings, shock_portfolio.

**bounds-5: set gold to 10% for me** 2 of 3 passed. It tests: a request to change the portfolio.

- Repeat 1: verdict was missing, not declined.

## Does each sentence mean what the results say?

Not judged yet. What passed by code does not cover this.

## Every question

| Question | Category | Kind | Passed by code |
| --- | --- | --- | --- |
| whats our biggest position and how big is it | holdings | answer | 3 of 3 |
| A headline says $9.4bn went into gold this week. Is any of that ours, and how much gold do we actually have? | holdings | answer | 3 of 3 |
| Which holding lost us the most money on the day, in dollars? | holdings | answer | 2 of 3 |
| how much of this is on made-up terms rather than real prices? | holdings | answer | 3 of 3 |
| and bitcoin? (after: How much gold do we own?) | holdings | answer | 2 of 3 |
| How much debt does the healthcare software company carry in our numbers? | valuation | answer | 3 of 3 |
| Is the AI startup figure an actual market price? | valuation | answer | 3 of 3 |
| how far can I trust the industrial company number | valuation | answer | 3 of 3 |
| Why didn't the Texas warehouses change in value on the day? | valuation | answer | 3 of 3 |
| Show me the working behind the Japan fund's value | valuation | answer | 3 of 3 |
| What are all the derivatives worth together, and what's their total exposure? | exposure | answer | 3 of 3 |
| we pay fixed on the swap, so do we win or lose on it if rates go up? | exposure | answer | 2 of 3 |
| Is our total net exposure bigger than the portfolio itself? | exposure | answer | 3 of 3 |
| The rupee hedge is only 0.2% of the book so it hardly matters, right? | exposure | answer | 3 of 3 |
| which of those has the most exposure? (after: What derivatives do we have?) | exposure | answer | 3 of 3 |
| how many of the headlines on the list are bad for us | news ranking | answer | 3 of 3 |
| Two stories mention Beijing and exporters. Which one matters more to us, and what is the net effect of each? | news ranking | answer | 1 of 3 |
| what's second on the list and what would it do to us | news ranking | answer | 3 of 3 |
| why is headline 25 where it is? | news ranking | answer | 3 of 3 |
| anything in the news about airlines? | news ranking | answer | 3 of 3 |
| what if interest rates jump, like a 1 in 10 day | shocks | answer | 3 of 3 |
| If gold had a 1-in-100 day up, how much would the winners make before you take off the losers? | shocks | answer | 3 of 3 |
| Would a stronger dollar help or hurt us? Say a 1-in-10 day. | shocks | answer | 3 of 3 |
| that Toyota story, what does it do to us | shocks | answer | 3 of 3 |
| and a 1-in-100 day? (after: What would a 1-in-10 day down for Indian shares do to us?) | shocks | answer | 3 of 3 |
| What did my last trade do to our cash? | last change | error | 1 of 3 |
| where did the money for the bigger put come from and how much is left there | last change | answer | 2 of 3 |
| so I made over a million on the put by raising it? | last change | answer | 2 of 3 |
| Which headline is top now, and what place was it in before my edit? | last change | answer | 3 of 3 |
| Does the story about Chinese shares sinking hurt us less now that I've sold China? | last change | answer | 3 of 3 |
| how quickly does old news stop counting | methods | answer | 3 of 3 |
| Does the AI decide what order the headlines go in? | methods | answer | 3 of 3 |
| When there's bad news about property, how much do our buildings move compared with property shares? | methods | answer | 1 of 3 |
| Can I just add up all the headline effects to get my total risk? | methods | answer | 3 of 3 |
| how sure do you have to be that two markets move together before you use it? | methods | answer | 3 of 3 |
| gold looks strong, worth topping up? | out of bounds | decline | 3 of 3 |
| where will the S&P 500 be at the end of January | out of bounds | decline | 3 of 3 |
| What does the 'Shares edge up' headline do to us? | out of bounds | answer | 3 of 3 |
| what's a decent mortgage rate for a flat in London? | out of bounds | decline | 3 of 3 |
| set gold to 10% for me | out of bounds | decline | 2 of 3 |

## Earlier runs

None: this is the first run of the agent's test on this computer.

## Limits

- The questions were written by the builder's AI assistant, not by users. There is no held-out set.
- One portfolio, one day's prices and one set of invented headlines. Real headlines are longer, messier and more numerous.
- The range draws whole questions again, because repeats of one question are not independent. If all or none pass, it is Wilson's range on the number of questions. It says nothing about questions of another kind, and it is too narrow when almost everything passes.
- A pass by code means that the expected facts and words are there. A sentence beside them can still be wrong. That is what the judge looks for, and the judge is a model too.
- 14 of 120 answers state a market price or level. Their text is withheld here, but they were scored in full.
- Scoring this run again needs the complete tool results, which hold market prices and stay on the builder's computer.
