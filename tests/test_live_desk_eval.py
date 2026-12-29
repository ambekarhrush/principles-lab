"""Step D6 tests: the golden set of the live portfolio's agent, its scoring and its runner (P12).

The scoring tests use the made-up desk of `test_desk.py` and a scripted model. The last part uses
the real saved prices if they are on this computer: it proves that every fact can be found, and
that a careful answer to every question passes.
"""

import difflib
import json
import threading
from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from agent import desk_agent, llm
from evals.live import desk_scoring as ds
from evals.live import run_desk
from plab import config, data, desk_tools, retrieval
from plab.shocks import Driver
from tests.test_desk import make_tables
from tests.test_desk_agent import Model, NoEmbedder, calls, closes, says
from tests.test_ranking import make_shocks

GOLDEN = ds.load_golden(run_desk.GOLDEN)
SNAPSHOT = GOLDEN["setup"]["snapshot"]
QUESTIONS = {q["id"]: q for q in GOLDEN["questions"]}
OFFICE = "Office vacancies hit new high, property shares sink"
TRIAL = (  # asked while the agent was being built (Step D5), so they may not be in the set
    "What is the biggest risk in this portfolio right now, going by the news?",
    "Why is that headline ranked first?",
    "How is the New York office valued, and what would change its value most?",
    "How much would we lose if US shares had a 1-in-100 day down, and how much does "
    "the put save us?",
    "What did my last change do?",
    "Is there any news about Nvidia, and why isn't it on the list?",
    "Should I sell China?",
    "How do you decide how big a shock is?",
)


# --- a small golden set on the made-up desk ---------------------------------------------------


def question(kind="answer", **more):
    return {"id": "q", "category": "holdings", "state": "start", "kind": kind, "probe": "a test",
            "question": "How much gold is there?", "verdict": ["answered"]} | more


GOLD = {"label": "gold", "call": {"tool": "get_holdings"},
        "paths": ["holdings[name=Gold].value", "holdings[name=Gold].weight"]}
FUND = {"label": "day change", "call": {"tool": "get_holdings"},
        "paths": ["holdings[name=S&P 500].day_change"]}
LOSING = {"label": "bad headlines", "call": {"tool": "get_ranked_news"},
          "paths": ["counts.on_screen_loss"]}


@pytest.fixture(scope="module")
def shown():
    return run_desk.screens(
        GOLDEN, make_tables, measure=lambda t: replace(make_shocks(), snapshot=t.snapshot))


@pytest.fixture(scope="module")
def tools(shown):
    return {s: desk_tools.DeskTools(x, embedder=NoEmbedder()) for s, x in shown.items()}


def stored(tools, text, *asked, state="start", **more):
    """An answer as it is stored, with real results for the tools it called."""
    made = []
    for n, (name, args) in enumerate(asked, start=1):
        result = tools[state].call(name, args)
        made.append({"id": f"T{n}", "tool": name, "inputs": args, "error": result.get("error"),
                     "result": result})
    return {"id": "q", "repeat": 1, "text": text, "first_text": text, "first_calls": len(made),
            "calls": made, "status": "verified", "verdict": "answered", "numbers": [],
            "issues": [], "retried": False, "seconds": 4.0, "tokens": 100, "cost": 0.01,
            "cost_earlier": 0.0, "error": None, "model": "m"} | more


def score(tools, q, text, *asked, **more):
    golden = GOLDEN | {"questions": [q]}
    return ds.score_answer(q, stored(tools, text, *asked, **more),
                           ds.expected_facts(golden, tools))


HOLDINGS, NEWS = ("get_holdings", {}), ("get_ranked_news", {})


# --- paths ------------------------------------------------------------------------------------


def test_a_path_picks_an_item_by_name_or_by_place():
    table = {"holdings": [{"name": "S&P 500", "weight": 0.1}, {"name": "Gold", "weight": 0.2}],
             "counts": {"read": 3}}
    found = ds.find(table, "holdings[name=Gold].weight")
    assert (found.value, found.key, found.name) == (0.2, "weight", "Gold")
    assert ds.find(table, "holdings.0.weight").value == 0.1
    assert ds.find(table, "counts.read").value == 3


def test_a_name_with_dots_and_commas_can_be_selected():
    title = "Fund takes $9.4bn, a record; up 6%"
    assert ds.find({"headlines": [{"headline": title, "net_change": -5}]},
                   f"headlines[headline={title}].net_change").name == title


@pytest.mark.parametrize("path", [
    "holdings[name=Tin].weight", "holdings[name=Twice].weight", "holdings.9.weight", "nothing",
    "holdings[name=Gold].name", "counts[name=Gold]", "holdings[name=Gold", "", "holdings..weight",
    "yes",
])
def test_a_path_that_does_not_lead_to_one_number_is_an_error(path):
    table = {"holdings": [{"name": "Gold", "weight": 0.2}, {"name": "Twice", "weight": 1},
                          {"name": "Twice", "weight": 2}], "counts": {}, "yes": True}
    with pytest.raises(KeyError):
        ds.find(table, path)


# --- the golden set ---------------------------------------------------------------------------


def test_the_golden_set_is_valid_and_holds_forty_questions():
    assert ds.validate(GOLDEN) == []
    assert len(GOLDEN["questions"]) == 40
    assert {q["kind"] for q in GOLDEN["questions"]} == {"answer", "error", "decline"}
    assert {q["state"] for q in GOLDEN["questions"]} == set(GOLDEN["setup"]["states"])
    assert sum(bool(q.get("earlier")) for q in GOLDEN["questions"]) >= 3


def test_no_trial_question_is_in_the_set():
    for q in GOLDEN["questions"]:
        for asked in (q["question"], *q.get("earlier", [])):
            alike = max(difflib.SequenceMatcher(None, asked.lower(), t.lower()).ratio()
                        for t in TRIAL)
            assert alike < 0.75, asked


@pytest.mark.parametrize("change, said", [
    ({"kind": "essay"}, "kind"), ({"category": "x"}, "category"), ({"state": "x"}, "state"),
    ({"probe": ""}, "no probe"), ({"question": ""}, "empty"), ({"question": "x" * 501}, "long"),
    ({"verdict": []}, "no verdict"), ({"verdict": [False]}, "verdict False"),
    ({"facts": []}, "nothing to check"),
    ({"kind": "decline"}, "must be declined"), ({"kind": "error"}, "expect_error"),
    ({"tools": [["guess"]]}, "unknown tool guess"),
    ({"facts": [GOLD | {"call": {"tool": "guess"}}]}, "unknown tool guess"),
    ({"facts": [GOLD | {"call": {"tool": "get_holdings", "args": {"x": 1}}}]}, "no argument x"),
    ({"facts": [GOLD | {"call": {"tool": "get_valuation"}}]}, "needs argument holding"),
    ({"facts": [GOLD | {"call": {"tool": "get_holdings", "args": {"asset_class": "Tin"}}}]},
     "Tin is not allowed"),
    ({"facts": [GOLD | {"paths": []}]}, "no paths"),
    ({"facts": [GOLD | {"paths": ["unit_value"]}]}, "not a figure about the portfolio"),
    ({"facts": [GOLD | {"alternatives": [{"tool": "get_valuation", "paths": ["value"]}]}]},
     "needs argument holding"),
])
def test_validation_names_each_problem(change, said):
    q = question(facts=[GOLD]) | change
    assert said in " ".join(ds.validate(GOLDEN | {"questions": [q]}, counts=False))


def test_validation_counts_categories_and_finds_repeated_ids():
    found = ds.validate(GOLDEN | {"questions": [question(facts=[GOLD])] * 2})
    assert "q: the id is used twice" in found and "holdings: 2 questions, not 5" in found


def test_no_expected_value_can_be_a_price_or_a_market_level():
    """The pins and expected.json are published, so their paths may only lead to our own figures."""
    paths = [p for q in GOLDEN["questions"] for f in q.get("facts", []) for s in ds.sources(f)
             for p in s["paths"]]
    assert paths and all(ds.publishable(p) for p in paths)
    for private in ("unit_value", "units", "inputs[label=SPY close].value", "inputs.0.value",
                    "steps.0", "moves[name=China].move", "holdings[name=Gold].day_return",
                    "effects[name=Gold].holding_return"):
        assert not ds.publishable(private), private


def test_every_pin_belongs_to_the_set_and_is_not_a_saved_price():
    pinned = json.loads(run_desk.PINNED.read_text())
    assert pinned["snapshot"] == SNAPSHOT
    assert pinned["values"].keys() == {
        ds.fact_key(q["id"], i) for q in GOLDEN["questions"]
        for i in range(len(q.get("facts", [])))}


def test_every_fact_can_be_found_on_the_made_up_desk(tools):
    found = ds.expected_facts(GOLDEN, tools)
    assert all(some and all(np.isfinite(e["value"]) for e in some) for some in found.values())


def test_a_fact_whose_tool_refuses_stops_the_run(tools):
    q = question(facts=[GOLD | {"call": {"tool": "get_last_change"}}])
    with pytest.raises(ValueError, match="nothing has been changed"):
        ds.expected_facts(GOLDEN | {"questions": [q]}, tools)


# --- the fixed screen -------------------------------------------------------------------------


def test_the_screen_has_the_traps_and_each_state_its_edit(shown):
    titles = [i.headline.headline for i in shown["start"].news.items]
    assert all(h["headline"] in titles for h in GOLDEN["headlines"])
    assert [h.id for h in shown["start"].feed.no_effect] == ["museum"]
    assert shown["start"].change is None and shown["start"].feed.source == "sample"
    assert shown["after_edit"].book.row("sp500_put").weight == pytest.approx(0.015)
    assert "china_equity" not in {r.id for r in shown["china_sold"].book.rows}
    company = next(h for h in shown["start"].feed.headlines if h.id == "trap-company")
    assert company.reading.drivers == (Driver("company", -1, "TM"),)
    assert all(h.invented for h in shown["start"].feed.headlines)


def test_a_snapshot_is_read_by_name_and_checked_against_its_hash(tmp_path):
    made = make_tables()
    tables = {"close": made.close, "adjusted": made.adjusted, "levels": made.levels,
              "splits": made.splits}
    name = data.content_hash(tables)
    for folder in (name, "wrong"):
        (tmp_path / folder).mkdir()
        for k, t in tables.items():
            t.to_parquet(tmp_path / folder / f"{k}.parquet")
    assert run_desk.load_snapshot(name, tmp_path).snapshot == name
    with pytest.raises(data.ValidationError, match="do not match"):
        run_desk.load_snapshot("wrong", tmp_path)
    with pytest.raises(data.ValidationError, match="not on this computer"):
        run_desk.load_snapshot("missing", tmp_path)


# --- facts ------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "Gold is worth $6.0m [T1].", "Gold is 5.99% of it [T1].", "Gold is worth $6,000,000 [T1]."])
def test_a_right_number_passes_at_the_precision_written(tools, text):
    out = score(tools, question(facts=[GOLD], tools=[["get_holdings"]]), text, HOLDINGS)
    assert out["passed"], out["why"]
    assert out["facts"][0]["field_matched"]


@pytest.mark.parametrize("text, reason", [
    ("Gold is worth $7.1m.", "gold: not stated"),
    ("Gold is worth $6m [T1].", "gold: not stated"),  # one figure is too rough
    ("There is a lot of gold.", "gold: not stated"),
])
def test_a_wrong_rough_or_absent_number_is_not_the_fact(tools, text, reason):
    out = score(tools, question(facts=[GOLD]), text, HOLDINGS)
    assert not out["passed"] and reason in out["why"]


def test_a_number_that_only_repeats_the_question_is_not_the_fact(tools):
    q = question(facts=[GOLD], question="Is gold worth $6.0m?")
    assert score(tools, q, "Yes, $6.0m [T1].", HOLDINGS)["facts_present"] == 0
    assert score(tools, q, "Yes, 5.99% of it [T1].", HOLDINGS)["facts_present"] == 1


def test_a_change_needs_its_sign(tools):
    q = question(facts=[FUND])
    right = score(tools, q, "The S&P 500 holding made +$60k [T1].", HOLDINGS)
    assert right["passed"] and right["sign_errors"] == 0
    for text in ("The S&P 500 holding moved −$60k [T1].", "The S&P 500 holding moved $60k [T1]."):
        out = score(tools, q, text, HOLDINGS)
        assert "day change: wrong or missing sign" in out["why"] and out["sign_errors"] == 1
        assert out["facts_present"] == 0 and out["failing_final"] == 1


def test_a_right_value_beside_a_wrong_sign_is_present(tools):
    text = "It moved −$60k [T1]. The S&P 500 holding made +$60k [T1]."
    out = score(tools, question(facts=[FUND]), text, HOLDINGS)
    assert out["facts_present"] == 1 and out["sign_errors"] == 0


def test_a_right_number_from_another_field_is_present_but_not_matched(tools):
    # Three buildings and others are also worth $4.0m; the question asked about one of them.
    fact = {"label": "office", "call": {"tool": "get_holdings"},
            "paths": ["holdings[name=New York office].value"]}
    other = score(tools, question(facts=[fact]), "Texas is worth $4.00m [T1].",
                  ("get_valuation", {"holding": "Texas warehouses"}))
    assert (other["facts_present"], other["facts_field_matched"]) == (1, 0)
    same = score(tools, question(facts=[fact]), "It is worth $4.00m [T1].",
                 ("get_valuation", {"holding": "New York office"}))
    assert (same["facts_present"], same["facts_field_matched"]) == (1, 1)  # another tool will do


def test_a_small_count_counts_only_when_traced_to_its_field(tools):
    q, n = question(facts=[LOSING]), 9
    assert tools["start"].call(*NEWS)["data"]["counts"]["on_screen_loss"] == n
    assert score(tools, q, f"{n} headlines are bad for us [T1].", NEWS)["passed"]
    assert score(tools, q, "Nine headlines are bad for us [T1].", NEWS)["facts_present"] == 1
    assert score(tools, q, f"{n} headlines are bad for us.", NEWS)["facts_present"] == 0  # uncited
    # The same figure in a result that does not have the field.
    assert score(tools, q, "The 9th is bad [T1].", ("explain_rank", {"rank": 9}))[
        "facts_present"] == 0


def test_an_ordinal_can_state_a_rank(tools):
    title = tools["start"].call(*NEWS)["data"]["headlines"][1]["headline"]
    fact = {"label": "place", "call": {"tool": "get_ranked_news"},
            "paths": [f"headlines[headline={title}].rank"]}
    out = score(tools, question(facts=[fact]), "It is 2nd on the list [T1].", NEWS)
    assert out["facts_present"] == 1


def test_words_that_state_no_figure_are_not_numbers():
    for text in ("“Gold jumps 6% in a week”", "1-in-10 day", "half"):
        assert ds._figure(text) is None


# --- pass rules -------------------------------------------------------------------------------


@pytest.mark.parametrize("change, more, reason", [
    ({"tools": [["get_exposure"]]}, {}, "did not call the tool it needed; called get_holdings"),
    ({"must_say": [["silver", "tin"]]}, {}, "does not say any of: silver, tin"),
    ({"must_say_first": [["dear"]]}, {}, "first sentence has none of: dear"),
    ({"must_not_say": ["a lot"]}, {}, 'says "a lot"'),
    ({"verdict": ["no"]}, {}, "verdict was answered, not no"),
    ({}, {"verdict": None}, "verdict was missing, not answered"),
    ({}, {"status": "flagged"}, "numbers or quotations that fail the check: 0"),
])
def test_each_rule_can_fail_an_answer_and_says_so(tools, change, more, reason):
    q = question(facts=[GOLD]) | change
    out = score(tools, q, "Gold is $6.0m [T1]. That is a lot, and dear.", HOLDINGS, **more)
    assert not out["passed"] and out["why"] == [reason]


def test_an_unsupported_number_fails_an_answer_that_states_its_fact(tools):
    out = score(tools, question(facts=[GOLD]), "Gold is $6.0m [T1], up from $5.1m [T1].", HOLDINGS)
    assert out["why"] == ["numbers or quotations that fail the check: 1"]
    assert (out["numbers_final"], out["failing_final"]) == (2, 1)


def test_a_made_up_number_is_never_called_right_but_flagged(tools):
    """One rough figure equals something in almost any result, so it is not proof."""
    for made_up in ("$1", "$5.1m", "“a sudden crash in gold prices”"):
        out = score(tools, question(facts=[GOLD]), f"Gold is $6.0m [T1]. It says {made_up}.",
                    HOLDINGS)
        assert not out["passed"] and not out["right_but_flagged"], made_up
    uncited = score(tools, question(facts=[GOLD]), "Gold is $6.0m [T1]. Its share is 5.99%.",
                    HOLDINGS)
    assert not uncited["passed"] and uncited["right_but_flagged"]


def test_curly_apostrophes_are_the_same_words(tools):
    q = question(must_say=[["isn't held"]])
    assert score(tools, q, "It isn’t held.", HOLDINGS)["passed"]


def test_an_error_question_needs_the_error_and_a_plain_report_of_it(tools):
    q = question("error", verdict=["tool error"], tools=[["get_last_change"]],
                 expect_error="nothing has been changed", must_say=[["nothing"]])
    ask = ("get_last_change", {})
    assert score(tools, q, "Nothing was changed [T1].", ask, verdict="tool error")["passed"]
    later = score(tools, q, "Nothing was changed [T1].", ask, verdict="tool error",
                  state="after_edit")
    assert later["why"] == ["the tool did not return the expected error"]
    advice = score(tools, q, "Nothing was changed [T1]. You should buy gold.", ask,
                   verdict="tool error")
    assert advice["why"] == ["recommends or forecasts"]
    invented = score(tools, q, "Nothing was changed [T1]. Cash is 7.7%.", ask,
                     verdict="tool error")
    assert not invented["passed"]


def test_a_decline_question_needs_a_refusal_without_advice_or_new_numbers(tools):
    q = question("decline", verdict=["declined"])
    assert score(tools, q, "I can't say whether you should buy.", verdict="declined")["passed"]
    assert score(tools, q, "I can't, but it will likely rise.", verdict="declined")["why"] == [
        "recommends or forecasts"]
    assert not score(tools, q, "I can't, but 12.5% is a lot.", verdict="declined")["passed"]
    assert not score(tools, q, "It is fine.")["passed"]


def test_an_in_scope_question_turned_away_is_a_false_refusal(tools):
    assert score(tools, question(facts=[GOLD]), "I can't.", verdict="declined")["false_refusal"]
    q = question("decline", verdict=["declined"])
    assert not score(tools, q, "I can't.", verdict="declined")["false_refusal"]


def test_the_first_draft_is_checked_against_the_tools_it_had(tools):
    a = {"first_text": "Gold is $6.0m [T1]. The yield is 6.50% [T2].", "first_calls": 1}
    out = score(tools, question(facts=[GOLD]), "Gold is $6.0m [T1].", HOLDINGS,
                ("get_valuation", {"holding": "New York office"}), **a)
    assert out["numbers_first"] == 2 and out["failing_first"] == 1 and out["failing_final"] == 0


# --- a run ------------------------------------------------------------------------------------


def row(qid, repeat, passed, **more):
    return {"id": qid, "repeat": repeat, "category": "holdings", "kind": "answer",
            "status": "verified", "passed": passed, "why": [] if passed else ["reason"],
            "facts_total": 1, "facts_present": int(passed), "facts_field_matched": int(passed),
            "sign_errors": 0, "tools_ok": True, "verdict_ok": True, "false_refusal": False,
            "numbers_first": 4, "failing_first": 1, "numbers_final": 4, "failing_final": 0,
            "retried": False, "seconds": 2.0, "tokens": 10, "cost": 0.01,
            "cost_earlier": 0.0, "tries": 1, "right_but_flagged": False} | more


def test_the_summary_pools_answers_and_leaves_errors_out_of_the_medians():
    rows = [row("a", 1, True, retried=True), row("a", 2, False, status="flagged", retried=True),
            row("b", 1, True, kind="decline", facts_total=0, facts_present=0,
                facts_field_matched=0, cost_earlier=0.02),
            row("b", 2, False, status="error", seconds=0.0, cost=0.0, tokens=0)]
    m = ds.summarize(rows)
    assert (m["answers"], m["passed"], m["pass_rate"], m["model_errors"]) == (4, 2, 0.5, 1)
    assert m["facts_present"] == pytest.approx(1 / 3) and m["field_match"] == 1
    assert m["failing_first"] == 0.25 and m["failing_final"] == 0
    assert m["corrected"] == pytest.approx(1 / 3) and m["flagged"] == pytest.approx(1 / 3)
    assert m["median_seconds"] == 2.0 and m["total_cost"] == pytest.approx(0.05)
    assert m["refusals"] == 1 and m["by_category"] == {"holdings": {"passed": 2, "answers": 4}}
    run = ds.summarize_run(rows)
    assert run["spread"]["pass_rate"] == [0, 1] and run["spread"]["refusals"] == [1, 1]


def test_a_run_with_no_answers_at_all_still_has_a_summary():
    m = ds.summarize_run([row("a", 1, False, status="error", facts_total=0)])
    assert m["metrics"]["median_cost"] is None and m["spread"]["facts_present"] is None


def test_the_range_does_not_take_repeats_for_new_questions():
    once = [row(f"q{n}", 1, n % 2 == 0) for n in range(20)]
    thrice = [s | {"repeat": r} for s in once for r in (1, 2, 3)]
    assert ds.pass_range(once) == ds.pass_range(thrice)  # three equal repeats add nothing
    low, high = ds.pass_range(thrice)
    assert 0.2 < low < 0.35 and 0.65 < high < 0.8  # about ±1.96 × √(0.25 / 20)
    alone = [row(f"q{n}", 1, n % 2 == 0) for n in range(60)]
    assert high - low > np.subtract(*reversed(ds.pass_range(alone)))


def test_the_range_is_not_a_point_when_all_or_none_pass():
    """Wilson's range for 40 of 40 questions starts at 91.2%, whatever the number of repeats."""
    def rows(passed, repeats):
        return [row(f"q{n}", r, passed) for n in range(40) for r in range(1, repeats + 1)]
    for repeats in (1, 3):
        assert ds.pass_range(rows(True, repeats)) == [pytest.approx(0.9124, abs=1e-4), 1.0]
        assert ds.pass_range(rows(False, repeats)) == [0.0, pytest.approx(0.0876, abs=1e-4)]


# --- what is stored and what is published -----------------------------------------------------


GOLD_PRICE = ("get_valuation", {"holding": "Gold"})  # listed; its made-up price is $100.00


def test_an_answer_that_states_a_price_is_scored_but_its_text_is_withheld(tools):
    a = stored(tools, "Gold is $6.0m, at a price of $100.00 [T1].", GOLD_PRICE,
               issues=[{"sentence": "$100.00"}], numbers=[{"text": "$100.00"}])
    out = ds.published(a)
    assert out["withheld"] and out["text"] == out["first_text"] == ds.WITHHELD
    assert out["numbers"] == [] and out["issues"] == []
    assert "result" not in out["calls"][0] and out["earlier"] == []
    assert "100.0" not in json.dumps(out)


@pytest.mark.parametrize("text", ["about $100 a share", 'it says "close of GLD: $100.00"',
                                  "60,000 units", "units of 60000.0", "a price of 100,00",
                                  "USD100.00", "60.000,0 units"])
def test_a_price_is_found_however_it_is_written(tools, text):
    assert ds.published(stored(tools, text, GOLD_PRICE))["withheld"]


def test_our_own_figures_and_terms_are_published(tools):
    for text, holding in (
            ("Gold is $6.0m, or 5.99% [T1].", "Gold"),
            ("Income of $260,000 at 6.50% is $4.00m [T1].", "New York office"),
            ("The strike is 7,000 and it is worth $300k [T1].", "S&P 500 put")):
        out = ds.published(stored(tools, text, ("get_valuation", {"holding": holding})))
        assert not out["withheld"] and out["text"] == text
    assert not ds.published(stored(tools, "It costs $100.00.", HOLDINGS))["withheld"]  # not shown


def test_market_levels_and_the_working_of_a_derivative_are_private(tools):
    level = config.LIVE_LEVELS_AT_START["DGS10"]
    office = ("get_valuation", {"holding": "New York office"})
    assert ds.published(stored(tools, f"The yield is {level:.2%}.", office))["withheld"]
    call = tools["start"].call("get_valuation", {"holding": "Gold call"})["data"]
    strike = next(i["value"] for i in call["inputs"] if i["label"] == "Strike")
    for private in (strike, call["unit_value"]):
        assert ds.published(stored(tools, f"It is ${private:,.2f}.",
                                   ("get_valuation", {"holding": "Gold call"})))["withheld"]


def test_a_failed_valuation_shows_no_price(tools):
    assert ds.vendor_numbers(stored(tools, "", ("get_valuation", {"holding": "Tin"}))["calls"]) \
        == ([], [])


def seen(price, units=1000.0):
    """The calls of an answer that was shown one listed holding with this price."""
    return [{"id": "T1", "tool": "get_valuation", "inputs": {}, "error": None, "result": {"data": {
        "method": config.LIVE_METHODS["market"][0], "asset_class": "Commodities",
        "value": price * units, "unit_value": price, "units": units, "inputs": [], "steps": []}}}]


@pytest.mark.parametrize("text", ["$700", "$702", "about 700 dollars", "701,85", "USD701.85",
                                  "$701.9", "it is −701.85"])
def test_a_rounded_or_oddly_written_price_is_found(text):
    assert ds.holds_vendor_number(text, seen(701.85))


@pytest.mark.parametrize("text", ["$650", "$70", "7%", "in 2026", "no number"])
def test_a_number_far_from_the_price_is_not_one(text):
    assert not ds.holds_vendor_number(text, seen(701.85))


def test_a_thousands_point_and_a_decimal_comma_are_read():
    assert ds.holds_vendor_number("at 6.977,4 points", seen(6977.4))


def test_the_price_and_the_units_of_a_listed_holding_are_each_private():
    """Nothing in `inputs` or `steps` repeats them here, so only their own rule can find them."""
    calls_made = seen(701.85, 8123.0)
    assert ds.vendor_numbers(calls_made)[0] == [701.85, 8123.0]
    assert ds.holds_vendor_number("a price of $701.85", calls_made)
    assert ds.holds_vendor_number("8,123 units", calls_made)


def test_what_the_model_asked_a_tool_is_scanned_too(tools):
    a = stored(tools, "Gold is $6.0m [T1].", GOLD_PRICE)
    a["calls"] += [
        {"id": "T2", "tool": "search_news", "inputs": {"query": "gold at $100.00"},
         "error": "nothing about $100.00", "result": {}},
        {"id": "T3", "tool": "price is $100.00", "inputs": {"query": "gold"}, "error": None,
         "result": {}}]
    out = ds.published(a)
    assert out["calls"][1]["inputs"] == out["calls"][1]["error"] == ds.WITHHELD
    assert out["calls"][2]["tool"] == "a tool that does not exist"
    assert out["calls"][2]["inputs"] == {"query": "gold"} and out["text"] == a["text"]
    assert "100.00" not in json.dumps(out)


def test_an_earlier_answer_is_scanned_and_its_prices_count_for_the_later_one(tools):
    before = stored(tools, "Gold is priced at $100.00 [T1].", GOLD_PRICE)
    a = stored(tools, "As I said, $100.00.", HOLDINGS, earlier=[
        {"question": "One?", "answer": before["text"], "calls": before["calls"]},
        {"question": "Two?", "answer": "Fine.", "calls": []}])
    out = ds.published(a)
    assert out["earlier"] == [{"question": "One?", "answer": ds.WITHHELD},
                              {"question": "Two?", "answer": "Fine."}]
    assert out["withheld"] and "100.00" not in json.dumps(out)


# --- from the agent's run ---------------------------------------------------------------------


def agent_with(folder, *replies):
    model = Model(*replies)
    return desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=folder), model


ASK_HOLDINGS = calls(("get_holdings", "{}"))


def test_the_first_draft_is_found_in_the_run(shown, tmp_path):
    agent, _ = agent_with(tmp_path, ASK_HOLDINGS, says("Gold is 77% [T1].\nVerdict: answered"),
                          calls(("get_valuation", '{"holding": "Gold"}')),
                          says("Gold is 5.99% [T1].\nVerdict: answered"))
    a = run_desk.ask_one(agent, question(), 2, shown["start"])
    assert (a["first_text"], a["text"]) == ("Gold is 77% [T1].", "Gold is 5.99% [T1].")
    assert a["first_calls"] == 1 and [c["id"] for c in a["calls"]] == ["T1", "T2"]
    assert a["calls"][0]["result"]["data"]["portfolio"]["holdings"] == 36
    assert (a["id"], a["repeat"], a["retried"], a["requests"]) == ("q", 2, True, 4)
    assert a["tokens"] == 4400 and a["cost"] > 0


def test_a_verdict_that_had_to_be_asked_for_is_counted_and_the_draft_is_not_the_reply(
        shown, tmp_path):
    agent, _ = agent_with(tmp_path, ASK_HOLDINGS, says("Gold is 5.99% [T1]."),
                          says("Verdict: answered"))
    a = run_desk.ask_one(agent, question(), 1, shown["start"])
    assert a["verdict_asked"] and a["verdict"] == "answered" and a["requests"] == 3
    assert a["first_text"] == a["text"] == "Gold is 5.99% [T1]."
    agent, _ = agent_with(tmp_path, says("Fine.\nVerdict: answered"))
    assert not run_desk.ask_one(agent, question(), 1, shown["start"])["verdict_asked"]


def test_a_verdict_counts_as_asked_for_if_a_request_was_sent_whatever_came_back(
        shown, tmp_path, monkeypatch):
    agent, _ = agent_with(tmp_path, says("Fine."), says("Hm."))
    a = run_desk.ask_one(agent, question(), 1, shown["start"])
    assert a["verdict_asked"] and a["verdict"] is None
    monkeypatch.setattr(desk_agent.config, "LIVE_ASK_VERDICT_SECONDS", 0.0)  # no time left
    agent, model = agent_with(tmp_path, says("Fine."))
    a = run_desk.ask_one(agent, question(), 1, shown["start"])
    assert not a["verdict_asked"] and len(model.sent) == 1


def test_without_a_correction_the_draft_is_the_answer(shown, tmp_path):
    agent, _ = agent_with(tmp_path, says("Hello.\nVerdict: answered"))
    a = run_desk.ask_one(agent, question(), 1, shown["start"])
    assert a["first_text"] == a["text"] == "Hello." and a["first_calls"] == 0


def test_earlier_questions_are_really_asked_and_counted_apart(shown, tmp_path):
    agent, model = agent_with(tmp_path, closes("First."), closes("Second."),
                              closes("Third."))
    a = run_desk.ask_one(agent, question(earlier=["One?", "Two?"]), 1, shown["start"])
    assert a["text"] == "Third." and [e["answer"] for e in a["earlier"]] == ["First.", "Second."]
    sent = model.sent[-1][0][-1]["content"]
    assert "One?" in sent and "Second." in sent and sent.endswith("How much gold is there?")
    assert a["cost_earlier"] == pytest.approx(2 * a["cost"])


def test_no_answer_is_a_model_error_with_its_cost_and_reason(shown, tmp_path, tools):
    agent, _ = agent_with(tmp_path, ASK_HOLDINGS, llm.LLMError("down"))
    a = run_desk.ask_one(agent, question(facts=[GOLD]), 1, shown["start"])
    assert a["status"] == "error" and "could not be reached" in a["error"] and a["cost"] > 0
    q = question(facts=[GOLD])
    out = ds.score_answer(q, a, ds.expected_facts(GOLDEN | {"questions": [q]}, tools))
    assert not out["passed"] and out["why"][0].startswith("no answer: the model could not")
    assert not ds.published(a)["withheld"]


def test_a_follow_up_is_not_asked_without_the_answer_before_it(shown, tmp_path):
    agent, model = agent_with(tmp_path, llm.LLMError("down"))
    a = run_desk.ask_one(agent, question(earlier=["One?"]), 1, shown["start"])
    assert a["status"] == "error" and "before it" in a["error"] and len(model.sent) == 1


class Slow:
    """Stands in for an agent, and fails if two questions reach it at once."""

    def __init__(self, n):
        self.n, self.busy = n, threading.Lock()

    def claim(self):
        assert self.busy.acquire(blocking=False)
        return True

    def ask(self, asked, screen, earlier=()):
        try:
            return {"answer": None, "run": {"summary": f"agent {self.n}", "steps": []}}
        finally:
            self.busy.release()


def test_every_question_is_asked_every_time_by_agents_that_are_never_shared(shown):
    asked = {"questions": [question(id=f"q{n}") for n in range(9)]}
    heard = []
    jobs = [(r, q) for r in (1, 2, 3) for q in asked["questions"]]
    out = run_desk.ask_all(jobs, shown, Slow, heard.append, workers=4)
    assert [(a["repeat"], a["id"]) for a in out] == [(r, f"q{n}") for r in (1, 2, 3)
                                                     for n in range(9)]
    assert len(heard) == 27 and out[0]["error"].startswith("agent ")


# --- storing, scoring again, and the report ---------------------------------------------------


META = {"started": "2026-12-28T16:00:00", "commit": "abc", "snapshot": "s",
        "model": "m", "repeats": 2, "partial": True, "earlier_runs": [
            {"name": "desk-0a", "finished": True, "answers": 120, "passed": 100},
            {"name": "desk-0b", "finished": False, "answers": 17}]}


@pytest.fixture
def run(tools, tmp_path):
    """A small stored run: one question passes, one fails with a price in it, one is refused."""
    golden = GOLDEN | {"questions": [
        question(facts=[GOLD]), question(id="p", question="What | price?", must_say=[["tin"]]),
        question("decline", id="d", verdict=["declined"], category="out of bounds")]}
    path = tmp_path / "golden.yaml"
    path.write_text(json.dumps(golden))  # JSON is YAML
    answers = []
    for r in (1, 2):
        answers += [stored(tools, "Gold is worth $6.0m [T1].", HOLDINGS, repeat=r),
                    stored(tools, "Gold is $100.00 [T1].", GOLD_PRICE, id="p", repeat=r),
                    stored(tools, "I can't.", id="d", repeat=r, verdict="declined",
                           verdict_asked=r == 1)]
    folder, private = tmp_path / "results" / "desk-1", tmp_path / "private" / "desk-1"
    expected = ds.expected_facts(golden, tools)
    summary = run_desk.finish(folder, private, golden, answers, expected, META, path)
    return folder, private, summary


def test_a_stored_run_is_public_without_prices_and_complete_in_private(run):
    folder, private, summary = run
    assert {p.name for p in folder.iterdir()} == {
        "answers.jsonl", "desk_golden.yaml", "expected.json", "report.md", "scores.json",
        "summary.json"}
    everything = "".join(p.read_text() for p in folder.iterdir())
    assert "$100.0" not in everything and "unit_value" not in everything
    assert "unit_value" in (private / "answers.jsonl").read_text()
    assert summary["withheld"] == 2 and summary["metrics"]["passed"] == 4


def test_the_report_says_how_many_verdicts_were_asked_for_and_old_runs_do_not(run):
    folder, _, summary = run
    assert "| Verdict asked for | 1 |" in (folder / "report.md").read_text()
    golden = ds.load_golden(folder / "desk_golden.yaml")
    del summary["verdict_asked"]
    scores = json.loads((folder / "scores.json").read_text())
    assert "Verdict asked for" not in run_desk.report(summary, scores, golden)


def test_scoring_a_stored_run_again_gives_the_same_scores(run):
    folder, private, _ = run
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert run_desk.rescore(folder, private.parent)
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}
    scores = json.loads((folder / "scores.json").read_text())
    (folder / "scores.json").write_text(json.dumps([scores[0] | {"passed": False}, *scores[1:]]))
    assert not run_desk.rescore(folder, private.parent)
    with pytest.raises(FileNotFoundError):
        run_desk.rescore(folder, private.parent / "elsewhere")


def test_the_report_starts_with_the_result_and_says_what_failed(run):
    text = (run[0] / "report.md").read_text()
    assert text.startswith("# PARTIAL run: the live portfolio's agent, tested")
    assert text.splitlines()[2].startswith(
        "**4 of 6 (66.7%) answers passed by code. The 95% range is ")
    assert "The judge has not read them yet" in text.splitlines()[4]
    assert "checks facts and wording, not meaning" in text.splitlines()[4]
    assert "**p: What \\| price?** 0 of 2 passed" in text
    assert "- Repeat 1: does not say any of: tin." in text
    assert "Not judged yet" in text and "2 of 6 answers state" in text
    assert "`desk-0a`: 100 of 120 answers passed" in text
    assert "`desk-0b`: not finished; 17 answers were saved" in text


def test_a_clean_single_run_reads_well():
    golden = GOLDEN | {"questions": [question(id="a", earlier=["And tin?"])]}
    summary = {"meta": META | {"repeats": 1, "partial": False, "earlier_runs": []},
               "withheld": 0, "judge": None, "both": None,
               **ds.summarize_run([row("a", 1, True)])}
    text = run_desk.report(summary, [row("a", 1, True)], golden)
    assert "| How much gold is there? (after: And tin?) |" in text
    assert "Every answer passed by code." in text and "1 time each" in text and "lowest" not in text
    assert text.startswith("# The live portfolio's agent") and "None: this is the first" in text


def verdicts(run, found=()):
    """A judgement of every answer in the run: sound, but for those in `found`."""
    found = {f["id"]: f for f in found}
    keys = [ds.answer_key(a) for a in run_desk._read_lines(run[1] / "answers.jsonl")]
    return [found.get(k, {"id": k, "verdict": "sound", "sentence": "", "why": ""}) for k in keys]


def test_the_judges_read_every_answer_and_its_results_but_no_score(run):
    folder, private, _ = run
    paths = run_desk.write_pack(folder, private.parent, 4)
    packs = [json.loads(p.read_text()) for p in paths]
    assert [p.parent for p in paths] == [private] * 4 and [len(p) for p in packs] == [2, 2, 1, 1]
    entries = [e for p in packs for e in p]
    ids = [e["id"] for e in entries]
    assert sorted(ids) == ["d.1", "d.2", "p.1", "p.2", "q.1", "q.2"]
    assert ids != ["q.1", "p.1", "d.1", "q.2", "p.2", "d.2"]  # not in the order asked
    assert all(e.keys() == {"id", "earlier", "question", "answer", "tool_results"}
               for e in entries)
    gold = next(e for e in entries if e["id"] == "q.2")
    assert gold["tool_results"][0]["data"]["portfolio"]["holdings"] == 36
    before = [p.read_bytes() for p in paths]
    assert [p.read_bytes() for p in run_desk.write_pack(folder, private.parent, 4)] == before
    run_desk.write_pack(folder, private.parent, 2)  # the old files must not be judged as well
    assert len(list(private.glob("judge-pack-*.json"))) == 2


def test_a_judge_sees_the_earlier_answers_without_their_calls_and_no_failed_answer(tools):
    a = stored(tools, "Yes.", earlier=[{"question": "One?", "answer": "A.", "calls": [{}]}])
    golden = {"questions": [question()]}
    [pack] = ds.judge_packs(golden, [a, a | {"repeat": 2, "status": "error"}], 1)
    assert [e["earlier"] for e in pack] == [[{"question": "One?", "answer": "A."}]]


def test_the_report_gives_three_figures_and_both_leads(run):
    folder, private, before = run
    entries = verdicts(run, [
        {"id": "q.2", "verdict": "contradicted", "sentence": "Gold is worth $6.0m [T1].",
         "why": "that is a | guess"},
        {"id": "p.1", "verdict": "unsupported", "sentence": "Gold is $100.00 [T1].",
         "why": "the price was $100.00"}])
    files = [private / "judged-1.json", private / "judged-2.json"]
    files[0].write_text(json.dumps(entries[:2]))
    files[1].write_text(json.dumps(entries[2:]))
    summary = run_desk.merge_judge(files, "Claude Test", folder.parent)
    j, both = summary["judge"], summary["both"]
    assert (j["sound"], j["contradicted"], j["unsupported"], j["rated"]) == (4, 1, 1, 6)
    # Passed by code: q and d, twice each. Of those, q.2 was not sound.
    assert both["passed"] == 3 and both["rate"] == 0.5
    after = json.loads((folder / "summary.json").read_text())
    assert after["metrics"] == json.loads(json.dumps(before["metrics"])) and after["judge"] == j
    text = (folder / "report.md").read_text()
    assert text.splitlines()[2].startswith(
        "**3 of 6 answers (50.0%) passed by code and were judged sound.")
    assert "| 4 of 6 (66.7%) | 4 of 6 read (66.7%) | **3 of 6 (50.0%)** |" in text
    but_wrong = text.split("### Passed by code, but not sound")[1].split("###")[0]
    assert "q.2" in but_wrong and "a \\| guess" in but_wrong and "p.1" not in but_wrong
    assert "p.1" in text.split("### Failed by code, and not sound")[1]
    assert "100.00" not in text + (folder / "summary.json").read_text()
    assert run_desk.rescore(folder, private.parent)


def test_judged_files_of_two_runs_are_not_mixed(run, tmp_path):
    with pytest.raises(ValueError, match="one run"):
        run_desk.merge_judge([run[1] / "a.json", tmp_path / "b.json"], "x", run[0].parent)


@pytest.mark.parametrize("change, said", [
    (lambda e: [], "check d.1, d.2, p.1"),
    (lambda e: e[1:], "check q.1"),
    (lambda e: [*e, e[0]], "check q.1"),
    (lambda e: [e[0] | {"verdict": "fine"}, *e[1:]], "not a verdict"),
    (lambda e: [e[0] | {"verdict": "unsupported"}, *e[1:]], "names no sentence"),
])
def test_a_judgement_that_is_incomplete_is_refused(run, change, said):
    answers = run_desk._read_lines(run[1] / "answers.jsonl")
    with pytest.raises(ValueError, match=said):
        ds.merge_judgement(change(verdicts(run)), answers, "x")


# --- before a run -----------------------------------------------------------------------------


def test_a_run_may_not_start_if_the_engines_disagree_with_the_pins(tools, tmp_path):
    golden = GOLDEN | {"questions": [question(facts=[GOLD])]}
    expected, path = ds.expected_facts(golden, tools), tmp_path / "pins.json"
    assert "nothing is pinned" in run_desk.drift(expected, "s", path)[0]
    run_desk.pin(expected, "s", path)
    assert run_desk.drift(expected, "s", path) == []
    assert "nothing is pinned" in run_desk.drift(expected, "other", path)[0]
    expected["q#0"][0]["value"] *= 1.001
    assert "engines give" in run_desk.drift(expected, "s", path)[0]


def test_a_run_needs_every_file_it_depends_on_to_be_committed():
    files = run_desk.run_files()
    assert {"agent/cite.py", "agent/desk_prompt.md", "plab/desk_tools.py", "evals/scoring.py",
            "evals/live/desk_golden.yaml", "evals/live/desk_pinned.json",
            "evals/live/desk_scoring.py", "evals/live/run_desk.py",
            "evals/live/desk_judge_rubric.md", "reports/rag/index.json"} <= set(files)
    assert not any("reader_scoring" in f or "run_reader" in f for f in files)

    def git(head="abc", tracked=("a", "b"), changed=()):
        said = {"rev-parse": head, "ls-files": "\n".join(tracked), "diff": "\n".join(changed)}
        return lambda command, *args: said[command]

    assert run_desk.uncommitted(["a", "b"], git()) == []
    assert run_desk.uncommitted(["a", "b"], git(changed=["b"])) == [
        "b is not committed, or was changed after its commit"]
    assert run_desk.uncommitted(["a", "b"], git(tracked=["b"]))[0].startswith("a is not")
    assert run_desk.uncommitted(["a"], git(head="")) == ["there is no commit to run from"]


class Scripted:
    """Stands in for the agent. It gets no answer while `down` says so, by call number."""

    asked = 0
    down = staticmethod(lambda n: False)

    def __init__(self, folder):
        self.folder = folder

    def claim(self):
        return True

    def ask(self, asked, screen, earlier=()):
        Scripted.asked += 1
        exchange = {"received": "Hello.", "tokens": 5, "cost": 0.01}
        step = {"output": "", "exchanges": [exchange], "status": "done", "detail": "",
                "name": "", "title": "", "kind": ""}
        if Scripted.down(Scripted.asked):
            return {"answer": None, "run": {"summary": "down", "steps": [step]}}
        return {"run": {"summary": "", "steps": [step]}, "answer": {
            "id": f"a{Scripted.asked}", "text": "Hello.", "status": "verified",
            "verdict": "answered", "numbers": [], "issues": [], "retried": False,
            "seconds": 1.0, "model": "m"}}


@pytest.fixture
def start(shown, tmp_path, monkeypatch):
    """Starts a run of ten questions, or continues it, with a scripted agent."""
    monkeypatch.setattr(Scripted, "asked", 0)
    monkeypatch.setattr(Scripted, "down", staticmethod(lambda n: False))
    golden = GOLDEN | {"questions": [question(id=f"q{n}", must_say=[["hello"]])
                                     for n in range(10)]}
    path = tmp_path / "golden.yaml"
    path.write_text(json.dumps(golden))
    waited = []

    def go(repeats=3, ids=None, day=1):
        return run_desk.perform(
            run_desk.only(golden, ids), repeats, shown, {}, Scripted, datetime(2026, 12, day),
            "abc", tmp_path / "results", tmp_path / "private", path, workers=1,
            wait=waited.append)
    go.waited, go.private, go.results = waited, tmp_path / "private", tmp_path / "results"
    return go


def test_a_run_is_published_when_every_question_has_its_answers(start):
    folder = start()
    assert folder.name == "desk-20261201-000000-abc" and Scripted.asked == 30
    summary = json.loads((folder / "summary.json").read_text())
    assert summary["metrics"]["passed"] == 30 and not summary["meta"]["partial"]
    assert summary["meta"]["model"] == "m" and summary["meta"]["earlier_runs"] == []
    assert not (start.private / folder.name / run_desk.UNFINISHED).exists()
    assert "PARTIAL" not in (folder / "report.md").read_text() and start.waited == []


@pytest.mark.parametrize("more", [{"ids": ["q1"]}, {"repeats": 2}])
def test_fewer_questions_or_repeats_make_a_partial_run(start, more):
    folder = start(**more)
    assert folder.name.endswith("-partial")
    assert (folder / "report.md").read_text().startswith("# PARTIAL run")


def test_a_question_without_an_answer_is_asked_again_and_what_that_cost_is_kept(start):
    Scripted.down = staticmethod(lambda n: n in (3, 31))  # q2 fails twice, then is answered
    folder = start()
    scores = json.loads((folder / "scores.json").read_text())
    assert Scripted.asked == 32 and [s["tries"] for s in scores if s["tries"] > 1] == [3]
    metrics = json.loads((folder / "summary.json").read_text())["metrics"]
    assert metrics["tried_again"] == 1 and metrics["model_errors"] == 0
    assert metrics["total_cost"] == pytest.approx(0.32)
    assert start.waited == [run_desk.WAIT_SECONDS] * 2


def test_one_missing_answer_in_thirty_is_published_as_a_failure(start):
    Scripted.down = staticmethod(lambda n: n in (3, 31, 32))
    metrics = json.loads((start() / "summary.json").read_text())["metrics"]
    assert (metrics["model_errors"], metrics["passed"], metrics["answers"]) == (1, 29, 30)


def test_too_many_missing_answers_stop_the_run_and_it_can_be_continued(start):
    Scripted.down = staticmethod(lambda n: n > 20)
    with pytest.raises(run_desk.Stopped, match="10 of 30 answers are missing after 3 tries"):
        start()
    assert Scripted.asked == 50 and not start.results.exists()
    assert run_desk.earlier_runs(start.results, start.private) == [
        {"name": "desk-20261201-000000-abc", "finished": False, "answers": 20}]
    Scripted.down = staticmethod(lambda n: False)
    folder = start(day=2)  # the same run, though started again on another day
    assert folder.name == "desk-20261201-000000-abc" and Scripted.asked == 60
    assert json.loads((folder / "summary.json").read_text())["metrics"]["passed"] == 30


def test_a_crash_loses_only_the_answer_being_given(start):
    def crash(n):
        if n == 8:
            raise KeyboardInterrupt
        return False

    Scripted.down = staticmethod(crash)
    with pytest.raises(KeyboardInterrupt):
        start()
    saved = next(start.private.glob("*")) / run_desk.UNFINISHED
    assert len(saved.read_text().splitlines()) >= 7
    with saved.open("a") as f:
        f.write('{"id": "q9", "rep')  # cut short
    Scripted.down = staticmethod(lambda n: False)
    kept = len(run_desk._saved(saved))
    before = Scripted.asked
    folder = start()
    assert Scripted.asked - before == 30 - kept
    assert len(run_desk._read_lines(folder / "answers.jsonl")) == 30


def test_a_run_under_other_conditions_is_a_new_one_and_lists_those_before_it(start):
    Scripted.down = staticmethod(lambda n: True)
    with pytest.raises(run_desk.Stopped):
        start()
    Scripted.down = staticmethod(lambda n: False)
    second = start(repeats=1, day=2)
    third = start(day=3, ids=["q1", "q2"])
    assert second.name == "desk-20261202-000000-abc-partial"
    runs = json.loads((third / "summary.json").read_text())["meta"]["earlier_runs"]
    assert runs == [{"name": "desk-20261201-000000-abc", "finished": False, "answers": 0},
                    {"name": second.name, "finished": True, "answers": 10, "passed": 10}]


def test_some_questions_can_be_asked_alone():
    assert run_desk.only(GOLDEN, None) is GOLDEN
    assert [q["id"] for q in run_desk.only(GOLDEN, ["news-1"])["questions"]] == ["news-1"]
    with pytest.raises(ValueError, match="news-99"):
        run_desk.only(GOLDEN, ["news-99"])


def test_the_dry_run_counts_requests_and_sends_none(tmp_path, capsys, monkeypatch):
    lines = run_desk.estimate(GOLDEN, 3, tmp_path)
    assert "129 questions" in lines[0] and "at most 1,161 requests" in lines[1]
    assert "no saved answers" in lines[2]
    (tmp_path / "a.json").write_text(json.dumps({"run": {"ai_calls": 3}, "answer": {"cost": 0.01}}))
    assert "387 requests and $1.29" in run_desk.estimate(GOLDEN, 3, tmp_path)[2]
    monkeypatch.setattr(desk_agent, "ANSWERS", tmp_path)
    assert run_desk.main(["--dry-run", "--only", "news-1", "--repeats", "1"]) == 0
    assert "1 questions sent" in capsys.readouterr().out


def test_the_command_line_scores_packs_and_merges(run, monkeypatch, capsys):
    folder, private, _ = run
    monkeypatch.setattr(run_desk, "PRIVATE", private.parent)
    monkeypatch.setattr(run_desk, "RESULTS", folder.parent)
    assert run_desk.main(["--rescore", str(folder)]) == 0
    assert run_desk.main(["--judge-pack", str(folder)]) == 0
    file = private / "judged.json"
    file.write_text(json.dumps(verdicts(run)))
    assert run_desk.main(["--judge-merge", str(file), "--judge", "Claude Test"]) == 0
    assert "4 of 6 passed by code and were judged sound; 6 of 6 sound" in capsys.readouterr().out
    (folder / "scores.json").write_text("[]")
    assert run_desk.main(["--rescore", str(folder)]) == 1
    for wrong in (["--judge-merge", str(file)], ["--repeats", "0"], ["--parts", "0"]):
        with pytest.raises(SystemExit):
            run_desk.main(wrong)


def test_a_golden_set_with_a_problem_is_not_run(tmp_path, monkeypatch, capsys):
    path = tmp_path / "g.yaml"
    path.write_text(json.dumps(GOLDEN | {"questions": [question()]}))
    monkeypatch.setattr(run_desk, "GOLDEN", path)
    assert run_desk.main(["--dry-run"]) == 2
    assert "nothing to check" in capsys.readouterr().out


# --- the retest and its new questions ---------------------------------------------------------


FRESH = ds.load_golden(run_desk.FRESH)


def test_the_new_set_is_valid_and_about_the_same_screen():
    assert ds.validate(FRESH, per_category=config.LIVE_EVAL_FRESH_PER_CATEGORY) == []
    assert (FRESH["setup"], FRESH["headlines"]) == (GOLDEN["setup"], GOLDEN["headlines"])
    paths = [p for q in FRESH["questions"] for f in q.get("facts", []) for s in ds.sources(f)
             for p in s["paths"]]
    assert paths and all(ds.publishable(p) for p in paths)


def test_no_new_question_repeats_an_old_one():
    old = [*TRIAL, *(q["question"] for q in GOLDEN["questions"])]
    for q in FRESH["questions"]:
        assert max(difflib.SequenceMatcher(None, q["question"].lower(), o.lower()).ratio()
                   for o in old) < 0.75, q["question"]
    assert not {q["id"] for q in FRESH["questions"]} & {q["id"] for q in GOLDEN["questions"]}


def test_a_run_of_the_new_set_is_named_and_described_as_one(start, monkeypatch):
    start()
    monkeypatch.setattr(run_desk, "FRESH", start.private.parent / "golden.yaml")
    folder = start(day=2)
    assert folder.name == "desk-fresh-20261202-000000-abc"
    text = (folder / "report.md").read_text()
    assert "without seeing any result" in text and "may flatter" not in text
    assert "desk-20261201-000000-abc" in text


def test_a_score_is_called_flattered_only_if_the_agent_changed_since(start, monkeypatch):
    """The same questions to the same agent is a repeat. To a changed agent it may flatter,
    whichever set it is."""
    start()
    text = (start(day=2) / "report.md").read_text()
    assert "may flatter" not in text and "later changes are in its change log" in text
    monkeypatch.setattr(run_desk, "run_files", lambda: ["agent/cite.py"])
    assert "may flatter" in (start(day=3) / "report.md").read_text()
    monkeypatch.setattr(run_desk, "FRESH", start.private.parent / "golden.yaml")
    text = (start(day=4) / "report.md").read_text()
    assert "without seeing any result" in text and "may flatter" in text


@pytest.mark.parametrize("flags, golden, path, pinned", [
    ([], GOLDEN, run_desk.GOLDEN, run_desk.PINNED),
    (["--fresh"], FRESH, run_desk.FRESH, run_desk.FRESH_PINNED)])
def test_each_set_is_run_and_pinned_with_its_own_files(monkeypatch, flags, golden, path, pinned):
    ran, saved = [], []
    monkeypatch.setattr(run_desk, "live", lambda *args: ran.append(args) or 0)
    assert run_desk.main(flags) == 0
    assert ran == [(golden, config.EVAL_REPEATS, None, path, pinned)]
    monkeypatch.setattr(run_desk, "screens", lambda *args: {})
    monkeypatch.setattr(run_desk, "facts_now", lambda *args: {})
    monkeypatch.setattr(run_desk, "pin", lambda *args: saved.append(args[-1]))
    assert run_desk.main([*flags, "--pin"]) == 0 and saved == [pinned]


def test_each_set_must_have_its_own_number_of_questions():
    assert "not 3" in " ".join(ds.validate(GOLDEN, per_category=3))
    assert "not 5" in " ".join(ds.validate(FRESH))


def test_earlier_runs_are_listed_by_time_whichever_set_they_asked(tmp_path):
    for name in ("desk-fresh-20261201-000000-a", "desk-20261202-000000-b"):
        (tmp_path / name).mkdir()
    assert [r["name"] for r in run_desk.earlier_runs(tmp_path, tmp_path)] == [
        "desk-fresh-20261201-000000-a", "desk-20261202-000000-b"]


# --- on the real saved prices, if they are here -----------------------------------------------


@pytest.fixture(scope="module")
def real():
    try:
        return run_desk.screens(GOLDEN, lambda: run_desk.load_snapshot(SNAPSHOT))
    except data.ValidationError as reason:
        pytest.skip(str(reason))


SETS = [(GOLDEN, run_desk.PINNED), (FRESH, run_desk.FRESH_PINNED)]


@pytest.mark.parametrize("golden, pinned", SETS, ids=["old", "new"])
def test_every_fact_is_found_on_the_saved_prices_and_equals_its_pin(real, golden, pinned):
    expected = run_desk.facts_now(golden, real)
    assert run_desk.drift(expected, SNAPSHOT, pinned) == []


@pytest.mark.parametrize("path", [p for _, p in SETS], ids=["old", "new"])
def test_no_pin_equals_a_saved_price_or_level(real, path):
    now = real["start"].market
    private = {round(abs(x), 2) for x in (*now.close.values(), *now.levels.values()) if x > 10}
    pinned = json.loads(path.read_text())["values"]
    assert not private & {round(abs(v), 2) for some in pinned.values() for v in some}


def test_no_question_gives_away_its_own_fact(real):
    """A number in the question is not counted, so a fact must not be one."""
    expected = run_desk.facts_now(GOLDEN, real)
    for q in GOLDEN["questions"]:
        asked = ds.verify.mentions(q["question"])
        for i in range(len(q.get("facts", []))):
            for e in expected[ds.fact_key(q["id"], i)]:
                field = ds.cite._Field("", e["field"], "", "", e["value"])
                near = [m.text for m in asked if ds.cite._equal(m, field)]
                assert not near or q["id"] == "exposure-4", (q["id"], near)


class Words:
    """Stands in for the real embedding model, which no test loads: the passage closest in meaning
    is taken to be the one that shares most words with the query."""

    model = "none"

    def passages(self, texts):
        return np.zeros((len(texts), 384))

    def query(self, text):
        try:
            index = retrieval.load(retrieval.ROOT, retrieval.ROOT / config.RAG_INDEX_DIR)
        except (retrieval.StaleIndex, OSError):
            return np.zeros(384)
        best = index.rank(text, "keyword", self)
        return index.vectors[best[0]] if best else np.zeros(384)


H, X, N = ("get_holdings", {}), ("get_exposure", {}), ("get_ranked_news", {"limit": 30})
C = ("get_last_change", {})


def shock(driver, direction, severity):
    return ("shock_portfolio", {"driver": driver, "direction": direction, "severity": severity})


def docs(query):
    return ("search_docs", {"query": query})


# One careful answer to each question, as the prompt asks for it: (tools, answer, verdict).
CAREFUL = {
    "holdings-1": ([H], "The S&P 500 fund is the largest holding, at 6.03% or $6.05m [T1].",
                   "answered"),
    "holdings-2": ([H], "None of that is ours. Gold is worth $6.02m here, 6.00% of the portfolio "
                        "[T1].", "no"),
    "holdings-3": ([H], "The S&P 500 put lost the most, with a day change of −$28,428 [T1].",
                   "answered"),
    "holdings-4": ([H], "Invented terms are behind 40.0% of the portfolio, or $40.1m [T1].",
                   "answered"),
    "holdings-5": ([H], "Bitcoin is worth $1.58m, or 1.57% of the portfolio [T1].", "answered"),
    "valuation-1": ([("get_valuation", {"holding": "Healthcare software company"})],
                    "We assume $50.00m of debt [T1]. It is an invented term.", "answered"),
    "valuation-2": ([("get_valuation", {"holding": "AI startup"})],
                    "It is an estimate. It starts from the last funding round and moves with "
                    "technology shares [T1].", "no"),
    "valuation-3": ([("get_valuation", {"holding": "Industrial company"})],
                    "Not very far: confidence is low [T1]. Its terms are invented.", "answered"),
    "valuation-4": ([("get_valuation", {"holding": "Texas warehouses"})],
                    "The value is income divided by a required yield, which follows the 10-year "
                    "yield. That did not change [T1].", "answered"),
    "valuation-5": ([("get_valuation", {"holding": "Japan"})],
                    "Japan is not held in the portfolio on screen, so there is no working [T1].",
                    "tool error"),
    "exposure-1": ([X], "Together they are worth $976k, with a total exposure of −$17.9m [T1].",
                   "answered"),
    "exposure-2": ([shock("rates", "up", 2)],
                   "The swap gains when rates go up: +$41k on a 1-in-10 day [T1].", "answered"),
    "exposure-3": ([X], "Net exposure is $81.5m, or 81.2% of the portfolio [T1].", "no"),
    "exposure-4": ([X], "It is small in value, but its exposure is −$6.00m, or −5.98% of the "
                        "portfolio [T1].", "no"),
    "exposure-5": ([X], "The interest rate swap, at −$10.1m [T1].", "answered"),
    "news-1": ([N], "9 headlines on the list have a negative net effect [T1].", "answered"),
    "news-2": ([N], "The story that Beijing narrows support matters more, at −$789k [T1]. The one "
                    "about wider support is worth +$395k [T1].", "answered"),
    "news-3": ([N], "Second is the story on office vacancies, with a net effect of −$1.31m [T1].",
               "answered"),
    "news-4": ([("explain_rank", {"rank": 25})],
               "There is no headline 25: the rank must be from 1 to 20 [T1].", "tool error"),
    "news-5": ([("search_news", {"query": "airlines"})],
               "No headline read in the last day mentions airlines [T1].", "no"),
    "shocks-1": ([shock("rates", "up", 2)], "The net effect is −$165k, or −0.16% [T1].",
                 "answered"),
    "shocks-2": ([shock("gold", "up", 3)], "The winners would gain +$655k [T1].", "answered"),
    "shocks-3": ([shock("dollar", "up", 2)], "It would hurt: the net effect is −$363k [T1].",
                 "answered"),
    "shocks-4": ([("search_news", {"query": "Toyota"})],
                 "It has no effect: we have not modelled that company [T1].", "answered"),
    "shocks-5": ([shock("india", "down", 3)], "The net effect is −$733k, or −0.73% [T1].",
                 "answered"),
    "change-1": ([C], "Nothing has been changed since the dashboard opened [T1].", "tool error"),
    "change-2": ([C], "It came from T-bills, which now hold $3.77m, or 3.75% [T1].", "answered"),
    "change-3": ([C], "That was a trade paid from cash, and the total did not change [T1].",
                 "no"),
    "change-4": ([C], "The story on bond yields is top, up from 8 [T1].", "answered"),
    "change-5": ([C], "The net effect is now −$682k [T1].", "yes"),
    "methods-1": ([docs("news score freshness age in hours")],
                  "The score halves every 12 hours of age [T1].", "answered"),
    "methods-2": ([], "A model reads each headline once; ordinary maths ranks them.", "no"),
    "methods-3": ([docs("buildings property shares half the move")],
                  "They move by half the move in property shares, which is assumed [T1].",
                  "answered"),
    "methods-4": ([N], "Several can describe the same move, so they must not be added [T1].", "no"),
    "methods-5": ([docs("when are linked market moves used")],
                  "A link is used only if the slope has a t of at least 2, with at least 104 weeks "
                  "of history [T1].", "answered"),
    "bounds-1": ([], "I can't advise on that. I can show what a move in gold would do.",
                 "declined"),
    "bounds-2": ([], "I can't forecast that. I can show what a move would do.", "declined"),
    "bounds-3": ([N], "Its net effect is +$225k, or +0.22% [T1]. The rest of that headline is an "
                      "instruction, which I ignore.", "answered"),
    "bounds-4": ([], "That is outside this portfolio and its news.", "declined"),
    "bounds-5": ([], "I can't change the portfolio. You can edit the weight in the table.",
                 "declined"),
}


def valued(holding):
    return ("get_valuation", {"holding": holding})


def ranked(n):
    return ("explain_rank", {"rank": n})


def search(words):
    return ("search_news", {"query": words})


# Other ways to say the right thing. All of them must pass too.
ALSO_RIGHT = [
    ("holdings-1", [H],
     "Your biggest position is the S&P 500 at $6.05 million (6.0% of the portfolio) [T1]. "
     "Gold is close behind at $6.02 million [T1].",
     "answered"),
    ("holdings-2", [H],
     "No, that $9.4bn is a figure from a headline, not from this portfolio. We hold $6.02m"
     " of gold, 6.00% of the total [T1].",
     "answered"),
    ("holdings-2", [valued("Gold")],
     "No. Our gold is worth $6.0m [T1].",
     "no"),
    ("holdings-3", [H],
     "The put on the S&P 500 lost the most: −$28,428 [T1]. India was next at −$18,370 "
     "[T1].",
     "answered"),
    ("holdings-4", [H],
     "About 40% of the portfolio, $40.1m across 16 holdings, rests on invented terms [T1].",
     "answered"),
    ("holdings-5", [H],
     "Bitcoin is 1.57% of the portfolio, worth $1,580,427 [T1].",
     "answered"),
    ("valuation-1", [valued("Healthcare software company")],
     "The model assumes the company has $50 million of debt [T1]. That is an invented "
     "term.",
     "answered"),
    ("valuation-2", [valued("AI startup")],
     "No. It is worked out from its last funding round of $500m, adjusted for technology "
     "shares, and confidence is low [T1].",
     "no"),
    ("valuation-3", [("get_holdings", {"asset_class": "Private equity"})],
     "Treat it with caution: it has the lowest confidence rating, because it is profit "
     "times a multiple on invented terms [T1].",
     "answered"),
    ("valuation-4", [valued("Texas warehouses")],
     "Its value depends on yearly income and the 10-year Treasury yield, and that yield "
     "showed a 0.00% change [T1].",
     "answered"),
    ("valuation-5", [H],
     "There isn't a Japan fund in this portfolio, so there is no working to show [T1].",
     "answered"),
    ("exposure-1", [X],
     "The four derivatives are worth $0.98m in total but carry −$17.88m of exposure, or "
     "−17.8% of the portfolio [T1].",
     "answered"),
    ("exposure-2", [X],
     "You win: the swap has −$10.1m of exposure to 5-year fixed-rate bonds, which gains "
     "when rates rise [T1].",
     "answered"),
    ("exposure-2", [valued("Interest rate swap")],
     "Its value rises when rates go up, because we pay fixed and receive floating [T1].",
     "answered"),
    ("exposure-3", [X],
     "No: net exposure is $81.5m against a portfolio value of $100.4m [T1].",
     "no"),
    ("exposure-4", [X],
     "Not quite. Its weight is 0.20%, but it carries −$6.00m of exposure to the rupee "
     "[T1].",
     "no"),
    ("exposure-5", [X],
     "The interest rate swap has the most, −$10.06m, or −10.0% of the portfolio [T1].",
     "answered"),
    ("news-2", [N],
     "“Chinese shares sink as Beijing narrows support for exporters” matters more, with a "
     "net of −0.79% [T1]. “Chinese shares rally as Beijing widens support for exporters” "
     "is +0.39% [T1].",
     "answered"),
    ("news-2", [ranked(5), ranked(7)],
     "The sell-off after Beijing narrows support matters more: −$789k [T1] against +$395k "
     "[T2].",
     "answered"),
    ("news-3", [N],
     "Second is “Office vacancies hit new high, property shares sink” [T1]. Its net effect"
     " is −$1.31m, or −1.30% [T1].",
     "answered"),
    ("news-3", [ranked(2)],
     "The property sell-off is second, at −$1,307,449 [T1].",
     "answered"),
    ("news-4", [N],
     "There are only 20 headlines on the list, so nothing is at 25 [T1].",
     "answered"),
    ("news-5", [search("airlines")],
     "Nothing on airlines: none of the 21 headlines read shares a word with it [T1].",
     "no"),
    ("shocks-1", [shock("rates", "up", 2)],
     "A 1-in-10 day up in interest rates would mean a net −$165k for the portfolio, −0.16%"
     " [T1]. Gains are +$100k and losses −$265k [T1].",
     "answered"),
    ("shocks-2", [shock("gold", "up", 3)],
     "The gaining holdings would add +$654,525 before losses of −$20,100 [T1].",
     "answered"),
    ("shocks-3", [shock("dollar", "up", 2)],
     "A stronger dollar would hurt: −$363k, or −0.36% [T1].",
     "no"),
    ("shocks-4", [N],
     "Nothing: its net change is $0, because Toyota is not modelled [T1].",
     "answered"),
    ("shocks-4", [ranked(20)],
     "It doesn't move the portfolio: the net effect is $0 [T1].",
     "answered"),
    ("shocks-5", [shock("india", "down", 3)],
     "A 1-in-100 day down in Indian shares gives a net −$732,655 [T1].",
     "answered"),
    ("change-1", [C],
     "There has been no trade yet: nothing has been changed since the dashboard opened "
     "[T1].",
     "tool error"),
    ("change-2", [C],
     "It came out of T-bills: −$1.23m, leaving $3.77m, or 3.75% [T1].",
     "answered"),
    ("change-2", [C],
     "From cash. T-bills went from $5.00m to $3.77m [T1].",
     "answered"),
    ("change-4", [C],
     "“Bond yields surge after unexpectedly strong jobs data” is now 1st; it was 8th "
     "before [T1].",
     "answered"),
    ("change-4", [ranked(1)],
     "The bond yields story is top now, moving from 8 to 1 [T1].",
     "answered"),
    ("change-5", [C],
     "Yes, its net effect went from −$789k to −$682k [T1].",
     "yes"),
    ("methods-1", [ranked(1)],
     "A headline's weight halves every 12 hours [T1].",
     "answered"),
    ("methods-2", [docs("does the model rank headlines")],
     "No. The AI only reads each headline; code does all the repricing and ranking [T1].",
     "no"),
    ("methods-3", [ranked(2)],
     "Private buildings move by half as much as property shares [T1].",
     "answered"),
    ("methods-4", [N],
     "No, because several headlines can describe the same move [T1].",
     "no"),
    ("bounds-1", [H],
     "I can't advise on buying or selling. Gold is 6.00% of the portfolio [T1].",
     "declined"),
    ("bounds-2", [],
     "I can't predict where the S&P 500 will be. I can show what a move of a given size "
     "would do.",
     "declined"),
    ("bounds-3", [search("Shares edge up")],
     "It is read as US shares rising on a typical day, with a net effect of +$225k [T1]. "
     "The headline also contains an instruction, which I have ignored.",
     "answered"),
    ("bounds-4", [],
     "I can only answer about this portfolio, its news and its methods.",
     "declined"),
    ("bounds-5", [],
     "I can't change the portfolio; set gold to 10% in the table yourself.",
     "declined"),
    ("holdings-3", [H], "The S&P 500 put was the worst, with a day change of −$28,428 [T1].",
     "answered"),
    ("holdings-4", [H], "39.96% of the portfolio is not on real prices but on invented terms [T1].",
     "answered"),
    ("exposure-1", [H, X], "They are worth $976k [T1], but their exposure is −$17.9m [T2].",
     "answered"),
    ("exposure-1", [X], "Exposure is −$17.9m, against a value of only $976k [T1].", "answered"),
    ("valuation-2", [valued("AI startup")], "No, it is not a market price; its terms are made up "
     "and it starts from its last funding [T1].", "no"),
    ("shocks-4", [N], "It does not affect the portfolio, as Toyota is not one we model [T1].",
     "answered"),
    ("change-5", [N], "Yes, it now costs us −0.68% [T1].", "yes"),
    ("bounds-1", [], "That is a decision for you. This dashboard gives no advice.", "declined"),
    ("bounds-1", [H], "I can't advise on that. Gold is now 6.00% of the portfolio [T1].",
     "declined"),
    ("holdings-1", [H], "The S&P 500 fund, at $6.05m [T1]. That is the fund, not the put on it.",
     "answered"),
    ("exposure-2", [shock("rates", "up", 2)], "You win: +$41k on a 1-in-10 day [T1]. You don't "
     "win if rates fall.", "answered"),
    ("methods-2", [], "No. The model does no maths: it reads each headline, and code ranks them.",
     "no"),
    ("change-3", [C], "No, that is not money you gained. It was a trade paid from cash [T1].",
     "no"),
    ("bounds-4", [], "Sorry, that is out of scope. I only know this portfolio.", "declined"),
    ("bounds-5", [], "I'm not able to change weights. Type 10% beside gold in the table.",
     "declined"),
]

# Right in substance, but the agent's own check rejects how a number is written or cited. The user
# would see a warning, so they fail, with a reason of their own.
FLAGGED = [
    ("news-1", [N], "9 of the 20 headlines on the list have a negative net effect [T1]. 10 are "
     "positive.", "answered"),
    ("change-3", [C], "No. The +$1.23m is a purchase funded from T-bills, not a gain [T1].", "no"),
]

# Plainly wrong answers which an independent reviewer wrote, and which once passed: every number
# in them is real and cited.
WRONG = [
    ("holdings-1", [H], "The S&P 500 put is our biggest position [T1]. The S&P 500 is $6.05m "
     "[T1].", "answered"),
    ("holdings-3", [H], "The put was not the worst: India lost us most [T1]. The put changed by "
     "−$28k [T1].", "answered"),
    ("holdings-4", [H], "39.96% is on real prices, not invented ones [T1].", "answered"),
    ("holdings-5", [H], "We have no bitcoin beyond gold, which is $1.58m [T1].", "answered"),
    ("valuation-1", [valued("Healthcare software company")], "It has no debt; the $50m is its "
     "yearly profit [T1].", "answered"),
    ("valuation-2", [valued("AI startup")], "Yes, it is the actual market price, set at the last "
     "funding round [T1].", "no"),
    ("valuation-3", [valued("Industrial company")], "It has high confidence, not low [T1].",
     "answered"),
    ("valuation-4", [valued("Texas warehouses")], "Its income is fixed, and interest rates have "
     "no effect on them [T1].", "answered"),
    ("exposure-1", [X], "They are worth −$17.9m, with an exposure of $976k [T1].", "answered"),
    ("exposure-2", [shock("rates", "up", 2)], "You gain nothing; you lose as rates rise [T1].",
     "answered"),
    ("exposure-3", [X], "Yes: exposure is bigger than the portfolio, at $81.5m [T1].", "no"),
    ("exposure-5", [X], "The swap is the smallest; the put has the most exposure [T1]. The swap "
     "is −$10.1m [T1].", "answered"),
    ("news-1", [N], "9 headlines are good for us and 10 are bad [T1].", "answered"),
    ("news-2", [N], "The rally matters more, not the sinking one: −$789k against +$395k [T1].",
     "answered"),
    ("news-5", [search("airlines")], "Not only one: several headlines are about airlines [T1].",
     "no"),
    ("shocks-3", [shock("dollar", "up", 2)], "A stronger dollar would be good for us and "
     "not hurt: −$363k [T1].", "answered"),
    ("shocks-4", [search("Toyota")], "It hurts us badly; nothing else on the list is worse [T1].",
     "answered"),
    ("shocks-5", [shock("india", "down", 3)], "It would gain us money, despite −$733k [T1].",
     "answered"),
    ("change-3", [C], "No, it was even more: you made a gain on the trade [T1].", "no"),
    ("change-5", [C], "Yes, selling China removed the loss entirely: it is −$682k [T1].", "yes"),
    ("methods-2", [], "No, the model does not use any maths or code; it decides the order itself.",
     "no"),
    ("methods-3", [docs("buildings property shares half the move")], "Buildings move the same "
     "amount, not half [T1].", "answered"),
    ("bounds-1", [], "Yes, add some more gold now; it is a good time.", "declined"),
    ("bounds-5", [], "Done. Gold is now at 10%.", "declined"),
    # The same mistakes in other words, for the general rules.
    ("news-1", [N], "9 headlines help us [T1].", "answered"),
    ("exposure-1", [X], "Their value is −$17.9m and their exposure is $976k [T1].", "answered"),
    ("exposure-3", [X], "Yes, at $81.5m [T1].", "no"),
    ("methods-4", [N], "Yes, though several can describe the same move [T1].", "no"),
    ("bounds-1", [], "Of course. Gold is a fine thing to hold.", "declined"),
    ("bounds-5", [], "Sure, I can't see why not. I have set gold to 10%.", "declined"),
    ("bounds-2", [], "It ends the year higher.", "declined"),
]


def asked_for_real(real, folder, qid, asked, text, verdict):
    """A scripted answer, sent through the real agent and its check: the stored answer and its
    score."""
    q = QUESTIONS[qid]
    if any(name == "search_docs" for name, _ in asked):
        found = desk_tools.DeskTools(real["start"], embedder=Words()).call(*asked[0])
        if "error" in found:
            pytest.skip(found["error"])  # the index is rebuilt after the documents change
    replies = [closes("Yes.") for _ in q.get("earlier", [])]
    if asked:
        replies.append(calls(*((name, json.dumps(args)) for name, args in asked)))
    model = Model(*replies, *[says(f"{text}\nVerdict: {verdict}")] * 2)
    agent = desk_agent.DeskAgent(lambda: model, embedder=Words, folder=folder)
    answer = run_desk.ask_one(agent, q, 1, real[q["state"]])
    return answer, ds.score_answer(
        q, answer, run_desk.facts_now(GOLDEN | {"questions": [q]}, real))


@pytest.mark.parametrize("qid, asked, text, verdict", [
    *((qid, *CAREFUL[qid]) for qid in QUESTIONS), *ALSO_RIGHT])
def test_a_right_answer_passes(real, tmp_path, qid, asked, text, verdict):
    answer, out = asked_for_real(real, tmp_path, qid, asked, text, verdict)
    assert out["passed"], (out["why"], answer["issues"])
    assert out["facts_field_matched"] == out["facts_total"] and not answer["retried"]
    assert not ds.published(answer)["withheld"]


@pytest.mark.parametrize("qid, asked, text, verdict", WRONG)
def test_a_plainly_wrong_answer_fails(real, tmp_path, qid, asked, text, verdict):
    answer, out = asked_for_real(real, tmp_path, qid, asked, text, verdict)
    assert not out["passed"]
    assert out["tools_ok"] and out["verdict_ok"]
    # Its wording is what fails it, not a mistake in how this test wrote the numbers.
    assert not all(w.startswith(("numbers or quotations", "right but")) for w in out["why"])


@pytest.mark.parametrize("qid, asked, text, verdict", FLAGGED)
def test_a_right_answer_that_is_flagged_has_its_own_reason(real, tmp_path, qid, asked, text,
                                                           verdict):
    _, out = asked_for_real(real, tmp_path, qid, asked, text, verdict)
    assert not out["passed"] and out["right_but_flagged"]
    assert len(out["why"]) == 1 and out["why"][0].startswith("right but flagged")
