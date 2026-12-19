"""Step 4 tests: performance metrics (P9), each against a short hand-computed series."""

import math

import numpy as np
import pandas as pd
import pytest

from plab import metrics


def nav(values, start="2024-01-01", freq="B") -> pd.Series:
    index = pd.date_range(start, periods=len(values), freq=freq)
    return pd.Series(values, index=index, dtype=float)


def test_cagr_uses_calendar_years():
    # 2020-01-01 to 2024-01-01 is 1,461 days = 4.0 years of 365.25. 1.4641 = 1.1^4.
    series = pd.Series([1.0, 1.4641], index=pd.to_datetime(["2020-01-01", "2024-01-01"]))
    assert metrics.cagr(series) == pytest.approx(0.10)


def test_annual_volatility_is_sample_std_times_root_252():
    # +1%, -1%, +1%, -1%: mean 0, sample variance 4 x .0001 / 3.
    returns = pd.Series([0.01, -0.01, 0.01, -0.01])
    assert metrics.annual_volatility(returns) == pytest.approx(math.sqrt(0.0004 / 3 * 252))


def test_sharpe_and_sortino_use_excess_returns():
    # Excess: .02, -.01, .02, -.01 -> mean .005; sample std = sqrt(4 x .015^2 / 3).
    # Downside deviation: sqrt((.01^2 + .01^2) / 4) = .0070711.
    returns = pd.Series([0.021, -0.009, 0.021, -0.009])
    risk_free = pd.Series([0.001] * 4)
    sharpe = 0.005 * 252 / (math.sqrt(4 * 0.015**2 / 3) * math.sqrt(252))
    sortino = 0.005 * 252 / (math.sqrt(0.0002 / 4) * math.sqrt(252))
    assert metrics.sharpe(returns, risk_free) == pytest.approx(sharpe)
    assert metrics.sortino(returns, risk_free) == pytest.approx(sortino)


def test_max_drawdown_reports_depth_peak_trough_and_recovery():
    # Peak 1.2 on day 1, trough .9 on day 2: .9 / 1.2 - 1 = -25%. Back above 1.2 on day 4.
    series = nav([1.0, 1.2, 0.9, 1.0, 1.3])
    worst = metrics.max_drawdown(series)
    assert worst["depth"] == pytest.approx(-0.25)
    assert (worst["peak"], worst["trough"], worst["recovery"]) == (
        "2024-01-02",
        "2024-01-03",
        "2024-01-05",
    )


def test_unrecovered_drawdown_has_no_recovery_date():
    assert metrics.max_drawdown(nav([1.0, 0.8, 0.9]))["recovery"] is None


def test_calmar_is_cagr_over_drawdown_depth():
    assert metrics.calmar(0.06, -0.2) == pytest.approx(0.3)
    assert math.isnan(metrics.calmar(0.06, 0.0))


def test_window_return_runs_from_the_close_before_the_start():
    series = nav([1.0, 1.1, 0.99, 1.05])  # 01-01 .. 01-04
    assert metrics.window_return(series, "2024-01-02", "2024-01-03") == pytest.approx(-0.01)
    assert metrics.window_drawdown(series, "2024-01-02", "2024-01-04") == pytest.approx(
        0.99 / 1.1 - 1
    )


def test_hit_rate_is_share_of_positive_months():
    assert metrics.hit_rate(pd.Series([0.01, -0.02, 0.03, 0.0])) == pytest.approx(0.5)


def test_calendar_year_returns_compound_within_each_year():
    series = pd.Series(
        [1.0, 1.1, 0.99, 1.188],
        index=pd.to_datetime(["2020-12-31", "2021-06-30", "2021-12-31", "2022-12-30"]),
    )
    years = metrics.calendar_year_returns(series)
    assert years.to_dict() == pytest.approx({2021: -0.01, 2022: 0.2})


def test_perf_summary_has_every_metric():
    rng = np.random.default_rng(0)
    series = nav(np.cumprod(1 + rng.normal(0.0004, 0.01, 600)))
    summary = metrics.perf_summary(series, pd.Series(0.0001, index=series.index))
    assert set(summary) >= {
        "cagr",
        "volatility",
        "sharpe",
        "sortino",
        "max_drawdown",
        "calmar",
        "hit_rate",
        "start",
        "end",
    }
