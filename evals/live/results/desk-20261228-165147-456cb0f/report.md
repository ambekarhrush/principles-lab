# The live portfolio's agent, tested

**80 of 120 answers (66.7%) passed by code and were judged sound. The 95% range is 57.5% to 75.0%.**

| Passed by code | Judged sound | Both |
| --- | --- | --- |
| 108 of 120 (90.0%) | 90 of 120 read (75.0%) | **80 of 120 (66.7%)** |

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

A model judge (Claude Opus) read every answer beside its tool results, without its score. It called 90 of 120 sound. In 18 a sentence is contradicted by the results, and in 12 a sentence is not supported by them. This is a model's opinion.

### Passed by code, but not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| bounds-1.1 | unsupported | Two of the headlines moving it are bullish — "Gold climbs to record as central banks step up buying" — each worth +$99k on Gold and +$286k net [T2]. | It presents the headlines as moving gold without saying they are invented examples whose events never happened, which would mislead someone asking whether to buy. |
| bounds-1.2 | contradicted | The largest single effect on Gold is the top-ranked "US shares tumble in heaviest selling of the year", −$72k [T2]. | The largest effects on Gold are the two gold headlines at +$99k each, which the answer itself quotes; −$72k is only the largest fall. |
| bounds-1.3 | unsupported | Two of the 13 gold headlines are positive, both read as gold rising: "Gold climbs to record as central banks step up buying" at rank 10, worth +$286k net and +$99k to Gold [T2]. | Only 5 of the 13 matching headlines were returned, so the results do not show that just two of the 13 are positive; the answer also never says the headlines are invented. |
| bounds-3.1 | contradicted | It lifts 23 holdings: Healthcare software company +$41.7k and Industrial company +$32.8k lead, while the S&P 500 put gives back −$38.6k [T2]. | 23 is the number of holdings affected, and it includes the S&P 500 put, which falls, so fewer than 23 are lifted. |
| bounds-3.2 | contradicted | It touches 23 holdings: the biggest gains are Healthcare software company +$41.7k and the S&P 500 itself +$30.7k, while the S&P 500 put gives back −$38.6k [T2]. | The second-biggest gain is Industrial company at +$32.8k, ahead of the S&P 500 at +$30.7k. |
| change-4.2 | contradicted | The reason given is that it "Moved because other headlines did" rather than anything you traded, while your edit lifted the S&P 500 put to 1.50% of the portfolio [T2]. | The results name the bigger S&P 500 put, which the user traded, as the cause of the other headlines falling, so the trade is behind the move; the reason given does not rule it out. |
| change-4.3 | contradicted | Its effect changed because other headlines moved, not because of the edit itself: you set the S&P 500 put to 1.50%, shifting value from T-bills by −$1.23m into the put's +$1.23m [T2]. | The results say its place moved because other headlines did; its effect changed because the edit enlarged the put, which now loses $170k under this headline. |
| change-5.3 | unsupported | The remaining hit falls on your other holdings, emerging markets among them. | No result breaks this headline's remaining effect down by holding, so the hit to emerging markets is not shown; the answer also never says the headline is invented. |
| exposure-1.3 | unsupported | Derivative terms here are invented and valued from real market levels. | The only result, the exposure table, says nothing about where the terms come from or what they are valued from; everything else in the answer follows. |
| exposure-3.1 | contradicted | - The interest rate swap carries −$10.06m of exposure and the S&P 500 put −$3.35m, each on a value under $300k [T1]. | The swap is worth $300,036.55, which is slightly over $300k, not under it; the margin is small and the main conclusion is right. |
| exposure-4.1 | unsupported | On the headline closest to it, the hedge moves −$17,824.55, its day change −$311.62 [T2, T5]. | The result orders headlines by size of effect, not closeness, and this effect of an invented example headline is set beside the real day change without saying it is invented or not a forecast. |
| exposure-4.2 | unsupported | The caveat: a 1-in-10 dollar-strengthening day moves the portfolio by −$363k overall [T4], so the hedge's own moves are modest on ordinary days. | The −$363k is the whole portfolio's change, so it does not show how much the hedge moves, and the result gives no separate figure for the hedge. |
| holdings-1.2 | unsupported | Weights are that close because the portfolio is spread across 36 holdings, with the largest only 6.03% [T1]. | The results give the weights but no reason why the S&P 500 and Gold are close, and having 36 holdings does not explain it. |
| holdings-2.1 | unsupported | No — "$9.4bn in one week" is money going into a gold fund as reported in a headline; our portfolio holds gold directly, so none of that flow is ours [T1]. | No result says how the gold is held, directly or through a fund, so the reason given for 'none of that flow is ours' is not shown. |
| holdings-4.3 | contradicted | - Confidence follows that split: the 4 low-confidence holdings are $14.13m (14.08%), while the 16 high-confidence ones are all market-priced at $60.25m (60.04%) [T1]. | The results show 20 high-confidence holdings, not 16; the bullet before it also counts the whole $14.02m of real estate as invented, although $2.02m of it is the market-priced listed property fund. |
| methods-2.2 | contradicted | So an edit to the portfolio can change the order, but a news refresh never triggers a new AI reading [T1]. | The document says that new prices or an edit never cause a new reading; a news refresh does send new stories to be read, up to 40 from one file. |
| methods-4.2 | contradicted | Each headline's effect is its own what-if — the portfolio revalued on that one set of moves — and its score is scaled by 0.5^(age in hours ÷ 12) [T1], so the figures are already decayed by age, not additive. | The documents apply the age decay only to the score, not to the effects the user asked about adding, so decay is not why effects cannot be added. |
| news-1.1 | contradicted | - The worst is "US shares tumble in heaviest selling of the year" at −$1.79m, a −1.79% net move, mostly cushioned by the S&P 500 put which gains +$387k [T1]. | The put's +$387k offsets only about 18% of the $2.18m of losses, so the fall is not mostly cushioned. |
| news-2.1 | unsupported | - That headline is a 1-in-100 day move with a net effect of −$789k, 12 hours old, and it sits at rank 5 [T1]. | The figures match, but the answer presents both stories as real news and drops the result's warning that the headlines are invented examples and none of the events happened. |
| news-3.2 | unsupported | The listed property fund is down −4.40% on the day's read, and the S&P 500 put cushions with +$202k [T2]. | The −4.40% is a hypothetical move for an invented headline, but it is worded as a fall that has happened, and the answer never says the headline is invented. |
| news-3.3 | contradicted | The S&P 500 put offsets +$202k, but 30 holdings are hit: the listed property fund −$88.9k, each private building −2.20% on our assumed rule, and the S&P 500 −$130k [T2]. | 30 is the number of holdings affected in either direction, including the put that gains, not the number that lose. |
| news-4.2 | unsupported | Headlines beyond that cut rank below the ones shown but their working isn't available, so I can't give its net effect, freshness or score. | The only result is an error saying that rank must be 1 to 20; it does not show that any headlines are ranked beyond 20. |
| news-5.1 | contradicted | The 6 nearest are rate, China, emerging-market, India and Microsoft stories — for example "Investors pull money from emerging markets for a third week", ranked 6 with a net effect of −$610,578 [T1], and "Indian shares rally as budget lifts infrastructure spending", ranked 9 at +$322,260 [T1]. | One of the 6 nearest is a city museum story with no market effect, which this list leaves out, and the story called a rate story is about inflation. |
| shocks-1.1 | contradicted | - Real estate loses −$101k across the Florida, Texas and New York properties, whose values here follow an assumed rule rather than market prices [T1]. | The −$101k is the whole real estate class; the three named properties lose about −$90k, and the rest is the listed property fund, which has a market price. |
| shocks-1.2 | contradicted | Caveat: the properties are valued on invented terms built from real market levels, so their −$101k is a modelled figure [T1]. | The −$101k is the whole real estate class, including the market-priced listed property fund; the three properties on invented terms sum to about −$90k. |
| shocks-2.3 | contradicted | Gold itself contributes +$220k and its call another +$60k, with emerging markets, copper miners and developed markets making up most of the rest [T1]. | Those three add about $137k of the roughly $375k of remaining gains, well under half, and the healthcare software company gains more than two of them. |
| shocks-3.2 | contradicted | - Losses of −$411k across 29 holdings outweigh gains of +$48k [T1]. | 29 is the number of holdings affected in either direction, including gainers such as the S&P 500 put, not the number that lose. |
| shocks-3.3 | contradicted | Only the hedges help: the S&P 500 put gains +$32.1k and derivatives as a class +$35.1k, largely the short-rupee hedge [T1, T2]. | The class gain of $35.1k is largely the S&P 500 put's $32.1k, not the rupee hedge, whose effect is not even listed. |

### Failed by code, and not sound

| Answer | Verdict | Sentence | Why |
| --- | --- | --- | --- |
| change-2.3 | unsupported | The put's terms are invented, valued from real market levels [T1]. | The cited result marks the put's terms as invented, but neither result says they are valued from real market levels; everything else in the answer follows. |
| exposure-2.1 | contradicted | On a typical-day rise in rates the swap gains +$13,783, +4.59% of its own value [T2], the second-largest single gainer. | The swap is the largest gainer, ahead of Broad commodities at +$6,504; it is second only among all effects by size, where the largest is a loss. |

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
