"""Step D4 tests: a news refresh from GDELT's file list to headlines ready to rank (P14, P17).

The files, the small local model and the reader's model are all stand-ins. `plab.news` and
`agent.reader` have their own tests; these are about what happens between them.
"""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from agent import collect, llm, reader
from plab import config, data, news
from plab.runlog import Refused, Run
from tests.test_reader import Model

NOW = datetime(2026, 12, 28, 15, tzinfo=UTC)


def story(n, **over):
    title = f"Crude jumps for day {n}"
    return news.Story(f"s{n}", title, f"https://example.com/{n}", "example.com",
                      NOW - timedelta(minutes=15 * n), 0.8, "commodities", **over)


class Source:
    """Stands in for `plab.news`: each file holds the stories it is given."""

    def __init__(self, files, saved=None, failed=None):
        self.files, self.saved, self.failed = files, saved, failed or {}
        self.prune, self.fetched = lambda saved, now: saved, []

    def load(self):
        return self.saved

    def save(self, saved):
        self.saved = saved

    def latest(self):
        return max(self.files)

    def missing(self, newest, have, limit=None):
        return sorted(set(self.files) - set(have), reverse=True)[:limit]

    def fetch(self, stamps):
        self.fetched = list(stamps)
        return ({s: self.files[s] for s in stamps if s not in self.failed},
                {s: r for s, r in self.failed.items() if s in stamps})

    def sift(self, raws, known, embedder):
        new = tuple(s for stories in raws.values() for s in stories)
        return news.Sifted(new, (*known, *new), len(new) + 3, 1, 0, 2, 0, 0,
                           (("A match report", 0.41, "not close enough"),))


class Reads:
    """A model that calls every story a severity-2 rise in commodities, unless told otherwise."""

    def __init__(self, **severity):
        self.severity, self.asked = severity, []

    def record(self, messages):
        title = json.loads(messages[1]["content"])["headline"]
        self.asked.append(title)
        level = self.severity.get(title.split()[-1], 2)
        if isinstance(level, Exception):
            raise level
        good = {"reason": "Because.", "quote": "Crude jumps", "severity": level,
                "drivers": [{"driver": "commodities", "direction": "up"}]}
        return Model(good).record(messages)


STAMPS = [f"202612281{h}{m}00" for h in (3, 4) for m in ("00", "15", "30", "45")]


def refresh(source, model=None, **kwargs):
    run = Run("Refresh the news")
    kwargs = {"client": lambda: model or Reads(), "embedder": lambda: None,
              "now": lambda: NOW} | kwargs
    try:
        return collect.refresh(run, source=source, **kwargs), run
    except Refused as error:
        return error, run


def facts(run, title):
    return dict(next(s for s in run.steps if s.title == title).facts)


def test_new_stories_are_fetched_read_saved_and_returned():
    source, model = Source({STAMPS[0]: [story(1), story(2)]}), Reads(**{"2": 0})
    feed, run = refresh(source, model)
    assert [s.title for s in run.steps] == ["Look for new files", "Fetch the headlines",
                                            "Keep what could matter", "Read each new story"]
    (only,) = feed.headlines
    assert (only.id, only.url, only.invented) == ("s1", "https://example.com/1", False)
    assert only.published == story(1).seen and only.reading.read_by == config.LLM_MODEL
    assert feed.counts == {"read": 2, "no_effect": 1, "set_aside": 0}
    assert feed.source == "live" and "gdeltproject.org" in feed.credit["url"]
    # The period ends with the newest file, and ages are measured from the time of the refresh
    assert "24 hours to 28 December 2026, 13:00 UTC" in feed.note
    assert "Ages are as of 28 December 2026, 15:00 UTC" in feed.note
    assert f"Read by {config.LLM_MODEL}." in feed.note
    assert source.saved.files == (STAMPS[0],) and source.saved.updated == NOW
    assert collect.saved_feed(source, now=lambda: NOW) == feed


def test_the_record_shows_what_the_model_was_sent_and_what_it_cost():
    _, run = refresh(Source({STAMPS[0]: [story(1), story(2)]}))
    step = run.steps[-1]
    assert step.prompt == reader.rulebook() and run.record()["ai_calls"] == 2
    assert json.loads(step.exchanges[0]["sent"]) == {"headline": step.exchanges[0]["title"]}
    found = facts(run, "Read each new story")
    assert [e["split"] for e in step.exchanges] == [
        {"cached": 1000, "new": 100, "thinking": 0, "answer": 50}] * 2
    assert found["Tokens"] == "2,300" and found["Cost at list price"] == "$0.0002"
    sifted = facts(run, "Keep what could matter")
    assert sifted["Under 0.60 close to any example"] == "2"
    assert sifted["Left out: A match report"] == "0.41, not close enough"


def test_a_story_is_never_read_twice_under_the_same_rules(monkeypatch):
    source, model = Source({STAMPS[0]: [story(1)]}), Reads()
    first, _ = refresh(source, model)
    again, run = refresh(source, model)
    assert len(model.asked) == 1 and again.headlines == first.headlines
    assert [s.title for s in run.steps] == ["Look for new files"]
    assert run.steps[0].detail == "Nothing new since the last refresh"
    monkeypatch.setattr(reader, "version", lambda: "new rules")
    refresh(source, model)
    assert len(model.asked) == 2


def test_a_click_fetches_the_newest_files_and_says_what_it_left(monkeypatch):
    monkeypatch.setattr(config, "NEWS_REFRESH_FILES", 3)
    source = Source({s: [story(n)] for n, s in enumerate(STAMPS)})
    _, run = refresh(source)
    assert source.fetched == sorted(STAMPS, reverse=True)[:3]
    assert facts(run, "Look for new files")["Older files not fetched now"].startswith("5;")
    refresh(source, every=True)
    assert len(source.saved.files) == 8


def test_a_click_reads_a_known_number_newest_first(monkeypatch):
    monkeypatch.setattr(config, "NEWS_REFRESH_FILES", 1)
    monkeypatch.setattr(config, "NEWS_PER_FILE", 2)
    source, model = Source({STAMPS[0]: [story(3), story(1), story(2)]}), Reads()
    feed, run = refresh(source, model)
    assert sorted(model.asked) == [story(1).title, story(2).title]
    assert facts(run, "Read each new story")["Still waiting"] == "1"
    assert feed.counts["read"] == 2  # an unread story is not counted as read
    refresh(source, model)
    assert len(model.asked) == 3


def test_one_failed_file_does_not_lose_the_others():
    files = {STAMPS[0]: [story(1)], STAMPS[1]: [story(2)]}
    source = Source(files, failed={STAMPS[1]: "failed (503)"})
    feed, run = refresh(source)
    assert len(feed.headlines) == 1 and source.saved.files == (STAMPS[0],)
    found = facts(run, "Fetch the headlines")
    assert found["File of 2026-12-28 13:15 not fetched"] == "failed (503)"


def test_no_file_at_all_is_refused_and_nothing_is_saved():
    source = Source({STAMPS[0]: [story(1)]}, failed={STAMPS[0]: "HTTP 503"})
    error, run = refresh(source)
    assert "HTTP 503" in str(error) and source.saved is None and run.status == "refused"


def test_an_unreachable_gdelt_is_refused_in_words():
    source = Source({STAMPS[0]: []})
    source.latest = lambda: (_ for _ in ()).throw(data.DownloadError("GDELT did not answer."))
    error, _ = refresh(source)
    assert str(error) == "GDELT did not answer. The headlines on screen are unchanged"


def test_a_failed_request_is_tried_next_time_and_a_bad_record_is_not():
    model = Reads(**{"1": llm.LLMError("down"), "2": 9})
    source = Source({STAMPS[0]: [story(1), story(2), story(3)]})
    feed, run = refresh(source, model)
    assert feed.counts == {"read": 2, "no_effect": 0, "set_aside": 1}
    found = facts(run, "Read each new story")
    assert found["Requests that failed, to be tried next time (cost not known)"] == "1"
    assert (found["Set aside after two refusals"], found["Asked twice"]) == ("1", "1")
    model.severity = {}
    model.asked.clear()
    feed, _ = refresh(source, model)
    assert model.asked == [story(1).title] and len(feed.headlines) == 2


def test_a_model_that_cannot_be_reached_is_refused():
    error, _ = refresh(Source({STAMPS[0]: [story(1)]}), Reads(**{"1": llm.LLMError("x")}))
    assert "could not be reached" in str(error)


def test_a_missing_key_is_said_in_words(monkeypatch):
    def missing(name):
        raise data.DownloadError(f"{name} is not set")

    monkeypatch.setattr(collect.data, "read_key", missing)
    error, _ = refresh(Source({STAMPS[0]: [story(1)]}), client=collect._client)
    assert "DEEPSEEK_API_KEY is not set" in str(error)
    monkeypatch.setattr(collect.data, "read_key", lambda name: "key")
    assert isinstance(collect._client(), reader.ThinkingDeepSeek)  # the reader that was scored


def test_other_sources_are_counted_and_nothing_saved_means_no_feed():
    feed, _ = refresh(Source({STAMPS[0]: [story(1, also=("a.com", "b.com"))]}))
    assert feed.headlines[0].also == 2
    assert collect.saved_feed(Source({})) is None
    assert collect.saved_feed(Source({}, saved=news.Saved(NOW, (), (story(1),), {}))) is None


def test_a_damaged_file_is_refused_in_words():
    source = Source({STAMPS[0]: []})
    source.load = lambda: (_ for _ in ()).throw(data.ValidationError("news.json is damaged"))
    with pytest.raises(Refused, match="damaged"):
        collect.saved_feed(source)
    error, run = refresh(source)
    assert "damaged" in run.steps[0].detail and run.steps[0].status == "refused"


def test_the_saved_record_is_plain_json():
    source = Source({STAMPS[0]: [story(1)]})
    refresh(source)
    assert json.loads(json.dumps(source.saved.readings)) == source.saved.readings
    assert replace(source.saved) == source.saved


def test_a_file_that_gdelt_skipped_does_not_block_later_refreshes():
    # A 404 for an older file means there is no such file; the newest one may only be late
    files = {STAMPS[0]: [story(1)], STAMPS[1]: [story(2)], STAMPS[2]: [story(3)]}
    source = Source(files, failed={STAMPS[1]: "failed (404)", STAMPS[2]: "failed (404)"})
    refresh(source)
    assert set(source.saved.files) == {STAMPS[0], STAMPS[1]}
    feed, run = refresh(source)
    assert source.fetched == [STAMPS[2]] and run.status != "refused"
    assert len(feed.headlines) == 1
    assert run.steps[1].detail == "0 headlines in 0 files"


def test_old_stories_are_dropped_by_the_feeds_clock_not_ours():
    # If GDELT stalls, our clock runs on. Dropping by it would fetch and read an old file again.
    source, seen = Source({STAMPS[0]: [story(1)]}), []
    source.prune = lambda saved, at: seen.append(at) or saved
    refresh(source, now=lambda: NOW + timedelta(days=3))
    assert seen == [datetime(2026, 12, 28, 13, 0, tzinfo=UTC)]


# --- found by the review of Step D4 -----------------------------------------------------------


def test_ages_are_true_when_the_dashboard_is_opened_days_later():
    source = Source({STAMPS[0]: [story(1)]})
    refresh(source)
    later = NOW + timedelta(days=3)
    feed = collect.saved_feed(source, now=lambda: later)
    assert feed.as_of == later and "Ages are as of 31 December 2026, 15:00 UTC" in feed.note
    assert "24 hours to 28 December 2026, 13:00 UTC" in feed.note


def test_readings_are_saved_as_they_come_so_a_crash_keeps_what_was_paid_for(monkeypatch):
    monkeypatch.setattr(config, "READ_SAVE_EVERY", 2)
    source = Source({STAMPS[0]: [story(n) for n in range(1, 6)]})
    model, real = Reads(), reader.read_all

    def dies(client, titles):
        if len(model.asked) >= 4:
            raise KeyboardInterrupt
        return real(client, titles)

    monkeypatch.setattr(reader, "read_all", dies)
    with pytest.raises(KeyboardInterrupt):
        refresh(source, model)
    assert len(source.saved.readings) == 4 and source.saved.files == (STAMPS[0],)
    monkeypatch.setattr(reader, "read_all", real)
    feed, _ = refresh(source, model)
    assert len(model.asked) == 5 and feed.counts["read"] == 5


@pytest.mark.parametrize("change", [
    {"quote": "words nobody wrote"}, {"drivers": [["weather", 1, ""]]}, {"severity": 9},
    {"drivers": [["company", 1, ["x"]]]}, {"drivers": 4}, {"reason": None}, None,
])
def test_one_damaged_record_is_set_aside_and_the_rest_are_shown(change):
    source = Source({STAMPS[0]: [story(1), story(2)]})
    refresh(source)
    record = source.saved.readings["s1"]["record"]
    source.saved.readings["s1"]["record"] = record | change if change else {"severity": 1}
    feed = collect.saved_feed(source)
    assert [h.id for h in feed.headlines] == ["s2"]
    assert feed.counts == {"read": 2, "no_effect": 0, "set_aside": 1}


def test_the_note_names_whoever_read_the_headlines():
    source = Source({STAMPS[0]: [story(1), story(2)]})
    refresh(source)
    source.saved.readings["s1"]["record"]["read_by"] = "an-older-model"
    assert f"Read by an-older-model and {config.LLM_MODEL}." in collect.saved_feed(source).note


def test_a_day_with_nothing_to_read_does_not_bring_back_invented_headlines():
    source = Source({STAMPS[0]: []})
    refresh(source)
    feed = collect.saved_feed(source)
    assert feed.source == "live" and feed.headlines == () and "Read by" not in feed.note


def test_a_refresh_that_finds_nothing_still_records_when_it_looked():
    source = Source({STAMPS[0]: [story(1)]})
    refresh(source)
    later = NOW + timedelta(minutes=10)
    feed, _ = refresh(source, now=lambda: later)
    assert source.saved.updated == feed.as_of == later


def test_a_file_named_for_a_time_ahead_of_us_does_not_date_the_note_in_the_future():
    feed, _ = refresh(Source({"20261228151500": [story(1)]}))
    assert "24 hours to 28 December 2026, 15:00 UTC" in feed.note
