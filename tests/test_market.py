"""Step D1 tests: live market data is validated, dated and tamper-evident (P1, P13).

Made-up data; no test touches the network.
"""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from plab import config, data, market
from plab.data import DownloadError, ValidationError

DAYS = pd.bdate_range("2026-09-01", "2026-12-24")


def price_rows(first: float = 100.0) -> list[dict]:
    closes = first * np.cumprod(1 + np.where(np.arange(len(DAYS)) % 2 == 0, 0.001, -0.001))
    return [{"date": f"{d.date()}T00:00:00.000Z", "close": c, "adjClose": c}
            for d, c in zip(DAYS, closes, strict=True)]


def fred_rows(series: str) -> dict:
    level = config.LIVE_LEVELS_AT_START[series]
    quoted = level if series in config.LIVE_NOT_PERCENT else level * 100
    rows = [{"date": str(d.date()), "realtime_start": "2026-12-26", "value": str(quoted)}
            for d in DAYS]
    return {"observations": rows, "count": len(rows)}


def fake_get(url, headers):
    if "tiingo" in url:
        return price_rows()
    return fred_rows(url.split("series_id=")[1].split("&")[0])


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "fred-secret")
    monkeypatch.setenv("PRICE_DATA_API_KEY", "price-secret")


@pytest.fixture
def saved(tmp_path, keys):
    return tmp_path, market.refresh(tmp_path, fake_get)


def test_tickers_cover_every_holding_and_candidate():
    needed = {t[k] for *_, t in config.LIVE_HOLDINGS for k in ("ticker", "index", "peer") if k in t}
    assert needed | set(config.LIVE_CANDIDATES) | {"GLD"} == set(market.tickers())


def test_refresh_then_load_gives_the_same_levels(saved):
    folder, result = saved
    tables = market.load(folder)
    assert tables.snapshot == result.snapshot
    now = market.at(tables, DAYS[-1].date())
    assert now.day == DAYS[-1].date()
    assert now.levels["DGS10"] == pytest.approx(0.0502)  # percent becomes a decimal
    assert now.levels["SP500"] == pytest.approx(7378.44)  # an index level does not
    assert now.dates["DGS10"] == DAYS[-1].date()


def test_an_edited_snapshot_is_refused(saved):
    folder, result = saved
    path = folder / result.snapshot / "close.parquet"
    table = pd.read_parquet(path)
    table.iloc[-1, 0] *= 2
    table.to_parquet(path)
    with pytest.raises(ValidationError, match="hash"):
        market.load(folder)


def test_a_day_sees_nothing_published_later(saved):
    folder, _ = saved
    tables = market.load(folder)
    day = DAYS[40].date()
    before = market.at(tables, day)
    changed = tables.close.copy()
    changed.iloc[41:] *= 3
    levels = tables.levels.copy()
    levels.loc[levels["date"] > pd.Timestamp(day), "value"] = 9.9
    later = market.Tables(tables.snapshot, changed, tables.adjusted, levels, tables.splits)
    after = market.at(later, day)
    assert (after.close, after.levels) == (before.close, before.levels)


def test_start_uses_the_approved_levels_not_later_revisions(saved):
    folder, _ = saved
    tables = market.load(folder)
    tables.levels["value"] *= 2
    assert market.at_start(tables).levels == config.LIVE_LEVELS_AT_START
    assert market.at_start(tables).day == config.LIVE_START
    assert market.at(tables).start_close == market.at_start(tables).close


def test_a_missing_price_day_blocks_the_snapshot(tmp_path, keys):
    def gappy(url, headers):
        rows = fake_get(url, headers)
        return rows[:20] + rows[21:] if "/MSFT/" in url else rows

    with pytest.raises(ValidationError, match="MSFT"):
        market.refresh(tmp_path, gappy)
    with pytest.raises(ValidationError, match="make live"):
        market.load(tmp_path)


def test_a_holiday_placeholder_is_not_a_trading_day(tmp_path, keys):
    # On 2026-12-25 the vendor sent a row for every ticker: the last close again, volume 0
    def with_christmas(url, headers):
        rows = fake_get(url, headers)
        if "tiingo" not in url:
            return rows
        last = rows[-1]
        return [r | {"volume": 1000} for r in rows] + [
            last | {"date": "2026-12-25T00:00:00.000Z", "volume": 0}]

    market.refresh(tmp_path, with_christmas)
    assert market.at(market.load(tmp_path)).day == date(2026, 12, 24)


def test_one_ticker_that_did_not_trade_keeps_its_price(tmp_path, keys):
    def idle(url, headers):
        rows = fake_get(url, headers)
        if "/GLD/" in url:
            rows[30] = rows[30] | {"volume": 0}
        return rows

    market.refresh(tmp_path, idle)
    assert len(market.load(tmp_path).close["GLD"].dropna()) == len(DAYS)


def test_splits_since_the_start_are_multiplied_up(tmp_path, keys):
    def split(url, headers):
        rows = fake_get(url, headers)
        if "/NVDA/" in url:  # one before the start is already in the price we bought at
            rows[10] = rows[10] | {"splitFactor": 4.0}
            rows[-1] = rows[-1] | {"splitFactor": 2.0}
        return rows

    market.refresh(tmp_path, split)
    tables = market.load(tmp_path)
    assert market.at(tables).splits == {"NVDA": 2.0}
    assert market.at_start(tables).splits == {}


def test_the_index_level_is_brought_up_to_the_day_of_the_prices(tmp_path, keys):
    # The S&P 500 level arrives a day after share prices. Without this the put would be priced
    # on yesterday's index beside today's S&P holding.
    def late(url, headers):
        body = fake_get(url, headers)
        if "series_id=SP500" in url:
            body["observations"] = body["observations"][:-1]
            body["count"] -= 1
        if "/SPY/" in url:
            last = body[-2]["close"] * 1.01
            body[-1] = body[-1] | {"close": last, "adjClose": last}
        return body

    market.refresh(tmp_path, late)
    now = market.at(market.load(tmp_path))
    assert now.levels["SP500"] == pytest.approx(7378.44 * 1.01)
    assert "moved with SPY since 2026-12-23" in now.notes["SP500"]


def test_old_data_is_flagged_when_it_is_used(saved):
    folder, _ = saved
    now = market.at(market.load(folder))
    assert market.warnings(now, date(2026, 12, 24)) == []
    late = market.warnings(now, date(2027, 1, 20))
    assert any("prices" in w for w in late) and any("US 10-year yield" in w for w in late)


def test_a_day_before_the_history_is_a_clear_error(saved):
    folder, _ = saved
    with pytest.raises(ValidationError, match="no prices"):
        market.at(market.load(folder), date(2010, 1, 1))


def test_an_old_level_is_reported_not_hidden(tmp_path, keys):
    def late(url, headers):
        body = fake_get(url, headers)
        if "SOFR" in url:
            body["observations"] = body["observations"][:-20]
            body["count"] = len(body["observations"])
        return body

    result = market.refresh(tmp_path, late)
    assert [f.subject for f in result.findings if f.rule == "stale_level"] == ["SOFR"]


def test_a_failed_download_leaves_the_last_snapshot_in_place(saved):
    folder, result = saved

    def down(url, headers):
        raise OSError("price-secret in a message")

    with pytest.raises(DownloadError) as error:
        market.refresh(folder, down)
    assert "secret" not in str(error.value)
    assert market.load(folder).snapshot == result.snapshot


def test_the_manifest_records_dates_and_findings_but_no_prices(saved):
    folder, result = saved
    manifest = json.loads((folder / result.snapshot / "manifest.json").read_text())
    assert manifest["last_close"] == "2026-12-24"
    assert manifest["snapshot"] == result.snapshot
    assert date.fromisoformat(manifest["downloaded"][:10])
    assert "close" not in manifest


# --- dividends, and the levels in use on a day (P13, change log 0.35) ------------------------


def saved_tables(tmp_path):
    market.refresh(tmp_path, fake_get)
    return market.load(tmp_path)


def test_dividends_since_the_start_come_from_the_adjusted_price(tmp_path, keys):
    """SPY closes at 98 after paying 2 on 100; the vendor lowers its earlier adjusted prices."""
    tables = saved_tables(tmp_path)
    close, adjusted = tables.close.copy(), tables.adjusted.copy()
    close["SPY"], adjusted["SPY"] = 100.0, 98.0
    close.iloc[-1, close.columns.get_loc("SPY")] = 98.0
    paid = market.Tables("x", close, adjusted, tables.levels, tables.splits)
    assert market.at(paid).dividends == {"SPY": pytest.approx(100 / 98)}
    # Before it was paid, and on the start date, there is none.
    assert market.at(paid, config.LIVE_START).dividends == {}
    assert market.at_start(paid).dividends == {}


def test_a_split_is_not_taken_for_a_dividend(tmp_path, keys):
    tables = saved_tables(tmp_path)
    close, adjusted = tables.close.copy(), tables.adjusted.copy()
    close["SPY"], adjusted["SPY"] = 100.0, 50.0
    close.iloc[-1, close.columns.get_loc("SPY")] = 50.0
    split = pd.DataFrame({"ticker": ["SPY"], "date": [DAYS[-1]], "factor": [2.0]})
    now = market.at(market.Tables("x", close, adjusted, tables.levels, split))
    assert now.splits == {"SPY": 2.0} and now.dividends == {}


def test_the_rounding_of_an_adjusted_price_is_not_a_dividend(tmp_path, keys):
    tables = saved_tables(tmp_path)
    adjusted = tables.adjusted.copy()
    adjusted.iloc[-1] *= 1 + 5e-6
    assert market.at(market.Tables("x", tables.close, adjusted, tables.levels,
                                   tables.splits)).dividends == {}


def save_as(folder, name, last_close, downloaded, level):
    """A saved download with one level that tells which it is."""
    tables = market.load(folder)
    levels = tables.levels.assign(value=level)
    found = {"close": tables.close, "adjusted": tables.adjusted, "levels": levels,
             "splits": tables.splits}
    name = data.content_hash(found) if name is None else name
    (folder / name).mkdir()
    for part, table in found.items():
        table.to_parquet(folder / name / f"{part}.parquet")
    (folder / name / "manifest.json").write_text(json.dumps(
        {"snapshot": name, "downloaded": downloaded, "last_close": last_close}))
    return name


def test_the_levels_in_use_are_those_of_the_last_download_for_that_close(tmp_path, keys):
    tables = saved_tables(tmp_path)
    assert market.levels_in_use(date(2026, 12, 23), tmp_path) is None  # it ends on the 24th
    assert market.levels_in_use(date(2026, 12, 24), tmp_path).equals(tables.levels)
    # A download that wrongly ended on the 25th was replaced the same day by a right one.
    save_as(tmp_path, None, "2026-12-25", "2027-01-01T10:00:00+00:00", 0.02)
    save_as(tmp_path, None, "2026-12-24", "2027-01-01T11:00:00+00:00", 0.03)
    save_as(tmp_path, None, "2026-12-29", "2027-01-02T10:00:00+00:00", 0.04)
    for day, level in ((24, 0.03), (29, 0.04)):
        assert set(market.levels_in_use(date(2026, 12, day), tmp_path)["value"]) == {level}
    # Days without a download: older levels would put several days of moves into one day's change.
    assert market.levels_in_use(date(2026, 12, 28), tmp_path) is None


def test_a_damaged_download_is_passed_over(tmp_path, keys):
    tables = saved_tables(tmp_path)
    save_as(tmp_path, "not-its-hash", "2026-12-24", "2027-01-01T10:00:00+00:00", 0.02)
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "manifest.json").write_text("{")
    cut = save_as(tmp_path, None, "2026-12-24", "2027-01-01T11:00:00+00:00", 0.03)
    (tmp_path / cut / "levels.parquet").write_bytes(b"PAR1")  # the write was cut short
    assert market.levels_in_use(date(2026, 12, 24), tmp_path).equals(tables.levels)
    assert market.levels_in_use(date(2026, 12, 24), tmp_path / "nowhere") is None


def test_a_quote_request_does_not_wait_a_minute(monkeypatch, keys):
    waited = []

    def silent(request, timeout):
        waited.append(timeout)
        raise TimeoutError

    monkeypatch.setattr("urllib.request.urlopen", silent)
    with pytest.raises(data.DownloadError):
        market.fetch_quotes()
    assert waited == [config.LIVE_HTTP_SECONDS]
