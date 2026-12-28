"""Step D3 tests: from a headline's record to its place in the ranking (P14, P16).

The shocks here are made up and round, so every effect can be worked out by hand. The portfolio is
the real one at its start: S&P 500 6m, gold 6m, long Treasuries 4m, three buildings of 4m each.
"""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from plab import config, holdings, ranking, sample_news
from plab.ranking import Headline, Reading
from plab.shocks import Driver, Link, Shocks
from tests.test_valuation import start_market

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
NO_LINKS = {key: {} for key in [*config.LIVE_DRIVERS, *config.LIVE_COMPANIES]}
SIZES = {key: (0.01, 0.02, 0.04) for key in NO_LINKS} | {"rates": (0.0003, 0.0009, 0.0016)}


def make_shocks(**links) -> Shocks:
    return Shocks("test", SIZES, dict.fromkeys(SIZES, 2500), NO_LINKS | links)


def headline(name, *drivers, severity=2, age=0.0):
    reading = Reading(tuple(drivers), severity, "words", "Because.", "Written by hand")
    return Headline(name, f"Test words {name}", "Test source", NOW - timedelta(hours=age), reading)


GOLD_UP, GOLD_DOWN = Driver("gold", 1), Driver("gold", -1)
SHARES_DOWN, RATES_UP = Driver("equities", -1), Driver("rates", 1)


@pytest.fixture(scope="module")
def units():
    return holdings.starting_units(start_market())


def rank(units, *headlines, shocks=None, previous=None):
    now = start_market()
    book = holdings.value_book(units, now)
    return ranking.rank(headlines, book, now, shocks or make_shocks(), NOW, previous)


# --- effect ----------------------------------------------------------------------------------


def test_gold_news_moves_gold_and_the_gold_call_only(units):
    (item,) = rank(units, headline("a", GOLD_DOWN)).items
    assert item.effects["gold"] == pytest.approx(-120_000)  # 6m x 2%
    assert item.effects["gold_call"] < 0
    assert set(item.effects) == {"gold", "gold_call"}
    assert item.net == pytest.approx(sum(item.effects.values()))


def test_the_put_offsets_a_fall_in_shares_and_both_sides_are_shown(units):
    (item,) = rank(units, headline("a", SHARES_DOWN, severity=3)).items
    assert item.effects["sp500"] == pytest.approx(-240_000)  # 6m x 4%
    assert item.effects["sp500_put"] > 0
    assert item.gains == pytest.approx(item.effects["sp500_put"])
    assert item.net == pytest.approx(item.gains + item.losses)


def test_a_rates_shock_reprices_a_building_at_half_the_move(units):
    # 6.5% + half of 0.16 = 6.58%; 260,000 / 6.58% = 3,951,368; a loss of 48,632 (INPUTS.md)
    (item,) = rank(units, headline("a", RATES_UP, severity=3)).items
    assert item.effects["office"] == pytest.approx(-48_632, abs=1)


def test_a_property_headline_moves_buildings_by_half_and_not_through_rates(units):
    # Property shares fall 4% and a (made-up) link pushes the 10-year up: buildings take only 2%
    links = {"DGS10": Link(-0.05, -9.0, 156, True)}
    (item,) = rank(units, headline("a", Driver("property", -1), severity=3),
                   shocks=make_shocks(property=links)).items
    assert item.effects["listed_property"] == pytest.approx(-80_000)  # 2m x 4%
    assert item.effects["office"] == pytest.approx(-80_000)  # 4m x 2%
    assert item.effects["solar"] < 0  # a project still follows the 10-year


def test_severity_zero_and_an_unknown_company_have_no_effect(units):
    items = rank(units, headline("a", GOLD_UP, severity=0),
                 headline("b", Driver("company", 1, "TSLA"))).items
    assert [(i.net, i.score, i.effects) for i in items] == [(0, 0, {})] * 2


def test_a_company_moves_its_own_holding(units):
    (item,) = rank(units, headline("a", Driver("company", -1, "MSFT"))).items
    assert item.effects == {"microsoft": pytest.approx(-40_000)}  # 2m x 2%


def test_company_news_does_not_spread_even_if_a_link_is_given(units):
    links = {"XLK": Link(0.4, 15.0, 156, True), "SPY": Link(0.3, 9.0, 156, True)}
    (item,) = rank(units, headline("a", Driver("company", -1, "MSFT")),
                   shocks=make_shocks(MSFT=links)).items
    assert set(item.moves) == {"MSFT"} and set(item.effects) == {"microsoft"}


# --- score and order ----------------------------------------


def test_score_is_the_share_of_the_portfolio_times_freshness(units):
    new, old = rank(units, headline("new", GOLD_UP), headline("old", GOLD_UP, age=12)).items
    assert new.score == pytest.approx(abs(new.net) / 100_000_000)
    assert old.freshness == pytest.approx(0.5) and old.score == pytest.approx(new.score / 2)
    assert (new.rank, old.rank) == (1, 2)


def test_a_loss_and_a_gain_of_the_same_size_rank_alike(units):
    up = rank(units, headline("a", Driver("company", 1, "JPM"))).items
    down = rank(units, headline("a", Driver("company", -1, "JPM"))).items
    assert up[0].net == pytest.approx(-down[0].net)
    assert up[0].score == pytest.approx(down[0].score)


def test_ties_go_to_the_newer_headline_then_the_id(units):
    none = Driver("company", 1, "TSLA")
    items = rank(units, headline("c", none, age=5), headline("b", none, age=1),
                 headline("a", none, age=5)).items
    assert [i.headline.id for i in items] == ["b", "a", "c"]


def test_a_headline_dated_in_the_future_is_not_extra_fresh(units):
    (item,) = rank(units, headline("a", GOLD_UP, age=-3)).items
    assert item.freshness == 1.0


def test_the_order_in_which_headlines_arrive_does_not_matter(units):
    a, b, c = (headline("a", GOLD_UP), headline("b", SHARES_DOWN), headline("c", RATES_UP))
    assert rank(units, a, b, c) == rank(units, c, a, b)


# --- changing the portfolio ----------------------------------------


def test_a_headline_that_hits_one_holding_scores_zero_once_it_is_gone(units):
    without = {h: n for h, n in units.items() if h != "microsoft"}
    (item,) = rank(without, headline("a", Driver("company", -1, "MSFT"))).items
    assert item.score == 0 and item.effects == {}


def test_an_edit_reorders_the_news_and_names_the_holding_responsible(units):
    # Microsoft 2m x 4% = 80,000 against JPMorgan 1.5m x 4% = 60,000
    news = (headline("ms", Driver("company", -1, "MSFT"), severity=3),
            headline("jpm", Driver("company", -1, "JPM"), severity=3))
    first = rank(units, *news)
    assert [i.headline.id for i in first.items] == ["ms", "jpm"]
    assert all(i.previous_rank is None and i.because is None for i in first.items)
    second = rank(units | {"microsoft": units["microsoft"] / 4}, *news, previous=first)
    jpm, ms = second.items
    assert [jpm.headline.id, ms.headline.id] == ["jpm", "ms"]
    assert (ms.previous_rank, jpm.previous_rank) == (1, 2)
    assert ms.because.id == "microsoft"
    assert (ms.because.before, ms.because.after) == (pytest.approx(-80_000), pytest.approx(-20_000))
    # JPMorgan's own effect is the same: it rose because the other fell, and must say so
    assert jpm.because.id is None and "other headlines" in jpm.because.text


def test_a_headline_that_did_not_move_has_no_reason(units):
    news = (headline("a", GOLD_UP), headline("b", Driver("company", 1, "JPM"), severity=1))
    second = rank(units | {"gold": units["gold"] * 1.1}, *news, previous=rank(units, *news))
    assert [i.because for i in second.items] == [None, None]


# --- the record ----------------------------------------


@pytest.mark.parametrize(("change", "reason"), [
    ({"quote": "not there"}, "word for word"),
    ({"quote": " "}, "word for word"),
    ({"quote": "word"}, "word for word"),  # part of a word is not the word
    ({"quote": "Words"}, "word for word"),
    ({"severity": 1, "drivers": ()}, "driver"),
    ({"severity": 4}, "severity"),
    ({"severity": True}, "severity"),
    ({"drivers": ()}, "driver"),
    ({"drivers": (GOLD_UP, RATES_UP, SHARES_DOWN)}, "driver"),
    ({"drivers": (GOLD_UP, GOLD_DOWN)}, "driver"),
    ({"drivers": (Driver("weather", 1),)}, "driver"),
    ({"drivers": (Driver("gold", 2),)}, "driver"),
])
def test_a_record_that_breaks_the_rules_is_refused(change, reason):
    good = headline("a", GOLD_UP)
    ranking.check_reading(good)
    with pytest.raises(ValueError, match=reason):
        ranking.check_reading(replace(good, reading=replace(good.reading, **change)))


def test_severity_zero_needs_no_driver():
    ranking.check_reading(headline("a", severity=0))


# --- the invented headlines ----------------------------------------


def test_every_invented_headline_has_a_valid_record_and_says_it_is_invented():
    items = sample_news.headlines(NOW)
    assert len({h.id for h in items}) == len(items) >= 12
    for h in items:
        ranking.check_reading(h)
        assert h.invented and h.source == "Invented example"
        assert h.reading.read_by == "Written by hand"
        assert h.published <= NOW


def test_the_invented_set_covers_every_driver_and_the_awkward_cases():
    readings = [h.reading for h in sample_news.headlines(NOW)]
    used = {d.driver for r in readings for d in r.drivers}
    assert used == set(config.LIVE_DRIVERS) | {"company"}
    assert {r.severity for r in readings} == {0, 1, 2, 3}
    assert any(len(r.drivers) == 2 for r in readings)


# --- what the page shows ----------------------------------------


def test_the_view_explains_the_rank(units):
    links = {"TLT": Link(-9.0, -30.0, 156, True), "EWJ": Link(2.0, 5.0, 156, True),
             "GLD": Link(-3.0, -1.0, 156, False)}
    ranked = rank(units, headline("a", RATES_UP, severity=3), shocks=make_shocks(rates=links))
    view = ranking.view(ranked, holdings.value_book(units, start_market()))
    (item,) = view["items"]
    assert item["drivers"] == [{"driver": "rates", "name": "Interest rates", "direction": "up",
                                "text": "Interest rates rise"}]
    assert item["severity_text"] == "a 1-in-100 day"
    # The driver first, then what moved with it; Japan is not held and gold's link is unreliable
    assert [(m["input"], m["kind"], m["unit"]) for m in item["moves"]] == [
        ("DGS10", "direct", "points"), ("TLT", "measured", "percent")]
    assert item["moves"][0]["name"] == config.LIVE_LEVEL_NAMES["DGS10"] != "DGS10"
    assert item["moves"][1]["size"] == pytest.approx(-9.0 * 0.0016)
    changes = [abs(e["change"]) for e in item["effects"]]
    assert changes == sorted(changes, reverse=True)
    assert sum(e["change"] for e in item["effects"]) == pytest.approx(item["net"])
    assert view["half_life_hours"] == 12


# --- from the Step D3 review ----------------------------------------
# Each of these was a wrong explanation, or a break that the first tests missed.


def explain(before, after, items_before=(2, 1.0), place=1, others=()):
    """One item that moved from a rank and score to a new place, with these effects in dollars."""
    rank_before, scale = items_before
    h = headline("a", GOLD_UP)

    def item(effects, r=0):
        net = sum(effects.values())
        return ranking.Item(h, {}, effects, net, 0, 0, 1.0, abs(net) * scale, r)

    now = item(after)
    rest = [replace(item({"x": n}), headline=headline(f"o{k}", GOLD_UP))
            for k, n in enumerate(others)]
    return ranking._placed(now, place, item(before, rank_before), [now, *rest]).because


def test_a_headline_that_rose_while_its_effect_shrank_blames_the_others():
    # Net from -332 to -232, yet it went up a place: only the others can have done that
    because = explain({"gold": -382, "sp500_put": 50}, {"gold": -382, "sp500_put": 150},
                      items_before=(3, 1.0), place=2, others=(300, 220))
    assert because.id is None


def test_a_headline_that_would_stand_there_anyway_blames_the_others():
    # Its own effect grew a little and it rose, but its old score would have been enough
    because = explain({"gold": 200}, {"gold": 210}, items_before=(3, 1.0), place=2,
                      others=(300, 100))
    assert because.id is None


def test_the_holding_named_pushed_the_net_the_way_it_went():
    # Net -350 to -320. The largest change (the fund, -80) made it bigger; gold (+60) and the
    # put (+50) made it smaller, so gold is the reason.
    because = explain({"gold": -300, "sp500_put": -50}, {"gold": -240, "buyout": -80},
                      items_before=(1, 1.0), place=2, others=(330,))
    assert because.id == "gold" and because.text == "Gold: −$300 → −$240"
    because = explain({"gold": -300}, {"gold": -260, "buyout": -90, "sp500_put": 80},
                      items_before=(1, 1.0), place=2, others=(290,))
    assert because.id == "sp500_put"  # not the fund, whose change made the effect larger


def test_amounts_that_round_alike_are_shown_in_full():
    because = explain({"toll_road": 2_100}, {"toll_road": 2_436}, others=(2_300,))
    assert because.text == "Toll road: +$2.1k → +$2.4k"
    because = explain({"toll_road": 2_110}, {"toll_road": 2_140}, others=(2_120,))
    assert because.text == "Toll road: +$2,110 → +$2,140"


def test_every_explanation_holds_over_many_edits(units):
    """Recompute what each explanation claims, over random removals and resizes."""
    chance, news, held = random.Random(7), sample_news.headlines(NOW), dict(units)
    links = {"SPY": Link(0.9, 9.0, 156, True), "GLD": Link(-0.4, -5.0, 156, True),
             "VIXCLS": Link(-0.5, -9.0, 156, True), "DGS10": Link(0.01, 4.0, 156, True)}
    shocks = make_shocks(**{k: links for k in ("emerging", "china", "credit", "technology")})
    last, named = rank(held, *news, shocks=shocks), 0
    for _ in range(150):
        h = chance.choice([h for h in units if h != "tbills"])
        held = held | {h: units[h] * chance.choice([0, 0.5, 1, 3])}
        now = rank(held, *news, shocks=shocks, previous=last)
        before = {i.headline.id: i for i in last.items}
        for i in now.items:
            old = before[i.headline.id]
            assert i.previous_rank == old.rank and (i.because is None) == (i.rank == old.rank)
            if i.because and i.because.id:
                named += 1
                assert (i.score > old.score) == (i.rank < old.rank)
                assert i.because.after != i.because.before
                assert (i.because.after > i.because.before) == (i.net > old.net)
                assert i.because.after == i.effects.get(i.because.id, 0)
        last = now
    assert named > 50


def test_two_severities_of_one_driver_are_priced_apart(units):
    small, large = (rank(units, headline("a", GOLD_UP, severity=1),
                         headline("b", GOLD_UP, severity=3)).items)[::-1]
    assert large.effects["gold"] == pytest.approx(4 * small.effects["gold"])  # 4% against 1%


def test_the_score_uses_todays_total_not_the_starting_one(units):
    half = {h: n / 2 for h, n in units.items()}
    (whole,), (halved,) = (rank(u, headline("a", GOLD_UP)).items for u in (units, half))
    assert halved.net == pytest.approx(whole.net / 2)
    assert halved.score == pytest.approx(whole.score)


def test_effects_under_fifty_cents_are_left_out_and_nothing_larger_is(units):
    def gold(dollars):  # gold moves 2%
        held = {"tbills": units["tbills"], "gold": units["gold"] * dollars / 0.02 / 6_000_000}
        return rank(held, headline("a", GOLD_DOWN)).items[0]

    assert gold(0.49).effects == {} and gold(0.49).net == 0
    assert gold(0.51).losses == pytest.approx(-0.51)


def test_a_property_headline_reaches_every_building(units):
    (item,) = rank(units, headline("a", Driver("property", -1), severity=3)).items
    buildings = [h for h in units if holdings.HOLDINGS[h][4] == "property"]
    assert len(buildings) >= 3
    assert all(item.effects[h] == pytest.approx(-80_000) for h in buildings)


def test_the_moves_shown_are_the_ones_the_holdings_use(units):
    # Shares are sold but the put on them stays: the move that reprices it must still be listed
    links = {"SPY": Link(0.5, 9.0, 156, True), "VIXCLS": Link(-0.5, -9.0, 156, True)}

    def shown(*gone):
        held = {h: n for h, n in units.items() if h not in gone}
        ranked = rank(held, headline("a", Driver("property", -1)),
                      shocks=make_shocks(property=links))
        (item,) = ranking.view(ranked, holdings.value_book(held, start_market()))["items"]
        return {m["input"] for m in item["moves"]}

    shares = ("sp500", "industrial", "buyout")
    assert {"SPY", "VIXCLS"} <= shown(*shares)
    assert not {"SPY", "VIXCLS"} & shown(*shares, "sp500_put")


def test_the_view_marks_the_assumed_move_in_buildings(units):
    ranked = rank(units, headline("a", Driver("property", -1), severity=3))
    (item,) = ranking.view(ranked, holdings.value_book(units, start_market()))["items"]
    assert [(m["name"], m["kind"], m["size"]) for m in item["moves"]] == [
        ("Listed property fund", "direct", pytest.approx(-0.04)),
        ("Private buildings", "assumed", pytest.approx(-0.02))]
    held = {"tbills": units["tbills"], "listed_property": units["listed_property"]}
    ranked = rank(held, headline("a", Driver("property", -1), severity=3))
    (item,) = ranking.view(ranked, holdings.value_book(held, start_market()))["items"]
    assert [m["kind"] for m in item["moves"]] == ["direct"]  # no buildings, no such line


def test_every_field_of_the_view(units):
    real = replace(headline("a", SHARES_DOWN, severity=3, age=6), invented=False)
    links = {"GLD": Link(0.5, 3.3, 150, True)}
    ranked = rank(units, real, shocks=make_shocks(equities=links))
    (item,) = ranking.view(ranked, holdings.value_book(units, start_market()))["items"]
    assert item["drivers"][0]["text"] == "US shares fall" and not item["invented"]
    assert item["age_hours"] == 6 and item["freshness"] == pytest.approx(0.5**0.5)
    assert item["gains"] > 0 > item["losses"]
    assert item["net_share"] == pytest.approx(item["net"] / 100_000_000)
    assert item["effects"][0]["share"] == pytest.approx(item["effects"][0]["change"] / 1e8)
    gold = next(m for m in item["moves"] if m["input"] == "GLD")
    assert (gold["name"], gold["t"], gold["weeks"]) == ("Gold", 3.3, 150)
    assert item["score"] == pytest.approx(abs(item["net_share"]) * item["freshness"])


def test_the_size_of_a_severity_is_described_from_the_settings():
    assert ranking.SEVERITY == {0: "no market effect", 1: "a typical day",
                                2: "a 1-in-10 day", 3: "a 1-in-100 day"}


def test_the_invented_headlines_say_what_their_words_say():
    """Direction and age by hand, so a slip in the list cannot pass."""
    found = {h.id: ([(d.key, d.direction) for d in h.reading.drivers],
                    round((NOW - h.published).total_seconds() / 3600, 1))
             for h in sample_news.headlines(NOW)}
    assert found == {
        "rates-jump": ([("rates", 1)], 2.0), "shares-slide": ([("equities", -1)], 1.0),
        "inflation-up": ([("inflation", 1)], 5.0), "credit-strain": ([("credit", 1)], 7.0),
        "emerging-outflow": ([("emerging", -1)], 9.0), "oil-supply": ([("commodities", 1)], 3.0),
        "gold-demand": ([("gold", 1)], 4.0), "dollar-soft": ([("dollar", -1)], 11.0),
        "india-budget": ([("india", 1)], 6.0), "china-exports": ([("china", -1)], 13.0),
        "office-vacancy": ([("property", -1)], 8.0), "chip-orders": ([("technology", -1)], 2.5),
        "bitcoin-inflow": ([("crypto", 1)], 10.0), "microsoft-cloud": ([("MSFT", 1)], 1.5),
        "stagflation": ([("rates", 1), ("equities", -1)], 0.5), "museum": ([], 0.2)}
