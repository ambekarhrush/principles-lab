"""Retrieval over the project's method documents (P11, Step 12).

The analyst's `search_docs` tool answers "how" and "why" questions from PRINCIPLES.md,
METHODOLOGY.md and docs/DATA.md. Each search ranks passages twice and merges the rankings:

- **Keywords (BM25).** Exact terms matter here (ALFRED, Carino, Kupiec, BIL), and BM25 finds
  them where an embedding may blur them. Only passages sharing a word with the query are ranked.
- **Meaning (embeddings).** A small local model (config.RAG_EMBED_MODEL, run through fastembed
  on ONNX: no API key, no per-query cost, the same vectors every run) finds passages that say
  the same thing in other words ("borrowing" for "leverage").
- **Reciprocal-rank fusion** merges the two by rank, not score, so neither scale dominates:
  score = sum over rankings of 1 / (RAG_RRF_K + rank).

The index (passages and their vectors) is built by `make rag-index` and stamped with a hash of
the source files, the model and the chunk size; if any differs when it is loaded the index is
stale and refused (P1's rule for data, applied to documents).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from plab import config, data

ROOT = Path(__file__).resolve().parents[1]
MODELS = data.DATA_DIR / config.MODEL_DIR  # git-ignored

STOPWORDS = frozenset(
    "a an and are as at be by can do does for from has have how i if in into is it its of on "
    "or so than that the their then there this to was we what when where which who why will "
    "with you".split()
)
WORD = re.compile(r"[a-z0-9]+")
HEADING = re.compile(r"^(#{1,2})\s+(.*\S)\s*$")


class StaleIndex(Exception):
    """The stored index does not match the documents, model or chunk size in use."""


@dataclass(frozen=True)
class Passage:
    id: str
    file: str
    heading: str
    text: str


# --- chunking -------------------------------------------------------------------------------


def _slug(text: str) -> str:
    return "-".join(WORD.findall(text.lower()))[:48] or "top"


def chunk(file: str, text: str, max_words: int = config.RAG_CHUNK_WORDS,
          exclude: tuple[str, ...] = config.RAG_EXCLUDE_SECTIONS) -> list[Passage]:
    """Split a markdown document at "# " and "## " headings (not inside code fences), leave out
    the sections in `exclude`, then pack whole paragraphs into passages of at most `max_words`.
    A paragraph is never split, so one longer than the limit (a table, a long rule) stays
    whole: a passage must read as the author wrote it. Ids are unique within the file."""
    sections: list[tuple[str, list[str]]] = []
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else HEADING.match(line)
        if m:
            sections.append((m.group(2), []))
        elif sections:
            sections[-1][1].append(line)
        elif line.strip():
            sections.append(("", [line]))
    out: list[Passage] = []
    for heading, lines in sections:
        if heading in exclude:
            continue
        paragraphs = [p.strip() for p in "\n".join(lines).split("\n\n") if p.strip()]
        groups: list[list[str]] = []
        size = 0
        for p in paragraphs:
            n = len(p.split())
            if groups and size + n <= max_words:
                groups[-1].append(p)
                size += n
            else:
                groups.append([p])
                size = n
        for group in groups:
            pid = f"{file}#{len(out) + 1}-{_slug(heading)}"
            out.append(Passage(pid, file, heading, "\n\n".join(group)))
    return out


def tokens(text: str) -> list[str]:
    """Lowercase words and numbers, common function words removed."""
    return [w for w in WORD.findall(text.lower()) if w not in STOPWORDS]


# --- ranking --------------------------------------------------------------------------------


class BM25:
    """Okapi BM25 with the standard idf, ln((N - n + 0.5) / (n + 0.5) + 1), always positive."""

    def __init__(self, docs: list[list[str]], k1: float = config.RAG_BM25_K1,
                 b: float = config.RAG_BM25_B):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.length = np.array([len(d) for d in docs], dtype=float)
        self.avg = float(self.length.mean()) if len(docs) else 0.0
        df = Counter(w for d in docs for w in set(d))
        n = len(docs)
        self.idf = {w: math.log((n - c + 0.5) / (c + 0.5) + 1) for w, c in df.items()}

    def scores(self, query: list[str]) -> np.ndarray:
        out = np.zeros(len(self.tf))
        for w in set(query):
            idf = self.idf.get(w)
            if idf is None:
                continue
            for i, tf in enumerate(self.tf):
                f = tf.get(w, 0)
                if f:
                    norm = self.k1 * (1 - self.b + self.b * self.length[i] / self.avg)
                    out[i] += idf * f * (self.k1 + 1) / (f + norm)
        return out


def rrf(rankings: list[list[int]], k: int = config.RAG_RRF_K) -> tuple[list[int], dict[int, float]]:
    """Reciprocal-rank fusion: each item scores sum(1 / (k + rank)) over the rankings it is in,
    ranks counted from 1. Ties keep first-seen order. Returns (order, scores)."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    order = sorted(scores, key=lambda i: -scores[i])  # stable: first seen wins a tie
    return order, scores


# --- embeddings -----------------------------------------------------------------------------


class Embedder(Protocol):
    model: str

    def passages(self, texts: list[str]) -> np.ndarray: ...

    def query(self, text: str) -> np.ndarray: ...


class LocalEmbedder:
    """config.RAG_EMBED_MODEL through fastembed (ONNX, CPU). The model is downloaded once and
    cached; nothing leaves the machine at query time. Vectors are normalised, so a dot product
    is the cosine similarity."""

    def __init__(self, model: str = config.RAG_EMBED_MODEL):
        self.model = model
        self._m = None

    def load(self):  # pragma: no cover - loads the real model
        """Load (and on first use download) the model, so a failure is seen before a query."""
        if self._m is None:
            from fastembed import TextEmbedding

            # The library's own folder is a temporary one, which the system may clear.
            self._m = TextEmbedding(self.model, cache_dir=str(MODELS))
        return self._m

    @staticmethod
    def _norm(v: np.ndarray) -> np.ndarray:
        n = np.linalg.norm(v, axis=-1, keepdims=True)
        return v / np.where(n == 0, 1, n)

    def passages(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - real model
        return self._norm(np.array(list(self.load().passage_embed(texts))))

    def query(self, text: str) -> np.ndarray:  # pragma: no cover - real model
        return self._norm(np.array(next(iter(self.load().query_embed([text])))))


# --- the index ------------------------------------------------------------------------------


def sources_hash(root: Path, sources: tuple[str, ...] = config.RAG_SOURCES) -> str:
    """SHA-256 over each source's name and bytes, in order; the first 16 hex characters."""
    h = hashlib.sha256()
    for name in sources:
        h.update(name.encode() + b"\0" + (Path(root) / name).read_bytes() + b"\0")
    return h.hexdigest()[:16]


def _indexed_text(p: Passage) -> str:
    """What is ranked: the heading belongs to the passage's meaning."""
    return f"{p.heading}\n{p.text}"


@dataclass
class Index:
    passages: list[Passage]
    vectors: np.ndarray
    sources_hash: str
    model: str
    chunk_words: int

    def __post_init__(self):
        self.bm25 = BM25([tokens(_indexed_text(p)) for p in self.passages])

    def rank(self, query: str, method: str, embedder: Embedder) -> list[int]:
        """Passage positions, best first, by "keyword", "meaning" or "fused"."""
        if method == "keyword":
            s = self.bm25.scores(tokens(query))
            return [int(i) for i in np.argsort(-s, kind="stable") if s[i] > 0]
        if method == "meaning":
            sims = self.vectors @ embedder.query(query)
            return [int(i) for i in np.argsort(-sims, kind="stable")]
        if method == "fused":
            return rrf([self.rank(query, "keyword", embedder),
                        self.rank(query, "meaning", embedder)])[0]
        raise ValueError(f"unknown ranking {method!r}")

    def search(self, query: str, embedder: Embedder, k: int = config.RAG_TOP_K) -> list[dict]:
        keyword = self.rank(query, "keyword", embedder)
        meaning = self.rank(query, "meaning", embedder)
        order = rrf([keyword, meaning])[0][:k]
        kpos = {i: r for r, i in enumerate(keyword, 1)}
        mpos = {i: r for r, i in enumerate(meaning, 1)}
        return [
            {
                "file": self.passages[i].file,
                "heading": self.passages[i].heading,
                "text": self.passages[i].text,
                "keyword_rank": kpos.get(i),
                "meaning_rank": mpos.get(i),
            }
            for i in order
        ]


def build(root: Path, embedder: Embedder, sources: tuple[str, ...] = config.RAG_SOURCES,
          chunk_words: int = config.RAG_CHUNK_WORDS) -> Index:
    passages = [p for name in sources
                for p in chunk(name, (Path(root) / name).read_text(), chunk_words)]
    vectors = embedder.passages([_indexed_text(p) for p in passages])
    return Index(passages, np.asarray(vectors, dtype=float), sources_hash(root, sources),
                 embedder.model, chunk_words)


def save(index: Index, folder: Path) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    meta = {
        "sources_hash": index.sources_hash,
        "model": index.model,
        "chunk_words": index.chunk_words,
        "passages": [asdict(p) for p in index.passages],
    }
    (folder / "index.json").write_text(json.dumps(meta, indent=1) + "\n")
    np.save(folder / "vectors.npy", index.vectors.astype(np.float32))


def load(root: Path, folder: Path, model: str = config.RAG_EMBED_MODEL,
         chunk_words: int = config.RAG_CHUNK_WORDS,
         sources: tuple[str, ...] = config.RAG_SOURCES) -> Index:
    """The stored index, or StaleIndex if the documents, model or chunk size have changed."""
    folder = Path(folder)
    path = folder / "index.json"
    if not path.exists():
        raise StaleIndex(f"no index in {folder}; run make rag-index")
    meta = json.loads(path.read_text())
    want = {"sources_hash": sources_hash(root, sources), "model": model, "chunk_words": chunk_words}
    got = {k: meta.get(k) for k in want}
    if got != want:
        changed = ", ".join(k for k in want if got[k] != want[k])
        raise StaleIndex(f"index is stale ({changed} changed); run make rag-index")
    vectors_path = folder / "vectors.npy"
    if not vectors_path.exists():
        raise StaleIndex(f"no vectors in {folder}; run make rag-index")
    vectors = np.load(vectors_path).astype(float)
    if vectors.ndim != 2 or len(vectors) != len(meta["passages"]):
        raise StaleIndex(f"vectors do not match the {len(meta['passages'])} passages; "
                         "run make rag-index")
    return Index([Passage(**p) for p in meta["passages"]], vectors,
                 meta["sources_hash"], meta["model"], meta["chunk_words"])


def main() -> int:  # pragma: no cover - loads the real model
    index = build(ROOT, LocalEmbedder())
    save(index, ROOT / config.RAG_INDEX_DIR)
    print(f"indexed {len(index.passages)} passages from {', '.join(config.RAG_SOURCES)} "
          f"(sources {index.sources_hash}, {index.model})")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
