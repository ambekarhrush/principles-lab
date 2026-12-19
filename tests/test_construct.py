"""Step 3 tests: risk contributions, risk parity, mean-variance, volatility target (P5, P7).

Hand-checked examples use annualised covariance matrices built from volatilities and
correlations, so the arithmetic is visible.
"""

import json

import numpy as np
import pandas as pd
import pytest

from plab import config, construct, data


def cov(vols, corr) -> pd.DataFrame:
    """Covariance from volatilities and a correlation matrix (or one shared correlation)."""
    vols = pd.Series(vols, dtype=float)
    n = len(vols)
    c = np.full((n, n), corr, dtype=float) if np.isscalar(corr) else np.asarray(corr, float)
    np.fill_diagonal(c, 1.0)
    return pd.DataFrame(np.outer(vols, vols) * c, index=vols.index, columns=vols.index)


# --- risk contributions -------------------------------------------------------------------


def test_sixty_forty_risk_is_mostly_equity():
    # vol^2 = .36*.0225 + .16*.0025 + 2*.6*.4*.2*.15*.05 = .00922, so vol = 9.60%.
    # Equity contributes (.0081 + .00036) / .00922 = 91.8% of it.
    sigma = cov({"SPY": 0.15, "IEF": 0.05}, 0.2)
    weights = pd.Series({"SPY": 0.6, "IEF": 0.4})
    contributions = construct.risk_contributions(weights, sigma)
    vol = construct.portfolio_vol(weights, sigma)
    assert vol == pytest.approx(0.0960, abs=1e-4)
    assert contributions.sum() == pytest.approx(vol, abs=config.RISK_CONTRIB_TOLERANCE)
    assert contributions["SPY"] / vol == pytest.approx(0.918, abs=1e-3)


# --- equal risk ------------------------------------------------------------------------------


@pytest.mark.parametrize("corr", [-0.5, 0.0, 0.2, 0.9])
def test_two_assets_get_inverse_volatility_weights_whatever_the_correlation(corr):
    # 1/.15 : 1/.05 = 6.67 : 20, so 25% and 75%.
    weights = construct.equal_risk_weights(cov({"A": 0.15, "B": 0.05}, corr))
    assert weights["A"] == pytest.approx(0.25, abs=1e-8)
    assert weights["B"] == pytest.approx(0.75, abs=1e-8)


def test_uncorrelated_equal_volatility_assets_get_equal_weights():
    weights = construct.equal_risk_weights(cov({"A": 0.1, "B": 0.1, "C": 0.1}, 0.0))
    assert np.allclose(weights, 1 / 3)


def test_equal_risk_holds_for_a_correlated_example():
    sigma = cov({"A": 0.20, "B": 0.10, "C": 0.05}, [[1, 0.6, -0.2], [0.6, 1, 0.1], [-0.2, 0.1, 1]])
    weights = construct.equal_risk_weights(sigma)
    shares = construct.risk_contributions(weights, sigma) / construct.portfolio_vol(weights, sigma)
    assert np.allclose(shares, 1 / 3, atol=config.RISK_PARITY_TOLERANCE)
    assert weights.sum() == pytest.approx(1.0) and (weights > 0).all()


# --- environment risk parity (P5) -----------------------------------------------------------------

BASKETS = {
    "rising_growth": ("EQ", "CR"),
    "falling_growth": ("BD", "IL"),
    "rising_inflation": ("IL", "CM"),
    "falling_inflation": ("EQ", "BD"),
}
SIGMA = cov(
    {"EQ": 0.16, "CR": 0.08, "BD": 0.06, "IL": 0.07, "CM": 0.20},
    [
        [1.0, 0.6, -0.3, 0.0, 0.4],
        [0.6, 1.0, 0.1, 0.2, 0.3],
        [-0.3, 0.1, 1.0, 0.6, -0.1],
        [0.0, 0.2, 0.6, 1.0, 0.3],
        [0.4, 0.3, -0.1, 0.3, 1.0],
    ],
)


def test_each_environment_contributes_equal_risk():
    result = construct.environment_risk_parity(SIGMA, BASKETS)
    shares = result.environment_risk / result.environment_risk.sum()
    assert np.allclose(shares, 0.25, atol=config.RISK_PARITY_TOLERANCE)
    assert result.weights.sum() == pytest.approx(1.0)
    assert (result.weights >= 0).all()
    vol = construct.portfolio_vol(result.weights, SIGMA)
    assert result.environment_risk.sum() == pytest.approx(vol, abs=config.RISK_CONTRIB_TOLERANCE)


def test_assets_within_a_basket_contribute_equal_risk_to_it():
    result = construct.environment_risk_parity(SIGMA, BASKETS)
    basket = result.baskets["rising_growth"][["EQ", "CR"]]
    sub = SIGMA.loc[["EQ", "CR"], ["EQ", "CR"]]
    shares = construct.risk_contributions(basket, sub) / construct.portfolio_vol(basket, sub)
    assert np.allclose(shares, 0.5, atol=config.RISK_PARITY_TOLERANCE)


def test_an_asset_in_two_baskets_holds_both_positions():
    result = construct.environment_risk_parity(SIGMA, BASKETS)
    scale = result.basket_scale
    expected = (
        scale["rising_growth"] * result.baskets["rising_growth"]["EQ"]
        + scale["falling_inflation"] * result.baskets["falling_inflation"]["EQ"]
    )
    assert result.weights["EQ"] == pytest.approx(expected)


def test_baskets_lose_assets_that_are_not_yet_held():
    sigma = SIGMA.drop(index="CM", columns="CM")
    result = construct.environment_risk_parity(sigma, BASKETS)
    assert "CM" not in result.weights.index
    assert np.allclose(result.environment_risk / result.environment_risk.sum(), 0.25, atol=1e-4)


# --- mean-variance ---------------------------------------------------------------------------


def test_mean_variance_matches_the_hand_solved_tangency_portfolio():
    # Uncorrelated, equal volatility: weights are proportional to excess return, 6 : 2.
    sigma = cov({"A": 0.1, "B": 0.1}, 0.0)
    result = construct.mean_variance(pd.Series({"A": 0.06, "B": 0.02}), sigma, max_weight=1.0)
    assert result.weights["A"] == pytest.approx(0.75, abs=1e-4)
    assert not result.fallback


def test_mean_variance_respects_the_cap():
    # Unconstrained would be 60/20/20; capped at 40%, the rest splits evenly by symmetry.
    sigma = cov({"A": 0.1, "B": 0.1, "C": 0.1}, 0.0)
    excess = pd.Series({"A": 0.06, "B": 0.02, "C": 0.02})
    result = construct.mean_variance(excess, sigma, max_weight=0.4)
    assert result.weights.round(4).to_dict() == {"A": 0.4, "B": 0.3, "C": 0.3}


def test_mean_variance_falls_back_to_minimum_variance_without_positive_excess_return():
    sigma = cov({"A": 0.1, "B": 0.1, "C": 0.1}, 0.0)
    result = construct.mean_variance(pd.Series({"A": -0.01, "B": -0.02, "C": 0.0}), sigma)
    assert result.fallback
    assert np.allclose(result.weights, 1 / 3, atol=1e-4)


# --- volatility target (P7) --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("vol", "scale", "cash", "binding"),
    [(0.20, 0.5, 0.5, False), (0.05, 2.0, -1.0, False), (0.04, 2.0, -1.0, True)],
)
def test_volatility_target_scales_risky_assets_and_fills_with_cash(vol, scale, cash, binding):
    sigma = cov({"A": vol}, 0.0)
    result = construct.vol_target(pd.Series({"A": 1.0}), sigma)
    assert result.scale == pytest.approx(scale)
    assert result.weights[config.CASH_ASSET] == pytest.approx(cash)
    assert result.cap_binding is binding
    assert result.expected_vol == pytest.approx(min(config.VOL_TARGET, vol * scale))
    assert result.weights.sum() == pytest.approx(1.0, abs=config.WEIGHT_SUM_TOLERANCE)


# --- the build -------------------------------------------------------------------------------


def synthetic_prices(n_days=700, seed=1):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2006-01-02", periods=n_days)
    vols = {
        t: v
        for t, v in zip(
            config.UNIVERSE, np.linspace(0.004, 0.015, len(config.UNIVERSE)), strict=True
        )
    }
    common = rng.normal(0, 0.004, n_days)
    returns = pd.DataFrame(
        {t: 0.0002 + 0.3 * common + rng.normal(0, v, n_days) for t, v in vols.items()}, index=days
    )
    returns[config.CASH_ASSET] = 0.0001
    return 100 * (1 + returns).cumprod()


def test_targets_hold_every_invariant_on_every_date():
    prices = synthetic_prices()
    prices.iloc[:500, prices.columns.get_loc("EMB")] = np.nan  # EMB launches late
    targets = construct.build_targets(prices, start="2007-01-01")
    assert set(targets.weights) == set(config.STRATEGIES)
    for strategy, weights in targets.weights.items():
        assert np.allclose(weights.sum(axis=1), 1.0, atol=config.WEIGHT_SUM_TOLERANCE), strategy
    assert targets.failures == []
    explained = targets.explanations
    erp = explained[explained["strategy"] == "environment_risk_parity"]
    assert (erp["largest_environment_gap"] <= config.RISK_PARITY_TOLERANCE).all()
    early = erp.iloc[0]
    assert (
        "EMB" in early["excluded"]
        and targets.weights["environment_risk_parity"].iloc[0]["EMB"] == 0
    )
    assert targets.weights["sixty_forty"].iloc[0].to_dict()["SPY"] == pytest.approx(0.6)


def test_targets_do_not_use_later_prices():
    prices = synthetic_prices()
    date = construct.rebalance_dates(prices, "2007-01-01")[3]
    changed = prices.copy()
    changed.loc[changed.index > date] *= 1.5
    a = construct.build_targets(prices, start="2007-01-01").weights["asset_risk_parity"].loc[date]
    b = construct.build_targets(changed, start="2007-01-01").weights["asset_risk_parity"].loc[date]
    # Equal to the last bit of precision: editing a copy changes pandas' memory layout,
    # which changes rounding in sums by about 1e-17. Later data would move weights far more.
    assert np.allclose(a, b, rtol=0, atol=1e-12)


def test_rebalance_dates_are_month_ends_and_skip_an_unfinished_month():
    days = pd.bdate_range("2020-01-01", "2020-03-18")
    prices = pd.DataFrame({"SPY": 1.0}, index=days)
    assert [d.date().isoformat() for d in construct.rebalance_dates(prices, "2020-01-01")] == [
        "2020-01-31",
        "2020-02-28",
    ]


def test_report_is_written_and_reproducible(tmp_path):
    from test_data import write_raw

    write_raw(tmp_path / "raw" / "run1")
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    reports = tmp_path / "reports"
    assert construct.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports) == 0
    folder = reports / snapshot
    first = (folder / "summary.md").read_text()
    construct.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports)
    assert (folder / "summary.md").read_text() == first
    summary = json.loads((folder / "summary.json").read_text())
    assert summary["snapshot_hash"] == snapshot and summary["failures"] == []


def test_mean_variance_does_not_depend_on_the_scale_of_expected_returns():
    sigma = cov({"A": 0.10, "B": 0.15, "C": 0.20}, 0.3)
    excess = pd.Series({"A": 0.03, "B": 0.05, "C": 0.04})
    small = construct.mean_variance(excess * 1e-3, sigma).weights
    large = construct.mean_variance(excess * 1e3, sigma).weights
    assert np.allclose(small, large, atol=1e-6)


def test_mean_variance_falls_back_when_the_cap_makes_positive_excess_unreachable():
    # Best capped mix: .4 x .05 + .4 x -.2 + .2 x -.2 = -.10, so no positive excess return
    # is reachable even though one asset's is positive.
    sigma = cov({"A": 0.1, "B": 0.1, "C": 0.1}, 0.0)
    result = construct.mean_variance(pd.Series({"A": 0.05, "B": -0.2, "C": -0.2}), sigma)
    assert result.fallback


def test_turnover_counts_the_cash_leg():
    # Gearing up from 1.5x to 2.0x buys 50 points of risky assets, funded by cash.
    before = pd.Series({"A": 1.5, "BIL": -0.5})
    after = pd.Series({"A": 2.0, "BIL": -1.0})
    assert construct.turnover(after, before) == pytest.approx(0.5)


def test_cash_window_shortfall_is_noted():
    prices = synthetic_prices()
    prices.iloc[:450, prices.columns.get_loc(config.CASH_ASSET)] = np.nan  # BIL launches late
    explained = construct.build_targets(prices, start="2007-01-01").explanations
    mv = explained[explained["strategy"] == "mean_variance"]
    assert mv.iloc[0]["note"].startswith("cash return from")
