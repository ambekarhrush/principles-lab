"""Step 5 tests: the risk engine (P6, P10), from hand-checked examples first."""

import json
import math

import numpy as np
import pandas as pd
import pytest

from plab import config, construct, covariance, data, risk

CASH = config.CASH_ASSET


# --- VaR and expected shortfall ------------------------------------------------------------


def test_normal_var_and_es_at_99():
    # z(99%) = 2.326348; ES = sigma x phi(z) / 1% = sigma x 0.026652 / 0.01 = 2.665214 sigma.
    assert risk.normal_var(0.01, 0.99) == pytest.approx(0.02326348, rel=1e-6)
    assert risk.normal_es(0.01, 0.99) == pytest.approx(0.02665214, rel=1e-6)


@pytest.mark.parametrize(
    ("n", "confidence", "k"), [(100, 0.99, 1), (756, 0.99, 8), (756, 0.975, 19)]
)
def test_tail_count_is_rounded_up_without_float_noise(n, confidence, k):
    # 100 x 0.01 is 1.0000000000000009 in floating point; it must still mean one day.
    assert risk.tail_count(n, confidence) == k


def test_historical_var_is_the_kth_worst_and_es_the_mean_of_the_k_worst():
    # Returns -0.1%, -0.2%, ..., -10%, shuffled.
    returns = -np.arange(1, 101) / 1000
    np.random.default_rng(1).shuffle(returns)
    assert risk.historical_var(returns, 0.99) == pytest.approx(0.100)  # 1 worst
    assert risk.historical_es(returns, 0.99) == pytest.approx(0.100)
    assert risk.historical_var(returns, 0.975) == pytest.approx(0.098)  # 3rd worst
    assert risk.historical_es(returns, 0.975) == pytest.approx((0.100 + 0.099 + 0.098) / 3)


def test_ewma_weights_recent_days_more_and_sum_to_one():
    # Older +1%, latest -2%: weights 0.94 and 1, over 1.94. Zero mean.
    returns = pd.DataFrame({"A": [0.01, -0.02]})
    variance = (0.94 * 0.0001 + 1.0 * 0.0004) / 1.94
    assert risk.ewma_cov(returns, 0.94).loc["A", "A"] == pytest.approx(variance)


# --- contributions ----------------------------------------------------------------------------


def two_assets():
    # A 20% and B 30% volatility, uncorrelated; weights .6 and .4.
    # Variance .36 x .04 + .16 x .09 = .0288; each asset contributes .0144 / vol.
    sigma = pd.DataFrame([[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"])
    return pd.Series({"A": 0.6, "B": 0.4}), sigma


def test_environment_contributions_split_each_holding_and_sum_to_volatility():
    weights, sigma = two_assets()
    vol = math.sqrt(0.0288)
    split = pd.DataFrame({"e1": {"A": 0.25, "B": 0.0}, "e2": {"A": 0.75, "B": 1.0}})
    result = risk.environment_contributions(weights, sigma, split)
    assert result["e1"] == pytest.approx(0.25 * 0.0144 / vol)
    assert result["e2"] == pytest.approx((0.75 * 0.0144 + 0.0144) / vol)
    assert result.sum() == pytest.approx(vol)


def test_equal_split_follows_the_environment_map():
    split = risk.equal_split(["SPY", "TIP", "GLD"])
    assert split.loc["TIP"].to_dict() == pytest.approx(
        {"rising_growth": 0, "falling_growth": 0.5, "rising_inflation": 0.5, "falling_inflation": 0}
    )
    assert split.sum(axis=1).tolist() == pytest.approx([1, 1, 1])


def test_basket_split_gives_equal_environment_risk_on_the_target():
    # On the target itself, the split from Step 3's baskets reproduces equal environment risk.
    from test_construct import cov

    assets = ["SPY", "EFA", "EEM", "IEF", "TLT", "TIP", "LQD", "HYG", "EMB", "GLD", "DBC"]
    sigma = cov(dict(zip(assets, np.linspace(0.05, 0.25, len(assets)), strict=True)), 0.2)
    target = construct.environment_risk_parity(sigma).weights
    result = risk.environment_contributions(target, sigma, risk.basket_split(sigma))
    assert (result / result.sum()).tolist() == pytest.approx([0.25] * 4, abs=1e-6)


def test_factor_regression_recovers_known_exposures():
    rng = np.random.default_rng(2)
    factors = pd.DataFrame(rng.normal(0, 0.01, (200, 2)), columns=["f1", "f2"])
    assets = pd.DataFrame(
        {
            "A": 0.001 + 2.0 * factors["f1"] - 0.5 * factors["f2"],
            "B": -0.3 * factors["f1"] + 1.0 * factors["f2"],
        }
    )
    model = risk.factor_model(assets, factors)
    assert model.betas.loc["A"].tolist() == pytest.approx([2.0, -0.5])
    assert model.betas.loc["B"].tolist() == pytest.approx([-0.3, 1.0])
    assert model.specific.max() == pytest.approx(0.0, abs=1e-12)


def test_factor_contributions_sum_to_factor_model_volatility():
    betas = pd.DataFrame({"f1": {"A": 1.0, "B": 0.5}, "f2": {"A": 0.0, "B": 1.0}})
    factor_cov = pd.DataFrame(
        [[0.04, 0.01], [0.01, 0.09]], index=["f1", "f2"], columns=["f1", "f2"]
    )
    specific = pd.Series({"A": 0.01, "B": 0.02})
    model = risk.FactorModel(betas, factor_cov, specific, pd.Series({"A": 0.9, "B": 0.8}))
    weights = pd.Series({"A": 0.5, "B": 0.5})
    # Exposures: f1 = .5 + .25 = .75, f2 = .5. Factor variance .5625 x .04 + 2 x .75 x .5 x
    # .01 + .25 x .09 = .0525; specific .25 x .01 + .25 x .02 = .0075. Total .06.
    result = risk.factor_contributions(weights, model)
    assert result.sum() == pytest.approx(math.sqrt(0.06))
    assert result["specific"] == pytest.approx(0.0075 / math.sqrt(0.06))
    assert risk.factor_exposure(weights, model).tolist() == pytest.approx([0.75, 0.5])


def test_weekly_factors_use_wednesday_closes_and_level_changes():
    days = pd.bdate_range("2024-01-03", "2024-01-17")  # Wednesdays: 3rd, 10th, 17th
    prices = pd.DataFrame({"SPY": np.linspace(100, 110, len(days))}, index=days)
    level = pd.DataFrame({"date": days, "value": np.linspace(1.0, 1.2, len(days))})
    macro = {source: level for source, _ in config.FACTORS.values() if source != "SPY"}
    weekly = risk.weekly_factors(prices, macro)
    assert [str(d.date()) for d in weekly.index] == ["2024-01-10", "2024-01-17"]
    # Levels rise .1 percentage point a week: a change of .001 in decimals.
    assert weekly["real_rates"].tolist() == pytest.approx([0.001, 0.001])
    assert weekly["equity"].iloc[0] == pytest.approx(105 / 100 - 1)
    assert weekly["usd"].iloc[0] == pytest.approx(1.1 / 1.0 - 1)


def test_a_factor_whose_source_stopped_publishing_is_missing_not_flat():
    # The dollar index ends on Friday the 12th: the week to Wednesday the 17th has no new
    # value, so its move is unknown, not zero (the last value carried forward).
    days = pd.bdate_range("2024-01-03", "2024-01-17")
    prices = pd.DataFrame({"SPY": np.linspace(100, 110, len(days))}, index=days)
    level = pd.DataFrame({"date": days, "value": np.linspace(1.0, 1.2, len(days))})
    macro = {source: level for source, _ in config.FACTORS.values() if source != "SPY"}
    macro["DTWEXBGS"] = level[level["date"] <= "2024-01-12"]
    weekly = risk.weekly_factors(prices, macro)
    assert weekly["usd"].isna().tolist() == [False, True]
    assert weekly["real_rates"].notna().all()


def weekly_inputs(prices):
    level = pd.DataFrame({"date": prices.index, "value": prices["IEF"].to_numpy() / 50})
    macro = {source: level for source, _ in config.FACTORS.values() if source != "SPY"}
    assets = prices.resample(config.FACTOR_WEEK).last().pct_change()
    return assets.drop(columns=CASH), risk.weekly_factors(prices, macro)


def test_factor_model_ignores_a_week_that_has_not_ended():
    prices, _ = synthetic()
    day = prices.index[599]
    assert day.day_name() == "Monday"
    changed = prices.copy()
    changed.loc[day + pd.Timedelta(days=1), "GLD"] *= 1.5  # the next day, same week
    a = risk.factor_model_at(*weekly_inputs(prices), day)
    b = risk.factor_model_at(*weekly_inputs(changed), day)
    assert a is not None
    pd.testing.assert_frame_equal(a.betas, b.betas)


def test_factor_exposure_refuses_a_holding_the_model_does_not_cover():
    betas = pd.DataFrame({"f1": {"A": 1.0}})
    model = risk.FactorModel(betas, betas.T @ betas, pd.Series({"A": 0.0}), pd.Series({"A": 1}))
    with pytest.raises(ValueError, match="B"):
        risk.factor_exposure(pd.Series({"A": 0.5, "B": 0.5}), model)
    assert risk.factor_exposure(pd.Series({"A": 0.5, "B": 0.0}), model)["f1"] == 0.5


# --- stress, change split --------------------------------------------------------------------


def test_stress_replay_holds_today_s_positions_through_the_window():
    # A 1.5, borrowing .5 at BIL's return. A falls 10%, BIL earns .1%: 1.5 x -.10 - .5 x .001.
    days = pd.bdate_range("2024-01-01", periods=4)
    prices = pd.DataFrame({"A": [100, 100, 95, 90], CASH: [100, 100, 100.05, 100.1]}, index=days)
    weights = pd.Series({"A": 1.5, CASH: -0.5})
    result = risk.stress_replay(weights, prices, days[2], days[3])
    assert result.sum() == pytest.approx(-0.1505)
    assert result["A"] == pytest.approx(-0.15)


def test_stress_window_outside_the_data_is_empty():
    days = pd.bdate_range("2024-01-01", periods=4)
    prices = pd.DataFrame({"A": [100.0] * 4}, index=days)
    assert risk.stress_replay(pd.Series({"A": 1.0}), prices, "2030-01-01", "2030-02-01").empty


def test_risk_change_is_split_symmetrically_into_exposure_and_market():
    # One asset: weight 1 -> 2, volatility 10% -> 15%. Risk .10 -> .30.
    # Exposure: half of (.20 - .10) + (.30 - .15) = .125. Market: half of .05 + .10 = .075.
    sigma0 = pd.DataFrame([[0.01]], index=["A"], columns=["A"])
    sigma1 = pd.DataFrame([[0.0225]], index=["A"], columns=["A"])
    change = risk.risk_change(pd.Series({"A": 1.0}), sigma0, pd.Series({"A": 2.0}), sigma1)
    assert change["total"] == pytest.approx(0.20)
    assert change["exposure"] == pytest.approx(0.125)
    assert change["market"] == pytest.approx(0.075)
    assert sum(change["by_asset"].values()) == pytest.approx(0.20)


# --- VaR backtest ---------------------------------------------------------------------------


def test_kupiec_rejects_ten_exceptions_in_250_days():
    # LR = -2 ln[(.99^240 x .01^10) / (.96^240 x .04^10)] = 12.96, above 3.84.
    lr = -2 * (
        240 * math.log(0.99) + 10 * math.log(0.01) - 240 * math.log(0.96) - 10 * math.log(0.04)
    )
    result = risk.kupiec(250, 10, 0.01)
    assert result["lr"] == pytest.approx(lr)
    assert result["reject"]
    assert not risk.kupiec(250, 2, 0.01)["reject"]
    assert risk.kupiec(250, 0, 0.01)["lr"] == pytest.approx(-2 * 250 * math.log(0.99))


def test_christoffersen_counts_transitions():
    # Exceptions 0 1 1 0 0 0 1 0. Transitions: 00 x2, 01 x2, 10 x2, 11 x1.
    # pi0 = 2/4, pi1 = 1/3, pi = 3/7.
    sequence = np.array([0, 1, 1, 0, 0, 0, 1, 0], dtype=bool)
    unrestricted = 2 * math.log(0.5) + 2 * math.log(0.5) + 2 * math.log(2 / 3) + math.log(1 / 3)
    restricted = 4 * math.log(4 / 7) + 3 * math.log(3 / 7)
    assert risk.christoffersen(sequence)["lr"] == pytest.approx(-2 * (restricted - unrestricted))


@pytest.mark.parametrize(("count", "zone"), [(4, "green"), (5, "amber"), (9, "amber"), (10, "red")])
def test_traffic_light_zones(count, zone):
    assert risk.traffic_light(count) == zone


def test_an_exception_is_the_next_day_loss_beyond_today_s_var():
    days = pd.bdate_range("2024-01-01", periods=3)
    var = pd.Series([0.02, 0.02, 0.02], index=days)
    next_day = pd.Series([-0.03, -0.01, np.nan], index=days)  # day 1's loss, day 2's, unknown
    assert risk.exceptions(var, next_day).tolist() == [True, False]


def test_a_backtest_without_days_neither_passes_nor_fails():
    empty = pd.Series(dtype=float)
    assert risk.var_backtest(empty, empty)["passes"] is None


def test_a_scheduled_strategy_without_its_split_is_an_error():
    days = pd.bdate_range("2024-01-01", periods=3)
    schedules = {"erp": pd.Series([days[0]], index=[days[1]])}
    with pytest.raises(ValueError, match="split"):
        risk._active_split("erp", days[2], schedules, {}, ["SPY"])
    split = risk._active_split("other", days[2], schedules, {}, ["SPY"])
    assert split.sum(axis=1).tolist() == pytest.approx([1.0])


# --- the daily engine ------------------------------------------------------------------------


def synthetic(days=700, seed=5):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2019-01-01", periods=days)
    prices = pd.DataFrame(
        100 * np.cumprod(1 + rng.normal(0.0002, 0.01, (days, 3)), axis=0),
        index=index,
        columns=["SPY", "IEF", "GLD"],
    )
    prices[CASH] = 100 * np.cumprod(np.full(days, 1.00005))
    weights = pd.DataFrame({"SPY": 0.5, "IEF": 0.9, "GLD": 0.2, CASH: -0.6}, index=index)
    return prices, weights


def test_daily_risk_uses_only_data_up_to_each_day():
    prices, weights = synthetic()
    cut = prices.index[500]
    changed = prices.copy()
    changed.loc[changed.index > cut, "SPY"] *= 1.3
    a = risk.daily_risk(prices, weights).loc[:cut]
    b = risk.daily_risk(changed, weights).loc[:cut]
    columns = [c for c in a.columns if not c.startswith("next_")]
    assert np.allclose(a[columns], b[columns], rtol=0, atol=1e-14, equal_nan=True)


def test_daily_contributions_sum_to_volatility():
    prices, weights = synthetic()
    table = risk.daily_risk(prices, weights)
    assert len(table) == 700 - config.MIN_HISTORY_DAYS
    assert table["contribution_gap"].max() < config.RISK_CONTRIB_TOLERANCE
    assert table["environment_gap"].max() < config.RISK_CONTRIB_TOLERANCE
    assert (table["var_historical"] > 0).all()
    # Next-day profit: .5 SPY + .9 IEF + .2 GLD - .6 BIL, all at the next day's returns.
    returns = prices.pct_change()
    day = table.index[10]
    following = returns.index[returns.index.get_loc(day) + 1]
    expected = (weights.loc[day] * returns.loc[following]).sum()
    assert table.loc[day, "next_hypothetical"] == pytest.approx(expected)


def test_sample_covariance_is_unshrunk():
    prices, _ = synthetic()
    returns = covariance.daily_returns(prices).dropna()
    sample, intensity = covariance.sample_covariance(returns)
    assert intensity == 0.0
    assert sample.loc["SPY", "SPY"] == pytest.approx(returns["SPY"].var(ddof=0) * 252)


# --- the real pipeline on a synthetic snapshot ---------------------------------------------


def write_long_raw(raw):
    """Four years of random-walk prices and daily rate and factor prints, so every part of
    the risk report has data."""
    raw.mkdir(parents=True)
    rng = np.random.default_rng(7)
    days = pd.bdate_range("2006-01-02", "2009-12-31")
    for i, ticker in enumerate(config.UNIVERSE):
        drift, vol = (0.00008, 0.0) if ticker == CASH else (0.0002, 0.006 + 0.001 * i)
        path = 50 * np.cumprod(1 + drift + vol * rng.standard_normal(len(days)))
        rows = [
            {"date": f"{d.date()}T00:00:00.000Z", "close": p, "adjClose": p}
            for d, p in zip(days, path, strict=True)
        ]
        (raw / f"price_{ticker}.json").write_text(json.dumps(rows))
    single = [{"date": "2005-01-01", "realtime_start": "2005-02-15", "value": "1"}]
    for series in config.VINTAGE_SERIES:
        (raw / f"macro_{series}.json").write_text(json.dumps(single))
    for series in config.LATEST_SERIES:
        level = 2 + np.cumsum(0.02 * rng.standard_normal(len(days)))
        rows = [
            {"date": str(d.date()), "realtime_start": str(d.date()), "value": f"{v:.4f}"}
            for d, v in zip(days, level, strict=True)
        ]
        (raw / f"macro_{series}.json").write_text(json.dumps(rows))


def test_report_is_written_checked_and_reproducible(tmp_path):
    write_long_raw(tmp_path / "raw" / "run1")
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    reports = tmp_path / "reports"
    assert risk.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports) == 0
    folder = reports / snapshot
    first = {p.name: p.read_bytes() for p in folder.iterdir()}
    risk.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == first
    summary = json.loads((folder / "summary.json").read_text())
    assert summary["failures"] == []
    assert set(summary["strategies"]) == set(config.STRATEGIES)
    latest = summary["strategies"]["environment_risk_parity"]["latest"]
    assert sum(latest["by_asset"].values()) == pytest.approx(latest["volatility"], abs=1e-12)
    assert sum(latest["by_environment"].values()) == pytest.approx(latest["volatility"], abs=1e-12)
    assert set(summary["strategies"]["sixty_forty"]["stress"]) == set(config.STRESS_PERIODS)
