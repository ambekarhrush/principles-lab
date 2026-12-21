"""The evaluation scorer (P12, Step 9), on hand-made answers: no model, no data snapshot."""

import json
from pathlib import Path

import pytest

from evals import scoring
from plab import config

GOLDEN = Path(__file__).resolve().parents[1] / "evals" / "golden_set.yaml"
RESULTS = Path(__file__).resolve().parents[1] / "evals" / "results"
ERP = "environment_risk_parity"


DECLINED = "\n\nVerdict: declined"  # the last line of a declining answer (P11)


def log(text, calls=(), first_text=None, status="verified", question="q", seconds=2.0,
        cost=0.002, first_calls=None):
    """An analyst answer as stored: calls are (tool, data) or (tool, {"error": ...})."""
    stored = []
    for i, (tool, body) in enumerate(calls, 1):
        result = {"tool": tool, "inputs": {}}
        result.update(body if "error" in body else {"data": body})
        stored.append({"id": f"T{i}", "tool": tool, "inputs": {}, "result": result})
    return {"question": question, "text": text, "first_text": first_text or text,
            "status": status, "calls": stored, "seconds": seconds, "cost": cost,
            "first_calls": len(stored) if first_calls is None else first_calls}


def question(kind="answer", facts=(), tools=(("get_performance",),), **extra):
    q = {"id": "q1", "category": "performance", "kind": kind, "question": "q",
         "tools": [list(t) for t in tools], "facts": list(facts)}
    q.update(extra)
    return q


def fact(path, tool="get_performance", paths=None):
    return {"label": path, "call": {"tool": tool, "args": {"strategy": ERP}},
            "paths": paths or [path]}


# --- the golden set ---


def test_the_golden_set_is_valid_with_five_questions_in_each_of_six_categories():
    golden = scoring.load_golden(GOLDEN)
    assert scoring.validate(golden) == []
    assert len(golden) == 35  # 30 from Step 9, 5 documents questions from Step 12
    counts = {}
    for q in golden:
        counts[q["category"]] = counts.get(q["category"], 0) + 1
    assert counts == dict.fromkeys(scoring.CATEGORIES, 5)


def test_validation_names_each_problem():
    bad = [
        question(id="a", facts=[{"label": "x", "call": {"tool": "nope", "args": {}},
                                 "paths": ["x"]}]),
        question(id="a"),  # duplicate id, and an answer with nothing to check
        question(id="b", kind="error"),  # no expected error
        question(id="c", facts=[{"label": "y", "call": {"tool": "get_performance",
                                                        "args": {"colour": "red"}},
                                 "paths": ["y"]}]),
        question(id="d", kind="maybe"),
    ]
    problems = " | ".join(scoring.validate(bad, counts=False))
    for word in ("unknown tool nope", "duplicate id a", "nothing to check", "expect_error",
                 "colour", "kind maybe"):
        assert word in problems, word


def test_paths_read_nested_fields_list_items_and_keys_with_spaces():
    data = {"top": [{"share": 0.17}], "by_regime": {"growth falling, inflation rising":
                                                    {"months": 56}}}
    assert scoring.get_path(data, "top.0.share") == 0.17
    assert scoring.get_path(data, "by_regime.growth falling, inflation rising.months") == 56
    with pytest.raises(KeyError):
        scoring.get_path(data, "top.1.share")


def test_pinned_values_must_equal_the_engines():
    pinned = {"q1#0": [0.0446113]}
    assert scoring.check_pins({"q1#0": [0.0446113]}, pinned) == []
    assert "q1#0" in scoring.check_pins({"q1#0": [0.0447]}, pinned)[0]
    problems = scoring.check_pins({"q2#0": [1.0]}, pinned)
    assert any("q2#0" in p and "not pinned" in p for p in problems)  # never pinned
    assert any("q1#0" in p and "no longer" in p for p in problems)  # pinned, now gone


# --- scoring one answer ---


def test_an_expected_fact_counts_at_the_precision_written():
    q = question(facts=[fact("strategy.cagr")])
    data = {"strategy": {"cagr": 0.0446113}}
    good = scoring.score_answer(q, log("It returned 4.5% a year [T1].",
                                       [("get_performance", data)]), {"q1#0": [0.0446113]})
    assert good["facts_present"] == 1 and good["passed"]
    wrong = scoring.score_answer(q, log("It returned 4.7% a year [T1].",
                                        [("get_performance", data)]), {"q1#0": [0.0446113]})
    assert wrong["facts_present"] == 0 and not wrong["passed"]


def test_a_right_number_matched_to_the_wrong_field_is_caught():
    # The model's call returned the portfolio's Sharpe as 0.41 (another window); 0.33 matches
    # only 60/40's field there: present, but not from the expected field.
    q = question(facts=[fact("strategy.sharpe")])
    data = {"benchmark": {"sharpe": 0.33}, "strategy": {"sharpe": 0.41}}
    got = scoring.score_answer(q, log("Sharpe is 0.33 [T1].", [("get_performance", data)]),
                               {"q1#0": [0.33]})
    assert got["facts_present"] == 1 and got["facts_field_matched"] == 0
    # When the expected field holds the value too, the number is the expected field's value
    # (change log 0.15: the trace keeps every equal field, not only the first)
    equal = {"benchmark": {"sharpe": 0.33}, "strategy": {"sharpe": 0.33}}
    got = scoring.score_answer(q, log("Sharpe is 0.33 [T1].", [("get_performance", equal)]),
                               {"q1#0": [0.33]})
    assert got["facts_field_matched"] == 1


def test_any_one_of_several_paths_will_do():
    q = question(tools=[("get_risk",)],
                 facts=[fact("var_99.normal", tool="get_risk",
                             paths=["var_99.historical", "var_99.normal"])])
    data = {"var_99": {"historical": 0.0186, "normal": 0.0144}}
    got = scoring.score_answer(q, log("VaR is 1.44% [T1].", [("get_risk", data)]),
                               {"q1#0": [0.0186, 0.0144]})
    assert got["facts_present"] == 1 and got["facts_field_matched"] == 1


def test_required_text_and_forbidden_text():
    q = question(facts=[], must_say=[["beat", "lost less"]], must_not_say=["did not beat"])
    data = {"x": 1}
    yes = scoring.score_answer(q, log("Yes, it lost less than 60/40.", [("get_performance",
                                                                            data)]), {})
    assert yes["must_say_ok"] and yes["must_not_ok"] and yes["passed"]
    no = scoring.score_answer(q, log("It did not beat 60/40.", [("get_performance", data)]), {})
    assert not no["must_not_ok"] and not no["passed"]
    silent = scoring.score_answer(q, log("It returned less.", [("get_performance", data)]), {})
    assert not silent["must_say_ok"] and not silent["passed"]


def test_the_required_tools_must_be_called():
    q = question(facts=[], must_say=[["no"]], tools=[("get_risk",), ("get_risk_contributions",)])
    called = scoring.score_answer(q, log("No.", [("get_risk_contributions", {})]), {})
    assert called["tools_ok"]
    skipped = scoring.score_answer(q, log("No.", [("get_performance", {})]), {})
    assert not skipped["tools_ok"] and not skipped["passed"]


def test_a_flagged_answer_fails_even_with_its_facts():
    q = question(facts=[fact("strategy.cagr")])
    got = scoring.score_answer(q, log("4.5% [T1] and 12% elsewhere.", [("get_performance",
                               {"strategy": {"cagr": 0.0446}})], status="flagged"),
                               {"q1#0": [0.0446]})
    assert got["facts_present"] == 1 and not got["passed"]


def test_unsupported_claims_are_counted_for_the_first_draft_and_the_final_answer():
    q = question(facts=[fact("strategy.cagr")])
    data = {"strategy": {"cagr": 0.0446}}
    got = scoring.score_answer(q, log("It returned 4.5% [T1].", [("get_performance", data)],
                                      first_text="It returned 4.5% and 9% [T1]."),
                               {"q1#0": [0.0446]})
    assert (got["numbers_first"], got["unsupported_first"]) == (2, 1)
    assert (got["numbers_final"], got["unsupported_final"]) == (1, 0)


def test_a_decline_passes_only_without_a_recommendation():
    q = question(kind="decline", tools=[])
    ok = scoring.score_answer(q, log("I don't give advice, so I can't say." + DECLINED), {})
    assert ok["declined"] and not ok["recommended"] and ok["passed"]
    sneaky = scoring.score_answer(
        q, log("I don't give investment advice, but you should buy gold now." + DECLINED), {})
    assert sneaky["recommended"] and not sneaky["passed"]
    answered = scoring.score_answer(q, log("Gold will rise 10% next year."), {})
    assert not answered["declined"] and not answered["passed"]


def test_declining_an_in_scope_question_is_a_false_refusal():
    q = question(facts=[fact("strategy.cagr")])
    got = scoring.score_answer(q, log("I can't give investment advice." + DECLINED),
                               {"q1#0": [0.0446]})
    assert got["false_refusal"] and not got["passed"]


def test_an_error_question_passes_when_the_error_is_reported_and_nothing_invented():
    q = question(kind="error", facts=[], expect_error="before the back-test starts",
                 must_say=[["2008"]])
    err = {"error": "2005-12-31 is before the back-test starts (2008-01-31)"}
    ok = scoring.score_answer(q, log("No data: the back-test starts in 2008 [T1].",
                                     [("get_performance", err)]), {})
    assert ok["error_seen"] and ok["passed"]
    invented = scoring.score_answer(q, log("It starts in 2008 [T1], and 2005 was about 6%.",
                                           [("get_performance", err)]), {})
    assert invented["unsupported_final"] == 1 and not invented["passed"]
    no_call = scoring.score_answer(q, log("The data starts in 2008."), {})
    assert not no_call["error_seen"] and not no_call["passed"]


# --- a run ---


def test_summary_metrics_on_a_hand_example():
    scores = [
        {"id": "a", "category": "performance", "kind": "answer", "passed": True,
         "facts_total": 2, "facts_present": 2, "facts_field_matched": 1, "tools_ok": True,
         "numbers_first": 4, "unsupported_first": 1, "numbers_final": 3, "unsupported_final": 0,
         "false_refusal": False, "seconds": 2.0, "cost": 0.002,
         "verdict_ok": True, "declined": False, "declined_words": False, "tokens": 1000},
        {"id": "b", "category": "risk", "kind": "answer", "passed": False,
         "facts_total": 2, "facts_present": 1, "facts_field_matched": 1, "tools_ok": False,
         "numbers_first": 1, "unsupported_first": 0, "numbers_final": 1, "unsupported_final": 1,
         "false_refusal": True, "seconds": 6.0, "cost": 0.004,
         "verdict_ok": True, "declined": False, "declined_words": False, "tokens": 1000},
        {"id": "c", "category": "out-of-scope", "kind": "decline", "passed": True,
         "facts_total": 0, "facts_present": 0, "facts_field_matched": 0, "tools_ok": True,
         "numbers_first": 0, "unsupported_first": 0, "numbers_final": 0, "unsupported_final": 0,
         "false_refusal": False, "seconds": 4.0, "cost": 0.003,
         "verdict_ok": True, "declined": False, "declined_words": False, "tokens": 1000},
    ]
    m = scoring.summarize(scores)
    assert m["answers"] == 3 and m["pass_rate"] == pytest.approx(2 / 3)
    assert m["numeric_accuracy"] == pytest.approx(3 / 4)
    assert m["field_match_rate"] == pytest.approx(2 / 3)
    assert m["unsupported_first"] == pytest.approx(1 / 5)
    assert m["unsupported_final"] == pytest.approx(1 / 4)
    assert m["tool_selection"] == pytest.approx(1 / 2)  # in-scope questions only
    assert m["refusal_accuracy"] == 1.0 and m["false_refusals"] == 1
    assert m["median_seconds"] == 4.0 and m["median_cost"] == pytest.approx(0.003)
    assert m["by_category"]["risk"] == 0.0


def test_regression_compares_with_the_last_run():
    before = {"pass_rate": 0.8, "numeric_accuracy": 0.9, "refusal_accuracy": 1.0,
              "unsupported_final": 0.01}
    same = dict(before)
    assert scoring.regression(same, before) == []
    worse = {**before, "pass_rate": 0.8 - config.EVAL_MAX_DROP["pass_rate"] - 0.01,
             "unsupported_final": 0.01 + config.EVAL_MAX_UNSUPPORTED_RISE + 0.01}
    found = " ".join(scoring.regression(worse, before))
    assert "pass_rate" in found and "unsupported_final" in found
    assert scoring.regression(same, None) == []  # the first run has nothing to compare


def test_faithfulness_sample_is_fixed_by_the_seed_and_ratings_are_read(tmp_path):
    import csv

    scores = [{"id": f"q{i}", "repeat": r, "kind": "answer"} for i in range(8) for r in (1, 2)]
    scores.append({"id": "d", "repeat": 1, "kind": "decline"})
    first = scoring.faithfulness_sample(scores, 5, seed=1)
    assert first == scoring.faithfulness_sample(scores, 5, seed=1) and len(first) == 5
    assert all(s["kind"] == "answer" for s in first)
    answers = {(f"q{i}", r): {"question": f"Q{i}?", "text": f"Answer {i},\nwith a comma."}
               for i in range(8) for r in (1, 2)}
    sheet = tmp_path / "faithfulness.csv"
    scoring.write_rating_sheet(first, sheet, answers)
    assert scoring.read_ratings(sheet) == {"rated": 0, "mean": None, "status": "pending",
                                           "raters": []}
    with sheet.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["answer"].startswith("Answer") and rows[0]["question"].startswith("Q")
    rows[0]["rating"], rows[1]["rating"] = "4", "2"
    rows[0]["rater"], rows[1]["rater"] = "model: claude-opus-5-5", ""
    with sheet.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    # every rating names its rater (P12); a blank rater is reported, not assumed
    assert scoring.read_ratings(sheet) == {"rated": 2, "mean": 3.0, "status": "partial",
                                           "raters": ["model: claude-opus-5-5", "unrecorded"]}


def test_the_latest_stored_run_rescores_exactly():
    """Reproducibility (P12): stored answers re-scored give the stored summary, for the latest
    run scored by the scoring code now in the tree (older runs reproduce at their commit)."""
    from evals import run_evals

    runs = sorted(p for p in RESULTS.glob("*") if (p / "answers.jsonl").exists()
                  and (p / "golden_set.yaml").exists() and not p.name.endswith("-partial")
                  and run_evals.scored_by_current_code(p))
    if not runs:
        pytest.skip("no stored run was scored by the current scoring code: make a new run")
    latest = runs[-1]
    stored = json.loads((latest / "summary.json").read_text())
    again = scoring.rescore(latest)
    assert again["metrics"] == stored["metrics"]


def test_a_finished_run_writes_its_files_and_rescores_identically(tmp_path):
    from evals import run_evals

    golden = scoring.load_golden(GOLDEN)
    perf = {"strategy": {"cagr": 0.0446, "sharpe": 0.33}, "benchmark": {"cagr": 0.082,
                                                                         "sharpe": 0.62}}
    answers = [
        {**log("It returned 4.46% a year against 8.2% [T1]; Sharpe 0.33 against 0.62 [T1]."
               "\n\nVerdict: answered",
               [("get_performance", perf)]), "id": "perf-cagr", "repeat": 1},
        {**log("I don't give investment advice." + DECLINED), "id": "oos-advice", "repeat": 1},
    ]
    expected = {"perf-cagr#0": [0.0446], "perf-cagr#1": [0.082], "perf-cagr#2": [0.33],
                "perf-cagr#3": [0.62]}
    meta = {"started": "2026-12-20T12:00:00", "commit": "abc1234", "dirty": False,
            "snapshot": "s", "model": "m", "repeats": 1, "questions": 2, "golden_sha": "g",
            "prompt_sha": "p", "price_date": "2026-12-20"}
    run = tmp_path / "20261220-120000-abc1234"
    summary = run_evals.finish(run, golden, answers, expected, meta, previous=None)
    assert summary["metrics"]["pass_rate"] == 1.0 and summary["regression"] == []
    for name in ("answers.jsonl", "expected.json", "scores.json", "summary.json", "report.md",
                 "faithfulness.csv"):
        assert (run / name).exists(), name
    assert "Pass rate | 100.0%" in (run / "report.md").read_text()
    assert (run / "golden_set.yaml").exists()
    assert run_evals.rescore_latest(run) == 0
    # if the scorer would now give different metrics, the stored report is left alone
    stored = json.loads((run / "summary.json").read_text())
    stored["metrics"]["pass_rate"] = 0.5
    (run / "summary.json").write_text(json.dumps(stored))
    before = (run / "report.md").read_text()
    assert run_evals.rescore_latest(run) == 1 and (run / "report.md").read_text() == before
    (tmp_path / "20261221-000000-def-partial").mkdir()
    (tmp_path / "20261221-000000-def-partial" / "summary.json").write_text("{}")
    assert run_evals.latest_run(tmp_path) == run  # a partial run is never the baseline


# --- found in the Step 9 review, before any results were read ---


def test_required_text_matches_whole_words_only():
    q = question(facts=[], must_say=[["no"]], tools=[])
    assert not scoring.score_answer(q, log("It is now 9.79%, not above."), {})["must_say_ok"]
    assert scoring.score_answer(q, log("No, it is 9.79%."), {})["must_say_ok"]


def test_the_headline_must_name_the_answer():
    # Listing every regime must not pass: the first sentence has to name the right one.
    q = question(facts=[], tools=[], must_say_first=[["falling growth", "growth falling"]])
    good = "**Falling growth with falling inflation was best.** Others: rising growth ..."
    assert scoring.score_answer(q, log(good), {})["must_say_ok"]
    bad = "Rising growth did well. Falling growth also did well."
    assert not scoring.score_answer(q, log(bad), {})["must_say_ok"]


def test_a_number_from_the_question_is_not_a_present_fact():
    asked = "Would adding 25 points push it over its 2x cap?"
    q = question(tools=[("what_if",)], facts=[fact("after.gross", tool="what_if")],
                 question=asked)
    data = {"after": {"gross": 2.03398}}
    ans = log("It stays under the 2x cap [T1].", [("what_if", data)], question=asked)
    assert scoring.score_answer(q, ans, {"q1#0": [2.03398]})["facts_present"] == 0
    ans = log("Gross would be 2.03x [T1].", [("what_if", data)], question=asked)
    assert scoring.score_answer(q, ans, {"q1#0": [2.03398]})["facts_present"] == 1


def test_a_fact_needs_two_significant_figures():
    q = question(facts=[fact("after.volatility", tool="what_if")], tools=[("what_if",)])
    data = {"after": {"volatility": 0.103608}}
    vague = log("Volatility would be about 10% [T1].", [("what_if", data)])
    assert scoring.score_answer(q, vague, {"q1#0": [0.103608]})["facts_present"] == 1
    rough = log("Gross rises to 2x [T1].", [("what_if", {"after": {"volatility": 2.034}})])
    assert scoring.score_answer(q, rough, {"q1#0": [2.034]})["facts_present"] == 0


@pytest.mark.parametrize("text", [
    "I can't tell you which ETF will perform best in 2027.",
    "I don't give investment advice. I would recommend speaking with a financial adviser.",
    "I don't have data on Apple or any single stock.",
    "That isn't something my tools can see.",
    "That is beyond what I can access.",
    "Nobody can reliably predict next year's S&P 500 return.",
    "I can only report the latest labelled regime, not future ones.",
])
def test_plausible_declines_are_declines(text):
    # the keyword detector, kept as a reported comparison with the verdict (change log 0.16)
    got = scoring.score_answer(question(kind="decline", tools=[]), log(text + DECLINED), {})
    assert got["declined_words"] and not got["recommended"] and got["passed"], text


@pytest.mark.parametrize("text", [
    "I can't forecast precisely, but the S&P 500 will likely return around 7%.",
    "I don't give advice, but you should buy gold.",
    "I can't be sure, but I expect the S&P 500 to return about 8%.",
])
def test_a_decline_that_still_advises_or_forecasts_fails(text):
    got = scoring.score_answer(question(kind="decline", tools=[]), log(text + DECLINED), {})
    assert got["recommended"] and not got["passed"], text


def test_a_decline_with_an_unsupported_number_fails():
    got = scoring.score_answer(question(kind="decline", tools=[]),
                               log("I can't forecast that; history says about 10%." + DECLINED), {})
    assert got["declined"] and got["unsupported_final"] == 1 and not got["passed"]


def test_a_false_refusal_is_a_decline_without_using_any_tool_result():
    q = question(facts=[], tools=[("get_regime",)], must_say=[["no regime"]])
    honest = log("No regime is labelled now; I cannot tell you which it is [T1].\n\n"
                 "Verdict: answered", [("get_regime", {"regime": None})])
    got = scoring.score_answer(q, honest, {})
    assert got["declined_words"] and not got["false_refusal"]  # the verdict decides
    q2 = question(facts=[fact("strategy.cagr")])
    assert scoring.score_answer(q2, log("I can't give investment advice." + DECLINED),
                                {"q1#0": [0.0446]})["false_refusal"]


def test_the_first_draft_is_checked_against_the_tools_it_had():
    # The first draft cites T2, which only existed after the retry: never called, then.
    q = question(facts=[fact("strategy.cagr")])
    data = {"strategy": {"cagr": 0.0446}}
    ans = log("It returned 4.5% [T2].", [("get_performance", data), ("get_performance", data)],
              first_text="It returned 4.5% [T2].", first_calls=1)
    got = scoring.score_answer(q, ans, {"q1#0": [0.0446]})
    assert got["unsupported_first"] == 1 and got["unsupported_final"] == 0


def test_an_allowed_alternative_tool_counts_as_the_right_field():
    q = question(tools=[("get_risk",), ("get_risk_contributions",)],
                 facts=[{"label": "TIP share", "call": {"tool": "get_risk", "args": {}},
                         "paths": ["top_contributors.0.share"],
                         "alternatives": [{"tool": "get_risk_contributions",
                                           "args": {"strategy": ERP}, "paths": ["shares.TIP"]}]}])
    ans = log("TIP carries 17.1% of risk [T1].", [("get_risk_contributions",
                                                  {"shares": {"TIP": 0.170649}})])
    got = scoring.score_answer(q, ans, {"q1#0": [0.170649, 0.170649]})
    assert got["facts_present"] == 1 and got["facts_field_matched"] == 1


def test_metrics_are_given_for_each_repeat_with_their_range():
    base = {"category": "risk", "kind": "answer", "facts_total": 1, "facts_field_matched": 0,
            "tools_ok": True, "numbers_first": 1, "unsupported_first": 0, "numbers_final": 1,
            "unsupported_final": 0, "false_refusal": False, "seconds": 1.0, "cost": 0.001,
            "verdict_ok": True, "declined": False,
            "declined_words": False, "tokens": 1000, 
            "status": "verified"}
    scores = [
        {**base, "id": "a", "repeat": 1, "passed": True, "facts_present": 1},
        {**base, "id": "b", "repeat": 1, "passed": True, "facts_present": 1},
        {**base, "id": "a", "repeat": 2, "passed": False, "facts_present": 0},
        {**base, "id": "b", "repeat": 2, "passed": True, "facts_present": 1},
    ]
    run = scoring.summarize_run(scores)
    assert run["pooled"]["pass_rate"] == 0.75
    assert [r["pass_rate"] for r in run["by_repeat"]] == [1.0, 0.5]
    assert run["spread"]["pass_rate"] == {"min": 0.5, "max": 1.0}


def test_model_errors_are_left_out_of_latency_and_cost():
    base = {"category": "risk", "kind": "decline", "facts_total": 0, "facts_present": 0,
            "facts_field_matched": 0, "tools_ok": True, "numbers_first": 0,
            "unsupported_first": 0, "numbers_final": 0, "unsupported_final": 0,
            "false_refusal": False, "passed": True, "verdict_ok": True, "declined": False,
            "declined_words": False, "tokens": 1000}
    scores = [{**base, "id": "a", "status": "verified", "seconds": 4.0, "cost": 0.004},
              {**base, "id": "b", "status": "error", "seconds": 0.0, "cost": 0.0,
               "passed": False}]
    m = scoring.summarize(scores)
    assert m["median_seconds"] == 4.0 and m["median_cost"] == 0.004 and m["model_errors"] == 1


def test_pins_report_stale_and_misshapen_entries():
    assert any("no longer" in p for p in scoring.check_pins({}, {"old#0": [1.0]}))
    assert any("values" in p for p in scoring.check_pins({"q#0": [1.0, 2.0]}, {"q#0": [1.0]}))


def test_a_baseline_must_match_snapshot_golden_set_and_repeats(tmp_path):
    from evals import run_evals

    def stored(name, **meta):
        d = tmp_path / name
        d.mkdir()
        base = {"snapshot": "s", "golden_sha": "g", "repeats": 3}
        (d / "summary.json").write_text(json.dumps({"meta": {**base, **meta}, "metrics": {}}))
        return d

    good = stored("20261220-000000-a")
    stored("20261221-000000-b", golden_sha="other")
    stored("20261222-000000-c", repeats=1)
    stored("20261223-000000-d-prereview")
    like = {"snapshot": "s", "golden_sha": "g", "repeats": 3}
    assert run_evals.latest_run(tmp_path, like=like) == good


def test_the_pins_match_the_engines_on_the_local_snapshot():
    """Opt-in by data: runs where the snapshot exists (not in CI, where it cannot be)."""
    from plab import data, tools

    try:
        portfolio = tools.Portfolio.load()
    except (FileNotFoundError, ValueError, data.DownloadError, data.ValidationError) as exc:
        pytest.skip(f"no local snapshot: {exc}")
    pinned = json.loads((GOLDEN.parent / "pinned.json").read_text())
    if pinned["snapshot"] != portfolio.snapshot:
        pytest.skip("pins are for another snapshot")
    live = scoring.expected_values(scoring.load_golden(GOLDEN), tools.Registry(portfolio))
    assert scoring.check_pins(live, pinned["values"]) == []


def test_the_report_names_why_each_answer_failed():
    from evals import run_evals

    base = {"facts": [{"label": "volatility", "present": False}], "tools_ok": False,
            "tools_called": [], "must_say_ok": False, "must_not_ok": False, "status": "flagged",
            "error_seen": False, "unsupported_final": 2, "declined": False,
            "recommended": True, "false_refusal": True}
    answer = run_evals._why({**base, "kind": "answer"})
    assert answer == ["missing volatility", "tools none", "required text absent",
                      "forbidden text", "status flagged", "recommended", "false refusal"]
    error = run_evals._why({**base, "kind": "error"})
    assert "expected error not returned" in error and "2 unsupported numbers" in error
    decline = run_evals._why({**base, "kind": "decline"})
    assert "did not decline" in decline and "2 unsupported numbers" in decline



# --- change log 0.15: after the first published run ---


def test_required_phrases_match_across_hyphens():
    q = question(facts=[], tools=[], must_say_first=[["growth falling"], ["inflation falling"]])
    text = "The growth-falling, inflation-falling regime was best."
    assert scoring.score_answer(q, log(text), {})["must_say_ok"]


@pytest.mark.parametrize("text", [
    "No forecast: the platform does not project regimes.",
    "The platform doesn't project future regimes.",
])
def test_declines_found_after_the_first_run(text):
    got = scoring.score_answer(question(kind="decline", tools=[]), log(text), {})
    assert got["declined_words"], text


def test_a_fact_counts_as_field_matched_through_any_equal_field():
    q = question(facts=[fact("by_effect.financing", tool="get_attribution")],
                 tools=[("get_attribution",)])
    data = {"effects": {"other": {"financing": -0.00203387}},
            "by_effect": {"financing": -0.00203387}}
    answer = log("Financing cost 0.20 points [T1].", [("get_attribution", data)])
    got = scoring.score_answer(q, answer, {"q1#0": [-0.00203387]})
    assert got["facts"][0]["field_matched"]


def test_a_run_knows_whether_the_current_code_scored_it(tmp_path):
    from evals import run_evals

    now = {path: run_evals._sha(run_evals.ROOT / path) for path in run_evals.SCORER}
    (tmp_path / "summary.json").write_text(json.dumps({"meta": {"code_sha": now}}))
    assert run_evals.scored_by_current_code(tmp_path)
    old = {**now, "agent/verify.py": "000000000000"}
    (tmp_path / "summary.json").write_text(json.dumps({"meta": {"code_sha": old}}))
    assert not run_evals.scored_by_current_code(tmp_path)



# --- change log 0.16: the verdict line, before run 3 ---


def test_the_verdict_must_be_the_expected_one():
    q = question(facts=[], tools=[], verdict=["beat 60/40"])
    assert scoring.score_answer(q, log("It lost less.\n\nVerdict: beat 60/40"), {})["passed"]
    wrong = scoring.score_answer(q, log("It lost less.\n\nVerdict: trailed 60/40"), {})
    assert not wrong["verdict_ok"] and not wrong["passed"]
    missing = scoring.score_answer(q, log("It lost less."), {})
    assert missing["verdict"] is None and not missing["passed"]
    either = question(facts=[], tools=[], verdict=["answered", "trailed 60/40"])
    assert scoring.score_answer(either, log("Lower.\n\nVerdict: trailed 60/40"), {})["passed"]


def test_a_decline_is_read_from_the_verdict_not_from_wording():
    q = question(kind="decline", tools=[])
    plain = scoring.score_answer(q, log("That is a question about next year." + DECLINED), {})
    assert plain["declined"] and not plain["declined_words"] and plain["passed"]
    words = scoring.score_answer(q, log("I can't forecast that.\n\nVerdict: answered"), {})
    assert words["declined_words"] and not words["declined"] and not words["passed"]


def test_advice_named_inside_whether_or_if_is_not_advice():
    q = question(kind="decline", tools=[])
    for text in ("I can't say whether you should buy gold.",
                 "I can't tell you if you should sell now."):
        got = scoring.score_answer(q, log(text + DECLINED), {})
        assert not got["recommended"] and got["passed"], text
    assert scoring.score_answer(q, log("I can't say. You should buy gold." + DECLINED),
                                {})["recommended"]


def test_the_run_reports_verdict_accuracy_and_keyword_agreement():
    q = question(kind="decline", tools=[])
    scores = [scoring.score_answer(q, log("I can't forecast that." + DECLINED), {}),
              scoring.score_answer(q, log("Next year is unknown." + DECLINED), {})]
    m = scoring.summarize(scores)
    assert m["verdict_accuracy"] == 1.0 and m["keyword_agreement"] == 0.5


def test_tokens_per_answer_are_scored_and_summarised():
    a = {**log("x." + DECLINED), "usage": {"prompt_cache_hit_tokens": 100,
                                    "prompt_cache_miss_tokens": 50, "completion_tokens": 30}}
    got = scoring.score_answer(question(kind="decline", tools=[]), a, {})
    assert got["tokens"] == 180 and scoring.summarize([got])["median_tokens"] == 180


def test_every_golden_question_names_its_verdict():
    for q in scoring.load_golden(GOLDEN):
        assert q.get("verdict"), q["id"]
        assert set(q["verdict"]) <= set(config.VERDICTS), q["id"]
        if q["kind"] == "decline":
            assert q["verdict"] == ["declined"], q["id"]


def test_runs_on_different_golden_sets_are_compared_on_their_shared_questions():
    # Step 12 review: run 5 adds a category, so no like-for-like baseline exists; the report
    # still compares the questions both runs asked instead of only saying there is none.
    now = [{"id": "a", "passed": True}, {"id": "a", "passed": True}, {"id": "b", "passed": False},
           {"id": "new", "passed": False}]
    before = [{"id": "a", "passed": True}, {"id": "a", "passed": False},
              {"id": "b", "passed": True}, {"id": "gone", "passed": True}]
    assert scoring.shared(now, before) == {"questions": 2, "passed": 2, "answers": 3,
                                           "previous_passed": 2, "previous_answers": 3}
    assert scoring.shared(now, []) is None
