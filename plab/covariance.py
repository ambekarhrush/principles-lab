"""Covariance estimation shared by construction and risk (P6).

Returns are daily simple returns. A window holds only data up to the estimation date, only
assets with at least a year of history, and only days every included asset has a return.
Shrinkage is toward constant correlation, so each asset keeps its own volatility.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from plab import config


@dataclass(frozen=True)
class Window:
    returns: pd.DataFrame  # days x included assets, no missing values
    included: tuple[str, ...]
    excluded: tuple[str, ...]  # too little history on the estimation date


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change(fill_method=None)


def estimation_window(returns: pd.DataFrame, date: pd.Timestamp, assets: list[str]) -> Window:
    """Returns up to and including `date` for assets with enough history (P6)."""
    known = returns.loc[:date, [a for a in assets if a in returns]]
    history = known.notna().sum()
    included = tuple(a for a in assets if history.get(a, 0) >= config.MIN_HISTORY_DAYS)
    excluded = tuple(a for a in assets if a not in included)
    # Validated prices have no gaps after an asset's first price (P1), so dropping rows
    # with any missing value leaves the days every included asset shares.
    shared = known[list(included)].dropna(how="any").tail(config.COVARIANCE_WINDOW_DAYS)
    return Window(shared, included, excluded)


def ledoit_wolf(returns: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Annualised covariance shrunk toward constant correlation (Ledoit and Wolf, 2003).

    S is the sample covariance (dividing by T). The target F keeps each variance and sets
    every correlation to the average sample correlation r. The intensity d is chosen to
    minimise expected error, estimated from the data:

        pi    = sum over i, j of the variance of the sample covariance s_ij
        rho   = the part of pi that the target shares with S
        gamma = squared distance between F and S
        d     = clip((pi - rho) / gamma / T, 0, 1),  result = d F + (1 - d) S
    """
    x = returns.to_numpy(dtype=float)
    t, n = x.shape
    x = x - x.mean(axis=0)
    sample = x.T @ x / t
    var = np.diag(sample)
    std = np.sqrt(var)
    r_bar = (np.sum(sample / np.outer(std, std)) - n) / (n * (n - 1))
    target = r_bar * np.outer(std, std)
    np.fill_diagonal(target, var)

    # pi_ij = mean over days of (x_i x_j - s_ij)^2
    pi_mat = (x**2).T @ (x**2) / t - sample**2
    # theta_ij = mean over days of (x_i^2 - s_ii)(x_i x_j - s_ij)
    theta = (x**3).T @ x / t - var[:, None] * sample
    np.fill_diagonal(theta, 0.0)
    rho = np.trace(pi_mat) + r_bar * np.sum(np.outer(1 / std, std) * theta)
    gamma = np.sum((sample - target) ** 2)
    intensity = float(np.clip((pi_mat.sum() - rho) / gamma / t, 0.0, 1.0)) if gamma > 0 else 1.0

    shrunk = (intensity * target + (1 - intensity) * sample) * config.TRADING_DAYS_PER_YEAR
    return pd.DataFrame(shrunk, index=returns.columns, columns=returns.columns), intensity


def sample_covariance(returns: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Annualised sample covariance (dividing by T), with no shrinkage: intensity 0.

    Used only to show what shrinkage changes (P6); never to build the published portfolios.
    """
    x = returns.to_numpy(dtype=float)
    x = x - x.mean(axis=0)
    sample = x.T @ x / len(x) * config.TRADING_DAYS_PER_YEAR
    return pd.DataFrame(sample, index=returns.columns, columns=returns.columns), 0.0
