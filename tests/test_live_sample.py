"""Step D6 tests: which headlines are drawn, how they are weighted, and how labels are frozen.

Every headline here is invented and the embedder is a fake, so no test uses the network.
"""

import json
import math
from datetime import UTC, date, datetime

import numpy as np
import pytest

from evals.live import labels, sample
from plab import config, news
from plab.ranking import Reading
from plab.shocks import Driver

EXAMPLE = config.NEWS_EXAMPLES["rates"][0]
EXAMPLES = [e for group in config.NEWS_EXAMPLES.values() for e in group]


class Fake:
    """Each title is as close to one example as we say, and far from every other title."""

    model = "fake"

    def __init__(self, close):
        self.close, self.asked = close, []

    def passages(self, texts):
        self.asked += texts
        out = np.zeros((len(texts), 400))
        for i, text in enumerate(texts):
            if text == EXAMPLE:
                out[i, 0] = 1.0
            elif text in self.close:
                c = self.close[text]
                out[i, 0], out[i, 40 + list(self.close).index(text)] = c, math.sqrt(1 - c * c)
            else:
                out[i, 1 + EXAMPLES.index(text)] = 1.0
        return out


def raw(title):
    return news.Raw(title, "", "a.example", datetime(2026, 12, 7, tzinfo=UTC))


def titles(word, n):
    return [f"Invented {word} headline number {i} here" for i in range(n)]


# --- the files --------------------------------------------------------------------------------


def test_files_are_drawn_from_every_day_and_the_same_ones_each_time():
    stamps = sample.stamps("development")
    assert stamps == sample.stamps("development")
    per_day = {}
    for s in stamps:
        per_day.setdefault(s[:8], set()).add(s)
        assert int(s[10:12]) % config.NEWS_FILE_MINUTES == 0 and s.endswith("00")
    assert set(per_day) == {f"{d:%Y%m%d}" for d in config.LIVE_EVAL_DAYS["development"]}
    assert {len(v) for v in per_day.values()} == {config.LIVE_EVAL_FILES_PER_DAY}


def test_the_two_halves_share_no_day_and_avoid_the_days_used_in_development_of_the_rules():
    a, b = (set(config.LIVE_EVAL_DAYS[h]) for h in ("development", "held_out"))
    assert not a & b
    assert not {date(2026, 12, 26), date(2026, 12, 27), date(2026, 12, 28)} & (a | b)
    assert all(d.weekday() < 5 for d in a | b)


# --- the groups -------------------------------------------------------------------------------


def test_each_title_is_in_the_group_its_closeness_says():
    close = dict(zip(titles("x", 6), (0.90, 0.70, 0.65, 0.60, 0.55, 0.10), strict=True))
    found = sample.groups({"20261207120000": [raw(t) for t in close]}, Fake(close))
    where = {title: name for name, group in found.items() for title, _ in group}
    assert [where[t] for t in close] == ["closest", "closest", "middle", "edge", "near miss",
                                         "far"]


def test_stories_beyond_a_files_cap_are_their_own_group(monkeypatch):
    monkeypatch.setattr(config, "NEWS_PER_FILE", 2)
    close = {t: 0.8 - i / 100 for i, t in enumerate(titles("x", 5))}
    found = sample.groups({"20261207120000": [raw(t) for t in close]}, Fake(close))
    assert [t for t, _ in found["closest"]] == list(close)[:2]
    assert [t for t, _ in found["over cap"]] == list(close)[2:]


def test_a_repeat_of_a_kept_story_is_in_no_group():
    first, again = titles("x", 2)

    class Same(Fake):
        def passages(self, texts):
            out = super().passages(texts)
            for i, t in enumerate(texts):
                if t == again:
                    out[i] = super().passages([first])[0]
            return out

    close = {first: 0.8, again: 0.8}
    found = sample.groups({"20261207120000": [raw(first), raw(again)]}, Same(close))
    assert sum(len(g) for g in found.values()) == 1


def test_no_title_is_embedded_twice():
    close = dict.fromkeys(titles("x", 3), 0.8)
    fake = Fake(close)
    sample.groups({"20261207120000": [raw(t) for t in close]}, fake)
    assert len(fake.asked) == len(set(fake.asked))


# --- the draw ---------------------------------------------------------------------------------


def population(n):
    return {name: [(f"{name} {i} words here", 0.5, "2026-12-07") for i in range(n)]
            for name in sample.WANTED}


def test_the_draw_takes_the_agreed_number_and_records_the_population():
    rows, meta = sample.draw(population(300), "development")
    for name, wanted in sample.WANTED.items():
        assert sum(r["group"] == name for r in rows) == wanted
        assert meta[name] == {"population": 300, "drawn": wanted}
    assert {r["group"] for r in rows if r["read"]} == {g[0] for g in config.LIVE_EVAL_READ}
    assert len({r["id"] for r in rows}) == len(rows)


def test_a_small_group_is_taken_whole():
    rows, meta = sample.draw(population(7), "development")
    assert all(m == {"population": 7, "drawn": 7} for m in meta.values())
    assert len(rows) == 7 * len(sample.WANTED)


def test_the_draw_is_repeatable_differs_by_half_and_hides_the_group_in_its_order():
    one, _ = sample.draw(population(300), "development")
    assert one == sample.draw(population(300), "development")[0]
    assert [r["id"] for r in one] != [r["id"] for r in sample.draw(population(300),
                                                                   "held_out")[0]]
    assert len({r["group"] for r in one[:30]}) > 1  # mixed, so a labeller cannot tell


# --- labels -----------------------------------------------------------------------------------


def test_a_reading_becomes_a_label_without_the_company_name():
    reading = Reading((Driver("company", -1, "Some Firm"), Driver("rates", 1)), 2, "q", "r", "m")
    assert sample.as_label(reading) == {
        "severity": 2, "drivers": [["company:other", -1], ["rates", 1]]}
    known = Reading((Driver("company", 1, "MSFT"),), 1, "q", "r", "m")
    assert sample.as_label(known)["drivers"] == [["company:MSFT", 1]]


def label(i, severity=0, *drivers):
    return {"id": i, "severity": severity, "drivers": [list(d) for d in drivers]}


@pytest.mark.parametrize("bad", [
    label("a", 4), label("a", 1), label("a", 0, ("rates", 1)), label("a", 2, ("weather", 1)),
    label("a", 2, ("rates", 0)), label("a", 2, ("company:Some Firm", 1)),
    label("a", 2, ("rates", 1), ("rates", -1)),
    label("a", 2, ("rates", 1), ("gold", 1), ("dollar", 1)),
    {"id": "a", "severity": 1}, {"id": "a", "severity": True, "drivers": [["rates", 1]]},
])
def test_a_label_that_breaks_the_rulebook_is_refused(bad):
    with pytest.raises(ValueError):
        labels.checked([bad], ["a"])


def test_labels_must_cover_exactly_the_headlines_asked_for():
    good = [label("a"), label("b", 2, ("gold", 1))]
    assert set(labels.checked(good, ["a", "b"])) == {"a", "b"}
    for ids in (["a"], ["a", "b", "c"]):
        with pytest.raises(ValueError):
            labels.checked(good, ids)
    with pytest.raises(ValueError):
        labels.checked([*good, label("a")], ["a", "b"])


def test_only_real_differences_are_sent_to_be_settled():
    one = labels.checked([label("a"), label("b", 2, ("gold", 1), ("rates", 1)), label("c", 1,
                         ("gold", 1))], list("abc"))
    two = labels.checked([label("a"), label("b", 2, ("rates", 1), ("gold", 1)), label("c", 1,
                         ("gold", -1))], list("abc"))
    assert labels.disputed(one, two) == ["c"]  # the order of drivers is not a difference


def test_settling_keeps_what_was_agreed_and_needs_an_answer_for_the_rest():
    one, two = {"a": label("a"), "c": label("c", 1, ("gold", 1))}, \
        {"a": label("a"), "c": label("c")}
    final = labels.settle(one, two, {"c": label("c", 2, ("gold", 1))})
    assert final == [label("a"), label("c", 2, ("gold", 1))]
    for wrong in ({}, {"c": label("c"), "a": label("a", 1, ("gold", 1))}):
        with pytest.raises(ValueError):
            labels.settle(one, two, wrong)


def test_a_second_look_can_change_an_agreed_label_only_if_it_was_asked_for():
    same = {"a": label("a", 2, ("india", 1))}
    lower = {"a": label("a", 1, ("india", 1))}
    assert labels.settle(same, same, lower, again=["a"]) == [lower["a"]]
    with pytest.raises(ValueError):
        labels.settle(same, same, lower)


def test_frozen_labels_can_be_read_back_and_never_overwritten(tmp_path):
    rows = [label("a"), label("b", 2, ("gold", 1))]
    path = tmp_path / "labels-development.jsonl"
    labels.freeze(rows, path)
    assert sample.load_labels("development", tmp_path) == {r["id"]: r for r in rows}
    with pytest.raises(FileExistsError):
        labels.freeze(rows, path)


def test_what_a_labeller_is_given_does_not_say_where_a_headline_came_from():
    rows, _ = sample.draw(population(300), "development")
    for line in labels.batch_text(rows[:5]).splitlines():
        assert json.loads(line).keys() == {"id", "headline"}
