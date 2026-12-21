"""Retrieval evaluation (P12, Step 12): does search_docs find the right passage?

For each labelled question (evals/retrieval_set.yaml), the rank of the first passage from a
labelled section is found under three rankings on the same index: keywords only (BM25),
meaning only (embeddings) and the fused ranking the analyst uses. Reported: recall at
RAG_TOP_K (share of questions with a relevant passage in the top k) and mean reciprocal rank
(1 / that rank, 0 when keyword search finds no relevant passage at all). No language model is
called; only the local embedding model.

Run: python -m evals.retrieval (make rag-eval). Writes reports/rag/retrieval-eval.{json,md}.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from plab import config, retrieval

ROOT = Path(__file__).resolve().parents[1]
SET = ROOT / "evals" / "retrieval_set.yaml"
METHODS = ("keyword", "meaning", "fused")


def relevant(index: retrieval.Index, labels: list[list[str]]) -> set[int]:
    """Positions of passages from a labelled section: same file, heading starting with the label."""
    return {i for i, p in enumerate(index.passages)
            for file, prefix in labels if p.file == file and p.heading.startswith(prefix)}


def first_hit(ranking: list[int], rel: set[int]) -> int | None:
    """Rank (from 1) of the first relevant passage, or None if none is ranked."""
    return next((r for r, i in enumerate(ranking, 1) if i in rel), None)


def recall(rows: list[dict], k: int) -> float:
    return sum(1 for r in rows if r["hit"] is not None and r["hit"] <= k) / len(rows)


def mrr(rows: list[dict]) -> float:
    return sum(1 / r["hit"] for r in rows if r["hit"]) / len(rows)


def _beats(a: int | None, b: int | None) -> bool:
    """Rank a is better than rank b; not found is worse than any rank."""
    return a is not None and (b is None or a < b)


def compare(per: list[dict], a: str, b: str) -> dict[str, int]:
    """Questions where ranking a placed the first relevant passage higher, lower or the same."""
    better = sum(_beats(r[a], r[b]) for r in per)
    worse = sum(_beats(r[b], r[a]) for r in per)
    return {"better": better, "worse": worse, "tie": len(per) - better - worse}


def verdict(methods: dict, per: list[dict], k: int) -> str:
    """P12: say plainly whether fusion beat both single rankings, with the per-question count."""
    f = methods["fused"]
    beat = all(f["recall"] > methods[o]["recall"] for o in ("keyword", "meaning"))
    head = (f"Fusion beat both rankings on recall@{k}" if beat
            else f"Fusion did not beat both rankings on recall@{k}")
    parts = []
    for o in ("meaning", "keyword"):
        c = compare(per, "fused", o)
        parts.append(f"against {o}: recall {f['recall']:.1%} vs {methods[o]['recall']:.1%}, MRR "
                     f"{f['mrr']:.3f} vs {methods[o]['mrr']:.3f}; better on {c['better']}, worse "
                     f"on {c['worse']}, tied on {c['tie']} questions")
    return f"{head}. " + "; ".join(parts) + f". With {len(per)} questions, one moves recall by " \
        f"{1 / len(per):.1%}."


def score(index: retrieval.Index, embedder, questions: list[dict],
          k: int = config.RAG_TOP_K) -> dict:
    per = []
    for q in questions:
        rel = relevant(index, q["relevant"])
        row = {"id": q["id"], "question": q["question"]}
        for m in METHODS:
            row[m] = first_hit(index.rank(q["question"], m, embedder), rel)
        per.append(row)
    methods = {m: {"recall": recall([{"hit": r[m]} for r in per], k),
                   "mrr": mrr([{"hit": r[m]} for r in per])} for m in METHODS}
    comparison = {o: compare(per, "fused", o) for o in ("keyword", "meaning")}
    return {"k": k, "count": len(per), "methods": methods, "questions": per,
            "comparison": comparison, "verdict": verdict(methods, per, k),
            "index": {"sources_hash": index.sources_hash, "model": index.model,
                      "passages": len(index.passages), "chunk_words": index.chunk_words}}


def report(result: dict) -> str:  # pragma: no cover - formatting of a live run
    k, n = result["k"], result["count"]
    lines = [
        "# Retrieval evaluation",
        "",
        f"{n} labelled questions over {result['index']['passages']} passages "
        f"(sources `{result['index']['sources_hash']}`, model `{result['index']['model']}`). "
        f"Recall@{k}: a passage from a labelled section is in the top {k}. MRR: mean of 1 / the "
        "rank of the first such passage. Labels are section-level (any passage under a labelled "
        "heading counts) and some questions share words with their headings; the set was written "
        f"by the builder (set `{result.get('set_sha', '')}`) "
        "([P12](../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result)).",
        "",
        f"**Verdict.** {result['verdict']}",
        "",
        f"| Ranking | Recall@{k} | MRR |",
        "| --- | --- | --- |",
    ]
    for m in METHODS:
        s = result["methods"][m]
        lines.append(f"| {m} | {s['recall']:.1%} | {s['mrr']:.3f} |")
    lines += ["", "| Question | keyword | meaning | fused |", "| --- | --- | --- | --- |"]
    for r in result["questions"]:
        cells = [str(r[m]) if r[m] is not None else "not found" for m in METHODS]
        lines.append(f"| {r['question']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> int:  # pragma: no cover - loads the real model
    index = retrieval.load(ROOT, ROOT / config.RAG_INDEX_DIR)
    questions = yaml.safe_load(SET.read_text())["questions"]
    result = score(index, retrieval.LocalEmbedder(index.model), questions)
    result["set_sha"] = hashlib.sha256(SET.read_bytes()).hexdigest()[:12]
    out = ROOT / config.RAG_INDEX_DIR
    (out / "retrieval-eval.json").write_text(json.dumps(result, indent=1) + "\n")
    (out / "retrieval-eval.md").write_text(report(result))
    for m in METHODS:
        s = result["methods"][m]
        print(f"{m:8s} recall@{result['k']} {s['recall']:.1%}  MRR {s['mrr']:.3f}")
    print(result["verdict"])
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
