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
PUBLICATION_LAG_MONTHS: Final[int] = 1

# --- Risk estimation (P6) ------------------------------------------------------------

COVARIANCE_WINDOW_DAYS: Final[int] = 756  # about three years of trading days
EWMA_LAMBDA: Final[float] = 0.94
TRADING_DAYS_PER_YEAR: Final[int] = 252

# --- Volatility target and leverage (P7) ------------------------------------------------

VOL_TARGET: Final[float] = 0.10
MAX_GROSS_LEVERAGE: Final[float] = 2.0
FINANCING_SPREAD: Final[float] = 0.005

# --- Rebalancing and costs (P8) ----------------------------------------------------------

REBALANCE_BAND: Final[float] = 0.025
TRANSACTION_COST_ONE_WAY: Final[float] = 0.0005

# --- Back-test (P9) -------------------------------------------------------------------

BACKTEST_START: Final[date] = date(2008, 1, 1)
STRESS_PERIODS: Final[dict[str, tuple[date, date]]] = {
    "gfc_2008": (date(2008, 9, 1), date(2009, 3, 31)),
    "covid_2020": (date(2020, 2, 19), date(2020, 3, 23)),
    "inflation_2022": (date(2022, 1, 1), date(2022, 12, 31)),
}

# --- Reconciliation tolerances (P10) ----------------------------------------------------

WEIGHT_SUM_TOLERANCE: Final[float] = 0.0001
RISK_CONTRIB_TOLERANCE: Final[float] = 0.0001
ATTRIBUTION_TOLERANCE: Final[float] = 0.00005  # 0.5 basis points

# --- Benchmark ----------------------------------------------------------------------

BENCHMARK_WEIGHTS: Final[dict[str, float]] = {"SPY": 0.60, "IEF": 0.40}


def environments_for(ticker: str) -> tuple[str, ...]:
    """Return the environment baskets an asset belongs to (P4)."""
    return tuple(env for env, assets in ENVIRONMENT_MAP.items() if ticker in assets)
