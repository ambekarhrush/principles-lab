"""Tests for the reconciliation module (P10, Step 7). Hand-checked examples first, then the
planted-break demo and the clean-data runs on a synthetic snapshot."""

import json

import numpy as np
import pandas as pd
import pytest
from test_risk import write_long_raw

from plab import config, data, quality

DAYS = pd.bdate_range("2024-03-01", periods=10)
ACCOUNT = config.RECON_ACCOUNT


# --- hand-checked calculations ----------------------------------------------------------


def test_dividend_read_from_adjusted_and_unadjusted_closes():
    # Closes 100 -> 99, adjusted flat at 98: price fell 1%, total return 0, so the
    # dividend is 99 * ((98/98) / (99/100) - 1) = 1.00 per share.
    idx = pd.bdate_range("2024-01-01", periods=2)
    close = pd.DataFrame({"TLT": [100.0, 99.0], "SPY": [50.0, 51.0]}, index=idx)
    adjusted = pd.DataFrame({"TLT": [98.0, 98.0], "SPY": [40.0, 40.8]}, index=idx)
    dividends, splits = quality.corporate_actions(close, adjusted)
    assert dividends.loc[idx[1], "TLT"] == pytest.approx(1.0)
    assert dividends.loc[idx[1], "SPY"] == 0.0  # same 2% on both: no dividend, exactly
    assert dividends.iloc[0].tolist() == [0.0, 0.0]
    assert (splits == 1.0).all().all()


def test_split_and_reverse_split_are_not_dividends():
    idx = pd.bdate_range("2024-01-01", periods=2)
    close = pd.DataFrame({"EEM": [150.0, 50.0], "BIL": [45.0, 90.0]}, index=idx)
    adjusted = pd.DataFrame({"EEM": [50.0, 50.0], "BIL": [90.0, 90.0]}, index=idx)
    dividends, splits = quality.corporate_actions(close, adjusted)
    assert splits.loc[idx[1], "EEM"] == pytest.approx(3.0)  # 3-for-1
    assert splits.loc[idx[1], "BIL"] == pytest.approx(0.5)  # 1-for-2 reverse split
    assert (dividends == 0.0).all().all()


def test_rounding_noise_is_not_a_dividend():
    idx = pd.bdate_range("2024-01-01", periods=2)
    close = pd.DataFrame({"IEF": [95.0, 95.5]}, index=idx)
    adjusted = pd.DataFrame({"IEF": [95.0, 95.5 * (1 + 1e-12)]}, index=idx)
    dividends, _ = quality.corporate_actions(close, adjusted)
    assert dividends.loc[idx[1], "IEF"] == 0.0


def test_book_quantity_and_income_from_weights():
    # Weight 0.25 of a fund that has grown from $100m to $120m, traded at a $50 close:
    # 0.25 * 120m / 50 = 600,000 shares. A $0.50 dividend on day two is paid on the
    # 0.25 * 100m / 50 = 500,000 shares held the day before: $250,000.
    idx = pd.bdate_range("2024-01-01", periods=2)
    weights = pd.DataFrame({"TLT": [0.25, 0.25], "BIL": [-0.5, -0.5]}, index=idx)  # a loan
    nav = pd.Series([1.0, 1.2], index=idx)
    close = pd.DataFrame({"TLT": [50.0, 50.0], "BIL": [90.0, 90.0]}, index=idx)
    dividends = pd.DataFrame({"TLT": [0.0, 0.5], "BIL": [0.0, 0.0]}, index=idx)
    splits = dividends * 0 + 1.0
    book = quality.book_positions(weights, nav, close, dividends, splits, idx, idx, 100e6, ACCOUNT)
    assert list(book.columns) == quality.FIELDS
    assert set(book["ticker"]) == {"TLT"}
    last = book.iloc[-1]
    assert last["quantity"] == pytest.approx(600_000)
    assert last["market_value"] == pytest.approx(30e6)
    assert last["income"] == pytest.approx(250_000)
    assert quality.fund_nav(nav, idx, 100e6).tolist() == pytest.approx([100e6, 120e6])


def test_shares_change_only_on_trades_and_splits():
    # Bought on day one: 0.25 * 100m / 50 = 500,000 shares. No trade after that, so the
    # dividend on day two is cash ($250,000) and the share count stays 500,000; a 3-for-1
    # split on day three makes it 1,500,000.
    idx = pd.bdate_range("2024-01-01", periods=3)
    weights = pd.DataFrame({"TLT": [0.25, 0.26, 0.24], "BIL": [0.75, 0.74, 0.76]}, index=idx)
    nav = pd.Series([1.0, 1.01, 1.0], index=idx)
    close = pd.DataFrame({"TLT": [50.0, 50.0, 50.0 / 3], "BIL": [90.0, 90.0, 90.0]}, index=idx)
    dividends = pd.DataFrame({"TLT": [0.0, 0.5, 0.0], "BIL": [0.0, 0.0, 0.0]}, index=idx)
    splits = pd.DataFrame({"TLT": [1.0, 1.0, 3.0], "BIL": [1.0, 1.0, 1.0]}, index=idx)
    book = quality.book_positions(weights, nav, close, dividends, splits, idx[:1], idx, 100e6, "A")
    tlt = book[book["ticker"] == "TLT"].set_index("date")
    assert tlt["quantity"].tolist() == pytest.approx([500_000, 500_000, 1_500_000])
    assert tlt["income"].tolist() == pytest.approx([0, 250_000, 0])
    bil = book[book["ticker"] == "BIL"]  # a cash fund held long is a position
    assert bil["quantity"].iloc[0] == pytest.approx(0.75 * 100e6 / 90)


def test_book_refuses_a_short_position():
    idx = pd.bdate_range("2024-01-01", periods=1)
    weights = pd.DataFrame({"TLT": [-0.1], "BIL": [1.1]}, index=idx)
    frame = pd.DataFrame({"TLT": [50.0], "BIL": [90.0]}, index=idx)
    nav = pd.Series([1.0], index=idx)
    with pytest.raises(ValueError, match="short"):
        quality.book_positions(weights, nav, frame, frame * 0, frame * 0 + 1, idx, idx, 1e6, "A")


def test_book_refuses_a_held_asset_without_a_close():
    idx = pd.bdate_range("2024-01-01", periods=1)
    weights = pd.DataFrame({"TLT": [0.5], "BIL": [0.5]}, index=idx)
    close = pd.DataFrame({"TLT": [np.nan], "BIL": [90.0]}, index=idx)
    zero = close.fillna(0) * 0
    nav = pd.Series([1.0], index=idx)
    with pytest.raises(ValueError, match="without a close"):
        quality.book_positions(weights, nav, close, zero, zero + 1, idx, idx, 1e6, "A")


def test_corporate_actions_refuse_closes_that_disagree_on_trading_days():
    idx = pd.bdate_range("2024-01-01", periods=2)
    close = pd.DataFrame({"TLT": [100.0, np.nan]}, index=idx)
    adjusted = pd.DataFrame({"TLT": [98.0, 98.0]}, index=idx)
    with pytest.raises(ValueError, match="disagree"):
        quality.corporate_actions(close, adjusted)


def test_materiality_in_basis_points_of_nav():
    # 1,000 shares at $50 is $50,000; on a $120m NAV that is 4.17bp.
    assert quality.basis_points(50_000.0, 120e6) == pytest.approx(4.1667, abs=1e-4)


# --- a small book with one break at a time ----------------------------------------------


def toy(n: int = 10):
    """Six ETFs over `n` days (ten by default): prices that move 1-2% every day (BIL never
    moves), 10,000 shares each, and a $0.25 TLT dividend on the fifth day."""
    days = pd.bdate_range(DAYS[0], periods=n)
    rng = np.random.default_rng(3)
    moves = 1 + 0.01 * rng.choice([-1, 1], size=(n, 5)) * (1 + rng.random((n, 5)))
    start = np.array([500.0, 80.0, 45.0, 90.0, 95.0])
    columns = ["SPY", "EFA", "EEM", "TLT", "IEF"]
    prices = pd.DataFrame(start * np.cumprod(moves, axis=0), index=days, columns=columns)
    prices["BIL"] = 91.5
    quantity = pd.DataFrame(10_000.0, index=days, columns=prices.columns)
    income = pd.DataFrame(0.0, index=days, columns=prices.columns)
    income.loc[days[4], "TLT"] = 0.25 * 10_000
    book = quality.long_positions(quantity, prices, income, ACCOUNT)
    nav = book.groupby("date")["market_value"].sum()
    return book, quality.administrator_file(book), nav


def only(breaks):
    assert len(breaks) == 1, breaks
    return breaks[0]


def test_clean_administrator_file_gives_no_breaks():
    book, admin, nav = toy()
    assert (admin["quantity"] == admin["quantity"].round()).all()
    assert quality.reconcile(book, admin, nav) == []


def test_split_not_applied():
    book, admin, nav = toy()
    book, admin, plant = quality.plant_split(book, admin, "SPY", DAYS[3], 2)
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause, found.check) == (
        "split_not_applied",
        "Corporate action",
        "quantity",
    )
    assert (found.first, found.last, found.days) == (DAYS[3].date(), DAYS[-1].date(), 7)
    assert "2 times" in found.evidence and "split" in found.evidence
    assert found.material  # half the SPY position, far above 1bp
    assert (plant.first, plant.last) == (DAYS[3].date(), DAYS[-1].date())


def test_stale_price():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_stale(book, admin, "EFA", DAYS[2], 4)
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause) == ("stale_price", "Pricing source")
    assert (found.first, found.last) == (DAYS[3].date(), DAYS[5].date())
    assert "4 days" in found.evidence


def test_valuation_timing():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_timing(book, admin, "EEM")
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause) == ("valuation_timing", "Valuation timing")
    assert (found.first, found.last, found.days) == (DAYS[1].date(), DAYS[-1].date(), 9)
    assert "9 of 9" in found.evidence


def test_missing_dividend():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_missing_dividend(book, admin, "TLT", DAYS[4])
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause, found.check) == (
        "missing_dividend",
        "Corporate action",
        "income",
    )
    assert found.first == DAYS[4].date()
    assert found.materiality_bp == pytest.approx(2_500 / nav[DAYS[4]] * 1e4)


def test_duplicate_record_is_one_break():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_duplicate(book, admin, "IEF", DAYS[6])
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause, found.check) == (
        "duplicate_record",
        "Data load",
        "duplicate key",
    )
    row = book[(book["date"] == DAYS[6]) & (book["ticker"] == "IEF")].iloc[0]
    expected = row["market_value"] / nav[DAYS[6]] * 1e4
    assert found.materiality_bp == pytest.approx(expected, rel=1e-4)  # admin rounds to cents


def test_an_unknown_price_error_is_unexplained():
    book, admin, nav = toy()
    hit = (admin["date"] == DAYS[6]) & (admin["ticker"] == "SPY")
    admin.loc[hit, "price"] = (admin.loc[hit, "price"] * 1.03).round(2)
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause, found.check) == ("unexplained", "Unexplained", "price")


def test_a_quantity_gap_that_is_not_a_split_is_unexplained():
    book, admin, nav = toy()
    hit = (admin["date"] >= DAYS[5]) & (admin["ticker"] == "EEM")
    admin.loc[hit, "quantity"] = 13_000.0
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.check, found.days) == ("unexplained", "quantity", 5)


def test_dividend_paid_at_a_different_rate():
    book, admin, nav = toy()
    hit = (admin["date"] == DAYS[4]) & (admin["ticker"] == "TLT")
    admin.loc[hit, "income"] = 1_250.0
    assert only(quality.reconcile(book, admin, nav)).kind == "dividend_amount"


def test_income_the_book_does_not_have_is_unexplained():
    book, admin, nav = toy()
    hit = (admin["date"] == DAYS[2]) & (admin["ticker"] == "SPY")
    admin.loc[hit, "income"] = 900.0
    assert only(quality.reconcile(book, admin, nav)).kind == "unexplained"


def test_missing_and_unexpected_records():
    book, admin, nav = toy()
    gone = (admin["date"].isin(DAYS[7:9])) & (admin["ticker"] == "EFA")
    extra = admin[(admin["date"] == DAYS[1]) & (admin["ticker"] == "SPY")].assign(ticker="GLD")
    admin = pd.concat([admin[~gone], extra], ignore_index=True)
    breaks = quality.reconcile(book, admin, nav)
    kinds = {(b.kind, b.ticker, b.days) for b in breaks}
    assert kinds == {("missing_record", "EFA", 2), ("unexpected_record", "GLD", 1)}
    assert {b.cause for b in breaks} == {"Data load"}


def test_cash_fund_closing_unchanged_is_not_stale():
    book, admin, nav = toy()  # BIL is flat in both sources for all ten days
    assert not [b for b in quality.reconcile(book, admin, nav) if b.ticker == "BIL"]


def test_blank_price_or_income_is_an_incomplete_record():
    for field in ("price", "income"):
        book, admin, nav = toy()
        hit = (admin["date"] == DAYS[4]) & (admin["ticker"] == "TLT")
        admin.loc[hit, field] = np.nan
        found = only(quality.reconcile(book, admin, nav))
        expected = ("incomplete_record", "Data load", "record")
        assert (found.kind, found.cause, found.check) == expected
        assert field in found.evidence


def test_timing_break_covers_only_the_days_that_match():
    # 29 differing days, one of them a separate 4% error: 28 of 29 match yesterday's close
    # (97%), so those 28 are timing; the error stays a break of its own.
    book, admin, nav = toy(30)
    book, admin, _ = quality.plant_timing(book, admin, "EEM")
    day = sorted(admin["date"].unique())[12]
    hit = (admin["date"] == day) & (admin["ticker"] == "EEM")
    admin.loc[hit, "price"] = (admin.loc[hit, "price"] * 1.04).round(2)
    breaks = quality.reconcile(book, admin, nav)
    found = sorted((b.kind, b.days) for b in breaks)
    assert found == [("unexplained", 1), ("valuation_timing", 28)]
    assert next(b for b in breaks if b.kind == "unexplained").first == day.date()


def test_timing_needs_five_days_and_nine_in_ten():
    book, admin, nav = toy()
    rows = admin.index[admin["ticker"] == "EEM"][-4:]  # only four late prices
    late = quality._book_price(book, "EEM").iloc[-5:-1].round(2).to_numpy()
    admin.loc[rows, "price"] = late
    assert {b.kind for b in quality.reconcile(book, admin, nav)} == {"unexplained"}

    book, admin, nav = toy()
    book, admin, _ = quality.plant_timing(book, admin, "EEM")
    for day in DAYS[4:6]:  # two of nine differing days do not match: 78%
        hit = (admin["date"] == day) & (admin["ticker"] == "EEM")
        admin.loc[hit, "price"] = (admin.loc[hit, "price"] * 1.04).round(2)
    assert {b.kind for b in quality.reconcile(book, admin, nav)} == {"unexplained"}


def test_stale_price_on_the_timing_ticker_is_its_own_break():
    book, admin, nav = toy(30)
    book, admin, _ = quality.plant_timing(book, admin, "EEM")
    start = pd.bdate_range(DAYS[0], periods=30)[10]
    book, admin, _ = quality.plant_stale(book, admin, "EEM", start, 4)
    assert {b.kind for b in quality.reconcile(book, admin, nav)} == {
        "stale_price",
        "valuation_timing",
    }


def test_split_on_a_ticker_with_an_ex_date_is_one_break():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_split(book, admin, "TLT", DAYS[3], 2)
    assert only(quality.reconcile(book, admin, nav)).kind == "split_not_applied"


def test_whole_number_quantity_gap_without_a_split_in_our_prices_is_unexplained():
    for factor in (0.5, 2.0):  # administrator holds half, or twice, our shares
        book, admin, nav = toy()
        hit = (admin["date"] >= DAYS[5]) & (admin["ticker"] == "IEF")
        admin.loc[hit, "quantity"] = 10_000.0 * factor
        found = only(quality.reconcile(book, admin, nav))
        assert (found.kind, found.check) == ("unexplained", "quantity")
        assert "no split" in found.evidence


def test_duplicate_copies_that_differ_are_reported_as_conflicting():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_duplicate(book, admin, "IEF", DAYS[6])
    admin.loc[admin.index[-1], "quantity"] = 13_000.0  # the second copy is wrong
    admin = quality._revalue(admin)
    found = only(quality.reconcile(book, admin, nav))
    assert (found.kind, found.cause) == ("conflicting_duplicate", "Data load")
    assert "quantity" in found.evidence and "copy 2 does not match our book" in found.evidence


def test_extra_record_on_a_date_our_book_lacks_still_gets_a_size():
    book, admin, nav = toy()
    extra = admin[admin["date"] == DAYS[-1]].iloc[:1].assign(date=DAYS[-1] + pd.offsets.BDay())
    admin = pd.concat([admin, extra], ignore_index=True)
    found = only(quality.reconcile(book, admin, nav))
    assert found.kind == "unexpected_record"
    assert np.isfinite(found.materiality_bp) and found.material


def test_stale_run_does_not_bridge_days_the_ticker_was_not_held():
    book, admin, nav = toy()
    gap = DAYS[4]
    book = book[~((book["ticker"] == "EFA") & (book["date"] == gap))]
    admin = admin[~((admin["ticker"] == "EFA") & (admin["date"] == gap))].copy()
    for day in (DAYS[3], DAYS[5]):  # same price as day 2 either side of the gap
        hit = (admin["date"] == day) & (admin["ticker"] == "EFA")
        admin.loc[hit, "price"] = admin.loc[
            (admin["date"] == DAYS[2]) & (admin["ticker"] == "EFA"), "price"
        ].iloc[0]
    kinds = {b.kind for b in quality.reconcile(book, admin, nav)}
    assert "stale_price" not in kinds


def test_one_account_per_reconciliation():
    book, admin, nav = toy()
    admin["account"] = "OTHER"
    with pytest.raises(ValueError, match="one account"):
        quality.reconcile(book, admin, nav)


def test_score_counts_detection_classification_and_false_alarms():
    book, admin, nav = toy()
    book, admin, split = quality.plant_split(book, admin, "SPY", DAYS[3], 2)
    book, admin, stale = quality.plant_stale(book, admin, "EFA", DAYS[2], 4)
    missed = quality.Plant("missing_dividend", "IEF", DAYS[1].date(), DAYS[1].date())
    hit = (admin["date"] == DAYS[8]) & (admin["ticker"] == "EEM")
    admin.loc[hit, "price"] = (admin.loc[hit, "price"] * 1.05).round(2)
    score = quality.score([split, stale, missed], quality.reconcile(book, admin, nav))
    assert score == {"planted": 3, "detected": 2, "classified": 2, "false_alarms": 1}


def test_a_wrong_kind_break_overlapping_a_plant_is_a_false_alarm():
    book, admin, nav = toy()
    book, admin, split = quality.plant_split(book, admin, "SPY", DAYS[3], 2)
    hit = (admin["date"] == DAYS[6]) & (admin["ticker"] == "SPY")
    admin.loc[hit, "price"] = (admin.loc[hit, "price"] * 1.05).round(2)
    score = quality.score([split], quality.reconcile(book, admin, nav))
    assert score == {"planted": 1, "detected": 1, "classified": 1, "false_alarms": 1}


def test_breaks_are_numbered_in_date_order():
    book, admin, nav = toy()
    book, admin, _ = quality.plant_duplicate(book, admin, "IEF", DAYS[6])
    book, admin, _ = quality.plant_missing_dividend(book, admin, "TLT", DAYS[4])
    register = quality.register(quality.reconcile(book, admin, nav))
    assert register["break_id"].tolist() == ["B01", "B02"]
    assert register["kind"].tolist() == ["missing_dividend", "duplicate_record"]


def test_plant_breaks_places_five_on_different_tickers_and_is_seeded():
    book, admin, nav = toy()
    first = quality.plant_breaks(book, admin, seed=4)
    again = quality.plant_breaks(book, admin, seed=4)
    assert first[2] == again[2]
    assert first[1].equals(again[1])
    plants = first[2]
    assert sorted(p.kind for p in plants) == sorted(quality.PLANTED_KINDS)
    assert len({p.ticker for p in plants}) == 5
    timing = next(p for p in plants if p.kind == "valuation_timing")
    assert timing.ticker in config.RECON_TIMING_CANDIDATES
    score = quality.score(plants, quality.reconcile(first[0], first[1], nav))
    assert score == {"planted": 5, "detected": 5, "classified": 5, "false_alarms": 0}


def test_plant_breaks_needs_a_dividend_in_the_window():
    book, _, _ = toy()
    book["income"] = 0.0
    with pytest.raises(ValueError, match="dividend"):
        quality.plant_breaks(book, quality.administrator_file(book), seed=1)


def test_plant_breaks_reports_when_it_runs_out_of_tickers():
    book, _, _ = toy()
    book = book[book["ticker"].isin(["TLT", "EFA"])]
    with pytest.raises(ValueError, match="no ticker left"):
        quality.plant_breaks(book, quality.administrator_file(book), seed=1)


def test_plant_breaks_reports_a_price_that_never_moves(monkeypatch):
    book, admin, _ = toy()
    monkeypatch.setattr(config, "RECON_PRICE_TOLERANCE", 1e9)
    with pytest.raises(ValueError, match="never moved"):
        quality.plant_breaks(book, admin, seed=1)


# --- validation status grid ---------------------------------------------------------------


def test_status_grid_reads_each_step_and_marks_missing_reports(tmp_path):
    snap = "abc"
    manifests = tmp_path / "data" / "manifests"
    manifests.mkdir(parents=True)
    (manifests / f"{snap}.json").write_text(json.dumps({"passed": True, "blocking": []}))
    reports = tmp_path / "reports"
    (reports / "backtest" / snap).mkdir(parents=True)
    (reports / "backtest" / snap / "summary.json").write_text(
        json.dumps({"failures": ["x"], "recalculation_max_gap": 1e-13})
    )
    rows = quality.validation_status(snap, tmp_path / "data", reports)
    grid = {row["check"]: row for row in rows}
    assert grid["Data build (P1)"]["status"] == "pass"
    assert grid["Back-test recalculation (P10)"]["status"] == "fail"
    assert "1.0e-13" in grid["Back-test recalculation (P10)"]["detail"]
    assert grid["Attribution sums (P10)"]["status"] == "not run"


def test_status_grid_reports_risk_and_attribution_gaps_and_a_missing_manifest(tmp_path):
    snap = "abc"
    reports = tmp_path / "reports"
    risk = {"failures": [], "strategies": {"a": {"max_contribution_gap": 1e-17,
                                                 "max_environment_gap": 3e-17}}}
    attribution = {"failures": [], "strategies": {"a": {"max_gap": 2e-13}}}
    for folder, body in (("risk", risk), ("attribution", attribution)):
        (reports / folder / snap).mkdir(parents=True)
        (reports / folder / snap / "summary.json").write_text(json.dumps(body))
    rows = quality.validation_status(snap, tmp_path / "data", reports)
    grid = {row["check"]: row for row in rows}
    assert grid["Data build (P1)"]["status"] == "not run"
    assert grid["Risk contributions sum (P10)"]["detail"].endswith("3.0e-17")
    assert grid["Attribution sums (P10)"]["detail"].endswith("2.0e-13")


# --- the report on a synthetic snapshot ---------------------------------------------------

BONDS = ("IEF", "TLT", "TIP", "LQD", "HYG", "EMB")


def write_dividend_raw(raw):
    """The risk tests' synthetic prices, with a 0.3% dividend on the first trading day of
    every month for the bond funds, so the window has ex-dates."""
    write_long_raw(raw)
    for ticker in BONDS:
        path = raw / f"price_{ticker}.json"
        rows = json.loads(path.read_text())
        close = np.array([r["close"] for r in rows])
        months = pd.to_datetime([r["date"][:10] for r in rows]).to_period("M")
        paid = np.r_[False, months[1:] != months[:-1]]
        dividend = np.where(paid, 0.003 * close, 0.0)
        adjusted = close.copy()
        for t in range(len(close) - 1, 0, -1):  # back-adjust from the last close
            adjusted[t - 1] = adjusted[t] * close[t - 1] / (close[t] + dividend[t])
        for row, adj in zip(rows, adjusted, strict=True):
            row["adjClose"] = float(adj)
        path.write_text(json.dumps(rows))


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp("quality")
    write_dividend_raw(root / "raw" / "run1")
    return root, data.build(root / "raw" / "run1", root).snapshot_hash


def test_report_finds_every_planted_break_and_reruns_identically(snapshot, tmp_path):
    root, hash_ = snapshot
    reports = tmp_path / "reports" / "quality"
    args = ["--snapshot", hash_]
    assert quality.main(args, data_dir=root, reports_dir=reports) == 0
    folder = reports / hash_
    first = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert set(first) == {"summary.json", "summary.md", "break_register.csv", "scenarios.csv"}
    quality.main(args, data_dir=root, reports_dir=reports)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == first

    summary = json.loads(first["summary.json"])
    assert summary["failures"] == []
    assert summary["synthetic"] is True
    perfect = {"planted": 5, "detected": 5, "classified": 5, "false_alarms": 0}
    assert summary["demo"]["score"] == perfect
    assert summary["scenarios"]["passed"] == config.RECON_SCENARIOS
    assert summary["clean"]["window_breaks"] == 0
    assert set(summary["clean"]["full_period"]) == set(config.STRATEGIES)
    assert all(v["breaks"] == 0 for v in summary["clean"]["full_period"].values())
    register = pd.read_csv(folder / "break_register.csv")
    assert sorted(register["kind"]) == sorted(quality.PLANTED_KINDS)
    admin = root / "quality" / hash_ / "administrator_positions.csv"
    assert admin.exists()  # kept with the git-ignored data, not in reports


def test_a_failing_check_makes_the_report_fail(snapshot, tmp_path, monkeypatch):
    root, hash_ = snapshot
    monkeypatch.setattr(config, "RECON_QUANTITY_TOLERANCE", -1.0)  # every position differs
    reports = tmp_path / "reports" / "quality"
    assert quality.main(["--snapshot", hash_], data_dir=root, reports_dir=reports) == 1
    summary = json.loads((reports / hash_ / "summary.json").read_text())
    assert any("clean" in f for f in summary["failures"])
