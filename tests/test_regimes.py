"""Step 2 tests: point-in-time regime labels, returns by regime, the P4 axis test, sensitivity.

Every example is small enough to check by hand. No test touches the network.
"""

import json

import numpy as np
import pandas as pd
import pytest

from plab import config, data, regimes

MAY_2020 = pd.Timestamp("2020-05-31")


def vintages(values: dict[str, float], published: str = "2020-05-25") -> pd.DataFrame:
    """One vintage published on `published`, holding a value for each month given."""
    return pd.DataFrame(
        {
            "date": pd.to_datetime(list(values)),
            "published": pd.Timestamp(published),
            "value": list(values.values()),
        }
    )


def growth(jan: float, apr: float) -> pd.DataFrame:
    # CFNAI-MA3 for January to April 2020, all known by 25 May.
    return vintages({"2020-01-01": jan, "2020-02-01": 0.0, "2020-03-01": 0.0, "2020-04-01": apr})


def cpi(level_now: float, level_6m: float) -> pd.DataFrame:
    """CPI from October 2018 to April 2020 with chosen year-on-year rates.

    April 2020 over April 2019 = level_now / 100; October 2019 over October 2018 =
    level_6m / 100. Every other month is 100.
    """
    months = pd.date_range("2018-10-01", "2020-04-01", freq="MS")
    levels = dict.fromkeys(months.strftime("%Y-%m-%d"), 100.0)
    levels["2020-04-01"], levels["2019-10-01"] = level_now, level_6m
    return vintages(levels)


def label(growth_vintages, cpi_vintages, month_end=MAY_2020, **kwargs):
    frame = regimes.classify_regimes(
        pd.DatetimeIndex([month_end]),
        regimes.vintage_reader(growth_vintages),
        regimes.vintage_reader(cpi_vintages),
        **kwargs,
    )
    return frame.iloc[0]


# --- growth (P3) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("jan", "apr", "expected"),
    [(-0.9, -0.5, "rising"), (-0.5, -0.9, "falling"), (-0.5, -0.5, "falling")],  # tie falls
)
def test_growth_compares_latest_month_with_three_months_earlier(jan, apr, expected):
    row = label(growth(jan, apr), cpi(103.0, 102.5))
    assert row["growth"] == expected
    assert (row["growth_month"], row["growth_now"], row["growth_then"]) == (
        pd.Timestamp("2020-04-01"),
        apr,
        jan,
    )


# --- inflation (P3) ------------------------------------------------------------------


def test_year_on_year_inflation_by_hand():
    months = pd.date_range("2019-04-01", periods=13, freq="MS")
    levels = pd.Series([100.0] * 12 + [103.0], index=months)
    assert regimes.year_on_year(levels).iloc[-1] == pytest.approx(0.03)  # 103 / 100 - 1


@pytest.mark.parametrize(
    ("now", "then", "expected"),
    [(103.0, 102.5, "rising"), (102.5, 103.0, "falling"), (103.0, 103.0, "falling")],
)
def test_inflation_compares_year_on_year_with_six_months_earlier(now, then, expected):
    row = label(growth(-0.9, -0.5), cpi(now, then))
    assert row["inflation"] == expected
    assert row["inflation_now"] == pytest.approx(now / 100 - 1)
    assert row["inflation_then"] == pytest.approx(then / 100 - 1)


def test_label_names_the_quadrant():
    row = label(growth(-0.9, -0.5), cpi(103.0, 102.5))
    assert row["regime"] == "growth rising, inflation rising"
    assert row["regime"] in regimes.QUADRANTS


# --- point in time (P2) ----------------------------------------------------------------


def test_revision_published_later_does_not_change_the_label():
    first = growth(-0.9, -0.5)
    revision = vintages({"2020-04-01": -2.0}, published="2020-06-22")
    assert label(pd.concat([first, revision]), cpi(103.0, 102.5))["growth"] == "rising"
    later = label(pd.concat([first, revision]), cpi(103.0, 102.5), pd.Timestamp("2020-06-30"))
    assert later["growth"] == "falling"  # once published, the revision is used


def test_a_figure_for_the_month_being_labelled_is_never_used():
    own_month = vintages({"2020-05-01": 5.0}, published="2020-05-29")
    row = label(pd.concat([growth(-0.9, -0.5), own_month]), cpi(103.0, 102.5))
    assert row["growth_month"] == pd.Timestamp("2020-04-01")


def test_october_2008_from_the_release_archive_is_falling_growth():
    # CFNAI-MA3 as printed by the October 2008 release: September -1.78 against June -0.96.
    release = vintages(
        {"2008-06-01": -0.96, "2008-07-01": -1.01, "2008-08-01": -1.18, "2008-09-01": -1.78},
        published="2008-10-27",
    )
    row = label(release, cpi(103.0, 102.5), pd.Timestamp("2008-10-31"))
    assert row["growth"] == "falling"
    assert row["growth_month"] == pd.Timestamp("2008-09-01")


# --- gaps -------------------------------------------------------------------------------


def test_missing_history_leaves_the_month_unlabelled():
    short = vintages({"2020-03-01": 0.1, "2020-04-01": 0.2})  # no January to compare with
    row = label(short, cpi(103.0, 102.5))
    assert row["growth"] is None and row["regime"] is None


def test_nothing_published_yet_leaves_the_month_unlabelled():
    row = label(growth(-0.9, -0.5), cpi(103.0, 102.5), pd.Timestamp("2020-04-30"))
    assert row["growth"] is None and row["regime"] is None


def test_withdrawn_latest_value_leaves_the_month_unlabelled():
    withdrawn = growth(-0.9, np.nan)
    assert label(withdrawn, cpi(103.0, 102.5))["growth"] is None


# --- market inflation for the sensitivity test ----------------------------------------


def test_market_reader_uses_complete_months_only():
    days = pd.date_range("2020-01-01", "2020-03-15", freq="D")
    daily = pd.DataFrame({"date": days, "value": np.where(days.month == 1, 1.0, 2.0)})
    monthly = regimes.market_reader(daily)(pd.Timestamp("2020-03-15"))
    assert list(monthly.index) == [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-02-01")]
    assert list(monthly) == [1.0, 2.0]


# --- returns by regime -------------------------------------------------------------------

MONTHS = pd.to_datetime(["2020-02-29", "2020-03-31", "2020-04-30"])


def test_monthly_returns_from_month_end_prices():
    days = pd.to_datetime(["2020-01-31", "2020-02-28", "2020-03-31", "2020-04-30"])
    prices = pd.DataFrame({"SPY": [100.0, 110.0, 99.0, 99.0]}, index=days)
    returns = regimes.monthly_returns(prices)
    assert list(returns["SPY"].round(10)) == [0.10, -0.10, 0.0]  # 110/100-1, 99/110-1
    assert list(returns.index) == list(MONTHS)


def test_monthly_returns_drop_an_unfinished_month():
    days = pd.to_datetime(["2020-01-31", "2020-02-28", "2020-03-18"])
    prices = pd.DataFrame({"SPY": [100.0, 110.0, 120.0]}, index=days)
    assert list(regimes.monthly_returns(prices).index) == [pd.Timestamp("2020-02-29")]


def labels(*quadrants) -> pd.DataFrame:
    growth_dir = [q and q.split(", ")[0].split()[1] for q in quadrants]
    inflation_dir = [q and q.split(", ")[1].split()[1] for q in quadrants]
    return pd.DataFrame(
        {"growth": growth_dir, "inflation": inflation_dir, "regime": list(quadrants)},
        index=MONTHS,
    )


UP = "growth rising, inflation falling"
DOWN = "growth falling, inflation rising"


def test_performance_averages_returns_by_quadrant_and_annualises():
    returns = pd.DataFrame({"SPY": [0.02, 0.04, -0.03]}, index=MONTHS)
    table = regimes.regime_performance(returns, labels(UP, UP, DOWN))
    assert table.loc[UP, "months"] == 2
    assert table.loc[UP, "SPY"] == pytest.approx(0.36)  # mean 3% a month x 12
    assert table.loc[DOWN, "SPY"] == pytest.approx(-0.36)


def test_unlabelled_months_are_counted_separately():
    returns = pd.DataFrame({"SPY": [0.02, 0.04, -0.03]}, index=MONTHS)
    table = regimes.regime_performance(returns, labels(UP, None, UP))
    assert table.loc[UP, "months"] == 2
    assert table.loc["unlabelled", "months"] == 1
    assert np.isnan(table.loc["unlabelled", "SPY"])  # too few months to average meaningfully


def test_benchmark_is_sixty_forty_rebalanced_monthly():
    returns = pd.DataFrame({"SPY": [0.10], "IEF": [-0.05]}, index=MONTHS[:1])
    assert regimes.benchmark_returns(returns).iloc[0] == pytest.approx(0.04)  # .6*.1 + .4*-.05


# --- the P4 axis test ------------------------------------------------------------------


def test_axis_check_compares_each_mapped_environment_with_its_opposite():
    returns = pd.DataFrame({"SPY": [0.03, 0.01, -0.02], "IEF": [-0.01, 0.00, 0.02]}, index=MONTHS)
    table = regimes.axis_performance(
        returns,
        labels(
            "growth rising, inflation falling",
            "growth rising, inflation rising",
            "growth falling, inflation falling",
        ),
    )
    # SPY: growth rising (3% and 1%) averages 24% a year, growth falling (-2%) -24% a year.
    assert table.loc["rising_growth", "SPY"] == pytest.approx(0.24)
    assert table.loc["rising_growth", "months"] == 2
    checks = regimes.axis_check(table, {"rising_growth": ("SPY",), "falling_growth": ("IEF",)})
    by_asset = {(c["asset"], c["environment"]): c for c in checks}
    assert by_asset[("SPY", "rising_growth")]["holds"]
    assert by_asset[("IEF", "falling_growth")]["holds"]
    assert by_asset[("SPY", "rising_growth")]["opposite"] == "falling_growth"


def test_axis_check_reports_an_asset_that_fails():
    table = pd.DataFrame({"GLD": [0.01, 0.05]}, index=["rising_inflation", "falling_inflation"])
    (check,) = regimes.axis_check(table, {"rising_inflation": ("GLD",)})
    assert not check["holds"]
    assert check["difference"] == pytest.approx(-0.04)


# --- sensitivity ------------------------------------------------------------------------


def test_agreement_counts_only_months_both_definitions_label():
    base = pd.Series(["a", "b", "a", None])
    variant = pd.Series(["a", "a", None, "b"])
    assert regimes.agreement(base, variant) == {"months_compared": 2, "share_agreeing": 0.5}


def test_a_variant_changes_only_what_it_names():
    base = label(growth(-0.9, -0.5), cpi(103.0, 102.5))
    shorter = label(growth(-0.9, -0.5), cpi(103.0, 102.5), growth_lookback=1)
    assert base["inflation"] == shorter["inflation"]
    assert shorter["growth_then"] == 0.0  # March, one month before April


# --- end to end -------------------------------------------------------------------------


def test_report_is_written_and_reproducible(tmp_path):
    from test_data import write_raw

    write_raw(tmp_path / "raw" / "run1")
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    reports = tmp_path / "reports"
    assert regimes.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports) == 0
    first = (reports / f"{snapshot}.md").read_text()
    regimes.main(["--snapshot", snapshot], data_dir=tmp_path, reports_dir=reports)
    assert (reports / f"{snapshot}.md").read_text() == first
    assert (reports / f"{snapshot}_labels.csv").exists()
    summary = json.loads((reports / f"{snapshot}.json").read_text())
    assert summary["snapshot_hash"] == snapshot
    assert set(summary["sensitivity"]) == set(config.REGIME_SENSITIVITY)


def test_main_uses_the_latest_passing_snapshot_by_default(tmp_path):
    from test_data import write_raw

    write_raw(tmp_path / "raw" / "run1")
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    assert regimes.main([], data_dir=tmp_path, reports_dir=tmp_path / "r") == 0
    assert (tmp_path / "r" / f"{snapshot}.md").exists()
