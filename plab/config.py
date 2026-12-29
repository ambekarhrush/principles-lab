"""Single source of truth for every parameter named in PRINCIPLES.md.

Engines import from here; nothing is hard-coded elsewhere. Changing a value here
is changing a principle, so update PRINCIPLES.md and its change log in the same commit.
"""

from __future__ import annotations

from datetime import date
from typing import Final

# --- Universe (P4) -----------------------------------------------------------------

UNIVERSE: Final[dict[str, str]] = {
    "SPY": "US equities",
    "EFA": "Developed ex-US equities",
    "EEM": "Emerging market equities",
    "IEF": "US Treasuries 7-10 year",
    "TLT": "US Treasuries 20+ year",
    "TIP": "US inflation-linked Treasuries",
    "LQD": "Investment-grade corporate bonds",
    "HYG": "High-yield corporate bonds",
    "EMB": "EM sovereign USD bonds",
    "GLD": "Gold",
    "DBC": "Broad commodities",
    "BIL": "1-3 month T-bills (cash)",
}

CASH_ASSET: Final[str] = "BIL"

# --- Environments (P3, P4) -----------------------------------------------------------

ENVIRONMENTS: Final[tuple[str, ...]] = (
    "rising_growth",
    "falling_growth",
    "rising_inflation",
    "falling_inflation",
)

ENVIRONMENT_MAP: Final[dict[str, tuple[str, ...]]] = {
    "rising_growth": ("SPY", "EFA", "EEM", "LQD", "HYG", "EMB", "DBC"),
    "falling_growth": ("IEF", "TLT", "TIP"),
    "rising_inflation": ("TIP", "EMB", "GLD", "DBC"),
    "falling_inflation": ("SPY", "EFA", "IEF", "TLT"),
}

# --- Regime classification (P2, P3) ----------------------------------------------------

GROWTH_SERIES: Final[str] = "CFNAIMA3"
GROWTH_LOOKBACK_MONTHS: Final[int] = 3
INFLATION_SERIES: Final[str] = "CPIAUCSL"
INFLATION_LOOKBACK_MONTHS: Final[int] = 6
PUBLICATION_LAG_MONTHS: Final[int] = 1  # a label never uses a figure for its own month
BREAKEVEN_SERIES: Final[str] = "T10YIE"

# Fixed alternatives for the sensitivity test (P3). Never used to choose the base definition.
REGIME_SENSITIVITY: Final[dict[str, dict[str, object]]] = {
    "growth, 1-month window": {"growth_lookback": 1},
    "growth, 6-month window": {"growth_lookback": 6},
    "inflation, 3-month window": {"inflation_lookback": 3},
    "inflation, 12-month window": {"inflation_lookback": 12},
    "inflation from 10-year breakeven": {"inflation_source": BREAKEVEN_SERIES},
}

# --- Risk estimation (P6) ------------------------------------------------------------

COVARIANCE_WINDOW_DAYS: Final[int] = 756  # about three years of trading days
EWMA_LAMBDA: Final[float] = 0.94
TRADING_DAYS_PER_YEAR: Final[int] = 252
MONTHS_PER_YEAR: Final[int] = 12

MIN_HISTORY_DAYS: Final[int] = 252  # an asset is held only once it has this many returns

# --- Construction (P5) ---------------------------------------------------------------

STRATEGIES: Final[tuple[str, ...]] = (
    "environment_risk_parity",
    "asset_risk_parity",
    "mean_variance",
    "sixty_forty",
)
VOL_TARGETED: Final[tuple[str, ...]] = STRATEGIES[:3]  # 60/40 is the benchmark, unscaled
MV_MAX_WEIGHT: Final[float] = 0.40
RISK_PARITY_TOLERANCE: Final[float] = 0.0001  # largest gap from an equal risk share

# --- Volatility target and leverage (P7) ------------------------------------------------

VOL_TARGET: Final[float] = 0.10
MAX_GROSS_LEVERAGE: Final[float] = 2.0
FINANCING_SPREAD: Final[float] = 0.005

# --- Rebalancing and costs (P8) ----------------------------------------------------------

REBALANCE_BAND: Final[float] = 0.025  # any weight, cash and borrowing included
TRANSACTION_COST_ONE_WAY: Final[float] = 0.0005  # every ETF trade; changes in borrowing are free
EXECUTION_LAG_DAYS: Final[int] = 1  # trade at the close after the signal, never at its close

# --- Back-test (P9) -------------------------------------------------------------------

BACKTEST_START: Final[date] = date(2008, 1, 1)
# Borrowing pays the overnight rate plus FINANCING_SPREAD: EFFR until SOFR is published,
# SOFR after. Interest accrues on calendar days, actual/360, at the rate for the night
# the loan is carried.
FINANCING_SERIES: Final[tuple[str, str]] = ("EFFR", "SOFR")
RISK_FREE_SERIES: Final[str] = "DTB3"  # excess returns for Sharpe and Sortino
DAY_COUNT_BASIS: Final[int] = 360
RECALCULATION_TOLERANCE: Final[float] = 1e-10  # engine vs independent recalculation, NAV
# DTB3 is a discount rate on a 91-day bill; it is converted to a money-market yield
# (actual/360) before it is accrued.
TBILL_DAYS: Final[int] = 91
# A rate older than this (calendar days) on a day it is needed is a failure, not carried on.
MAX_RATE_AGE_DAYS: Final[int] = 7
BAND_ROUNDING: Final[float] = 1e-12  # a drift equal to the band, to within rounding, holds
STRESS_PERIODS: Final[dict[str, tuple[date, date]]] = {
    "gfc_2008": (date(2008, 9, 1), date(2009, 3, 31)),
    # Added in Step 5, after the back-test showed 2013 as a loss year: a scenario that
    # hurts the core strategy, recorded here so the choice is visible.
    "taper_2013": (date(2013, 5, 22), date(2013, 6, 24)),
    "covid_2020": (date(2020, 2, 19), date(2020, 3, 23)),
    "inflation_2022": (date(2022, 1, 1), date(2022, 12, 31)),
}

# --- Risk measurement (P6) -----------------------------------------------------------------

VAR_CONFIDENCE: Final[float] = 0.99  # one-day VaR
ES_CONFIDENCES: Final[tuple[float, ...]] = (0.975, 0.99)
VAR_BACKTEST_SIGNIFICANCE: Final[float] = 0.05  # Kupiec and Christoffersen tests
TRAFFIC_LIGHT_WINDOW_DAYS: Final[int] = 250
TRAFFIC_LIGHT_GREEN_MAX: Final[int] = 4  # exceptions in a window; 5-9 amber
TRAFFIC_LIGHT_AMBER_MAX: Final[int] = 9  # 10 or more red
# Macro factors: name -> (source, how it moves). "change" is the change in a level quoted
# in percent (so 0.10 means 10bp); "return" is the percentage change.
FACTORS: Final[dict[str, tuple[str, str]]] = {
    "real_rates": ("DFII10", "change"),
    "inflation": ("T10YIE", "change"),
    "usd": ("DTWEXBGS", "return"),
    "credit": ("BAA10Y", "change"),
    "equity": ("SPY", "return"),
}
FACTOR_WEEK: Final[str] = "W-WED"  # weekly returns, Wednesday to Wednesday
FACTOR_WINDOW_WEEKS: Final[int] = 156
FACTOR_MIN_WEEKS: Final[int] = 52  # fewer than this and no exposures are estimated
WEEKS_PER_YEAR: Final[int] = 52

# --- Attribution (P10) -----------------------------------------------------------------

# The benchmark is Step 4's own 60/40 back-test (BENCHMARK_WEIGHTS, rebalanced and charged
# like every strategy), so active return is exactly the gap between two reported NAVs.
ATTRIBUTION_BENCHMARK: Final[str] = "sixty_forty"
ATTRIBUTION_STRATEGIES: Final[tuple[str, ...]] = VOL_TARGETED
# Whose basket positions split assets shared by two environments (P6); others split equally.
ENVIRONMENT_SPLIT_STRATEGY: Final[str] = "environment_risk_parity"
ATTRIBUTION_PERIODS: Final[tuple[str, ...]] = ("M", "Y")  # months and years, plus the full run

# --- Reconciliation tolerances (P10) ----------------------------------------------------

WEIGHT_SUM_TOLERANCE: Final[float] = 0.0001
RISK_CONTRIB_TOLERANCE: Final[float] = 0.0001
ATTRIBUTION_TOLERANCE: Final[float] = 0.00005  # 0.5 basis points
DECOMPOSITION_TOLERANCE: Final[float] = 1e-10  # NAV return vs holdings, financing, costs

# --- Reconciliation against a synthetic administrator (P10, Step 7) ------------------------

RECON_STRATEGY: Final[str] = "environment_risk_parity"
RECON_ACCOUNT: Final[str] = "PL-ERP-01"  # synthetic account id in both sources
RECON_FUND_SIZE: Final[float] = 100_000_000.0  # USD NAV on the window's first day
RECON_WINDOW_DAYS: Final[int] = 63  # one quarter of trading days, ending at the snapshot
# A difference is anything rounding (whole shares, cents) cannot explain.
RECON_PRICE_TOLERANCE: Final[float] = 0.01  # USD per share
RECON_QUANTITY_TOLERANCE: Final[float] = 1.0  # shares
RECON_INCOME_TOLERANCE: Final[float] = 0.01  # USD per position
RECON_MATERIALITY_BP: Final[float] = 1.0  # basis points of NAV, largest daily difference
RECON_SPLIT_TOLERANCE: Final[float] = 0.01  # quantity ratio's distance from a whole number
# A split also needs our own price to fall to 1/k that day, within this relative distance.
RECON_SPLIT_PRICE_TOLERANCE: Final[float] = 0.1
RECON_STALE_MIN_DAYS: Final[int] = 3  # identical administrator prices in a row
RECON_TIMING_MIN_DAYS: Final[int] = 5
RECON_TIMING_MATCH_SHARE: Final[float] = 0.9  # share of differing prices equal to yesterday's
# Price vs total-return ratio beyond which a day is a split, not a dividend; below the noise
# floor the ratio is floating-point rounding (largest seen 1e-12; smallest dividend 1e-5).
SPLIT_MIN_FACTOR: Final[float] = 1.5
DIVIDEND_NOISE: Final[float] = 1e-8
# The planted breaks (all synthetic).
RECON_PLANTED_SPLIT: Final[int] = 2  # 2-for-1
RECON_PLANTED_STALE_DAYS: Final[int] = 4  # identical administrator prices in a row
RECON_TIMING_CANDIDATES: Final[tuple[str, ...]] = ("EFA", "EEM")  # priced abroad
RECON_STALE_REDRAWS: Final[int] = 100  # tries to place a stale run where our price moves
RECON_DEMO_SEED: Final[int] = 7
RECON_SCENARIOS: Final[int] = 50  # seeds 1..50, random tickers and dates

# --- AI analyst (P11, Step 8) ------------------------------------------------------------

LLM_BASE_URL: Final[str] = "https://api.deepseek.com"  # OpenAI-compatible chat API
LLM_MODEL: Final[str] = "deepseek-flash"  # V4.1 Flash; reasoning is a request setting
LLM_REASONING_EFFORT: Final[str] = "high"
LLM_KEY_NAME: Final[str] = "DEEPSEEK_API_KEY"  # read from .env, never committed
LLM_MAX_TOKENS: Final[int] = 8000  # per response, reasoning included
LLM_TIMEOUT_SECONDS: Final[int] = 180
# Peak-hour list prices, USD per million tokens, read 2026-12-20 (off-peak is half).
LLM_PRICE_DATE: Final[date] = date(2026, 12, 20)
LLM_PRICES: Final[dict[str, float]] = {
    "input_cache_hit": 0.006,
    "input_cache_miss": 0.30,
    "output": 1.20,
}
ANALYST_MAX_TOOL_ROUNDS: Final[int] = 8
ANALYST_RETRIES: Final[int] = 1  # after a failed number check
TOOL_SIGNIFICANT_DIGITS: Final[int] = 6  # numbers in tool results
WHAT_IF_MAX_CHANGE: Final[float] = 0.25  # per asset, as a share of NAV
WHAT_IF_ZERO_TOLERANCE: Final[float] = 1e-12  # below zero beyond this is a short: refused
# A period may start this many days before the back-test ("2008" from 1 January) and is then
# measured from the first close; a start further back is an error, not a shorter answer.
PERIOD_START_GRACE_DAYS: Final[int] = 31
TOOL_TOP_CONTRIBUTORS: Final[int] = 3  # largest risk contributors listed by get_risk
VERIFY_YEARS: Final[tuple[int, int]] = (1900, 2100)  # plain whole numbers here read as years

# --- AI evaluation (P12, Step 9) -----------------------------------------------------------

EVAL_REPEATS: Final[int] = 3  # each question asked this many times per run
EVAL_FAITHFULNESS_SAMPLE: Final[int] = 10  # answers sampled for rating 1-5 (P12)
EVAL_SAMPLE_SEED: Final[int] = 9
EVAL_PIN_TOLERANCE: Final[float] = 1e-9  # live engine value vs pinned value, relative
# A live run fails if a metric moves this far the wrong way against the last stored run.
EVAL_MAX_DROP: Final[dict[str, float]] = {
    "pass_rate": 0.05,
    "numeric_accuracy": 0.05,
    "refusal_accuracy": 0.05,
}
EVAL_MAX_UNSUPPORTED_RISE: Final[float] = 0.02  # final unsupported-claim rate
ANSWERS_DIR: Final[str] = "answers"  # under data/, git-ignored: one JSON per answer
# The verdict line every answer ends with (P11): the conclusion in a form code can read.
VERDICTS: Final[tuple[str, ...]] = (
    "yes", "no", "beat 60/40", "trailed 60/40", "declined", "tool error", "answered",
)
# Token use is watched, not capped (P11): flagged at this multiple of the recent median.
USAGE_SPIKE_FACTOR: Final[float] = 2.0
USAGE_BASELINE_DAYS: Final[int] = 7  # days before the one checked
USAGE_MIN_BASELINE: Final[int] = 5  # answers needed before a median means anything

# --- Web app (P10, P11, Step 10) -----------------------------------------------------------

APP_DATA_DIR: Final[str] = "web/public/data"  # exported JSON the pages read
APP_DRAWDOWN_SAMPLE: Final[str] = "W-FRI"  # the deepest point of each week, for the charts
APP_FORBIDDEN_COLUMNS: Final[tuple[str, ...]] = ("close", "adj_close", "open", "high", "low",
                                                 "price", "volume")  # no vendor prices (P10)
APP_PAGE_BUDGET_SECONDS: Final[float] = 2.0  # every page loads within this (Step 10 spec)
# The one stored answer the PDF report shows (Step 12): short, and all its numbers traceable.
# The report prints how many of its repeats passed, next to the run's overall pass count.
REPORT_EXAMPLE_ID: Final[str] = "perf-drawdown"
# The answer the home page replays (redesign, Step 12): a real retried answer from the latest
# run, whose first draft held a number no tool returned. The export refuses an answer that was
# not retried, so the replay can only show a catch that happened.
HOME_REPLAY: Final[tuple[str, int]] = ("attr-asset-2020", 2)
# The public page about the live dashboard (P17): an answer that passed the checks in code and was
# still judged wrong, as (run, answer). The export refuses one that is not such a mistake.
DASHBOARD_MISTAKE: Final[tuple[str, str]] = ("desk-fresh-20261229-122501-65619e6",
                                             "fresh-exposure-1.1")
# What came before each scored run, shown beside it: scores after a change are not like-for-like.
_AFTER_FIRST: Final[str] = "After a fix written from the first run"
_AFTER_VERDICT: Final[str] = "After a repair for missing verdict lines; no question was new"
DASHBOARD_RUNS: Final[dict[str, str]] = {
    "desk-20261228-165147-456cb0f": "First run",
    "desk-20261228-172252-c2492d9": _AFTER_FIRST,
    "desk-20261229-122505-65619e6": _AFTER_VERDICT,
    "desk-fresh-20261228-172151-c2492d9": _AFTER_FIRST + "; questions new to the agent",
    "desk-fresh-20261229-122501-65619e6": _AFTER_VERDICT,
}
# The reading run the project summary quotes (P10, Step 23), from build journal 16: headlines
# found, stories read by the model, those that could move a market, seconds and US dollars.
SUMMARY_NEWS_RUN: Final[dict[str, str | int | float]] = {
    "date": "2026-12-28", "found": 45_696, "read": 878, "could_move": 17,
    "seconds": 18.5, "cost": 0.1007}
REPO_URL: Final[str] = "https://github.com/ambekarhrush/principles-lab"  # public repository
ASK_MAX_CHARS: Final[int] = 500  # longest question the endpoint accepts (local `make api`)
ASK_RATE_LIMIT: Final[int] = 10  # questions per visitor per window
ASK_RATE_WINDOW_SECONDS: Final[int] = 3600
# Browser origins allowed to call the endpoint; the deployed site's address is added at deploy.
ASK_ALLOWED_ORIGINS: Final[tuple[str, ...]] = ("http://localhost:3000", "http://127.0.0.1:3000")

# --- Morning brief (P1, P10, P11, Step 11) -------------------------------------------------
# Each weekday a scheduled job refreshes the data, reruns validation and the engines, and the
# analyst writes a short brief from a fixed set of tool calls. A brief whose numbers fail the
# check (after ANALYST_RETRIES) is replaced by a facts-only brief written by code, labelled so.

BRIEF_DIR: Final[str] = "briefs"  # dated briefs and the run log, committed by the job
BRIEF_STRATEGY: Final[str] = "environment_risk_parity"  # the portfolio briefed, against 60/40
BRIEF_MAX_WORDS: Final[int] = 180  # a written brief longer than this fails its check
BRIEF_RISK_CHANGE_DAYS: Final[int] = 5  # trading days back for "what changed risk"
BRIEF_MAX_COST_USD: Final[float] = 0.05  # a brief costing more fails the run, to be looked at
BRIEF_ARCHIVE_FULL: Final[int] = 20  # newest briefs exported with their tool calls
# Weekdays 11:30 UTC (Tue-Sat, after each US close is published); the workflow must match.
BRIEF_CRON: Final[str] = "30 11 * * 2-6"

# --- Document retrieval (P11, P12, Step 12) ---------------------------------------------------
# The analyst's search_docs tool retrieves passages from the project's own method documents for
# "why" and "how" questions the number tools cannot answer. Keyword (BM25) and embedding
# rankings are merged by reciprocal-rank fusion. Fixed before the retrieval evaluation's first
# run; a change after seeing results is logged in PRINCIPLES.md's change log.

RAG_SOURCES: Final[tuple[str, ...]] = ("PRINCIPLES.md", "METHODOLOGY.md", "docs/DATA.md")
RAG_INDEX_DIR: Final[str] = "reports/rag"  # the built index, stamped with the sources' hash
RAG_CHUNK_WORDS: Final[int] = 220  # a section longer than this is split at paragraph breaks
RAG_TOP_K: Final[int] = 4  # passages returned per search
RAG_EMBED_MODEL: Final[str] = "BAAI/bge-small-en-v1.5"  # local ONNX model via fastembed; no API
RAG_BM25_K1: Final[float] = 1.5  # standard BM25 term-frequency saturation
RAG_BM25_B: Final[float] = 0.75  # standard BM25 length normalisation
RAG_RRF_K: Final[int] = 60  # reciprocal-rank fusion constant (Cormack et al., 2009)
RAG_MAX_QUERY_CHARS: Final[int] = 300  # a longer query is refused by the tool
# Not indexed: the change log records results and history; results come from the number tools.
RAG_EXCLUDE_SECTIONS: Final[tuple[str, ...]] = ("Change log",)
# A number quoted from a passage counts only if the passage sentence it sits in shares at least
# this many content words with the answer's sentence (Step 12 review: a bare numeral anywhere in
# a long passage used to support any count).
RAG_CONTEXT_MIN_SHARED: Final[int] = 2

# --- Data sources and validation (P1, P2) ---------------------------------------------

DATA_START: Final[date] = date(2000, 1, 1)
TIINGO_URL: Final[str] = "https://api.tiingo.com/tiingo/daily/{ticker}/prices"
FRED_URL: Final[str] = "https://api.stlouisfed.org/fred/series/observations"
FRED_PAGE_SIZE: Final[int] = 100_000
HTTP_TIMEOUT_SECONDS: Final[int] = 60

# Series that drive decisions are pulled with every vintage; the rest as currently published.
VINTAGE_SERIES: Final[tuple[str, ...]] = (GROWTH_SERIES, INFLATION_SERIES)
LATEST_SERIES: Final[tuple[str, ...]] = (
    "T10YIE",
    "DTB3",
    "EFFR",
    "SOFR",
    "DGS10",
    "DFII10",
    "DTWEXBGS",
    "BAA10Y",  # credit spread; FRED keeps only three years of the ICE BofA HY spread
)

OUTLIER_SIGMAS: Final[float] = 8.0
OUTLIER_WINDOW_DAYS: Final[int] = 252
OUTLIER_MIN_OBSERVATIONS: Final[int] = 60
STALE_PRICE_DAYS: Final[int] = 3  # identical closes in a row
# A T-bill fund can close unchanged for days when rates are near zero; that is not stale.
STALE_CHECK_EXEMPT: Final[tuple[str, ...]] = (CASH_ASSET,)
PRICE_COVERAGE_GRACE_DAYS: Final[int] = 7  # first price may fall this many days after start

# Each macro series must have values from this date; None means "any values at all".
MACRO_REQUIRED_FROM: Final[dict[str, date | None]] = {
    GROWTH_SERIES: BACKTEST_START,
    INFLATION_SERIES: BACKTEST_START,
    "T10YIE": BACKTEST_START,
    "DTB3": BACKTEST_START,
    "EFFR": BACKTEST_START,
    "SOFR": None,  # starts April 2018; EFFR covers financing before then
    "DGS10": BACKTEST_START,
    "DFII10": BACKTEST_START,
    "DTWEXBGS": BACKTEST_START,
    "BAA10Y": BACKTEST_START,
}
SECOND_SOURCE_TOLERANCE: Final[float] = 0.005

# First-release CFNAI-MA3 before ALFRED's vintages begin (2011-05-23), from release PDFs.
CFNAI_ARCHIVE_URL: Final[str] = (
    "https://www.chicagofed.org/-/media/publications/cfnai/{year}/cfnai-{month}{year}-pdf.pdf"
)
CFNAI_ARCHIVE_FIRST: Final[tuple[int, int]] = (2007, 1)
CFNAI_ARCHIVE_LAST: Final[tuple[int, int]] = (2011, 5)  # overlaps ALFRED's first vintage
CFNAI_ARCHIVE_FILE: Final[str] = "reference/cfnai_ma3_releases.csv"  # under data/
CFNAI_ARCHIVE_TOLERANCE: Final[float] = 0.005  # releases print two decimals

# Critical findings that have been investigated: (rule, ticker or series, date, reason).
KNOWN_EXCEPTIONS: Final[tuple[tuple[str, str, date | None, str], ...]] = ()

# --- Live portfolio (P13, Step D1) ----------------------------------------------------------
# The dashboard's one portfolio: invented, 36 holdings, $100m at the start date. Approved by
# Hrush in docs/triage/INPUTS.md. Listed holdings use real prices; private holdings and
# derivative contracts have invented terms valued from real market levels. Rates are decimals.

LIVE_NAV: Final[float] = 100_000_000.0  # at the start date; it moves with markets after that
LIVE_START: Final[date] = date(2026, 12, 23)  # units are set at this day's close
LIVE_REPORTED: Final[date] = date(2026, 9, 30)  # last funding round and last fund report
LIVE_EXPIRY: Final[date] = date(2027, 6, 23)  # the options and the rupee hedge
LIVE_HISTORY_START: Final[date] = date(2016, 12, 18)  # ten years, for the shocks (P15)
LIVE_DIR: Final[str] = "live"  # under data/, git-ignored: vendor prices stay out of Git
LIVE_DOWNLOAD_WORKERS: Final[int] = 4
DAYS_PER_YEAR: Final[float] = 365.25

# Market levels the starting terms were set from (FRED), as published on 2026-12-26. Fixed
# here so a later revision cannot change the units.
LIVE_LEVELS_AT_START: Final[dict[str, float]] = {
    "DGS10": 0.0502,  # US 10-year yield
    "DGS5": 0.0486,  # US 5-year yield
    "DTB3": 0.0434,  # US 3-month bill
    "SOFR": 0.0419,  # overnight rate
    "BAA10Y": 0.0158,  # BAA corporate yield over the 10-year
    "T10YIE": 0.0217,  # 10-year breakeven inflation
    "VIXCLS": 0.1568,  # S&P 500 implied volatility
    "GVZCLS": 0.2696,  # gold implied volatility
    "INDIRLTLT01STM": 0.0728,  # India 10-year yield, monthly
    "SP500": 7378.44,  # index level
    "DEXINUS": 92.31,  # rupees per dollar
    "DTWEXBGS": 125.8799,  # broad dollar index
}
LIVE_NOT_PERCENT: Final[tuple[str, ...]] = ("SP500", "DEXINUS", "DTWEXBGS")
LIVE_LEVEL_NAMES: Final[dict[str, str]] = {
    "DGS10": "US 10-year yield",
    "DGS5": "US 5-year yield",
    "DTB3": "US 3-month bill rate",
    "SOFR": "Overnight rate (SOFR)",
    "BAA10Y": "Corporate credit spread",
    "T10YIE": "Expected inflation (10-year)",
    "VIXCLS": "S&P 500 implied volatility",
    "GVZCLS": "Gold implied volatility",
    "INDIRLTLT01STM": "India 10-year yield",
    "SP500": "S&P 500",
    "DEXINUS": "Rupees per dollar",
    "DTWEXBGS": "Broad dollar index",
}
# A level older than this is reported as stale; India's yield is monthly and published late.
LIVE_MAX_AGE_DAYS: Final[int] = 10
LIVE_MAX_PRICE_AGE_DAYS: Final[int] = 5  # covers a long holiday weekend
LIVE_MAX_AGE_EXCEPTIONS: Final[dict[str, int]] = {"INDIRLTLT01STM": 100}
# From a headline to a shock (P14, P15, Step D3). A driver is measured by one market input: a
# ticker, or a FRED series. id: (name, input, what "up" means, what "down" means).
LIVE_DRIVERS: Final[dict[str, tuple[str, str, str, str]]] = {
    "rates": ("Interest rates", "DGS10", "Interest rates rise", "Interest rates fall"),
    "inflation": ("Inflation", "T10YIE", "Expected inflation rises", "Expected inflation falls"),
    "credit": ("Credit", "BAA10Y", "Credit spreads widen", "Credit spreads narrow"),
    "equities": ("Equities", "SPY", "US shares rise", "US shares fall"),
    "emerging": ("Emerging markets", "EEM", "Emerging-market shares rise",
                 "Emerging-market shares fall"),
    "commodities": ("Oil and commodities", "DBC", "Commodity prices rise",
                    "Commodity prices fall"),
    "gold": ("Gold", "GLD", "Gold rises", "Gold falls"),
    "dollar": ("Dollar", "DTWEXBGS", "The dollar strengthens", "The dollar weakens"),
    "india": ("India", "INDA", "Indian shares rise", "Indian shares fall"),
    "china": ("China", "MCHI", "Chinese shares rise", "Chinese shares fall"),
    "property": ("Property", "VNQ", "Property shares rise", "Property shares fall"),
    "technology": ("Technology", "XLK", "Technology shares rise", "Technology shares fall"),
    "crypto": ("Crypto", "IBIT", "Bitcoin rises", "Bitcoin falls"),
}
# The driver "company" uses the company's own share. Only these can be matched to a holding.
LIVE_COMPANIES: Final[dict[str, str]] = {"MSFT": "Microsoft", "JPM": "JPMorgan", "NVDA": "Nvidia"}
LIVE_MAX_DRIVERS: Final[int] = 2  # a headline moves at most this many
LIVE_SHOCK_PERCENTILES: Final[tuple[float, float, float]] = (0.50, 0.90, 0.99)  # severity 1, 2, 3
LIVE_SHOCK_YEARS: Final[int] = 10  # of daily moves
LIVE_LINK_WEEKS: Final[int] = 156
LIVE_LINK_MIN_WEEKS: Final[int] = 104  # with less history than this, a link is zero
LIVE_LINK_MIN_T: Final[float] = 2.0  # a link less reliable than this is zero
LIVE_UNLINKED: Final[tuple[str, ...]] = ("INDIRLTLT01STM",)  # monthly, so no weekly link exists
LIVE_PROPERTY_PASS_THROUGH: Final[float] = 0.5  # of a property-share move, for buildings (assumed)
LIVE_NEWS_HALF_LIFE_HOURS: Final[float] = 12.0  # assumed
LIVE_EFFECT_MIN: Final[float] = 0.50  # dollars: smaller effects are left out, of the net too

# Real headlines (P14, P16, Step D4).
NEWS_URL: Final[str] = "https://data.gdeltproject.org/gdeltv2/{name}"
NEWS_LATEST: Final[str] = "lastupdate.txt"  # names the newest file
NEWS_FILE: Final[str] = "{stamp}.gkg.csv.zip"
NEWS_FILE_MINUTES: Final[int] = 15
NEWS_HOURS: Final[int] = 24  # older stories are dropped
NEWS_REFRESH_FILES: Final[int] = 8  # the most a click fetches; `make news` fetches every one
NEWS_FETCH_WORKERS: Final[int] = 4
NEWS_MAX_BYTES: Final[int] = 100_000_000  # per file, unzipped: a larger one is refused
NEWS_MIN_WORDS: Final[int] = 4  # a shorter title says too little to read
NEWS_MAX_CHARS: Final[int] = 300  # a longer title is cut
NEWS_RAW_CHARS: Final[int] = 1_000  # cut to this before cleaning, which is slow on huge titles
NEWS_CLOSE: Final[float] = 0.60  # cosine similarity to an example below: less is dropped
NEWS_SAME: Final[float] = 0.90  # cosine similarity between titles: this or more is one story
NEWS_PER_FILE: Final[int] = 40  # the most stories read from one file
NEWS_SHOWN: Final[int] = 30  # ranked stories listed
READ_WORKERS: Final[int] = 32  # requests to the model at once
READ_SAVE_EVERY: Final[int] = 160  # stories: a crash loses at most this many paid readings
READ_RETRIES: Final[int] = 1  # after a record that breaks the rules
READ_MAX_TOKENS: Final[int] = 400
READ_TIMEOUT_SECONDS: Final[int] = 30
# What a relevant title looks like. Invented, in both directions where that is natural.
NEWS_EXAMPLES: Final[dict[str, tuple[str, ...]]] = {
    "rates": ("Fed raises interest rates by a quarter point",
              "Treasury yields fall after weak jobs report"),
    "inflation": ("US consumer prices rise more than expected",
                  "Inflation cools to lowest level in two years"),
    "credit": ("Corporate bond spreads widen as defaults climb",
               "Major lender files for bankruptcy"),
    "equities": ("Wall Street tumbles as investors sell stocks",
                 "S&P 500 closes at record high"),
    "emerging": ("Emerging market stocks and currencies slide",
                 "Investors return to emerging markets"),
    "commodities": ("Oil prices jump after OPEC cuts output", "Crude falls as supply rises"),
    "gold": ("Gold hits record high on safe haven demand", "Gold prices slip as dollar firms"),
    "dollar": ("Dollar strengthens against major currencies", "Dollar slides to three-month low"),
    "india": ("Sensex and Nifty end lower as banks drag",
              "RBI cuts repo rate to support Indian economy"),
    "china": ("China unveils stimulus to support slowing economy",
              "Chinese stocks fall on new US tariffs"),
    "property": ("Commercial property values fall as office vacancies rise",
                 "Home sales drop as mortgage rates climb"),
    "technology": ("Chip stocks slide on export curbs", "Tech shares rally on strong AI demand"),
    "crypto": ("Bitcoin plunges below key level", "Bitcoin surges on ETF inflows"),
    "company": ("Microsoft beats earnings expectations",
                "JPMorgan reports rise in quarterly profit",
                "Nvidia shares drop after revenue forecast"),
}

# The dashboard (P13, P17, Step D2). Weight changes are paid from or into this holding.
LIVE_CASH_HOLDING: Final[str] = "tbills"
LIVE_QUOTES_URL: Final[str] = "https://api.tiingo.com/iex/?tickers={tickers}"
LIVE_QUOTES_TIMEZONE: Final[str] = "America/New_York"  # a quote belongs to this zone's date
LIVE_QUOTES_MIN_SECONDS: Final[int] = 60  # sooner than this, the prices on screen are reused
LIVE_QUOTES_TOLERANCE: Final[float] = 0.001  # quote's previous close against our saved close
# A move this large is a split until the full download says otherwise (3-for-2 is -33%).
LIVE_QUOTES_MAX_MOVE: Final[float] = 0.30
LIVE_DIVIDEND_MIN: Final[float] = 1e-5  # a smaller gap from the adjusted price is its rounding
LIVE_BOOK_TOLERANCE: Final[float] = 0.01  # dollars: the most any check on the portfolio may be off
LIVE_RUNS_KEPT: Final[int] = 20  # recent run records held in memory
LIVE_METHODS: Final[dict[str, tuple[str, str]]] = {  # method: (name shown, confidence)
    "market": ("Market price", "high"),
    "cash_flows": ("Discounted cash flows", "medium"),
    "property": ("Property income ÷ required yield", "medium"),
    "company": ("Profit × comparable multiple", "low"),
    "round": ("Last funding round, adjusted", "low"),
    "fund": ("Last reported fund value, adjusted", "low"),
    "formula": ("Standard pricing formula", "medium"),
}
# The live portfolio's agent (P11, Step D5). It shares ASK_MAX_CHARS and ANALYST_RETRIES.
LIVE_ASK_SECONDS: Final[float] = 20.0  # for the whole question, then it is given up
LIVE_ASK_TOOL_ROUNDS: Final[int] = 6  # then it must answer from what it has
LIVE_ASK_VERDICT_RETRIES: Final[int] = 1  # requests for the verdict line alone, if it is missing
LIVE_ASK_VERDICT_SECONDS: Final[float] = 5.0  # the checked answer waits no longer for it
LIVE_ASK_HISTORY: Final[int] = 3  # earlier questions and answers sent with a new one
LIVE_ASK_KEPT: Final[int] = 20  # answers held in memory for follow-up questions
LIVE_ASK_QUOTE_WORDS: Final[int] = 4  # a quote this long must be word for word
LIVE_ASK_VERDICTS: Final[tuple[str, ...]] = ("yes", "no", "answered", "declined", "tool error")
LIVE_TOOL_EFFECTS: Final[int] = 10  # holdings listed for one headline or shock; the rest are summed
LIVE_SEARCH_TOP_K: Final[int] = 6  # headlines returned by one search
LIVE_TOOLS_URL: Final[str] = "http://localhost:8000/live/tools"  # where the MCP server finds them
# The demo that also works without a connection (P17, Step D7).
LIVE_HTTP_SECONDS: Final[float] = 10.0  # a price or news server silent this long is given up
MODEL_DIR: Final[str] = "models"  # under data/, git-ignored: the default is a folder macOS clears
DEMO_DIR: Final[str] = "pack"  # under data/live/, git-ignored: it holds prices and headlines
DEMO_PORTS: Final[tuple[int, ...]] = (8000, 3000)  # the server and the page
DEMO_EDIT: Final[tuple[str, float]] = ("sp500_put", 0.015)  # the change the demo makes
# Asked once each when the pack is made: on the opening screen, and after the edit.
DEMO_QUESTIONS: Final[dict[str, tuple[str, ...]]] = {
    "opening": ("Why is the top story first?", "Which holdings are valued on invented terms?"),
    "edited": ("What did my last change do?", "Why is the top story first?",
               "Which holdings are valued on invented terms?"),
}
# Evaluating the live portfolio's two models (P12, Step D6). Set before any scoring.
LIVE_EVAL_DAYS: Final[dict[str, tuple[date, ...]]] = {  # trading days not used in development
    "development": tuple(date(2026, 12, d) for d in range(7, 12)),
    "held_out": tuple(date(2026, 12, d) for d in range(14, 19)),
}
LIVE_EVAL_FILES_PER_DAY: Final[int] = 6  # GDELT files drawn at random from each day
LIVE_EVAL_SEED: Final[int] = 20261228
# Headlines drawn from each group, for each half. Closeness is the free filter's own score. Those
# that matter are rare, so the closest are drawn more often and every result is weighted back.
LIVE_EVAL_READ: Final[tuple[tuple[str, float, float, int], ...]] = (  # name, from, below, drawn
    ("closest", 0.70, 1.01, 100), ("middle", 0.65, 0.70, 50), ("edge", 0.60, 0.65, 50),
)
LIVE_EVAL_UNREAD: Final[tuple[tuple[str, float, float, int], ...]] = (
    ("near miss", 0.55, 0.60, 50), ("far", -1.01, 0.55, 50),
)
LIVE_EVAL_OVER_CAP: Final[int] = 20  # drawn from stories close enough, but beyond a file's cap
LIVE_EVAL_IMPORTANT: Final[int] = 2  # severity from which missing a headline matters most
LIVE_EVAL_BOOTSTRAPS: Final[int] = 2000  # resamples behind each 95% range
LIVE_EVAL_PER_CATEGORY: Final[int] = 5  # questions in each category of the agent's set
LIVE_EVAL_FRESH_PER_CATEGORY: Final[int] = 3  # and of the new set for its retest
LIVE_EVAL_MORE_TRIES: Final[int] = 3  # times failed requests are sent again before a run stops
LIVE_EVAL_WAIT_SECONDS: Final[int] = 10  # before each of those, so a short outage can pass
LIVE_EVAL_WORKERS: Final[int] = 6  # agents answering at once, each with its own memory
ASSET_CLASSES: Final[tuple[str, ...]] = (
    "Public equity", "Bonds", "Real estate", "Private equity", "Commodities",
    "Private credit", "Cash", "Infrastructure", "Crypto", "Derivatives",
)

# (id, name, asset class, target weight, method, terms)
LIVE_HOLDINGS: Final[tuple[tuple[str, str, str, float, str, dict], ...]] = (
    ("sp500", "S&P 500", "Public equity", 0.06, "market", {"ticker": "SPY"}),
    ("developed", "Developed markets", "Public equity", 0.04, "market", {"ticker": "EFA"}),
    ("emerging", "Emerging markets", "Public equity", 0.04, "market", {"ticker": "EEM"}),
    ("india_equity", "India", "Public equity", 0.03, "market", {"ticker": "INDA"}),
    ("china_equity", "China", "Public equity", 0.02, "market", {"ticker": "MCHI"}),
    ("microsoft", "Microsoft", "Public equity", 0.02, "market", {"ticker": "MSFT"}),
    ("jpmorgan", "JPMorgan", "Public equity", 0.015, "market", {"ticker": "JPM"}),
    ("us_energy", "US energy", "Public equity", 0.015, "market", {"ticker": "XLE"}),
    ("treasury_mid", "Treasuries 7–10 year", "Bonds", 0.04, "market", {"ticker": "IEF"}),
    ("treasury_long", "Treasuries 20+ year", "Bonds", 0.04, "market", {"ticker": "TLT"}),
    ("inflation_linked", "Inflation-linked Treasuries", "Bonds", 0.05, "market",
     {"ticker": "TIP"}),
    ("corporate", "Corporate bonds", "Bonds", 0.02, "market", {"ticker": "LQD"}),
    ("emerging_debt", "Emerging-market dollar bonds", "Bonds", 0.02, "market",
     {"ticker": "EMB"}),
    ("india_bond", "Indian government bond", "Bonds", 0.03, "cash_flows",
     {"kind": "rupee_bond", "coupon": 0.07, "years": 10}),
    ("office", "New York office", "Real estate", 0.04, "property",
     {"income": 260_000.0, "required_yield": 0.065}),
    ("warehouses", "Texas warehouses", "Real estate", 0.04, "property",
     {"income": 236_000.0, "required_yield": 0.059}),
    ("apartments", "Florida apartments", "Real estate", 0.04, "property",
     {"income": 224_000.0, "required_yield": 0.056}),
    ("listed_property", "Listed property fund", "Real estate", 0.02, "market",
     {"ticker": "VNQ"}),
    ("software", "Healthcare software company", "Private equity", 0.04, "company",
     {"profit": 20e6, "multiple": 14.0, "peer": "XLK", "discount": 0.25, "debt": 50e6,
      "stake": 0.025}),
    ("industrial", "Industrial company", "Private equity", 0.04, "company",
     {"profit": 25e6, "multiple": 8.0, "peer": "SPY", "discount": 0.20, "debt": 60e6,
      "stake": 0.04}),
    ("startup", "AI startup", "Private equity", 0.02, "round",
     {"round_value": 500e6, "stake": 0.004, "index": "XLK", "beta": 1.5}),
    ("buyout", "Buyout fund", "Private equity", 0.04, "fund",
     {"reported": 4e6, "index": "SPY", "beta": 1.3}),
    ("gold", "Gold", "Commodities", 0.06, "market", {"ticker": "GLD"}),
    ("commodities", "Broad commodities", "Commodities", 0.03, "market", {"ticker": "DBC"}),
    ("copper", "Copper miners", "Commodities", 0.01, "market", {"ticker": "COPX"}),
    ("company_loan", "Senior company loan", "Private credit", 0.04, "cash_flows",
     {"kind": "floating_loan", "face": 4e6, "spread": 0.055, "years": 5, "credit_beta": 3.0}),
    ("property_loan", "Property loan", "Private credit", 0.02, "cash_flows",
     {"kind": "fixed_loan", "face": 2e6, "coupon": 0.08, "years": 3, "credit_beta": 2.0}),
    ("tbills", "T-bills", "Cash", 0.05, "market", {"ticker": "BIL"}),
    ("solar", "Solar farm", "Infrastructure", 0.02, "cash_flows",
     {"kind": "project", "payment": 203_700.0, "growth": 0.0, "years": 20,
      "discount_rate": 0.08, "inflation_linked": False}),
    ("toll_road", "Toll road", "Infrastructure", 0.02, "cash_flows",
     {"kind": "project", "payment": 158_100.0, "growth": 0.025, "years": 25,
      "discount_rate": 0.085, "inflation_linked": True}),
    ("bitcoin", "Bitcoin", "Crypto", 0.015, "market", {"ticker": "IBIT"}),
    ("ether", "Ether", "Crypto", 0.005, "market", {"ticker": "ETHA"}),
    ("sp500_put", "S&P 500 put", "Derivatives", 0.003, "formula",
     {"kind": "put", "strike": 7000.0, "vol_premium": 0.0232, "dividend_yield": 0.012}),
    ("gold_call", "Gold call", "Derivatives", 0.002, "formula",
     {"kind": "gold_call", "strike_ratio": 1.05}),
    ("rate_swap", "Interest rate swap", "Derivatives", 0.003, "formula",
     {"kind": "pay_fixed_swap", "notional": 10e6, "fixed": 0.0387, "years": 5,
      "swap_spread": -0.0031}),
    ("rupee_hedge", "Rupee hedge", "Derivatives", 0.002, "formula",
     {"kind": "rupee_forward", "notional": 6e6, "strike": 90.13, "rupee_rate": 0.065}),
)
# Private assets reprice slowly: this share of a move in the 10-year yield reaches the required
# yield of a building and the discount rate of a project (assumed, P15).
LIVE_RATE_PASS_THROUGH: Final[float] = 0.5
# Modelled in advance so they can be added live.
LIVE_CANDIDATES: Final[dict[str, tuple[str, str]]] = {
    "EWJ": ("Japan", "Public equity"),
    "VGK": ("Europe", "Public equity"),
    "EWZ": ("Brazil", "Public equity"),
    "NVDA": ("Nvidia", "Public equity"),
    "XLV": ("US healthcare", "Public equity"),
    "XLK": ("US technology", "Public equity"),
    "HYG": ("High-yield bonds", "Bonds"),
    "SLV": ("Silver", "Commodities"),
    "KRE": ("US regional banks", "Public equity"),
    "USO": ("Oil", "Commodities"),
}

# --- Benchmark ----------------------------------------------------------------------

BENCHMARK_WEIGHTS: Final[dict[str, float]] = {"SPY": 0.60, "IEF": 0.40}


def environments_for(ticker: str) -> tuple[str, ...]:
    """Return the environment baskets an asset belongs to (P4)."""
    return tuple(env for env, assets in ENVIRONMENT_MAP.items() if ticker in assets)
