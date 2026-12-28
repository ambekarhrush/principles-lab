"""Step D5 tests: the live portfolio's read-only tools (P11, P16).

The desk is the made-up one of `test_desk.py`: 100m at the start, then the S&P 500 fund rises 1%,
so 6m becomes 6.06m, and the private holdings that follow it rise too. Shocks are round: 2% at
severity 2.
Results are compared with what the page itself is given: `desk.view()` and `ranking.view()`.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from plab import config, desk_tools, holdings, ranking, shocks, tools
from plab.desk_tools import NEWS_TOOLS, OUTSIDE, SIGNED, DeskTools
from plab.ranking import Feed, Headline, Reading
from plab.shocks import Driver
from tests.test_desk import START, Clock, live_feed, make_desk, make_tables, quotes
from tests.test_ranking import make_shocks
from tests.test_retrieval import FakeEmbedder, fake_index

AT = datetime(2026, 12, 28, 15, tzinfo=UTC)
CALLS = {
    "get_holdings": {}, "get_valuation": {"holding": "Gold"}, "get_exposure": {},
    "get_ranked_news": {}, "explain_rank": {"rank": 1},
    "shock_portfolio": {"driver": "gold", "direction": "down", "severity": 2},
    "search_news": {"query": "gold"}, "get_last_change": {},
    "search_docs": {"query": "how are trading costs charged"},
}


@pytest.fixture(autouse=True)
def no_vectors(monkeypatch):
    """Each test starts with nothing remembered."""
    monkeypatch.setattr(desk_tools, "_vectors", type(desk_tools._vectors)())


@pytest.fixture
def d():
    return make_desk(Clock())


def tools_for(d, **kwargs):
    return DeskTools(d.screen, **{"embedder": FakeEmbedder()} | kwargs)


def ask(d, name, **args):
    result = tools_for(d).call(name, args)
    assert "error" not in result, result
    return result["data"]


def error(d, name, **args):
    result = tools_for(d).call(name, args)
    assert "data" not in result
    return result["error"]


def close(x):
    """Results keep six significant digits."""
    return pytest.approx(x, rel=1e-5, abs=1e-9)


def total(rows, field):
    return sum(r[field] for r in rows)


def news_item(d, name):
    return next(i for i in d.latest()["news"]["items"] if i["id"] == name)


def many(count, **reading):
    """Made-up gold stories, one an hour, the newest first."""
    fields = {"drivers": (Driver("gold", 1),), "severity": 2, "quote": "Gold rises",
              "reason": "Because.", "read_by": "Written by hand"} | reading
    return tuple(Headline(f"h{n}", f"Gold rises story {n}", "Source", AT - timedelta(hours=n),
                          Reading(**fields)) for n in range(count))


def desk_with(*headlines, no_effect=(), **kwargs):
    counts = {"read": len(headlines) + len(no_effect), "no_effect": len(no_effect),
              "set_aside": 0}
    feed = Feed(tuple(headlines), AT, "live", "Real", "Note", counts, None, tuple(no_effect))
    return make_desk(Clock(), saved_news=lambda: feed, **kwargs)


# --- all nine ------------------------------------------------------------------------------


@pytest.fixture
def full(d, tmp_path):
    """Every tool has something to say: a change was made, and the documents are indexed."""
    d.set_weight("gold", 0.08)
    return DeskTools(d.screen, docs=(fake_index(tmp_path), FakeEmbedder()))


def test_the_nine_tools_and_their_schemas(full):
    assert set(full.names()) == set(CALLS) and len(CALLS) == 9
    for schema in full.schemas():
        f = schema["function"]
        assert schema["type"] == "function" and f["name"] in CALLS and f["description"]
        assert f["parameters"] == full.parameters(f["name"])
    json.dumps(full.schemas())
    assert set(full.names()) > NEWS_TOOLS


@pytest.mark.parametrize("name", list(CALLS))
def test_every_result_says_what_it_is_about(full, name):
    out = full.call(name, CALLS[name])
    assert (out["tool"], out["inputs"]) == (name, CALLS[name])
    assert (out["as_of"], out["snapshot_hash"]) == ("2026-12-24", "testhash")
    assert out["portfolio_version"] == 2 and out["source"]
    assert out["data"]["period"] and out["data"]["adds_up"] and out["data"]["note"]
    json.dumps(out, allow_nan=False)


def fields(data):
    """Every (field, value) pair in a result, however deep."""
    if isinstance(data, dict):
        for k, v in data.items():
            yield k, v
            yield from fields(v)
    elif isinstance(data, list):
        for v in data:
            yield from fields(v)


def test_headline_words_appear_only_in_the_outside_fields(full):
    feed = full.screen.feed
    outside = [x for h in feed.headlines
               for x in (h.headline, h.reading.quote, h.reading.reason, h.source)]
    calls = [*CALLS.items(), *(("explain_rank", {"rank": n + 1}) for n in range(16))]
    for name, args in calls:
        if name == "search_docs":
            continue
        for field, text in fields(full.call(name, args)["data"]):
            if isinstance(text, str) and field not in OUTSIDE:
                assert not any(x in text for x in outside), (name, field)


def test_notes_carry_no_number_that_could_be_cited(full):
    for name in CALLS:
        data = full.call(name, CALLS[name])["data"]
        assert not re.search(r"\d", data["adds_up"] + data["note"]), name


def test_every_negative_field_is_signed_or_known_not_to_be_a_change(full):
    # An exposure, a contract's value or terms, and a t can be below zero without being changes.
    allowed = SIGNED | {"exposure", "exposure_share", "value", "t"}
    for name in CALLS:
        for field, x in fields(full.call(name, CALLS[name])["data"]):
            assert not isinstance(x, float) or x >= 0 or field in allowed, (name, field)


def test_the_tools_change_nothing_and_agree_when_run_at_once(d, full):
    screen, before = d.screen, d.latest()
    first = {name: full.call(name, args) for name, args in CALLS.items()}
    with ThreadPoolExecutor(8) as pool:
        again = list(pool.map(lambda c: (c[0], full.call(*c)), list(CALLS.items()) * 5))
    assert all(result == first[name] for name, result in again)
    assert d.screen is screen and d.latest() == before


def test_an_edit_made_meanwhile_does_not_reach_the_tools(d):
    t = tools_for(d)
    before = t.call("get_holdings", {})
    d.set_weight("gold", 0.08)
    assert t.call("get_holdings", {}) == before
    assert tools_for(d).call("get_holdings", {})["portfolio_version"] == 2


def test_wrong_arguments_and_tools_are_errors(d):
    assert "there is no tool" in error(d, "place_trade")
    assert "missing" in error(d, "get_valuation")
    assert "takes: no arguments" in error(d, "get_exposure", holding="Gold")
    assert "must be one of" in error(d, "get_holdings", asset_class="Tulips")


def test_no_result_is_too_long_to_read(full):
    calls = [*CALLS.items(), ("get_ranked_news", {"limit": config.NEWS_SHOWN}),
             *(("get_valuation", {"holding": r.id}) for r in full.screen.book.rows)]
    for name, args in calls:
        assert len(json.dumps(full.call(name, args))) < 9_300, name


# --- holdings ------------------------------------------------------------------------------


def test_holdings_match_the_page(d):
    view, data = d.view(), ask(d, "get_holdings")
    shown = {r["name"]: r for r in view["rows"]}
    assert data["portfolio"]["value"] == close(view["total"])
    assert data["holdings"][0]["day_change"] == close(60_000)  # the S&P 500: 6m x 1%
    assert data["portfolio"]["day_change"] == close(view["day_change"])
    assert data["portfolio"]["day_return"] == close(view["day_return"])
    assert len(data["holdings"]) == 36
    for r in data["holdings"]:
        for field in ("asset_class", "terms"):
            assert r[field] == shown[r["name"]][field]
        for field in ("value", "weight", "day_change", "day_return"):
            assert r[field] == close(shown[r["name"]][field])
    values = [r["value"] for r in data["holdings"]]
    assert values == sorted(values, reverse=True) and data["holdings"][0]["name"] == "S&P 500"
    assert {c["name"]: c["value"] for c in data["by_class"]} == {
        c["asset_class"]: close(c["value"]) for c in view["classes"]}


@pytest.mark.parametrize("group", ["by_class", "by_terms", "by_method", "by_confidence"])
def test_groups_of_holdings_sum_to_the_portfolio(d, group):
    data = ask(d, "get_holdings")
    assert total(data[group], "holdings") == 36
    for field in ("value", "weight", "day_change"):
        assert total(data[group], field) == close(data["portfolio"][field])


def test_one_asset_class(d):
    data = ask(d, "get_holdings", asset_class="Real estate")
    assert {r["name"] for r in data["holdings"]} == {
        "New York office", "Texas warehouses", "Florida apartments", "Listed property fund"}
    (line,) = data["by_class"]
    assert line["value"] == close(14_000_000)  # three buildings of 4m and a fund of 2m
    assert data["portfolio"]["holdings"] == 36
    methods = {m["name"]: m["holdings"] for m in data["by_method"]}
    assert methods == {"Property income ÷ required yield": 3, "Market price": 1}
    assert {r["method"] for r in data["holdings"]} == set(methods)


def test_an_empty_asset_class_is_an_error(d):
    d.set_weight("bitcoin", 0.0)
    d.set_weight("ether", 0.0)
    assert error(d, "get_holdings", asset_class="Crypto") == "nothing is held in Crypto"


def test_without_an_earlier_close_there_is_no_day_change():
    def first_day():
        t = make_tables()
        return replace(t, close=t.close.loc[:START], adjusted=t.adjusted.loc[:START],
                       levels=t.levels[t.levels.date <= START])

    data = ask(make_desk(Clock(), load=first_day), "get_holdings")
    assert data["portfolio"]["day_change"] is None and data["holdings"][0]["day_return"] is None
    assert data["period"] == {"date": "2026-12-23", "day_change_since": None}


# --- valuation and exposure ----------------------------------------------------------------


def test_a_valuation_shows_its_working(d):
    data = ask(d, "get_valuation", holding="New York office")
    row = next(r for r in d.view()["rows"] if r["id"] == "office")
    assert data["unit_value"] == close(4_000_000)  # 260,000 / 6.5%
    assert (data["confidence"], data["terms"]) == ("medium", "invented")
    assert data["steps"] == row["steps"]
    assert [i["label"] for i in data["inputs"]] == [i["label"] for i in row["inputs"]]
    assert {i["kind"] for i in data["inputs"]} == {"real", "assumed"}
    assert data["value"] == close(data["units"] * data["unit_value"])


@pytest.mark.parametrize("text", ["treasury_mid", "Treasuries 7–10 year", " TREASURIES 7-10  Year"])
def test_a_holding_is_found_by_id_or_name(d, text):
    assert ask(d, "get_valuation", holding=text)["name"] == "Treasuries 7–10 year"


def test_an_unknown_holding_lists_the_closest_or_all(d):
    assert "New York office" in error(d, "get_valuation", holding="new york ofice")
    everything = error(d, "get_valuation", holding="zzzz")
    assert all(r.name in everything for r in d.screen.book.rows)
    assert "Nvidia is not held" in error(d, "get_valuation", holding="nvidia")


def test_exposure_matches_the_page_and_adds_up(d):
    data, rows = ask(d, "get_exposure"), d.view()["rows"]
    shown = {r["name"]: r for r in rows if r["asset_class"] == "Derivatives"}
    assert {x["name"] for x in data["derivatives"]} == set(shown)
    for x in data["derivatives"]:
        assert x["exposure"] == close(shown[x["name"]]["exposure"])
        assert x["exposure_to"] == shown[x["name"]]["exposure_to"]
    assert next(x for x in data["derivatives"] if x["name"] == "S&P 500 put")["exposure"] < 0
    line = next(c for c in data["by_class"] if c["name"] == "Derivatives")
    for field in ("value", "exposure"):
        assert total(data["derivatives"], field) == close(line[field])
        assert total(data["by_class"], field) == close(data["overall"][field])
        assert data["overall"][field] == close(sum(r[field] for r in rows))


# --- ranked news ---------------------------------------------------------------------------


def test_ranked_news_matches_the_page(d):
    data = ask(d, "get_ranked_news", limit=30)
    items = d.latest()["news"]["items"]
    assert [h["headline"] for h in data["headlines"]] == [i["headline"] for i in items]
    for h, i in zip(data["headlines"][:10], items, strict=False):
        assert (h["rank"], h["source_name"]) == (i["rank"], i["source"])
        assert h["read_as"] == [x["text"] for x in i["drivers"]]
        for field, shown in (("net_change", "net"), ("net_share", "net_share"),
                             ("gains", "gains"), ("losses", "losses"), ("score", "score"),
                             ("age_hours", "age_hours")):
            assert h[field] == close(i[shown])
        top = i["effects"][0]
        assert h["most_affected"] == {"name": top["name"], "change": close(top["change"])}
    assert set(data["headlines"][-1]) == {"rank", "headline", "net_change", "net_share"}
    assert "invented" in data["note"]


def test_the_default_list_is_short_and_says_how_many_there_are(d):
    data = ask(d, "get_ranked_news")
    assert data["returned"] == len(data["headlines"]) == 10 and data["matching"] == 16
    counts = data["counts"]
    assert (counts["read"], counts["ranked"], counts["on_screen"]) == (16, 16, 16)
    nets = [i["net"] for i in d.latest()["news"]["items"]]
    assert counts["on_screen_gain"] == sum(n > 0 for n in nets)
    assert counts["on_screen_loss"] == sum(n < 0 for n in nets)


def test_a_headline_with_no_effect_has_no_most_affected_holding():
    d = desk_with(*many(1, drivers=(Driver("company", 1, "Acme 9"),)))
    (h,) = ask(d, "get_ranked_news")["headlines"]
    assert h["most_affected"] is None and h["net_change"] == 0


def test_news_for_one_holding_starts_with_the_largest_effect_on_it(d):
    data = ask(d, "get_ranked_news", holding="gold")
    expected = sorted((abs(e["change"]), i["headline"]) for i in d.latest()["news"]["items"]
                      for e in i["effects"] if e["id"] == "gold")[::-1]
    assert [h["headline"] for h in data["headlines"]] == [x[1] for x in expected]
    first = data["headlines"][0]["on_holding"]
    # Gold is 6m, and this is a severity 2 story: 2%.
    assert (first["name"], first["change"], first["holding_return"]) == (
        "Gold", close(120_000), close(0.02))


@pytest.mark.parametrize("limit", [0, 31, 2.5])
def test_a_limit_that_makes_no_sense_is_refused(d, limit):
    assert "whole number from 1 to 30" in error(d, "get_ranked_news", limit=limit)


def test_live_counts_are_the_ones_on_the_page():
    d = make_desk(Clock(), saved_news=live_feed)
    counts, shown = ask(d, "get_ranked_news")["counts"], d.latest()["news"]["counts"]
    assert (counts["read"], counts["no_effect"], counts["set_aside"], counts["on_screen"]) == (
        shown["read"], shown["no_effect"], shown["set_aside"], shown["listed"])
    assert "invented" not in ask(d, "get_ranked_news")["note"]


def test_an_unknown_company_is_named_only_in_an_outside_field():
    d = desk_with(*many(1, drivers=(Driver("company", -1, "Acme 9"),)))
    (h,) = ask(d, "get_ranked_news")["headlines"]
    assert h["company"] == "Acme 9" and "company" in OUTSIDE
    assert h["read_as"] == ["A company this portfolio has not modelled: shares fall"]


# --- one headline --------------------------------------------------------------------------


def check_impact(data, changes, portfolio):
    """The listed effects plus the rest are the net, and match the engine's own effects."""
    net = sum(changes.values())
    names = {holdings.HOLDINGS[h][1]: x for h, x in changes.items()}
    assert len(data["effects"]) == min(len(changes), config.LIVE_TOOL_EFFECTS)
    for e in data["effects"]:
        assert e["change"] == close(names[e["name"]])
        assert e["change_share"] == close(names[e["name"]] / portfolio)
    assert data["holdings_affected"] == len(changes)
    assert data["holdings_gaining"] == sum(x > 0 for x in changes.values())
    assert data["holdings_losing"] == sum(x < 0 for x in changes.values())
    for field, end in (("largest_gain", max), ("largest_loss", min)):
        x = end(changes.values(), default=0)
        if (x > 0) if end is max else (x < 0):
            assert data[field] == {"name": holdings.HOLDINGS[end(changes, key=changes.get)][1],
                                   "change": close(x)}
        else:
            assert data[field] is None
    assert total(data["by_class"], "holdings") == len(changes)
    assert data["rest"]["holdings"] == len(changes) - len(data["effects"])
    gap = pytest.approx(net, abs=5)  # each figure is rounded to six digits
    assert data["net_change"] == gap
    assert total(data["effects"], "change") + data["rest"]["change"] == gap
    assert total(data["by_class"], "change") == gap
    assert data["gains"] + data["losses"] == gap


def test_every_rank_is_explained_from_the_ranking(d):
    for item in d.screen.news.items:
        data = ask(d, "explain_rank", rank=item.rank)
        shown = news_item(d, item.headline.id)
        assert data["headline"] == item.headline.headline
        assert data["quote"] == item.headline.reading.quote
        assert data["score"] == close(abs(data["net_share"]) * data["freshness"])
        assert [(m["name"], m["move"]) for m in data["moves"]] == [
            (m["name"], close(m["size"])) for m in shown["moves"]]
        check_impact(data, item.effects, d.screen.book.total)


def test_more_effects_than_are_listed_are_summed(d, monkeypatch):
    monkeypatch.setattr(config, "LIVE_TOOL_EFFECTS", 2)
    item = max(d.screen.news.items, key=lambda i: len(i.effects))
    data = ask(d, "explain_rank", rank=item.rank)
    assert len(data["effects"]) == 2 and data["rest"]["holdings"] > 0
    check_impact(data, item.effects, d.screen.book.total)


def test_a_headline_below_the_list_on_screen_can_be_explained():
    d = desk_with(*many(32))
    data = ask(d, "explain_rank", rank=32)
    assert (data["rank"], data["ranked"]) == (32, 32) and data["age_hours"] == 31
    assert "1 to 32" in error(d, "explain_rank", rank=33)


def test_with_no_headlines_there_is_nothing_to_explain():
    d = desk_with()
    assert "no headline is ranked" in error(d, "explain_rank", rank=1)
    assert "no headline has been read" in error(d, "search_news", query="gold")
    assert ask(d, "get_ranked_news")["headlines"] == []


def test_what_the_last_change_did_to_a_headline(d):
    first = d.screen.news.items[0]
    assert "no earlier order" in ask(d, "explain_rank", rank=1)["last_change"]["why_place"]
    before = news_item(d, "gold-demand")
    d.set_weight("gold", 0.0)
    after = news_item(d, "gold-demand")
    data = ask(d, "explain_rank", rank=after["rank"])["last_change"]
    assert (data["rank_before"], data["rank_after"]) == (before["rank"], after["rank"])
    assert data["places_moved"] == after["rank"] - before["rank"] and data["direction"] == "down"
    assert data["net_difference"] == close(after["net"] - before["net"])
    assert data["why_place"] == after["because"]["text"]
    assert data["main_cause"] == {"name": "Gold", "effect_before": close(120_000),
                                  "effect_after": 0, "effect_difference": close(-120_000)}
    same = ask(d, "explain_rank", rank=1)
    assert same["headline"] == first.headline.headline
    assert same["last_change"]["direction"] == "same place"


# --- a shock -------------------------------------------------------------------------------


def test_a_fall_in_gold_by_hand(d):
    data = ask(d, "shock_portfolio", driver="gold", direction="down", severity=2)
    gold = next(e for e in data["effects"] if e["name"] == "Gold")
    assert gold["change"] == close(-120_000)  # 6m x 2%
    assert gold["holding_return"] == close(-0.02)
    assert data["moves"] == [{"name": "Gold", "move": -0.02, "unit": "percent", "kind": "direct"}]
    assert (data["name"], data["severity_text"]) == ("Gold falls", "a 1-in-10 day")
    assert data["total_after"] == close(d.screen.book.total + data["net_change"])


@pytest.mark.parametrize("driver", list(config.LIVE_DRIVERS))
@pytest.mark.parametrize("direction", ["up", "down"])
def test_a_shock_is_what_the_ranking_would_work_out(d, driver, direction):
    # Severity 1, because the made-up size at 3 would take the credit spread below zero.
    data = ask(d, "shock_portfolio", driver=driver, direction=direction, severity=1)
    drivers, s = (Driver(driver, 1 if direction == "up" else -1),), d.screen
    moved = shocks.moves(s.shocks, drivers, 1)
    check_impact(data, ranking.effects(s.book, s.market, drivers, moved), s.book.total)


@pytest.mark.parametrize("company", ["Microsoft", "msft"])
def test_a_company_shock_moves_that_company(d, company):
    data = ask(d, "shock_portfolio", driver="company", direction="up", severity=1,
               company=company)
    assert [(e["name"], e["change"]) for e in data["effects"]] == [("Microsoft", close(20_000))]


def test_a_company_not_held_has_no_effect(d):
    data = ask(d, "shock_portfolio", driver="company", direction="up", severity=1,
               company="Nvidia")
    assert data["net_change"] == 0 and data["effects"] == []


@pytest.mark.parametrize(("args", "reason"), [
    ({"driver": "company"}, "give a company"),
    ({"driver": "gold", "company": "Microsoft"}, "give a company"),
    ({"driver": "company", "company": "Acme"}, "Microsoft, JPMorgan, Nvidia"),
    ({"driver": "tulips"}, "must be one of"),
    ({"driver": "gold", "severity": 4}, "from 1 to 3"),
    ({"driver": "gold", "direction": "sideways"}, "must be one of"),
])
def test_shocks_that_make_no_sense_are_refused(d, args, reason):
    assert reason in error(d, "shock_portfolio", **{"direction": "up", "severity": 2} | args)


def test_a_shock_that_cannot_be_measured_or_priced_is_an_error():
    base = make_shocks()
    extreme = replace(base, sizes=base.sizes | {"gold": (0.1, 0.5, 1.5)},
                      days=base.days | {"crypto": 0})
    d = make_desk(Clock(), measure=lambda t: replace(extreme, snapshot=t.snapshot))
    args = {"direction": "down", "severity": 3}
    assert "cannot be priced" in error(d, "shock_portfolio", driver="gold", **args)
    assert "no price history" in error(d, "shock_portfolio", driver="crypto", **args)


# --- search --------------------------------------------------------------------------------


def quiet(n, text):
    return Headline(f"q{n}", text, "Source", AT - timedelta(hours=n),
                    Reading((), 0, text.split()[0], "Nothing.", "Written by hand"))


def test_search_covers_headlines_with_no_market_effect():
    d = desk_with(*many(2), no_effect=(quiet(3, "Museum opens a new wing"),))
    data = ask(d, "search_news", query="museum")
    first = data["headlines"][0]
    assert first["headline"] == "Museum opens a new wing"
    assert (first["rank"], first["place"], first["net_change"]) == (
        None, "read, but no market effect", None)
    assert first["age_hours"] == 3 and first["shares_a_word"]
    assert (data["keyword_match"], data["headlines_with_a_shared_word"]) == (True, 1)
    assert data["searched"] == 3
    gold = ask(d, "search_news", query="gold rises")["headlines"][0]
    assert gold["rank"] == 1 and gold["net_change"] == close(d.screen.news.items[0].net)


def test_search_says_when_nothing_shares_a_word(d):
    data = ask(d, "search_news", query="zebra")
    assert not data["keyword_match"] and "No headline shares a word" in data["note"]
    assert len(data["headlines"]) == config.LIVE_SEARCH_TOP_K
    assert not any(h["shares_a_word"] for h in data["headlines"])


def test_search_says_where_a_headline_stands():
    base = make_shocks()
    extreme = replace(base, sizes=base.sizes | {"crypto": (0.1, 0.5, 1.5)})
    crash = replace(many(1, drivers=(Driver("crypto", -1),), severity=3, quote="Bitcoin")[0],
                    id="crash", headline="Bitcoin vanishes")
    d = desk_with(*many(31), crash, measure=lambda t: replace(extreme, snapshot=t.snapshot))
    assert "set aside" in ask(d, "search_news", query="bitcoin vanishes")["headlines"][0]["place"]
    last = ask(d, "search_news", query="story 30")["headlines"][0]
    assert (last["rank"], last["place"]) == (31, "ranked below the list on screen")


@pytest.mark.parametrize(("query", "reason"), [("  ", "empty"), ("x" * 301, "longer than 300")])
def test_a_query_that_cannot_be_searched_is_refused(d, query, reason):
    assert reason in error(d, "search_news", query=query)


class Counting(FakeEmbedder):
    def __init__(self):
        self.asked = []

    def passages(self, texts):
        self.asked.append(list(texts))
        return super().passages(texts)


def test_titles_are_read_once_and_only_new_ones_after_that():
    e = Counting()
    first = desk_tools.title_vectors(["a one", "b two", "a one"], e)
    assert first.shape == (3, 64) and (first[0] == first[2]).all()
    desk_tools.title_vectors(["b two", "c three"], e)
    assert e.asked == [["a one", "b two"], ["c three"]]


def test_the_titles_kept_are_limited(monkeypatch):
    monkeypatch.setattr(desk_tools, "VECTORS_KEPT", 2)
    e = Counting()
    assert len(desk_tools.title_vectors(["a", "b", "c"], e)) == 3  # all are used
    assert [title for _, title in desk_tools._vectors] == ["b", "c"]  # the oldest is dropped


# --- the last change -----------------------------------------------------------------------


def test_nothing_changed_yet_is_an_error(d):
    assert "nothing has been changed" in error(d, "get_last_change")


def test_the_last_edit(d):
    old = d.latest()
    d.set_weight("gold", 0.08)
    new, data = d.latest(), ask(d, "get_last_change")
    assert data["action"] == "Set Gold to 8.00%" and data["value_change"] == 0
    rows = {r["name"]: r for r in data["holdings"]}
    assert set(rows) == {"Gold", "T-bills"} and data["rest"]["holdings"] == 0
    was = next(r for r in old["portfolio"]["rows"] if r["id"] == "gold")
    assert rows["Gold"]["value_before"] == close(was["value"])
    assert rows["Gold"]["weight_after"] == close(0.08)
    assert rows["Gold"]["value_change"] == close(-rows["T-bills"]["value_change"])
    moved = [i for i in new["news"]["items"] if i["previous_rank"] != i["rank"]]
    assert data["headlines_moved"] == len(moved) == d.screen.news.moved()
    assert [(h["headline"], h["rank_before"], h["rank_after"]) for h in data["headlines"]] == [
        (i["headline"], i["previous_rank"], i["rank"]) for i in moved][:10]


def test_a_removed_holding_goes_to_zero_and_an_added_one_comes_from_it(d):
    d.set_weight("office", 0.0)
    row = next(r for r in ask(d, "get_last_change")["holdings"] if r["name"] == "New York office")
    assert (row["value_before"], row["value_after"]) == (close(4_000_000), 0)
    d.set_weight("nvda", 0.01)
    row = next(r for r in ask(d, "get_last_change")["holdings"] if r["name"] == "Nvidia")
    assert row["value_before"] == 0 and row["weight_change"] == close(0.01)


def test_a_price_refresh_changes_many_holdings_and_the_rest_are_summed():
    last = {t: 102.0 for t in ("SPY", "EFA", "EEM", "INDA", "MCHI", "MSFT", "JPM", "XLE", "IEF",
                               "TLT", "TIP", "LQD", "EMB", "GLD")}
    d = make_desk(Clock(), quotes(last=last))
    before = d.view()["total"]
    d.refresh()
    data, after = ask(d, "get_last_change"), d.view()["total"]
    assert len(data["holdings"]) == 10
    assert data["rest"]["holdings"] == data["holdings_changed"] - 10 > 0
    assert data["value_change"] == close(after - before)
    gap = pytest.approx(after - before, abs=20)
    assert total(data["holdings"], "value_change") + data["rest"]["value_change"] == gap
    assert total(data["by_class"], "value_change") == gap


def test_a_news_refresh_after_the_change_is_mentioned():
    d = make_desk(Clock(), collect_news=lambda run: live_feed())
    d.set_weight("gold", 0.08)
    d.refresh_news()
    assert "refreshed after this change" in ask(d, "get_last_change")["note"]
    assert "no earlier order" in ask(d, "explain_rank", rank=1)["last_change"]["why_place"]


# --- documents -----------------------------------------------------------------------------


def test_search_docs_is_the_analysts_own_tool(full):
    query = CALLS["search_docs"]["query"]
    expected = tools.search_docs(full, query, full._docs, FakeEmbedder())
    assert full.call("search_docs", {"query": query})["data"] == tools.clean(expected)


def test_a_missing_document_index_is_an_error(d, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAG_INDEX_DIR", str(tmp_path / "none"))
    assert "document search unavailable" in error(d, "search_docs", query="shocks")


def test_the_last_change_says_which_holdings_have_invented_terms():
    d = make_desk(Clock())
    d.set_weight("sp500_put", 0.0)  # removed, so its terms come from the portfolio before
    rows = {r["name"]: r["terms"] for r in
            desk_tools.DeskTools(d.screen).call("get_last_change", {})["data"]["holdings"]}
    assert rows == {"S&P 500 put": "invented", "T-bills": "real"}


def test_dollars_match_the_screen_to_the_cent():
    d = make_desk(Clock())
    data = desk_tools.DeskTools(d.screen).call("get_holdings", {})["data"]
    assert data["portfolio"]["value"] == round(d.view()["total"], 2)
    assert sum(c["value"] for c in data["by_class"]) == pytest.approx(d.view()["total"], abs=0.1)


@pytest.mark.parametrize("name, args", [("your loss is 80%", {}), ("get_holdings", {"$99m": 1}),
                                        ("get_exposure", {"80%": 1})])
def test_an_error_never_repeats_what_the_model_wrote(name, args):
    error = desk_tools.DeskTools(make_desk(Clock()).screen).call(name, args)["error"]
    assert "80%" not in error and "$99m" not in error


def test_a_trade_is_not_called_a_gain():
    d = make_desk(Clock(), quotes(last={"SPY": 102.0}))
    d.set_weight("sp500_put", 0.015)
    note = desk_tools.DeskTools(d.screen).call("get_last_change", {})["data"]["note"]
    assert "a trade, not a gain" in note
    d.refresh()
    note = desk_tools.DeskTools(d.screen).call("get_last_change", {})["data"]["note"]
    assert "Prices moved" in note


def test_a_story_set_aside_by_the_ranking_is_counted():
    screen = make_desk(Clock()).screen
    aside = replace(screen, news=replace(screen.news, aside=("x",)))
    before, after = (desk_tools.DeskTools(s).call("get_ranked_news", {})["data"]["counts"]
                     for s in (screen, aside))
    assert after["set_aside"] == before["set_aside"] + 1


# --- what the first run of the evaluation showed (Step D6) ------------------------------------


def test_a_group_says_whether_its_prices_are_real(d):
    """The real estate class holds a listed fund beside the invented buildings."""
    terms = {g["name"]: g["terms"] for g in ask(d, "get_holdings")["by_class"]}
    assert (terms["Real estate"], terms["Public equity"]) == ("part invented", "real")
    shock = ask(d, "shock_portfolio", driver="property", direction="down", severity=1)
    assert {g["name"]: g["terms"] for g in shock["by_class"]}["Real estate"] == terms["Real estate"]
    exposure = ask(d, "get_exposure")
    assert {x["terms"] for x in exposure["derivatives"]} == {"invented"}
    assert {g["name"]: g["terms"] for g in exposure["by_class"]} == terms


def test_why_a_headline_moved_place_is_not_why_its_effect_changed(d):
    """Pushed along by the others, while the edit also changed its own effect."""
    d.set_weight("toll_road", 0.0)
    old = {i.headline.id: i for i in d.screen.change.news_before.items}
    pushed = [i for i in d.screen.news.items if i.because and i.because.id is None]
    changed = [i for i in pushed if abs(i.net - old[i.headline.id].net) > 1]
    assert changed
    for item in pushed:
        data = ask(d, "explain_rank", rank=item.rank)["last_change"]
        assert "other headlines" in data["why_place"] and "same edit" in data["why_place"]
        assert ("main_cause" in data) == (item.net != old[item.headline.id].net)
    cause = ask(d, "explain_rank", rank=changed[0].rank)["last_change"]["main_cause"]
    assert cause["effect_difference"] == close(cause["effect_after"] - cause["effect_before"])


def test_headlines_that_raise_and_lower_a_holding_are_counted():
    """All that match are counted, also those beyond the limit."""
    d = desk_with(*many(2, drivers=(Driver("gold", 1),)),
                  *(replace(h, id=f"down{n}") for n, h in
                    enumerate(many(3, drivers=(Driver("gold", -1),)))))
    both = 0
    for row in d.screen.book.rows:
        data = ask(d, "get_ranked_news", holding=row.id, limit=1)
        moves = [h["on_holding"]["change"] for h in
                 ask(d, "get_ranked_news", holding=row.id, limit=30)["headlines"]]
        ups, downs = sum(x > 0 for x in moves), sum(x < 0 for x in moves)
        assert (data["matching_raise_it"], data["matching_lower_it"]) == (ups, downs), row.name
        both += bool(ups and downs)
    assert both and "matching_raise_it" not in ask(d, "get_ranked_news")


def test_a_rank_past_the_end_says_that_nothing_is_ranked_there(d):
    assert "no headline is ranked after that" in error(d, "explain_rank", rank=29)


def test_a_reset_is_not_called_a_trade_paid_from_cash():
    """Reset puts the units back without paying for them, so the total can change."""
    d = make_desk(Clock(), quotes(last={"GLD": 103.0}))
    d.set_weight("gold", 0.02)
    d.refresh()
    d.reset()
    data = ask(d, "get_last_change")
    assert abs(data["value_change"]) > 1_000
    assert "paid from or into cash" not in data["note"]
    assert "starting units" in data["note"] and "not a gain or a loss" in data["note"]


@pytest.mark.parametrize("name, args", [("search_news", {"query": "gold"}),
                                        ("search_docs", {"query": "shocks"})])
def test_an_embedder_that_cannot_load_is_a_tool_error(d, name, args):
    class Broken(FakeEmbedder):
        def load(self):
            raise OSError("no network")

    result = tools_for(d, embedder=Broken()).call(name, args)
    assert "unavailable" in result["error"] and "OSError" in result["error"]


def test_a_rank_below_one_is_not_said_to_be_past_the_end(d):
    assert "after that" not in error(d, "explain_rank", rank=0)


def test_the_terms_of_a_class_are_those_of_the_holdings_the_result_is_about(d):
    """Rates move the listed property fund; a class result must not speak for holdings it left
    out."""
    seen = set()
    for item in d.screen.news.items:
        for g in ask(d, "explain_rank", rank=item.rank)["by_class"]:
            rows = [d.screen.book.row(h) for h in item.effects
                    if holdings.HOLDINGS[h][2] == g["name"]]
            assert g["terms"] == desk_tools._all_terms(rows)
            whole = [r for r in d.screen.book.rows if r.asset_class == g["name"]]
            seen.add(g["terms"] == desk_tools._all_terms(whole))
    assert seen  # the comparison above ran


def test_the_note_on_a_change_tells_the_two_whys_apart(d):
    d.set_weight("gold", 0.08)
    note = ask(d, "get_last_change")["note"]
    assert "why_place" in note and "main_cause" in note
