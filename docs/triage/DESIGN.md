# Live portfolio dashboard: design

Status: **steps D0 to D6 are built** (the portfolio, its valuations, the dashboard with live editing, the ranking, real headlines read by a model, the agent that answers questions about the screen, and the evaluation of both models); of D7, the offline fallback and the two-page redesign are built. The redesign ([step 20](../build-journal/20-two-pages.md)) replaced the layout described here. Published 2026-12-29. Every number here is an input we chose, a worked example or a target. Results are in the build journal.

## 1. The idea

One dashboard, one portfolio, three jobs:

- **Centre:** the portfolio. 36 holdings in one table, each with a value and a clear account of where that value comes from.
- **Right:** news, ranked by its estimated effect on this portfolio.
- **Left:** the Principles Lab agent, answering questions about the same portfolio with a source for every number.

Change a holding and all three follow. The table revalues, the news re-ranks, and the agent answers about the portfolio now on screen. A **mechanism panel** shows every step behind both, as it happens. That panel is the point of the project: the re-ranking is the result, the mechanics are what we are showing.

**The sentence to remember:** the AI reads each headline once; ordinary maths ranks it against whatever portfolio is on screen.

## 2. The portfolio

A $100m model portfolio, so 1% is always $1m. It is invented for this project and does not represent any real investor. Every holding is a row in the same table; asset class is only a column to sort and filter by.

| Asset class | Weight | Holdings (weight %) |
| --- | --- | --- |
| Public equity | 24 | S&P 500 (6), developed markets (4), emerging markets (4), India (3), China (2), Microsoft (2), JPMorgan (1.5), US energy (1.5) |
| Bonds | 20 | 7–10y Treasuries (4), 20y+ Treasuries (4), inflation-linked (5), corporate (2), emerging-market USD (2), Indian government (3) |
| Real estate | 14 | New York office (4), Texas warehouses (4), Florida apartments (4), listed property fund (2) |
| Private equity | 14 | Healthcare software company (4), industrial company (4), AI startup (2), buyout fund (4) |
| Commodities | 10 | Gold (6), broad commodities (3), copper miners (1) |
| Private credit | 6 | Senior company loan (4), property loan (2) |
| Cash | 5 | T-bills (5) |
| Infrastructure | 4 | Solar farm (2), toll road (2) |
| Crypto | 2 | Bitcoin (1.5), Ether (0.5) |
| Derivatives | 1 | S&P 500 put (0.3), gold call (0.2), interest rate swap (0.3), rupee hedge (0.2) |

That is 36 holdings and 100%.

- Listed holdings use real prices. Private holdings and derivative contracts use invented terms. Each row shows which it is.
- A derivative's card shows its exposure beside its market value, because a small value can carry a large exposure.
- About 10 more holdings are modelled in advance, so one can be added live. Free-text tickers are not supported: an unmodelled holding has no tested risk profile.

## 3. Valuation

Seven methods cover every holding. We estimate values; we do not claim appraisals.

| Method | Holdings | Inputs shown |
| --- | --- | --- |
| Market price | Listed shares and funds, crypto, T-bills | price, units, date |
| Discounted cash flows | Indian bond, private loans, solar farm, toll road | cash flows, discount rate |
| Property income ÷ required yield | Office, warehouses, apartments | income, required yield |
| Profit × comparable multiple | Healthcare software, industrial company | profit, multiple, discount for being hard to sell |
| Last funding round, adjusted | AI startup | round value, date, market move since |
| Last reported fund value, adjusted | Buyout fund | reported value, date, market move since |
| Standard pricing formulas | Put, call, swap, rupee hedge | underlying, strike or fixed rate, expiry, volatility, rates |

Clicking a row opens its **valuation card**: value, method, inputs, the calculation step by step, what would move it most, and a confidence level. Confidence follows the method: high for a market price, medium for a formula or cash-flow model, low for a private-company estimate.

## 4. From headline to ranking

**Step 1, AI, once per headline.** The model fills in a fixed record: which drivers the headline moves (at most two), the direction, a severity from 0 to 3, the exact words that support this, and a one-sentence reason. The model never sees the portfolio, so the record stays valid when the portfolio changes.

Drivers: interest rates, inflation, credit, equities, emerging markets, oil and commodities, gold, the dollar, India, China, property, technology, crypto, or a single named company.

**Step 2, maths, on every change.** Driver, direction and severity select a shock from a table built from ten years of daily moves (`INPUTS.md`, section 6). Each holding is repriced under that shock:
- private holdings, bonds and derivatives through their own valuation model;
- listed holdings through their measured weekly sensitivity to the driver; a link that is not statistically reliable is set to zero.

> Score = size of the estimated change in portfolio value × freshness

**Worked example.** A severity-3 rates headline adds 0.16 points to the 10-year yield, a 1-in-100 day. The office's required yield rises by half of that, from 6.5% to 6.58%, so $0.26m of income is worth $3.95m, not $4.00m: about 0.05% of the portfolio. Adding the same calculation for every other holding gives the headline's score.

**Hedges.** The ranking uses the net effect, so adding a put lowers the score of bad equity news. The total before offsets is shown beside it, so a large risk that happens to be hedged is never hidden.

**What the score is not:** a forecast. It asks what a move of that size has typically meant for these holdings. Every input is labelled real, measured or assumed.

## 5. The screen

```
┌ Value · Mix · Exposure · Risk · As-of time ────────────────────────────────────┐
├─ ASK THE PORTFOLIO ─┬─ PORTFOLIO ─────────────────────┬─ RANKED NEWS ──────────┤
│ Questions           │ 36 rows: value, weight, method, │ 1 ▲3 −0.62%  headline   │
│ Cited answers       │ exposure, confidence, risk      │ 2 ▼1 −0.40%  headline   │
│ Verified / flagged  │ Edit weight · add · remove      │ 3 new +0.21% headline   │
│                     │ Click a row → valuation card    │ Click → why this rank   │
├─────────────────────┴─────────────────────────────────┴────────────────────────┤
│ MECHANISM   [this run]  [prompt & context]  [checks]  [evaluation]              │
│ ✓ step   ✓ step   ● running   real times, tokens, cost; click any step to open  │
└────────────────────────────────────────────────────────────────────────────────┘
```

(The percentages in the sketch are placeholders.)

- The centre is widest. The side panels collapse.
- Dense, dark, keyboard-friendly and professional, without copying any vendor's branding.
- Cash absorbs weight changes, so the total stays at 100%. An edit that would make cash negative is refused with a reason.
- **Re-rank** shows how far each headline moved and which holding caused it. **Reset** returns to the starting portfolio.
- Selecting a headline highlights the affected rows. Selecting a row filters the news to it.

## 6. The mechanism panel

Both sides of the project write to one run record. The panel streams that record while the work happens, and any step opens to show its actual input and output. Nothing is animated or simulated (P17).

| Refreshing the news | Changing the portfolio | Asking a question |
| --- | --- | --- |
| Files fetched from GDELT | Weights changed, cash adjusted | Question and portfolio version |
| Duplicates merged | Holdings repriced, by method | Prompt and tools sent to the model |
| Relevance scores; what was dropped and why | Saved AI readings reused: **0 AI calls** | Each tool call: arguments, result, time |
| AI reading: prompt, record, tokens, cost | Shock and effect on each holding | Passages retrieved, with their scores |
| Checks: quote, driver, direction, severity | Old rank → new rank, and the holding responsible | First draft, then each number checked |
| Records corrected or flagged | Nothing more: a note on what changed is a question, asked on the left | Correction if needed; verified or flagged; cost |

**Re-ranking itself makes no AI call, and the panel says so.** It is the design's main claim: reading is AI, ranking is maths. Afterwards the user can ask the agent what changed. That is a real AI call with visible tools and checks, and it runs only when asked, so an edit stays at 0 AI calls.

**Evaluation, shown at two levels:**
- **Per answer, live:** every number in the answer, the tool field it matched, and pass or fail.
- **Per system:** a button runs a small fixed set of test questions live, labelled as a sample. The full stored results, with date and failures, sit beside it.

The panel shows what was sent, called, returned and checked. It does not present the model's private reasoning text as an explanation of its answer.

## 7. The agent

It keeps the Principles Lab design: read-only tools, a citation for each number, a check in code and one retry. New tools: `get_holdings`, `get_valuation`, `get_exposure`, `get_ranked_news`, `explain_rank`, `shock_portfolio`, `search_news` and `get_last_change`, alongside the existing `search_docs`. The existing registry also serves them over MCP, so an outside client such as Claude Desktop can connect to the same portfolio.

- Each question carries the current portfolio. Each answer is stamped with it, and marked out of date if the portfolio then changes.
- The agent reports each step as it happens; today it returns only when finished.
- The checker gains a sign check. Today it compares sizes only, so it would accept a gain reported as a loss.
- **The published 101/105 result belongs to the 12-fund portfolio.** This agent gets its own test set and its own score.

## 8. AI engineering used, and left out

| Used | For |
| --- | --- |
| Embeddings, run locally | Merging duplicate stories; dropping irrelevant ones before paying for AI |
| Structured output | Turning a headline into a record that code can use |
| Retrieval by keyword and meaning | Finding headlines and method notes that answer a question |
| Checks in code | Quotes must appear in the headline; drivers, directions and severity must be valid |
| Tool-calling agent | Questions about the portfolio |
| Caching | Each headline is read once, however often the portfolio changes |
| Evaluation | Measuring reading and answering against fixed test sets |

| Left out | Why |
| --- | --- |
| AI choosing the ranking | It could not be reproduced or explained line by line |
| Multiple agents | One reading step and one agent are enough |
| Fine-tuning | No evidence yet that prompting falls short |
| Vector database | The headlines in use fit in memory |

Headlines are untrusted input: data, never instructions.

## 9. News source

GDELT's 15-minute files: free, no key, with hundreds to over a thousand headlines in each. Samples, terms and the reason for not using its search API are in `INPUTS.md`, section 1. Article text is never collected.

A background job keeps headlines current. **Refresh** fetches the newest file live. If the source is down, the dashboard uses the last saved set and shows its date.

## 10. Evaluation

**Reading headlines.** About 200 headlines, half for development and half held out. A written severity rulebook is applied by a separate Claude labelling agent that never sees DeepSeek's answers. Labels are frozen before scoring and described as "AI-labelled under published rules".

- Severity ≥2: recall first, then precision
- Driver and direction accuracy
- Important headlines lost by the free filter
- Agreement across three repeat runs
- Cost and time per 1,000 headlines
- A keyword-only baseline, which the AI must beat to justify its cost

**Ranking and valuation.** These are maths, so they are tested rather than scored: hand-worked examples for each method, and rules that must always hold. For example, a headline that affects only one holding scores zero once that holding is removed.

**The agent.** A new golden set for this portfolio, three repeats, failures published.

## 11. Principles to add before code

P13 to P17, written out in `INPUTS.md`, section 7: every value shows its working; AI reads and maths ranks; shocks are measured or labelled; news is data; the mechanism on screen is the mechanism that ran.

## 12. Build steps

Each step follows the project workflow: tests first, `make check`, principles review, journal, commit, then Hrush's review.

| Step | Delivers | You can see |
| --- | --- | --- |
| D0 | Principles, holdings and their terms, shock table | The inputs, for your approval |
| D1 | Valuation engine, seven methods | Every holding valued, with its working |
| D2 | Dashboard centre: table, cards, live editing, and the mechanism panel | The portfolio on screen, with its first real steps |
| D3 | Shocks and ranking, using a small set of invented headlines, labelled as such | Edit a holding, watch news re-rank |
| D4 | Live headlines, filtering, AI reading, checks | Real news on the right |
| D5 | Agent connected to the live portfolio | Questions on the left |
| D6 | Evaluation of reading and answering | Published results, including failures |
| D7 | Speed, polish, offline fallback, rehearsal | The finished demo |

The demo runs locally, which keeps the API key private. A public version with saved headlines can follow; the current site and `main` stay untouched until then.

## 13. The demo

1. **The portfolio.** 36 holdings, one table. Open the office and show how its value is built.
2. **The news.** Refresh live and watch the panel. Open the top story: quoted words → driver → shock → holdings affected → score.
3. **The change.** Sell emerging markets, buy commodities, re-rank. Open the panel: no AI call to rank, every holding's effect visible, then ask the agent what changed.
4. **The hedge.** Raise the S&P 500 put to 1.50%: "US shares tumble" falls from number 1 to 13 (tested on the invented headlines, Step D3).
5. **The agent.** Type any question. Watch the tools, retrieval, draft and number checks, then the cited answer.
6. **The evidence.** Run the small live test, then show the full results and one failure.

Steps 1–3 fit a two-minute slot; all six fit five minutes.
