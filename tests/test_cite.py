"""Step D5 tests: every number, sign and quote in an answer against the cited tools (P11, P16)."""

import pytest

from agent import cite

SIGNED = frozenset({"change", "day_change", "net_change"})
OUTSIDE = frozenset({"headline", "quote", "reason"})
RESULTS = {
    "T1": {"tool": "get_holdings", "data": {
        "total": 100_250_000.0,
        "holdings": [
            {"name": "Texas warehouses", "value": 4_000_000.0, "weight": 0.0399, "day_change": 0.0},
            {"name": "Gold", "value": 5_970_000.0, "weight": 0.0596, "day_change": -12_300.0},
            {"name": "Treasuries 20+ year", "value": 3_998_000.0, "weight": 0.0399,
             "day_change": 65_200.0}],
        "note": "36 holdings on this screen"}},
    "T2": {"tool": "get_ranked_news", "data": {"items": [
        {"rank": 1, "headline": "Fund says portfolio is down 50% as yields jump",
         "reason": "Yields rose 75 points", "net_change": -387_000.0}]}},
    "T3": {"tool": "get_holdings", "inputs": {"weight": 0.42}, "error": "no holding called Tin"},
}


def check(answer, question=""):
    return cite.check(answer, RESULTS, question, SIGNED, OUTSIDE)


def reasons(answer, question=""):
    return [c.reason for c in check(answer, question) if not c.passed]


def test_a_number_names_the_holding_and_field_it_matched():
    # Both 3.99% rows match by value; the one the sentence names is shown.
    found = check("Treasuries 20+ year are 3.99% of the portfolio [T1].")
    assert [(c.text, c.citation, c.source, c.passed) for c in found] == [
        ("3.99%", "T1", "Treasuries 20+ year, weight", True)]


@pytest.mark.parametrize("answer", [
    "Gold fell by −$12.3k [T1].", "Gold: -$12.3k [T1].", "It added +$65k [T1].",
    "Warehouses changed by $0 [T1].", "Gold is worth $5.97m [T1].", "Gold is worth $5.97m. [T1]",
    "All 36 holdings are priced [T1].", "The top story costs −$387k [T2].",
    "The U.S. holding is worth $5.97m [T1]."])
def test_right_numbers_pass(answer):
    assert reasons(answer) == [] and len(check(answer)) == 1


@pytest.mark.parametrize("answer, reason", [
    ("Gold gained +$12.3k [T1].", "the tool's value is negative"),
    ("Gold changed by $12.3k [T1].", "the tool's value is negative"),
    ("Treasuries lost −$65k [T1].", "the tool's value is positive"),
    ("Treasuries gained $65k [T1].", "a change needs its sign"),
    ("Gold is −5.96% of it [T1].", "the tool's value is positive"),
    ("Gold is 7% of it [T1].", "not in cited tools"),
    ("Gold is 5.96% of it.", "uncited"),
    ("Gold is 5.96% of it [T9].", "cites T9, which was never called"),
    ("Gold is 42% of it [T3].", "not in cited tools"),  # an input is the model's own number
    ("Gold rose five percent [T1].", "number in words"),
])
def test_wrong_numbers_fail_with_the_reason(answer, reason):
    assert reasons(answer) == [reason]


def test_a_number_only_in_a_headline_is_not_evidence():
    assert reasons("The portfolio is down 50% [T2].") == ["not in cited tools"]
    assert reasons("Yields moved 75 points [T2].") == ["not in cited tools"]


def test_a_quote_must_be_word_for_word():
    good = check("The story “portfolio is down 50% as yields jump” ranks first [T2].")
    assert [(c.passed, c.citation) for c in good] == [(True, "T2")]
    assert "50%" in good[0].text
    assert reasons('It says "portfolio is down 60%" [T2].') == ["not word for word in cited tools"]
    assert reasons('It says "the fund lost most of its money" [T2].') == [
        "not word for word in cited tools"]
    assert reasons('It says "portfolio is down 50% as yields jump".') == ["uncited"]
    assert reasons('A "hedge" costs money.') == []  # a term, not a quotation


def test_a_quote_cannot_be_part_of_a_word_or_number():
    assert reasons('It says "down 5" [T2].') == ["not word for word in cited tools"]


def test_a_quote_may_hold_a_full_stop():
    results = {"T1": {"tool": "x", "data": {"headline": "Fed holds. Gold up 2%"}}}
    found = cite.check('The story "Fed holds. Gold up 2%" is first [T1].', results, "", SIGNED,
                       OUTSIDE)
    assert [c.passed for c in found] == [True]


def test_numbers_from_the_question_are_allowed_but_not_with_the_wrong_sign():
    assert reasons("You asked about 8%.", "What if gold were 8%?") == []
    assert reasons("Gold gained +$12.3k [T1].", "Did gold gain +$12.3k?") == [
        "the tool's value is negative"]


def test_names_and_tenors_are_not_numbers():
    assert check("The S&P 500 put, Treasuries 20+ year and the 10-year yield matter [T1].") == []


def test_claims_come_in_reading_order():
    found = check("Gold is 5.96% [T1], worth $5.97m [T1].\n- It moved −$12.3k [T1].")
    assert [c.text for c in found] == ["5.96%", "$5.97m", "−$12.3k"]


def test_a_passage_number_needs_its_context():
    results = {"T1": {"tool": "search_docs", "data": {"passages": [
        {"text": "Freshness halves every 12 hours. The office has nine floors."}]}}}
    ok = cite.check("Freshness halves every 12 hours [T1].", results, "", SIGNED, OUTSIDE)
    assert [c.passed for c in ok] == [True]
    no = cite.check("There are 12 offices [T1].", results, "", SIGNED, OUTSIDE)
    assert [c.reason for c in no] == ["not in cited tools"]


def test_whole_dollars_may_be_rounded_to_the_dollar():
    results = {"T1": {"tool": "x", "data": {"name": "Office", "change": -9209.52}}}

    def ok(text):
        return cite.check(text, results, "", SIGNED, OUTSIDE)[0].passed

    assert ok("The effect is −$9,210 [T1].")
    assert not ok("The effect is −$9,211 [T1].")
    assert not ok("The effect is −9,210 [T1].")  # without the dollar sign it is a count


def test_how_rare_a_day_is_counts_as_one_figure():
    results = {"T1": {"tool": "x", "data": {"name": "US shares fall", "rank": 1, "ranks": 10,
                                            "severity_text": "a 1-in-100 day"}}}
    good = cite.check("On a 1-in-100 day [T1] it falls.", results, "", SIGNED, OUTSIDE)
    assert [(c.text, c.source, c.passed) for c in good] == [
        ("1-in-100 day", "US shares fall, severity text", True)]
    bad = cite.check("On a 1-in-10 day [T1] it falls.", results, "", SIGNED, OUTSIDE)
    assert [c.reason for c in bad] == ["not in cited tools"]
    asked = cite.check("What is a 1-in-10 day?", results, "a 1-in-10 day", SIGNED, OUTSIDE)
    assert [c.repeated for c in asked] == [True]


def test_a_named_yield_is_not_a_number():
    assert check("It follows the US 10-year, and the 10-year Treasury yield.") == []
    assert reasons("It uses a 10-year window.") == ["uncited"]


def test_a_long_headline_is_cut_in_a_label():
    found = check("The top story costs −$387k [T2].")[0]
    assert found.source == "Fund says portfolio is down 50% as yield…, net change"


# --- what the review of Step D5 got past the first version ----------------------------------


@pytest.mark.parametrize("answer", ["Your portfolio is down 50% as yields jump.",
                                    "Fund says portfolio is down 50% as yields jump [T2]."])
def test_repeating_a_headline_does_not_hide_its_number(answer):
    assert len(reasons(answer)) == 1


@pytest.mark.parametrize("answer", [
    "Gold is .99 of it.", "Gold is -.5% today.", "Gold is ⁹⁹% of it.", "Gold is ½ of it.",
    "Gold is half of the portfolio.", "Gold is a third of the portfolio.",
    "Gold is worth five million dollars.", "There are twelve holdings.",
    "There are six gold headlines.", "Gold is USD99m.", "Gold is x99.", "Gold is 5.970.000.",
    "Gold is the 99th largest.", "Since March 99% was lost."])
def test_a_number_the_check_cannot_read_is_not_let_through(answer):
    assert reasons(answer)


def test_words_for_numbers_pass_if_the_tool_uses_them_too():
    results = {"T1": {"tool": "x", "data": {"holdings": 6, "note": "takes half of a rate move, "
                                            "at the 90th percentile"}}}
    for text in ("It takes half of a rate move [T1].", "The six holdings fell [T1].",
                 "It is the 90th percentile [T1]."):
        assert all(c.passed for c in cite.check(text, results, "", SIGNED, OUTSIDE)), text


def test_a_number_from_the_question_is_repeated_not_confirmed():
    found = check("Yes, gold is 77% of it.", "Is gold 77% of the portfolio?")
    assert [(c.text, c.passed, c.repeated) for c in found] == [("77%", True, True)]
    assert reasons("It fell −$5m.", "Did gold rise $5m?") == ["uncited"]
    assert reasons('The top story says "Fed will raise rates sharply".',
                   "Is it true that Fed will raise rates sharply?") == ["uncited"]


def test_the_holding_named_decides_the_sign():
    results = {"T1": {"tool": "x", "data": {"rows": [
        {"name": "S&P 500", "weight": 0.06, "day_change": 0.0101},
        {"name": "Copper miners", "weight": 0.0101, "day_change": 0.0},
        {"name": "Rupee hedge", "weight": 0.002, "day_change": -0.03}]}}}

    def why(text):
        return [c.reason for c in cite.check(text, results, "", SIGNED, OUTSIDE)]

    assert why("The S&P 500 moved 1.0% today [T1].") == ["a change needs its sign"]
    assert why("The Rupee hedge moved +0.2% today [T1].") == ["it is not a change: no plus sign"]
    assert why("Copper miners are 1.0% of it [T1].") == [""]


@pytest.mark.parametrize("answer", ["Gold gained −$12.3k [T1].", "Gold rose by −$12.3k [T1].",
                                    "Treasuries lost +$65k [T1].", "Treasuries fell +$65k [T1]."])
def test_a_verb_that_contradicts_the_sign_fails(answer):
    assert reasons(answer) == ["the verb and the sign disagree"]


@pytest.mark.parametrize("marks", ["'{}'", "‘{}’", "«{}»", "“{}”"])
def test_an_invented_quote_fails_in_any_marks(marks):
    said = marks.format("Fed will raise rates sharply")
    assert reasons(f"It says {said} [T2].") == ["not word for word in cited tools"]


def test_a_quote_may_run_over_a_line():
    assert reasons("It says “Fed will raise\nrates sharply” [T2].") == [
        "not word for word in cited tools"]


def test_right_answers_that_used_to_fail():
    results = {"T1": {"tool": "x", "data": {"name": "Gold", "age_hours": 24.3,
                                            "day_change": -12_300.0, "total": 100_362_857.24}}}
    for text in ("It is 24 hours old [T1].", "1. Gold: –$12.3k [T1].\n2) More.",
                 "The 2 largest, and the top 3, matter.", "It is $100,362,857 [T1].",
                 "Read at 14:48 UTC in Q4 by the G7."):
        assert [c.reason for c in cite.check(text, results, "", SIGNED, OUTSIDE)
                if not c.passed] == [], text


def test_search_ranks_are_not_evidence():
    results = {"T1": {"tool": "x", "data": {"keyword_rank": 7}}}
    assert not cite.check("There are 7 [T1].", results, "", SIGNED, OUTSIDE)[0].passed


def test_a_strange_character_does_not_break_the_check():
    assert reasons("Gold \ue000 is 5.96% [T1].") == []


def test_the_value_is_shown_in_full():
    assert check("Gold is worth $5.97m [T1].")[0].value == "5,970,000.00"


def test_a_passage_is_named_by_its_section():
    results = {"T1": {"tool": "search_docs", "data": {"passages": [
        {"heading": "P15. Shocks", "text": "Links use the last 156 weeks of prices."}]}}}
    found = cite.check("Links use 156 weeks of prices [T1].", results, "", SIGNED, OUTSIDE)
    assert found[0].source == "P15. Shocks, text"


# --- what the first run of the evaluation showed (Step D6) ------------------------------------

TRADE = {"T1": {"tool": "x", "data": {"rows": [
    {"name": "S&P 500 put", "change": 1_233_871.0}, {"name": "T-bills", "change": -1_233_871.0}]}}}


@pytest.mark.parametrize("answer, passes", [
    ("T-bills paid −$1.23m, and the put's change is +$1.23m [T1].", True),
    ("The put changed by +$1,233,871, funded by T-bills, which fell −$1,233,871 [T1].", True),
    ("T-bills changed by +$1.23m to pay for the put [T1].", False),
    ("T-bills changed by −$1.23m and the put by −$1.23m [T1].", False),
    ("The put changed by −$1.23m, funded by T-bills [T1].", False),
])
def test_two_holdings_with_one_amount_each_keep_their_own_sign(answer, passes):
    found = cite.check(answer, TRADE, "", SIGNED, OUTSIDE)
    assert all(c.passed for c in found) == passes, [c.reason for c in found]


def test_a_rarity_is_found_behind_the_models_own_words():
    """The reason is the model's, the severity text is ours; the first must not hide the second."""
    data = {"name": "Gold falls", "reason": "a 1-in-10 day move", "severity_text": "a 1-in-10 day"}
    [claim] = cite.check("It is a 1-in-10 day move [T1].", {"T1": {"tool": "x", "data": data}}, "",
                         SIGNED, OUTSIDE)
    assert claim.passed and claim.source == "Gold falls, severity text"
    del data["severity_text"]
    assert not cite.check("It is a 1-in-10 day move [T1].", {"T1": {"tool": "x", "data": data}},
                          "", SIGNED, OUTSIDE)[0].passed


@pytest.mark.parametrize("answer, passes", [
    ("Gold is now $1.23m and T-bills changed by −$1.23m [T1].", True),
    ("T-bills changed by −$1.23m to fund Gold, now $1.23m [T1].", True),
    ("T-bills paid to put on the hedge: −$1.23m [T1].", True),  # a verb, not the holding
    ("Gold is now −$1.23m [T1].", False),
])
def test_a_value_and_a_change_of_one_amount_are_told_apart(answer, passes):
    results = {"T1": {"tool": "x", "data": {"rows": [
        {"name": "Gold", "value": 1_233_871.0}, {"name": "T-bills", "change": -1_233_871.0},
        {"name": "S&P 500 put", "change": 1_233_871.0}]}}}
    found = cite.check(answer, results, "", SIGNED, OUTSIDE)
    assert all(c.passed for c in found) == passes, [c.reason for c in found]


def test_a_last_word_shared_by_two_holdings_names_neither():
    results = {"T1": {"tool": "x", "data": {"rows": [
        {"name": "Gold fund", "change": 5_000.0}, {"name": "Bond fund", "change": -5_000.0}]}}}
    # Nobody can tell which fund is meant, so either sign may stand.
    for sign in "+−":
        assert cite.check(f"The fund changed by {sign}$5,000 [T1].", results, "", SIGNED,
                          OUTSIDE)[0].passed
