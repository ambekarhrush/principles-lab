"""From GDELT's newest files to headlines ready to rank (P14, P16, P17, Step D4).

    look for new files -> fetch -> keep what could matter -> read each new story once -> save

Every stage is a step of the run on screen. The fetching and filtering are in `plab.news`, the
reading in `agent.reader`. What was read is saved, so a story is never paid for twice while the
rules stay the same.

`make news` runs it over a whole day. The button on the dashboard runs it over the newest files.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from functools import lru_cache

from agent import llm, reader
from plab import config, data, news, retrieval
from plab.ranking import Feed, Headline
from plab.runlog import Refused, Run

LABEL = "Real headlines"
CREDIT = {"text": "The GDELT Project", "url": "https://www.gdeltproject.org/"}


@lru_cache(maxsize=1)
def _embedder() -> retrieval.LocalEmbedder:  # pragma: no cover - loads the real model
    """Loaded on the first refresh and kept, because loading takes longer than using it."""
    return retrieval.LocalEmbedder()


def _client() -> llm.DeepSeek:
    try:
        return llm.DeepSeek(data.read_key(config.LLM_KEY_NAME))
    except data.DownloadError as error:
        raise Refused(str(error)) from None


def refresh(run: Run, every: bool = False, source=news,
            client: Callable[[], reader.Client] = _client,
            embedder: Callable[[], retrieval.Embedder] = _embedder,
            now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> Feed:
    """Bring the saved headlines up to date. `every` fetches a whole day, not only what a click
    may fetch."""
    limit = None if every else config.NEWS_REFRESH_FILES
    with run.step("Look for new files", "data") as step:
        saved = _load(source) or news.Saved(now(), (), (), {})
        try:
            newest = source.latest()
        except data.DownloadError as error:
            raise Refused(f"{str(error).rstrip('.')}. The headlines on screen are unchanged"
                          ) from None
        # By the feed's own clock: if GDELT stalls, ours would drop files it still offers.
        saved = source.prune(saved, _when(newest))
        wanted = source.missing(newest, saved.files)
        stamps = wanted[:limit]
        step.detail = f"{len(stamps)} to fetch" if stamps else "Nothing new since the last refresh"
        step.fact("Source", "GDELT, a file every 15 minutes")
        step.fact("Newest file", f"{_time(newest)} UTC")
        if len(wanted) > len(stamps):
            step.fact("Older files not fetched now", f"{len(wanted) - len(stamps)}; `make news` "
                                                     "fetches them")
    if stamps:
        saved = _fetch(run, source, saved, stamps, newest, embedder)
    def keep(latest: news.Saved) -> None:
        source.save(replace(latest, updated=now()))

    saved = _read(run, saved, client, None if every else limit * config.NEWS_PER_FILE, keep)
    saved = replace(saved, updated=now())
    source.save(saved)
    return feed(saved, saved.updated)


def _load(source) -> news.Saved | None:
    try:
        return source.load()
    except data.ValidationError as error:
        raise Refused(str(error)) from None


def _fetch(run: Run, source, saved: news.Saved, stamps: list[str], newest: str,
           embedder) -> news.Saved:
    with run.step("Fetch the headlines", "data") as step:
        raws, failed = source.fetch(stamps)
        # An older file that is not there never will be, so it is not asked for again.
        skipped = [s for s, why in failed.items() if "(404)" in why and s != newest]
        if not raws and not all("(404)" in why for why in failed.values()):
            raise Refused(f"none of the {len(stamps)} files could be fetched "
                          f"({next(iter(failed.values()))}), so the headlines are unchanged")
        rows = sum(len(r) for r in raws.values())
        step.detail = f"{rows:,} headlines in {len(raws)} files"
        for stamp, reason in failed.items():
            step.fact(f"File of {_time(stamp)} not fetched", reason)
    saved = replace(saved, files=(*saved.files, *raws, *skipped))
    if not raws:
        return saved
    with run.step("Keep what could matter", "maths") as step:
        s = source.sift(raws, saved.stories, embedder())
        step.detail = f"{len(s.new)} new stories to read, from {s.rows:,} headlines"
        step.fact("Method", "closeness to example headlines, by a small model on this computer")
        for label, count in (("Too short to read", s.short), ("Repeated word for word", s.repeated),
                             (f"Under {config.NEWS_CLOSE:.2f} close to any example", s.dropped),
                             ("The same story from another source", s.merged),
                             (f"Beyond the closest {config.NEWS_PER_FILE} in a file", s.over)):
            step.fact(label, f"{count:,}")
        for title, closeness, why in s.examples:
            step.fact(f"Left out: {title}", f"{closeness:.2f}, {why}")
    return replace(saved, stories=s.stories)


def _read(run: Run, saved: news.Saved, client, most: int | None,
          keep: Callable[[news.Saved], None]) -> news.Saved:
    """Read every story that has no record under today's rules, newest first. `keep` saves what has
    been read so far, so an interruption does not lose what was paid for."""
    rules = reader.version()
    waiting = sorted((s for s in saved.stories
                      if saved.readings.get(s.id, {}).get("rules") != rules),
                     key=lambda s: (s.seen, s.closeness), reverse=True)
    stories = waiting[:most]
    if not stories:
        return saved
    readings = dict(saved.readings)
    with run.step("Read each new story", "ai") as step:
        step.prompt = reader.rulebook()
        model, done = client(), []
        for start in range(0, len(stories), config.READ_SAVE_EVERY):
            some = stories[start:start + config.READ_SAVE_EVERY]
            for story, d in zip(some, reader.read_all(model, [s.title for s in some]),
                                strict=True):
                done.append(d)
                for t in d.tries:
                    step.exchange(story.title, t.sent, t.received, t.ok, t.note, t.ms, t.tokens,
                                  t.cost)
                if d.reading:
                    readings[story.id] = {"rules": rules, "record": reader.to_json(d.reading)}
                elif not d.failed:
                    readings[story.id] = {"rules": rules, "aside": d.reason}
            if all(d.failed for d in done):
                break  # the model is not answering, so the rest are not tried
            keep(replace(saved, readings=dict(readings)))
        good, failed = sum(d.reading is not None for d in done), sum(d.failed for d in done)
        if failed == len(done):
            raise Refused("the model could not be reached, so no story was read")
        step.detail = f"{good} of {len(done)} stories read"
        step.fact("Model", f"{config.LLM_MODEL}, thinking off, temperature 0")
        step.fact("Each request holds", "the rulebook and one headline; no portfolio, no tools")
        step.fact("Tokens", f"{sum(e['tokens'] for e in step.exchanges):,}")
        step.fact("Cost at list price", f"${sum(e['cost'] for e in step.exchanges):.4f}")
        step.fact("Asked twice", sum(len(d.tries) > 1 for d in done))
        step.fact("Set aside after two refusals", len(done) - good - failed)
        if failed:
            step.fact("Requests that failed, to be tried next time (cost not known)", failed)
        if len(waiting) > len(stories):
            step.fact("Still waiting", len(waiting) - len(stories))
    return replace(saved, readings=readings)


# --- what the ranking needs ------------------------------------------------------------------


def feed(saved: news.Saved, as_of: datetime) -> Feed:
    """The stories that could move a market; the rest are counted. Ages run to `as_of`."""
    listed, none, aside, readers = [], 0, 0, set()
    for s in saved.stories:
        entry = saved.readings.get(s.id, {})
        if "aside" in entry:
            aside += 1
        elif "record" in entry:
            try:
                reading = reader.from_json(entry["record"], s.title)
            except ValueError:  # one damaged record must not hide the others
                aside += 1
                continue
            readers.add(reading.read_by)
            if reading.severity:
                listed.append(Headline(s.id, s.title, s.source, s.seen, reading,
                                       url=s.url, also=len(s.also)))
            else:
                none += 1
    # The period ends with the newest file, which can be well before the refresh. GDELT can also
    # name a file for a time a few minutes ahead; the page does not claim to have seen the future.
    end = min(_when(max(saved.files)), saved.updated) if saved.files else saved.updated
    note = f"First seen by GDELT in the {config.NEWS_HOURS} hours to {_said(end)}. "
    if readers:
        note += f"Read by {' and '.join(sorted(readers))}. "
    note += f"Ages are as of {_said(as_of)}."
    return Feed(tuple(listed), as_of, "live", LABEL, note,
                {"read": len(listed) + none + aside, "no_effect": none, "set_aside": aside}, CREDIT)


def saved_feed(source=news,
               now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> Feed | None:
    """The last headlines read, or None if no file has been read yet."""
    saved = _load(source)
    return feed(saved, now()) if saved and saved.files else None


def _said(at: datetime) -> str:
    return f"{at:%d %B %Y, %H:%M} UTC"


def _time(stamp: str) -> str:
    return f"{_when(stamp):%Y-%m-%d %H:%M}"


def _when(stamp: str) -> datetime:
    return datetime.strptime(stamp, news.STAMP).replace(tzinfo=UTC)


def main() -> int:  # pragma: no cover - needs the network
    def show(line: dict) -> None:
        step = line["step"]
        if step["status"] != "running":
            print(f"{step['title']}: {step['detail']} ({step['ms'] / 1000:.1f} s)")
            for label, value in step["facts"]:
                print(f"    {label}: {value}")

    try:
        f = refresh(Run("Refresh the news", show), every=True)
    except Refused as error:
        print(f"Stopped: {error}")
        return 1
    print(f"{len(f.headlines)} headlines could move a market; {f.counts}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
