"""Step 3 tests: estimation windows, minimum history and Ledoit-Wolf shrinkage (P6)."""

import numpy as np
import pandas as pd
import pytest

from plab import config, covariance


def returns_frame(n_days: int, columns=("A", "B", "C"), seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2010-01-01", periods=n_days)
    shared = rng.normal(0, 0.01, n_days)
    data = {
        c: shared * (k + 1) * 0.5 + rng.normal(0, 0.01 * (k + 1), n_days)
        for k, c in enumerate(columns)
    }
    return pd.DataFrame(data, index=days)


# --- shrinkage --------------------------------------------------------------------------


def test_shrinkage_keeps_each_volatility_and_stays_positive_semidefinite():
    returns = returns_frame(300)
    shrunk, intensity = covariance.ledoit_wolf(returns)
    sample = returns.cov(ddof=0) * config.TRADING_DAYS_PER_YEAR
    assert np.allclose(np.diag(shrunk), np.diag(sample))
    assert 0 <= intensity <= 1
    assert np.linalg.eigvalsh(shrunk.to_numpy()).min() > 0
    assert list(shrunk.columns) == list(returns.columns)


def test_shrinkage_pulls_correlations_toward_their_average():
    returns = returns_frame(300)
    shrunk, intensity = covariance.ledoit_wolf(returns)
    sample = returns.corr().to_numpy()
    vol = np.sqrt(np.diag(shrunk))
    shrunk_corr = shrunk.to_numpy() / np.outer(vol, vol)
    off = ~np.eye(3, dtype=bool)
    average = sample[off].mean()
    expected = intensity * average + (1 - intensity) * sample[off]
    assert np.allclose(shrunk_corr[off], expected)


def test_shrinkage_matches_pyportfolioopt():
    # PyPortfolioOpt implements the same paper independently. Its default sample covariance
    # divides by T - 1; the paper and plab divide by T, so it is given that matrix here.
    pypfopt = pytest.importorskip("pypfopt")
    returns = returns_frame(400, columns=("A", "B", "C", "D"))
    estimator = pypfopt.risk_models.CovarianceShrinkage(returns, returns_data=True, frequency=1)
    estimator.S = returns.cov(ddof=0).to_numpy()
    expected, expected_intensity = estimator._ledoit_wolf_constant_correlation()
    shrunk, intensity = covariance.ledoit_wolf(returns)
    assert intensity == pytest.approx(expected_intensity, abs=1e-12)
    assert np.allclose(shrunk.to_numpy() / config.TRADING_DAYS_PER_YEAR, expected, rtol=1e-10)


def test_shrinkage_is_unaffected_by_the_order_of_days():
    returns = returns_frame(200)
    a, _ = covariance.ledoit_wolf(returns)
    b, _ = covariance.ledoit_wolf(returns.iloc[::-1])
    assert np.allclose(a, b)


# --- windows and minimum history ---------------------------------------------------------


def prices_from(returns: pd.DataFrame) -> pd.DataFrame:
    return 100 * (1 + returns.fillna(0)).cumprod().where(returns.notna())


def test_daily_returns_from_prices():
    days = pd.bdate_range("2020-01-01", periods=3)
    prices = pd.DataFrame({"A": [100.0, 110.0, 99.0]}, index=days)
    assert list(covariance.daily_returns(prices)["A"].round(10).dropna()) == [0.1, -0.1]


def test_asset_with_too_little_history_is_excluded():
    n = config.MIN_HISTORY_DAYS + 50
    returns = returns_frame(n, columns=("A", "B", "NEW"))
    returns.iloc[: n - 200, 2] = np.nan  # NEW has 200 days, fewer than a year
    window = covariance.estimation_window(returns, returns.index[-1], ["A", "B", "NEW"])
    assert window.included == ("A", "B")
    assert window.excluded == ("NEW",)
    assert len(window.returns) == n


def test_window_is_capped_at_three_years_and_shared_by_all_included_assets():
    n = config.COVARIANCE_WINDOW_DAYS + 100
    returns = returns_frame(n, columns=("A", "B", "C"))
    returns.iloc[: n - 400, 2] = np.nan  # C has 400 days: included, and shortens the window
    window = covariance.estimation_window(returns, returns.index[-1], ["A", "B", "C"])
    assert window.included == ("A", "B", "C")
    assert len(window.returns) == 400
    full = covariance.estimation_window(returns, returns.index[-1], ["A", "B"])
    assert len(full.returns) == config.COVARIANCE_WINDOW_DAYS


def test_window_uses_nothing_after_the_date():
    returns = returns_frame(400)
    date = returns.index[300]
    changed = returns.copy()
    changed.iloc[301:] *= 5
    a = covariance.estimation_window(returns, date, list(returns.columns))
    b = covariance.estimation_window(changed, date, list(returns.columns))
    assert a.returns.equals(b.returns) and a.returns.index[-1] == date
