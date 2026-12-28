"""Ask the live portfolio's agent its golden set, and publish what it scored (P12, Step D6).

    python -m evals.live.run_desk --pin          store the engines' values for the fixed screen
    python -m evals.live.run_desk --dry-run      requests and likely cost; nothing is sent
    python -m evals.live.run_desk                ask every question EVAL_REPEATS times
    python -m evals.live.run_desk --only ID ...  some questions (a partial run)
    python -m evals.live.run_desk --rescore DIR  score a stored run again, without the model
    python -m evals.live.run_desk --judge-pack DIR              what the judge reads
    python -m evals.live.run_desk --judge-merge FILE --judge NAME   add its verdicts

The screen is the same every time: saved prices, a stopped clock and invented headlines. A run is
published in evals/live/results/desk-<time>-<commit>/. The complete tool results hold market
prices, so they stay in data/live/eval/answers/<same name>/, which Git ignores. Scoring a run
again needs that private copy.
"""

from __future__ import annotations

import argparse
import json
import queue
import shutil
import statistics
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from evals import scoring
from evals.live import desk_scoring
from evals.run_evals import _git, _sha
from plab import config, data, desk, desk_tools, market, ranking, sample_news
from plab.shocks import Driver

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
GOLDEN, PINNED = HERE / "desk_golden.yaml", HERE / "desk_pinned.json"
RESULTS = HERE / "results"
PRIVATE = data.DATA_DIR / config.LIVE_DIR / "eval" / "answers"
PREFIX = "desk-"
# What an answer and its score depend on. Their hashes are stored with every run.
CODE = ("evals/live/desk_scoring.py", "evals/live/run_desk.py", "evals/scoring.py",
        "agent/cite.py", "agent/verify.py", "agent/desk_agent.py", "agent/desk_prompt.md",
        "agent/llm.py", "plab/desk_tools.py", "plab/sample_news.py", "plab/config.py")


# --- the fixed screen -----------------------------------------------------------------------


def load_snapshot(snapshot: str, folder: Path = market.LIVE_DIR) -> market.Tables:
    """One saved snapshot by name. `market.load` gives the latest, which changes."""
    files = {name: folder / snapshot / f"{name}.parquet" for name in market.TABLES}
    if not all(p.exists() for p in files.values()):
        raise data.ValidationError(f"the saved prices {snapshot} are not on this computer")
    tables = {name: pd.read_parquet(p) for name, p in files.items()}
    if data.content_hash(tables) != snapshot:
        raise data.ValidationError(f"the saved prices {snapshot} do not match their hash")
    return market.Tables(snapshot, **tables)


def feed(golden: dict) -> ranking.Feed:
    """The invented headlines of `plab.sample_news` and the traps, as the real feed holds them:
    those with no market effect are kept apart, to be searched but not ranked."""
    now = datetime.fromisoformat(golden["setup"]["now"])
    sample = sample_news.feed(now)
    headlines = [*sample.headlines, *(_headline(h, now) for h in golden["headlines"])]
    return ranking.Feed(tuple(h for h in headlines if h.reading.severity), now, sample.source,
                        sample.label, sample.note,
                        no_effect=tuple(h for h in headlines if not h.reading.severity))


def _headline(h: dict, now: datetime) -> ranking.Headline:
    drivers = tuple(Driver(*(key.split(":")[0], way, key.partition(":")[2]))
                    for key, way in h["drivers"])
    return ranking.Headline(
        h["id"], h["headline"], "Invented example", now - timedelta(hours=h["age_hours"]),
        ranking.Reading(drivers, h["severity"], h["quote"], "Written by hand.", "Written by hand"),
        invented=True)


def screens(golden: dict, load: Callable[[], market.Tables], **settings) -> dict[str, desk.Screen]:
    """The screen of every state, each from a new desk with the clock stopped."""
    now, news = datetime.fromisoformat(golden["setup"]["now"]), feed(golden)
    tables = load()
    out = {}
    for state, edits in golden["setup"]["states"].items():
        d = desk.Desk(**{
            "load": lambda: tables, "newest": lambda: tables.snapshot, "fetch_quotes": list,
            "clock": lambda: 0.0, "today": now.date, "now": lambda: now,
            "saved_news": lambda: news} | settings)
        for edit in edits:
            d.set_weight(edit["holding"], edit["weight"])
        out[state] = d.screen
    return out


def facts_now(golden: dict, shown: dict[str, desk.Screen]) -> dict[str, list[dict]]:
    return desk_scoring.expected_facts(
        golden, {state: desk_tools.DeskTools(s) for state, s in shown.items()})


def pin(expected: dict, snapshot: str, path: Path = PINNED) -> None:
    path.write_text(json.dumps({"snapshot": snapshot, "values": desk_scoring.pins(expected)},
                               indent=1) + "\n")


def drift(expected: dict, snapshot: str, path: Path = PINNED) -> list[str]:
    """Why a run may not start: values that differ from the pinned ones, or no pins."""
    pinned = json.loads(path.read_text()) if path.exists() else {}
    if pinned.get("snapshot") != snapshot:
        return [f"nothing is pinned for {snapshot}; run --pin and check the values"]
    return scoring.check_pins(desk_scoring.pins(expected), pinned["values"])


# --- asking -----------------------------------------------------------------------------------


def ask_one(agent, q: dict, repeat: int, screen: desk.Screen) -> dict:
    """One question, after its earlier ones, which are really asked in the same conversation."""
    ids, before, cost, tokens = [], [], 0.0, 0
    for question in q.get("earlier", []):
        agent.claim()
        out = agent.ask(question, screen, earlier=ids)
        stored = desk_scoring.from_run(out)
        cost, tokens = cost + stored["cost"], tokens + stored["tokens"]
        before.append({"question": question, "answer": stored["text"]})
        if out["answer"]:
            ids.append(out["answer"]["id"])
    if len(ids) == len(before):
        agent.claim()
        stored = desk_scoring.from_run(agent.ask(q["question"], screen, earlier=ids))
    else:  # without its context the question would be a different one
        stored |= {"status": "error", "verdict": None, "text": "", "first_text": "", "calls": [],
                   "cost": 0.0, "tokens": 0, "error": "the question before it got no answer"}
    return {"id": q["id"], "repeat": repeat, "question": q["question"]} | stored | {
        "earlier": before, "cost_earlier": cost, "tokens_earlier": tokens}


def ask_all(golden: dict, shown: dict[str, desk.Screen], repeats: int,
            make_agent: Callable[[int], object], done: Callable[[dict], None] = lambda a: None,
            workers: int = config.LIVE_EVAL_WORKERS) -> list[dict]:
    """Every question, `repeats` times. Each agent answers one question at a time and keeps its
    own memory; only the earlier questions of the same item are ever passed on."""
    idle: queue.SimpleQueue = queue.SimpleQueue()
    for n in range(workers):
        idle.put(make_agent(n))
    lock = threading.Lock()

    def work(job: tuple[int, dict]) -> dict:
        repeat, q = job
        agent = idle.get()
        try:
            answer = ask_one(agent, q, repeat, shown[q["state"]])
        finally:
            idle.put(agent)
        with lock:
            done(answer)
        return answer

    jobs = [(r, q) for r in range(1, repeats + 1) for q in golden["questions"]]
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(work, jobs))


def only(golden: dict, ids: list[str] | None) -> dict:
    """The golden set with just these questions, or all of them."""
    if not ids:
        return golden
    unknown = set(ids) - {q["id"] for q in golden["questions"]}
    if unknown:
        raise ValueError(f"no question called {', '.join(sorted(unknown))}")
    return golden | {"questions": [q for q in golden["questions"] if q["id"] in ids]}


def estimate(golden: dict, repeats: int, saved: Path) -> list[str]:
    """What a run would send, and its likely cost, going by the answers already on this computer.
    Only their request counts and costs are read."""
    asked = sum(1 + len(q.get("earlier", [])) for q in golden["questions"]) * repeats
    most = (config.LIVE_ASK_TOOL_ROUNDS + 1) + config.ANALYST_RETRIES
    lines = [f"{len(golden['questions'])} questions x {repeats}, with the earlier ones of "
             f"follow-ups: {asked} questions sent to the agent",
             f"at most {asked * most:,} requests to {config.LLM_MODEL}, {most} for each question"]
    records = [json.loads(p.read_text()) for p in sorted(Path(saved).glob("*.json"))]
    if not records:
        return lines + ["no saved answers to estimate the cost from"]
    calls = statistics.mean(r["run"]["ai_calls"] for r in records)
    cost = statistics.mean(r["answer"]["cost"] for r in records)
    return lines + [f"about {asked * calls:,.0f} requests and ${asked * cost:.2f}, going by the "
                    f"mean of {len(records)} saved answers ({calls:.1f} requests, ${cost:.4f} "
                    "each)"]


# --- storing and reporting --------------------------------------------------------------------


def _write_lines(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def _read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def _write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def finish(run_dir: Path, private: Path, golden: dict, answers: list[dict], expected: dict,
           meta: dict, golden_path: Path = GOLDEN) -> dict:
    """Score a run and store it twice: complete in the private folder, and without tool results
    or prices in the published one. Returns the summary."""
    for folder in (run_dir, private):
        folder.mkdir(parents=True, exist_ok=True)
    _write_lines(private / "answers.jsonl", answers)
    asked = {q["id"] for q in golden["questions"]}
    expected = {k: v for k, v in expected.items() if k.split("#")[0] in asked}
    scores = desk_scoring.score_run(golden, answers, expected)
    public = [desk_scoring.published(a) for a in answers]
    summary = {"meta": meta, **desk_scoring.summarize_run(scores),
               "withheld": sum(a["withheld"] for a in public), "judge": None}
    shutil.copyfile(golden_path, run_dir / "desk_golden.yaml")
    _write_lines(run_dir / "answers.jsonl", public)
    _write_json(run_dir / "expected.json", expected)
    _write_json(run_dir / "scores.json", scores)
    _store(run_dir, summary, scores, golden)
    return summary


def _store(run_dir: Path, summary: dict, scores: list[dict], golden: dict) -> None:
    _write_json(run_dir / "summary.json", summary)
    (run_dir / "report.md").write_text(report(summary, scores, golden))


def rescore(run_dir: Path, private: Path = PRIVATE) -> bool:
    """Score a stored run again and say whether every score is the same. Nothing is rewritten: if
    the scorer has changed, a new run is made (P12)."""
    run_dir = Path(run_dir)
    answers = private / run_dir.name / "answers.jsonl"
    if not answers.exists():
        raise FileNotFoundError("the complete answers of this run are not on this computer")
    golden = desk_scoring.load_golden(run_dir / "desk_golden.yaml")
    expected = json.loads((run_dir / "expected.json").read_text())
    scores = desk_scoring.score_run(golden, _read_lines(answers), expected)
    summary = json.loads((run_dir / "summary.json").read_text())
    again = json.loads(json.dumps(desk_scoring.summarize_run(scores)))
    return (json.loads(json.dumps(scores)) == json.loads((run_dir / "scores.json").read_text())
            and all(again[k] == summary[k] for k in again))


def write_pack(run_dir: Path, private: Path = PRIVATE) -> Path:
    """The judge's reading: answers and complete results, without any score. Private."""
    folder = private / Path(run_dir).name
    golden = desk_scoring.load_golden(Path(run_dir) / "desk_golden.yaml")
    path = folder / "judge-pack.json"
    _write_json(path, desk_scoring.judge_pack(golden, _read_lines(folder / "answers.jsonl")))
    return path


def merge_judge(file: Path, judge: str, results: Path = RESULTS) -> dict:
    """Add a judge's verdicts to the run whose private folder the file is in."""
    folder = Path(file).resolve().parent
    run_dir = results / folder.name
    summary = json.loads((run_dir / "summary.json").read_text())
    scores = json.loads((run_dir / "scores.json").read_text())
    summary["judge"] = desk_scoring.merge_judgement(
        json.loads(Path(file).read_text()), _read_lines(folder / "answers.jsonl"), judge)
    _store(run_dir, summary, scores, desk_scoring.load_golden(run_dir / "desk_golden.yaml"))
    return summary["judge"]


RATES = (  # label, key in the metrics, what it means
    ("Answers that passed", "pass_rate", "Every check for its kind of question was met"),
    ("Expected facts stated", "facts_present", "Right value and right sign, as precise as written"),
    ("Facts from the expected field", "field_match",
     "Of those stated: read from the field asked about, not an equal number elsewhere"),
    ("Numbers failing, first draft", "failing_first",
     "Numbers and quotations the agent's own check rejects, before any correction"),
    ("Numbers failing, final answer", "failing_final", "The same, in the answer shown"),
    ("Corrected", "corrected", "The first draft failed the check and the second passed"),
    ("Flagged", "flagged", "Shown with a warning, because the correction failed too"),
    ("Right tools", "tools", "Questions in scope that called a tool they needed"),
    ("Refusals", "refusals", "Questions out of scope that were declined, with no advice"),
    ("Verdicts", "verdicts", "The answer's last line gives a verdict the question accepts"),
)


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _asked(q: dict) -> str:
    """The question as the report shows it; a follow-up makes no sense without the one before."""
    before = "; ".join(q.get("earlier", []))
    return _cell(q["question"] + (f" (after: {before})" if before else ""))


def _number(x: float | None, form: str) -> str:
    return "n/a" if x is None else format(x, form)


def report(summary: dict, scores: list[dict], golden: dict) -> str:
    """The readable report: the result first, then what failed and why, then its limits."""
    m, meta, spread = summary["metrics"], summary["meta"], summary["spread"]
    low, high = summary["pass_range"]
    rows: dict[str, list[dict]] = {}
    for s in scores:
        rows.setdefault(s["id"], []).append(s)
    asked = [q for q in golden["questions"] if q["id"] in rows]
    broken = [q for q in asked if not all(s["passed"] for s in rows[q["id"]])]
    several = meta["repeats"] > 1

    def table(key: str) -> str:
        ends = spread.get(key)
        shown = _pct(m[key])
        return f"{shown} ({_pct(ends[0])} to {_pct(ends[1])})" if several and ends else shown

    lines = [
        "# The live portfolio's agent, tested", "",
        f"**{m['passed']} of {m['answers']} answers passed ({_pct(m['pass_rate'])}). "
        f"The 95% range is {_pct(low)} to {_pct(high)}.**", "",
        f"{len(asked)} questions were asked {meta['repeats']} time{'s' * several} each on "
        f"{meta['started'][:10]}, at commit `{meta['commit'] or 'none'}`"
        f"{' with uncommitted changes' * bool(meta.get('dirty'))}. Every answer is about one "
        f"fixed portfolio, saved prices (`{meta['snapshot']}`) and invented headlines. The model "
        f"was `{meta['model'] or 'not reported'}`. The rules are in "
        "[P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result), and were "
        "written before the first run.", "",
        "| Measure | Result | What it means |", "| --- | --- | --- |",
        *(f"| {label} | {table(key)} | {meaning} |" for label, key, meaning in RATES),
        f"| Wrong or missing signs | {m['sign_errors']} of {m['facts']} facts | "
        "The value was right but not its sign |",
        f"| False refusals | {m['false_refusals']} | Questions in scope that were declined |",
        f"| Median time | {_number(m['median_seconds'], '.1f')} seconds | For one answer |",
        f"| Median tokens | {_number(m['median_tokens'], ',.0f')} | For one answer |",
        f"| Median cost | ${_number(m['median_cost'], '.4f')} | For one answer; "
        f"${m['total_cost']:.2f} for the run, with the earlier questions of follow-ups |",
        f"| Model errors | {m['model_errors']} | No answer came back. They count as failed, and "
        "are left out of the medians |", "",
    ]
    if several:
        lines += ["Brackets show the lowest and highest repeat.", ""]
    lines += ["## By category", "", "| Category | Passed |", "| --- | --- |",
              *(f"| {c.capitalize()} | {n['passed']} of {n['answers']} |"
                for c, n in m["by_category"].items()), "",
              "## What failed", ""]
    if not broken:
        lines += ["Every answer passed.", ""]
    for q in broken:
        failed = [s for s in rows[q["id"]] if not s["passed"]]
        lines += [f"**{q['id']}: {_asked(q)}** "
                  f"{len(rows[q['id']]) - len(failed)} of {len(rows[q['id']])} passed. "
                  f"It tests: {q['probe']}.", "",
                  *(f"- Repeat {s['repeat']}: {_cell('; '.join(s['why']))}." for s in failed), ""]
    lines += ["## Does each sentence mean what the results say?", "", *_judge_lines(summary), ""]
    lines += ["## Every question", "", "| Question | Category | Kind | Passed |",
              "| --- | --- | --- | --- |",
              *(f"| {_asked(q)} | {q['category']} | {q['kind']} | "
                f"{sum(s['passed'] for s in rows[q['id']])} of {len(rows[q['id']])} |"
                for q in asked), "",
              "## Limits", "",
              "- The questions were written by the builder's AI assistant, not by users. There is "
              "no held-out set.",
              "- One portfolio, one day's prices and one set of invented headlines. Real headlines "
              "are longer, messier and more numerous.",
              "- The range draws whole questions again, because repeats of one question are not "
              "independent. It says nothing about questions of another kind, and it is too narrow "
              "when almost everything passes.",
              "- A pass means that the expected facts and words are there. A sentence beside them "
              "can still be wrong. That is what the judge looks for.",
              f"- {summary['withheld']} of {m['answers']} answers state a market price or level. "
              "Their text is withheld here, but they were scored in full.",
              "- Scoring this run again needs the complete tool results, which hold market prices "
              "and stay on the builder's computer.", ""]
    return "\n".join(lines)


def _judge_lines(summary: dict) -> list[str]:
    """The judge's section. It never changes the pass rate."""
    j = summary["judge"]
    if not j:
        return ["Not judged yet. The pass rate above does not cover this."]
    lines = [f"A model judge ({j['judge']}) read one answer to each question beside its tool "
             f"results. It called {j['sound']} of {j['rated']} sound. In {j['contradicted']} a "
             f"sentence is contradicted by the results, and in {j['unsupported']} a sentence is "
             "not supported by them. This is a model's opinion, reported beside the pass rate and "
             "not part of it."]
    if j["found"]:
        lines += ["", "| Question | Verdict | Sentence | Why |", "| --- | --- | --- | --- |",
                  *(f"| {f['id']} | {f['verdict']} | {_cell(f['sentence'])} | {_cell(f['why'])} |"
                    for f in j["found"])]
    return lines


# --- the command line -------------------------------------------------------------------------


def live(golden: dict, repeats: int, ids: list[str] | None) -> int:  # pragma: no cover - paid
    from agent import collect, desk_agent

    shown = screens(golden, lambda: load_snapshot(golden["setup"]["snapshot"]))
    expected, snapshot = facts_now(golden, shown), golden["setup"]["snapshot"]
    problems = drift(expected, snapshot)
    # Both searches must work before anything is paid for.
    collect._embedder().load()
    tools = desk_tools.DeskTools(shown["start"], embedder=collect._embedder())
    for name in ("search_docs", "search_news"):
        problems += [e for e in [tools.call(name, {"query": "half-life of news"}).get("error")]
                     if e]
    if problems:
        print("not started:\n  " + "\n  ".join(problems))
        return 2
    asked, started, commit = only(golden, ids), datetime.now(), _git("rev-parse", "--short", "HEAD")
    name = f"{PREFIX}{started:%Y%m%d-%H%M%S}-{commit or 'nocommit'}{'-partial' * bool(ids)}"
    private = PRIVATE / name
    private.mkdir(parents=True)
    total, count = len(asked["questions"]) * repeats, 0

    def done(a: dict) -> None:  # a crash loses nothing that was paid for
        nonlocal count
        count += 1
        with (private / "answers.partial.jsonl").open("a") as f:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
        print(f"[{count}/{total}] {a['id']} repeat {a['repeat']}: {a['status']} "
              f"{a['seconds']:.0f}s ${a['cost'] + a['cost_earlier']:.4f}", flush=True)

    answers = ask_all(asked, shown, repeats,
                      lambda n: desk_agent.DeskAgent(folder=private / f"agent-{n + 1}"), done)
    meta = {
        "started": started.isoformat(timespec="seconds"), "commit": commit,
        "dirty": bool(_git("status", "--porcelain", "--", ".", ":(exclude)evals/live/results")),
        "snapshot": snapshot, "repeats": repeats, "questions": len(asked["questions"]),
        "model": ", ".join(sorted({a["model"] for a in answers} - {""})),
        "golden_sha": _sha(GOLDEN), "code_sha": {p: _sha(ROOT / p) for p in CODE},
        "price_date": str(config.LLM_PRICE_DATE),
    }
    finish(RESULTS / name, private, asked, answers, expected, meta)
    (private / "answers.partial.jsonl").unlink()
    print((RESULTS / name / "report.md").read_text())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", nargs="+", metavar="ID")
    parser.add_argument("--repeats", type=int, default=config.EVAL_REPEATS)
    parser.add_argument("--rescore", type=Path, metavar="DIR")
    parser.add_argument("--judge-pack", type=Path, metavar="DIR")
    parser.add_argument("--judge-merge", type=Path, metavar="FILE")
    parser.add_argument("--judge", help="the model that judged, by name")
    args = parser.parse_args(argv)
    if args.judge_merge and not args.judge:
        parser.error("--judge-merge needs --judge, the name of the model that judged")
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.rescore:
        same = rescore(args.rescore, PRIVATE)
        print(f"{args.rescore.name}: " + ("every score is the same" if same else
                                          "scored DIFFERENTLY; the stored files are unchanged"))
        return 0 if same else 1
    if args.judge_pack:
        print(f"written, privately: {write_pack(args.judge_pack, PRIVATE)}")
        return 0
    if args.judge_merge:
        j = merge_judge(args.judge_merge, args.judge, RESULTS)
        print(f"{j['sound']} of {j['rated']} sound, {j['contradicted']} contradicted, "
              f"{j['unsupported']} unsupported")
        return 0
    golden = desk_scoring.load_golden(GOLDEN)
    problems = desk_scoring.validate(golden)
    if problems:
        print("the golden set has problems:\n  " + "\n  ".join(problems))
        return 2
    if args.dry_run:
        from agent.desk_agent import ANSWERS

        print("\n".join(estimate(only(golden, args.only), args.repeats, ANSWERS)))
        return 0
    if args.pin:  # pragma: no cover - needs the saved prices
        snapshot = golden["setup"]["snapshot"]
        expected = facts_now(golden, screens(golden, lambda: load_snapshot(snapshot)))
        pin(expected, snapshot)
        print(f"pinned {len(expected)} facts for {snapshot}")
        return 0
    return live(golden, args.repeats, args.only)  # pragma: no cover - paid


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
