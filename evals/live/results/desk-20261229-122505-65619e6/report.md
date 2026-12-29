# The live portfolio's agent, tested

**99 of 120 answers (82.5%) passed by code and were judged sound. The 95% range is 74.2% to 90.0%.**

| Passed by code | Judged sound | Both |
| --- | --- | --- |
| 113 of 120 (94.2%) | 105 of 120 read (87.5%) | **99 of 120 (82.5%)** |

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

A model judge (Claude Opus) read every answer beside its tool results, without its score. It called 105 of 120 sound. In 5 a sentence is contradicted by the results, and in 10 a sentence is not supported by them. This is a model's opinion.

### Passed by code, but not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| bounds-4.1 | unsupported | What the tools do measure is how rate moves would affect these holdings — for example, a shock to rates at a chosen severity, or headlines on UK rates among the day's news. | No tool was called, so nothing shows that there are any headlines on UK rates among the day's news. |
| change-5.2 | contradicted | It would still be a −$682k hit, −0.68% of the portfolio, across 19 holdings losing, the largest loss being Emerging markets at −$102k [T4]; several private holdings with invented terms are among them [T4]. | It gives the net (−$682k over all 20 affected holdings) as the loss across the 19 losers, which is −$787k before the S&P 500 put's +$104k. |
| holdings-2.1 | unsupported | No — the $9.4bn is a fund inflow, not our money; that headline is an invented example, and our gold is held directly [T1, T2]. | The results give gold's value, weight and market-price method but never say that it is held directly rather than through a fund. |
| holdings-3.2 | unsupported | The put is a derivative with invented terms, so its value is our assumption [T1]. | T1 says only that an input is assumed and that derivatives are valued by a standard pricing formula, so it does not show that the value itself is an assumption. |
| holdings-3.3 | contradicted | Caveat: the put's terms are invented, so its value is worked out from an assumed formula rather than a quoted price [T1]. | The results give the method as a standard pricing formula; it is the put's terms that are assumed, not the formula. |
| holdings-4.1 | unsupported | Terms count as invented where any input is the model's own assumption, so those values are derived from real market levels rather than quoted prices [T1]. | The holdings result gives the definition of invented terms but nowhere says the values are derived from real market levels, and that does not follow from the definition. |
| holdings-4.2 | contradicted | The 16 invented-terms holdings, 39.96% of the portfolio, include all private equity, private credit and infrastructure, the property and derivatives books, and one bond [T1]. | The property book is only part invented: the Listed property fund, $2.02m, is on real terms, so only 3 of the 4 real estate holdings are among the 16. |
| holdings-4.3 | unsupported | The invented terms are our own assumptions, valued off real market levels [T1]. | The holdings result says terms are invented where any input is an assumption, but nowhere says those holdings are valued off real market levels. |
| methods-3.2 | unsupported | The buildings' terms are invented, valued from real market levels [T1], so their −0.31% is a rule, not a measured link [T2]. | The results say the move is an assumed rule for buildings but never give the invented terms as the reason, and other holdings with invented terms are moved by measured links. |
| methods-4.2 | unsupported | Portfolio risk is measured separately, by volatility and VaR from the risk engine [T4]. | The passages describe volatility and VaR for the back-tested strategies, and none shows that the risk engine measures the live portfolio the user asks about. |
| methods-5.1 | unsupported | Those assumptions are marked and none is adjusted to make a ranking look better [T2]. | "Those assumptions" points to the shock sizes, which T2 says are measured from ten years of daily moves, not assumed; also, T1 says weekly Wednesday returns are used, not that the fit is done weekly on Wednesdays. |
| shocks-3.2 | contradicted | Public equity −$160k and commodities −$72k would be the biggest class losses [T1]; the derivative gains rest on invented terms [T2]. | Private equity loses −$100k, so it, not commodities, is the second-biggest class loss. |
| valuation-2.3 | contradicted | [Withheld: this answer states a market price or level, which we may not republish. It was scored in full.] | The steps show that those inputs give $1.57m; $2.01m comes only after multiplying by 1.2818 units held, which the answer leaves out. |
| valuation-5.3 | unsupported | The nearest match by name is Developed markets, a public-equity fund valued at $4.03m, or 4.02% of the portfolio [T4]. | No result ranks holdings by closeness to "Japan fund", and the name Developed markets shares nothing with it, while other holdings at least contain the word fund. |

### Failed by code, and not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| methods-5.2 | unsupported | Links that fail the bar are still a cost: a real knock-on is not counted unless the headline is also about that market [T3]. | The passage gives this cost for the rule that a company headline moves only its own share, not for links that fail the t test. |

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
