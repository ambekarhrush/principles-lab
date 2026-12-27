"""Step 1 tests: validation rules, point-in-time vintages, parsing and snapshot hashing.

All data here is made up and small enough to check by hand. No test touches the network.
"""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from plab import config, data


def panel(**columns) -> pd.DataFrame:
    n = len(next(iter(columns.values())))
    return pd.DataFrame(columns, index=pd.bdate_range("2020-01-01", periods=n), dtype=float)


def wiggle(n: int, start: float = 100.0) -> list[float]:
    """Alternate +0.1% and -0.1% so no two neighbouring prices are equal."""
    returns = np.where(np.arange(n) % 2 == 0, 0.001, -0.001)
    return list(start * np.cumprod(1 + returns))


def found(findings, rule):
    return [f for f in findings if f.rule == rule]


# --- price rules -------------------------------------------------------------------


def test_clean_prices_have_no_findings():
    prices = panel(SPY=wiggle(80), IEF=wiggle(80, 50))
    assert data.validate_prices(prices, ["SPY", "IEF"]) == []


def test_gap_after_first_price_is_critical():
    spy = wiggle(10)
    spy[5] = np.nan
    findings = data.validate_prices(panel(SPY=spy, IEF=wiggle(10)), ["SPY", "IEF"])
    (gap,) = found(findings, "missing_price")
    assert (gap.severity, gap.subject) == ("critical", "SPY")
    assert gap.date == pd.bdate_range("2020-01-01", periods=10)[5].date()


def test_days_before_first_price_are_not_missing():
    late = [np.nan] * 4 + wiggle(6)
    prices = panel(SPY=wiggle(10), EMB=late)
    assert found(data.validate_prices(prices, ["SPY", "EMB"]), "missing_price") == []


def test_asset_with_no_data_is_critical():
    (f,) = found(data.validate_prices(panel(SPY=wiggle(5)), ["SPY", "GLD"]), "missing_price")
    assert (f.severity, f.subject, f.date) == ("critical", "GLD", None)


@pytest.mark.parametrize("bad", [0.0, -1.0])
def test_non_positive_price_is_critical(bad):
    spy = wiggle(10)
    spy[3] = bad
    (f,) = found(data.validate_prices(panel(SPY=spy), ["SPY"]), "non_positive_price")
    assert f.severity == "critical"


def test_eight_sigma_move_is_flagged_once():
    # Trailing returns are +/-0.1%, so their standard deviation is about 0.1%.
    # A 5% jump is about 50 standard deviations.
    spy = wiggle(config.OUTLIER_MIN_OBSERVATIONS + 10)
    jump_at = config.OUTLIER_MIN_OBSERVATIONS + 5
    spy[jump_at:] = [p * 1.05 for p in spy[jump_at:]]
    (f,) = found(data.validate_prices(panel(SPY=spy), ["SPY"]), "large_move")
    assert f.severity == "high"
    assert f.date == pd.bdate_range("2020-01-01", periods=len(spy))[jump_at].date()


def test_outlier_rule_does_not_look_ahead():
    spy = wiggle(150)
    spy[100:] = [p * 1.05 for p in spy[100:]]
    later_crash = spy[:120] + [p * 0.5 for p in spy[120:]]
    cutoff = pd.bdate_range("2020-01-01", periods=150)[119].date()

    def early(series):
        findings = data.validate_prices(panel(SPY=series), ["SPY"])
        return [f for f in findings if f.date <= cutoff]

    assert early(spy) == early(later_crash)


@pytest.mark.parametrize(("repeats", "expected"), [(2, 0), (3, 1), (5, 1)])
def test_stale_price_needs_three_identical_closes(repeats, expected):
    spy = wiggle(20)
    spy[8 : 8 + repeats] = [spy[8]] * repeats
    findings = found(data.validate_prices(panel(SPY=spy), ["SPY"]), "stale_price")
    assert len(findings) == expected


# --- second source -----------------------------------------------------------------


def test_second_source_difference_over_half_a_percent():
    primary = panel(SPY=[100.0, 100.0, 100.0])
    second = panel(SPY=[100.4, 101.0, 100.0])  # 0.40% passes, 1.00% fails
    (f,) = data.compare_sources(primary, second)
    assert (f.rule, f.severity) == ("second_source", "medium")
    assert f.date == primary.index[1].date()


# --- macro vintages (P2) -------------------------------------------------------------


@pytest.fixture
def vintages():
    # January is first published in February, then revised in March.
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01", "2020-01-01", "2020-02-01"]),
            "published": pd.to_datetime(["2020-02-15", "2020-03-15", "2020-03-15"]),
            "value": [1.0, 2.0, 3.0],
        }
    )


@pytest.mark.parametrize(
    ("as_of", "expected"),
    [("2020-02-14", []), ("2020-02-15", [1.0]), ("2020-03-15", [2.0, 3.0])],
)
def test_as_of_returns_only_what_was_published(vintages, as_of, expected):
    assert list(data.as_of_series(vintages, date.fromisoformat(as_of))) == expected


def test_vintage_published_before_its_period_is_critical(vintages):
    vintages.loc[0, "published"] = pd.Timestamp("2019-12-31")
    findings = data.validate_vintages("CPIAUCSL", vintages, date(2020, 6, 1))
    (f,) = found(findings, "vintage_order")
    assert f.severity == "critical"


def test_first_vintage_after_backtest_start_is_critical(vintages):
    (f,) = data.validate_vintages("CFNAIMA3", vintages, date(2008, 1, 1))
    assert (f.rule, f.severity, f.date) == ("vintage_coverage", "critical", date(2020, 2, 15))


def test_vintages_covering_the_start_pass(vintages):
    assert data.validate_vintages("CPIAUCSL", vintages, date(2020, 6, 1)) == []


# --- blocking and known exceptions ---------------------------------------------------


def test_only_unexplained_critical_findings_block():
    critical = data.Finding("missing_price", "critical", "SPY", date(2020, 1, 2), "")
    high = data.Finding("stale_price", "high", "BIL", date(2020, 1, 2), "")
    assert data.blocking([critical, high]) == [critical]
    known = (("missing_price", "SPY", date(2020, 1, 2), "exchange closed"),)
    assert data.blocking([critical, high], known) == []


# --- parsing and download ------------------------------------------------------------


def test_parse_tiingo_keeps_adjusted_and_raw_close():
    rows = [{"date": "2020-01-02T00:00:00.000Z", "close": 100.0, "adjClose": 95.0}]
    frame = data.parse_tiingo(rows)
    assert list(frame.index) == [pd.Timestamp("2020-01-02")]
    assert frame.iloc[0].to_dict() == {"close": 100.0, "adjClose": 95.0}


def test_parse_fred_reads_missing_marker():
    rows = [
        {"date": "2020-01-01", "realtime_start": "2020-02-15", "value": "1.5"},
        {"date": "2020-02-01", "realtime_start": "2020-03-15", "value": "."},
    ]
    frame = data.parse_fred(rows)
    assert frame["value"].iloc[0] == 1.5
    assert np.isnan(frame["value"].iloc[1])
    assert frame["published"].iloc[0] == pd.Timestamp("2020-02-15")


def test_download_errors_never_contain_the_key():
    def failing(url, headers):
        raise OSError(f"boom {url} {headers}")

    with pytest.raises(data.DownloadError) as error:
        data.fetch_fred("CPIAUCSL", "SECRETKEY", vintages=True, get=failing)
    assert "SECRETKEY" not in str(error.value)
    assert error.value.__cause__ is None and error.value.__suppress_context__


def test_fred_download_follows_pages():
    row = {"date": "2020-01-01", "realtime_start": "2020-02-15", "value": "1"}
    pages = [{"count": 2, "observations": [row]}, {"count": 2, "observations": [row]}]
    rows = data.fetch_fred("CPIAUCSL", "k", vintages=True, get=lambda url, h: pages.pop(0))
    assert len(rows) == 2


def test_tiingo_token_travels_in_a_header_not_the_url():
    seen = {}

    def get(url, headers):
        seen.update(url=url, headers=headers)
        return []

    data.fetch_tiingo("SPY", "SECRETKEY", get=get)
    assert "SECRETKEY" not in seen["url"]
    assert seen["headers"]["Authorization"] == "Token SECRETKEY"


# --- snapshot and build --------------------------------------------------------------


def test_snapshot_hash_ignores_order_and_sees_changes():
    prices = panel(SPY=wiggle(5), IEF=wiggle(5, 50))
    same = prices[["IEF", "SPY"]].iloc[::-1]
    changed = prices.copy()
    changed.iloc[2, 0] += 0.01
    assert data.content_hash({"p": prices}) == data.content_hash({"p": same})
    assert data.content_hash({"p": prices}) != data.content_hash({"p": changed})


def price_rows():
    days = pd.bdate_range("2008-01-01", periods=30)
    return [
        {"date": f"{d.date()}T00:00:00.000Z", "close": p, "adjClose": p}
        for d, p in zip(days, wiggle(30), strict=True)
    ]


MACRO_ROW = {"date": "2007-01-01", "realtime_start": "2007-02-15", "value": "1"}


def write_raw(raw):
    raw.mkdir(parents=True)
    for ticker in config.UNIVERSE:
        (raw / f"price_{ticker}.json").write_text(json.dumps(price_rows()))
    for series in config.VINTAGE_SERIES + config.LATEST_SERIES:
        (raw / f"macro_{series}.json").write_text(json.dumps([MACRO_ROW]))


def test_build_is_reproducible_and_writes_manifest(tmp_path):
    write_raw(tmp_path / "raw" / "run1")
    first = data.build(tmp_path / "raw" / "run1", tmp_path)
    second = data.build(tmp_path / "raw" / "run1", tmp_path)
    assert first.snapshot_hash == second.snapshot_hash
    assert first.blocking == []
    manifest = json.loads((tmp_path / "manifests" / f"{first.snapshot_hash}.json").read_text())
    assert manifest["rows"]["price_SPY"] == 30
    assert manifest["checks_not_run"] == ["second_source"]
    assert list(data.load_prices(tmp_path, first.snapshot_hash).columns) == sorted(config.UNIVERSE)
    assert set(data.load_macro(tmp_path, first.snapshot_hash)) == set(
        config.VINTAGE_SERIES + config.LATEST_SERIES
    )
    assert (tmp_path / "manifests" / f"{first.snapshot_hash}.md").exists()


def test_a_day_when_no_fund_traded_is_not_a_trading_day(tmp_path):
    # Tiingo sent a row for every fund on Christmas Day 2026: the last close again, volume 0.
    raw = tmp_path / "raw" / "20260101T000000000000Z"
    write_raw(raw)
    clean = data.build(raw, tmp_path)
    for path in raw.glob("price_*.json"):
        rows = [r | {"volume": 1000} for r in json.loads(path.read_text())]
        holiday = pd.Timestamp(rows[-1]["date"][:10]) + pd.Timedelta(days=1)
        rows.append(rows[-1] | {"date": f"{holiday.date()}T00:00:00.000Z", "volume": 0})
        path.write_text(json.dumps(rows))
    assert data.build(raw, tmp_path).snapshot_hash == clean.snapshot_hash


def test_one_fund_without_trades_keeps_its_price():
    # EFA on 2001-08-20 and EMB on 2008-02-20: a quiet day for one fund, not a holiday.
    day = "2008-02-20T00:00:00.000Z"
    quiet, busy = {"date": day, "volume": 0}, {"date": day, "volume": 500}
    assert data.untraded_days({"EMB": [quiet], "SPY": [busy]}) == set()
    assert data.untraded_days({"EMB": [quiet], "SPY": [quiet]}) == {"2008-02-20"}
    assert data.untraded_days({"EMB": [quiet], "SPY": [{"date": day}]}) == set()  # not stated


def test_blocked_snapshot_cannot_be_loaded(tmp_path):
    raw = tmp_path / "raw" / "run1"
    write_raw(raw)
    (raw / "price_GLD.json").write_text("[]")
    result = data.build(raw, tmp_path)
    assert [f.subject for f in result.blocking] == ["GLD"]
    for load in (data.load_prices, data.load_macro):
        with pytest.raises(data.ValidationError, match="GLD"):
            load(tmp_path, result.snapshot_hash)


def test_env_file_is_read_without_overriding_environment(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("# comment\nFRED_API_KEY=abc\nPRICE_DATA_API_KEY=\n")
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.delenv("PRICE_DATA_API_KEY", raising=False)
    assert data.read_key("FRED_API_KEY", tmp_path / ".env") == "abc"
    monkeypatch.setenv("FRED_API_KEY", "from-env")
    assert data.read_key("FRED_API_KEY", tmp_path / ".env") == "from-env"
    with pytest.raises(data.DownloadError, match="PRICE_DATA_API_KEY"):
        data.read_key("PRICE_DATA_API_KEY", tmp_path / ".env")


def test_download_writes_one_file_per_series_then_rebuilds_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    monkeypatch.setenv("PRICE_DATA_API_KEY", "k")

    def get(url, headers):
        return price_rows() if "tiingo" in url else {"count": 1, "observations": [MACRO_ROW]}

    assert data.main([], data_dir=tmp_path, get=get) == 0
    (run,) = [p for p in (tmp_path / "raw").iterdir() if p.is_dir()]
    expected = len(config.UNIVERSE) + len(config.VINTAGE_SERIES + config.LATEST_SERIES)
    assert len(list(run.glob("*.json"))) == expected
    assert data.main(["--offline"], data_dir=tmp_path) == 0


def test_main_reports_a_missing_key(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.delenv("PRICE_DATA_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    assert data.main([], data_dir=tmp_path) == 2
    assert "API_KEY" in capsys.readouterr().out


# --- review fixes (principles-reviewer, Step 1) ----------------------------------------


def test_price_history_starting_after_the_backtest_is_critical():
    prices = panel(SPY=wiggle(10))
    needed = prices.index[0].date()
    assert data.validate_coverage(prices, ["SPY"], needed) == []
    later = needed.replace(year=needed.year - 1)
    (f,) = data.validate_coverage(prices, ["SPY"], later)
    assert (f.rule, f.severity, f.subject) == ("price_coverage", "critical", "SPY")


def test_withdrawn_value_stays_missing(vintages):
    withdrawn = pd.DataFrame(
        {
            "date": [pd.Timestamp("2020-01-01")],
            "published": [pd.Timestamp("2020-04-15")],
            "value": [np.nan],
        }
    )
    series = data.as_of_series(pd.concat([vintages, withdrawn]), date(2020, 5, 1))
    assert np.isnan(series.iloc[0]) and series.iloc[1] == 3.0


def test_value_published_inside_its_own_month_is_critical(vintages):
    vintages.loc[0, "published"] = pd.Timestamp("2020-01-20")  # January value, mid-January
    (f,) = found(data.validate_vintages("CPIAUCSL", vintages, date(2020, 6, 1)), "vintage_order")
    assert f.severity == "critical"


@pytest.mark.parametrize(
    ("values", "start", "expected"),
    [([1.0], "2007-01-01", 0), ([np.nan], "2007-01-01", 1), ([1.0], "2023-01-01", 1)],
)
def test_macro_series_must_have_values_from_the_start(values, start, expected):
    table = pd.DataFrame({"date": pd.to_datetime([start]), "value": values})
    findings = data.validate_macro("DTB3", table, date(2008, 1, 1))
    assert [f.rule for f in findings] == ["macro_coverage"] * expected


def test_macro_series_without_a_required_start_only_needs_values():
    table = pd.DataFrame({"date": pd.to_datetime(["2018-04-02"]), "value": [1.0]})
    assert data.validate_macro("SOFR", table, None) == []


def test_latest_series_hash_ignores_download_day(tmp_path):
    hashes = []
    for run, day in (("run1", "2026-12-01"), ("run2", "2026-12-19")):
        write_raw(tmp_path / "raw" / run)
        row = {**MACRO_ROW, "realtime_start": day}
        (tmp_path / "raw" / run / "macro_DTB3.json").write_text(json.dumps([row]))
        hashes.append(data.build(tmp_path / "raw" / run, tmp_path).snapshot_hash)
    assert hashes[0] == hashes[1]


def test_edited_snapshot_is_refused(tmp_path):
    write_raw(tmp_path / "raw" / "run1")
    snapshot = data.build(tmp_path / "raw" / "run1", tmp_path).snapshot_hash
    path = tmp_path / "clean" / snapshot / "prices_adjusted.parquet"
    (pd.read_parquet(path) * 2).to_parquet(path)
    with pytest.raises(data.ValidationError, match="hash"):
        data.load_prices(tmp_path, snapshot)


def test_duplicate_price_date_blocks(tmp_path):
    raw = tmp_path / "raw" / "run1"
    write_raw(raw)
    rows = price_rows()
    (raw / "price_SPY.json").write_text(json.dumps(rows + rows[-1:]))
    result = data.build(raw, tmp_path)
    assert [(f.rule, f.subject) for f in result.blocking] == [("duplicate_date", "SPY")]


def test_non_positive_unadjusted_close_is_critical(tmp_path):
    raw = tmp_path / "raw" / "run1"
    write_raw(raw)
    rows = price_rows()
    rows[3]["close"] = 0.0
    (raw / "price_IEF.json").write_text(json.dumps(rows))
    (f,) = data.build(raw, tmp_path).blocking
    assert (f.rule, f.subject) == ("non_positive_price", "IEF")


def test_excused_finding_is_recorded_with_its_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(
        config, "KNOWN_EXCEPTIONS", (("missing_price", "GLD", None, "test: no history"),)
    )
    raw = tmp_path / "raw" / "run1"
    write_raw(raw)
    (raw / "price_GLD.json").write_text("[]")
    result = data.build(raw, tmp_path)
    assert [f for f in result.blocking if f.rule == "missing_price"] == []
    manifest = json.loads((tmp_path / "manifests" / f"{result.snapshot_hash}.json").read_text())
    assert [e["reason"] for e in manifest["excused"]] == ["test: no history"]
    report = (tmp_path / "manifests" / f"{result.snapshot_hash}.md").read_text()
    assert "test: no history" in report


@pytest.mark.parametrize(
    ("fetch", "body"),
    [
        (
            lambda get: data.fetch_fred("DTB3", "SECRETKEY", False, get),
            {"error_message": "key SECRETKEY is not registered"},
        ),
        (lambda get: data.fetch_tiingo("SPY", "SECRETKEY", get), {"detail": "Bad SECRETKEY"}),
    ],
)
def test_vendor_error_body_raises_without_the_key(fetch, body):
    with pytest.raises(data.DownloadError) as error:
        fetch(lambda url, headers: body)
    assert "SECRETKEY" not in str(error.value)


def test_failed_download_leaves_nothing_behind(tmp_path, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    monkeypatch.setenv("PRICE_DATA_API_KEY", "k")
    assert data.main([], data_dir=tmp_path, get=lambda url, h: {"detail": "quota"}) == 2
    assert list((tmp_path / "raw").iterdir()) == []


def test_manifest_records_as_of_and_download_time(tmp_path, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    monkeypatch.setenv("PRICE_DATA_API_KEY", "k")

    def get(url, headers):
        return price_rows() if "tiingo" in url else {"count": 1, "observations": [MACRO_ROW]}

    data.main([], data_dir=tmp_path, get=get)
    (manifest,) = (tmp_path / "manifests").glob("*.json")
    content = json.loads(manifest.read_text())
    assert content["as_of"] == str(pd.bdate_range("2008-01-01", periods=30)[-1].date())
    assert content["downloaded_at"].endswith("Z")
    assert len(content["raw_hash"]) == 16


def test_cash_asset_is_exempt_from_the_stale_check():
    bil = wiggle(20)
    bil[5:10] = [bil[5]] * 5
    findings = data.validate_prices(panel(BIL=bil), [config.CASH_ASSET])
    assert found(findings, "stale_price") == []


def test_build_merges_the_cfnai_archive(tmp_path):
    from plab import cfnai_archive

    raw = tmp_path / "raw" / "run1"
    write_raw(raw)
    alfred = [{"date": "2011-04-01", "realtime_start": "2011-05-23", "value": "0.2"}]
    (raw / f"macro_{config.GROWTH_SERIES}.json").write_text(json.dumps(alfred))
    archive = [
        (date(2007, 11, 1), date(2007, 12, 20), -0.5),
        (date(2011, 4, 1), date(2011, 5, 23), 0.2),
    ]
    cfnai_archive.write_archive({"u": archive}, tmp_path / config.CFNAI_ARCHIVE_FILE)
    result = data.build(raw, tmp_path)
    assert result.blocking == []
    macro = data.load_macro(tmp_path, result.snapshot_hash)[config.GROWTH_SERIES]
    assert list(macro["source"]) == ["Chicago Fed release", "ALFRED"]


def test_build_without_the_archive_blocks_on_growth_vintages(tmp_path):
    raw = tmp_path / "raw" / "run1"
    write_raw(raw)
    alfred = [{"date": "2011-04-01", "realtime_start": "2011-05-23", "value": "0.2"}]
    (raw / f"macro_{config.GROWTH_SERIES}.json").write_text(json.dumps(alfred))
    blocked = {(f.rule, f.subject) for f in data.build(raw, tmp_path).blocking}
    assert ("vintage_coverage", config.GROWTH_SERIES) in blocked
