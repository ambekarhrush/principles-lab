"""Step D2 tests: editing the portfolio, refreshing its prices, and the run record (P13, P17).

Made-up data; no test touches the network. The two saved days are 23 December (the start) and
24 December, on which the S&P 500 fund rises 1% and nothing else moves.
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from plab import config, desk, market, sample_news
from plab.data import DownloadError
from plab.runlog import Run
from plab.shocks import Link
from tests.test_ranking import make_shocks

START, NEXT = pd.Timestamp(config.LIVE_START), pd.Timestamp("2026-12-24")


def make_tables() -> market.Tables:
    days = [pd.Timestamp(config.LIVE_REPORTED), START, NEXT]
    close = pd.DataFrame(100.0, index=days, columns=market.tickers())
    close.loc[NEXT, "SPY"] = 101.0
    levels = pd.DataFrame([{"series": s, "date": d, "value": v}
                           for s, v in config.LIVE_LEVELS_AT_START.items() for d in days])
    splits = pd.DataFrame({"ticker": [], "date": pd.to_datetime([]), "factor": []})
    return market.Tables("testhash", close, close.copy(), levels, splits)


def quotes(last=None, previous=None, day="2026-12-28", volume=1000):
    """The vendor's quote rows: one per ticker, stamped 16:00 in New York (21:00 UTC)."""
    last, previous = last or {}, previous or {"SPY": 101.0}
    return [{"ticker": t, "tngoLast": last.get(t, previous.get(t, 100.0)), "volume": volume,
             "prevClose": previous.get(t, 100.0), "timestamp": f"{day}T21:00:00+00:00"}
            for t in market.tickers()]


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def make_desk(clock, rows=None, **kwargs):
    fetch = rows if callable(rows) else lambda: rows
    settings = {"load": make_tables, "newest": lambda: "testhash",
                "measure": lambda tables: replace(make_shocks(), snapshot=tables.snapshot),
                "now": lambda: datetime(2026, 12, 28, 15, tzinfo=UTC)} | kwargs
    return desk.Desk(fetch_quotes=fetch, clock=clock, today=lambda: date(2026, 12, 28), **settings)


@pytest.fixture
def d(clock):
    return make_desk(clock)


# --- opening -----------------------------------------------------------------------------


def test_the_desk_opens_on_the_latest_close(d):
    # 6% of 100m in the S&P rose 1%, so it gained 60,000. The put uses the index level, which was
    # published for the 24th and did not move.
    view = d.view()
    row = next(r for r in view["rows"] if r["id"] == "sp500")
    assert view["as_of"] == "2026-12-24"
    assert row["value"] == pytest.approx(6_060_000)
    assert row["day_change"] == pytest.approx(60_000)
    assert row["day_return"] == pytest.approx(0.01)
    assert view["day_change"] == pytest.approx(sum(r["day_change"] for r in view["rows"]))
    assert len(view["rows"]) == 36
    json.dumps(view, allow_nan=False)  # everything the page needs, and nothing JSON cannot hold


def test_a_row_says_what_is_real_and_what_is_invented(d):
    rows = {r["id"]: r for r in d.view()["rows"]}
    assert rows["sp500"]["terms"] == "real"
    assert rows["office"]["terms"] == "invented"
    assert {i["kind"] for i in rows["office"]["inputs"]} == {"real", "assumed"}
    assert "$4.00m" in rows["office"]["steps"][-1]


# --- editing -----------------------------------------------------------------------------


def test_raising_a_weight_is_paid_from_cash(d):
    before = d.view()
    d.set_weight("gold", 0.08)
    after = d.view()
    rows = {r["id"]: r for r in after["rows"]}
    cash_before = next(r for r in before["rows"] if r["id"] == "tbills")["value"]
    gold_before = next(r for r in before["rows"] if r["id"] == "gold")["value"]
    assert rows["gold"]["weight"] == pytest.approx(0.08)
    assert after["total"] == pytest.approx(before["total"], abs=0.01)
    assert rows["tbills"]["value"] == pytest.approx(
        cash_before - (0.08 * before["total"] - gold_before))
    assert sum(r["weight"] for r in after["rows"]) == pytest.approx(1.0)
    assert after["version"] == before["version"] + 1
    assert rows["gold"]["edited"] and rows["tbills"]["edited"] and not rows["office"]["edited"]


def test_an_edit_that_needs_more_cash_than_there_is_is_refused(d):
    before = d.view()
    with pytest.raises(desk.EditRefused, match="cash"):
        d.set_weight("gold", 0.50)
    after = d.view()
    assert after["rows"] == before["rows"] and after["version"] == before["version"]
    assert d.runs[-1].status == "refused"


@pytest.mark.parametrize(("holding", "weight", "reason"), [
    ("tbills", 0.10, "other side"),
    ("gold", -0.01, "between"),
    ("gold", 1.2, "between"),
    ("gold", float("nan"), "between"),
    ("tulips", 0.01, "not a holding"),
])
def test_edits_that_make_no_sense_are_refused(d, holding, weight, reason):
    with pytest.raises(desk.EditRefused, match=reason):
        d.set_weight(holding, weight)


def test_a_holding_can_be_removed_and_added_back(d):
    total = d.view()["total"]
    d.set_weight("office", 0.0)
    view = d.view()
    assert "office" not in [r["id"] for r in view["rows"]]
    assert "office" in [a["id"] for a in view["available"]]
    assert view["total"] == pytest.approx(total, abs=0.01)
    d.set_weight("office", 0.03)
    assert next(r for r in d.view()["rows"] if r["id"] == "office")["weight"] == pytest.approx(0.03)


def test_a_modelled_candidate_can_be_added(d):
    d.set_weight("nvda", 0.02)
    row = next(r for r in d.view()["rows"] if r["id"] == "nvda")
    assert (row["name"], row["asset_class"], row["method"]) == ("Nvidia", "Public equity",
                                                               "Market price")
    assert row["weight"] == pytest.approx(0.02)


def test_a_contract_worth_less_than_nothing_can_only_be_removed(clock):
    # At a 1% five-year yield, paying 3.87% fixed is a liability: a positive weight has no meaning
    tables = make_tables()
    late = (tables.levels["series"] == "DGS5") & (tables.levels["date"] == NEXT)
    tables.levels.loc[late, "value"] = 0.01
    d = make_desk(clock, load=lambda: tables)
    before = d.view()
    swap = next(r for r in before["rows"] if r["id"] == "rate_swap")
    assert swap["value"] < 0
    with pytest.raises(desk.EditRefused, match="less than nothing"):
        d.set_weight("rate_swap", 0.01)
    d.set_weight("rate_swap", 0.0)  # settling it costs cash
    cash = [next(r for r in v["rows"] if r["id"] == "tbills")["value"] for v in (before, d.view())]
    assert cash[1] == pytest.approx(cash[0] + swap["value"])


def test_reset_returns_to_the_starting_portfolio(d):
    before = d.view()
    d.set_weight("gold", 0.08)
    d.set_weight("nvda", 0.01)
    d.reset()
    after = d.view()
    assert after["rows"] == before["rows"]
    assert after["version"] > before["version"]  # a new version, not a rewritten old one


# --- the record of a run --------------------------------------------------------------------


def test_an_edit_records_the_steps_that_ran_and_no_ai(d):
    heard = []
    d.set_weight("gold", 0.08, heard.append)
    record = d.runs[-1].record()
    assert [s["title"] for s in record["steps"]] == [
        "Check the edit", "Move the cash", "Reprice the portfolio", "Check the result",
        "Check the records", "Rank the headlines", "Check the ranking"]
    assert record["status"] == "ok" and record["ai_calls"] == 0
    assert all(s["ms"] > 0 for s in record["steps"])
    checks = record["steps"][3]["checks"]
    assert len(checks) == 6 and all(c["passed"] for c in checks)
    # Each step is announced when it starts and again when it ends, while the run is going
    assert [(h["step"]["id"], h["step"]["status"]) for h in heard][:4] == [
        (1, "running"), (1, "ok"), (2, "running"), (2, "ok")]


def test_a_failed_check_keeps_the_old_portfolio(d, monkeypatch):
    before = d.view()
    with monkeypatch.context() as patch, pytest.raises(desk.EditRefused, match="check"):
        patch.setattr(config, "LIVE_BOOK_TOLERANCE", -1.0)  # no gap is this small
        d.set_weight("gold", 0.08)
    assert d.view()["rows"] == before["rows"]
    assert d.runs[-1].record()["steps"][-1]["status"] == "failed"


def test_a_step_that_did_not_run_is_not_in_the_record(d):
    with pytest.raises(desk.EditRefused):
        d.set_weight("gold", 0.50)
    assert [s["title"] for s in d.runs[-1].record()["steps"]] == ["Check the edit"]


def test_an_unexpected_error_is_recorded_by_type_only():
    run = Run("Test")
    with pytest.raises(KeyError), run.step("Look something up", "data"):
        raise KeyError("a-secret-key")
    record = json.dumps(run.record())
    assert "KeyError" in record and "a-secret-key" not in record


def test_ai_calls_are_counted_from_the_steps():
    run = Run("Test")
    with run.step("Read two headlines", "ai") as step:
        step.prompt = "The rules"
        step.exchange("One", "sent", "received", True, "", 10.0, 50, 0.001)
        step.exchange("Two", "sent", "nonsense", False, "not JSON", 5.0, 40, 0.001)
        step.exchange("Two", "sent again", "received", True, "", 5.0, 40, 0.001, {"new": 40})
    with run.step("Rank them", "maths"):
        pass
    record = run.record()
    assert record["ai_calls"] == 3  # requests made, not steps or headlines
    assert record["steps"][0]["exchanges"][1] == {
        "title": "Two", "sent": "sent", "received": "nonsense", "ok": False, "note": "not JSON",
        "ms": 5.0, "tokens": 40, "cost": 0.001, "split": None}
    assert record["steps"][0]["exchanges"][2]["split"] == {"new": 40}


# --- refreshing prices ----------------------------------------------------------------------


def test_new_quotes_move_the_portfolio(clock):
    d = make_desk(clock, quotes(last={"SPY": 101.0, "GLD": 110.0}))
    d.refresh()
    view = d.view()
    gold = next(r for r in view["rows"] if r["id"] == "gold")
    assert view["as_of"] == "2026-12-28"
    assert gold["value"] == pytest.approx(6_600_000)
    assert gold["day_change"] == pytest.approx(600_000)  # against the saved close of the 24th


def test_the_put_is_priced_on_the_same_move_as_the_index_fund(clock):
    d = make_desk(clock, quotes(last={"SPY": 90.9}))  # 10% below its last close of 101
    d.refresh()
    put = next(r for r in d.view()["rows"] if r["id"] == "sp500_put")
    shown = next(i for i in put["inputs"] if i["label"] == "S&P 500")
    assert shown["value"] == pytest.approx(7378.44 * 0.9)
    assert "SPY" in shown["source"]


def test_a_holiday_quote_is_not_a_new_price(clock):
    # On 2026-12-25 the vendor stamped the previous close with the holiday's date, volume 0
    d = make_desk(clock, quotes(day="2026-12-25", volume=0))
    before = d.view()
    d.refresh()
    assert d.view()["as_of"] == "2026-12-24"
    assert d.view()["rows"] == before["rows"]
    record = d.runs[-1].record()
    assert "nothing has traded" in record["summary"] and "2026-12-24" in record["summary"]
    # Nothing was compared, so the record must not say that anything was
    assert record["steps"][-1]["checks"] == [] and "compared" not in json.dumps(record)


def test_quotes_that_do_not_follow_our_saved_close_are_refused(clock):
    # The vendor says the last close was 50, we saved 101: a split, or a day we never saved
    d = make_desk(clock, quotes(previous={"SPY": 50.0}))
    before = d.view()
    with pytest.raises(desk.EditRefused, match="make live"):
        d.refresh()
    assert d.view()["rows"] == before["rows"]


def test_a_missing_quote_is_refused(clock):
    d = make_desk(clock, [q for q in quotes() if q["ticker"] != "GLD"])
    with pytest.raises(desk.EditRefused, match="GLD"):
        d.refresh()


def test_a_failed_download_keeps_the_prices_on_screen(clock):
    def fail():
        raise DownloadError("Download of quotes failed (429)")

    d = make_desk(clock, fail)
    before = d.view()
    with pytest.raises(desk.EditRefused, match="429"):
        d.refresh()
    assert d.view()["rows"] == before["rows"]


def test_quotes_are_not_fetched_again_within_the_minute(clock):
    calls = []

    def fetch():
        calls.append(1)
        return quotes()

    d = make_desk(clock, fetch)
    d.refresh()
    d.refresh()
    assert len(calls) == 1
    assert d.runs[-1].record()["steps"][0]["title"] == "Reuse the last quotes"
    clock.now += config.LIVE_QUOTES_MIN_SECONDS
    d.refresh()
    assert len(calls) == 2


def test_edits_survive_a_refresh(clock):
    d = make_desk(clock, quotes(last={"SPY": 101.0, "GLD": 110.0}))
    d.set_weight("office", 0.0)
    d.refresh()
    assert d.view()["as_of"] == "2026-12-28"
    assert "office" not in [r["id"] for r in d.view()["rows"]]


def test_the_quote_request_is_one_call_with_the_key_in_a_header(monkeypatch):
    monkeypatch.setenv("PRICE_DATA_API_KEY", "price-secret")
    seen = []

    def get(url, headers):
        seen.append((url, headers))
        return quotes()

    assert len(market.fetch_quotes(get)) == len(market.tickers())
    ((url, headers),) = seen
    assert "price-secret" not in url and "price-secret" in headers["Authorization"]
    assert all(t in url for t in market.tickers())


# --- from the Step D2 review -----------------------------------------------------------------
# Each of these was a wrong record or a gap that the first tests missed.


def cash_of(d):
    return next(r for r in d.view()["rows"] if r["cash"])


def test_a_refusal_is_repeated_not_turned_into_reused_prices(clock):
    d = make_desk(clock, quotes(previous={"SPY": 50.0}))
    for _ in range(2):
        with pytest.raises(desk.EditRefused, match="make live"):
            d.refresh()
        assert d.runs[-1].status == "refused"
        clock.now += 5


def test_quiet_quotes_after_a_refresh_name_the_day_on_screen(clock):
    rows = quotes(last={"SPY": 102.0})
    d = make_desk(clock, lambda: rows)
    d.refresh()
    rows = quotes(day="2026-12-29", volume=0)
    clock.now += config.LIVE_QUOTES_MIN_SECONDS
    d.refresh()
    assert d.view()["as_of"] == "2026-12-28"
    assert "2026-12-28" in d.runs[-1].summary and "2026-12-24" not in d.runs[-1].summary


def test_quotes_without_volume_prove_nothing(clock):
    d = make_desk(clock, quotes(volume=None))
    with pytest.raises(desk.EditRefused, match="volume"):
        d.refresh()


def test_a_ticker_that_has_not_traded_keeps_its_saved_close_and_date(clock):
    rows = [q | {"volume": 0, "tngoLast": 55.0} if q["ticker"] == "GLD" else q for q in quotes()]
    d = make_desk(clock, rows)
    d.refresh()
    gold = next(r for r in d.view()["rows"] if r["id"] == "gold")
    assert gold["value"] == pytest.approx(6_000_000)
    assert gold["inputs"][0]["as_of"] == "2026-12-24"


def test_a_quote_belongs_to_the_new_york_day(clock):
    # 01:00 UTC on the 29th is the evening of the 28th in New York
    rows = [q | {"timestamp": "2026-12-29T01:00:00+00:00"} for q in quotes()]
    d = make_desk(clock, rows)
    d.refresh()
    assert d.view()["as_of"] == "2026-12-28"


def test_a_quote_for_a_day_already_saved_is_not_new(clock):
    d = make_desk(clock, quotes(last={"GLD": 110.0}, day="2026-12-24"))
    d.refresh()
    assert next(r for r in d.view()["rows"] if r["id"] == "gold")["value"] == 6_000_000


@pytest.mark.parametrize(("previous", "accepted"), [(100.05, True), (100.2, False)])
def test_the_gap_allowed_to_our_saved_close(clock, previous, accepted):
    d = make_desk(clock, quotes(previous={"SPY": 101.0, "GLD": previous}))
    if accepted:
        d.refresh()
        assert d.runs[-1].record()["steps"][1]["checks"][0]["passed"]
    else:
        with pytest.raises(desk.EditRefused, match="GLD"):
            d.refresh()


def test_a_move_the_size_of_a_split_is_refused(clock):
    d = make_desk(clock, quotes(last={"GLD": 50.0}))  # 2-for-1, previous close not adjusted
    with pytest.raises(desk.EditRefused, match="GLD"):
        d.refresh()


@pytest.mark.parametrize("broken", [
    {"timestamp": None}, {"timestamp": "soon"}, {"tngoLast": True}, {"prevClose": None}])
def test_a_malformed_quote_is_refused_in_words(clock, broken):
    d = make_desk(clock, [q | broken if q["ticker"] == "GLD" else q for q in quotes()])
    with pytest.raises(desk.EditRefused, match="GLD"):
        d.refresh()


def test_an_index_priced_holding_moves_with_its_index(clock):
    # Startup: 1.5 x technology. Up 10% on the day, so up 15%.
    d = make_desk(clock, quotes(last={"XLK": 110.0}))
    d.refresh()
    row = next(r for r in d.view()["rows"] if r["id"] == "startup")
    assert row["day_return"] == pytest.approx(0.15)


def test_the_day_change_is_from_the_saved_close_after_every_refresh(clock):
    rows = quotes(last={"GLD": 110.0})
    d = make_desk(clock, lambda: rows)
    d.refresh()
    rows = quotes(last={"GLD": 105.0})
    clock.now += config.LIVE_QUOTES_MIN_SECONDS
    d.refresh()
    gold = next(r for r in d.view()["rows"] if r["id"] == "gold")
    assert gold["day_change"] == pytest.approx(300_000)


def test_newly_saved_data_is_picked_up_without_a_restart(clock):
    # The next morning: quotes no longer follow our closes, `make live` saves the missing day
    later = make_tables()
    later.close.loc[pd.Timestamp("2026-12-28")] = 100.0
    later = market.Tables("newhash", later.close, later.close.copy(), later.levels, later.splits)
    saved = {"testhash": make_tables(), "newhash": later}
    newest = ["testhash"]
    d = make_desk(clock, quotes(previous={"SPY": 100.0}, day="2026-12-29"),
                  load=lambda: saved[newest[0]], newest=lambda: newest[0])
    with pytest.raises(desk.EditRefused, match="make live"):
        d.refresh()
    assert d.view()["snapshot"] == "testhash"
    newest[0] = "newhash"
    d.refresh()
    view = d.view()
    assert (view["snapshot"], view["as_of"], view["compared_with"]) == (
        "newhash", "2026-12-29", "2026-12-28")


def test_every_dollar_of_cash_can_be_used(d):
    view = d.view()
    for row in view["rows"]:
        if row["cash"] or row["value"] <= 0:
            continue
        d.set_weight(row["id"], (row["value"] + cash_of(d)["value"]) / view["total"])
        assert cash_of(d)["value"] == 0 and cash_of(d)["units"] == 0
        assert d.view()["total"] == pytest.approx(view["total"], abs=0.01)
        d.reset()


def test_putting_every_weight_back_leaves_nothing_marked_as_changed(d):
    # As Undo does. The division can leave a hair of a unit, which is not a change.
    for row in d.view()["rows"]:
        if row["weight"] > 0.005 and not row["cash"]:
            d.set_weight(row["id"], row["weight"] / 2)
            d.set_weight(row["id"], row["weight"])
            assert not d.view()["edited"], row["id"]
    d.set_weight("gold", 0.0)
    assert d.view()["edited"]


@pytest.mark.parametrize(("holding", "weight", "reason"), [
    ("nvda", 0.0, "not held"), ("gold", None, "already")])
def test_an_edit_that_changes_nothing_says_so(d, holding, weight, reason):
    if weight is None:
        weight = next(r for r in d.view()["rows"] if r["id"] == holding)["weight"]
    with pytest.raises(desk.EditRefused, match=reason):
        d.set_weight(holding, weight)
    assert not d.view()["edited"]


def test_typing_the_weight_on_screen_is_not_a_trade(d):
    # The screen shows two decimals. Typing them back must not trade the hidden remainder.
    weight = next(r for r in d.view()["rows"] if r["id"] == "gold")["weight"]
    shown = round(weight, 4)
    assert shown != weight
    with pytest.raises(desk.EditRefused, match="already at"):
        d.set_weight("gold", shown)
    d.set_weight("gold", shown + 0.0001)


def test_the_checks_catch_a_wrong_result(d, monkeypatch):
    """Break the pricing engine during an edit: gold gets one dollar too much per unit."""
    real = desk.holdings.value_book

    def wrong(units, now):
        book = real(units, now)
        rows = tuple(replace(r, value=r.value + r.units) if r.id == "gold" else r
                     for r in book.rows)
        return replace(book, rows=rows, total=sum(r.value for r in rows))

    monkeypatch.setattr(desk.holdings, "value_book", wrong)
    with pytest.raises(desk.EditRefused, match="check failed"):
        d.set_weight("office", 0.03)
    failed = {c["name"] for c in d.runs[-1].steps[-1].checks if not c["passed"]}
    assert failed == {"Listed holdings equal units × price", "The total did not change",
                      "No other holding changed value"}


def test_negative_cash_is_caught_even_if_the_first_check_missed_it(d):
    before = d.view()
    with d._run("Test", None) as run, pytest.raises(desk.EditRefused, match="Cash is not negative"):
        d._commit(run, d.units | {"tbills": -1.0}, d.tables, d.market)
    assert d.view() == before


def test_loading_is_timed_inside_its_step(clock):
    def slow():
        time.sleep(0.02)
        return make_tables()

    assert make_desk(clock, load=slow).runs[-1].steps[0].ms >= 20


def test_an_answer_carries_its_own_run_even_when_actions_overlap(clock):
    d = make_desk(clock)
    actions = [lambda e: d.set_weight("gold", 0.07, e), lambda e: d.set_weight("office", 0.03, e),
               d.reset] * 20
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(d.perform, actions))
    names = ["Set Gold", "Set New York office", "Reset"] * 20
    assert all(a["run"]["action"].startswith(n) for a, n in zip(answers, names, strict=True))
    assert all(a["run"]["status"] != "running" for a in answers)


# --- the news (Step D3) ------------------------------------------------------------------------


def news(d):
    return {i["id"]: i for i in d.latest()["news"]["items"]}


def test_the_desk_opens_with_ranked_and_labelled_headlines(d):
    shown = d.latest()["news"]
    assert (shown["source"], shown["label"]) == ("sample", "Invented headlines")
    assert "None of these events happened" in shown["note"]
    assert [i["rank"] for i in shown["items"]] == list(range(1, len(shown["items"]) + 1))
    assert all(i["invented"] and i["previous_rank"] is None for i in shown["items"])
    json.dumps(shown, allow_nan=False)
    titles = [s.title for s in d.runs[-1].steps]
    assert titles[-4:] == [
        "Check the records", "Measure the shocks", "Rank the headlines", "Check the ranking"]


def test_an_edit_ranks_the_news_again_without_measuring_again(clock):
    calls = []

    def measure(tables):
        calls.append(tables.snapshot)
        return replace(make_shocks(), snapshot=tables.snapshot)

    d = make_desk(clock, measure=measure)
    before = news(d)
    d.set_weight("microsoft", 0.0)
    after = news(d)
    assert calls == ["testhash"]
    ms = after["microsoft-cloud"]
    assert before["microsoft-cloud"]["score"] > 0 and ms["score"] == 0
    assert ms["previous_rank"] == before["microsoft-cloud"]["rank"] < ms["rank"]
    assert ms["because"]["id"] == "microsoft" and ms["because"]["after"] == 0
    moved = sum(i["previous_rank"] != i["rank"] for i in after.values())
    assert f"{moved} headlines changed place" in d.runs[-1].summary
    assert d.runs[-1].record()["ai_calls"] == 0


def test_a_refused_edit_leaves_the_news_as_it_was(d):
    before = d.latest()["news"]
    with pytest.raises(desk.EditRefused):
        d.set_weight("gold", 0.9)
    assert d.latest()["news"] == before


def test_reset_returns_the_news_to_its_starting_order(d):
    first = d.latest()["news"]["items"]
    d.set_weight("microsoft", 0.0)
    d.reset()
    assert [i["id"] for i in d.latest()["news"]["items"]] == [i["id"] for i in first]


def test_new_saved_data_measures_the_shocks_again(clock):
    calls, newest = [], ["testhash"]

    def measure(tables):
        calls.append(tables.snapshot)
        return replace(make_shocks(), snapshot=tables.snapshot)

    d = make_desk(clock, quotes(volume=0), measure=measure, newest=lambda: newest[0],
                  load=lambda: replace(make_tables(), snapshot=newest[0]))
    newest[0] = "newhash"
    d.refresh()
    assert calls == ["testhash", "newhash"]


def test_a_wrong_effect_or_quote_is_caught_and_nothing_changes(d, monkeypatch):
    before = d.latest()
    real = desk.ranking.effects
    with monkeypatch.context() as m:
        m.setattr(desk.ranking, "effects",
                  lambda *a: {h: x + (h == "gold") for h, x in real(*a).items()})
        with pytest.raises(desk.EditRefused, match="Listed holdings"):
            d.set_weight("office", 0.03)
    first, *rest = d.feed.headlines
    bad = replace(first, reading=replace(first.reading, quote="never said"))
    d.feed = replace(d.feed, headlines=(bad, *rest))
    with pytest.raises(desk.EditRefused, match="Every record"):
        d.set_weight("office", 0.03)
    after = d.latest()
    assert (after["portfolio"], after["news"]) == (before["portfolio"], before["news"])


def test_a_wrong_score_or_order_is_caught(d, monkeypatch):
    """The scores are worked out again from the effects, not read back from the ranking."""
    real = desk.ranking.rank

    def wrong(change):
        def rank(*a, **k):
            r = real(*a, **k)
            return replace(r, items=change(r.items))
        return rank

    for change in (lambda items: items[1:2] + items[:1] + items[2:],
                   lambda items: (replace(items[0], score=items[0].score * 1.01), *items[1:])):
        monkeypatch.setattr(desk.ranking, "rank", wrong(change))
        with pytest.raises(desk.EditRefused, match="Scores"):
            d.set_weight("office", 0.03)


def test_a_shock_no_price_can_take_sets_the_story_aside_and_not_the_edit(d):
    d.shocks = replace(d.shocks, sizes=d.shocks.sizes | {"equities": (1.0, 1.0, 1.5)})
    d.set_weight("office", 0.03)
    # Two invented headlines are about US shares: one at severity 3 (-150%), one at 2 (-100%)
    assert d.news.aside == ("shares-slide", "stagflation")
    assert not {"shares-slide", "stagflation"} & news(d).keys() and len(news(d)) == 14
    assert dict(d.runs[-1].steps[-2].facts)["Set aside, no price could take the move"] == "2"


def test_a_malformed_record_is_refused_before_it_is_priced(d):
    first, *rest = d.feed.headlines
    bad = replace(first, reading=replace(first.reading, severity=1.0))
    d.feed = replace(d.feed, headlines=(bad, *rest))
    with pytest.raises(desk.EditRefused, match="Every record"):
        d.set_weight("office", 0.03)
    assert d.runs[-1].steps[-1].title == "Check the records"


def test_ages_are_measured_from_the_opening_and_the_facts_are_right(clock):
    times = iter([datetime(2026, 12, 28, 15, tzinfo=UTC), datetime(2026, 12, 28, 23, tzinfo=UTC)])
    links = {"GLD": Link(1.0, 5.0, 156, True), "TLT": Link(1.0, 1.0, 156, False)}
    d = make_desk(clock, now=lambda: next(times),
                  measure=lambda t: replace(make_shocks(rates=links), snapshot=t.snapshot))
    assert news(d)["shares-slide"]["age_hours"] == 1
    facts = dict(d.runs[-1].steps[-3].facts)
    assert facts["Links measured"] == "2, over 156 weeks"
    assert facts["Reliable enough to use"] == "1" and facts["Shortest history"] == "2,500 days"
    d.set_weight("microsoft", 0.0)
    assert news(d)["shares-slide"]["age_hours"] == 1
    moved = sum(i["previous_rank"] != i["rank"] for i in news(d).values())
    assert dict(d.runs[-1].steps[-2].facts)["Changed place"] == str(moved)


# --- real headlines (Step D4) ----------------------------------------


def live_feed(hours=0, count=3):
    """Made-up stories in the shape that reading real ones gives."""
    at = datetime(2026, 12, 28, 15, tzinfo=UTC)
    some = tuple(replace(h, invented=False, url=f"https://example.com/{h.id}", also=n)
                 for n, h in enumerate(sample_news.headlines(at)[:count]))
    return desk.ranking.Feed(some, at + timedelta(hours=hours), "live", "Real headlines", "Note",
                             {"read": 9, "no_effect": 5, "set_aside": 1},
                             {"text": "GDELT", "url": "https://www.gdeltproject.org/"})


def test_a_news_refresh_ranks_the_new_stories_and_leaves_the_portfolio(clock):
    d = make_desk(clock, collect_news=lambda run: live_feed())
    before = d.latest()
    d.set_weight("gold", 0.07)
    edited = d.view()
    d.refresh_news()
    after = d.latest()
    assert before["news"]["source"] == "sample" and after["news"]["source"] == "live"
    assert before["news"]["counts"] is None and before["news"]["credit"] is None
    assert after["portfolio"] == edited
    assert after["news"]["counts"] == {"read": 9, "no_effect": 5, "set_aside": 1, "listed": 3}
    assert after["news"]["credit"]["url"].startswith("https://www.gdeltproject.org")
    shares = next(i for i in after["news"]["items"] if i["id"] == "shares-slide")
    assert (shares["url"], shares["also"]) == ("https://example.com/shares-slide", 1)
    assert not shares["invented"]
    assert all(i["previous_rank"] is None for i in after["news"]["items"])
    # The next edit is compared with the refreshed order again
    d.set_weight("office", 0.0)
    assert all(i["previous_rank"] for i in d.latest()["news"]["items"])


def test_the_dashboard_opens_on_the_last_headlines_read(clock):
    d = make_desk(clock, saved_news=lambda: live_feed(hours=2))
    shown = d.latest()["news"]
    assert shown["source"] == "live" and shown["as_of"] == "2026-12-28T17:00:00+00:00"
    assert news(d)["shares-slide"]["age_hours"] == 3  # one hour old, saved two hours later


def test_a_refused_news_refresh_changes_nothing(clock):
    def refuse(run):
        with run.step("Look for new files", "data"):
            raise desk.EditRefused("GDELT could not be reached")

    d = make_desk(clock, collect_news=refuse)
    before = d.latest()
    after = d.perform(d.refresh_news)
    assert after["run"]["status"] == "refused"
    assert (after["news"], after["portfolio"]) == (before["news"], before["portfolio"])
    with pytest.raises(desk.EditRefused, match="news reader"):
        make_desk(clock).refresh_news()


def test_no_story_with_a_market_effect_is_not_an_error(clock):
    d = make_desk(clock, collect_news=lambda run: live_feed(count=0))
    d.refresh_news()
    assert d.latest()["news"]["items"] == []
    d.set_weight("gold", 0.07)


def test_only_the_first_stories_are_listed_and_counted(clock, monkeypatch):
    monkeypatch.setattr(config, "NEWS_SHOWN", 5)
    d = make_desk(clock)
    d.set_weight("microsoft", 0.0)
    shown = d.latest()["news"]["items"]
    assert [i["rank"] for i in shown] == [1, 2, 3, 4, 5]
    moved = sum(i["previous_rank"] != i["rank"] for i in shown)
    assert f"{moved} headline" in d.runs[-1].summary


def test_saved_headlines_that_cannot_be_used_do_not_stop_the_dashboard(clock):
    def damaged():
        raise desk.Refused("The saved news file news.json is damaged.")

    shown = make_desk(clock, saved_news=damaged).latest()["news"]
    assert shown["source"] == "sample" and shown["items"]
    assert shown["note"].startswith("The saved news file news.json is damaged.")


def test_a_refusal_outside_any_step_still_gives_its_reason(clock):
    d = make_desk(clock)
    run = d.perform(d.refresh_news)["run"]
    assert (run["status"], run["steps"]) == ("refused", [])
    assert "without a news reader" in run["summary"]


def test_the_counts_are_what_is_on_screen(clock, monkeypatch):
    monkeypatch.setattr(config, "NEWS_SHOWN", 2)
    real = desk.ranking.effects

    def effects(book, now, drivers, moved):
        if drivers == sample_news.headlines(datetime(2026, 12, 28, tzinfo=UTC))[0].reading.drivers:
            raise ValueError("no price can take this")
        return real(book, now, drivers, moved)

    monkeypatch.setattr(desk.ranking, "effects", effects)
    d = make_desk(clock, collect_news=lambda run: live_feed(count=4))
    d.refresh_news()
    counts, aside = d.latest()["news"]["counts"], len(d.news.aside)
    assert aside >= 1 and len(d.news.items) + aside == 4
    assert counts["set_aside"] == 1 + aside and counts["listed"] == min(2, 4 - aside)


# --- what a question is answered about (P11, Step D5) --------------------------------------


def test_a_screen_does_not_change_when_the_portfolio_does(d):
    asked = d.screen
    assert asked.version == 1 and asked.change is None
    gold = asked.book.row("gold").value
    d.set_weight("gold", 0.08)
    assert asked.book.row("gold").value == gold and asked.version == 1
    now = d.screen
    assert now.version == 2 and now.book is d.book and now.news is d.news
    assert now.change.action == "Set Gold to 8.00%"
    assert now.change.before is asked.book and now.change.after is now.book
    assert now.change.news_before is asked.news and now.change.news_after is now.news


def test_a_refused_edit_is_not_the_last_change(d):
    d.set_weight("gold", 0.08)
    shown = d.screen
    with pytest.raises(desk.EditRefused):
        d.set_weight("gold", 0.50)
    assert d.screen is shown


def test_new_headlines_replace_the_screen_and_keep_the_last_change(clock):
    d = make_desk(clock, collect_news=lambda run: live_feed())
    d.set_weight("gold", 0.08)
    changed = d.screen
    d.refresh_news()
    assert d.screen.feed is d.feed and d.screen.news is d.news
    assert d.screen.version == changed.version and d.screen.change is changed.change


def test_a_step_can_fail_its_check_without_stopping_the_run():
    run = Run("Ask")
    with run.step("Check every number", "check") as step:
        step.status = "failed"
    assert run.steps[0].status == "failed" and run.status == "running"


# --- dividends, late levels and a page that does not wait (change log 0.35) -------------------

LATER = pd.Timestamp("2026-12-28")


def next_day(late_rate=0.0, dividend=0.0):
    """One more close. SPY falls by a dividend, and the 10-year yield for the 24th arrives."""
    t = make_tables()
    close, adjusted = t.close.copy(), t.adjusted.copy()
    close.loc[LATER] = close.loc[NEXT]
    adjusted.loc[LATER] = adjusted.loc[NEXT]
    close.loc[LATER, "SPY"] -= dividend
    adjusted.loc[adjusted.index < LATER, "SPY"] *= close.loc[LATER, "SPY"] / close.loc[NEXT, "SPY"]
    adjusted.loc[LATER, "SPY"] = close.loc[LATER, "SPY"]
    levels = t.levels.copy()
    levels.loc[(levels["series"] == "DGS10") & (levels["date"] == NEXT), "value"] += late_rate
    return market.Tables("nexthash", close, adjusted, levels, t.splits)


def test_a_dividend_is_not_a_loss(clock):
    d = make_desk(clock, load=lambda: next_day(dividend=1.0))
    row = next(r for r in d.view()["rows"] if r["id"] == "sp500")
    assert row["value"] == pytest.approx(6_060_000)  # as on the day before
    assert row["day_change"] == pytest.approx(0, abs=0.01)


def test_day_changes_add_up_to_the_change_in_the_total(clock):
    """The yield of the 24th was not published that evening. When it arrives, its effect belongs
    to a day; before, it was in the total and in neither day's change."""
    first = make_desk(clock).view()
    second = make_desk(clock, load=lambda: next_day(late_rate=0.001),
                       levels_in_use=lambda day: make_tables().levels).view()
    assert second["compared_with"] == "2026-12-24"
    assert second["total"] < first["total"] - 1_000  # buildings are worth less
    assert second["day_change"] == pytest.approx(second["total"] - first["total"], abs=0.01)
    office = next(r for r in second["rows"] if r["id"] == "office")
    assert office["day_change"] < 0


def test_without_an_earlier_download_both_closes_use_the_same_levels(clock):
    d = make_desk(clock, load=lambda: next_day(late_rate=0.001))
    assert next(r for r in d.view()["rows"] if r["id"] == "office")["day_change"] == 0


def test_a_series_the_earlier_download_lacks_comes_from_the_latest(clock):
    """A holding added since then needs a level that was not downloaded at the time."""
    def without_gold_volatility(day):
        levels = make_tables().levels
        return levels[levels["series"] != "GVZCLS"]
    d = make_desk(clock, load=next_day, levels_in_use=without_gold_volatility)
    assert d.view()["compared_with"] == "2026-12-24"


def test_an_edit_does_not_read_the_earlier_download_again(clock):
    asked = []
    d = make_desk(clock, load=next_day, levels_in_use=asked.append)
    d.set_weight("sp500", 0.05)
    assert [str(day) for day in asked] == ["2026-12-24"]


def test_the_page_can_load_while_the_news_is_read(clock):
    """Reading takes a minute or more. A page opened meanwhile gets the last finished state."""
    reading, finish = threading.Event(), threading.Event()

    def slow(run):
        reading.set()
        assert finish.wait(5)
        return sample_news.feed(datetime(2026, 12, 28, 16, tzinfo=UTC))

    d = make_desk(clock, collect_news=slow)
    before = d.latest()
    work = threading.Thread(target=lambda: d.perform(d.refresh_news))
    work.start()
    assert reading.wait(5)
    seen = []
    page = threading.Thread(target=lambda: seen.append(d.latest()))
    page.start()
    page.join(2)
    waited = page.is_alive()
    finish.set()
    work.join(5)
    page.join(5)
    assert not waited and seen == [before]
    assert d.latest()["run"]["action"] == "Refresh the news"


def test_a_page_never_sees_an_action_half_done(clock, monkeypatch):
    """The new portfolio and the record of the action that made it appear together."""
    d = make_desk(clock)
    seen, show = [], d._show
    monkeypatch.setattr(d, "_show", lambda: (show(), seen.append(d.latest())))
    d.set_weight("gold", 0.08)
    [during], after = seen, d.latest()
    assert during["run"]["action"] == "Open the portfolio" and during["portfolio"]["version"] == 1
    assert after["run"]["action"].startswith("Set Gold") and after["portfolio"]["version"] == 2
