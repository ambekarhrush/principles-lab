"""Performance metrics for a net asset value (NAV) series (P9).

Conventions (CLAUDE.md): simple daily returns, geometric compounding over time, 252 trading
days a year for volatility, calendar years of 365.25 days for compound growth. Excess
returns are over the risk-free rate accrued for the same day (`plab.backtest.accrual`).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from plab import config
from plab.regimes import monthly_returns

DAYS_PER_YEAR = 365.25
ROOT_YEAR = math.sqrt(config.TRADING_DAYS_PER_YEAR)


def daily_returns(nav: pd.Series) -> pd.Series:
    return nav.pct_change(fill_method=None).iloc[1:]


def cagr(nav: pd.Series) -> float:
    """Compound annual growth rate between the first and last value, in calendar years."""
    years = (nav.index[-1] - nav.index[0]).days / DAYS_PER_YEAR
    return float((nav.iloc[-1] / nav.iloc[0]) ** (1 / years) - 1)


def annual_volatility(returns: pd.Series) -> float:
    """Sample standard deviation of daily returns, times the square root of 252."""
    return float(returns.std(ddof=1) * ROOT_YEAR)


def sharpe(returns: pd.Series, risk_free: pd.Series) -> float:
    """Annualised mean excess return over annualised volatility of excess return."""
    excess = returns - risk_free.reindex(returns.index)
    return float(excess.mean() * config.TRADING_DAYS_PER_YEAR / (excess.std(ddof=1) * ROOT_YEAR))


def sortino(returns: pd.Series, risk_free: pd.Series) -> float:
    """As Sharpe, but dividing by downside deviation: the root mean square of the negative
    excess returns, with every day counted in the mean (positive days count as zero)."""
    excess = returns - risk_free.reindex(returns.index)
    downside = math.sqrt((excess.clip(upper=0.0) ** 2).mean())
    return float(excess.mean() * config.TRADING_DAYS_PER_YEAR / (downside * ROOT_YEAR))


def drawdowns(nav: pd.Series) -> pd.Series:
    """Fall from the running peak, as a fraction of the peak (zero or negative)."""
    return nav / nav.cummax() - 1


def max_drawdown(nav: pd.Series) -> dict:
    """The deepest drawdown: depth, the peak before it, its trough, and the first day NAV
    is back at or above that peak (None if it has not recovered)."""
    path = drawdowns(nav)
    trough = path.idxmin()
    peak = nav.loc[:trough].idxmax()
    after = nav.loc[trough:]
    recovered = after[after >= nav.loc[peak]]
    return {
        "depth": float(path.loc[trough]),
        "peak": str(peak.date()),
        "trough": str(trough.date()),
        "recovery": str(recovered.index[0].date()) if len(recovered) else None,
    }


def calmar(growth: float, depth: float) -> float:
    """CAGR divided by the size of the maximum drawdown; undefined with no drawdown."""
    return growth / abs(depth) if depth < 0 else float("nan")


def _window(nav: pd.Series, start, end) -> pd.Series:
    """NAV from the last close before `start` to the last close on or before `end`."""
    before = nav.loc[: pd.Timestamp(start) - pd.Timedelta(days=1)]
    base = before.index[-1] if len(before) else nav.index[0]
    return nav.loc[base : pd.Timestamp(end)]


def window_return(nav: pd.Series, start, end) -> float:
    path = _window(nav, start, end)
    return float(path.iloc[-1] / path.iloc[0] - 1)


def window_drawdown(nav: pd.Series, start, end) -> float:
    return float(drawdowns(_window(nav, start, end)).min())


def hit_rate(monthly: pd.Series) -> float:
    """Share of months with a positive return; a flat month is not a hit."""
    return float((monthly > 0).mean())


def calendar_year_returns(nav: pd.Series) -> pd.Series:
    """Return in each calendar year, from the previous year-end (or the start) to its last
    close. A year whose only value is the starting one has no return and is left out."""
    year_end = nav.groupby(nav.index.year).last()
    previous = year_end.shift(1)
    previous.iloc[0] = nav.iloc[0]
    returns = year_end / previous - 1
    first_year = nav[nav.index.year == nav.index[0].year]
    return returns.iloc[1:] if len(first_year) == 1 else returns


def monthly_from_nav(nav: pd.Series) -> pd.Series:
    """Month-end to month-end returns; an unfinished final month is dropped.

    Uses `plab.regimes.monthly_returns`, so months line up with the regime labels.
    """
    return monthly_returns(nav.to_frame("nav"))["nav"]


def perf_summary(nav: pd.Series, risk_free: pd.Series) -> dict:
    """CAGR, volatility, Sharpe, Sortino, maximum drawdown, Calmar and monthly hit rate."""
    returns = daily_returns(nav)
    growth = cagr(nav)
    worst = max_drawdown(nav)
    monthly = monthly_from_nav(nav)
    return {
        "start": str(nav.index[0].date()),
        "end": str(nav.index[-1].date()),
        "total_return": float(nav.iloc[-1] / nav.iloc[0] - 1),
        "cagr": growth,
        "volatility": annual_volatility(returns),
        "sharpe": sharpe(returns, risk_free),
        "sortino": sortino(returns, risk_free),
        "max_drawdown": worst,
        "calmar": calmar(growth, worst["depth"]),
        "hit_rate": hit_rate(monthly),
        "months": int(len(monthly)),
        "worst_month": float(monthly.min()) if len(monthly) else np.nan,
        "best_month": float(monthly.max()) if len(monthly) else np.nan,
    }
