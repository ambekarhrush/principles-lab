"""The demo pack: one screen, and the agent's real answers about it, kept for a room with no
connection (P17, Step D7).

    build:  copy prices, headlines and the built page -> ask each question once -> check
    check:  every file as it was packed -> repeat the demo's edit -> each recorded answer still fits

Prices, the ranking and every edit are worked out live in the demo, as always. Only the agent
needs a connection, so only its answers are recorded. The pack is git-ignored: it holds vendor
prices and headlines.

`make demo-pack` builds it, `make demo-page` changes only its page, and `make demo` checks it and
starts from it.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import socket
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from agent import collect, desk_agent
from plab import config, data, desk, market, news, retrieval
from plab.runlog import Refused

PACK = market.LIVE_DIR / config.DEMO_DIR
SITE = data.DATA_DIR.parent / "web" / "out"
PAGE = "site/live/index.html"


@dataclass(frozen=True)
class Check:
    name: str
    found: str
    passed: bool


# --- the screen a recorded answer belongs to --------------------------------------------------


def fingerprint(screen: desk.Screen) -> str:
    """Everything an answer could be about, as one hash: holdings, prices, headlines with their
    scores, and the last change. Nine digits, so the same edit made twice gives the same hash."""
    def held(book) -> list:
        return [(r.id, f"{r.units:.9g}", f"{r.value:.9g}") for r in book.rows] if book else []

    c, n = screen.change, screen.news
    seen = [screen.snapshot, str(screen.market.day), held(screen.book), held(screen.previous),
            n.as_of.isoformat(), [(i.headline.id, i.headline.headline, i.rank, f"{i.score:.9g}")
                                  for i in n.items],
            [(repr(i.headline.reading), i.headline.source, f"{i.net:.9g}") for i in n.items],
            [(h.id, h.headline) for h in screen.feed.no_effect],
            [c.action, held(c.before)] if c else None]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()[:16]


def _same(question: str) -> str:
    """A question as it is compared: capitals, spaces and the question mark do not matter."""
    return " ".join(question.split()).casefold().rstrip("?. ")


class Recordings:
    def __init__(self, folder: Path = PACK):
        self._all = json.loads((folder / "recordings.json").read_text())

    def find(self, question: str, screen: desk.Screen) -> dict | None:
        """The recorded answer to this question about exactly this screen, or None."""
        wanted, on_screen = _same(question), fingerprint(screen)
        for r in self._all:
            if _same(r["question"]) == wanted and r["screen"] == on_screen:
                # Versions count the edits since the server started. The screen is the same one,
                # so the answer is not out of date whatever its number was then.
                return {"recorded": r["recorded"], "run": r["run"] | {"recorded": r["recorded"]},
                        "answer": r["answer"] | {"version": screen.version}}
        return None


# --- opening ----------------------------------------------------------------------------------


def open_desk(folder: Path = PACK, as_of: datetime | None = None, **settings) -> desk.Desk:
    """The dashboard on the pack's prices and headlines. Ages run to when the headlines were
    saved, not to now, so that it opens on the same screen every time."""
    prices = folder / "market"

    def saved_news():
        try:
            saved = news.load(folder / "news.json")
        except data.ValidationError as error:
            raise Refused(str(error)) from None
        return collect.feed(saved, as_of or saved.updated) if saved and saved.files else None

    return desk.Desk(load=partial(market.load, prices), newest=partial(market.newest, prices),
                     levels_in_use=partial(market.levels_in_use, folder=prices),
                     saved_news=saved_news, collect_news=collect.refresh, reset_reopens=True,
                     **settings)


def _stages(d: desk.Desk) -> Iterator[tuple[str, desk.Screen]]:
    """The screens of the demo, in order: as it opens, then after the demo's edit."""
    yield "opening", d.screen
    d.set_weight(*config.DEMO_EDIT)
    yield "edited", d.screen


# --- building ---------------------------------------------------------------------------------


def build(folder: Path = PACK, live: Path = market.LIVE_DIR, site: Path = SITE,
          agent: desk_agent.DeskAgent | None = None, **settings) -> list[dict]:
    """Make a new pack beside the old one and swap it in once it is complete."""
    if not (live / "news.json").exists():
        raise Refused("there are no saved headlines; run `make news` first")
    if not (site / "live" / "index.html").exists():
        raise Refused("the page is not built; run `make demo-pack`, which builds it")
    new, old = (folder.with_name(folder.name + end) for end in (".new", ".old"))
    if old.exists() and not folder.exists():  # a build was stopped between the two renames
        old.rename(folder)
    shutil.rmtree(new, ignore_errors=True)  # left by a build that was stopped
    try:
        _copy(new, live, site)
        d = open_desk(new, **settings)
        if d.feed.source != "live":
            raise Refused(f"the saved headlines cannot be used: {d.feed.note}")
        made = _record(d, agent or desk_agent.DeskAgent())
        (new / "recordings.json").write_text(json.dumps(made, ensure_ascii=False, indent=1))
        _finish(new, {"made": datetime.now(UTC).isoformat(timespec="seconds"),
                      "prices": str(d.screen.market.day), "headlines": d.feed.as_of.isoformat()},
                settings)
        _swap(new, folder, old)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return [{"question": r["question"], "stage": r["stage"], "status": r["answer"]["status"],
             "verdict": r["answer"]["verdict"], "cost": r["answer"]["cost"],
             "text": r["answer"]["text"]} for r in made]


def update_page(folder: Path = PACK, site: Path = SITE, **settings) -> None:
    """Give the pack the page as it is built now. Nothing is asked again."""
    _files(folder)  # a damaged pack is not made to look whole
    new, old = (folder.with_name(folder.name + end) for end in (".new", ".old"))
    shutil.rmtree(new, ignore_errors=True)
    try:
        shutil.copytree(folder, new, ignore=shutil.ignore_patterns("site"))
        shutil.copytree(site, new / "site")
        _finish(new, json.loads((folder / "manifest.json").read_text()), settings)
        _swap(new, folder, old)
    finally:
        shutil.rmtree(new, ignore_errors=True)


def _finish(new: Path, about: dict, settings: dict) -> None:
    """Write the manifest, then check the pack before it can replace the last one."""
    (new / "manifest.json").write_text(json.dumps(about | {"files": _hashes(new)}, indent=1))
    try:
        _files(new)
        _recorded(new, settings)
    except Exception as error:
        raise Refused(f"the new pack failed its check ({error}). The last one is unchanged"
                      ) from None


def _swap(new: Path, folder: Path, old: Path) -> None:
    """Put the new pack in place. The last one is deleted only once that has worked."""
    shutil.rmtree(old, ignore_errors=True)
    if folder.exists():
        folder.rename(old)
    try:
        new.rename(folder)
    except BaseException:
        if old.exists():
            old.rename(folder)
        raise
    shutil.rmtree(old, ignore_errors=True)


def _copy(new: Path, live: Path, site: Path) -> None:
    """The prices in use, the download for the close before if there is one, headlines, page."""
    current = market.newest(live)
    if not current:
        raise Refused("there are no saved prices; run `make live` first")
    keep = {current}
    days = market.load(live).close.index
    if len(days) > 1 and (before := market.download_for(days[-2].date(), live)):
        keep.add(before)
    for name in keep:
        shutil.copytree(live / name, new / "market" / name)
    (new / "market" / "latest").write_text(current + "\n")
    shutil.copy2(live / "news.json", new / "news.json")
    shutil.copytree(site, new / "site")


def _record(d: desk.Desk, agent: desk_agent.DeskAgent) -> list[dict]:
    """Ask each question once on its screen and keep the first answer, whatever its check found
    (P17). Each stands alone, because the demo may ask them in any order."""
    made = []
    for stage, screen in _stages(d):
        for question in config.DEMO_QUESTIONS[stage]:
            if not agent.claim():
                raise Refused("the agent is busy with another question")
            out = agent.ask(question, screen)
            if out["answer"] is None:
                run = out["run"]
                why = run["summary"] or (run["steps"][-1]["detail"] if run["steps"] else "")
                raise Refused(f"no answer to “{question}”: {why}. The last pack is unchanged")
            made.append({"question": question, "stage": stage, "screen": fingerprint(screen),
                         "recorded": out["run"]["started"], "run": out["run"],
                         "answer": out["answer"]})
    return made


def _hashes(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and p.name != ".DS_Store"
            and p != folder / "manifest.json"}


# --- checking ---------------------------------------------------------------------------------


def check(folder: Path = PACK, embedder: retrieval.Embedder | None = None,
          ports: tuple[int, ...] = config.DEMO_PORTS, **settings) -> list[Check]:
    """Everything the demo needs, tried now rather than in front of someone."""
    tried = [_try("Files", lambda: _files(folder)),
             _try("Recorded answers", lambda: _recorded(folder, settings)),
             _try("Search model", lambda: _model(embedder or retrieval.LocalEmbedder()))]
    return tried + [_try(f"Port {p}", partial(_free, p)) for p in ports]


def _try(name: str, find) -> Check:
    try:
        return Check(name, find(), True)
    except FileNotFoundError as error:
        return Check(name, f"{Path(error.filename or '').name} is missing", False)
    except Exception as error:  # whatever is wrong, the list goes on
        return Check(name, str(error) or type(error).__name__, False)


def _files(folder: Path) -> str:
    about = json.loads((folder / "manifest.json").read_text())
    now, then = _hashes(folder), about["files"]
    wrong = sorted(k for k in now.keys() | then.keys() if now.get(k) != then.get(k))
    if wrong:
        raise ValueError(f"{len(wrong)} changed since the pack was made: {', '.join(wrong[:3])}")
    if PAGE not in now:
        raise ValueError("the page is not in the pack")
    return (f"{len(now)} as they were packed; prices of {about['prices']}, headlines saved "
            f"{about['headlines'][:16].replace('T', ' ')} UTC")


def _recorded(folder: Path, settings: dict) -> str:
    book, d, fits = Recordings(folder), open_desk(folder, **settings), 0
    if d.feed.source != "live":
        raise ValueError(f"the headlines cannot be used: {d.feed.note}")
    for stage, screen in _stages(d):
        for question in config.DEMO_QUESTIONS[stage]:
            if book.find(question, screen) is None:
                raise ValueError(f"none fits “{question}” on the {stage} screen")
            fits += 1
    return f"{fits} of {fits} fit their screen, after repeating the demo's edit"


def _model(embedder: retrieval.Embedder) -> str:
    embedder.query("oil prices")
    return "loaded from this computer"


def _free(port: int) -> str:
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            raise ValueError("in use; stop `make dashboard` first")
    return "free"


# --- the commands -------------------------------------------------------------------------


def main(command: str) -> int:  # pragma: no cover - reads the key and the real data
    if command == "page":
        try:
            update_page()
        except (Refused, ValueError, OSError) as error:
            print(f"The page in the pack was not updated: {error}")
            return 1
    if command == "build":
        try:
            for r in build():
                print(f"\n{r['question']} ({r['stage']} screen)\n  {r['status']}, "
                      f"{r['verdict']}, ${r['cost']:.4f}\n  {r['text']}")
        except (Refused, data.ValidationError) as error:
            print(f"No pack was made: {error}")
            return 1
        print()
    found = check(ports=() if command != "check" else config.DEMO_PORTS)
    for c in found:
        print(f"{'✓' if c.passed else '✕'} {c.name}: {c.found}")
    if all(c.passed for c in found):
        return 0
    print("The demo is not ready. `make demo-pack` makes a new pack.")
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "check"))
