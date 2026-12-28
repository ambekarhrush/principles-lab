"""Step D6 tests: scoring the headline reader, and the runner that produces the scores (P12).

Every number below is worked by hand from one small example. Headlines are invented.

Groups (stories / drawn = weight): closest 20 / 4 = 5, edge 30 / 3 = 10,
near miss 100 / 2 = 50 and far 1000 / 2 = 500. The last two are dropped by the filter.

    id group    weight  label                model               keyword
    a  closest   5      3 rates up           3 rates up          2 rates up
    b  closest   5      2 gold up            1 gold down         0
    c  closest   5      1 Microsoft up       0                   0
    d  closest   5      0                    1 equities up       0
    e  edge     10      2 commodities up     refused             0
    f  edge     10      1 china down         1 china down        0
    g  edge     10      0                    0                   0
    h  near miss 50     1 dollar up
    i  near miss 50     0
    j, k  far  500      0
"""

import json
import subprocess
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent import llm, reader
from evals.live import reader_scoring as scoring
from evals.live import run_reader as runner
from evals.live import sample as real_sample
from plab import config

GROUPS = {"closest": {"population": 20, "drawn": 4}, "edge": {"population": 30, "drawn": 3},
          "near miss": {"population": 100, "drawn": 2}, "far": {"population": 1000, "drawn": 2},
          "over cap": {"population": 0, "drawn": 0}}
SAMPLE = [{"id": i, "group": g, "read": g in ("closest", "edge")} for i, g in
          [*((i, "closest") for i in "abcd"), *((i, "edge") for i in "efg"),
           ("h", "near miss"), ("i", "near miss"), ("j", "far"), ("k", "far")]]


def rec(severity, *drivers):
    return {"severity": severity, "drivers": [list(d) for d in drivers]}


LABELS = {"a": rec(3, ("rates", 1)), "b": rec(2, ("gold", 1)), "c": rec(1, ("company:MSFT", 1)),
          "d": rec(0), "e": rec(2, ("commodities", 1)), "f": rec(1, ("china", -1)), "g": rec(0),
          "h": rec(1, ("dollar", 1)), "i": rec(0), "j": rec(0), "k": rec(0)}
MODEL = {"a": rec(3, ("rates", 1)), "b": rec(1, ("gold", -1)), "c": rec(0),
         "d": rec(1, ("equities", 1)), "e": rec(None), "f": rec(1, ("china", -1)), "g": rec(0)}
KEYWORD = {**{i: rec(0) for i in "bcdefg"}, "a": rec(2, ("rates", 1))}


def rows(records, **changes):
    return [{"id": i, **r} for i, r in {**records, **changes}.items()]


@pytest.fixture
def at():
    return scoring.frame(SAMPLE, GROUPS, LABELS).only_read()


def scored(at, *passes):
    return scoring.score(at, passes, scoring.redraw(at))


# --- the metrics ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("metric", "value", "k", "n"), [
    ("important_listed", 10 / 20, 2, 3),  # a, b of a, b, e
    ("important_as_important", 5 / 20, 1, 3),  # only a; b was given 1
    ("precision", 20 / 25, 3, 4),  # a, b, f of a, b, d, f
    ("recall", 20 / 35, 3, 5),  # a, b, f of a, b, c, e, f
    ("f1", 2 * 20 / (35 + 25), 3, 6),
    ("market_and_direction", 15 / 20, 2, 3),  # a, f of a, b, f
    ("severity_exact", 15 / 40, 2, 6),  # a, f of all but g
    ("severity_within_one", 30 / 40, 5, 6),  # all but e, which was refused
])
def test_each_metric_by_hand(at, metric, value, k, n):
    found = scored(at, rows(MODEL))["metrics"][metric]
    assert found["value"] == pytest.approx(value, abs=1e-6)
    assert (found["k"], found["n"]) == ([k], [n])
    assert found["low"] <= found["value"] <= found["high"]
    assert found["range"] == ("resampled" if metric == "f1" else "wider of two")


def test_a_refused_reading_is_kept_as_not_listed(at):
    found = scored(at, rows(MODEL))
    assert found["no_reading"] == [1] and found["wrong_direction"] == [1]
    # e is labelled 1 here: "within one" of a severity 0, but it was given none
    labels = {**LABELS, "e": rec(1, ("commodities", 1))}
    again = scoring.frame(SAMPLE, GROUPS, labels).only_read()
    assert scored(again, rows(MODEL))["metrics"]["severity_within_one"]["k"] == [5]


def test_two_drivers_must_both_match_and_order_does_not_matter(at):
    labels = {**LABELS, "a": rec(3, ("rates", 1), ("dollar", 1))}
    two = scoring.frame(SAMPLE, GROUPS, labels).only_read()
    one = scored(two, rows(MODEL))["metrics"]["market_and_direction"]
    assert one["k"] == [1]  # rates alone is not enough
    swapped = rows(MODEL, a=rec(3, ("dollar", 1), ("rates", 1)))
    assert scored(two, swapped)["metrics"]["market_and_direction"]["k"] == [2]


def test_nothing_beneath_a_rate_gives_no_rate():
    labels = {i: rec(0) for i in LABELS}
    none = scoring.frame(SAMPLE, GROUPS, labels).only_read()
    found = scored(none, rows({i: rec(0) for i in "abcdefg"}))["metrics"]
    for metric in scoring.METRICS:
        assert found[metric]["value"] is None and found[metric]["low"] is None
        assert found[metric]["n"] == [0]


def test_repeats_are_averaged_and_each_is_shown(at):
    # Second repeat: e is listed too, so important listed is 20/20. The average is 0.75.
    second = rows(MODEL, e=rec(2, ("commodities", 1)))
    found = scored(at, rows(MODEL), second)["metrics"]["important_listed"]
    assert found["value"] == pytest.approx(0.75)
    assert found["each"] == [0.5, 1.0] and found["k"] == [2, 3] and found["n"] == [3, 3]


def test_a_repeat_with_nothing_beneath_is_left_out_of_the_average(at):
    nothing = rows({i: rec(0) for i in "abcdefg"})
    found = scored(at, rows(MODEL), nothing)["metrics"]
    assert found["precision"]["each"] == [0.8, None] and found["precision"]["value"] == 0.8
    assert found["recall"]["each"][1] == 0.0  # it missed everything: 0, not "no rate"


# --- ranges --------------------------------------------------------------------------------------


def test_redraws_stay_inside_each_group_and_repeat_exactly(at):
    times = scoring.redraw(at)
    assert times.shape == (config.LIVE_EVAL_BOOTSTRAPS, 7)
    assert (times[:, at.group == "closest"].sum(axis=1) == 4).all()
    assert (times[:, at.group == "edge"].sum(axis=1) == 3).all()
    assert (times == scoring.redraw(at)).all()


def test_the_order_of_the_files_changes_nothing(at):
    other = scoring.frame(SAMPLE[::-1], GROUPS, dict(reversed(LABELS.items()))).only_read()
    assert scored(at, rows(MODEL)) == scored(other, rows(MODEL)[::-1])


def test_a_range_matches_the_textbook_one_for_equal_weights():
    # 400 headlines of one group, half of them listed by a reader; all labelled 1.
    # Standard error = sqrt(.5 x .5 / 400) = 0.025, so the range is about 0.451 to 0.549.
    ids = [f"{i:03}" for i in range(400)]
    labels = {i: rec(1, ("gold", 1)) for i in ids}
    big = scoring.frame([{"id": i, "group": "g", "read": True} for i in ids],
                        {"g": {"population": 4000, "drawn": 400}}, labels)
    half = [{"id": i, **(labels[i] if int(i) % 2 else rec(0))} for i in ids]
    found = scored(big, half)["metrics"]["recall"]
    assert found["low"] == pytest.approx(0.451, abs=0.006)
    assert found["high"] == pytest.approx(0.549, abs=0.006)


def test_complete_success_and_failure_still_have_a_width():
    # Wilson, 11 of 11: 11 / (11 + 1.96^2) = 0.741
    assert scoring.wilson(1.0, 11) == (pytest.approx(0.7412, abs=1e-4), 1.0)
    assert scoring.wilson(0.0, 11) == (0.0, pytest.approx(1 - 0.7412, abs=1e-4))


def test_the_wilson_range_uses_the_effective_count(at):
    perfect = rows({i: LABELS[i] for i in "abcdefg"})
    found = scored(at, perfect)["metrics"]["important_listed"]
    # a, b, e weigh 5, 5, 10: (20^2) / (25 + 25 + 100) = 2.667 headlines, not 3
    assert found["value"] == 1.0 and found["high"] == 1.0
    assert found["low"] == pytest.approx(2.6667 / (2.6667 + 3.8415), abs=1e-4)
    assert found["effective"] == 2.7


def test_a_proportion_takes_the_wider_of_two_ranges(at):
    # Three repeats list a and b each time, and e in two of them: (10 + 10 x 2/3) / 20 = 0.8333.
    # Redraws: only e drawn gives 0.667, only a and b gives 1. Wilson at 0.8333 on 2.667
    # headlines: middle 0.6366, half 0.3474, so 0.289 to 0.984. The wider: 0.289 to 1.
    with_e = rows(MODEL, e=rec(2, ("commodities", 1)))
    found = scored(at, with_e, with_e, rows(MODEL))["metrics"]
    important = found["important_listed"]
    assert important["value"] == pytest.approx(0.8333, abs=1e-4)
    assert important["low"] == pytest.approx(0.289, abs=0.001) and important["high"] == 1.0
    assert found["f1"]["range"] == "resampled"  # F1 is not a proportion of headlines


def test_an_f1_that_never_varies_falls_back_to_wilson(at):
    found = scored(at, rows({i: LABELS[i] for i in "abcdefg"}))["metrics"]["f1"]
    assert found["range"] == "wilson" and found["low"] < 1 == found["high"]


# --- repeats, comparisons ------------------------------------------------------------------------


def test_agreement_across_repeats_by_hand(at):
    # b changes direction, e is refused both times. Same: a c d f g = 35 of 50, 5 of 7.
    # Listed at least once: a b d f = 25; the same in both: a d f = 20.
    again = rows(MODEL, b=rec(1, ("gold", 1)))
    found = scoring.repeats_agree(at, [rows(MODEL), again], scoring.redraw(at))
    assert found["all"]["value"] == pytest.approx(0.7)
    assert (found["all"]["k"], found["all"]["n"]) == ([5], [7])
    assert found["listed_at_least_once"]["value"] == pytest.approx(0.8)
    assert scoring.repeats_agree(at, [rows(MODEL)], scoring.redraw(at)) is None


def test_the_model_against_the_baseline_by_hand(at):
    # Keyword F1 = 2 x 5 / (35 + 5) = 0.25; model 0.6667
    found = scoring.against_baseline(at, [rows(MODEL)], [rows(KEYWORD)], scoring.redraw(at))
    assert found["difference"] == pytest.approx(0.416667, abs=1e-6) and found["earns_its_cost"]
    turned = scoring.against_baseline(at, [rows(KEYWORD)], [rows(MODEL)], scoring.redraw(at))
    assert not turned["earns_its_cost"]
    assert (turned["low"], turned["high"]) == (-found["high"], -found["low"])


def test_an_equal_f1_does_not_earn_its_cost(at):
    found = scoring.against_baseline(at, [rows(MODEL)], [rows(MODEL)], scoring.redraw(at))
    assert found["difference"] == 0 and not found["earns_its_cost"]
    assert found["range_includes_zero"]


def test_a_gap_that_never_varies_still_has_a_width(at):
    perfect, nothing = rows({i: LABELS[i] for i in "abcdefg"}), rows({i: rec(0) for i in "abcdefg"})
    found = scoring.compare(at, [perfect], [nothing], scoring.redraw(at))
    assert found["difference"] == 1.0 and found["low"] < 1.0 and found["high"] == 1.0


def test_without_any_f1_there_is_no_comparison():
    blank = scoring.frame(SAMPLE, GROUPS, {i: rec(0) for i in LABELS}).only_read()
    nothing = rows({i: rec(0) for i in "abcdefg"})
    found = scoring.against_baseline(blank, [nothing], [nothing], scoring.redraw(blank))
    assert found["difference"] is None and not found["earns_its_cost"]


# --- the free filter -----------------------------------------------------------------------------


def test_what_the_filter_lost_by_hand():
    found = scoring.filter_loss(scoring.frame(SAMPLE, GROUPS, LABELS))
    # Listable: kept a b c e f = 35, lost h = 50; recall 35 / 85
    listable = found["listable"]
    assert (listable["kept"], listable["lost"]) == (35, 50)
    assert (listable["found_kept"], listable["found_lost"]) == (5, 1)
    assert listable["recall"] == pytest.approx(35 / 85, abs=1e-6)
    assert listable["share_lost"] == pytest.approx(50 / 85, abs=1e-6)
    assert listable["recall_low"] < 35 / 85 < listable["recall_high"]
    # Wilson on (85^2) / (3 x 25 + 2 x 100 + 2500) = 2.60 headlines reaches 0.85
    assert listable["recall_high"] >= 0.84
    # Important: nothing found in either dropped group. That is not proof of none.
    important = found["important"]
    assert (important["lost"], important["recall"], important["recall_high"]) == (0, 1, 1)
    # far: 2 drawn, so all 1,000 could be; the 1 left of the 3 allows 1/2 of near miss's 100
    assert important["lost_high"] == 1050 and important["recall_low"] < 0.03
    assert found["dropped_groups"]["far"]["listable"] == {
        "found": 0, "lost": 0, "low": 0, "high": 1000}


def test_the_rule_of_three():
    near, far = {"population": 1000, "drawn": 50}, {"population": 5000, "drawn": 50}
    assert scoring.most_unseen([near]) == pytest.approx(60)  # 3 / 50 x 1,000
    assert scoring.most_unseen([near, far]) == pytest.approx(300)  # not 360
    assert scoring.most_unseen([{"population": 20, "drawn": 20}]) == 0  # all were looked at


def test_a_filter_with_nothing_to_keep_has_no_recall():
    found = scoring.filter_loss(scoring.frame(SAMPLE, GROUPS, {i: rec(0) for i in LABELS}))
    assert found["important"]["recall"] is None and found["important"]["lost_high"] == 1050


# --- the labellers -------------------------------------------------------------------------------


def test_agreement_between_labellers_by_hand():
    a = {"1": rec(2, ("gold", 1)), "2": rec(1, ("gold", 1)), "3": rec(0), "4": rec(0)}
    b = {"1": rec(1, ("gold", 1)), "2": rec(0), "3": rec(0), "4": rec(0)}
    found = scoring.agreement(a, b)
    assert found["severity"] == {"value": 0.5, "k": 2, "n": 4}
    assert found["listed"] == {"value": 0.75, "k": 3, "n": 4}
    assert found["drivers"] == {"value": 1.0, "k": 1, "n": 1}
    # By chance: .5 x .25 + .5 x .75 = .5, so kappa = (.75 - .5) / .5
    assert found["kappa"] == 0.5
    same = {"1": rec(0)}
    assert scoring.agreement(same, same)["kappa"] is None
    assert scoring.agreement(same, same)["drivers"]["value"] is None
    with pytest.raises(ValueError, match="same headlines"):
        scoring.agreement(a, same)


# --- what scoring refuses ------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [
    rec(4, ("gold", 1)), rec(True, ("gold", 1)), rec(1), rec(0, ("gold", 1)), rec(1, ("gold", 0)),
    rec(1, ("company:Invented Widgets", 1)), rec(None, ("gold", 1)),
    rec(1, ("gold", 1), ("rates", 1), ("credit", 1))])
def test_a_record_in_the_wrong_shape_is_refused(bad):
    with pytest.raises(ValueError):
        scoring.check_record(bad)


def test_gaps_are_errors_not_silently_dropped(at):
    with pytest.raises(ValueError, match="same headlines"):
        scoring.frame(SAMPLE[1:], GROUPS, LABELS)
    with pytest.raises(ValueError, match="far"):
        scoring.frame(SAMPLE, {**GROUPS, "far": {"population": 9, "drawn": 3}}, LABELS)
    with pytest.raises(ValueError, match="needs a severity"):
        scoring.frame(SAMPLE, GROUPS, {**LABELS, "a": rec(None)})
    with pytest.raises(ValueError, match="exactly one reading"):
        scoring.one_pass(at, rows(MODEL)[1:])
    with pytest.raises(ValueError, match="exactly one reading"):
        scoring.one_pass(at, rows(MODEL) + rows(MODEL)[:1])


# --- the runner ----------------------------------------------------------------------------------

TITLES = {i: f"Zebra{i} quokka{i} wombat{i} moved" for i in LABELS}


class Model:
    """Answers from a table, with the title in every place a leak could come from."""

    def __init__(self, answers, broken=()):
        self.answers, self.broken, self.asked = answers, set(broken), []

    def record(self, messages):
        title = json.loads(messages[1]["content"])["headline"]
        story = next(i for i, t in TITLES.items() if t == title)
        self.asked.append(story)
        if story in self.broken:
            raise llm.LLMError(title)
        answer = self.answers[story]
        text = {"reason": f"Because {title}", "quote": title, "severity": title, "drivers": []}
        if answer["severity"] is not None:
            text |= {"severity": answer["severity"], "drivers": [
                {"driver": "company", "company": f"Zebra{story}",
                 "direction": "up" if way == 1 else "down"} if name.startswith("company")
                else {"driver": name, "direction": "up" if way == 1 else "down"}
                for name, way in answer["drivers"]]}
        return {"choices": [{"message": {"content": json.dumps(text)}}],
                "usage": {"prompt_cache_miss_tokens": 1000, "completion_tokens": 100}}


@pytest.fixture
def desk(tmp_path):
    """The runner's files for both halves, in a temporary folder, and a scripted model."""
    public, private = tmp_path / "live", tmp_path / "private"
    public.mkdir()
    private.mkdir()
    meta = {}
    for half in ("development", "held_out"):
        path = private / f"sample-{half}.jsonl"
        path.write_text("".join(json.dumps({**r, "title": TITLES[r["id"]]}) + "\n"
                                for r in SAMPLE))
        meta[half] = {"groups": GROUPS, "sample_sha": real_sample.sha(path)}
        (public / f"labels-{half}.jsonl").write_text(
            "".join(json.dumps({"id": i, **r}) + "\n" for i, r in LABELS.items()))
        # The second labeller saw nothing in f, and the third agreed with the first.
        (public / f"labellers-{half}.jsonl").write_text("".join(json.dumps(
            {"id": i, "first": r, "second": rec(0) if i == "f" else r,
             "settled_by_third": i in "fg"}) + "\n" for i, r in LABELS.items()))
    (public / "sample.json").write_text(json.dumps(meta))
    fake = SimpleNamespace(
        load_sample=lambda half: real_sample.load_sample(half, private),
        load_labels=lambda half: real_sample.load_labels(half, public),
        load_meta=lambda: json.loads((public / "sample.json").read_text()),
        as_label=real_sample.as_label, sha=real_sample.sha)
    changed = set()  # names that git would report as changed
    setup = runner.Setup(fake, lambda t: KEYWORD[next(i for i in TITLES if TITLES[i] == t)],
                         private, "abc1234", lambda p: Path(p).name not in changed, public)
    clients = {"model": Model(MODEL), "thinking": Model(MODEL)}
    return SimpleNamespace(setup=setup, public=public, private=private, changed=changed,
                           clients=clients,
                           run=lambda half="development", repeats=2, at=1: runner.run(
                               half, repeats, setup, lambda: clients, datetime(2026, 12, 28, at)))


def test_a_run_stores_the_hand_worked_scores(desk):
    folder = desk.run()
    assert folder.name == "reader-development-20261228-010000-abc1234"
    assert {p.name for p in folder.iterdir()} == {
        "readings.jsonl", "labels.jsonl", "labellers.jsonl", "sample.json", "summary.json",
        "report.md"}
    summary = json.loads((folder / "summary.json").read_text())
    metrics = summary["results"]["readers"]["model"]["metrics"]
    assert metrics["important_listed"]["value"] == 0.5 and metrics["f1"]["k"] == [3, 3]
    assert summary["results"]["against_keyword"]["difference"] == pytest.approx(0.416667)
    assert summary["results"]["repeats"]["all"]["k"] == [6]  # all but e, which was refused
    # e is asked twice a pass: 8 requests x 2 repeats, each 1,000 x $0.30 + 100 x $1.20 a million
    assert summary["use"]["model"]["requests"] == 16 and summary["use"]["model"]["refused"] == 2
    assert summary["use"]["model"]["cost"] == pytest.approx(16 * 0.00042)
    assert len(summary["meta"]["code_sha"]) == len(runner.CODE)
    assert set(desk.clients["model"].asked) == set("abcdefg")  # nothing the filter dropped


def test_nothing_published_contains_a_word_of_a_headline(desk):
    desk.clients["thinking"].broken = {"a"}
    folder = desk.run()
    for path in folder.iterdir():
        text = path.read_text().lower()
        assert not any(w in text for w in ("zebra", "quokka", "wombat", "because "))
    notes = {r["note"] for r in runner._lines(folder / "readings.jsonl")}
    assert notes == {"", "severity must be 0 to 3", "the request to the model failed"}
    assert runner.note(f"new wording: {TITLES['a']}") == runner.OTHER_NOTE


def test_a_stored_run_scores_again_identically_without_the_titles(desk, capsys):
    folder = desk.run()
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    for path in desk.private.iterdir():
        path.unlink()
    assert runner.main(["--rescore", str(folder)], desk.setup) == 0
    assert "identical" in capsys.readouterr().out
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}


def test_a_changed_file_or_score_is_noticed_and_not_rewritten(desk, capsys):
    folder = desk.run()
    summary = json.loads((folder / "summary.json").read_text())
    summary["results"]["readers"]["model"]["metrics"]["f1"]["value"] = 0.99
    (folder / "summary.json").write_text(json.dumps(summary))
    assert runner.rescore(folder, real_sample.sha) == 1
    assert "DIFFER" in capsys.readouterr().out
    assert "0.99" in (folder / "summary.json").read_text()
    with (folder / "readings.jsonl").open("a") as f:
        f.write("\n")
    assert runner.rescore(folder, real_sample.sha) == 1
    assert "was changed after the run" in capsys.readouterr().out


def refusal(desk, half="development", **how):
    with pytest.raises(runner.Refused) as why:
        desk.run(half, **how)
    assert not desk.clients["model"].asked  # refused before any request
    return str(why.value)


def test_missing_labels_stop_a_run(desk):
    (desk.public / "labels-development.jsonl").unlink()
    assert "labels-development.jsonl is missing" in refusal(desk)


def test_labels_for_other_headlines_stop_a_run(desk):
    path = desk.public / "labels-development.jsonl"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[1:]))
    assert "not the same headlines" in refusal(desk)


def test_labellers_for_other_headlines_stop_a_run(desk):
    path = desk.public / "labellers-development.jsonl"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[1:]))
    assert "two labellers" in refusal(desk)
    path.write_text('{"id": "a"}\n')
    assert "KeyError" in refusal(desk)
    path.unlink()
    assert "labellers-development.jsonl is missing" in refusal(desk)


def test_a_damaged_label_stops_a_run_without_repeating_it(desk):
    (desk.public / "labels-development.jsonl").write_text(TITLES["a"])
    why = refusal(desk)
    assert "JSONDecodeError" in why and "Zebra" not in why


def test_a_changed_sample_stops_a_run(desk):
    with (desk.private / "sample-development.jsonl").open("a") as f:
        f.write(" ")
    assert "not the file that sample.json describes" in refusal(desk)


@pytest.mark.parametrize("name", ["labels-development.jsonl", "sample.json",
                                  "labellers-development.jsonl"])
def test_uncommitted_labels_stop_a_run(desk, name):
    desk.changed.add(name)
    assert f"{name} is not committed" in refusal(desk)


def test_no_repeats_is_refused(desk):
    assert "at least one repeat" in refusal(desk, repeats=0)


def test_the_held_out_half_waits_for_development_and_is_scored_once(desk, monkeypatch):
    assert "development half must be scored first" in refusal(desk, "held_out")
    desk.run()
    desk.clients["model"].asked.clear()
    desk.changed.add("reading_rules.md")
    assert "reading_rules.md is not committed" in refusal(desk, "held_out")
    desk.changed.clear()
    desk.run("held_out")
    desk.clients["model"].asked.clear()
    assert "already scored the held-out half" in refusal(desk, "held_out", at=2)
    monkeypatch.setattr(reader, "version", lambda: "changed")
    # New rules do not make seen headlines unseen
    assert "needs new headlines" in refusal(desk, "held_out", at=3)


def test_a_held_out_run_that_stopped_may_continue(desk):
    desk.run()
    desk.clients["model"].broken = set("abcdefg")
    with pytest.raises(runner.Refused, match="to continue"):
        desk.run("held_out", at=2)
    desk.clients["model"].broken = set()
    assert desk.run("held_out", at=3).name.startswith("reader-held_out-20261228-020000")


def test_a_second_development_run_names_the_first(desk):
    first = desk.run()
    assert f"scored before ({first.name})" in (desk.run(at=2) / "report.md").read_text()


def test_a_run_that_stops_continues_where_it_was(desk, monkeypatch):
    monkeypatch.setattr(config, "READ_SAVE_EVERY", 4)
    desk.clients["model"].broken = set("efg")  # the second batch
    with pytest.raises(runner.Refused, match="to continue"):
        desk.run()
    (folder,) = (desk.public / "results").iterdir()
    assert len(runner._lines(folder / runner.UNFINISHED)) == 4  # the first batch is safe
    assert not runner.stored(desk.public, "development")
    desk.clients["model"].asked.clear()
    desk.clients["model"].broken = set()
    assert desk.run(at=5) == folder
    assert desk.clients["model"].asked.count("a") == 1  # repeat 2 only: paid for once
    assert json.loads((folder / "summary.json").read_text())["meta"]["started"].endswith(
        "01:00:00")


def test_a_run_under_other_conditions_starts_afresh(desk):
    desk.clients["model"].broken = set("abcdefg")
    with pytest.raises(runner.Refused):
        desk.run()
    desk.clients["model"].broken = set()
    folder = desk.run(repeats=1, at=2)
    assert folder.name.endswith("020000-abc1234")
    assert "agreement was not measured" in (folder / "report.md").read_text()


@pytest.mark.parametrize(("broken", "refused", "batch", "why", "kept"), [
    ("abcdefg", False, 160, "unanswered", 0),  # the service rejects every request
    ("efg", False, 4, "unanswered", 4),  # it stops answering half-way
    ("", True, 160, "unusable", 7),  # it answers, but never with a record
])
def test_a_failed_thinking_pass_does_not_lose_the_main_result(
        desk, monkeypatch, broken, refused, batch, why, kept):
    monkeypatch.setattr(config, "READ_SAVE_EVERY", batch)
    desk.clients["thinking"].broken = set(broken)
    if refused:
        desk.clients["thinking"].answers = {i: rec(None) for i in LABELS}
    folder = desk.run()
    summary = json.loads((folder / "summary.json").read_text())
    assert summary["results"]["thinking_missing"] == why
    assert summary["results"]["readers"]["model"]["metrics"]["f1"]["k"] == [3, 3]
    assert "thinking" not in summary["results"]["readers"]
    assert summary["results"]["thinking_less_model"] is None
    assert summary["use"]["thinking"]["readings"] == kept  # what was paid for stays in the cost
    text = (folder / "report.md").read_text()
    assert f"The thinking pass has no result: {runner.NO_THINKING[why]}" in text
    assert "| not run |" in text and "Zebra" not in text
    assert runner.rescore(folder, real_sample.sha) == 0


def test_dry_run_estimates_and_sends_nothing(desk, capsys):
    def no_clients():
        raise AssertionError("a dry run must not make a client")

    ask = ["--half", "development", "--dry-run"]
    assert runner.main(ask, desk.setup, no_clients) == 0
    out = capsys.readouterr().out
    assert "7 headlines x 3 = 21 requests" in out and "It can start" in out
    # 21 x $0.1007 / 878 = $0.0024
    assert "thinking off, likely: $0.002" in out
    assert "thinking on, likely: no measurement exists" in out
    (desk.public / "labels-development.jsonl").unlink()
    assert runner.main(ask, desk.setup, no_clients) == 2
    assert "is missing" in capsys.readouterr().out
    assert not (desk.public / "results").exists()


def test_the_command_runs_and_reports_a_refusal(desk, capsys):
    ask = ["--half", "development", "--repeats", "1"]
    assert runner.main(ask, desk.setup, lambda: desk.clients) == 0
    assert "# Headline reader: development half" in capsys.readouterr().out
    assert runner.main(["--half", "held_out", "--repeats", "0"], desk.setup) == 2
    assert "Stopped" in capsys.readouterr().out


def test_committed_asks_git(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       cwd=tmp_path, check=True, capture_output=True)

    path = tmp_path / "labels.jsonl"
    path.write_text("one\n")
    git("init")
    assert not runner.committed(path)
    git("add", ".")
    assert not runner.committed(path)  # staged is not committed
    git("commit", "-m", "x", "--no-gpg-sign")
    assert runner.committed(path)
    path.write_text("two\n")
    assert not runner.committed(path)


def test_thinking_changes_only_what_it_must():
    sent = []

    def post(url, headers, body, timeout):
        sent.append((body, timeout))
        return {"choices": [{}]}

    llm.DeepSeek("k", post).record([])
    runner.ThinkingDeepSeek("k", post).record([])
    (off, _), (on, wait) = sent
    assert on["thinking"] == {"type": "enabled"} and "temperature" not in on
    assert on["max_tokens"] == config.LLM_MAX_TOKENS and wait == config.LLM_TIMEOUT_SECONDS
    assert {k: on[k] for k in ("model", "messages", "response_format", "stream")} == {
        k: off[k] for k in ("model", "messages", "response_format", "stream")}


# --- the report ----------------------------------------------------------------------------------


def test_the_report_leads_with_the_first_metric_and_the_baseline(desk):
    folder = desk.run()
    text = (folder / "report.md").read_text()
    lines = text.splitlines()
    assert lines[2].startswith("The model listed **50%** of important headlines")
    assert "2, 2 of 3 over the repeats" in lines[2]
    assert lines[3].startswith("It beat the keyword baseline on F1 (+41.7 points")
    assert "| Metric | Model | Keyword baseline | Thinking on | Behind it |" in text
    assert "model 2, 2 of 3; keyword 1 of 3; thinking 2 of 3 important" in text
    assert "AI-labelled under published rules" in text and "kappa" in text
    # Labellers: 10 of 11 the same. The third settled f and g, though both had given g the same.
    assert "91% (10 of 11)" in text
    assert "settled 2 headlines" in text and "On 1 of them the two had agreed" in text
    assert "wider of two ranges" in text and "F1 and the F1 differences" in text
    assert "slightly flatters" in text
    assert "(../../../../PRINCIPLES.md#" in text  # from evals/live/results/<run>/
    assert (runner.HERE / "results" / "x" / "../../../../PRINCIPLES.md").resolve().exists()
    assert runner.rescore(folder, real_sample.sha) == 0


def test_the_report_says_when_the_model_does_not_earn_its_cost(desk):
    desk.clients["model"].answers = KEYWORD
    assert "does not earn its cost" in (desk.run() / "report.md").read_text()


def test_the_report_when_no_headline_mattered(desk, monkeypatch):
    blank = {i: rec(0) for i in LABELS}
    (desk.public / "labels-development.jsonl").write_text(
        "".join(json.dumps({"id": i, **r}) + "\n" for i, r in blank.items()))
    for model in desk.clients.values():
        model.answers = blank
    monkeypatch.setitem(KEYWORD, "a", rec(0))
    text = (desk.run() / "report.md").read_text()
    assert "first metric cannot be measured" in text and "cannot be compared" in text
    assert "recall on them cannot be measured" in text and "n/a" in text


def test_a_rounded_percentage_never_claims_all_or_none():
    assert [runner._pct(x) for x in (1.0, 0.996, 0.004, 0.0, None)] == [
        "100%", "over 99%", "under 1%", "0%", "n/a"]
