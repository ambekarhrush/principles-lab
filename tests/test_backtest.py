"""Step 4 tests: the back-test engine (P7, P8, P9, P10).

Hand-checked examples use two risky assets, A and B, plus cash (BIL), over a few days,
with the arithmetic in comments. The portfolio starts at the first signal's close with
1.0 of net asset value (NAV) held in BIL.
"""

import json

import numpy as np
import pandas as pd
import pytest

from plab import backtest, config, data

CASH = config.CASH_ASSET


def table(rows: dict[str, list[float]], days: list[str]) -> pd.DataFrame:
    return pd.DataFrame(rows, index=pd.DatetimeIndex(days), dtype=float)


def target(day: str, **weights: float) -> pd.DataFrame:
    return pd.DataFrame(weights, index=pd.DatetimeIndex([day]), dtype=float)


DAYS = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
# A rises 10% twice; B is flat, then falls 10%; cash is flat.
PRICES = table({"A": [100, 100, 110, 121], "B": [100, 100, 100, 90], CASH: [100] * 4}, DAYS)
HALF_HALF = target(DAYS[0], A=0.5, B=0.5, BIL=0.0)


def run(prices, targets, rate=0.0, **kwargs):
    settings = {"band": 1.0, "cost": 0.0, "lag": 1} | kwargs
    rates = rate if isinstance(rate, pd.Series) else pd.Series(rate, index=prices.index)
    return backtest.run_backtest(prices, targets, rates, **settings)


# --- hand-checked examples -----------------------------------------------------------------


def test_cost_free_run_drifts_between_rebalances():
    # Signal at day 0's close, trade at day 1's: A .5, B .5 (0.005 units of each at 100).
    # Day 2: A .55 + B .50 = 1.05.  Day 3: A .605 + B .45 = 1.055.
    result = run(PRICES, HALF_HALF)
    assert result.nav.tolist() == pytest.approx([1.0, 1.0, 1.05, 1.055], abs=1e-15)
    assert result.weights.loc[DAYS[2], "A"] == pytest.approx(0.55 / 1.05)
    assert result.weights.loc[DAYS[3], "B"] == pytest.approx(0.45 / 1.055)
    trade = result.trades.iloc[0]
    assert (str(trade["date"].date()), str(trade["signal_date"].date())) == (DAYS[1], DAYS[0])
    assert trade["reason"] == "initial"


def test_without_a_lag_the_trade_is_at_the_signal_close():
    result = run(PRICES, HALF_HALF, lag=0)
    assert str(result.trades.iloc[0]["date"].date()) == DAYS[0]
    assert result.nav.tolist() == pytest.approx([1.0, 1.0, 1.05, 1.055], abs=1e-15)


def test_costs_are_five_basis_points_of_every_etf_trade():
    # Selling 1.0 of BIL and buying .5 of A and .5 of B trades 2.0: cost .0005 x 2 = .001.
    # The cost comes out of the cash line, which becomes a .001 loan: NAV .999.
    # Day 2: .55 + .50 - .001 = 1.049.  Day 3: .605 + .45 - .001 = 1.054.
    result = run(PRICES, HALF_HALF, cost=0.0005)
    assert result.nav.tolist() == pytest.approx([1.0, 0.999, 1.049, 1.054], abs=1e-15)
    trade = result.trades.iloc[0]
    assert trade["traded"] == pytest.approx(2.0)
    assert trade["cost"] == pytest.approx(0.001)
    assert trade["turnover"] == pytest.approx(1.0)  # half of .5 + .5 + 1.0
    assert result.costs.sum() == pytest.approx(0.001)


def test_borrowing_pays_the_rate_for_each_calendar_night():
    # Thursday signal, Friday trade: A 1.5, loan .5. Prices are flat.
    # Friday to Monday is three nights at Friday's 4.5%: .5 x .045 x 3/360 = .0001875.
    # Monday to Tuesday is one night at Monday's 10%: .5001875 x .10 / 360.
    days = ["2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09"]
    prices = table({"A": [100] * 4, "B": [100] * 4, CASH: [100] * 4}, days)
    rates = pd.Series([0.0, 0.045, 0.10, 0.0], index=pd.DatetimeIndex(days))
    result = run(prices, target(days[0], A=1.5, B=0.0, BIL=-0.5), rate=rates)
    monday = 1 - 0.0001875
    tuesday = monday - 0.5001875 * 0.10 / 360
    assert result.nav.tolist() == pytest.approx([1.0, 1.0, monday, tuesday], abs=1e-15)
    assert result.financing.sum() == pytest.approx(0.0001875 + 0.5001875 * 0.10 / 360)
    assert result.weights.loc[days[1], CASH] == pytest.approx(-0.5)


def test_cash_held_earns_the_cash_etf_return():
    # .5 in BIL, which rises 0.02%: NAV 1 + .5 x .0002 = 1.0001. No borrowing cost applies.
    days = DAYS[:3]
    prices = table({"A": [100] * 3, "B": [100] * 3, CASH: [100, 100, 100.02]}, days)
    result = run(prices, target(days[0], A=0.5, B=0.0, BIL=0.5), rate=0.05)
    assert result.nav.iloc[-1] == pytest.approx(1.0001, abs=1e-15)
    assert result.financing.sum() == 0.0


def test_drift_beyond_the_band_rebalances_the_next_day():
    # Day 2: A is .55 / 1.05 = 52.38%, a 2.38-point drift: no trade.
    # Day 3: A is .605 / 1.105 = 54.75%, 4.75 points: trade back to 50/50 at day 4's close.
    days = [*DAYS, "2024-01-08"]
    prices = table({"A": [100, 100, 110, 121, 121], "B": [100] * 5, CASH: [100] * 5}, days)
    result = run(prices, HALF_HALF, band=0.025)
    band = result.trades[result.trades["reason"] == "band"]
    assert len(band) == 1
    assert (str(band.iloc[0]["date"].date()), str(band.iloc[0]["signal_date"].date())) == (
        days[4],
        days[3],
    )
    assert band.iloc[0]["drift"] == pytest.approx(0.605 / 1.105 - 0.5)
    assert result.weights.loc[days[4], ["A", "B"]].tolist() == pytest.approx([0.5, 0.5])


@pytest.mark.parametrize(("drift", "trades"), [(0.024, False), (0.025, False), (0.026, True)])
def test_band_is_strict(drift, trades):
    weights = pd.Series({"A": 0.5 + drift, "B": 0.5 - drift, CASH: 0.0})
    goal = pd.Series({"A": 0.5, "B": 0.5, CASH: 0.0})
    assert backtest.max_drift(weights, goal) == pytest.approx(drift)
    assert backtest.breaches_band(weights, goal, band=0.025) == trades


def test_band_watches_borrowing_too():
    # A .75, B .75, loan .5. Both fall 4%: A and B are .72 / .94 = 76.6% (1.6-point drift),
    # but the loan is .5 / .94 = 53.2% of NAV: a 3.2-point drift, so the band trips.
    prices = table({"A": [100, 100, 96, 96], "B": [100, 100, 96, 96], CASH: [100] * 4}, DAYS)
    result = run(prices, target(DAYS[0], A=0.75, B=0.75, BIL=-0.5), band=0.025)
    band = result.trades[result.trades["reason"] == "band"]
    assert band.iloc[0]["drift"] == pytest.approx(0.5 / 0.94 - 0.5)


def test_month_end_target_replaces_the_old_one():
    targets = pd.concat([HALF_HALF, target(DAYS[2], A=0.2, B=0.8, BIL=0.0)])
    result = run(PRICES, targets)
    assert result.trades["reason"].tolist() == ["initial", "month_end"]
    assert result.weights.loc[DAYS[3], ["A", "B"]].tolist() == pytest.approx([0.2, 0.8])


# --- schedule and look-ahead ---------------------------------------------------------------


def test_schedule_trades_lag_days_after_each_signal_and_drops_ones_past_the_data():
    index = pd.bdate_range("2024-01-01", periods=5)
    schedule = backtest.rebalance_schedule(index, index[[0, 2, 4]], lag=1)
    assert schedule == {1: 0, 3: 2}


def synthetic(days=160, seed=3) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """Random prices, month-end targets that switch between geared and ungeared, rates."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2021-01-01", periods=days)
    moves = rng.normal(0.0003, 0.012, size=(days, 3))
    prices = pd.DataFrame(100 * np.cumprod(1 + moves, axis=0), index=index, columns=["A", "B", "C"])
    prices[CASH] = 100 * np.cumprod(np.full(days, 1.00008))
    month_ends = prices.groupby(index.to_period("M")).tail(1).index[:-1]
    rows = []
    for i, _ in enumerate(month_ends):
        risky = rng.dirichlet([2, 2, 2]) * (1.6 if i % 2 else 0.8)
        rows.append([*risky, 1 - risky.sum()])
    targets = pd.DataFrame(rows, index=month_ends, columns=["A", "B", "C", CASH])
    rates = pd.Series(np.linspace(0.01, 0.05, days), index=index)
    return prices, targets, rates


@pytest.mark.parametrize("lag", [0, 1, 2])
def test_engine_matches_the_independent_recalculation(lag):
    prices, targets, rates = synthetic()
    settings = {"band": 0.025, "cost": 0.0005, "lag": lag}
    result = backtest.run_backtest(prices, targets, rates, **settings)
    assert (result.trades["reason"] == "band").any()
    assert (result.weights[CASH] > 0).any() and (result.weights[CASH] < 0).any()
    check = backtest.recalculate(prices, targets, rates, **settings)
    assert backtest.reconcile(result, check) == []
    assert np.abs(result.nav - check.nav).max() < 1e-12


def test_reconcile_reports_a_different_trade_list():
    prices, targets, rates = synthetic()
    result = backtest.run_backtest(prices, targets, rates, band=0.025, cost=0.0005, lag=1)
    check = backtest.recalculate(prices, targets, rates, band=0.05, cost=0.0005, lag=1)
    assert any("trade lists differ" in p for p in backtest.reconcile(result, check))


def test_without_a_lag_a_band_trade_is_at_the_close_that_trips_it():
    # As the band example, but the day-3 drift (A at .605 / 1.105) is traded at day 3's close.
    prices = table({"A": [100, 100, 110, 121], "B": [100] * 4, CASH: [100] * 4}, DAYS)
    result = run(prices, HALF_HALF, band=0.025, lag=0)
    band = result.trades[result.trades["reason"] == "band"]
    assert [str(d.date()) for d in band["date"]] == [DAYS[3]]
    assert result.weights.loc[DAYS[3], ["A", "B"]].tolist() == pytest.approx([0.5, 0.5])


def test_later_prices_do_not_change_earlier_results():
    prices, targets, rates = synthetic()
    cut = prices.index[90]
    changed = prices.copy()
    changed.loc[changed.index > cut, "A"] *= 1.5
    a = backtest.run_backtest(prices, targets, rates, band=0.025, cost=0.0005, lag=1)
    b = backtest.run_backtest(changed, targets, rates, band=0.025, cost=0.0005, lag=1)
    assert np.allclose(a.nav.loc[:cut], b.nav.loc[:cut], rtol=0, atol=1e-15)


def test_no_trade_happens_on_or_before_its_signal():
    prices, targets, rates = synthetic()
    trades = backtest.run_backtest(prices, targets, rates, band=0.01, cost=0.0005, lag=1).trades
    assert (trades["date"] > trades["signal_date"]).all()


def test_held_asset_without_a_price_is_refused():
    prices = PRICES.copy()
    prices.loc[DAYS[2], "A"] = np.nan
    with pytest.raises(ValueError, match="A"):
        run(prices, HALF_HALF)


def test_asset_not_yet_held_may_lack_prices():
    prices = PRICES.copy()
    prices["C"] = np.nan
    targets = HALF_HALF.assign(C=0.0)
    assert run(prices, targets).nav.iloc[-1] == pytest.approx(1.055)


# --- rates ------------------------------------------------------------------------------------


def test_borrowing_rate_uses_effr_until_sofr_starts_then_sofr_plus_spread():
    effr_days = pd.to_datetime(["2018-04-02", "2018-04-03", "2018-04-04"])
    macro = {
        "EFFR": pd.DataFrame({"date": effr_days, "value": [1.68, 1.69, np.nan]}),
        "SOFR": pd.DataFrame(
            {"date": pd.to_datetime(["2018-04-03", "2018-04-05"]), "value": [1.83, 1.75]}
        ),
    }
    index = pd.DatetimeIndex(["2018-04-02", "2018-04-03", "2018-04-04", "2018-04-05"])
    rate = backtest.borrowing_rate(macro, index, spread=0.005)
    # 04-04 has no SOFR print, so the 04-03 rate carries forward.
    assert rate.tolist() == pytest.approx([0.0218, 0.0233, 0.0233, 0.0225])


def test_a_rate_too_old_is_not_carried_forward():
    rates = pd.Series([0.02], index=pd.DatetimeIndex(["2024-01-01"]))
    index = pd.DatetimeIndex(["2024-01-02", "2024-01-08", "2024-01-09"])
    carried = backtest._on_days(rates, index, max_age=7)
    assert carried.iloc[:2].tolist() == [0.02, 0.02]  # 1 and 7 days old
    assert np.isnan(carried.iloc[2])  # 8 days old


def test_tbill_discount_is_converted_to_a_money_market_yield():
    # 5% discount on a 91-day bill: price 1 - .05 x 91/360 = .987361; the bill pays
    # .012639 on that price over 91 days, an act/360 yield of 360 x .05 / (360 - 4.55).
    discount = pd.Series([0.05])
    assert backtest.money_market_yield(discount).iloc[0] == pytest.approx(18 / 355.45)


def test_daily_rate_accrues_over_calendar_days():
    index = pd.DatetimeIndex(["2024-01-05", "2024-01-08"])
    rates = pd.Series([0.036, 0.0], index=index)
    assert backtest.accrual(rates).tolist() == pytest.approx([0.0, 0.036 * 3 / 360])


# --- the real pipeline on a fixture snapshot -----------------------------------------------


def write_daily_rates(raw):
    """Daily prints for the rate series the back-test needs (the shared fixture has one)."""
    days = pd.bdate_range("2007-12-03", "2008-03-31")
    rows = [{"date": str(d.date()), "realtime_start": str(d.date()), "value": "2"} for d in days]
    for series in (*config.FINANCING_SERIES, config.RISK_FREE_SERIES):
        (raw / f"macro_{series}.json").write_text(json.dumps(rows))


def test_stale_rates_stop_the_run(tmp_path):
    from test_data import write_raw

    write_raw(tmp_path / "raw" / "run1")  # every rate printed once, in 2007
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    with pytest.raises(ValueError, match="rate missing or older than"):
        backtest.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=tmp_path / "r")


def test_report_is_written_reconciled_and_reproducible(tmp_path):
    from test_data import write_raw

    write_raw(tmp_path / "raw" / "run1")
    write_daily_rates(tmp_path / "raw" / "run1")
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    reports = tmp_path / "reports"
    assert backtest.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports) == 0
    folder = reports / snapshot
    first = {p.name: p.read_bytes() for p in folder.iterdir()}
    backtest.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == first
    summary = json.loads((folder / "summary.json").read_text())
    assert summary["failures"] == []
    assert set(summary["strategies"]) == set(config.STRATEGIES)
    assert summary["recalculation_max_gap"] < config.RECALCULATION_TOLERANCE
