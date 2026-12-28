"""Step D4 tests: fetching GDELT's files, cleaning titles, and choosing which are read (P14, P16).

Made-up headlines with answers worked out by hand; no test touches the network or loads the real
model. `Fake` gives each title a chosen closeness to the one example, and a direction of its own:
two titles in different directions are different stories, two in the same direction are one.
"""

import io
import json
import math
import struct
import time
import zipfile
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError

import numpy as np
import pytest

from plab import config, data, news
from plab.news import Raw, Saved, Sifted, Story

EARLY, LATE = "20261228001500", "20261228003000"
NEWEST = "20261228004500"
T = datetime(2026, 12, 28, 0, 45, tzinfo=UTC)
EXAMPLE = "one example headline here"


# --- helpers ---------------------------------------------------------------------------------


def row(title="Fed holds rates steady again", url="https://a.com/1", source="a.com", columns=27,
        extras="<PAGE_TITLE>{}</PAGE_TITLE>") -> str:
    cells = ["x"] * columns
    cells[3], cells[4], cells[-1] = source, url, "<A>1</A>" + extras.format(title) + "<B>2</B>"
    return "\t".join(cells)


def zipped(*rows, method=zipfile.ZIP_DEFLATED, files=1) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as archive:
        for i in range(files):
            body = "\n".join(rows).encode("utf-8", "surrogateescape")
            archive.writestr(f"{i}.gkg.csv", body)
    return out.getvalue()


def raw(title, stamp=EARLY, source="a.com") -> Raw:
    seen = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    return Raw(title, f"https://{source}/x", source, seen)


def files(**titles) -> dict:
    """files(early=[...], late=[...]) -> raws by stamp. An item is a title or (title, source)."""
    stamps = {"early": EARLY, "late": LATE}
    return {stamps[k]: [raw(t, stamps[k]) if isinstance(t, str) else raw(t[0], stamps[k], t[1])
                        for t in v] for k, v in titles.items()}


def story(title, seen=T, source="a.com", also=()) -> Story:
    return Story(news.story_id(title), title, f"https://{source}/x", source, seen, 0.7, "rates",
                 also)


class Fake:
    """`placed` maps a title to (closeness to the example, its own direction from 1 up)."""

    model = "fake"

    def __init__(self, placed):
        self.placed, self.calls = {EXAMPLE: (1.0, 1)} | placed, []

    def passages(self, texts):
        self.calls.append(list(texts))
        out = np.zeros((len(texts), 64))
        for i, text in enumerate(texts):
            closeness, direction = self.placed[text]
            out[i, 0] = closeness
            out[i, direction] = math.sqrt(1 - closeness**2)
        return out

    def query(self, text):
        raise AssertionError("headlines are compared with headlines, not as a query")


@pytest.fixture(autouse=True)
def one_example(monkeypatch):
    monkeypatch.setattr(config, "NEWS_EXAMPLES", {"rates": (EXAMPLE,)})


def adds_up(s: Sifted) -> bool:
    return s.rows == s.short + s.repeated + s.dropped + s.merged + s.over + len(s.new)


# --- which files -----------------------------------------------------------------------------


LAST_UPDATE = (b"1 aa http://data.gdeltproject.org/gdeltv2/20261228004500.export.CSV.zip\n"
               b"2 bb http://data.gdeltproject.org/gdeltv2/20261228004500.gkg.csv.zip\n")


def test_latest_reads_the_newest_stamp_over_https():
    asked = []
    assert news.latest(lambda url: asked.append(url) or LAST_UPDATE) == NEWEST
    assert asked == ["https://data.gdeltproject.org/gdeltv2/lastupdate.txt"]


@pytest.mark.parametrize("body", [b"", b"1 aa http://x/20261228004500.export.CSV.zip",
                                  b"1 aa http://x/20269928004500.gkg.csv.zip"])
def test_latest_refuses_a_reply_without_a_real_stamp(body):
    with pytest.raises(data.DownloadError, match="newest"):
        news.latest(lambda url: body)


def test_latest_reports_a_failed_request_plainly():
    def get(url):
        raise HTTPError(url, 503, "busy", {}, None)
    with pytest.raises(data.DownloadError, match=r"\(503\)"):
        news.latest(get)


def test_a_reason_that_is_already_plain_is_passed_on():
    def get(url):
        raise data.DownloadError("The reply is too large")
    assert news.fetch([NEWEST], get) == ({}, {NEWEST: "The reply is too large"})


def test_missing_covers_24_hours_newest_first():
    stamps = news.missing(NEWEST, [])
    assert len(stamps) == 96  # 24 hours of 15-minute files
    assert stamps[:3] == ["20261228004500", "20261228003000", "20261228001500"]
    assert stamps[-1] == "20261227010000"


def test_missing_leaves_out_what_we_have_then_cuts():
    assert news.missing(NEWEST, {LATE}, 2) == [NEWEST, EARLY]
    assert news.missing(NEWEST, news.missing(NEWEST, [])) == []
    assert news.missing(NEWEST, [], 0) == []


# --- fetching --------------------------------------------------------------------------------


def test_one_failed_file_does_not_lose_the_others():
    def get(url):
        if EARLY in url:
            raise HTTPError(url, 404, "missing", {}, None)
        if LATE in url:
            return b"not a zip"
        assert url == f"https://data.gdeltproject.org/gdeltv2/{NEWEST}.gkg.csv.zip"
        return zipped(row())
    found, failed = news.fetch([NEWEST, LATE, EARLY], get)
    assert list(found) == [NEWEST] and found[NEWEST][0].seen == T
    assert list(failed) == [LATE, EARLY]
    assert "404" in failed[EARLY] and "zip" in failed[LATE]


def test_fetch_uses_the_configured_number_of_workers(monkeypatch):
    seen, real = [], news.ThreadPoolExecutor
    monkeypatch.setattr(news, "ThreadPoolExecutor", lambda n: seen.append(n) or real(n))
    news.fetch([NEWEST], lambda url: zipped(row()))
    assert seen == [config.NEWS_FETCH_WORKERS]


class Response(io.BytesIO):
    def __init__(self, body, url):
        super().__init__(body)
        self.url = url

    def geturl(self):
        return self.url


def test_http_bytes_sends_no_personal_details(monkeypatch):
    sent = []

    def urlopen(request, timeout):
        sent.append((request.full_url, dict(request.header_items()), timeout))
        return Response(b"body", request.full_url)
    monkeypatch.setattr(news.urllib.request, "urlopen", urlopen)
    assert news.http_bytes("https://x.org/f") == b"body"
    assert sent == [("https://x.org/f", {"User-agent": "plab"}, config.HTTP_TIMEOUT_SECONDS)]


def test_http_bytes_refuses_plain_http_and_huge_files(monkeypatch):
    monkeypatch.setattr(config, "NEWS_MAX_BYTES", 4)
    monkeypatch.setattr(news.urllib.request, "urlopen",
                        lambda request, timeout: Response(b"12345", "https://x.org/f"))
    with pytest.raises(data.DownloadError, match="large"):
        news.http_bytes("https://x.org/f")
    monkeypatch.setattr(news.urllib.request, "urlopen",
                        lambda request, timeout: Response(b"1234", "http://x.org/f"))
    with pytest.raises(data.DownloadError, match="HTTPS"):
        news.http_bytes("https://x.org/f")


# --- reading a file --------------------------------------------------------------------------


def test_parse_keeps_title_link_source_and_the_files_time():
    assert news.parse(zipped(row()), NEWEST) == [
        Raw("Fed holds rates steady again", "https://a.com/1", "a.com", T)]


def test_parse_skips_malformed_rows_and_survives_bad_text():
    rows = [row(columns=26), row(columns=28), "", row(extras="no title {}"), row("Bad \udcff byte"),
            row() + "\tone more"]
    assert [r.title for r in news.parse(zipped(*rows), NEWEST)] == ["Bad � byte"]


@pytest.mark.parametrize("url, kept", [
    ("http://a.com/1", True), ("HTTPS://a.com/1", True), ("javascript:alert(1)", False),
    ("ftp://a.com", False), ("https://", False), ("https:///path", False), ("", False),
    ("https://a.com/a b", False), ("https://a.com/\u202egpj", False), ("a.com/1", False)])
def test_parse_keeps_only_ordinary_web_addresses(url, kept):
    assert news.parse(zipped(row(url=url)), NEWEST)[0].url == (url if kept else "")


def test_parse_removes_hidden_characters_from_the_source():
    assert news.parse(zipped(row(source="a\u202e.com ")), NEWEST)[0].source == "a.com"


def test_parse_refuses_a_large_file_before_unzipping_it(monkeypatch):
    blob = zipped(row())
    size = len(row())
    monkeypatch.setattr(config, "NEWS_MAX_BYTES", size)
    assert len(news.parse(blob, NEWEST)) == 1
    monkeypatch.setattr(config, "NEWS_MAX_BYTES", size - 1)
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda *a: pytest.fail("it was unzipped"))
    with pytest.raises(data.ValidationError, match="large"):
        news.parse(blob, NEWEST)


def understated(blob: bytes) -> bytes:
    """The same zip, claiming that its file is 10 bytes long."""
    at = blob.index(b"PK\x01\x02") + 24
    return blob[:at] + struct.pack("<I", 10) + blob[at + 4:]


@pytest.mark.parametrize("blob", [
    b"", b"not a zip", zipped(row())[:-30], zipped(row(), files=2), zipped(row(), files=0),
    zipped(row(), method=zipfile.ZIP_BZIP2), understated(zipped(row()))])
def test_parse_refuses_a_damaged_or_unusual_zip(blob):
    with pytest.raises(data.ValidationError, match="zip"):
        news.parse(blob, NEWEST)


# --- cleaning a title ------------------------------------------------------------------------


@pytest.mark.parametrize("title, expected", [
    ("AT&amp;T  shares\n fall&#8217;s most ", "AT&T shares fall’s most"),
    ("Fed \u202eraises\u202c ra\u200btes\x00 again\x85 today", "Fed raises rates again today"),
    ("Tom &amp;lt; Jerry stays escaped once", "Tom &lt; Jerry stays escaped once"),
    # a site name goes
    ("Gold slips as dollar firms – Ghanamma.com", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms | www.wenxuecity.com", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms - Taipei Times", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms — Star of Mysore", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms | The Border Mail", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms | ArchDaily", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms - Wall Street Journal", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms :: Mix 99.3 FM", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms | Local News | Herald-Zeitung", "Gold slips as dollar firms"),
    ("Gold slips as dollar firms | Voice of the Valley", "Gold slips as dollar firms"),
])
def test_clean(title, expected, monkeypatch):
    monkeypatch.setattr(config, "NEWS_EXAMPLES", {"equities": ("Wall Street on edge of the drop",)})
    assert news.clean(title) == expected


@pytest.mark.parametrize("title", [
    "Fed holds rates - Reuters",  # three words would be left
    "Fed keeps rates on hold - and markets shrug",  # lower case: the sentence goes on
    "Bank shares fall again today – Powell Speaks",  # nothing says it is a site
    "Oil climbs again this week | gold is steady",
    "Bank shares climb again today | more to come",
    "Fed keeps rates on hold | Gold Price Slips",  # words our examples use: may be news
    "Fed keeps rates on hold – Post Office Gold Sale",
    "Fed keeps rates unchanged | The Long Story Of How It Got There",  # longer than the rest
    "Long-term yields climb in Asia-Pacific trade",  # a hyphen inside a word
    "Bank profits climb again this quarter - J.P.Morgan",
    "Bank profits climb again this quarter in the U.S.",
])
def test_clean_leaves_what_may_be_part_of_the_headline(title, monkeypatch):
    monkeypatch.setattr(config, "NEWS_EXAMPLES", {"gold": ("Gold prices slip on demand",)})
    assert news.clean(title) == title


def test_clean_cuts_a_long_title_at_a_word(monkeypatch):
    monkeypatch.setattr(config, "NEWS_MAX_CHARS", 10)
    assert news.clean("abcde fghi jkl") == "abcde fghi"  # exactly ten characters fit
    assert news.clean("abcde fghij kl") == "abcde"
    assert news.clean("abcdefghijklm") == "abcdefghij"
    assert news.clean("abcdefghij") == "abcdefghij"


def test_story_id_is_short_and_never_changes():
    assert news.story_id("Fed holds rates") == "e63d4c5ce3d6"
    assert news.story_id("Fed holds rates") != news.story_id("Fed holds rate")


# --- choosing what is read -------------------------------------------------------------------


def test_every_row_is_counted_once_and_the_counts_add_up(monkeypatch):
    monkeypatch.setattr(config, "NEWS_PER_FILE", 2)
    fake = Fake({"close story number one": (0.9, 1), "close story number two": (0.8, 2),
                 "close story number three": (0.7, 3), "nothing to do with markets": (0.3, 4),
                 "close story number one again": (0.91, 1)})
    s = news.sift(files(early=["close story number one", "close story number two", "too short",
                               "close story number three", "nothing to do with markets",
                               "Close story number ONE!"],
                        late=["close story number one again"]), [], fake)
    assert [n.title for n in s.new] == ["close story number one", "close story number two"]
    assert (s.rows, s.short, s.repeated, s.dropped, s.merged, s.over) == (7, 1, 1, 1, 1, 1)
    assert adds_up(s) and s.stories == s.new


def test_a_new_story_carries_its_closeness_driver_time_and_link(monkeypatch):
    monkeypatch.setattr(config, "NEWS_EXAMPLES", {"gold": ("far away example title",),
                                                  "rates": ("another far example title", EXAMPLE)})
    fake = Fake({"a close enough title": (0.75, 2), "far away example title": (0.0, 5),
                 "another far example title": (0.0, 6)})
    [s] = news.sift(files(early=["a close enough title"]), [], fake).new
    assert s.closeness == pytest.approx(0.75) and type(s.closeness) is float
    assert (s.nearest, s.also, s.source) == ("rates", (), "a.com")
    assert (s.id, s.url) == (news.story_id(s.title), "https://a.com/x")
    assert s.seen == datetime(2026, 12, 28, 0, 15, tzinfo=UTC)


def test_the_limits_themselves_count_as_close_and_as_the_same(monkeypatch):
    monkeypatch.setattr(config, "NEWS_CLOSE", 0.5)
    fake = Fake({"exactly at the limit": (0.5, 2), "just below the limit": (0.4999, 3)})
    s = news.sift(files(early=list(fake.placed)[1:]), [], fake)
    assert [n.title for n in s.new] == ["exactly at the limit"] and s.dropped == 1
    fake = Fake({"known story about rates": (1.0, 2), "same story about rates": (0.75, 3)})
    for same, merged in ((0.75, 1), (0.7501, 0)):
        monkeypatch.setattr(config, "NEWS_SAME", same)
        s = news.sift(files(early=["same story about rates"]),
                      [story("known story about rates")], fake)
        assert s.merged == merged


def test_the_first_seen_is_kept_whatever_order_the_files_arrive_in():
    fake = Fake({"first version of story": (0.7, 2), "later version of story": (0.72, 2)})
    batch = files(late=[("later version of story", "b.com")],
                  early=[("first version of story", "a.com")])
    s = news.sift(batch, [], fake)
    assert [(n.title, n.also) for n in s.new] == [("first version of story", ("b.com",))]


def test_a_repeat_adds_its_source_once_and_never_the_storys_own():
    title = "one title many papers"
    s = news.sift(files(early=[(title, "a.com"), (title, "b.com"), (title, "a.com")],
                        late=[(title, "b.com"), (title, "c.com"), (title, "")]), [],
                  Fake({title: (0.8, 2)}))
    assert s.new[0].also == ("b.com", "c.com") and s.repeated == 5


def test_a_sign_can_be_the_only_difference_between_two_titles():
    fake = Fake({"Oil price today: +3%": (0.8, 2), "Oil price today: -3%": (0.8, 3)})
    s = news.sift(files(early=["Oil price today: +3%", "Oil price today: -3%"]), [], fake)
    assert (len(s.new), s.repeated) == (2, 0)


def test_a_match_joins_a_known_story_without_using_the_cap(monkeypatch):
    monkeypatch.setattr(config, "NEWS_PER_FILE", 1)
    hours_ago = T - timedelta(hours=5)
    known = [story("other known story here", hours_ago, also=("z.com",)),
             story("known story about rates", hours_ago, also=("z.com",))]
    fake = Fake({"known story about rates": (0.8, 2), "same story about rates": (0.82, 2),
                 "new story about banks": (0.7, 3), "other known story here": (0.8, 4)})
    s = news.sift(files(early=[("same story about rates", "b.com"), "new story about banks"]),
                  known, fake)
    assert [n.title for n in s.new] == ["new story about banks"]
    assert (s.merged, s.over) == (1, 0) and adds_up(s)
    assert s.stories == (known[0], replace(known[1], also=("z.com", "b.com")), s.new[0])
    assert known[1].also == ("z.com",)


def test_an_older_file_read_later_moves_the_storys_first_sighting_back():
    fake = Fake({"known story about rates": (0.8, 2), "same story about rates": (0.8, 2)})
    batch = files(early=["same story about rates"])
    [late] = news.sift(batch, [story("known story about rates")], fake).stories
    assert late.seen == batch[EARLY][0].seen and late.title == "known story about rates"
    older = T - timedelta(hours=5)
    [kept] = news.sift(batch, [story("known story about rates", older)], fake).stories
    assert kept.seen == older


def test_a_title_joins_the_story_it_matches_best_and_ties_go_by_title(monkeypatch):
    monkeypatch.setattr(config, "NEWS_SAME", 0.5)
    fake = Fake({"b known story here": (0.8, 2), "a known story here": (0.8, 3),
                 "c known story here": (0.75, 4), "title nearest to c": (0.75, 4),
                 "title between a and b": (1.0, 5)})
    known = [story(t) for t in ("b known story here", "a known story here", "c known story here")]
    for title, joined in (("title nearest to c", 2), ("title between a and b", 1)):
        s = news.sift(files(early=[(title, "new.com")]), known, fake)
        assert [bool(x.also) for x in s.stories].index(True) == joined


def test_the_cap_is_per_file_and_goes_to_the_closest(monkeypatch):
    monkeypatch.setattr(config, "NEWS_PER_FILE", 1)
    fake = Fake({"b equally close title": (0.8, 2), "a equally close title": (0.8, 3),
                 "less close early title": (0.7, 4), "less close late title": (0.65, 5)})
    s = news.sift(files(early=["less close early title", "b equally close title",
                               "a equally close title"], late=["less close late title"]), [], fake)
    assert [n.title for n in s.new] == ["a equally close title", "less close late title"]
    assert s.over == 2


def test_examples_show_what_was_nearly_kept(monkeypatch):
    monkeypatch.setattr(config, "NEWS_PER_FILE", 0)
    low = {f"dropped title number {i}": (0.3 + i / 100, i + 1) for i in range(7)}
    high = {f"capped title number {i}": (0.7 + i / 100, i + 10) for i in range(7)}
    s = news.sift(files(early=[*low, *high]), [], Fake(low | high))
    assert [t for t, _, _ in s.examples] == (
        [f"dropped title number {i}" for i in (6, 5, 4, 3, 2)]
        + [f"capped title number {i}" for i in (6, 5, 4, 3, 2)])
    assert s.examples[0][1] == pytest.approx(0.36)
    assert "close" in s.examples[0][2] and "cap" in s.examples[5][2].lower()


def test_each_distinct_title_is_embedded_once_shortest_first():
    fake = Fake({"a much longer title than that": (0.8, 2), "a short title here": (0.7, 3),
                 "known story about rates": (0.8, 4)})
    news.sift(files(early=["a much longer title than that", "a short title here"],
                    late=["a short title here"]), [story("known story about rates")], fake)
    [texts] = fake.calls
    assert texts == ["a short title here", "known story about rates", EXAMPLE,
                     "a much longer title than that"]


def test_nothing_to_compare_never_loads_the_model():
    known = (story("known story about rates"),)
    s = news.sift(files(early=["too short"]), known, None)
    assert s == Sifted((), known, 1, 1, 0, 0, 0, 0, ())
    assert news.sift({}, known, None).rows == 0


def test_row_order_and_repetition_do_not_change_the_result():
    placed = {f"title number {i} here": (0.6 + (i % 4) / 10, i % 9 + 1) for i in range(20)}
    batch = files(early=list(placed))
    first = news.sift(batch, [], Fake(placed))
    assert news.sift(batch, [], Fake(placed)) == first
    assert news.sift(files(early=list(placed)[::-1]), [], Fake(placed)).new[0] == first.new[0]


# --- saving ----------------------------------------------------------------------------------


SAVED = Saved(T, (EARLY, LATE), (story("Fed holds “rates”", also=("b.com",)),),
              {news.story_id("Fed holds “rates”"): {"severity": 2, "drivers": []}})


def test_what_is_saved_is_what_is_loaded(tmp_path):
    path = tmp_path / "live" / "news.json"
    news.save(SAVED, path)
    assert news.load(path) == SAVED
    assert [p.name for p in path.parent.iterdir()] == ["news.json"]


def test_the_default_place_is_the_git_ignored_live_folder():
    assert news.NEWS_PATH == data.DATA_DIR / "live" / "news.json"
    assert news.load.__defaults__ == news.save.__defaults__[-1:] == (news.NEWS_PATH,)


def test_no_file_is_not_an_error(tmp_path):
    assert news.load(tmp_path / "news.json") is None


def test_a_failed_save_keeps_the_old_file_and_leaves_nothing_behind(tmp_path, monkeypatch):
    path = tmp_path / "news.json"
    news.save(SAVED, path)

    def full(*_):
        raise OSError("disk full")
    monkeypatch.setattr(news.os, "replace", full)
    with pytest.raises(OSError, match="disk full"):
        news.save(replace(SAVED, files=()), path)
    assert news.load(path) == SAVED
    assert [p.name for p in tmp_path.iterdir()] == ["news.json"]


def damaged(**changes) -> str:
    body = {"updated": T.isoformat(), "files": [EARLY], "stories": [], "readings": {}}
    return json.dumps(body | changes)


STORED = {"id": "x", "title": "t", "url": "", "source": "a.com", "seen": T.isoformat(),
          "closeness": 0.7, "nearest": "rates", "also": []}


@pytest.mark.parametrize("text", [
    "", "{", "[]", "{}", "\udcff", damaged(updated="yesterday"), damaged(updated=5),
    damaged(updated="2026-12-28T00:45:00"), damaged(files=["today"]), damaged(files=None),
    damaged(stories=[{"id": "x"}]), damaged(stories=[STORED | {"seen": "2026-12-28T00:45:00"}]),
    damaged(stories=[STORED | {"closeness": "high"}]), damaged(stories=[STORED | {"title": 5}]),
    damaged(stories=[STORED | {"also": [1]}]), damaged(stories=[STORED | {"more": 1}]),
    damaged(readings=[]), damaged(readings={"x": 1})])
def test_a_damaged_file_is_refused_plainly(tmp_path, text):
    path = tmp_path / "news.json"
    path.write_bytes(text.encode("utf-8", "surrogateescape"))
    with pytest.raises(data.ValidationError, match="damaged"):
        news.load(path)


def test_the_damage_tests_start_from_a_file_that_loads(tmp_path):
    path = tmp_path / "news.json"
    path.write_text(damaged(stories=[STORED]))
    assert news.load(path).stories[0].seen == T


def test_prune_drops_what_is_older_than_a_day():
    edge = T - timedelta(hours=config.NEWS_HOURS)
    old, kept, fresh = (story("too old to keep", edge - timedelta(seconds=1)),
                        story("exactly one day old", edge), story("fresh story", T))
    saved = Saved(T, ("20261227003000", "20261227004500", NEWEST), (old, kept, fresh),
                  {s.id: {"title": s.title} for s in (old, kept)})
    assert news.prune(saved, T) == Saved(T, ("20261227004500", NEWEST), (kept, fresh),
                                         {kept.id: {"title": kept.title}})


def test_a_very_long_title_is_cut_before_it_is_cleaned():
    # Taking site names off one at a time is slow on a title of a hundred thousand characters
    long = "Oil prices jump after a strike" + " | Daily News" * 20_000
    began = time.perf_counter()
    assert len(news.clean(long)) <= config.NEWS_MAX_CHARS
    assert time.perf_counter() - began < 2
    assert "\ud800" not in news.clean("Oil prices \ud800 jump again")
