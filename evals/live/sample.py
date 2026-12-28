"""Which headlines the reader is scored on, and how many stories each one stands for (P12, D6).

    random files from ten trading days -> the dashboard's own free filter -> six groups by how
    close a title is to our examples -> a random draw from each group

Headlines that matter are rare, so the closest titles are drawn more often. The size of each
group is kept, and the scoring weights every headline by it. Real titles stay in the git-ignored
live folder; only counts, hashes and story numbers are published.

    python -m evals.live.sample      draw both halves (no model is called)
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from plab import config, data, news, retrieval
from plab.ranking import Reading

HERE = Path(__file__).resolve().parent
PRIVATE = data.DATA_DIR / config.LIVE_DIR / "eval"
META = HERE / "sample.json"
HALVES = tuple(config.LIVE_EVAL_DAYS)
READ = tuple(g[0] for g in config.LIVE_EVAL_READ)
OVER = "over cap"
WANTED = {**{g[0]: g[3] for g in (*config.LIVE_EVAL_READ, *config.LIVE_EVAL_UNREAD)},
          OVER: config.LIVE_EVAL_OVER_CAP}


def stamps(half: str) -> list[str]:
    """The files drawn for one half: the same number at random from each of its days."""
    draw = random.Random(f"{config.LIVE_EVAL_SEED} files {half}")
    slots = range(0, 24 * 60, config.NEWS_FILE_MINUTES)
    return [(datetime(d.year, d.month, d.day) + timedelta(minutes=m)).strftime(news.STAMP)
            for d in config.LIVE_EVAL_DAYS[half]
            for m in sorted(draw.sample(slots, config.LIVE_EVAL_FILES_PER_DAY))]


class _Once:
    """An embedder that remembers, so the filter and the grouping share one reading."""

    def __init__(self, embedder: retrieval.Embedder):
        self.embedder, self.model, self.known = embedder, embedder.model, {}

    def passages(self, texts: list[str]) -> np.ndarray:
        new = [t for t in dict.fromkeys(texts) if t not in self.known]
        if new:
            self.known.update(zip(new, self.embedder.passages(new), strict=True))
        return np.array([self.known[t] for t in texts])


def groups(raws: dict[str, list[news.Raw]],
           embedder: retrieval.Embedder) -> dict[str, list[tuple[str, float]]]:
    """Every distinct title of some files as (title, closeness), in its group. A title that
    repeats a kept story is in none: the dashboard would show that story anyway."""
    once = _Once(embedder)
    kept = {s.title: s.closeness for s in news.sift(raws, (), once).new}
    by_file, _, _ = news._distinct(raws)
    every = [t for group in by_file for t in group]
    vectors = news._embed([t.text for t in every], once)
    news._measure(every, vectors)
    stories = np.array([vectors[t] for t in kept]) if kept else None
    found = {name: [] for name in WANTED}
    for t in every:
        if t.text not in kept and t.closeness >= config.NEWS_CLOSE:
            if (stories @ vectors[t.text]).max() < config.NEWS_SAME:
                found[OVER].append((t.text, t.closeness))
            continue
        for name, start, below, _ in (*config.LIVE_EVAL_READ, *config.LIVE_EVAL_UNREAD):
            if round(start, 9) <= round(t.closeness, 9) < below:
                found[name].append((t.text, t.closeness))
    return found


def draw(population: dict[str, list[tuple[str, float, str]]],
         half: str) -> tuple[list[dict], dict]:
    """A random draw from each group, shuffled together, and the size of each group."""
    chance, rows, meta = random.Random(f"{config.LIVE_EVAL_SEED} draw {half}"), [], {}
    for name, wanted in WANTED.items():
        group = sorted(population[name])
        chosen = chance.sample(group, min(wanted, len(group)))
        meta[name] = {"population": len(group), "drawn": len(chosen)}
        rows += [{"id": news.story_id(title), "title": title, "group": name,
                  "read": name in READ, "closeness": closeness, "day": day}
                 for title, closeness, day in chosen]
    chance.shuffle(rows)
    return rows, meta


def as_label(reading: Reading) -> dict:
    """A reading in the shape of a label. An unmodelled company moves nothing here (P15), so its
    name, which comes from the headline, is not kept."""
    def name(d) -> str:
        if d.driver != "company":
            return d.driver
        return f"company:{d.ticker if d.ticker in config.LIVE_COMPANIES else 'other'}"

    return {"severity": reading.severity,
            "drivers": sorted(map(list, {(name(d), d.direction) for d in reading.drivers}))}


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def load_meta() -> dict:
    return json.loads(META.read_text())


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def load_sample(half: str, folder: Path = PRIVATE) -> list[dict]:
    return _lines(Path(folder) / f"sample-{half}.jsonl")


def load_labels(half: str, folder: Path = HERE) -> dict[str, dict]:
    return {row["id"]: row for row in _lines(Path(folder) / f"labels-{half}.jsonl")}


def build() -> int:  # pragma: no cover - needs the network and the real embedder
    if META.exists():
        print(f"{META.name} exists: the sample is drawn once and not drawn again")
        return 1
    saved = news.load()
    seen = {s.id for s in saved.stories} if saved else set()  # read while writing the rules
    embedder, out = retrieval.LocalEmbedder(), {}
    PRIVATE.mkdir(parents=True, exist_ok=True)
    for half in HALVES:
        wanted = stamps(half)
        raws, failed = news.fetch(wanted)
        population = {name: [] for name in WANTED}
        for day in sorted({s[:8] for s in raws}):
            some = {s: r for s, r in raws.items() if s.startswith(day)}
            for name, group in groups(some, embedder).items():
                for title, closeness in group:
                    if news.story_id(title) not in seen:
                        seen.add(news.story_id(title))
                        population[name].append(
                            (title, closeness, f"{day[:4]}-{day[4:6]}-{day[6:]}"))
        rows, meta = draw(population, half)
        path = PRIVATE / f"sample-{half}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        out[half] = {"files": sorted(raws), "files_missing": sorted(failed),
                     "rows": sum(len(r) for r in raws.values()), "groups": meta,
                     "sample_sha": sha(path)}
        print(half, out[half]["rows"], "rows", meta, "missing", failed)
    META.write_text(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(build())
