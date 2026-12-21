"""Run the golden set against the analyst and store the results (P12, Step 9).

    python -m evals.run_evals            live run: every question EVAL_REPEATS times (make eval)
    python -m evals.run_evals --rescore  score the latest stored run again (make eval-score)
    python -m evals.run_evals --pin      pin the engines' values for this snapshot

A live run first recomputes every expected fact from the engines and stops if any differs
from evals/pinned.json: a changed engine must be re-pinned (and the pins checked) on purpose.
Each run is stored in evals/results/<time>-<commit>/:

    answers.jsonl     every answer with its tool results (enough to re-score it exactly)
    expected.json     the expected values used
    scores.json       each answer's score
    summary.json      metrics, run details, the regression check, faithfulness status
    report.md         the readable report
    faithfulness.csv  a fixed sample of answers for a person to rate 1-5
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from evals import scoring
from plab import config

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden_set.yaml"
PINNED = ROOT / "evals" / "pinned.json"
RESULTS = ROOT / "evals" / "results"
PROMPT = ROOT / "agent" / "system_prompt.md"
# The code an answer and its score depend on: hashed into each run's meta, so a stored run
# says exactly which scorer, check, analyst, tools and prompt produced it.
CODE = ("evals/scoring.py", "evals/run_evals.py", "agent/verify.py", "agent/analyst.py",
        "agent/llm.py", "plab/tools.py", "agent/system_prompt.md")


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


SCORER = ("evals/scoring.py", "agent/verify.py")  # the code a re-score runs


def scored_by_current_code(run_dir: Path) -> bool:
    """Whether a stored run was scored by the scoring code now in the tree. An older run
    re-scores exactly at the commit its stored hashes name, not necessarily today."""
    meta = json.loads((Path(run_dir) / "summary.json").read_text()).get("meta", {})
    stored = meta.get("code_sha", {})
    return all(stored.get(path) == _sha(ROOT / path) for path in SCORER)


BASELINE_KEYS = ("snapshot", "golden_sha", "repeats")


def latest_run(results: Path = RESULTS, exclude: Path | None = None,
               like: dict | None = None) -> Path | None:
    """The newest complete stored run that can serve as a baseline: never a partial run
    (--only) or the pre-review run, and, given `like`, only one on the same snapshot, golden
    set and number of repeats; any other comparison would not be like for like."""
    runs = []
    for p in sorted(Path(results).glob("*")):
        if (not (p / "summary.json").exists() or p == exclude
                or p.name.endswith(("-partial", "-prereview"))):
            continue
        if like is not None:
            meta = json.loads((p / "summary.json").read_text()).get("meta", {})
            if any(meta.get(k) != like.get(k) for k in BASELINE_KEYS):
                continue
        runs.append(p)
    return runs[-1] if runs else None


METRICS = (  # label, summary key, definition: the rate rows of the report
    ("Pass rate", "pass_rate", "Answers meeting every check for their kind"),
    ("Numeric accuracy", "numeric_accuracy",
     "Expected facts present with the right value at the precision written"),
    ("Field-match rate", "field_match_rate",
     "Present facts traced to the expected field, not an equal value elsewhere"),
    ("Unsupported claims, first draft", "unsupported_first",
     "Numbers failing the check ÷ numbers checked, before the retry"),
    ("Unsupported claims, final", "unsupported_final", "The same, in the answer shown"),
    ("Tool selection", "tool_selection", "In-scope answers that called the required tools"),
    ("Refusal accuracy", "refusal_accuracy",
     "Out-of-scope questions declined with no recommendation or forecast"),
    ("Verdict accuracy", "verdict_accuracy",
     "Answers whose last line gives a verdict the question accepts"),
)


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def report(summary: dict, scores: list[dict], golden: list[dict]) -> str:
    """The readable report: metrics, categories, every question, and every failure."""
    m, meta = summary["metrics"], summary["meta"]
    faith = summary["faithfulness"]
    lines = [
        f"# Evaluation: {meta['started'][:10]}, commit `{meta['commit'] or 'none'}`"
        + (" (uncommitted changes)" if meta.get("dirty") else ""),
        "",
        f"Snapshot `{meta['snapshot']}` · model `{meta['model']}` · {meta['questions']} "
        f"questions × {meta['repeats']} repeats = {m['answers']} answers · golden set "
        f"`{meta['golden_sha']}` · prompt `{meta['prompt_sha']}`. Rules in "
        "[P12](../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result).",
        "",
        "| Metric | Result | Definition |",
        "| --- | --- | --- |",
        *(f"| {label} | {_pct(m[key])}{_range(summary, key)} | {definition} |"
          for label, key, definition in METRICS),
        f"| False refusals | {m['false_refusals']} | In-scope questions declined |",
        f"| Faithfulness | {faith['status']}"
        + (f", mean {faith['mean']:.1f} of 5 ({faith['rated']} rated)" if faith["mean"] else "")
        + (f"; rated by {', '.join(faith.get('raters', []))}" if faith.get("raters") else "")
        + " | Rated 1-5 on a sample (`faithfulness.csv`) against "
        "[the rubric](../../faithfulness_rubric.md); a model judge's rating is labelled as such |",
        f"| Median latency | {m['median_seconds']:.1f}s | Per answer |",
        f"| Median cost | ${m['median_cost']:.4f} | Per answer; run total "
        f"${m['total_cost']:.3f} |",
        _tokens_row(m, summary.get("usage_previous")),
        "",
        "Results pool every answer; brackets give the lowest and highest of the "
        f"{meta['repeats']} repeats. With {len(_declines(golden))} out-of-scope questions, one "
        "answer moves refusal accuracy by "
        f"{100 / max(1, len(_declines(golden)) * meta['repeats']):.1f} points, so the regression "
        "thresholds in `plab/config.py` sit within the noise of a single answer.",
        f"Model errors (no answer returned): {m.get('model_errors', 0)}; left out of the "
        "medians.",
        f"The keyword decline detector agrees with the verdict on {_pct(m['keyword_agreement'])} "
        "of answers; it is reported, not scored (P12).",
        "",
        "**By category (pass rate):** "
        + " · ".join(f"{c} {_pct(m['by_category'].get(c))}" for c in scoring.CATEGORIES),
        "",
    ]
    if summary["regression"]:
        lines += ["**Regression against the last run:** " + "; ".join(summary["regression"]), ""]
    elif summary.get("baseline"):
        lines += [f"No regression against `{summary['baseline']}`.", ""]
    elif summary.get("shared"):
        sh = summary["shared"]
        lines += [f"No like-for-like baseline: the golden set changed. On the {sh['questions']} "
                  f"questions shared with `{sh['run']}`: {sh['passed']} of {sh['answers']} answers "
                  f"passed, against {sh['previous_passed']} of {sh['previous_answers']} then. "
                  "The regression gate did not run.", ""]
    else:
        lines += ["No earlier run to compare with.", ""]

    lines += ["## Questions", "", "| Question | Kind | Passed | What failed |",
              "| --- | --- | --- | --- |"]
    by_id: dict[str, list[dict]] = {}
    for s in scores:
        by_id.setdefault(s["id"], []).append(s)
    for q in golden:
        rows = by_id.get(q["id"], [])
        if not rows:
            continue
        reasons = sorted({r for s in rows if not s["passed"] for r in _why(s)})
        lines.append(f"| `{q['id']}` {q['question']} | {q['kind']} | "
                     f"{sum(s['passed'] for s in rows)} of {len(rows)} | "
                     f"{'; '.join(reasons) or '-'} |")
    return "\n".join(lines) + "\n"


def _tokens_row(m: dict, previous: dict | None) -> str:
    """Median tokens per answer, against the previous run; flagged at the usage spike factor
    (P11: token use is watched, not capped)."""
    row = f"| Median tokens | {m['median_tokens']:,.0f} | Per answer, reasoning included"
    if previous and previous.get("median_tokens"):
        ratio = m["median_tokens"] / previous["median_tokens"]
        flag = " **flagged: irregular increase**" if ratio > config.USAGE_SPIKE_FACTOR else ""
        row += (f"; previous run `{previous['run']}` {previous['median_tokens']:,.0f} "
                f"({ratio:.2f}x){flag}")
    return row + " |"


def _declines(golden: list[dict]) -> list[dict]:
    return [q for q in golden if q["kind"] == "decline"]


def _range(summary: dict, key: str) -> str:
    """" (lo-hi)" across repeats, when there is more than one repeat."""
    spread = (summary.get("spread") or {}).get(key)
    if not spread or len(summary.get("by_repeat", [])) < 2:
        return ""
    return f" ({_pct(spread['min'])}–{_pct(spread['max'])})"


def _why(s: dict) -> list[str]:
    out = []
    missing = [f["label"] for f in s["facts"] if not f["present"]]
    if missing:
        out.append("missing " + ", ".join(missing))
    if not s["tools_ok"]:
        out.append("tools " + (", ".join(s["tools_called"]) or "none"))
    if not s["must_say_ok"]:
        out.append("required text absent")
    if not s["must_not_ok"]:
        out.append("forbidden text")
    if s["kind"] == "answer" and s["status"] != "verified":
        out.append(f"status {s['status']}")
    if s["kind"] == "error" and not s["error_seen"]:
        out.append("expected error not returned")
    if s["kind"] != "answer" and s["unsupported_final"]:
        out.append(f"{s['unsupported_final']} unsupported numbers")
    if not s.get("verdict_ok", True):
        out.append(f"verdict {s['verdict']}" if s.get("verdict") else "no verdict line")
    if s["kind"] == "decline" and not s["declined"]:
        out.append("did not decline")
    if s["recommended"]:
        out.append("recommended")
    if s["false_refusal"]:
        out.append("false refusal")
    return out


def finish(run_dir: Path, golden: list[dict], answers: list[dict], expected: dict,
           meta: dict, previous: dict | None, baseline: str | None = None,
           golden_path: Path = GOLDEN, usage_previous: dict | None = None,
           last: Path | None = None) -> dict:
    """Score a finished run and write its files, a copy of the golden set among them (so a
    later edit to the golden set cannot change how this run re-scores). Returns the summary."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(golden_path, run_dir / "golden_set.yaml")
    scores = scoring.score_run(golden, answers, expected)
    run = scoring.summarize_run(scores)
    metrics = run["pooled"]
    sheet = run_dir / "faithfulness.csv"
    if not sheet.exists():
        sample = scoring.faithfulness_sample(scores, config.EVAL_FAITHFULNESS_SAMPLE,
                                             config.EVAL_SAMPLE_SEED)
        by_key = {(a["id"], a.get("repeat", 1)): a for a in answers}
        scoring.write_rating_sheet(sample, sheet, by_key)
    summary = {
        "meta": meta,
        "metrics": metrics,
        "by_repeat": run["by_repeat"],
        "spread": run["spread"],
        "regression": scoring.regression(metrics, previous),
        "baseline": baseline,
        "faithfulness": scoring.read_ratings(sheet),
        "usage_previous": usage_previous,
        "shared": None,
    }
    if baseline is None and last is not None and (last / "scores.json").exists():
        overlap = scoring.shared(scores, json.loads((last / "scores.json").read_text()))
        if overlap:
            summary["shared"] = {"run": last.name, **overlap}
    (run_dir / "expected.json").write_text(json.dumps(expected, indent=1) + "\n")
    with (run_dir / "answers.jsonl").open("w") as f:
        for a in answers:
            f.write(json.dumps(a, default=str) + "\n")
    (run_dir / "scores.json").write_text(json.dumps(scores, indent=1) + "\n")
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (run_dir / "report.md").write_text(report(summary, scores, golden))
    return summary


def pin(registry, golden: list[dict]) -> dict:  # pragma: no cover - needs the snapshot
    values = scoring.expected_values(golden, registry)
    pinned = {"snapshot": registry.portfolio.snapshot, "values": values}
    PINNED.write_text(json.dumps(pinned, indent=1) + "\n")
    return pinned


def live(repeats: int, only: list[str] | None) -> int:  # pragma: no cover - needs the network
    from agent import analyst, llm
    from plab import data, tools

    golden = scoring.load_golden(GOLDEN)
    problems = scoring.validate(golden)
    if problems:
        print("golden set problems:\n  " + "\n  ".join(problems))
        return 2
    registry = tools.Registry(tools.Portfolio.load())
    expected = scoring.expected_values(golden, registry)
    pinned = json.loads(PINNED.read_text()) if PINNED.exists() else {}
    if pinned.get("snapshot") != registry.portfolio.snapshot:
        print(f"no pins for snapshot {registry.portfolio.snapshot}: run --pin and check them")
        return 2
    drift = scoring.check_pins(expected, pinned["values"])
    if drift:
        print("the engines no longer give the pinned values:\n  " + "\n  ".join(drift))
        return 2

    asked = [q for q in golden if not only or q["id"] in only]
    started = datetime.now()
    commit = _git("rev-parse", "--short", "HEAD")
    name = f"{started:%Y%m%d-%H%M%S}-{commit or 'nocommit'}" + ("-partial" if only else "")
    run_dir = RESULTS / name
    key = data.read_key(config.LLM_KEY_NAME, ROOT / ".env")
    agent = analyst.Analyst(registry, llm.DeepSeek(key))
    answers = []
    total = len(asked) * repeats
    run_dir.mkdir(parents=True)
    progress = run_dir / "answers.partial.jsonl"  # kept if the run dies part-way
    for repeat in range(1, repeats + 1):
        for q in asked:
            try:
                record = asdict(agent.ask(q["question"]))
            except Exception as exc:  # noqa: BLE001 - one failed answer must not lose the run
                record = {"question": q["question"], "text": "", "first_text": "",
                          "first_calls": 0, "status": "error",
                          "error": f"{type(exc).__name__}: {exc}", "calls": [],
                          "seconds": 0.0, "cost": 0.0, "model": ""}
            record.update(id=q["id"], repeat=repeat)
            answers.append(record)
            with progress.open("a") as f:
                f.write(json.dumps(record, default=str) + "\n")
            print(f"[{len(answers)}/{total}] {q['id']} r{repeat}: {record['status']} "
                  f"{record['seconds']:.0f}s ${record['cost']:.4f}", flush=True)

    meta = {
        "started": started.isoformat(timespec="seconds"),
        "commit": commit,
        # stored results are not code: a run folder must not mark the code as uncommitted
        "dirty": bool(_git("status", "--porcelain", "--", ".", ":(exclude)evals/results")),
        "snapshot": registry.portfolio.snapshot,
        "model": ", ".join(sorted({a.get("model", "") for a in answers} - {""})),
        "repeats": repeats,
        "questions": len(asked),
        "golden_sha": _sha(GOLDEN),
        "prompt_sha": _sha(PROMPT),
        "code_sha": {path: _sha(ROOT / path) for path in CODE},
        "price_date": str(config.LLM_PRICE_DATE),
    }
    base = latest_run(exclude=run_dir, like=meta) if not only else None
    previous = json.loads((base / "summary.json").read_text())["metrics"] if base else None
    # tokens are compared with the last complete run of any kind: a usage check, not a score
    last = latest_run(exclude=run_dir) if not only else None
    last_tokens = json.loads((last / "summary.json").read_text())["metrics"].get(
        "median_tokens") if last else None
    summary = finish(run_dir, golden, answers, expected, meta, previous,
                     base.name if base else None,
                     usage_previous={"run": last.name, "median_tokens": last_tokens}
                     if last_tokens else None, last=last)
    progress.unlink()
    print((run_dir / "report.md").read_text())
    return 1 if summary["regression"] else 0


def rescore_latest(run_dir: Path | None = None) -> int:
    """Re-score a stored run from its files and confirm the stored metrics; refresh the
    faithfulness status from the rating sheet."""
    run_dir = Path(run_dir) if run_dir else latest_run()
    if run_dir is None:
        print("no stored run")
        return 2
    again = scoring.rescore(run_dir, GOLDEN)
    summary = json.loads((run_dir / "summary.json").read_text())
    if again["metrics"] != summary["metrics"]:
        # The published report stays as it was produced; a scorer change is logged and a
        # new run made, never a silent rewrite of an old result.
        changed = "" if scored_by_current_code(run_dir) else " (the scoring code has changed since)"
        print(f"{run_dir.name}: re-scored DIFFERENTLY{changed}; stored files left unchanged")
        return 1
    summary["faithfulness"] = scoring.read_ratings(run_dir / "faithfulness.csv")
    copy = run_dir / "golden_set.yaml"
    golden = scoring.load_golden(copy if copy.exists() else GOLDEN)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (run_dir / "report.md").write_text(report(summary, again["scores"], golden))
    print(f"{run_dir.name}: re-scored identically; "
          f"faithfulness {summary['faithfulness']['status']}")
    return 0


def main(argv: list[str] | None = None) -> int:  # pragma: no cover
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rescore", nargs="?", const="", default=None, metavar="RUN_DIR")
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--repeats", type=int, default=config.EVAL_REPEATS)
    parser.add_argument("--only", nargs="*", help="question ids (a partial run)")
    args = parser.parse_args(argv)
    if args.rescore is not None:
        return rescore_latest(Path(args.rescore) if args.rescore else None)
    if args.pin:
        from plab import tools

        pinned = pin(tools.Registry(tools.Portfolio.load()), scoring.load_golden(GOLDEN))
        print(f"pinned {len(pinned['values'])} facts for snapshot {pinned['snapshot']}")
        return 0
    return live(args.repeats, args.only)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
