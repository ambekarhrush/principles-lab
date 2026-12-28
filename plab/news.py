"""Real headlines: which files to fetch, what is in them, and which titles are read (P14, P16).

    latest, missing, fetch -> GDELT's 15-minute files that we do not have yet
    parse                  -> each story's title, link, source and time
    sift                   -> the few titles close enough to our example headlines to be read,
                              with the same story from several sources counted once
    save, load, prune      -> the last 24 hours, in the git-ignored live folder

Nothing here calls a paid model. Titles are written by strangers: they are treated as text, and
nothing in them is acted on.
"""

from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import tempfile
import unicodedata
import urllib.request
import zipfile
import zlib
from collections.abc import Callable, Collection, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from plab import config, data
from plab.retrieval import Embedder

NEWS_PATH = data.DATA_DIR / config.LIVE_DIR / "news.json"
Get = Callable[[str], bytes]

# The layout of GDELT's file (GKG 2.1) and how it writes a time. Facts, not choices.
STAMP = "%Y%m%d%H%M%S"
COLUMNS, SOURCE, URL, EXTRAS = 27, 3, 4, 26
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.DOTALL)
WEB_ADDRESS = re.compile(r"https?://[^\s/?#]\S*", re.IGNORECASE)

EXAMPLES_SHOWN = 5  # of each kind, for the panel: it changes nothing that is read

# What marks the end of a title as a site's name rather than part of the headline.
SEPARATOR = re.compile(r"\s+(\||::|-|–|—)\s+")
DOMAIN = re.compile(r"(?:[A-Za-z0-9-]+\.)+[a-z]{2,}")
JOINING = frozenset("a an and at by for from in of on the to with &".split())
MEDIA = frozenset(
    "am bbc bloomberg bulletin chronicle cnbc cnn courier daily dispatch examiner express fm "
    "gazette guardian herald independent journal magazine mail marketwatch media mirror news "
    "newspaper newspapers newsradio observer online post press radio record reporter reuters "
    "review standard star sun telegraph times tribune tv weekly".split()
)


@dataclass(frozen=True)
class Raw:
    title: str  # as GDELT wrote it; `clean` makes it readable
    url: str  # "" unless it is an ordinary web address
    source: str  # the site's domain
    seen: datetime  # the file's time, UTC: when GDELT saw it, not when it was published


@dataclass(frozen=True)
class Story:
    id: str
    title: str
    url: str
    source: str
    seen: datetime
    closeness: float  # cosine similarity to the nearest example headline
    nearest: str  # driver key of the nearest example
    also: tuple[str, ...] = ()  # other sources, no repeats


@dataclass(frozen=True)
class Sifted:
    """What happened to every row: rows = short + repeated + dropped + merged + over + new."""

    new: tuple[Story, ...]  # to be read now
    stories: tuple[Story, ...]  # all kept stories: the known ones, updated, then the new ones
    rows: int
    short: int  # too few words
    repeated: int  # same words as another title in this batch
    dropped: int  # not close enough
    merged: int  # joined a known or new story
    over: int  # beyond the per-file cap
    examples: tuple[tuple[str, float, str], ...]  # (title, closeness, why it was not read)


@dataclass(frozen=True)
class Saved:
    updated: datetime
    files: tuple[str, ...]  # stamps already read
    stories: tuple[Story, ...]
    readings: dict[str, dict]  # story id: its record, which means nothing to this module


# --- fetching ----------------------------------------------------------------------------


def http_bytes(url: str) -> bytes:
    """The body of a web address, refused if it is too large or did not arrive over HTTPS."""
    request = urllib.request.Request(url, headers={"User-Agent": "plab"})
    with urllib.request.urlopen(request, timeout=config.HTTP_TIMEOUT_SECONDS) as response:
        if not response.geturl().startswith("https://"):  # a redirect can leave HTTPS
            raise data.DownloadError("The reply did not come over HTTPS")
        body = response.read(config.NEWS_MAX_BYTES + 1)
    if len(body) > config.NEWS_MAX_BYTES:
        raise data.DownloadError("The reply is too large")
    return body


def _download(name: str, get: Get) -> bytes:
    try:
        return get(config.NEWS_URL.format(name=name))
    except data.DownloadError:
        raise
    except Exception as error:
        status = getattr(error, "code", type(error).__name__)
        raise data.DownloadError(f"Download of {name} failed ({status})") from None


def _time(stamp: str) -> datetime:
    """A file's stamp as a UTC time."""
    return datetime.strptime(stamp, STAMP).replace(tzinfo=UTC)


def latest(get: Get = http_bytes) -> str:
    """The stamp of the newest file, such as "20261228004500"."""
    text = _download(config.NEWS_LATEST, get).decode("ascii", "replace")
    found = re.search(config.NEWS_FILE.format(stamp=r"([0-9]{14})"), text)
    try:
        return _time(found[1]).strftime(STAMP)
    except (TypeError, ValueError):  # no stamp, or not a real time
        raise data.DownloadError("GDELT did not say which file is the newest") from None


def missing(newest: str, have: Collection[str], limit: int | None = None) -> list[str]:
    """The files of the last NEWS_HOURS that we do not have, newest first, at most `limit`."""
    count = config.NEWS_HOURS * 60 // config.NEWS_FILE_MINUTES
    step = timedelta(minutes=config.NEWS_FILE_MINUTES)
    stamps = [(_time(newest) - i * step).strftime(STAMP) for i in range(count)]
    return [s for s in stamps if s not in have][:limit]


def fetch(stamps: Sequence[str],
          get: Get = http_bytes) -> tuple[dict[str, list[Raw]], dict[str, str]]:
    """Download and read several files at once: (rows by stamp, reason by stamp that failed).

    GDELT sometimes skips a file, so a failure is recorded and the other files are kept.
    """
    def one(stamp: str) -> list[Raw] | str:
        try:
            return parse(_download(config.NEWS_FILE.format(stamp=stamp), get), stamp)
        except (data.DownloadError, data.ValidationError) as reason:
            return str(reason)

    with ThreadPoolExecutor(config.NEWS_FETCH_WORKERS) as pool:
        results = dict(zip(stamps, pool.map(one, stamps), strict=True))
    return ({s: r for s, r in results.items() if not isinstance(r, str)},
            {s: r for s, r in results.items() if isinstance(r, str)})


# --- reading a file ----------------------------------------------------------------------


def parse(blob: bytes, stamp: str) -> list[Raw]:
    """Every titled story in one zipped file. A row that does not have the agreed shape is skipped.
    """
    seen, rows = _time(stamp), []
    for line in _unzip(blob).split(b"\n"):
        cells = line.decode("utf-8", "replace").split("\t")
        title = TITLE.search(cells[EXTRAS]) if len(cells) == COLUMNS else None
        if title:
            url = cells[URL]
            safe = WEB_ADDRESS.fullmatch(url) and url.isprintable()
            rows.append(Raw(title[1], url if safe else "", visible(cells[SOURCE]), seen))
    return rows


def _unzip(blob: bytes) -> bytes:
    """The one file inside. Its stated size is checked first, and no more than that is unzipped."""
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            [member] = archive.infolist()
            if member.file_size > config.NEWS_MAX_BYTES:
                raise data.ValidationError("The file is too large once unzipped")
            # Other methods can unzip far more than the stated size before Python stops them.
            if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("unusual compression")
            with archive.open(member) as file:
                return file.read(config.NEWS_MAX_BYTES)
    except (zipfile.BadZipFile, zlib.error, ValueError, EOFError, RuntimeError, OSError) as error:
        if isinstance(error, data.ValidationError):
            raise
        raise data.ValidationError("The file is not a zip we can read") from None


# --- cleaning a title --------------------------------------------------------------------


def visible(text: str) -> str:
    """One line of visible characters: no control characters, no halves of a character (which
    cannot be saved), and none of the hidden ones that reverse or disguise text on screen."""
    text = " ".join(text.split())
    shown = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    return " ".join(shown.split())


def _bare(text: str) -> list[str]:
    """The words in lower case without the punctuation around them. A + or - before a number
    stays: it can be the whole difference between two headlines."""
    words = (w.strip(".,:;!?…\"'“”‘’()[]|–—") for w in text.casefold().split())
    return [w for w in words if any(c.isalnum() for c in w)]


def clean(title: str) -> str:
    """The title as a person would read it, without the site's name, cut to NEWS_MAX_CHARS."""
    text = visible(html.unescape(title))[:config.NEWS_RAW_CHARS]
    while (shorter := _without_site(text)) != text:  # "… | Local News | The Herald" has two
        text = shorter
    if len(text) <= config.NEWS_MAX_CHARS:
        return text
    whole_words = text[:config.NEWS_MAX_CHARS + 1].rpartition(" ")[0]
    return whole_words or text[:config.NEWS_MAX_CHARS]


def _without_site(text: str) -> str:
    """Drop what follows the last separator if it looks like a site's name, else change nothing.

    Enough words must be left, and more than are dropped.
    """
    separators = list(SEPARATOR.finditer(text))
    if not separators:
        return text
    last = separators[-1]
    left, end = text[:last.start()], text[last.end():]
    words = len(_bare(left))
    safe = (words >= config.NEWS_MIN_WORDS and words > len(_bare(end))
            and _is_site(end, last[1] in ("|", "::")))
    return left if safe else text


def _is_site(end: str, barred: bool) -> bool:
    """True if the end of a title reads as a site's name: a web domain, or capitalised words that
    finish with one such as "News" or "Times".

    Other capitalised words count if one of them is such a word, or if they follow a bar, which
    sentences rarely use. They are kept if our example headlines use any of them ("| Gold Slips"):
    a site name left in does less harm than news taken out.
    """
    if DOMAIN.fullmatch(end):
        return True
    names = [w for w in end.split() if w.casefold() not in JOINING]
    if any(w[0].islower() for w in names):
        return False
    words = _bare(end)
    if words and words[-1] in MEDIA:
        return True
    used = {w for group in config.NEWS_EXAMPLES.values() for e in group for w in _bare(e)}
    if (used - JOINING) & set(words):
        return False
    return barred or not MEDIA.isdisjoint(words)


def story_id(title: str) -> str:
    """A short name for a story that is the same on every run and every computer."""
    return hashlib.sha256(title.encode()).hexdigest()[:12]


# --- choosing what is read ---------------------------------------------------------------


@dataclass
class _Title:
    """One distinct title, from the first row that carried it."""

    text: str
    row: Raw
    sources: list[str]  # of every row with the same words
    closeness: float = 0.0
    nearest: str = ""


def sift(raws_by_stamp: dict[str, list[Raw]], known: Sequence[Story],
         embedder: Embedder) -> Sifted:
    """Choose the titles to be read, and count what happened to all the others.

    Files are taken oldest first, so the first version of a story is the one kept. In each file
    the closest titles go first: one that matches a story joins it, and the others become new
    stories until the file's cap is reached.
    """
    by_file, short, repeated = _distinct(raws_by_stamp)
    titles = [t for group in by_file for t in group]
    rows = len(titles) + short + repeated
    if not titles:
        return Sifted((), tuple(known), rows, short, repeated, 0, 0, 0, ())

    vectors = _embed([t.text for t in titles] + [s.title for s in known], embedder)
    _measure(titles, vectors)
    stories, new, dropped, over, merged = list(known), [], [], [], 0
    for group in by_file:
        room = config.NEWS_PER_FILE
        for title in sorted(group, key=lambda t: (-t.closeness, t.text)):
            if title.closeness < config.NEWS_CLOSE:
                dropped.append(title)
            elif (match := _match(title.text, stories, vectors)) is not None:
                stories[match] = _join(stories[match], title)
                merged += 1
            elif room == 0:
                over.append(title)
            else:
                stories.append(_story(title))
                room -= 1
    new = stories[len(known):]
    examples = (_nearest_misses(dropped, "not close enough to an example")
                + _nearest_misses(over, f"over the cap of {config.NEWS_PER_FILE} from one file"))
    return Sifted(tuple(new), tuple(stories), rows, short, repeated, len(dropped), merged,
                  len(over), examples)


def _distinct(raws_by_stamp: dict[str, list[Raw]]) -> tuple[list[list[_Title]], int, int]:
    """Cleaned titles with different words, file by file from the oldest; then how many rows were
    too short and how many repeated a title. A repeat only adds its source."""
    found: dict[tuple[str, ...], _Title] = {}
    by_file, short, repeated = [], 0, 0
    for stamp in sorted(raws_by_stamp):
        group = []
        for row in raws_by_stamp[stamp]:
            text = clean(row.title)
            words = tuple(_bare(text))
            if len(words) < config.NEWS_MIN_WORDS:
                short += 1
            elif words in found:
                repeated += 1
                found[words].sources.append(row.source)
            else:
                found[words] = _Title(text, row, [row.source])
                group.append(found[words])
        by_file.append(group)
    return by_file, short, repeated


def _embed(titles: list[str], embedder: Embedder) -> dict[str, np.ndarray]:
    """A vector for each title and example. Similar lengths go together, which is faster. The
    examples are embedded the same way as the titles: a headline against a headline."""
    examples = [e for group in config.NEWS_EXAMPLES.values() for e in group]
    texts = sorted({*titles, *examples}, key=lambda t: (len(t), t))
    return dict(zip(texts, embedder.passages(texts), strict=True))


def _measure(titles: list[_Title], vectors: dict[str, np.ndarray]) -> None:
    """Fill in each title's similarity to its nearest example, and that example's driver."""
    examples = [(driver, e) for driver, group in config.NEWS_EXAMPLES.items() for e in group]
    similar = (np.array([vectors[t.text] for t in titles])
               @ np.array([vectors[e] for _, e in examples]).T)
    for title, row in zip(titles, similar, strict=True):
        best = int(row.argmax())
        title.closeness, title.nearest = float(row[best]), examples[best][0]


def _match(title: str, stories: list[Story], vectors: dict[str, np.ndarray]) -> int | None:
    """The position of the story this title repeats, if any is at least NEWS_SAME similar."""
    if not stories:
        return None
    similar = np.array([vectors[s.title] for s in stories]) @ vectors[title]
    best = min(range(len(stories)), key=lambda i: (-similar[i], stories[i].title))
    return best if similar[best] >= config.NEWS_SAME else None


def _join(story: Story, title: _Title) -> Story:
    """The story with this title's sources added. Older files can be fetched after newer ones, so
    the time moves back if this title was seen first (P14: when GDELT first saw the story)."""
    return replace(story, also=_others(story.source, [*story.also, *title.sources]),
                   seen=min(story.seen, title.row.seen))


def _story(title: _Title) -> Story:
    row = title.row
    return Story(story_id(title.text), title.text, row.url, row.source, row.seen,
                 title.closeness, title.nearest, _others(row.source, title.sources))


def _others(own: str, sources: list[str]) -> tuple[str, ...]:
    """The sources other than the story's own, each once, in the order they were found."""
    return tuple(s for s in dict.fromkeys(sources) if s and s != own)


def _nearest_misses(titles: list[_Title], why: str) -> tuple[tuple[str, float, str], ...]:
    closest = sorted(titles, key=lambda t: (-t.closeness, t.text))[:EXAMPLES_SHOWN]
    return tuple((t.text, t.closeness, why) for t in closest)


# --- saving ------------------------------------------------------------------------------


def save(saved: Saved, path: Path = NEWS_PATH) -> None:
    """Write a temporary file, then swap it in, so a reader never sees half a file."""
    body = asdict(saved) | {"updated": saved.updated.isoformat()}
    for story in body["stories"]:
        story["seen"] = story["seen"].isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".partial")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(body, file, ensure_ascii=False, indent=1)
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


def load(path: Path = NEWS_PATH) -> Saved | None:
    """What was last saved, or None if nothing has been. A damaged file is refused."""
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
        files = tuple(body["files"])
        for stamp in files:
            _time(stamp)
        stories = tuple(_stored_story(s) for s in body["stories"])
        readings = body["readings"]
        if not all(isinstance(r, dict) for r in (readings, *readings.values())):
            raise ValueError("a reading is not a record")
        return Saved(_stored_time(body["updated"]), files, stories, readings)
    except FileNotFoundError:
        return None
    except (ValueError, TypeError, KeyError, AttributeError):
        raise data.ValidationError(
            f"The saved news file {path.name} is damaged. Delete it and fetch the news again."
        ) from None


def _stored_time(text: str) -> datetime:
    time = datetime.fromisoformat(text)
    if time.tzinfo is None:
        raise ValueError("a time has no zone")
    return time


def _stored_story(row: dict) -> Story:
    story = Story(**row | {"seen": _stored_time(row["seen"]), "also": tuple(row["also"])})
    texts = (story.id, story.title, story.url, story.source, story.nearest, *story.also)
    if not (all(isinstance(t, str) for t in texts) and isinstance(story.closeness, float)):
        raise ValueError("a story has a value of the wrong type")
    return story


def prune(saved: Saved, now: datetime) -> Saved:
    """Without the files and stories older than NEWS_HOURS, or the readings of those stories."""
    start = now - timedelta(hours=config.NEWS_HOURS)
    stories = tuple(s for s in saved.stories if s.seen >= start)
    kept = {s.id for s in stories}
    return replace(saved, stories=stories,
                   files=tuple(f for f in saved.files if _time(f) >= start),
                   readings={i: r for i, r in saved.readings.items() if i in kept})
