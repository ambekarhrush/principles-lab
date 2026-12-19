"""Attribution (Step 6): hand-checked Brinson-Fachler, Carino linking and the daily
decomposition of a back-test, then the full report on a synthetic snapshot."""

import json
import math

import numpy as np
import pandas as pd
import pytest
from test_risk import write_long_raw

from plab import attribution, backtest, config, construct, data

CASH = config.CASH_ASSET


def frame(values: dict, day="2024-01-02") -> pd.DataFrame:
    return pd.DataFrame(values, index=[pd.Timestamp(day)])


# --- Brinson-Fachler ------------------------------------------------------------------------


def test_brinson_fachler_textbook_example():
    # Portfolio 60/40 in A/B returning 10% and 2%; benchmark 50/50 returning 8% and 4%.
    # B = 6%, R = 6.8%. Allocation: .1 x (.08 - .06) + (-.1) x (.04 - .06) = .004.
    # Selection: .5 x .02 + .5 x (-.02) = 0. Interaction: .1 x .02 + (-.1) x (-.02) = .004.
    effects = attribution.brinson_fachler(
        frame({"A": 0.6, "B": 0.4}),
        frame({"A": 0.10, "B": 0.02}),
        frame({"A": 0.5, "B": 0.5}),
        frame({"A": 0.08, "B": 0.04}),
    )
    assert effects["allocation"].iloc[0].tolist() == pytest.approx([0.002, 0.002])
    assert effects["selection"].iloc[0].tolist() == pytest.approx([0.010, -0.010])
    assert effects["interaction"].iloc[0].tolist() == pytest.approx([0.002, 0.002])
    total = sum(e.to_numpy().sum() for e in effects.values())
    assert total == pytest.approx(0.068 - 0.06)


def test_a_segment_outside_the_benchmark_is_all_allocation():
    # Half in B, which the benchmark does not hold: r_b for B is taken as B's own 10%.
    # B = 4% (all in A). Allocation in B: .5 x (.10 - .04) = .03; nothing else.
    effects = attribution.brinson_fachler(
        frame({"A": 0.5, "B": 0.5}),
        frame({"A": 0.04, "B": 0.10}),
        frame({"A": 1.0, "B": 0.0}),
        frame({"A": 0.04, "B": np.nan}),
    )
    assert effects["allocation"].iloc[0].tolist() == pytest.approx([0.0, 0.03])
    assert effects["selection"].to_numpy().sum() == 0.0
    assert effects["interaction"].to_numpy().sum() == 0.0


def test_a_segment_the_strategy_does_not_hold_has_no_selection():
    # Benchmark 50/50 in A (2%) and B (6%), B = 4%; the strategy holds only A.
    # Allocation in B: (-.5) x (.06 - .04) = -.01; in A: .5 x (.02 - .04) = -.01.
    effects = attribution.brinson_fachler(
        frame({"A": 1.0, "B": 0.0}),
        frame({"A": 0.02, "B": np.nan}),
        frame({"A": 0.5, "B": 0.5}),
        frame({"A": 0.02, "B": 0.06}),
    )
    assert effects["allocation"].iloc[0].tolist() == pytest.approx([-0.01, -0.01])
    assert effects["selection"].to_numpy().sum() == 0.0
    total = sum(e.to_numpy().sum() for e in effects.values())
    assert total == pytest.approx(0.02 - 0.04)


# --- Carino linking -------------------------------------------------------------------------


def test_carino_factor_and_its_limit():
    # k = ln(1.10 / 1.05) / .05 = .93040; when R = B it is 1 / (1 + R).
    assert attribution.carino_factor(0.10, 0.05) == pytest.approx(0.930400, abs=1e-6)
    assert attribution.carino_factor(0.03, 0.03) == pytest.approx(1 / 1.03)
    assert attribution.carino_factor(0.03 + 1e-17, 0.03) == pytest.approx(1 / 1.03)


def test_linked_effects_sum_to_compounded_active_return():
    # Day 1: R 10%, B 5%; day 2: R -5%, B 2%. Compounded: R 4.5%, B 7.1%, active -2.6%.
    # k1 = .93040, k2 = ln(.95 / 1.02) / -.07 = 1.01566, K = ln(1.045 / 1.071) / -.026 = .94523.
    # Allocation .03 then -.02: (.03 x .93040 - .02 x 1.01566) / .94523 = .008039.
    days = pd.bdate_range("2024-01-01", periods=2)
    effects = pd.DataFrame({"allocation": [0.03, -0.02], "selection": [0.02, -0.05]}, index=days)
    r = pd.Series([0.10, -0.05], index=days)
    b = pd.Series([0.05, 0.02], index=days)
    linked = attribution.link_carino(effects, r, b)
    assert linked["allocation"] == pytest.approx(0.008039, abs=1e-6)
    assert linked.sum() == pytest.approx(1.10 * 0.95 - 1.05 * 1.02, abs=1e-15)


# --- the daily decomposition of a back-test ---------------------------------------------------


def hand_result():
    # Day 0: NAV 1, A 1.5, borrowing .5 (cash line -.5). Day 1: A +10%, BIL +.01%, one night
    # of interest at 5%: .5 x .05 / 360. NAV = 1.65 - .5 - .0000694 = 1.1499306.
    days = pd.DatetimeIndex(["2024-01-02", "2024-01-03"])
    prices = pd.DataFrame({"A": [100.0, 110.0], CASH: [100.0, 100.01]}, index=days)
    interest = 0.5 * 0.05 / 360
    nav = pd.Series([1.0, 1.65 - 0.5 - interest], index=days)
    end = nav.iloc[1]
    weights = pd.DataFrame(
        {"A": [1.5, 1.65 / end], CASH: [-0.5, -(0.5 + interest) / end]}, index=days
    )
    result = backtest.BacktestResult(
        nav=nav,
        weights=weights,
        trades=pd.DataFrame(),
        targets=pd.DataFrame(),
        costs=pd.Series([0.0, 0.0], index=days),
        financing=pd.Series([0.0, interest], index=days),
    )
    return result, prices, interest


def test_daily_parts_split_the_nav_return_exactly():
    result, prices, interest = hand_result()
    parts = attribution.daily_parts(result, prices)
    day = prices.index[1]
    # Holdings: 1.5 x .10 - .5 x .0001 = .14995. Financing: borrowing at BIL's return less the
    # interest, .5 x .0001 - .0000694 = -.0000194.
    assert parts.weights.loc[day].tolist() == pytest.approx([1.5, -0.5])
    assert parts.financing.loc[day] == pytest.approx(0.5 * 0.0001 - interest)
    assert parts.total.loc[day] == pytest.approx(0.14995 + 0.5 * 0.0001 - interest)
    assert abs(parts.gap.loc[day]) < 1e-15


def test_daily_parts_reconcile_a_real_engine_run_with_costs_and_borrowing():
    days = pd.bdate_range("2024-01-01", periods=60)
    rng = np.random.default_rng(3)
    prices = pd.DataFrame(
        {
            "SPY": 100 * np.cumprod(1 + rng.normal(0, 0.01, 60)),
            "IEF": 100 * np.cumprod(1 + rng.normal(0, 0.004, 60)),
            CASH: 100 * np.cumprod(np.full(60, 1.0001)),
        },
        index=days,
    )
    targets = pd.DataFrame(
        {"SPY": [0.9, 0.7], "IEF": [0.6, 0.9], CASH: [-0.5, -0.6]}, index=[days[0], days[30]]
    )
    result = backtest.run_backtest(prices, targets, pd.Series(0.05, index=days))
    parts = attribution.daily_parts(result, prices)
    assert result.costs.sum() > 0 and result.financing.sum() > 0
    assert parts.gap.abs().max() < 1e-14
    assert (parts.costs <= 0).all()
    assert parts.costs.sum() < 0


# --- segments ---------------------------------------------------------------------------------


def test_environment_segments_split_each_holding_and_keep_cash():
    # TIP sits in falling growth and rising inflation; split .25/.75 here. SPY splits equally.
    day = pd.Timestamp("2024-01-03")
    weights = frame({"SPY": 0.4, "TIP": 0.8, CASH: -0.2}, day)
    returns = frame({"SPY": 0.01, "TIP": 0.02, CASH: 0.0001}, day)
    split = pd.DataFrame(
        {
            "rising_growth": {"SPY": 0.5, "TIP": 0.0},
            "falling_growth": {"SPY": 0.0, "TIP": 0.25},
            "rising_inflation": {"SPY": 0.0, "TIP": 0.75},
            "falling_inflation": {"SPY": 0.5, "TIP": 0.0},
        }
    )
    w, r = attribution.environment_segments(weights, returns, lambda _: split)
    assert w.loc[day].to_dict() == pytest.approx(
        {
            "rising_growth": 0.2,
            "falling_growth": 0.2,
            "rising_inflation": 0.6,
            "falling_inflation": 0.2,
            "cash": -0.2,
        }
    )
    assert r.loc[day, "rising_inflation"] == pytest.approx(0.02)
    assert r.loc[day, "cash"] == pytest.approx(0.0001)
    held = (w * r.fillna(0)).sum(axis=1).iloc[0]
    assert held == pytest.approx((weights * returns).sum(axis=1).iloc[0])


def test_a_holding_outside_every_environment_is_an_error():
    day = pd.Timestamp("2024-01-03")
    split = pd.DataFrame({e: {"SPY": 0.0} for e in config.ENVIRONMENTS})
    with pytest.raises(ValueError, match="SPY"):
        attribution.environment_segments(
            frame({"SPY": 1.0, CASH: 0.0}, day),
            frame({"SPY": 0.01, CASH: 0.0}, day),
            lambda _: split,
        )


# --- the checks (P10) ------------------------------------------------------------------------


def borrowing_result():
    """The hand result with a second day on which BIL has no price."""
    result, prices, interest = hand_result()
    day = pd.Timestamp("2024-01-04")
    extra = lambda frame_, row: pd.concat([frame_, pd.DataFrame([row], index=[day])])  # noqa: E731
    prices = extra(prices, {"A": 111.0, CASH: np.nan})
    nav = pd.concat([result.nav, pd.Series([1.16], index=[day])])
    weights = extra(result.weights, result.weights.iloc[-1].to_dict())
    zeros = pd.Series(0.0, index=nav.index)
    broken = backtest.BacktestResult(nav, weights, result.trades, result.targets, zeros, zeros)
    return broken, prices


def test_a_missing_price_on_a_borrowing_day_fails_the_check_instead_of_vanishing():
    broken, prices = borrowing_result()
    parts = attribution.daily_parts(broken, prices)
    assert parts.gap.isna().iloc[-1]
    failures = attribution.check_parts("erp", parts)
    assert len(failures) == 1 and "1 days missing" in failures[0]


def test_weights_that_do_not_sum_to_one_fail_the_check():
    result, prices, _ = hand_result()
    parts = attribution.daily_parts(result, prices)
    assert attribution.check_parts("erp", parts) == []
    skewed = attribution.DailyParts(
        parts.weights * 1.01, parts.returns, parts.financing, parts.costs, parts.total, parts.gap
    )
    assert "do not sum to 1" in attribution.check_parts("erp", skewed)[0]


def test_period_effects_that_miss_active_return_fail_the_check():
    good = {"gap": 1e-15}
    periods = {
        "M": {"by_asset": {"2024-01": good, "2024-02": {"gap": 0.0001}}},
        None: {"by_asset": {"full": {"gap": float("nan")}}},
    }
    failures = attribution.check_periods("erp", periods)
    assert failures == [
        "erp by_asset (M): effects off in 2024-02",
        "erp by_asset (full period): effects off in full",
    ]


def test_strategy_and_benchmark_must_cover_the_same_days():
    result, prices, _ = hand_result()
    parts = attribution.daily_parts(result, prices)
    short = attribution.DailyParts(
        *(getattr(parts, f).iloc[:0] for f in parts.__dataclass_fields__)
    )
    with pytest.raises(ValueError, match="different days"):
        attribution.require_same_days("erp", short, parts)


def test_a_new_target_s_split_is_used_from_the_day_after_its_trade():
    # Signal on the 2nd, traded at the close of the 3rd: the 3rd's return was earned on the
    # old holdings, so it keeps the old split; the 4th uses the new one.
    days = pd.bdate_range("2024-01-01", periods=4)
    old, new = pd.DataFrame({"x": [1.0]}), pd.DataFrame({"x": [2.0]})
    schedule = pd.Series([days[0], days[1]], index=[days[0], days[2]])
    lookup = attribution.split_lookup(schedule, {days[0]: old, days[1]: new}, days, ["SPY"])
    assert lookup(days[2]) is old
    assert lookup(days[3]) is new


# --- the full report on a synthetic snapshot --------------------------------------------------


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp("attribution")
    write_long_raw(root / "raw" / "run1")
    return root, data.build(root / "raw" / "run1", root).snapshot_hash


def test_report_effects_sum_to_active_return_and_rerun_identically(snapshot, tmp_path):
    root, hash_ = snapshot
    reports = tmp_path / "reports"
    args = ["--snapshot", hash_]
    assert attribution.main(args, data_dir=root, reports_dir=reports) == 0
    folder = reports / hash_
    first = {p.name: p.read_bytes() for p in folder.iterdir()}
    attribution.main(args, data_dir=root, reports_dir=reports)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == first

    summary = json.loads((folder / "summary.json").read_text())
    assert summary["failures"] == []
    assert set(summary["strategies"]) == set(config.ATTRIBUTION_STRATEGIES)
    for result in summary["strategies"].values():
        full = result["full_period"]
        active = full["return"] - full["benchmark"]
        assert full["active"] == pytest.approx(active, abs=1e-15)
        for view in ("by_environment", "by_asset"):
            effects = full[view]
            total = sum(sum(v.values()) for v in effects["segments"].values())
            total += effects["financing"] + effects["trading_costs"]
            assert abs(total - active) < config.ATTRIBUTION_TOLERANCE
        assert all(
            math.isclose(v["selection"], 0.0, abs_tol=1e-15)
            for v in full["by_asset"]["segments"].values()
        )
        assert result["max_gap"] < config.ATTRIBUTION_TOLERANCE


def test_the_split_is_the_one_behind_each_traded_target(snapshot):
    # The basket positions rebuilt from the signal's covariance, summed by asset, must be
    # proportional to the risky target actually traded (volatility targeting scales them all).
    root, hash_ = snapshot
    prices = data.load_prices(root, hash_)
    built = construct.build_targets(prices)
    targets = built.weights[config.ENVIRONMENT_SPLIT_STRATEGY]
    for signal in targets.index[:: max(len(targets) // 6, 1)]:
        sigma = attribution.signal_covariance(prices, signal)
        erp = construct.environment_risk_parity(sigma)
        positions = sum(
            erp.baskets[e].reindex(sigma.index, fill_value=0.0) * erp.basket_scale[e]
            for e in config.ENVIRONMENTS
        )
        traded = targets.loc[signal, sigma.index]
        ratio = traded / positions
        assert ratio.max() - ratio.min() < 1e-9 * ratio.mean()


def test_a_failed_check_blocks_the_report(snapshot, tmp_path, monkeypatch):
    root, hash_ = snapshot
    real = attribution.run
    monkeypatch.setattr(
        attribution, "run", lambda p, m: {**real(p, m), "failures": ["forced for the test"]}
    )
    args = ["--snapshot", hash_]
    assert attribution.main(args, data_dir=root, reports_dir=tmp_path) == 1
    assert "forced for the test" in (tmp_path / hash_ / "summary.md").read_text()
