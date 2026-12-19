# Principles Lab – build spec

Dec 19, 2026 · Hrush Ambekar

A public, Dalio-grade multi-asset analytics platform with an AI analyst, built to show the Investment Associate – Analytics role in action.

## What we are building

Principles Lab is a web app that builds, monitors and explains an All Weather-style multi-asset portfolio from public data. An AI analyst inside it answers questions only by calling the platform’s own analytics. It is deployed publicly, documented, evaluated and reproducible.

**What “Dalio-grade” means here (the five standards we hold every step to)**

| Standard | What it means in practice | How a reviewer will see it |
| --- | --- | --- |
| 1. Principles written down | Every rule (allocation, rebalancing, regime, risk limits) is stated in plain English in cause-and-effect form before it’s coded | A “Principles” page listing each rule, its reasoning and its code reference |
| 2. Back-tested across regimes | Every rule is tested across 2007–2026, including 2008, 2020 and 2022, with point-in-time data and costs | Back-test reports with regime breakdowns and failure periods shown honestly |
| 3. Systematic and reproducible | Same inputs, same outputs; versioned data and code | One command rebuilds everything; a data snapshot hash on every page |
| 4. Explainable and challengeable | Every number traces to inputs; the AI explains its reasoning and cites every figure | Click-through lineage; agent answers with tool citations |
| 5. Measured, not assumed | Data quality and AI quality are tested, with published metrics | Data-quality page and evaluation page with live results |

**The user story we’re demonstrating**

> As a portfolio manager at a principles-driven family office, I want to see how our risk is balanced across economic environments, what drove last month’s performance, whether our data is trustworthy, and to ask questions in plain English — and trust every answer because I can check it.

**What it is not**

- Not investment advice or a live trading system; clearly labelled as a research demonstration.
- Not a copy of Bridgewater’s proprietary strategy; it implements the publicly described All Weather idea with public ETFs.
- Nothing from Morgan Stanley: public and synthetic data only.

## Architecture

```mermaid
flowchart TD
  A[Public data<br/>ETF prices, FRED and ALFRED macro] --> C[Data layer<br/>validate, version, snapshot hash]
  B[Synthetic administrator data<br/>planted breaks] --> C
  C --> D[Analytics engine plab<br/>regimes, construction, back-test, risk, attribution, quality]
  D --> E[MCP server<br/>read-only tools]
  D --> F[FastAPI<br/>analytics and agent endpoint]
  E --> G[AI analyst DeepSeek<br/>tool-cited answers]
  F --> H[Web app Next.js]
  G -->|answers with citations| H
  I[Evaluation harness<br/>30 golden questions] -->|tests every change| G
  J[GitHub Actions<br/>nightly refresh, morning brief] -->|daily brief| H
```

The analytics engine is the single source of every number; the AI analyst and the web app only read from it, and both data and AI quality are tested automatically.

## Step-by-step plan

Twelve steps, built in order, because each one depends on the one before. Each step lists what we do, why it matters for the role, what it produces, and how we know it’s done. We’ll review together at the end of each step before moving on.

**Step 0 — Foundations and written principles** (half a day)

- *What we do:* create the GitHub repo, Python environment, folder structure and CI; write the first draft of `PRINCIPLES.md`, the plain-English rules the whole system will follow.
- *Why:* Dalio’s method starts with writing down the logic before automating it; reviewers will read this first.
- *Output:* repo skeleton, CI running tests, principles v1.
- *Done when:* `make test` passes on an empty test suite and the principles doc lists every rule we’ll implement.

**Step 1 — Data layer** (1 day)

- *What we do:* download daily prices for about 12 ETFs and macro series from FRED and ALFRED (first-release vintages); store them as versioned Parquet files with a snapshot hash; run validation on every load.
- *Why:* the JD’s top theme is accurate, validated, auditable data.
- *Output:* `data/` snapshots, a data dictionary, validation report.
- *Done when:* a single command rebuilds the dataset and all validation rules pass or log known exceptions.

**Step 2 — Regime engine** (half a day)

- *What we do:* classify each month into one of four growth × inflation environments using only data available at the time.
- *Why:* the All Weather framework is organised around these environments; using real-time data avoids look-ahead bias.
- *Output:* a monthly regime series and a regime-performance table.
- *Done when:* regimes are reproducible, documented and each asset’s average return by regime matches economic intuition (or the exceptions are explained).

**Step 3 — Construction engine** (1 day)

- *What we do:* build four portfolios: All Weather-style environment risk parity, simple asset risk parity, 60/40, and constrained mean-variance; apply a 10% volatility target with a leverage cap.
- *Why:* systematic, rules-based construction and capital allocation.
- *Output:* daily target weights for each strategy with an explanation of each rebalance.
- *Done when:* risk contributions per environment are equal within tolerance on every rebalance date.

**Step 4 — Back-test engine** (1 day)

- *What we do:* simulate each portfolio with monthly rebalancing and threshold bands, transaction costs and financing costs for leverage.
- *Why:* principles must be tested across regimes, including the ones where they fail (2022).
- *Output:* return series, performance metrics, drawdowns, regime breakdown.
- *Done when:* results reconcile with an independent recalculation and a cost-free run matches a hand-checked small example.

**Step 5 — Risk engine** (1 day)

- *What we do:* compute volatility (EWMA and shrinkage covariance), VaR and expected shortfall (historical and parametric), risk contributions, macro factor exposures and historical stress replays.
- *Why:* the JD’s risk monitoring and analytics.
- *Output:* a daily risk snapshot with changes split into exposure-driven and market-driven.
- *Done when:* risk contributions sum to total volatility, and VaR backtests show an acceptable number of exceptions.

**Step 6 — Attribution engine** (half a day)

- *What we do:* Brinson-Fachler attribution by environment bucket and asset versus a 60/40 benchmark, with Carino multi-period linking.
- *Why:* the JD’s attribution and performance reporting.
- *Output:* monthly and cumulative attribution tables.
- *Done when:* effects sum to active return within 0.5bp for every period.

**Step 7 — Data-quality and reconciliation module** (1 day)

- *What we do:* create a second synthetic price and position source with planted breaks (missed split, stale price, FX mismatch, missing dividend, duplicate record); detect, classify and explain each one.
- *Why:* “investigate discrepancies between data sources” is the JD’s most distinctive requirement.
- *Output:* a break register with root causes and materiality.
- *Done when:* every planted break is detected and correctly classified, with no false alarms on clean data.

**Step 8 — MCP server and AI analyst** (1.5 days)

- *What we do:* expose the engines as MCP tools; build the “Ask the portfolio” agent with DeepSeek’s reasoning model, which must call tools for every number and cite them.
- *Why:* applied AI for research synthesis, portfolio analysis and decision support, built so it can be trusted.
- *Output:* MCP server, agent endpoint, citation-rendered answers.
- *Done when:* the agent answers the 30 golden questions with tool-cited answers and refuses when data is missing.

**Step 9 — Evaluation harness** (1 day)

- *What we do:* a golden set of questions with verified answers; automated scoring of accuracy, unsupported claims, tool-use correctness, refusal behaviour; regression runs on prompt or model change.
- *Why:* testing, QA and validation of AI outputs — your signature skill.
- *Output:* evaluation report and a live evaluation page.
- *Done when:* results are reproducible and the unsupported-claim rate is published, whatever it is.

**Step 10 — Front end** (2–3 days)

- *What we do:* build the dashboard: Overview, Construction studio, Risk room, Attribution, Data quality, Ask the portfolio, Evaluation, Principles.
- *Why:* this is what the recruiter and hiring team will actually see.
- *Output:* a deployed web app.
- *Done when:* every page loads in under 2 seconds, works on mobile, and every chart’s title states its takeaway.

**Step 11 — Morning brief automation** (half a day)

- *What we do:* a scheduled GitHub Action that refreshes data, reruns validation and analytics, and generates a short daily risk brief with the agent.
- *Why:* shows a production mindset and communication.
- *Output:* a dated brief archive in the app.
- *Done when:* the job runs unattended for a week without failure.

**Step 12 — Showcase package** (1 day)

- *What we do:* README with screenshots, a 90-second Loom walkthrough, a short methodology note, a LinkedIn post, and a one-paragraph summary for Michelle.
- *Why:* most reviewers will spend 90 seconds; make those count.
- *Output:* showcase materials.
- *Done when:* someone non-technical can understand what it does from the README’s first screen.

**Total:** roughly 12–14 focused days. A strong first showcase (steps 0–6, 8 and a lean step 10) is possible in about two weekends plus evenings.

## Data

Public data only, versioned and validated. The back-test starts in early 2008, once every ETF in the universe has history, so it covers the 2008 crisis, the 2020 crash and the 2022 inflation shock. Confirm each ETF’s inception date when building Step 1.

**Asset universe (US-listed ETFs, total-return adjusted prices)**

| Ticker | Exposure | Environment role(s) |
| --- | --- | --- |
| SPY | US equities | Rising growth, falling inflation |
| EFA | Developed ex-US equities | Rising growth, falling inflation |
| EEM | Emerging market equities | Rising growth |
| IEF | US Treasuries 7–10 year | Falling growth, falling inflation |
| TLT | US Treasuries 20+ year | Falling growth, falling inflation |
| TIP | US inflation-linked Treasuries | Rising inflation, falling growth |
| LQD | Investment-grade corporate bonds | Rising growth |
| HYG | High-yield corporate bonds | Rising growth |
| EMB | EM sovereign USD bonds | Rising growth, rising inflation |
| GLD | Gold | Rising inflation |
| DBC | Broad commodities | Rising growth, rising inflation |
| BIL | 1–3 month T-bills | Cash |

Environment roles follow Bridgewater’s public description of All Weather; we document the mapping in `PRINCIPLES.md` so it can be challenged.

**Macro series (FRED, with ALFRED vintages for point-in-time history)**

| Series | FRED code | Use |
| --- | --- | --- |
| Chicago Fed National Activity Index, 3-month average | CFNAIMA3 | Growth signal |
| CPI, all items | CPIAUCSL | Inflation signal |
| 10-year breakeven inflation | T10YIE | Inflation expectations cross-check |
| 3-month T-bill rate | DTB3 | Cash return and Sharpe |
| Effective fed funds / SOFR | EFFR, SOFR | Financing cost for leverage |
| 10-year Treasury yield and 10-year real yield | DGS10, DFII10 | Rates factor |
| Trade-weighted USD index | DTWEXBGS | USD factor |
| Moody's Baa yield minus 10-year Treasury (replaced the ICE BofA high-yield spread, which FRED now keeps for only three years) | BAA10Y | Credit factor |

**Regime definitions (real-time, no look-ahead)**

- **Growth rising** if CFNAI-MA3 is higher than three months earlier; otherwise falling.
- **Inflation rising** if CPI year-on-year inflation is higher than six months earlier; otherwise falling.
- Use the first-released (vintage) values from ALFRED, lagged by one month for publication delay. ALFRED's CFNAIMA3 vintages start in May 2011; earlier first releases come from the Chicago Fed's release PDFs (`plab.cfnai_archive`).
- Sensitivity check: rerun with breakeven inflation and alternative windows; report how much results depend on the choice.

**Price sources**

Free options include Tiingo, Stooq and Alpha Vantage. Check each provider’s terms of use before publishing derived data, and store only what the licence allows. Prefer adjusted (dividend-inclusive) prices; validate against a second source for a sample.

**Storage and versioning**

- Raw downloads in `data/raw/` (never edited), cleaned data in `data/clean/`, both Parquet.
- Each build writes a manifest with source, download time, row counts and a content hash.
- Every chart in the app shows the data snapshot hash and as-of date.

## Analytics engine

A Python package, `plab`, with one module per engine. Every function is pure (same inputs, same outputs), typed, documented and tested against hand-checked examples from study docs 1–3.

| Module | Key functions | Methods and conventions |
| --- | --- | --- |
| `plab.data` | `load_prices`, `load_macro`, `validate`, `snapshot` | Adjusted total-return prices; ALFRED vintages; manifest with hashes |
| `plab.regimes` | `classify_regimes`, `regime_performance` | Growth and inflation direction rules above; one-month publication lag |
| `plab.construct` | `environment_risk_parity`, `asset_risk_parity`, `sixty_forty`, `mean_variance`, `vol_target` | Ledoit-Wolf shrinkage covariance on 3-year daily returns; equal risk per environment, then equal risk within each basket; 10% volatility target, 2.0× gross leverage cap |
| `plab.backtest` | `run_backtest`, `rebalance_schedule` | Monthly rebalance plus ±2.5-point bands; 5bp one-way trading cost; financing at fed funds/SOFR + 0.5% on borrowed amount |
| `plab.risk` | `ewma_vol`, `var_es`, `risk_contrib`, `factor_exposures`, `stress_replay`, `var_backtest` | EWMA λ = 0.94; historical and parametric 99% VaR and 97.5%/99% ES; macro factor regression on rates, real rates, inflation, USD, credit and equity |
| `plab.attribution` | `brinson_fachler`, `link_carino`, `contribution` | Benchmark 60/40 (SPY/IEF); segments = environment baskets and assets; interaction shown separately |
| `plab.quality` | `reconcile`, `detect_breaks`, `classify_break` | Tolerances in bp of NAV; break taxonomy from study doc 5 |
| `plab.metrics` | `perf_summary` | CAGR, volatility, Sharpe, Sortino, max drawdown, Calmar, hit rate, regime breakdown |

**Environment risk parity, the core rule (written for `PRINCIPLES.md`)**

1. Each asset is mapped to one or more environment baskets; an asset in two baskets is split equally between them.
2. Within each basket, weight assets so each contributes equal risk.
3. Across baskets, scale so each of the four environments contributes equal risk to the total portfolio.
4. Scale the whole portfolio to a 10% volatility target, capped at 2.0× gross exposure; the remainder sits in cash (BIL) or is financed.
5. Rebalance monthly, or sooner if any weight drifts more than 2.5 points.

**Why each convention**

- Shrinkage covariance: stable weights with 12 assets and noisy correlations.
- Three-year window: long enough for stable estimates, short enough to adapt.
- 10% volatility target: comparable to a balanced portfolio, so comparisons with 60/40 are fair.
- Costs and financing included: back-tests without them flatter levered strategies.

**Known limitations to state openly**

- ETFs are proxies; real All Weather portfolios use futures, swaps and broader markets.
- 2008–2026 contains a long falling-rate period that favours bonds; we show 2022 separately.
- Regime classification is simple by design; results are sensitive to definitions, so we report sensitivity tests.

**Quality bar:** at least 85% test coverage on `plab`; every worked example from the study docs becomes a regression test.

## AI layer

The AI analyst is a reasoning and explanation layer on top of deterministic analytics. Its contract: **every number comes from a tool call, every claim carries a citation, and it says “I don’t know” when the tools can’t answer.**

**MCP tools exposed by the `plab` server**

| Tool | Inputs | Returns |
| --- | --- | --- |
| `get_portfolio` | strategy, date | Weights, gross exposure, cash, snapshot hash |
| `get_performance` | strategy, start, end | Return, volatility, Sharpe, drawdown, vs benchmark |
| `get_risk` | strategy, date | Volatility, VaR, ES, top contributors |
| `explain_risk_change` | strategy, date\_from, date\_to | Change in risk split into exposure-driven and market-driven parts, by asset |
| `get_risk_contributions` | strategy, date, by (asset / environment / factor) | Contributions summing to total volatility |
| `get_attribution` | strategy, start, end | Allocation, selection, interaction by segment, linked |
| `run_stress` | strategy, scenario | Scenario P&L by asset and environment |
| `get_regime` | date | Current regime and the indicator values behind it |
| `regime_history` | strategy | Performance by regime |
| `get_data_quality` | date | Open breaks, severity, root causes |
| `what_if` | strategy, weight changes | New risk, ES and environment balance (no trading) |

Each tool returns structured JSON including `as_of`, `snapshot_hash` and a `source` field, so answers can cite precisely.

**Agent behaviour**

1. Plan: decide which tools answer the question.
2. Call tools; never estimate numbers itself.
3. Answer in plain English: headline first, then two or three drivers, then caveats.
4. Cite each number with the tool that produced it; the UI renders citations as clickable chips that open the underlying data.
5. Verify: a final check confirms every number in the answer appears in a tool result; if not, the answer is regenerated or flagged.
6. Refuse gracefully on questions outside scope (stock tips, future returns, anything without data).

**Example questions it should handle**

- “Why did expected shortfall rise this week?”
- “Which environment is the portfolio most exposed to right now?”
- “What drove performance versus 60/40 in 2022?”
- “What happens to risk balance if we add 5% gold?”
- “Are there any data issues I should know about today?”
- “How did this portfolio do in past stagflation periods?”

**Model and safety choices**

- DeepSeek’s reasoning model via its API with tool use (changed from Claude on 2026-12-19); model version pinned and recorded with every answer.
- System prompt states the contract above; documents and data are treated as data, never instructions.
- Read-only tools; the agent cannot change portfolios or data.
- API key kept server-side; rate-limited public demo with a small budget cap.

**Why this matters for the role:** it shows the JD’s “use and evaluate AI-enabled tools to support research synthesis, portfolio analysis and decision-making”, and mirrors Dalio’s description of AI as a partner that explains its logic and can be challenged.

## Evaluation and data-quality plan

Two things are measured and published in the app: whether the data is right, and whether the AI is right. These two pages are what separate this project from a typical portfolio dashboard.

### Data quality

**Validation rules run on every data build**

| Rule | Severity |
| --- | --- |
| No missing prices for universe assets on trading days | Critical |
| No non-positive prices | Critical |
| Daily move above 8 standard deviations flagged | High |
| Price unchanged for 3+ trading days flagged as stale | High |
| Second-source price within 0.5% for sampled dates | Medium |
| Macro vintage dates precede their use in regime classification | Critical |
| Weights sum to 100% (±0.01%) for every portfolio date | Critical |
| Attribution effects sum to active return (±0.5bp) | Critical |
| Risk contributions sum to total volatility (±0.01%) | Critical |

**Reconciliation demo (Step 7):** a synthetic “administrator” dataset with five planted breaks.

| Planted break | Expected detection | Expected root cause |
| --- | --- | --- |
| 2-for-1 split not applied on one ETF | Large one-day return and quantity mismatch | Corporate action |
| Stale price for four days | Staleness rule | Pricing source |
| FX-style valuation timing difference | Small persistent value difference | Valuation timing |
| Missing dividend | Total return gap around ex-date | Corporate action |
| Duplicate position record | Duplicate key | Data load |

Success: 5/5 detected and correctly classified, zero false positives on clean data.

### AI evaluation

**Golden set: 30 questions** across six categories, five each: performance, risk, attribution, regimes, what-if, and out-of-scope (should refuse). Each has a verified answer computed by the engine and checked by hand.

**Metrics**

| Metric | Definition | Target to publish |
| --- | --- | --- |
| Numeric accuracy | Numbers in answer match tool output (to stated rounding) | Report actual; aim 100% |
| Unsupported-claim rate | Factual claims without a supporting tool result | Report actual; aim below 2% |
| Tool selection accuracy | Correct tools called for the question | Report actual |
| Refusal accuracy | Out-of-scope questions declined politely | Report actual |
| Faithfulness of explanation | Human-rated 1–5 on a rubric, sampled | Report actual |
| Latency and cost per answer | Median seconds and dollars | Report actual |

**Process**

1. Run the full suite on every change to prompts, tools or model version (GitHub Actions).
2. Store results by commit; chart them over time on the evaluation page.
3. Any regression above a threshold blocks deployment.
4. Publish results honestly, including failures and what was fixed.

**Why publish failures:** it demonstrates radical transparency and the “pain plus reflection equals progress” loop — exactly the culture you’re interviewing into.

## Front end and design

The goal is a product that looks like a serious institutional tool, calm and precise, not a student dashboard. Restraint is the design principle: one accent colour, generous white space, every chart answering one question.

**Stack**

- Next.js (App Router) with TypeScript and Tailwind CSS.
- Charts: Observable Plot for most charts (clean defaults, good typography), D3 for the custom regime map and waterfall.
- Back end: FastAPI serving precomputed analytics (fast) and the agent endpoint.
- Hosting: Netlify or Vercel for the front end; a small container (Render, Fly.io or Railway) for FastAPI and the MCP server.

**Pages and the question each answers**

| Page | Question it answers | Hero visual |
| --- | --- | --- |
| Overview | How is the portfolio doing and is risk balanced? | Metric strip; cumulative return vs 60/40 with drawdown beneath |
| Construction studio | How are weights built, and what if assumptions change? | Capital vs risk paired bars by environment; sliders for volatility target and window |
| Risk room | Where is risk coming from and what would hurt us? | Risk contributions; rolling ES; sorted stress test bars |
| Regimes | How does each strategy behave in each environment? | 2×2 regime map with returns; regime timeline band under the price chart |
| Attribution | What drove performance versus 60/40? | Waterfall by environment; drill-down table |
| Data quality | Can we trust today’s numbers? | Validation status grid; break register with root causes |
| Ask the portfolio | Plain-English questions, cited answers | Chat with citation chips that open the underlying data |
| Evaluation | How good is the AI, measured? | Metric cards; results over commits |
| Principles | What rules does the system follow, and why? | The written principles, each linked to code and back-test evidence |
| Morning brief | What changed today? | Dated archive of daily briefs |

**Design system**

- **Typography:** a serif for page titles and the brief (editorial, like a research note), a clean sans-serif (Inter or similar) for UI, tabular numerals for all figures.
- **Colour:** neutral greys plus one accent (deep blue); environment colours used consistently everywhere (for example growth in teal, inflation in amber), with a red reserved for losses and breaches.
- **Charts:** title states the takeaway (“Equities are 30% of capital but 25% of risk”); light gridlines; direct labels instead of legends where possible; annotations on key events (2008, March 2020, 2022).
- **Light and dark mode**, both polished.
- **Mobile:** the overview and brief must read well on a phone, since recruiters often open links there.
- **Trust signals on every page:** as-of date, data snapshot hash, “methodology” link.

**The 10-second impression test:** a recruiter opening the link should immediately see a polished overview, a clear headline result, and an “Ask the portfolio” box inviting them to try it. Design the first screen for that moment.

## Repository, timeline and deliverables

**Repository structure**

```
principles-lab/
  PRINCIPLES.md            # the written rules, each linked to code and evidence
  README.md                # 1-screen summary, screenshots, links, Loom
  METHODOLOGY.md           # formulas, conventions, limitations
  Makefile                 # make data | test | backtest | eval | app
  plab/                    # analytics package
    data.py regimes.py construct.py backtest.py
    risk.py attribution.py quality.py metrics.py
  mcp_server/              # MCP tools wrapping plab
  agent/                   # prompts, agent loop, verification step
  evals/
    golden_set.yaml        # 30 questions with verified answers
    run_evals.py
    results/               # results by commit
  api/                     # FastAPI app
  web/                     # Next.js front end
  data/
    raw/ clean/ manifests/
  tests/                   # unit + regression tests (study-doc examples)
  .github/workflows/       # CI, nightly refresh, morning brief, evals
```

**Timeline (suggested, adjust to your schedule)**

| When | Steps | Milestone |
| --- | --- | --- |
| Weekend 1 | 0–4 | Data, regimes, construction and back-test working; first results |
| Evenings, week 1 | 5–6 | Risk and attribution engines tested |
| Weekend 2 | 8 + lean 10 | Agent working; first deployed version (overview, risk, ask) |
| Evenings, week 2 | 7, 9 | Data-quality and evaluation pages |
| Weekend 3 | 10 polish, 11, 12 | Full app, morning brief, README, Loom, LinkedIn post |

If your interview process moves fast, share the first deployed version after weekend 2; a working, honest v1 beats a perfect v3 nobody sees.

**Showcase deliverables**

1. **Live app link** with a polished first screen.
2. **README:** one-line pitch, three screenshots, “what this demonstrates” mapped to the JD, how to run it, limitations.
3. **90-second Loom:** overview → risk balance → ask a question live → evaluation page → principles page.
4. **One-page methodology PDF** for the hiring team.
5. **LinkedIn post:** “What I learned building an All Weather analytics platform with an AI analyst that cites every number.”
6. **Note to Michelle:** two sentences and the link, after round one.

**How we’ll work through it**

At each step I’ll write the code, tests and a short note on what was built and why. You review and run it, then we move on. I can build and test in my workspace and hand you files or a repo-ready archive; you push to your GitHub (ambekarhrush) and deploy. Decisions that are yours to make — data vendor, hosting, API budget — I’ll flag before we reach them.
