"""Step D3 tests: the size of a shock, the links between markets, and the moves they give (P15).

Made-up data with answers worked out by hand; no test touches the network. Unless a test says
otherwise, every market has one value a week, on Fridays, and only the named ones ever move.
"""

import json
import math
from dataclasses import asdict, replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from plab import config, market, shocks
from plab.shocks import Driver, Link, Move, Shocks
from plab.valuation import Market

LAST_FRIDAY = pd.Timestamp("2026-12-18")
WEEKS = config.LIVE_LINK_WEEKS
RATES_UP, EQUITIES_UP = Driver("rates", 1), Driver("equities", 1)


def fridays(count: int) -> pd.DatetimeIndex:
    return pd.date_range(end=LAST_FRIDAY, periods=count, freq="W-FRI")


def make_tables(days, prices=None, levels=None) -> market.Tables:
    """Tables on the given days: named markets take the given paths, the rest stay constant.

    A missing number (NaN) in a path means that nothing was published that day.
    """
    adjusted = pd.DataFrame(100.0, index=days, columns=market.tickers())
    for ticker, path in (prices or {}).items():
        adjusted[ticker] = path
    paths = {s: np.full(len(days), v) for s, v in config.LIVE_LEVELS_AT_START.items()}
    paths |= levels or {}
    long = pd.concat([pd.DataFrame({"series": s, "date": days, "value": p})
                      for s, p in paths.items()], ignore_index=True).dropna()
    splits = pd.DataFrame({"ticker": [], "date": pd.to_datetime([]), "factor": []})
    # Raw closes are deliberately useless: everything here must come from adjusted closes.
    raw = pd.DataFrame(np.arange(1.0, len(days) + 1)[:, None] * np.ones(adjusted.shape[1]),
                       index=days, columns=adjusted.columns)
    return market.Tables("testhash", raw, adjusted, long, splits)


def price_path(changes) -> np.ndarray:
    """A price that starts at 100 and then makes each percentage change."""
    return 100 * np.cumprod(np.r_[1.0, 1 + np.asarray(changes)])


def level_path(changes, start=0.05) -> np.ndarray:
    return start + np.cumsum(np.r_[0.0, changes])


def rates_and_tlt(weeks: int, noise: float = 0.01) -> tuple[np.ndarray, np.ndarray]:
    """Weekly changes with a known answer: TLT = 0.002 - 10 x rates, plus noise.

    Rates go up and down by 0.10 points in turn, and the noise is +,+,-,-, so over any multiple
    of four weeks both average zero and are unrelated. The fitted slope is then exactly -10.
        sum of squared rate changes  = weeks x 0.001^2
        sum of squared errors        = weeks x noise^2
        t = -10 / sqrt((weeks x noise^2 / (weeks - 2)) / (weeks x 0.001^2))
          = -10 x 0.001 x sqrt(weeks - 2) / noise
    """
    rates = np.resize([0.001, -0.001], weeks)
    errors = np.resize([noise, noise, -noise, -noise], weeks)
    return rates, 0.002 - 10 * rates + errors


def linked_tables(weeks: int = WEEKS, noise: float = 0.01) -> market.Tables:
    rates, tlt = rates_and_tlt(weeks, noise)
    return make_tables(fridays(weeks + 1), {"TLT": price_path(tlt)}, {"DGS10": level_path(rates)})


# --- sizes -------------------------------------------------------------------------------


def test_sizes_are_percentiles_of_absolute_daily_moves():
    # Eleven moves of 0.00, 0.01 ... 0.10 points, in mixed order and with mixed signs.
    # Sorted, move number 0 is the smallest and 10 the largest, so
    #   median = number 5 = 0.05; 90th = number 9 = 0.09; 99th = number 9.9 = 0.099.
    steps = np.array([3, -10, 0, 7, -1, 5, -8, 2, 9, -4, 6]) / 10_000
    days = pd.bdate_range("2026-12-01", periods=12)
    found = shocks.measure(make_tables(days, levels={"DGS10": level_path(steps)}))
    assert found.sizes["rates"] == pytest.approx((0.0005, 0.0009, 0.00099))
    assert found.days["rates"] == 11


def test_a_share_is_sized_in_percent_from_adjusted_closes():
    # 100 -> 110 -> 99: +10% then -10%. Every percentile of (0.10, 0.10) is 0.10.
    days = pd.bdate_range("2026-12-01", periods=3)
    found = shocks.measure(make_tables(days, {"SPY": [100, 110, 99], "NVDA": [100, 110, 99]}))
    assert found.sizes["equities"] == pytest.approx((0.1, 0.1, 0.1))
    assert found.sizes["NVDA"] == pytest.approx((0.1, 0.1, 0.1))


def test_a_missing_day_is_skipped_not_counted_as_no_move():
    # 5.00%, nothing, 5.10%: one move of 0.10 points between the two published values.
    days = pd.bdate_range("2026-12-01", periods=3)
    found = shocks.measure(make_tables(days, levels={"DGS10": [0.05, np.nan, 0.051]}))
    assert found.days["rates"] == 1
    assert found.sizes["rates"] == pytest.approx((0.001, 0.001, 0.001))


def test_moves_older_than_the_window_are_left_out():
    # A 50% fall eleven years ago, then one move of 2% inside the ten years.
    days = pd.DatetimeIndex(["2015-06-01", "2015-06-02", "2026-12-17", "2026-12-18"])
    adjusted = {"SPY": [200, 100, 100, 102]}
    found = shocks.measure(make_tables(days, adjusted))
    assert config.LIVE_SHOCK_YEARS == 10
    assert found.days["equities"] == 2  # the move into 17 December 2026 is zero, then 2%
    assert found.sizes["equities"][2] < 0.021


def test_every_driver_and_company_is_measured():
    found = shocks.measure(linked_tables())
    everything = set(config.LIVE_DRIVERS) | set(config.LIVE_COMPANIES)
    assert set(found.sizes) == set(found.days) == set(found.links) == everything
    assert found.snapshot == "testhash"


# --- links -------------------------------------------------------------------------------


def test_a_known_slope_and_its_t():
    link = shocks.measure(linked_tables()).links["rates"]["TLT"]
    assert link.slope == pytest.approx(-10)
    assert link.t == pytest.approx(-10 * 0.001 * math.sqrt(WEEKS - 2) / 0.01)  # -12.41
    assert link.weeks == WEEKS
    assert link.reliable


def test_an_unrelated_market_is_unreliable_and_does_not_move():
    # The noise alone: +,+,-,- against rates' +,-,+,-. Every four weeks the products cancel.
    rates, _ = rates_and_tlt(WEEKS)
    gold = np.resize([0.01, 0.01, -0.01, -0.01], WEEKS)
    found = shocks.measure(make_tables(fridays(WEEKS + 1), {"GLD": price_path(gold)},
                                       {"DGS10": level_path(rates)}))
    link = found.links["rates"]["GLD"]
    assert link.slope == pytest.approx(0, abs=1e-9)
    assert abs(link.t) < config.LIVE_LINK_MIN_T
    assert not link.reliable
    assert set(shocks.moves(found, (RATES_UP,), 3)) == {"DGS10"}


@pytest.mark.parametrize(("t", "reliable"), [(1.9, False), (-1.9, False), (2.1, True),
                                             (-2.1, True)])
def test_a_link_needs_a_t_of_at_least_two_in_either_direction(t, reliable):
    # From the formula above, noise = 10 x 0.001 x sqrt(weeks - 2) / t gives the t we want.
    rates, _ = rates_and_tlt(WEEKS)
    noise = 0.01 * math.sqrt(WEEKS - 2) / abs(t)
    errors = np.resize([noise, noise, -noise, -noise], WEEKS)
    vix = level_path(math.copysign(10, t) * rates + errors, start=1.0)
    found = shocks.measure(make_tables(fridays(WEEKS + 1),
                                       levels={"DGS10": level_path(rates), "VIXCLS": vix}))
    link = found.links["rates"]["VIXCLS"]
    assert link.t == pytest.approx(t)
    assert link.reliable is reliable


@pytest.mark.parametrize(("weeks", "reliable"), [(config.LIVE_LINK_MIN_WEEKS, True),
                                                 (config.LIVE_LINK_MIN_WEEKS - 1, False)])
def test_a_link_needs_the_minimum_weeks(weeks, reliable):
    link = shocks.measure(linked_tables(weeks)).links["rates"]["TLT"]
    assert link.weeks == weeks
    assert abs(link.t) > 5  # clearly related either way, so only the history decides
    assert link.reliable is reliable


def test_only_the_latest_weeks_are_used():
    # Four more weeks at the start, with the opposite relation, must change nothing.
    rates, tlt = rates_and_tlt(WEEKS)
    early = np.array([0.01, -0.01, 0.01, -0.01])
    tables = make_tables(fridays(WEEKS + 5), {"TLT": price_path(np.r_[20 * early, tlt])},
                         {"DGS10": level_path(np.r_[early, rates])})
    link = shocks.measure(tables).links["rates"]["TLT"]
    assert (link.weeks, link.slope) == (WEEKS, pytest.approx(-10))


@pytest.mark.parametrize("extra", ["2026-12-21", "2026-12-24"])
def test_a_week_whose_friday_has_not_closed_is_ignored(extra):
    # A violent move early in the following week, before its Friday (25 December).
    rates, tlt = rates_and_tlt(WEEKS)
    days = fridays(WEEKS + 1).append(pd.DatetimeIndex([extra]))
    tables = make_tables(days, {"TLT": price_path(np.r_[tlt, 0.5])},
                         {"DGS10": level_path(np.r_[rates, 0.02])})
    link = shocks.measure(tables).links["rates"]["TLT"]
    assert (link.weeks, link.slope) == (WEEKS, pytest.approx(-10))


def test_a_week_counts_once_its_friday_has_closed():
    # The last Friday is itself the last close: its week is the 156th change. The change into it
    # is the only one that is not zero, so dropping that week would leave a constant.
    rates = np.r_[np.zeros(WEEKS - 1), 0.001]
    tlt = np.r_[np.zeros(WEEKS - 1), -0.01]
    link = shocks.measure(make_tables(fridays(WEEKS + 1), {"TLT": price_path(tlt)},
                                      {"DGS10": level_path(rates)})).links["rates"]["TLT"]
    assert link.slope == pytest.approx(-10)


def test_a_weekly_change_runs_from_the_last_value_of_one_week_to_the_last_of_the_next():
    # The same Friday-to-Friday changes, with wild values every Wednesday that must not matter.
    rates, tlt = rates_and_tlt(WEEKS)
    ends = fridays(WEEKS + 1)
    days = ends.append(ends - pd.Timedelta(days=2)).sort_values()
    price, level = np.full(len(days), 500.0), np.full(len(days), 0.5)
    price[1::2], level[1::2] = price_path(tlt), level_path(rates)
    link = shocks.measure(make_tables(days, {"TLT": price}, {"DGS10": level})).links["rates"]["TLT"]
    assert link.slope == pytest.approx(-10)
    assert link.t == pytest.approx(-math.sqrt(WEEKS - 2))


def test_a_week_with_no_value_is_left_out_not_filled_with_the_old_one():
    # TLT has no price in week 50. The changes into and out of that week are both unknown, so two
    # of the 156 weeks go. Filling the gap would give a zero change and keep all of them.
    rates, tlt = rates_and_tlt(WEEKS, noise=0.0)
    price = price_path(tlt)
    price[50] = np.nan
    link = shocks.measure(make_tables(fridays(WEEKS + 1), {"TLT": price},
                                      {"DGS10": level_path(rates)})).links["rates"]["TLT"]
    assert link.weeks == WEEKS - 2
    assert link.slope == pytest.approx(-10)  # exact without the two weeks, not with a zero


def test_a_week_in_which_nothing_at_all_was_published_is_left_out():
    # The whole row is gone, for every market, rather than one value in it.
    rates, tlt = rates_and_tlt(WEEKS, noise=0.0)
    keep = np.arange(WEEKS + 1) != 50
    link = shocks.measure(make_tables(
        fridays(WEEKS + 1)[keep], {"TLT": price_path(tlt)[keep]},
        {"DGS10": level_path(rates)[keep]})).links["rates"]["TLT"]
    assert link.weeks == WEEKS - 2


def test_which_markets_have_a_link():
    found = shocks.measure(linked_tables())
    every = set(market.tickers()) | set(config.LIVE_LEVELS_AT_START)
    without = {"SP500", *config.LIVE_UNLINKED}
    assert set(found.links["rates"]) == every - without - {"DGS10"}  # nor a driver to itself
    assert all(found.links[company] == {} for company in config.LIVE_COMPANIES)  # P15


def test_constant_and_missing_series_are_unreliable_and_raise_nothing():
    tables = linked_tables()
    adjusted = tables.adjusted.drop(columns=["EEM"])  # no such column
    adjusted["IBIT"] = np.nan  # a column with nothing in it
    levels = tables.levels[tables.levels["series"] != "VIXCLS"]
    found = shocks.measure(market.Tables("x", tables.close, adjusted, levels, tables.splits))
    links = found.links
    assert links["rates"]["SPY"] == Link(0.0, 0.0, WEEKS, False)  # constant market
    assert links["equities"]["TLT"] == Link(0.0, 0.0, WEEKS, False)  # constant driver
    for missing in (links["rates"]["EEM"], links["rates"]["VIXCLS"], links["emerging"]["TLT"],
                    links["crypto"]["TLT"]):
        assert missing == Link(0.0, 0.0, 0, False)
    assert found.days["crypto"] == 0 and found.sizes["crypto"] == (0.0, 0.0, 0.0)
    assert found.sizes["equities"] == (0.0, 0.0, 0.0)


def test_steady_growth_is_constant_even_after_rounding():
    # Exactly +0.1% every week, but rounding makes the changes differ in the 16th decimal. Two
    # such series share those tiny differences and would look perfectly related.
    steady = 100 * 1.001 ** np.arange(WEEKS + 1)
    found = shocks.measure(make_tables(fridays(WEEKS + 1), {"SPY": steady, "XLK": steady}))
    assert found.links["equities"]["XLK"] == Link(0.0, 0.0, WEEKS, False)


def test_a_perfect_fit_still_gives_finite_numbers():
    found = shocks.measure(linked_tables(noise=0.0))
    assert found.links["rates"]["TLT"].reliable
    json.dumps(asdict(found), allow_nan=False)


# --- moves -------------------------------------------------------------------------------


def make_shocks() -> Shocks:
    """Round numbers, so each expected move below is one multiplication."""
    sizes = {d: (0.01, 0.02, 0.04) for d in (*config.LIVE_DRIVERS, *config.LIVE_COMPANIES)}
    sizes["rates"] = (0.0003, 0.0009, 0.0016)
    links = {d: {} for d in sizes}
    links["rates"] = {"TLT": Link(-15.0, -9.0, 156, True), "SPY": Link(-2.0, -1.0, 156, False),
                      "XLK": Link(-10.0, -3.0, 156, True), "VIXCLS": Link(5.0, 3.0, 156, True)}
    links["equities"] = {"XLK": Link(1.25, 20.0, 156, True), "TLT": Link(0.1, 2.5, 156, True),
                         "VIXCLS": Link(-1.5, -12.0, 156, True),
                         "DGS10": Link(0.01, 2.2, 156, True)}
    links["NVDA"] = {"XLK": Link(0.4, 15.0, 156, True)}
    return Shocks("testhash", sizes, {d: 2500 for d in sizes}, links)


def test_one_driver_moves_itself_and_its_reliable_links():
    found = make_shocks()
    moved = shocks.moves(found, (RATES_UP,), 3)
    assert set(moved) == {"DGS10", "TLT", "XLK", "VIXCLS"}  # not SPY: that link is unreliable
    assert moved["DGS10"] == Move("DGS10", 0.0016, "direct", None, "rates")
    assert moved["TLT"] == Move("TLT", pytest.approx(-0.024), "measured",
                                found.links["rates"]["TLT"], "rates")  # -15 x 0.0016


def test_the_other_direction_reverses_every_move():
    up = shocks.moves(make_shocks(), (RATES_UP,), 2)
    down = shocks.moves(make_shocks(), (Driver("rates", -1),), 2)
    assert down["DGS10"].size == -0.0009
    assert {i: -m.size for i, m in down.items()} == {i: m.size for i, m in up.items()}


@pytest.mark.parametrize(("severity", "size"), [(1, 0.01), (2, 0.02), (3, 0.04)])
def test_severity_picks_the_size(severity, size):
    assert shocks.moves(make_shocks(), (EQUITIES_UP,), severity)["SPY"].size == size


def test_no_severity_or_no_driver_moves_nothing():
    assert shocks.moves(make_shocks(), (RATES_UP,), 0) == {}
    assert shocks.moves(make_shocks(), (), 3) == {}


@pytest.mark.parametrize("order", [1, -1])
def test_two_drivers_take_the_larger_move_never_the_sum(order):
    moved = shocks.moves(make_shocks(), (RATES_UP, EQUITIES_UP)[::order], 3)
    # Direct moves win: rates' own move, not the 0.01 x 0.04 = 0.0004 implied by shares.
    assert moved["DGS10"] == Move("DGS10", 0.0016, "direct", None, "rates")
    assert moved["SPY"] == Move("SPY", 0.04, "direct", None, "equities")
    # XLK: -10 x 0.0016 = -1.6% from rates, 1.25 x 0.04 = +5% from shares. The sum is 3.4%.
    assert (moved["XLK"].size, moved["XLK"].via) == (pytest.approx(0.05), "equities")
    # TLT: -15 x 0.0016 = -2.4% from rates, 0.1 x 0.04 = +0.4% from shares: larger in size,
    # though it is the smaller number.
    assert (moved["TLT"].size, moved["TLT"].via) == (pytest.approx(-0.024), "rates")
    # VIX: +0.8 points from rates, -6 points from shares.
    assert (moved["VIXCLS"].size, moved["VIXCLS"].via) == (pytest.approx(-0.06), "equities")


@pytest.mark.parametrize("order", [1, -1])
def test_a_direct_move_wins_even_when_the_implied_one_is_larger(order):
    found = make_shocks()
    found.links["equities"]["DGS10"] = Link(1.0, 5.0, 156, True)  # implies 0.04, over 0.0016
    moved = shocks.moves(found, (RATES_UP, EQUITIES_UP)[::order], 3)
    assert moved["DGS10"] == Move("DGS10", 0.0016, "direct", None, "rates")


def test_a_company_moves_by_its_own_history_and_an_unknown_one_not_at_all():
    nvidia, stranger = Driver("company", -1, "NVDA"), Driver("company", -1, "ZZZZ")
    moved = shocks.moves(make_shocks(), (nvidia,), 3)
    assert moved["NVDA"] == Move("NVDA", -0.04, "direct", None, "NVDA")
    assert set(moved) == {"NVDA"}  # its link to technology is not used (P15)
    assert shocks.moves(make_shocks(), (stranger,), 3) == {}
    # Beside a known driver, the unknown company simply adds nothing.
    assert shocks.moves(make_shocks(), (stranger, nvidia), 3) == moved


def test_a_driver_knows_its_key_and_its_input():
    assert (RATES_UP.key, RATES_UP.input) == ("rates", "DGS10")
    nvidia = Driver("company", 1, "NVDA")
    assert (nvidia.key, nvidia.input) == ("NVDA", "NVDA")


@pytest.mark.parametrize(("drivers", "severity", "reason"), [
    ((Driver("growth", 1),), 1, "not a driver"),
    ((Driver("NVDA", 1),), 1, "not a driver"),
    ((Driver("rates", 0),), 1, "direction"),
    ((Driver("rates", 2),), 1, "direction"),
    ((RATES_UP,), 4, "severity"),
    ((RATES_UP,), -1, "severity"),
    ((RATES_UP, EQUITIES_UP, Driver("gold", 1)), 1, "at most"),
    ((RATES_UP, Driver("rates", -1)), 1, "twice"),
    ((Driver("company", 1, "NVDA"), Driver("company", 1, "NVDA")), 1, "twice"),
])
def test_a_record_that_makes_no_sense_is_refused(drivers, severity, reason):
    with pytest.raises(ValueError, match=reason):
        shocks.moves(make_shocks(), drivers, severity)


# --- applying moves ----------------------------------------------------------------------


def make_market() -> Market:
    return Market(date(2026, 12, 24), close={"SPY": 700.0, "TLT": 80.0, "GLD": 400.0},
                  adjusted={"SPY": 690.0, "TLT": 78.0, "GLD": 400.0},
                  anchors={config.LIVE_START: {"SPY": 680.0}},
                  levels={"DGS10": 0.05, "SP500": 7000.0, "DEXINUS": 90.0, "VIXCLS": 0.16})


def moved(**sizes: float) -> dict[str, Move]:
    return {i: Move(i, size, "direct", None, "test") for i, size in sizes.items()}


def test_a_share_moves_by_a_percentage_in_both_prices():
    after = shocks.apply(make_market(), moved(TLT=-0.10))
    assert after.close["TLT"] == pytest.approx(72.0)
    assert after.adjusted["TLT"] == pytest.approx(70.2)
    assert (after.close["SPY"], after.close["GLD"], after.levels) == (
        700.0, 400.0, make_market().levels)


def test_a_yield_moves_by_points_and_a_currency_by_a_percentage():
    after = shocks.apply(make_market(), moved(DGS10=0.0016, VIXCLS=-0.02, DEXINUS=0.01))
    assert after.levels["DGS10"] == pytest.approx(0.0516)  # 5.00% to 5.16%
    assert after.levels["VIXCLS"] == pytest.approx(0.14)
    assert after.levels["DEXINUS"] == pytest.approx(90.9)
    assert after.levels["SP500"] == 7000.0


def test_the_index_level_moves_with_its_fund():
    after = shocks.apply(make_market(), moved(SPY=-0.04))
    assert after.close["SPY"] == pytest.approx(672.0)
    assert after.levels["SP500"] == pytest.approx(6720.0)


def test_applying_moves_leaves_the_market_it_was_given_alone():
    now = make_market()
    after = shocks.apply(now, moved(SPY=-0.04, DGS10=0.001))
    assert now == make_market()
    assert (after.day, after.anchors) == (now.day, now.anchors)
    assert shocks.apply(now, {}) == now


@pytest.mark.parametrize("size", [-1.0, -1.5, float("nan")])
def test_a_fall_of_the_whole_price_is_refused(size):
    for fund in ("SPY", "TLT"):
        with pytest.raises(ValueError, match=fund):
            shocks.apply(make_market(), moved(**{fund: size}))


def test_a_level_dated_after_the_last_close_is_not_used():
    tables = linked_tables()
    later = tables.adjusted.index[-1] + pd.Timedelta(days=3)
    extra = pd.DataFrame([{"series": "DGS10", "date": later, "value": 0.50}])
    ahead = replace(tables, levels=pd.concat([tables.levels, extra], ignore_index=True))
    assert shocks.measure(ahead) == shocks.measure(tables)


def test_a_market_the_portfolio_does_not_use_today_is_skipped():
    # GLD's price could be missing on a day it did not trade; nothing is invented for it.
    assert shocks.apply(make_market(), moved(XLE=0.01, BAA10Y=0.001)) == make_market()


def test_what_moves_by_a_percentage():
    assert all(shocks.is_ratio(i) for i in ("SPY", "NVDA", *config.LIVE_NOT_PERCENT))
    assert not any(shocks.is_ratio(i) for i in ("DGS10", "BAA10Y", "T10YIE", "VIXCLS"))


def test_the_real_order_of_steps_from_history_to_a_new_market():
    # Rates only ever move 0.10 points, so every severity is 0.10 points; TLT = -10 x that.
    found = shocks.measure(linked_tables())
    after = shocks.apply(make_market(), shocks.moves(found, (RATES_UP,), 3))
    assert after.levels["DGS10"] == pytest.approx(0.051)
    assert after.close["TLT"] == pytest.approx(80 * 0.99)
