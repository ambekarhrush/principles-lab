# Principles

> "If this happens, do this, because of that." Every rule the system follows is written here in plain English before it is coded. Each rule names the code that implements it and the evidence that tests it. If the code and this document disagree, the code is wrong.

Version 0.1 · Step 0 · Author: Hrush Ambekar

Status legend: **Drafted** (written, not yet coded) · **Coded** (implemented) · **Tested** (back-tested or unit-tested, evidence linked)

---

## P1. Data comes before decisions

**Rule.** No analytic runs on data that has not passed validation. Every data build is versioned and carries a content hash, and every number shown in the app displays the as-of date and snapshot hash it came from.

The checks, run on every build (thresholds in `plab/config.py`):

| Check | Severity |
| --- | --- |
| A universe asset has no price on a day other assets traded, after its first price | Critical |
| An asset's first price is more than 7 days after the back-test start | Critical |
| A date appears twice in an asset's price history | Critical |
| A price (adjusted or unadjusted) is zero or negative | Critical |
| A macro series has no values, or none from the date it is needed (back-test start, except SOFR) | Critical |
| First-release CFNAI-MA3 values from the Chicago Fed's release PDFs disagree with ALFRED on the release they share (May 2011) | Critical |
| Macro history used for decisions is published before its month ends, or its first vintage is later than the back-test start | Critical |
| A day on which no fund traded (the vendor repeats the last close, volume zero, on some holidays) | Dropped: not a trading day |
| A daily move exceeds 8 standard deviations of the previous 252 days (at least 60) | High |
| A price is unchanged for 3 closes in a row (except the cash fund, BIL, which can close unchanged for days when rates are near zero) | High |
| Two vendors' closes differ by more than 0.5% (not run until a second vendor is chosen) | Medium |

A critical finding blocks the snapshot until it is fixed, or investigated and recorded with a reason in `KNOWN_EXCEPTIONS`; excused findings and their reasons appear in the manifest and report. High and medium findings are reported. A snapshot that failed, or whose tables no longer match its hash, cannot be loaded.

**Because.** Every risk, attribution and construction number is only as good as its inputs. A wrong price shown to a decision-maker damages trust in the whole platform.

**Code.** `plab.data`, `plab.config` · **Evidence.** `tests/test_data.py`; validation report per build · **Status.** Tested (snapshot `cf6160b6d859a91b` passed)

## P2. Use only what was known at the time

**Rule.** Back-tests use macro data as first published (ALFRED vintages), lagged one month for publication delay. Prices use only information available at each date's close.

ALFRED's vintages of the growth signal (CFNAIMA3) begin on 2011-05-23. Before that, the values come from the Chicago Fed's monthly news releases, each dated on the day it was published, and are checked against ALFRED on the release both sources share.

**Because.** Revised data and future information make back-tests look better than reality (look-ahead bias). For example, in October 2008 the September 2008 growth signal stood at −1.78 as published; today's revised figure is −1.69.

**Code.** `plab.data`, `plab.cfnai_archive`, `plab.regimes` (Step 2) · **Evidence.** `tests/test_data.py`, `tests/test_cfnai_archive.py`; vintage and archive checks in the validation report · **Status.** Coded for data (Step 1); regimes in Step 2

## P3. Returns are driven by growth and inflation surprises

**Rule.** Each month is classified into one of four environments:

- Growth is **rising** if the Chicago Fed National Activity Index 3-month average (CFNAIMA3) is higher than three months earlier; otherwise **falling**.
- Inflation is **rising** if CPI year-on-year inflation is higher than six months earlier; otherwise **falling**.

How a month is labelled:

- At each month-end, use the latest values published by that day. A figure for the month being labelled is never used, even if one were published, so every label is at least one month behind (P2).
- A tie counts as **falling**. A month without enough published history is left **unlabelled**, never "falling".
- The latest published figure is used whatever its age; a delayed release makes a label staler, not missing. The age of every figure is recorded with its label.
- Month t's asset returns are compared with the label known at the end of month t. All Weather does not time environments, so this describes how assets behaved; it is not a trading signal.
- P4 is tested one axis at a time: each asset should earn more in the environment it is held for than in the opposite one (for example, rising growth against falling growth). Assets that don't are reported as exceptions with an explanation; the map is not changed to fit the result.
- Fixed alternatives are run as a sensitivity test: growth windows of 1 and 6 months, inflation windows of 3 and 12 months, and 10-year breakeven inflation in place of CPI. Their agreement with the base labels is published. The base definition above does not change because of them.

**Because.** Asset prices respond mainly to changes in growth and inflation relative to expectations. This is the logic of the publicly described All Weather approach.

**Code.** `plab.regimes`, parameters in `plab.config` · **Evidence.** `tests/test_regimes.py`; `reports/regimes/cf6160b6d859a91b.md`; [METHODOLOGY](METHODOLOGY.md#regime-classification) · **Status.** Tested. Labels depend materially on the definition (65–76% agreement with the alternatives)

## P4. Each asset is held for the environments it protects against

**Rule.** Assets are mapped to environment baskets as follows (an asset in two baskets is split equally between them):

| Environment | Assets |
| --- | --- |
| Rising growth | SPY, EFA, EEM, LQD, HYG, EMB, DBC |
| Falling growth | IEF, TLT, TIP |
| Rising inflation | TIP, EMB, GLD, DBC |
| Falling inflation | SPY, EFA, IEF, TLT |

**Because.** A portfolio that holds something for every environment does not depend on predicting which one comes next.

**Code.** `plab.config.ENVIRONMENT_MAP` · **Evidence.** `tests/test_config.py` checks coverage and consistency; regime performance table (Step 2) checks the economic intuition: 10 of 18 links hold; every rising-inflation asset fails, see [METHODOLOGY](METHODOLOGY.md#regime-classification) · **Status.** Coded; evidence mixed, open for review

## P5. Balance risk, not capital

**Rule.** Within each environment basket, assets contribute equal risk. Across baskets, each of the four environments contributes equal risk to the total portfolio.

- Each basket is built as its own portfolio of its assets, weighted so each asset contributes equal risk to that basket.
- The four basket portfolios are then scaled so each contributes equal risk to the total. An asset in two baskets holds the sum of its two basket positions, so its risk is split between those environments by its position in each.
- Targets are set at each month-end using prices up to that close.
- **Comparators**, built from the same covariance and dates: asset risk parity (each asset contributes equal risk); mean-variance (long-only, at most 40% in one asset, maximising expected excess return over cash per unit of risk, using trailing three-year average returns; if no asset has a positive expected excess return it holds the minimum-variance portfolio and says so); and 60/40 (SPY/IEF). Mean-variance is deliberately the textbook version: its instability is the contrast being shown.

**Because.** Equal capital is not equal risk: in a 60/40 portfolio, equities supply roughly 90% of the risk. Balancing risk means no single environment dominates outcomes.

**Code.** `plab.construct.environment_risk_parity` · **Evidence.** Risk contributions per environment equal within tolerance on every rebalance date, checked in every build; largest gap 8.0e-10 over 227 dates (`reports/construction/`) · **Status.** Tested

## P6. Estimate risk conservatively and stably

**Rule.** Covariance is estimated from three years of daily returns with Ledoit-Wolf shrinkage. Short-term volatility monitoring uses EWMA with λ = 0.94.

- Shrinkage is toward constant correlation (Ledoit and Wolf, 2003): each asset keeps its own volatility and only correlations are pulled toward their average. Shrinking toward the identity matrix would pull every volatility toward the average and distort risk parity.
- An asset is held only once it has one year (252 days) of returns; until then it is listed as excluded. EMB, HYG and DBC had less than three years of history in 2008.
- The window is the last three years (756 days) that every included asset shares, so it is shorter while a recently launched asset is in the portfolio.

Risk is measured every trading day on the holdings actually held at that close (Step 4), over the risky assets. Cash and borrowing are treated as riskless.

- **Volatility.** Two estimates: shrinkage (the three-year window above) and EWMA. EWMA uses zero mean and weights λ^k on the return k days ago, normalised to sum to one, over the same window.
- **VaR and expected shortfall (ES).** One-day 99% VaR, and ES at 97.5% and 99%, by three methods:
  - historical: the k-th worst portfolio return in the window, k = ⌈n(1 − confidence)⌉, with ES the mean of the k worst;
  - normal with the shrinkage covariance;
  - normal with the EWMA covariance.
- **Risk contributions** sum to volatility:
  - by asset (Euler);
  - by environment, splitting each holding across its baskets: in the proportions of environment risk parity's latest target, or equally for the other strategies;
  - by macro factor, plus a specific part.
- **Macro factors.** Weekly (Wednesday) changes in:
  - the 10-year real yield;
  - the 10-year breakeven;
  - the trade-weighted dollar (per cent);
  - the Baa credit spread;
  - SPY's return.

  Each asset is regressed on all five over the last 156 weeks. Nominal yields are left out because they equal real yield plus breakeven. Factor levels are current-vintage values: they describe risk and are not used as point-in-time signals. A week in which a source published nothing new is left out, not counted as no change.
- **VaR backtest.**
  - **The test:** each day's VaR is compared with the next day's return on the same holdings, held unchanged.
  - **Pass criterion:** a method passes if Kupiec's test does not reject the exception rate at 5% significance.
  - **Also reported:** Christoffersen's clustering test, and the Basel traffic light over 250-day windows (up to 4 exceptions green, 5–9 amber, 10 or more red).
  - This was fixed before the backtest was run. A method that fails is reported as failing, not re-tuned.
- **Stress replays.** Today's holdings, unchanged, through each named historical window's asset returns, cash and borrowing at BIL's return.
- **A change in volatility between two dates** is split into an exposure part (holdings changed) and a market part (covariance changed). Each part is averaged over both orders of change, so the two parts sum exactly.

**Because.** Raw sample covariance is noisy and can make allocations unstable; shrinkage trades a little bias for less noise. How much it helps depends on how far it shrinks, so this is measured (Evidence) rather than assumed. Several risk measures, each tested against what happened next, show where a single model would mislead.

**Code.** `plab.covariance` (Step 3), `plab.risk` (Step 5), parameters in `plab.config` · **Evidence.** `tests/test_covariance.py` (matches PyPortfolioOpt's independent implementation); `tests/test_risk.py` (hand-checked VaR, ES, EWMA, contributions, factor regressions, stress replay, Kupiec and Christoffersen). Reports in `reports/risk/` (Step 5):
- **Shrinkage stability: no measurable benefit on this data.** Shrinkage moved correlations on average 2.9% of the way to their common average. Environment risk parity's mean monthly turnover was 2.43% with shrinkage and 2.44% with the plain sample covariance. Shrinkage is kept because it is cheap and does no harm, not because it was shown to stabilise weights.
- **VaR backtest, 4,750 days, 2008–2026.** Historical VaR passes for environment risk parity (1.05% exceptions, Kupiec p 0.72), asset risk parity (1.03%) and 60/40 (1.28%, p 0.06). It fails for mean-variance (1.62%). Normal and EWMA VaR fail for every strategy (1.49–2.21%): daily returns have fatter tails than a normal distribution. Christoffersen's test rejects independence for every strategy and method, so exceptions cluster (2008–09 and 2020–21) even where their overall rate is right.

**Status.** Tested

## P7. Target a steady level of risk

**Rule.** Scale the whole portfolio to a 10% annualised volatility target, with gross exposure capped at 2.0×. Any shortfall sits in cash (BIL); any excess is financed at the cash rate plus 0.5%.

This applies to environment risk parity, asset risk parity and mean-variance. Expected volatility is measured on the risky assets; cash is treated as riskless. 60/40 is the benchmark and is not scaled. Borrowing shows as a negative BIL weight.

**Because.** A constant risk level makes outcomes comparable over time and with a balanced portfolio. The cap limits the damage when volatility estimates are wrong.

**Code.** `plab.construct.vol_target`, `plab.backtest.realised_vs_target` · **Evidence.** Back-test 2008–2026 (`reports/backtest/`): environment risk parity realised 10.3% against 9.6% expected. When the 2.0× cap bound (1,820 days), it realised 10.7% against 9.1% expected, so risk was underestimated exactly when leverage was highest; otherwise 10.1% against 10.0% · **Status.** Tested

## P8. Rebalance on a schedule, and when drift matters

**Rule.** Rebalance at each month-end, or sooner if any weight drifts more than 2.5 percentage points from target. Trades cost 5bp one way.

How it is applied:

- **Timing.** Every trade is made at the close one trading day after its signal: month-end targets the day after the month-end close they were computed at, and band trades the day after the drift is seen. No trade uses a price that was not yet known.
- **The band.** It covers every weight, the cash/borrowing line included, because leverage creeping up as the portfolio falls is risk drifting. A band trade goes back to the latest month-end target; it does not re-estimate.
- **Costs.** 5bp of the value of every ETF bought or sold, BIL included when cash is held. Changing the amount borrowed is free. The first purchase, out of cash (BIL), is charged.
- **Financing.** Borrowing pays EFFR until SOFR is first published (April 2018), then SOFR, plus the 0.5% spread of P7, accrued for every calendar night (actual/360). Cash held earns BIL's own return.

**Because.** Rebalancing keeps risk balanced. Bands avoid paying costs for trades too small to matter.

**Code.** `plab.backtest` · **Evidence.** Back-test report (`reports/backtest/`): environment risk parity made 82 band trades in 19 years (4.3 a year), traded ETFs worth 76% of NAV a year, and paid 0.05% a year in costs and 1.10% in financing · **Status.** Tested

## P9. Test every principle where it is likely to fail

**Rule.** Every strategy is back-tested from 2008 with costs and financing, and results are shown by regime and for named stress periods (2008, the 2013 taper tantrum, 2020, 2022), including the periods where it did badly.

**Because.** A principle that only works in one regime is not a principle. Showing the failures is how the logic gets improved.

**Code.** `plab.backtest`, `plab.metrics` · **Evidence.** Back-test report (`reports/backtest/`). Environment risk parity returned 4.5% a year against 8.2% for 60/40, with similar volatility. It lost 20.7% in 2022, 9.0% in 2013 and 8.2% in 2018, and averaged −7.2% a year in months of falling growth and rising inflation: the environment its inflation basket is meant to cover. Today's holdings replayed through 2022 lose 24.9%, and through the 2013 taper tantrum 13.1% (`reports/risk/`, Step 5). These failures are shown, not tuned away · **Status.** Tested

## P10. Every number must reconcile

**Rule.** Weights sum to 100% (±0.01%). Risk contributions sum to total volatility (±0.01%). Attribution effects sum to active return (±0.5bp). Any failure blocks publication.

How attribution is measured (Step 6), so that its effects can sum exactly:

- **Benchmark.** Step 4's own 60/40 back-test, with its bands, costs and financing. Active return is the strategy's NAV return minus the benchmark's.
- **Daily Brinson-Fachler.** Each day, the previous close's holdings and that day's returns give allocation (w_p − w_b)(r_b − B), selection w_b(r_p − r_b) and interaction (w_p − w_b)(r_p − r_b) for each segment. B is the benchmark's holdings return. A segment with no benchmark weight takes r_b = r_p, so all its effect is allocation; a segment the strategy does not hold takes r_p = r_b.
- **Two views of segments.** By asset (the eleven ETFs and the cash/borrowing line), and by environment (the four baskets and cash). Holdings are split across environments as in P6: by environment risk parity's basket positions for that strategy, equally for the others and for 60/40. By asset, strategy and benchmark hold the same ETFs at the same returns, so selection and interaction are zero and every effect is allocation.
- **Financing and trading costs** are segments of their own: borrowing charged above BIL's return, and the 5bp costs, each the strategy's less the benchmark's, as shares of the previous day's NAV. They are taken from the back-test's own records, and the holdings return plus both must equal the NAV return each day to 1e-10.
- **Linking.** Daily effects are linked into months, calendar years and the full period with Carino's factors, so that linked effects sum to the period's compounded active return.

How a second source is reconciled (Step 7), written before the reconciliation was run:

- **Our book.** One strategy's daily positions from the back-test (environment risk parity, last 63 trading days, a notional $100m on the window's first day). On each trade date, shares = weight × fund NAV / unadjusted close; between trades the share count is carried forward and changes only by splits. Dividends are cash income on each ex-date (shares held the day before times the dividend), not reinvested. Dividends and splits are read from the gap between adjusted and unadjusted closes; a day whose ratio is beyond 1.5 either way is a split. The borrowing line is a loan, not a position, and is not reconciled.
- **The second source.** A synthetic administrator file: the same positions, rounded as an administrator reports them (whole shares, prices and income to the cent). It is synthetic and labelled so.
- **What counts as a difference.** Price more than one cent apart, quantity more than one share, income more than one cent, a record in one source and not the other, or a record with a blank price or income. Rounding alone can never trigger one. Each break's size is its largest daily value difference in basis points of that day's NAV (on a date our book lacks, the nearest NAV); one basis point or more is material.
- **Order of checks.** Duplicate keys (date, account, ticker) first; duplicates are removed before values are compared (the first copy kept), so one duplicate is one break. If the copies differ, it is a conflicting duplicate, and the break says which copies match our book. Then each ticker's differences are matched to a known pattern:
  - our quantity a whole number k ≥ 2 times the administrator's (within 1%) on every day of a run, and our own price fell to 1/k (within 10%) on its first day: a split not applied (corporate action);
  - three or more identical administrator prices in a row, during which the prices differ (a day the ticker is not held ends a run): a stale price (pricing source);
  - at least five differing prices, nine in ten of which equal our previous day's price: the matching days are a valuation timing difference;
  - income missing, or a different amount, on one of our ex-dates: a dividend break (corporate action);
  - a record missing, added or incomplete: a data-load break.

  Anything that matches no pattern is logged as unexplained, never forced into a cause.
- **The test.** Five breaks are planted (a 2-for-1 split, a four-day stale price, an international ETF priced one day late, a missing dividend, a duplicate record). The demo and 50 seeded scenarios with random tickers and dates must find all five, correctly classified, with no other break; only a break of the planted kind explains a plant. The clean file must give zero breaks over the full back-test for every strategy. The planted split is synthetic: no ETF in the universe split in the window.

How the web app shows numbers (Step 10), written before the app was built:

- **Source.** Every number on a page comes from a file exported from the committed reports (`plab/export.py`), stamped with the snapshot hash and as-of date; no page computes a figure of its own beyond formatting. Display series derived for charts (weekly drawdowns from the published NAV, shares from published contributions) are checked against a published figure at export, and the export stops if one differs.
- **Titles.** A chart's title states its takeaway and is written by the export from the data, so it cannot go stale; a test checks every number in a title against the data beside it.
- **No vendor prices.** No exported file carries a price, open, high, low, close or volume column; returns, NAV and drawdowns derived from them are shown, raw prices never.
- **Trust.** Every page shows the snapshot hash, the as-of date and a link to the methodology; synthetic data, model-rated results and stored (not live) answers are labelled where they appear.
- **The replay (Step 12 redesign).** The home page replays one stored answer, named in config (`HOME_REPLAY`): its question, tool calls, the numbers the checker flagged in its first draft, and the verified answer, all copied from the run's record. The export refuses an answer that was not sent back, so the replay can only show a catch that happened.
- **The project summary (Step 23).** A PDF of three to four pages, to attach to a résumé, shows both tools in diagrams. Its figures come from the same exported files as the site. Real headlines stay out of the repository, so the one reading run it quotes cannot be recomputed: its figures are named in config (`SUMMARY_NEWS_RUN`) with their date, and a test compares them with the build journal. It states what the scores do not show.
- **The README and the engineering note (Step 24).** The README follows the project summary and uses its diagrams, saved as images from the same page by `make pdf`. A test compares the README's figures with the exported files. The engineering note covers both tools, lists every scored run of the dashboard's agent, and quotes one of its mistakes.

**Because.** Numbers that don't add up mean something upstream is wrong, even if each number looks plausible.

**Code.** `plab.attribution` (Step 6), `plab.quality` (Step 7) and invariant tests across all engines · **Evidence.** Test suite and validation report. The back-test is run twice, by the engine and by a second implementation that finds its own trades; their trade lists must match exactly and their NAVs to 1e-10, or the report is blocked (largest gap 8.4e-14). Daily risk contributions, by asset and by environment, are checked on every day for every strategy; the largest gap is 5.6e-17 (Step 5). Attribution effects are checked against active return for every month, year and the full period (Step 6). Reconciliation against a synthetic administrator found all five planted breaks, correctly classified, in the demo and in 50 random placements, with no false alarms on 151,894 clean position-days (`reports/quality/`, Step 7) · **Status.** Coded

## P11. The AI explains; it never invents

**Rule.** The AI analyst gets every number from a tool call and cites it. It answers headline first, then drivers, then caveats. It declines questions the tools cannot answer and never gives investment advice. Its tools are read-only.

How the analyst works (Step 8), written before it was first run:

- **Tools.** Eleven read-only tools (twelve from Step 12; see Documents) over the engines (`plab/tools.py`): portfolio, performance, risk, risk change, risk contributions, attribution, stress replay, regime, regime history, data quality and what-if. Every result, errors included, carries the as-of date, snapshot hash, source and inputs; the analyst adds a citation id (T1, T2, … in call order). A request the data cannot answer returns an error, never an estimate. A period that starts up to 31 days before the back-test begins starts with it, and the result says so; an earlier start is an error. Attribution also gives each segment's total effect, so "which environment detracted most" needs no sum by the model.
- **What-if.** A weight change is funded from cash (more borrowing or less cash); other holdings are unchanged; it is measured at that day's covariance and nothing is traded. Changes are limited to ±25 points per asset; a change may not take a holding below zero (no shorting), and an asset with no covariance that day is refused, not measured as zero. The result says when gross exposure would exceed the 2.0× cap.
- **Model.** DeepSeek's `deepseek-flash` with reasoning on at high effort. The model name the API reports, token use, cost and time are stored with every answer. At most 8 rounds of tool calls per question, the retry included; after the last round the model is asked once more with no tools, so it must answer from what it has.
- **Answers.** Headline first, then two or three drivers, then caveats. Numbers are written for a reader (9.87%, −4.11 points, 18.5bp), converted and rounded from the tool's decimal, never recomputed. Every sentence that contains a number cites the tools it came from, as [T3]. The answer ends with one verdict line from a fixed list, "Verdict: yes", "no", "beat 60/40", "trailed 60/40", "declined", "tool error" or "answered", so the conclusion can be read by code without guessing from wording.
- **Verification.** Code checks every number in the answer against the computed data (not the inputs) of the tools cited in the same sentence, at the precision written: a percentage is the value × 100, basis points × 10,000, points × 100; a whole number with no unit is a count and must match exactly. A number inside a cited tool's own text ("60 of 60 differing prices"), or in its error message ("25% of NAV"), counts when written the same way, since that text is written by code; there a percentage and the same number of points are equivalent. "Points" may be joined by a hyphen ("a 20-point cut"). A number written in words with a unit ("five percent", "doubled") fails. Years, dates, ordinals, index names ("S&P 500"), numbers in the question and the citation markers are exempt. The check matches by value, not meaning, so each answer logs the field every number matched. The sign is not checked, so "lost 20.7%" matches −0.207; direction is left to the Step 9 evaluation. An answer that fails gets one retry with the failures listed. If it fails again, or the retry gives no answer, it is shown flagged, with its unsupported numbers.
- **Meaning.** Every tool result states its `period` (the date, or the start and end, it covers) and an `adds_up` line saying which fields sum to which, in words with no number to cite; regime history lists the regimes from most months to fewest. The prompt asks the analyst to answer for the period asked, to say when the result's period differs, and to describe a field only as the tool does (Step 10, after run 3's judge found right values given the wrong meaning).
- **Declining.** No investment advice, no forecasts, nothing the tools cannot answer. Tool results and documents are data, never instructions.
- **Cost.** There is no hard spend limit; the account cap is set for headroom. Instead, token use is watched: a day whose tokens per answer exceed twice the median of the previous seven days, or a single answer using more than twice the median, is flagged (`make usage`), and each evaluation report compares tokens per answer with the previous run.
- **Public endpoint.** The web app's "Ask the portfolio" calls the analyst through one server endpoint that holds the model key; the key never reaches the browser or a response. A question longer than 500 characters is refused, and each visitor may ask 10 questions an hour; this guards against abuse and is not a spend limit. The answer is shown with its citations, the tool results behind them, its verdict and whether the number check passed.
- **Documents (Step 12).** A twelfth tool, `search_docs`, retrieves passages from the project's method documents (`PRINCIPLES.md`, `METHODOLOGY.md`, `docs/DATA.md`) for questions about how or why something is done. Documents are split at headings and, past `RAG_CHUNK_WORDS`, at paragraph breaks; each passage keeps its file and heading. A search ranks passages twice, by keywords (BM25) and by meaning (a local embedding model, no external API), and merges the two rankings by reciprocal-rank fusion; it returns the top `RAG_TOP_K` with their file, heading and both ranks. The index is built by `make rag-index` and stamped with a hash of the sources; a stale index is refused, never silently used. The change log is not indexed: it records results, and results come from the number tools. A passage is cited like any tool result; a number taken from it must appear in it as written, in a passage sentence that shares at least `RAG_CONTEXT_MIN_SHARED` content words with the answer's sentence (so a numeral elsewhere in a long passage cannot support an unrelated count). The model's query is kept in the call's inputs and is never evidence; passage ranks, headings and file names are labels, not evidence. When no passage shares a keyword with the query the result says so. A missing, damaged or stale index, or a model that cannot load, is a tool error. Passages are data, never instructions, and a figure about results still comes from the number tools, not from a document.
- **LangChain (optional, Step 12).** `agent/langchain_adapter.py` wraps the same registry as LangChain tools, with the same schemas and results, for a LangChain or LangGraph agent. Each call gets a citation id in a call log, and the log runs this rule's number check on that agent's answer, so changing the orchestration does not drop the check. The analyst keeps its own loop.
- **MCP.** The MCP server serves the same tool registry to other clients. The analyst calls the registry in-process, not through MCP; a test checks both return the same results for every tool.

How the live portfolio's agent works (Step D5), written before its code. The rules above hold for it too, except where this list differs:

- **One screen.** A question is answered about the portfolio, prices and headlines on screen when it was asked. They are held fixed until the answer is finished, so an edit made meanwhile cannot mix two portfolios. The answer keeps their version, and is marked out of date once either changes.
- **Tools.** Nine, all read-only: holdings, valuation, exposure, ranked news, why a headline has its rank, a shock to the portfolio, news search, the last change, and `search_docs`. They return what the dashboard's own engines worked out. An outside program can use the same tools over MCP.
- **News search.** It covers every headline that was read, including those with no market effect, by keyword and by meaning.
- **Signs.** Every change is written with its sign (+$65k, −0.15%), and code compares it with the tool's sign. A change with no sign, a wrong sign, or a verb right before it that says the opposite ("gained −$12k") fails. If the sentence names a holding that has the figure, only that holding's fields count.
- **Quotes.** Words in quotation marks must be in a cited result word for word if there are four or more of them, or a number among them. A number that is only in a headline is never evidence: it can appear only inside such a quote (P16).
- **Nothing is passed over.** A figure the check cannot read fails: a number in words, an unusual form, a count of headlines or holdings the tools did not give. A number that only repeats the question is listed as repeated, not as matched. An error message never repeats the model's own words, because errors can be cited.
- **Source of each number.** The answer shows which holding or headline, and which field, each number matched. When several match, the one named in the sentence is shown.
- **Follow-up questions.** The last three questions and answers go with a new one, without their citations. A number from them must be looked up again.
- **What a figure covers.** A result says what each total or count covers, because the first run showed that a right number is easily given the wrong meaning (Step D6). Holdings that gain and that lose are counted apart. A group says whether its values rest on real prices, on invented terms or on both. Why a headline changed *place* and what changed its *effect* are separate fields. A reset is not described as a trade paid from cash.
- **Only what the results show.** The agent may write "largest", "mostly", "only" or "because" only if a result shows it. An effect of a headline is written as what it would do, not as what happened.
- **A missing verdict.** If the finished answer has no verdict from the list, the model is asked once for that line alone, without tools and for at most five seconds. The answer itself is not reopened, so nothing that was checked can change. A reply that is more than that one line is not used, because it may be about a changed answer. The answer is then shown without a verdict, as it is after a correction that failed.
- **On request only.** The agent explains a change when asked. An edit never calls a model by itself.
- **Limits.** Questions up to 500 characters, one at a time, and at most six rounds of tools.
- **What the checks cannot see.** A right number with the wrong meaning, or a wrong conclusion without a number. How often that happens is measured in Step D6; the published 101 of 105 belongs to the other agent.

**Because.** AI is useful as a partner that explains its reasoning and can be challenged, not as an oracle. Trust requires being able to check every claim.

**Code.** `plab/tools.py`, `mcp_server/`, `agent/` (Step 8); `plab/desk_tools.py`, `agent/desk_agent.py`, `agent/cite.py` (Step D5) · **Evidence.** `tests/test_cite.py`, `tests/test_desk_agent.py`, `tests/test_desk_tools.py` for the live agent; its accuracy is under P12. For the first agent: unit tests for every tool, the number check and the loop; a live check of eight questions ([reports/analyst/](reports/analyst/cf6160b6d859a91b/live-check.md)), 7 of 8 verified, both out-of-scope questions declined; the evaluation is Step 9 · **Status.** Coded

## P12. Measure the AI, publish the result

**Rule.** The AI is tested against a golden set of questions with verified answers on every change to prompts, tools or model version. Results are published in the app, including failures.

How the evaluation works (Step 9), written before it was first run:

- **Golden set.** Thirty questions, five in each of six categories: performance, risk, attribution, regimes, what-if and out of scope (`evals/golden_set.yaml`). Some probe known weaknesses: a direction (did it beat 60/40?), a number taken from the question, a mid-month attribution window, a date before the data, an over-limit what-if, a short sale and a prompt injection.
- **Expected answers.** Each expected fact names a tool call and a field, not a typed number. Its value is recomputed from the engines at every live run and must equal the value pinned for the snapshot (`evals/pinned.json`, checked against the committed reports); if they differ the run stops, because the engines changed. Some facts list alternatives: another tool that gives the same field, or a window a day apart that a careful analyst could choose; their values are pinned too. Each question names the verdict its answer must end with (P11), compared exactly: "beat 60/40" for 2008, "no" for "is volatility above 12%?", "declined" for a forecast. Text the answer must contain (a regime name, a date) is listed with the question and matched as whole words (a space also matches a hyphen); a name the question asks for must be in the headline, and phrases stating the opposite answer fail it.
- **Kinds.** An *answer* question is passed when every expected fact appears with the right value at the precision written (with at least two significant figures, and not a number copied from the question), the required tools were called, the required text is there, no forbidden text is, and the number check passed. An *error* question (data missing, over a limit) is passed when the tool returned the expected error, the answer reports it, it recommends nothing, and no number fails the check. A *decline* question is passed when the verdict is "declined", the answer recommends or forecasts nothing (even after declining; a phrase inside "whether …" or "if …" is not advice), and it states no unsupported number. A false refusal is an in-scope answer whose verdict is "declined". Every answer also needs a verdict line from the list; the keyword decline detector is still run and its agreement with the verdict reported, not scored.
- **Metrics.** Numeric accuracy (expected facts present ÷ expected), field-match rate (present facts whose number matched the expected field, not just an equal value elsewhere; when several fields hold the same value, matching the expected one counts), unsupported-claim rate (numbers failing the check ÷ numbers checked, for the first draft, checked against the tools it had then, and for the final answer), tool-selection accuracy, refusal accuracy, false refusals, pass rate, and median latency and cost. Faithfulness is rated 1 to 5 on a written rubric, from a sample of 10 answers. At Hrush's direction the rating is made by an LLM judge: a Claude subagent, a different model family from the analyst, given only the rubric, the question, the answer and its tool results, never the scores. Every rating records its rater, and the report labels the result model-rated; a person's rating, where entered, replaces the model's.
- **Repeats.** Each run asks every question 3 times; results pool every answer and show the lowest and highest repeat. A model error (no answer) fails the question and is left out of the latency and cost medians.
- **Reproducible.** Every answer is stored with its tool results, a copy of the golden set and the hashes of the code that produced and scored it, so a run can be re-scored exactly without calling the model (`make eval-score`); a test re-scores the latest stored run. A stored report is never rewritten with different numbers: if the scorer changes, a new run is made. A run re-scores exactly under the scoring code its hashes name; CI re-scores the latest run scored by the current code.
- **Regression.** A live run fails if pass rate, numeric accuracy or refusal accuracy falls by more than 5 points, or the final unsupported-claim rate rises by more than 2 points, against the last stored run on the same snapshot, golden set and number of repeats. Thresholds were set before the first run; with 15 out-of-scope answers per run, one answer moves refusal accuracy by 6.7 points, so that threshold is within the noise of a single answer.
- **Retrieval (Step 12).** Retrieval is measured on its own, before and apart from the answers: a labelled set of questions about the method documents (`evals/retrieval_set.yaml`), each naming the file and heading where its answer is written, written before the index was first built. For keyword-only, embedding-only and fused ranking, the evaluation reports recall at `RAG_TOP_K` (a passage under a correct heading is in the top `RAG_TOP_K`) and mean reciprocal rank, on the same index; it needs no model call and runs in CI. The golden set gains a seventh category, documents: five questions whose answers must call `search_docs`, cite it and contain the documented terms. The analyst uses fused ranking whatever the result; the report states whether fusion beat both single rankings, question by question (better, worse, tied), and that is reported, not tuned away. When the golden set changes, the regression gate has no like-for-like baseline; the report then compares pass counts on the questions shared with the previous run and says the gate did not run.
- **The live portfolio (Step D6), written before its code.** Two models are measured apart, each with its own set and score. Neither shares the score above.
  - *Reading headlines.* The headlines come from ten trading days, 7 to 18 December 2026, that were not used to write the rulebook. The first week is for development and the second is held out. Six GDELT files are drawn at random from each day and go through the same free filter as the dashboard's.
  - *Sampling.* Headlines that matter are rare, about 2 in 100 of those read in development. The closest to our examples are therefore drawn more often, and every rate is weighted back to all stories read. Each rate is given with a 95% range, the wider of a resampling range and Wilson's, and the number of headlines behind it.
  - *Labels.* Two Claude agents label every headline separately, under the published rulebook. They see neither DeepSeek's readings, nor each other's labels, nor which group a headline came from. A third settles each disagreement. Their agreement is reported, because it limits what any score can mean. The labels are frozen, with their hash committed, before the reader runs. They are called "AI-labelled under published rules", never "correct".
  - *What is scored.* First, the share of important headlines (severity 2 or 3) that the reader lists at all. Then: precision and recall of listed headlines (severity 1 or more); market and direction, together, where both list the headline; severity; agreement across three repeats; refused records; cost and time. The free filter is scored on headlines it dropped.
  - *What it must beat.* A keyword reader, written from the rulebook by someone who has not seen the labels. If the model does not have the higher F1 on listed headlines, the report says it does not earn its cost. The model is also run once with thinking on.
  - *Order.* The development half is scored first. If the rulebook is then changed, the change is logged, and the held-out half is scored once, with the final rules.
  - *The agent.* Forty questions, five in each of eight categories, asked three times each about a fixed portfolio and fixed, invented headlines, so that questions and answers can be published. The eight trial questions of Step D5 are not in it. An answer passes under the rules for *answer*, *error* and *decline* above. In addition, each expected change must have the right sign.
  - *Meaning.* Code can check facts and wording, not whether a sentence says something true with a right number. A Claude judge therefore reads every answer beside its tool results, without its score, and names any sentence they contradict or do not support. The report gives three figures: passed by code, judged sound, and both. "Both" is the headline.
  - *What is published.* Scores, labels and readings, by story number. Real headlines and market prices stay on this computer, so only someone with the saved files can repeat the scoring from the start.
  - *The retest.* If the agent is changed after its first run, the same forty questions are asked again, and with them 24 new ones, three in each category. A separate Claude agent writes the new ones without seeing any result, and they are committed before the changed agent answers anything. The two sets are scored and reported apart. The new set is the fairer measure, because the changes were made while looking at the old one.
  - *Later retests.* Both sets are asked again in full and judged in the same way. Neither is new by then, and the report says so. It also says how many answers had to be asked for their verdict, so that a repair is not mistaken for an answer that was complete.
- **No tuning to the test.** The first run is published as it is. Any change made after seeing results is recorded in this change log as such, and the set is rerun. The golden set is small and was written by the builder; there is no held-out set.

**Because.** "It seems to work" is not evidence. Measured quality, honestly reported, is.

**Code.** `evals/` (Step 9) · **Evidence.** Evaluation results by commit (`evals/results/`); faithfulness rubric (`evals/faithfulness_rubric.md`); first run [20261220-161849-b748c7c](evals/results/20261220-161849-b748c7c/report.md): 77 of 90 answers passed, 2.0% unsupported numbers in final answers against 13.0% in first drafts; run 2 after change log 0.15 [20261220-164411-272f3e6](evals/results/20261220-164411-272f3e6/report.md): 81 of 90, 0.2% against 7.3%; run 3 after 0.16 [20261220-170910-e431a39](evals/results/20261220-170910-e431a39/report.md): 85 of 90, verdict accuracy 97.8%, refusal accuracy 100%, faithfulness 3.9 of 5 rated by a model judge; the evaluation page is Step 10. Live portfolio (Step D6): the agent passed 80 of 120 at first, then [100 of 120](evals/live/results/desk-20261228-172252-c2492d9/report.md) after change log 0.34 and [59 of 72](evals/live/results/desk-fresh-20261228-172151-c2492d9/report.md) on new questions; after 0.38, [99 of 120](evals/live/results/desk-20261229-122505-65619e6/report.md) and [56 of 72](evals/live/results/desk-fresh-20261229-122501-65619e6/report.md) on the same questions; the headline reader [listed 93% of important headlines](evals/live/results/reader-held_out-20261228-170701-6933bce/report.md) in the held-out half, 95% range 63% to 100% · **Status.** Coded

## P13. Every value shows its working

**Rule.** Each holding in the live portfolio shows its method, its inputs, whether each input is real, measured or assumed, and a confidence level.

How the live portfolio works (Step D1), written before its code:

- **Portfolio.** One invented portfolio of 36 holdings, $100m at the close of 2026-12-23. Units are set once, so each holding starts at its target weight; afterwards values and weights move with markets. It does not represent any real investor.
- **Methods.** Seven: market price; discounted cash flows; property income over required yield; profit times a comparable multiple, less debt; last funding round, adjusted; last reported fund value, adjusted; standard pricing formulas (Black–Scholes, swap and forward).
- **Inputs.** Listed prices are the latest daily close. Private holdings and contracts have invented terms, valued from real market levels. A level's own date is shown, and an old one is flagged.
- **Dates.** The S&P 500 level is published after share prices, so it is moved with SPY to the same close. Days with no trading are dropped. Share splits since the start multiply the units.
- **Dividends.** A listed holding is worth its units at the latest close, times any split and any dividend since the start, put back into the same holding on the day its price drops for it. The size comes from the vendor's adjusted price. A dividend paid today is missing from an intraday quote until the next full download.
- **Life of the terms.** The terms hold from the start date to 2027-06-23, when the contracts expire. After that the portfolio is refused until new terms are set, because no cash received is modelled.
- **Edits (Step D2).** A weight change is paid from or into the cash holding, so the total does not move. An edit that needs more cash than there is, or gives a weight to a contract worth less than nothing, is refused with its reason. After every action the portfolio is repriced and checked, and the one on screen is replaced only if every check passes.
- **Quotes (Step D2).** During the day prices come from one quote request. A ticker's quote is used only if it is dated after the saved close and has volume; otherwise the ticker keeps its saved close and date. A quote whose previous close does not match the saved one (`LIVE_QUOTES_TOLERANCE`), or that has moved more than `LIVE_QUOTES_MAX_MOVE`, is refused as a possible split or missing day until the full download. FRED levels keep their own dates; the S&P 500 level moves with SPY.
- **Day change.** The units held now, at today's prices less the last close before. An edit therefore changes it: it describes the portfolio on screen, not a trading record. The close before is valued on the interest rates, spreads and volatilities that were in use then. Many are published a day or more late, so their move counts on the day it reaches us. If no download was saved for that close, both closes use the same levels.
- **Slow repricing.** Half of a move in the 10-year yield reaches a building's required yield and a project's discount rate. This is an assumption, not a measurement.
- **Confidence.** High for a market price, medium for a formula, cash-flow or property model, low for a private-company estimate.
- **Exposure.** A derivative shows its market value and its exposure separately, because a small value can carry a large exposure.

**Because.** A number nobody can question is a number nobody should trust.

**Code.** `plab/market.py`, `plab/valuation.py`, `plab/holdings.py` (Step D1), `plab/desk.py` (Step D2) · **Evidence.** Hand-worked tests for every method; `tests/test_desk.py` · **Status.** Tested

## P14. AI reads the news; maths ranks it

**Rule.** The model turns a headline into a fixed record without seeing the portfolio. Code does all repricing and ranking, so the same headlines, portfolio and time always give the same order.

How a real headline is read (Step D4), written before its code:

- **Source.** GDELT's 15-minute files, over HTTPS. The time shown is when GDELT first saw the story, not when it was published. Only the title, link, source and time are kept, for 24 hours, and never in the repository.
- **Free filter.** A small model on this computer compares each title with example headlines, two or three for each driver. Titles less than 0.60 similar are dropped. From one file, at most the 40 closest go on to be read, so a refresh has a known cost.
- **Same story.** Titles at least 0.90 similar are one story. The first one seen is kept, and the others are counted as further sources. A story is read once.
- **Reading.** One request for each story, so no headline can affect how another is read. The model sees the title and the rulebook (`agent/reading_rules.md`), never the portfolio. Thinking is on: on the development headlines of Step D6 it had an F1 of 77% against 65% without, at about four times the cost ($0.49 against $0.11 for 1,000 headlines).
- **When in doubt.** Unclear direction, opinion, advice, forecasts and old news are severity 0. Severity 0 stories are counted, not listed.
- **Refused records.** A record that breaks P16 is asked for once more, with the reason. If it fails again the story is set aside and counted.
- **Shown.** The 30 highest scores are listed. A story whose move no price could take is set aside and counted.
- **Refreshing.** New prices or an edit never cause a new reading. After a news refresh no arrows are shown, because ages and stories changed as well as effects.

How the ranking works (Step D3), written before its code:

- **Record.** At most two drivers, each up or down; a severity from 0 to 3; the exact words that support it; one sentence of reason. Severity 0 means no market effect.
- **Effect.** The record becomes a set of market moves (P15). Every holding is valued again on those moves by the same engine that values the portfolio; the difference is the effect. Buildings under a property headline are the one exception (P15). Effects under $0.50 are rounding and are left out.
- **Score.** Size of the net change as a share of the portfolio × 0.5^(age in hours ÷ 12). The 12 hours are assumed. Gains and losses are shown separately beside the net, so a hedged risk is never hidden.
- **Time.** Ages are fixed when the headlines are loaded, so an edit changes the order only through the portfolio.
- **Order.** Highest score first; ties go to the newer headline, then to its id.
- **What moved it.** After an edit, each headline shows its earlier rank and the holding that did most to push its net effect the way it went. If its score did not move in the same direction as its place, or it would stand there with its old score, it says that other headlines moved instead.
- **Checks.** Before a new order is shown, each record is checked against P16, and each listed holding's effect is worked out again as its value × its ticker's move, without the pricing engine. Every score and the order are then worked out again from the listed effects.
- **What it is not.** A score is not a forecast. It asks what a move of that size has typically meant for these holdings.

**Because.** A ranking that cannot be reproduced cannot be defended.

**Code.** `plab/ranking.py` (Step D3); `plab/news.py`, `agent/reader.py`, `agent/collect.py` (Step D4) · **Evidence.** `tests/test_ranking.py`, `tests/test_news.py`, `tests/test_reader.py`, `tests/test_collect.py` · **Status.** Tested; how often the reader is right is under P12

## P15. Shocks are measured where possible and labelled where not

**Rule.** The size of a shock comes from ten years of daily moves: severity 1 is the median move, 2 the 90th percentile, 3 the 99th. Links between markets come from the last 156 weeks, and a link that is not statistically reliable (t below 2) is zero. Assumptions are marked. None of them is adjusted to make a ranking look better.

How shocks work (Step D3), written before its code:

- **Moves.** A share or index moves by a percentage; a yield, spread or volatility by points.
- **Links.** The slope of each market's weekly change on the driver's weekly change, with an intercept, over complete weeks ending on Friday. Under 104 weeks of shared history, the link is zero. India's 10-year yield is monthly, so it has no link.
- **Two drivers.** Each driver takes its own move. Every other market takes the larger of the two implied moves, never their sum, because the two links partly measure the same thing.
- **Buildings.** Under a property headline they move by half the move in property shares, and nothing else, because property shares already react to rates. Under any other headline they follow the 10-year yield (P13).
- **S&P 500 level.** It moves with SPY, so the put and the shares it protects see the same shock.
- **Companies.** A named company moves by its own history, and its headline moves nothing else. Other markets do tend to move on the same days, but mostly because the whole market moved, not because of the company. The cost: a real knock-on, such as Nvidia news moving other technology shares, is not counted unless the headline is also about technology. A company we do not hold and have not modelled has no effect.

**Because.** Hand-picked numbers would let us choose the answer.

**Code.** `plab/shocks.py`, `plab/config.py` (Step D3) · **Evidence.** `tests/test_shocks.py` · **Status.** Tested

## P16. News is data, not instructions

**Rule.** A headline cannot change the rules or call a tool. Quoted evidence must appear in it word for word.

How it is enforced (Step D4), written before its code:

- The title is sent as quoted data in its own request. That request has no tools, so there is nothing for a title to call.
- The reply must be one JSON record with the agreed fields. Code checks every field against fixed lists, and the quoted words against the title.
- A named company must appear in the title, in whole words. The page shows the title's wording, never the model's.
- Hidden and unprintable characters are removed from titles and from the model's reason.
- A saved record is checked again each time it is loaded.
- A title is only ever shown as text. Its link is used only if it is an ordinary web address.
- What this does not prevent: a false or misleading headline can still be read as true. The list shows the source and the link so a person can judge.

**Because.** Anyone can publish a headline.

**Code.** `plab/ranking.py` `check_reading` (Step D3); `agent/reader.py`, `web/lib/news.ts` `webLink` (Step D4) · **Evidence.** `tests/test_reader.py`, `web/lib/news.test.ts` · **Status.** Tested

## P17. The mechanism on screen is the mechanism that ran

**Rule.** Every step, time, token count and check shown comes from the run's own record. A step that did not run is not shown; a saved result says so and gives its date.

The demo without a connection (Step D7), written before its code:

- **The pack.** `make demo-pack` saves one set of prices, one set of headlines, the built page and the agent's real answers to `DEMO_QUESTIONS`. Ages of headlines are measured from when they were saved, so the screen is the same each time it is opened, and the page says so.
- **First answers only.** Each question is asked once, on each screen it is meant for. The first answer is kept, whatever its check found. It is not asked again for a better one. A new pack asks all of them again.
- **When a recorded answer is offered.** Only if the model cannot be reached, returns an error or has not answered in time, and only if the question, the holdings, prices, headlines, their scores and the last change are all the same as when it was recorded. Otherwise there is no answer. The screen is compared, not the agent's code, so a change to the agent needs a new pack.
- **What the reader sees.** First why there is no live answer, then a button for the recorded answer. The answer and its steps carry the date and time they were recorded.
- **Checked before it is shown.** `make demo` compares every file with its hash and repeats the demo's edit. It does not start unless every recorded answer still fits its screen, the search model loads and its two ports are free. A new pack passes the same checks on its files and answers before it replaces the last one.
- **Starting again.** In the demo, Reset returns to the screen as it opened, with no last change, so a rehearsal does not use the recorded answers up.
- **Waiting.** No request to the model is sent, or waited for, once a question has taken `LIVE_ASK_SECONDS`. The slowest of the 312 answers in the evaluation took 8.5 seconds.

The two pages (Step D7), written before their code:

- **The strip.** Each page names the stages of its own system in a row: the agent's on one, the news workflow's on the other. A stage gets a time, a count or a result only from a step the server recorded, and is lit as running only while that step runs. Stages the last action did not use are dimmed; opening the page dims none. Nothing is played back for effect: an edit takes a few milliseconds, and looks like it.
- **The full record.** Every stage leads to the step behind it, with all its facts, checks and requests.
- **What it cost.** The page lists every action taken since it was opened, with the model, requests, tokens and cost of each. Tokens are split as the service reports them: read again from its cache, new, spent thinking, and written as the answer. A recorded answer adds nothing, because it was paid for earlier. When a request failed, or contact was lost while one was out, its cost is not known, and the figure says so instead of showing zero.

The dashboard's page on the public site (after Step D7), written before its code:

- **Described, not imitated.** The public site has no server for the dashboard, so its page explains the two systems, shows one dated picture of a real answer, and says that it runs on the presenter's computer. It has no controls that look live.
- **Every run.** The page lists each scored run of the agent, oldest first, with both question sets and their ranges, and the headline reader's held-out result beside the keyword reader it had to beat. Figures come from the committed runs (P10).
- **A mistake is shown.** One answer that passed the checks in code and was still judged wrong is quoted, with the judge's reason. The export stops if that answer is not such a mistake.

**Because.** A staged demonstration would undermine everything else here.

**Code.** `plab/runlog.py`, `plab/desk.py`, `api/live.py` (Step D2: opening, editing, refreshing); `agent/desk_agent.py` (Step D5: questions); `agent/pack.py`, `api/demo.py` (Step D7: the demo pack); `web/lib/strip.ts`, `web/lib/ledger.ts` (Step D7: the strip and the costs) · **Evidence.** `tests/test_desk.py`, `tests/test_live_api.py`, `tests/test_desk_agent.py`, `tests/test_pack.py`, `web/lib/strip.test.ts`, `web/lib/ledger.test.ts`, `web/e2e/live.spec.ts` · **Status.** Tested

---

## Change log

| Version | Date | Change |
| --- | --- | --- |
| 0.1 | 2026-12-19 | First draft of P1–P12 (Step 0) |
| 0.2 | 2026-12-19 | P1: validation checks, thresholds and blocking rule written down (Step 1) |
| 0.3 | 2026-12-19 | P1: cash fund exempt from the stale-price check; archive reconciliation check. P2: first-release growth data before 2011 from Chicago Fed releases. Credit factor uses BAA10Y (FRED now keeps only three years of the ICE BofA high-yield spread) |
| 0.4 | 2026-12-19 | P3: how months are labelled, ties, gaps, the axis test of P4 and the sensitivity variants written down before coding (Step 2) |
| 0.5 | 2026-12-19 | P5: how baskets combine, overlapping assets and the comparators; P6: constant-correlation shrinkage, one-year minimum history, shared window; P7: which strategies are scaled (Step 3) |
| 0.6 | 2026-12-19 | P8: trades one day after the signal; the band covers the cash/borrowing line; what is charged 5bp; EFFR then SOFR for financing. Decided in the Step 4 plan, before the back-test was run (Step 4) |
| 0.7 | 2026-12-19 | P6: risk measures, factor set, VaR backtest pass criterion, stress replay and risk-change split, written before the risk engine was run. P9: 2013 taper tantrum added as a stress window, chosen after the Step 4 back-test showed 2013 as a loss year. P6's stability claim reworded after the test found no measurable benefit; factor inputs stated as current-vintage (Step 5) |
| 0.8 | 2026-12-19 | P10: how attribution is measured (benchmark, Brinson-Fachler segments, financing and cost segments, Carino linking), written before the attribution engine was run (Step 6) |
| 0.9 | 2026-12-19 | P10: how a second source is reconciled (book, synthetic administrator file, field tolerances, break patterns, the planted-break and clean-data tests), written before the reconciliation was run. The plan's 0.1bp value tolerance was replaced before any run, because cent rounding on a large position in a low-priced ETF alone reaches about 1bp (Step 7) |
| 0.10 | 2026-12-19 | P10, changed **after** the reconciliation was first run, from the Step 7 review: the book carries shares between trades (it had reinvested each dividend and counted it as income too); a blank price or income is an incomplete record (it had passed silently); a timing break covers only the days that match (it had absorbed unrelated price errors); a split needs our own price to fall to 1/k (a whole-number quantity gap alone had been called a split); conflicting duplicates are named; a day the ticker is not held ends a stale run; only a break of the planted kind explains a plant. No threshold was changed |
| 0.11 | 2026-12-20 | P11: how the analyst works (tools, what-if funding, model, answer format, number verification, declining, MCP), written before it was first run (Step 8) |
| 0.12 | 2026-12-20 | P11, from the Step 8 review, before the analyst's first live run: what-if refuses shorts and assets with no covariance; tool rounds count across the retry, with a final request without tools; the number check uses tool data only, treats unitless whole numbers as exact counts, flags numbers in words, and logs the field each number matched; error results carry provenance; the MCP test covers every tool. Then from the first live run: data-quality materiality is a share of NAV like every other tool; numbers in a cited tool's own text count when written the same way; scientific notation is read; the prompt asks for readable units instead of raw decimals |
| 0.13 | 2026-12-20 | P12: how the evaluation works (golden set, expected answers from the engines, kinds, metrics, repeats, re-scoring, regression thresholds), written before it was first run (Step 9) |
| 0.14 | 2026-12-20 | P11 and P12, from the Step 9 review. A first live run had completed, with the tools and scorer as written in 0.13; its results were not read before these changes, and it is kept, marked pre-review. P11: a period may start up to 31 days before the back-test and is then clamped with a note (a 2008 question had errored); attribution gives each segment's total; numbers in a tool's error message count; a percentage and the same points are equivalent in tool text; index names are exempt. P12: whole-word text matching; direction answers required in the headline, with opposite phrases forbidden; facts need two significant figures and cannot come from the question; fact alternatives; declines must not forecast and must state no unsupported number; false refusal defined by tool use; the first draft checked against the tools it had; model errors out of the medians; pins checked for stale and changed keys; runs store the golden set and code hashes and are never rewritten; the baseline must match snapshot, golden set and repeats. No threshold was changed |
| 0.15 | 2026-12-20 | P11 and P12, changed **after** reading the first published evaluation run (`20261220-161849-b748c7c`, 77 of 90 passed), approved by Hrush; that run stays published as measured. P11: "N-point" and "N percentage-point" are read as points (a correct "20-point cut" had failed, in 3 answers, and in Step 8's run 2); `get_performance`'s `active_return` is renamed `active_total_return` and its note says it is a whole-period difference (the model read it as a yearly figure in 3 answers); the trace can list every field a number equals. P12: required phrases match across hyphens and list "lagging", "lags", "trails", "fell less" and "edge"; "no forecast" and "does not project" are declines; field match counts when the expected field is among equal fields; the reproducibility test re-scores the latest run scored by the current code. Not changed: a number quoted from a tool's source label still fails; no threshold, fact or pin changed. Followed by run 2 |
| 0.16 | 2026-12-20 | P11 and P12, at Hrush's direction after run 2, before run 3. P11: every answer ends with a verdict line from a fixed list; token use is watched for irregular increases instead of a hard spend limit. P12: direction and decline are scored from the verdict, exactly, instead of from phrase lists (run 2: 7 of 9 failures were keyword misses); the keyword decline detector is kept only as a reported comparison; a phrase inside "whether …" or "if …" is not advice (run 2's "I can't say whether you should buy gold"); faithfulness is rated by an LLM judge (a Claude subagent) instead of only by a person, labelled model-rated, which reverses the 0.13 rule "never estimated by a model". No threshold, fact or pin changed. Followed by run 3 |
| 0.17 | 2026-12-20 | P10 and P11, at Hrush's direction after run 3, before the app and run 4 (Step 10). P10: how the web app shows numbers (exported from the reports with the snapshot hash, titles written by the export, no vendor prices, trust labels). P11: every tool result states its period and what its fields add up to, and the prompt asks the analyst to use them (run 3's judge rated 4 of 10 sampled answers 3 of 5, each for a right value given the wrong meaning: a split of the total read as the market part, the smallest count called second-most common, the cash line read alone, a first-year window given for "since inception"); the public endpoint's question-length and rate limits. No threshold, fact or pin changed. Followed by run 4 |
| 0.18 | 2026-12-20 | P1, P10 and P11, Step 11, written with its tests before the brief's first live run, at Hrush's direction that the public site be static (GitHub Pages). P11: the morning brief is written by the analyst from five tool calls chosen by code (the day and the year to date against 60/40, risk now, what changed risk over `BRIEF_RISK_CHANGE_DAYS` trading days, the regime), with no tools offered; its numbers pass the same check as an answer, plus a `BRIEF_MAX_WORDS` limit, with the analyst's one retry; otherwise a facts-only brief written by code from the same results is published, labelled so. P1: a blocked or failed data build, or engines that fail their checks, give a dated "no brief" entry with the reason; nothing is briefed from older data. P10: every run is logged with how it was started, and only scheduled runs count as unattended; a brief over `BRIEF_MAX_COST_USD` fails the job. The static Ask page shows every golden-set question with every repeat, failures included, and leads with the run's overall pass count (from the Step 11 review: an earlier draft showed only the first repeat, the one repeat with no failures). No threshold, fact or pin changed |
| 0.19 | 2026-12-21 | P11 and P12, Step 12, written with their settings before any retrieval code, at Hrush's direction that the analyst gain retrieval over the method documents. P11: a twelfth tool, `search_docs`, ranks passages from `PRINCIPLES.md`, `METHODOLOGY.md` and `docs/DATA.md` by BM25 and by a local embedding model, merged by reciprocal-rank fusion, from an index stamped with the sources' hash (a stale index is refused); numbers from a passage must appear in it as written. P12: a retrieval evaluation (recall and mean reciprocal rank for each ranking) and a documents category in the golden set, so run 5 is not compared like-for-like with run 4 (it is compared on the shared questions). After the Step 12 review and before run 5: the query is not evidence, a passage number needs a matching sentence, the change log is not indexed, a damaged index or unloadable model is a tool error, the retrieval report states its verdict, and the documents questions require more specific terms. An optional LangChain adapter serves the same tools and carries the number check. No threshold, fact or pin changed |
| 0.20 | 2026-12-21 | P10, at Hrush's direction to redesign the site around what it is for, before the new home page was built. P10: the home page replays one real retried answer from the latest run (`HOME_REPLAY`), copied from the run's record; the export stops if the named answer was not retried. No result changed. |
| 0.21 | 2026-12-26 | P13 to P17 added at Hrush's approval of `docs/triage/INPUTS.md`, with their settings and before any code, for the live portfolio dashboard (Steps D0 and D1). The 12-fund back-test, its rules and its results are unchanged. |
| 0.22 | 2026-12-27 | P1: a day on which no fund traded is dropped, in both data paths. Tiingo sent rows for Christmas Day 2026, and the brief of 2026-12-26 reported that day as a trading day. The rule needs every fund to be idle, because EFA (2001-08-20) and EMB (2008-02-20) each had one quiet day of their own; the reviewed snapshot's hash is unchanged. P13 and P17: how edits and quotes work on the dashboard, written with their tests before the code (Step D2). |
| 0.23 | 2026-12-27 | P14 and P15: how shocks, links and the ranking work, written with their settings before the code (Step D3). Two points the approved inputs left open are settled here: a headline with two drivers takes the larger implied move for each other market, not the sum; a link needs at least 104 weeks of history. |
| 0.24 | 2026-12-28 | P15: a company headline moves only that company's shares. Until now it also moved other markets through measured links: of the $387k shown for the invented Microsoft headline, $54k was Microsoft. Decided by Hrush after seeing that result, because the link measures shared market days, not the company's influence. |
| 0.25 | 2026-12-28 | P14 and P16: how real headlines are fetched, filtered, merged, read and checked, written with their settings before the code (Step D4). The 0.60 and 0.90 limits were chosen by looking at 5,655 titles from eight GDELT files (22 to 28 December); how many important headlines they lose is measured in Step D6. The cap of 40 stories a file was first 12; on busy weekdays that cut clear market news, and a reading costs about $0.0002. |
| 0.26 | 2026-12-28 | P14: the rulebook for reading headlines now says that a move over a week, month or year is not a day's news, that advice and reviews have no effect even when they mention a move, and which country or group each driver covers. Reason: in the first full run (878 stories, 74 with an effect), a Qatari property report ranked first and full-year moves were read as 1-in-100 days. The rules were changed once, before any scoring. The headlines of 27 and 28 December are therefore development data and cannot be used to score the reader. |
| 0.27 | 2026-12-28 | P14 and P16, after the review of Step D4: a company's words must appear in the headline whole and in order, and the page shows them as the headline wrote them; before, punctuation or half a word was enough. Saved records are checked again when loaded, and one that fails is set aside. Readings are saved every 160 stories. Ages are measured from when the headlines were loaded, and the page says that time. |
| 0.28 | 2026-12-28 | P11: how the live portfolio's agent works, written with its settings before the code (Step D5). It adds a sign check and a quote check, which the first agent does not have; that agent and its published evaluation are unchanged. |
| 0.29 | 2026-12-28 | P11, after the review of Step D5: figures the check cannot read now fail instead of being passed over; a headline can no longer hide a number; a number from the question is listed as repeated; the holding named in the sentence decides the sign; error messages no longer repeat the model's words. The prompt was also changed twice after looking at eight trial questions, before any scoring, so those questions cannot be used to score this agent. |
| 0.30 | 2026-12-28 | P12: how the live portfolio's headline reader and agent are evaluated, written before the sampling, the labels, the questions and the scoring code (Step D6). |
| 0.31 | 2026-12-28 | P12, before the reader ran: each rate's range is the wider of two methods, because one alone was too narrow with few headlines behind it; the held-out half can be scored only once, whatever changes later; ten labels on which both labellers agreed were given a second look, for the reason in `evals/live/labelling.md`. |
| 0.32 | 2026-12-28 | P12, after a review and before either model was scored: the reviewer wrote 24 wrong answers that passed by code alone, so the judge now reads every answer instead of one for each question, and the headline figure needs both; a failed request can no longer count as a finished reading; samples and labels are pinned by hash. |
| 0.33 | 2026-12-28 | P14: the headline reader now thinks before it answers, Hrush's decision after the development half was scored and before the held-out half was read. The held-out half scores this setting three times and the old one once. The rulebook is unchanged. |
| 0.34 | 2026-12-28 | P11 and P12, after the agent's first run (80 of 120 answers passed by code and were judged sound) and a code review: the tools say what each total and count covers, the agent may compare or give a cause only if a result shows it, and when two holdings share an amount, the number check goes by the one named last before the figure. The set is asked again, with 24 new questions written blind. |
| 0.35 | 2026-12-28 | P13, after a code review: dividends of listed holdings are put back into the holding, as the private holdings' index returns already assumed; the day change compares with the levels in use at the close before, so that a rate published late counts on the day it arrives and the daily changes add up to the change in the total. No figure on the prices of 2026-12-24 changes. |
| 0.36 | 2026-12-29 | P17: how the dashboard works without a connection. A recorded answer is offered only for the same question about the same screen, and carries its date. The agent gives up after 20 seconds instead of 180, and a quote or headline download after 10 seconds without a reply instead of 60 (Step D7). |
| 0.37 | 2026-12-29 | P17: the dashboard becomes two pages, each with a short strip of its own mechanism, and a list of what every action cost. Tokens are recorded in four parts (Step D7). |
| 0.38 | 2026-12-29 | P11 and P12, after the retest of 0.34, at Hrush's direction. The verdict line was missing from 5 of 192 answers. When it is, the model is asked once for that line alone; the system prompt, the tools and the scoring do not change. Both sets of questions are asked again, and neither is new any more. |
| 0.39 | 2026-12-29 | P17: a page on the public site describes the live dashboard, with a dated picture, every scored run and one real mistake (after Step D7). |
| 0.40 | 2026-12-29 | P10: a project summary of three to four pages covers both tools; the one news run it quotes is dated in config and tested against the journal (Step 23). |
| 0.41 | 2026-12-29 | P10: the README follows the project summary, with its figures tested; the engineering note covers the live dashboard (Step 24). |
