"""Step D7 tests: the demo pack, and which recorded answer fits which screen (P17).

Prices, headlines and the model's answers are made up. No test uses the network.
"""

import json
import re
from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest

from agent import desk_agent, llm, pack
from api import demo
from api import live as live_api
from plab import config, data, desk_tools, market, news, retrieval
from plab.runlog import Refused
from tests.test_collect import NOW, STAMPS, Reads, Source, refresh, story
from tests.test_desk import make_shocks, make_tables
from tests.test_desk_agent import HOLDINGS, NoEmbedder, calls, says

SETTINGS = {"measure": lambda tables: make_shocks(), "today": lambda: date(2026, 12, 28)}
OPENING, EDITED = config.DEMO_QUESTIONS["opening"], config.DEMO_QUESTIONS["edited"]


class Script:
    """Answers every question the same way, or not at all."""

    def __init__(self, text="Gold is worth $6.0m [T1].\n\nVerdict: answered", error=None):
        self.text, self.error, self.asked = text, error, []

    def chat(self, messages, tools):
        if self.error:
            raise self.error
        if messages[-1]["role"] == "user":
            self.asked.append(messages[-1]["content"])
            return calls(HOLDINGS)
        return says(self.text)


@pytest.fixture
def live(tmp_path):
    """The folder a pack is made from: prices, headlines and the built page."""
    folder, tables = tmp_path / "live", make_tables()
    parts = {name: getattr(tables, name) for name in market.TABLES}
    name = data.content_hash(parts)
    (folder / name).mkdir(parents=True)
    for part, table in parts.items():
        table.to_parquet(folder / name / f"{part}.parquet")
    (folder / name / "manifest.json").write_text(json.dumps(
        {"snapshot": name, "downloaded": NOW.isoformat(), "last_close": "2026-12-24"}))
    (folder / "latest").write_text(name + "\n")
    source = Source({STAMPS[0]: [story(1), story(2)]})
    refresh(source, Reads())
    news.save(source.saved, folder / "news.json")
    site = tmp_path / "out"
    (site / "live").mkdir(parents=True)
    (site / "live" / "index.html").write_text("<h1>Test page</h1>")
    return folder


def make(live, model=None, **more):
    agent = desk_agent.DeskAgent(lambda: model or Script(), embedder=NoEmbedder,
                                 folder=live / "answers")
    return pack.build(live / "pack", live, live.parent / "out", agent, **SETTINGS, **more)


def failed(live):
    found = pack.check(live / "pack", NoEmbedder(), ports=(), **SETTINGS)
    return [c.name for c in found if not c.passed]


def screens(live):
    d = pack.open_desk(live / "pack", **SETTINGS)
    opening = d.screen
    d.set_weight(*config.DEMO_EDIT)
    return d, opening, d.screen


def test_a_pack_is_made_checked_and_opens_on_its_own_prices_and_headlines(live):
    model = Script()
    made = make(live, model)
    assert model.asked == [*OPENING, *EDITED]  # each once, in the order of the demo
    assert [r["status"] for r in made] == ["verified"] * 5
    assert failed(live) == []
    (live / "latest").write_text("gone")  # the pack does not lean on the folder it came from
    (live / "news.json").unlink()
    shown = pack.open_desk(live / "pack", **SETTINGS).latest()
    assert shown["portfolio"]["as_of"] == "2026-12-24" and shown["news"]["source"] == "live"
    assert "Ages are as of 28 December 2026, 15:00 UTC" in shown["news"]["note"]


def test_a_recorded_answer_is_found_for_the_same_question_and_screen(live):
    make(live)
    book, (d, opening, edited) = pack.Recordings(live / "pack"), screens(live)
    found = book.find("  what did my last CHANGE do ", edited)
    assert found["answer"]["text"] == "Gold is worth $6.0m [T1]."
    assert found["recorded"] == found["run"]["recorded"] == found["run"]["started"]
    assert found["answer"]["version"] == edited.version
    assert book.find(OPENING[0], opening) and book.find(OPENING[0], edited)
    assert book.find(EDITED[0], opening) is None  # nothing had been changed yet
    assert book.find("How much gold is there?", opening) is None
    d.reset()
    assert book.find(EDITED[0], d.screen) is None  # there is no last change any more
    assert all(book.find(q, d.screen) for q in OPENING)  # a rehearsal does not use the pack up
    assert all(i.previous_rank is None for i in d.screen.news.items)
    d.set_weight(*config.DEMO_EDIT)
    assert book.find(EDITED[0], d.screen)["answer"]["version"] == d.screen.version


def test_any_difference_on_screen_means_no_recorded_answer(live):
    make(live)
    book, (d, _, _) = pack.Recordings(live / "pack"), screens(live)
    d.set_weight("gold", 0.07)
    assert book.find(OPENING[1], d.screen) is None  # other holdings
    later = pack.open_desk(live / "pack", as_of=NOW.replace(hour=20), **SETTINGS)
    assert book.find(OPENING[0], later.screen) is None  # other ages, so other scores


def test_each_part_of_the_screen_counts(live):
    make(live)
    s = screens(live)[2]
    row, item, h = s.book.rows[0], s.news.items[0], s.feed.headlines[0]

    def book(b, **over):
        return replace(b, rows=(replace(b.rows[0], **over), *b.rows[1:]))

    def first(**over):
        return replace(s.news, items=(replace(item, **over), *s.news.items[1:]))

    other = {
        "snapshot": replace(s, snapshot="other"),
        "day": replace(s, market=replace(s.market, day=date(2026, 12, 23))),
        "units": replace(s, book=book(s.book, units=row.units + 1)),
        "value": replace(s, book=book(s.book, value=row.value + 1)),
        "close before": replace(s, previous=None),
        "score": replace(s, news=first(score=item.score * 1.01)),
        "effect": replace(s, news=first(net=-item.net)),
        "reading": replace(s, news=first(headline=replace(
            item.headline, reading=replace(item.headline.reading, reason="Other.")))),
        "ages": replace(s, news=replace(s.news, as_of=NOW.replace(hour=16))),
        "not ranked": replace(s, feed=replace(s.feed, no_effect=(h,))),
        "last action": replace(s, change=replace(s.change, action="Other")),
        "what it replaced": replace(s, change=replace(
            s.change, before=book(s.change.before, units=1.0))),
        "no change": replace(s, change=None),
    }
    same = pack.fingerprint(s)
    assert pack.fingerprint(replace(s, version=99)) == same
    assert [k for k, v in other.items() if pack.fingerprint(v) == same] == []


def test_the_download_for_the_close_before_is_packed_and_used(live):
    tables = make_tables()
    parts = {name: getattr(tables, name) for name in market.TABLES}
    parts["levels"] = tables.levels.assign(value=tables.levels["value"] * 1.01)
    name = data.content_hash(parts)
    (live / name).mkdir()
    for part, table in parts.items():
        table.to_parquet(live / name / f"{part}.parquet")
    day = tables.close.index[-2].date()
    (live / name / "manifest.json").write_text(json.dumps(
        {"snapshot": name, "downloaded": NOW.isoformat(), "last_close": str(day)}))
    pack._copy(live / "copy", live, live.parent / "out")
    levels = pack.open_desk(live / "copy", **SETTINGS)._levels_in_use(day)
    assert levels["value"].tolist() == parts["levels"]["value"].tolist()


def rehash(folder):
    """What someone would have to do to hide a change from the file check."""
    about = json.loads((folder / "manifest.json").read_text())
    (folder / "manifest.json").write_text(json.dumps(about | {"files": pack._hashes(folder)}))


def test_a_pack_without_its_page_or_real_headlines_is_refused(live):
    make(live)
    (live / "pack" / "site" / "live" / "index.html").unlink()
    (live / "pack" / "news.json").unlink()
    rehash(live / "pack")
    found = {c.name: c.found for c in pack.check(live / "pack", NoEmbedder(), (), **SETTINGS)}
    assert "page is not in the pack" in found["Files"]
    assert "headlines cannot be used" in found["Recorded answers"]


@pytest.mark.parametrize("damage, name", [
    (lambda p: (p / "news.json").write_text("{}"), "Files"),
    (lambda p: (p / "site" / "live" / "index.html").unlink(), "Files"),
    (lambda p: (p / "manifest.json").write_text("{"), "Files"),
    (lambda p: (p / "manifest.json").unlink(), "Files"),
])
def test_a_missing_or_damaged_file_is_found_before_the_demo(live, damage, name):
    make(live)
    damage(live / "pack")
    assert name in failed(live)


def test_a_recording_that_no_longer_fits_its_screen_is_found_before_the_demo(live, monkeypatch):
    make(live)
    monkeypatch.setattr(config, "DEMO_EDIT", ("sp500_put", 0.012))
    assert failed(live) == ["Recorded answers"]


def test_a_missing_search_model_and_a_port_in_use_are_found(live):
    make(live)

    class Gone(NoEmbedder):
        def query(self, text):
            raise ValueError("no such model")

    import socket
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        found = pack.check(live / "pack", Gone(), ports=(port,), **SETTINGS)
    assert [c.name for c in found if not c.passed] == ["Search model", f"Port {port}"]


def test_a_flagged_first_answer_is_kept_as_it_came(live):
    made = make(live, Script("Gold is worth $7.7m [T1].\n\nVerdict: answered"))
    assert {r["status"] for r in made} == {"flagged"}
    assert failed(live) == []


def test_a_pack_that_cannot_be_finished_leaves_the_last_one(live):
    make(live)
    before = (live / "pack" / "manifest.json").read_text()
    with pytest.raises(Refused, match="could not be reached"):
        make(live, Script(error=llm.LLMError("no route")))
    assert (live / "pack" / "manifest.json").read_text() == before and failed(live) == []


def test_a_new_pack_that_fails_its_check_does_not_replace_the_last_one(live, monkeypatch):
    make(live)
    before = (live / "pack" / "manifest.json").read_text()
    prints = iter(range(100))
    with monkeypatch.context() as m:
        m.setattr(pack, "fingerprint", lambda screen: str(next(prints)))
        with pytest.raises(Refused, match="failed its check"):
            make(live)
    assert (live / "pack" / "manifest.json").read_text() == before and failed(live) == []


def test_a_swap_that_fails_or_is_stopped_keeps_the_last_pack(live, monkeypatch):
    make(live)
    before = (live / "pack" / "manifest.json").read_text()
    real = pack.Path.rename

    def rename(path, target):
        if path.name.endswith(".new"):
            raise OSError("disk")
        return real(path, target)

    with monkeypatch.context() as m:
        m.setattr(pack.Path, "rename", rename)
        with pytest.raises(OSError):
            make(live)
    assert (live / "pack" / "manifest.json").read_text() == before
    (live / "pack").rename(live / "pack.old")  # as if killed between the two renames
    with pytest.raises(Refused):
        make(live, Script(error=llm.LLMError("no route")))
    assert (live / "pack" / "manifest.json").read_text() == before


def test_the_page_can_change_without_asking_again(live):
    make(live)
    pages, kept = live.parent / "out" / "live" / "index.html", live / "pack" / "recordings.json"
    before = kept.read_text()
    pages.write_text("<h1>New page</h1>")
    pack.update_page(live / "pack", live.parent / "out", **SETTINGS)
    assert "New page" in (live / "pack" / pack.PAGE).read_text()
    assert kept.read_text() == before and failed(live) == []
    kept.write_text("[]")
    with pytest.raises(ValueError, match="changed since"):
        pack.update_page(live / "pack", live.parent / "out", **SETTINGS)


def test_without_real_headlines_no_pack_is_made(live):
    (live / "news.json").unlink()
    model = Script()
    with pytest.raises(Refused, match="make news"):
        make(live, model)
    assert model.asked == []  # nothing is paid for


def test_the_demo_server_offers_the_recorded_answer(live, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(live_api.collect, "_embedder", NoEmbedder)  # else the real one loads
    make(live)
    agent = desk_agent.DeskAgent(lambda: Script(error=llm.LLMError("no route")),
                                 embedder=NoEmbedder, folder=live / "answers",
                                 recorded=pack.Recordings(live / "pack").find)
    app = demo.create(lambda: pack.open_desk(live / "pack", **SETTINGS), lambda: agent)
    client = TestClient(app)
    sent = client.post("/live/ask", json={"question": OPENING[0]}).text.splitlines()
    last = json.loads(sent[-1])
    assert last["answer"] is None and last["run"]["status"] == "refused"
    assert last["recorded"]["answer"]["status"] == "verified"


def test_the_demo_server_is_wired_to_the_pack(monkeypatch):
    """Each part has a default that would leave it out unnoticed."""
    given, opened = {}, SimpleNamespace()
    monkeypatch.setattr(demo.main, "create_app", lambda **parts: parts)
    monkeypatch.setattr(demo.live, "warm", lambda d: ("warm", d))
    monkeypatch.setattr(demo.pack, "Recordings", lambda: SimpleNamespace(find="find"))
    monkeypatch.setattr(demo.desk_agent, "DeskAgent", lambda **parts: given.update(parts))
    app = demo.create(lambda: opened)
    app["make_desk_agent"]()
    assert app["make_desk"]() == ("warm", opened) and given == {"recorded": "find"}
    assert demo.create.__defaults__[0] is pack.open_desk


def test_the_make_commands_use_the_same_ports_and_folder():
    text = (data.DATA_DIR.parent / "Makefile").read_text().split("demo-api:")[1]
    server, page = config.DEMO_PORTS
    assert re.search(rf"api\.demo:create --port {server}\b", text)
    assert re.search(rf"http\.server {page} .*data/{config.LIVE_DIR}/{config.DEMO_DIR}/site", text)


def test_the_search_model_is_kept_in_a_lasting_folder(monkeypatch):
    fastembed = pytest.importorskip("fastembed")
    asked = {}
    monkeypatch.setattr(fastembed, "TextEmbedding", lambda name, **more: asked.update(more))
    retrieval.LocalEmbedder().load()
    assert asked == {"cache_dir": str(data.DATA_DIR / config.MODEL_DIR)}


def test_the_page_offers_the_questions_that_are_recorded():
    page = (data.DATA_DIR.parent / "web/components/desk/agent.tsx").read_text()
    for question in {*OPENING, *EDITED}:
        assert f'"{question}"' in page


def test_what_the_page_says_about_the_system_matches_the_code():
    web = data.DATA_DIR.parent / "web"
    strip = (web / "lib/strip.ts").read_text()
    assert len(desk_tools.TOOLS) == 9
    for said in ("a list of nine tools", "nine, read-only", "Nine read-only tools"):
        assert said in strip
    readers = re.findall(r"Up to (\d+) headlines are read at once", strip)
    assert readers == [str(config.READ_WORKERS)]
    holding, weight = config.DEMO_EDIT
    offered = f'const TRY = {{ id: "{holding}", weight: {weight} }};'
    assert offered in (web / "components/desk/holdings.tsx").read_text()
