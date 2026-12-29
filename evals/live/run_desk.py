"""Ask the live portfolio's agent its golden set, and publish what it scored (P12, Step D6).

    python -m evals.live.run_desk --pin          store the engines' values for the fixed screen
    python -m evals.live.run_desk --dry-run      requests and likely cost; nothing is sent
    python -m evals.live.run_desk                ask every question EVAL_REPEATS times
    python -m evals.live.run_desk --only ID ...  some questions (a partial run)
    python -m evals.live.run_desk --fresh ...    the same with the new questions of the retest
    python -m evals.live.run_desk --rescore DIR  score a stored run again, without the model
    python -m evals.live.run_desk --judge-pack DIR [--parts N]          what the judges read
    python -m evals.live.run_desk --judge-merge FILE ... --judge NAME   add their verdicts

The screen is the same every time: saved prices, a stopped clock and invented headlines. A run is
published in evals/live/results/desk-<time>-<commit>/. The complete tool results hold market
prices, so they stay in data/live/eval/answers/<same name>/, which Git ignores. Scoring a run
again needs that private copy.

A run starts only from committed code. Every answer is saved when it arrives. If a run stops, or
too many questions get no answer, nothing is published and the same command continues it.
"""

from __future__ import annotations

import argparse
import json
import queue
import shutil
import statistics
import sys
import threading
import time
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
FRESH, FRESH_PINNED = HERE / "desk_fresh.yaml", HERE / "desk_fresh_pinned.json"
RESULTS = HERE / "results"
PRIVATE = data.DATA_DIR / config.LIVE_DIR / "eval" / "answers"
PREFIX = "desk-"
UNFINISHED = "answers.partial.jsonl"  # one line for each try; the last one counts
RETRIES = 2  # times a question that got no answer is asked again before the run stops
WAIT_SECONDS = 10  # before each of those, so that a short outage can pass
MAX_ERRORS = 0.05  # with a larger share of answers missing, a run is not published
JUDGE_PARTS = 6


class Stopped(Exception):
    """The run cannot start, or cannot be published yet."""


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
        before.append({"question": question, "answer": stored["text"], "calls": stored["calls"]})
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


def ask_all(jobs: list[tuple[int, dict]], shown: dict[str, desk.Screen],
            make_agent: Callable[[int], object], done: Callable[[dict], None] = lambda a: None,
            workers: int = config.LIVE_EVAL_WORKERS) -> list[dict]:
    """Every job, a repeat and its question. Each agent answers one question at a time and keeps
    its own memory; only the earlier questions of the same item are ever passed on."""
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

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(work, jobs))


def _saved(path: Path) -> dict[tuple[str, int], dict]:
    """The answers of a run that stopped. A crash can cut the last line short; it is dropped."""
    kept = {}
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            a = json.loads(line)
        except json.JSONDecodeError:
            continue
        kept[a["id"], a["repeat"]] = a
    return kept


def ask_until_answered(golden: dict, shown: dict[str, desk.Screen], repeats: int,
                       make_agent: Callable[[int], object], saved: Path,
                       workers: int = config.LIVE_EVAL_WORKERS,
                       wait: Callable[[float], None] = time.sleep) -> list[dict]:
    """Every question, `repeats` times, each saved when it arrives. An answered question is never
    asked again, whatever the answer. One that got no answer is, up to RETRIES times, and what
    the failed tries cost is kept. Raises Stopped if too many are still missing."""
    kept = _saved(saved)
    fresh = saved.with_suffix(".new")
    _write_lines(fresh, list(kept.values()))
    fresh.replace(saved)
    plan = [(r, q) for r in range(1, repeats + 1) for q in golden["questions"]]

    def missing() -> list[tuple[int, dict]]:
        return [(r, q) for r, q in plan
                if kept.get((q["id"], r), {"status": "error"})["status"] == "error"]

    def done(a: dict) -> None:
        before = kept.get((a["id"], a["repeat"]))
        a["tries"] = 1 + (before["tries"] if before else 0)
        if before:
            a["cost_earlier"] += before["cost"] + before["cost_earlier"]
            a["tokens_earlier"] += before["tokens"] + before["tokens_earlier"]
        kept[a["id"], a["repeat"]] = a
        with saved.open("a") as f:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
        print(f"[{len(kept)}/{len(plan)}] {a['id']} repeat {a['repeat']}: {a['status']} "
              f"{a['seconds']:.0f}s ${a['cost'] + a['cost_earlier']:.4f}", flush=True)

    for attempt in range(1 + RETRIES):
        left = missing()
        if not left:
            break
        if attempt:
            print(f"{len(left)} got no answer; asking again", flush=True)
            wait(WAIT_SECONDS)
        ask_all(left, shown, make_agent, done, workers)
    failed = len(missing())
    if failed > MAX_ERRORS * len(plan):
        raise Stopped(f"{failed} of {len(plan)} answers are missing after {1 + RETRIES} tries. "
                      "Nothing was scored or published. The rest is saved: run the same command "
                      "again to continue.")
    return [kept[q["id"], r] for r, q in plan]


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
    most = (config.LIVE_ASK_TOOL_ROUNDS + 1 + config.ANALYST_RETRIES
            + config.LIVE_ASK_VERDICT_RETRIES)
    lines = [f"{len(golden['questions'])} questions x {repeats}, with the earlier ones of "
             f"follow-ups: {asked} questions sent to the agent",
             f"at most {asked * most:,} requests to {config.LLM_MODEL}, {most} for each question; "
             f"one that gets no answer is asked again, up to {RETRIES} times"]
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
               "withheld": sum(a["withheld"] for a in public),
               "verdict_asked": sum(a.get("verdict_asked", False) for a in answers),
               "judge": None, "both": None}
    shutil.copyfile(golden_path, run_dir / "desk_golden.yaml")
    _write_lines(run_dir / "answers.jsonl", public)
    _write_json(run_dir / "expected.json", expected)
    _write_json(run_dir / "scores.json", scores)
    _store(run_dir, summary, scores, golden)
    return summary


def _store(run_dir: Path, summary: dict, scores: list[dict], golden: dict) -> None:
    (run_dir / "report.md").write_text(report(summary, scores, golden))
    _write_json(run_dir / "summary.json", summary)  # last: a run with a summary is finished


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


def write_pack(run_dir: Path, private: Path = PRIVATE, parts: int = JUDGE_PARTS) -> list[Path]:
    """The judges' reading: every answer with its complete results, without any score. Private."""
    folder = private / Path(run_dir).name
    golden = desk_scoring.load_golden(Path(run_dir) / "desk_golden.yaml")
    packs = desk_scoring.judge_packs(golden, _read_lines(folder / "answers.jsonl"), parts)
    for old in folder.glob("judge-pack-*.json"):
        old.unlink()
    paths = [folder / f"judge-pack-{n}.json" for n in range(1, parts + 1)]
    for path, pack in zip(paths, packs, strict=True):
        _write_json(path, pack)
    return paths


def merge_judge(files: list[Path], judge: str, results: Path = RESULTS) -> dict:
    """Add the judge's verdicts to the run whose private folder the files are in. Together they
    must cover every answer. Returns the summary."""
    folders = {Path(f).resolve().parent for f in files}
    if len(folders) != 1:
        raise ValueError("the files must all be in the private folder of one run")
    folder = folders.pop()
    run_dir = results / folder.name
    summary = json.loads((run_dir / "summary.json").read_text())
    scores = json.loads((run_dir / "scores.json").read_text())
    entries = [e for f in files for e in json.loads(Path(f).read_text())]
    summary["judge"] = desk_scoring.merge_judgement(
        entries, _read_lines(folder / "answers.jsonl"), judge)
    summary["both"] = desk_scoring.both(scores, summary["judge"])
    _store(run_dir, summary, scores, desk_scoring.load_golden(run_dir / "desk_golden.yaml"))
    return summary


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
        f"# {'PARTIAL run: the' if meta['partial'] else 'The'} live portfolio's agent, tested", "",
        *_headline_lines(summary), "",
        f"{len(asked)} questions were asked {meta['repeats']} time{'s' * several} each on "
        f"{meta['started'][:10]}, at commit `{meta['commit'] or 'none'}`. Every answer is "
        f"about one fixed portfolio, saved prices (`{meta['snapshot']}`) and invented headlines. "
        f"The model was `{meta['model'] or 'not reported'}`. The rules are in "
        "[P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result), and were "
        "written before the first run" + ("; later changes are in its change log."
                                         if meta["earlier_runs"] else "."), "",
        "| Measure | Result | What it means |", "| --- | --- | --- |",
        *(f"| {label} | {table(key)} | {meaning} |" for label, key, meaning in RATES),
        f"| Wrong or missing signs | {m['sign_errors']} of {m['facts']} facts | "
        "The value was right but not its sign |",
        f"| Right but flagged | {m['right_but_flagged']} | The tools gave every number, but the "
        "agent's own check rejected how one was written or cited. The user sees a warning, so "
        "they count as failed |",
        f"| False refusals | {m['false_refusals']} | Questions in scope that were declined |",
        f"| Median time | {_number(m['median_seconds'], '.1f')} seconds | For one answer |",
        f"| Median tokens | {_number(m['median_tokens'], ',.0f')} | For one answer |",
        f"| Median cost | ${_number(m['median_cost'], '.4f')} | For one answer; "
        f"${m['total_cost']:.2f} for the run, with the earlier questions of follow-ups "
        "and failed tries |",
        f"| Model errors | {m['model_errors']} | No answer came back. They count as failed, and "
        "are left out of the medians |",
        f"| Asked again | {m['tried_again']} | The first try got no answer from the model. An "
        "answer, once given, is never replaced |",
        # Runs before change log 0.38 never asked.
        *([f"| Verdict asked for | {summary['verdict_asked']} | The answer came without its "
           "verdict line, and the model was asked for that line alone |"]
          if "verdict_asked" in summary else []), "",
    ]
    if several:
        lines += ["Brackets show the lowest and highest repeat.", ""]
    lines += ["## By category", "", "| Category | Passed by code |", "| --- | --- |",
              *(f"| {c.capitalize()} | {n['passed']} of {n['answers']} |"
                for c, n in m["by_category"].items()), "",
              "## What failed", ""]
    if not broken:
        lines += ["Every answer passed by code.", ""]
    for q in broken:
        failed = [s for s in rows[q["id"]] if not s["passed"]]
        lines += [f"**{q['id']}: {_asked(q)}** "
                  f"{len(rows[q['id']]) - len(failed)} of {len(rows[q['id']])} passed. "
                  f"It tests: {q['probe']}.", "",
                  *(f"- Repeat {s['repeat']}: {_cell('; '.join(s['why']))}." for s in failed), ""]
    lines += ["## Does each sentence mean what the results say?", "",
              *_judge_lines(summary, scores), ""]
    lines += ["## Every question", "", "| Question | Category | Kind | Passed by code |",
              "| --- | --- | --- | --- |",
              *(f"| {_asked(q)} | {q['category']} | {q['kind']} | "
                f"{sum(s['passed'] for s in rows[q['id']])} of {len(rows[q['id']])} |"
                for q in asked), "",
              "## Earlier runs", "", *_earlier_lines(meta["earlier_runs"]), "",
              "## Limits", "",
              *_question_limits(meta),
              "- One portfolio, one day's prices and one set of invented headlines. Real headlines "
              "are longer, messier and more numerous.",
              "- The range draws whole questions again, because repeats of one question are not "
              "independent. If all or none pass, it is Wilson's range on the number of questions. "
              "It says nothing about questions of another kind, and it is too narrow when almost "
              "everything passes.",
              "- A pass by code means that the expected facts and words are there. A sentence "
              "beside them can still be wrong. That is what the judge looks for, and the judge is "
              "a model too.",
              f"- {summary['withheld']} of {m['answers']} answers state a market price or level. "
              "Their text is withheld here, but they were scored in full.",
              "- Scoring this run again needs the complete tool results, which hold market prices "
              "and stay on the builder's computer.", ""]
    return "\n".join(lines)


def _question_limits(meta: dict) -> list[str]:
    """Where the questions came from, which decides how far the score can be trusted."""
    fresh = meta.get("golden") == FRESH.name
    out = ["- A separate Claude agent wrote these questions without seeing any result, and they "
           "were committed before the changed agent answered them. They were still written by an "
           "AI, not by users." if fresh else
           "- The questions were written by the builder's AI assistant, not by users."]
    if any(r.get("agent_changed_since") for r in meta["earlier_runs"]):
        out.append("- The agent was changed after it had answered these same questions, so this "
                   "score may flatter it. Questions it has not met are a fairer measure.")
    return out


def _headline_lines(summary: dict) -> list[str]:
    """The three figures of P12. "Both" leads once the judge has read the answers."""
    m, j, both = summary["metrics"], summary["judge"], summary["both"]
    low, high = summary["pass_range"]
    code = f"{m['passed']} of {m['answers']} ({_pct(m['pass_rate'])})"
    if not j:
        return [f"**{code} answers passed by code. The 95% range is {_pct(low)} to "
                f"{_pct(high)}.**", "",
                "**The judge has not read them yet.** A pass by code checks facts and wording, "
                "not meaning, so this is not the final figure."]
    return [f"**{both['passed']} of {m['answers']} answers ({_pct(both['rate'])}) passed by code "
            f"and were judged sound. The 95% range is {_pct(both['range'][0])} to "
            f"{_pct(both['range'][1])}.**", "",
            "| Passed by code | Judged sound | Both |", "| --- | --- | --- |",
            f"| {code} | {j['sound']} of {j['rated']} read ({_pct(j['sound'] / j['rated'])}) | "
            f"**{both['passed']} of {m['answers']} ({_pct(both['rate'])})** |"]


def _judge_lines(summary: dict, scores: list[dict]) -> list[str]:
    """The judge's section. It never changes what passed by code."""
    j = summary["judge"]
    if not j:
        return ["Not judged yet. What passed by code does not cover this."]
    passed = {desk_scoring.answer_key(s) for s in scores if s["passed"]}
    lines = [f"A model judge ({j['judge']}) read every answer beside its tool results, without "
             f"its score. It called {j['sound']} of {j['rated']} sound. In {j['contradicted']} a "
             f"sentence is contradicted by the results, and in {j['unsupported']} a sentence is "
             "not supported by them. This is a model's opinion."]
    for title, found in (
            ("Passed by code, but not sound", [f for f in j["found"] if f["id"] in passed]),
            ("Failed by code, and not sound", [f for f in j["found"] if f["id"] not in passed])):
        lines += ["", f"### {title}", ""]
        lines += ["| Answer | Verdict | Sentence | Why |", "| --- | --- | --- | --- |",
                  *(f"| {f['id']} | {f['verdict']} | {_cell(f['sentence'])} | {_cell(f['why'])} |"
                    for f in found)] if found else ["None."]
    return lines


def _earlier_lines(runs: list[dict]) -> list[str]:
    if not runs:
        return ["None: this is the first run of the agent's test on this computer."]
    return [f"- `{r['name']}`: " + (f"{r['passed']} of {r['answers']} answers passed by code."
                                    if r["finished"] else
                                    f"not finished; {r['answers']} answers were saved.")
            for r in runs]


# --- before a run, and the run itself ---------------------------------------------------------


def run_files(root: Path = ROOT) -> list[str]:
    """Every file that an answer or its score depends on, and the rubric of its judge."""
    found = [root / "evals/scoring.py", root / "reports/rag/index.json",
             *(root / "evals/live").glob("desk_*"), root / "evals/live/run_desk.py",
             *(root / "agent").glob("*.py"), *(root / "agent").glob("*.md"),
             *(root / "plab").glob("*.py")]
    return sorted(p.relative_to(root).as_posix() for p in found)


def uncommitted(files: list[str], git: Callable[..., str] = _git) -> list[str]:
    """Why a run may not start: files that differ from the last commit, or were never in one."""
    if not git("rev-parse", "HEAD"):
        return ["there is no commit to run from"]
    tracked = set(git("ls-files", "--", *files).splitlines())
    changed = set(git("diff", "--name-only", "HEAD", "--", *files).splitlines())
    return [f"{f} is not committed, or was changed after its commit" for f in files
            if f not in tracked or f in changed]


def conditions(asked: dict, repeats: int, golden_path: Path = GOLDEN) -> dict:
    """What must be the same for a stopped run to be continued."""
    ids = [q["id"] for q in asked["questions"]]
    whole = {q["id"] for q in desk_scoring.load_golden(golden_path)["questions"]}
    return {"snapshot": asked["setup"]["snapshot"], "repeats": repeats, "questions": ids,
            "partial": set(ids) != whole or repeats < config.EVAL_REPEATS,
            "golden": golden_path.name, "golden_sha": _sha(golden_path),
            "code_sha": {f: _sha(ROOT / f) for f in run_files()},
            "price_date": str(config.LLM_PRICE_DATE)}


def _changed(old: dict, now: dict) -> bool:
    """The same questions were asked before, of an agent with other code or instructions."""
    def agent(meta: dict) -> dict:
        return {f: sha for f, sha in meta.get("code_sha", {}).items()
                if f.startswith(("agent/", "plab/"))}

    return old.get("golden_sha") == now.get("golden_sha") and agent(old) != agent(now)


def earlier_runs(results: Path, private: Path, now: dict | None = None) -> list[dict]:
    """Every run there has been here, finished or not, oldest first. `now` are the conditions of
    the run that is starting."""
    names = {p.name for folder in (results, private) for p in folder.glob(f"{PREFIX}*")
             if p.is_dir()}
    out = []
    for name in sorted(names, key=lambda n: n.replace(f"{PREFIX}fresh-", PREFIX)):
        summary, about = results / name / "summary.json", private / name / "run.json"
        if summary.exists():
            stored = json.loads(summary.read_text())
            m, old = stored["metrics"], stored["meta"]
            out.append({"name": name, "finished": True, "answers": m["answers"],
                        "passed": m["passed"]})
        else:
            old = json.loads(about.read_text()) if about.exists() else {}
            answers = _saved(private / name / UNFINISHED).values()
            out.append({"name": name, "finished": False,
                        "answers": sum(a["status"] != "error" for a in answers)})
        if now and out[-1]["answers"] and _changed(old, now):
            out[-1]["agent_changed_since"] = True
    return out


def _open(wanted: dict, results: Path, private: Path, started: datetime,
          commit: str) -> tuple[str, dict]:
    """The unfinished run with the same conditions, or a new one: its name and its facts."""
    for folder in sorted(private.glob(f"{PREFIX}*"), reverse=True):
        about = folder / "run.json"
        if about.exists() and not (results / folder.name / "summary.json").exists():
            meta = json.loads(about.read_text())
            if all(meta.get(k) == v for k, v in wanted.items()):
                print(f"continuing {folder.name}", flush=True)
                return folder.name, meta
    kind = "fresh-" * (wanted["golden"] == FRESH.name)
    name = f"{PREFIX}{kind}{started:%Y%m%d-%H%M%S}-{commit}{'-partial' * wanted['partial']}"
    meta = {"started": started.isoformat(timespec="seconds"), "commit": commit,
            "earlier_runs": earlier_runs(results, private, wanted)} | wanted
    (private / name).mkdir(parents=True)
    _write_json(private / name / "run.json", meta)
    return name, meta


def perform(asked: dict, repeats: int, shown: dict[str, desk.Screen], expected: dict,
            make_agent: Callable[[Path], object], started: datetime, commit: str,
            results: Path = RESULTS, private: Path = PRIVATE, golden_path: Path = GOLDEN,
            **asking) -> Path:
    """Ask, score and publish, or continue a run that stopped. Returns the published folder."""
    name, meta = _open(conditions(asked, repeats, golden_path), results, private, started, commit)
    folder = private / name
    answers = ask_until_answered(asked, shown, repeats,
                                 lambda n: make_agent(folder / f"agent-{n + 1}"),
                                 folder / UNFINISHED, **asking)
    meta["model"] = ", ".join(sorted({a["model"] for a in answers} - {""}))
    finish(results / name, folder, asked, answers, expected, meta, golden_path)
    (folder / UNFINISHED).unlink()
    return results / name


# --- the command line -------------------------------------------------------------------------


def live(golden: dict, repeats: int, ids: list[str] | None, golden_path: Path,
         pinned: Path) -> int:  # pragma: no cover - paid
    from agent import collect, desk_agent

    problems = uncommitted(run_files())
    shown = screens(golden, lambda: load_snapshot(golden["setup"]["snapshot"]))
    expected = facts_now(golden, shown)
    problems += drift(expected, golden["setup"]["snapshot"], pinned)
    # Both searches must work before anything is paid for.
    collect._embedder().load()
    tools = desk_tools.DeskTools(shown["start"], embedder=collect._embedder())
    for name in ("search_docs", "search_news"):
        problems += [e for e in [tools.call(name, {"query": "half-life of news"}).get("error")]
                     if e]
    if problems:
        print("not started:\n  " + "\n  ".join(problems))
        return 2
    try:
        run_dir = perform(only(golden, ids), repeats, shown, expected,
                          lambda folder: desk_agent.DeskAgent(folder=folder), datetime.now(),
                          _git("rev-parse", "--short", "HEAD"), RESULTS, PRIVATE, golden_path)
    except Stopped as reason:
        print(reason)
        return 1
    print((run_dir / "report.md").read_text())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", nargs="+", metavar="ID")
    parser.add_argument("--fresh", action="store_true",
                        help="the new questions written for the retest")
    parser.add_argument("--repeats", type=int, default=config.EVAL_REPEATS)
    parser.add_argument("--rescore", type=Path, metavar="DIR")
    parser.add_argument("--judge-pack", type=Path, metavar="DIR")
    parser.add_argument("--parts", type=int, default=JUDGE_PARTS,
                        help="files to split the judges' reading into")
    parser.add_argument("--judge-merge", type=Path, nargs="+", metavar="FILE")
    parser.add_argument("--judge", help="the model that judged, by name")
    args = parser.parse_args(argv)
    if args.judge_merge and not args.judge:
        parser.error("--judge-merge needs --judge, the name of the model that judged")
    if args.repeats < 1 or args.parts < 1:
        parser.error("--repeats and --parts must be at least 1")
    if args.rescore:
        same = rescore(args.rescore, PRIVATE)
        print(f"{args.rescore.name}: " + ("every score is the same" if same else
                                          "scored DIFFERENTLY; the stored files are unchanged"))
        return 0 if same else 1
    if args.judge_pack:
        paths = write_pack(args.judge_pack, PRIVATE, args.parts)
        print("written, privately:\n  " + "\n  ".join(map(str, paths)))
        return 0
    if args.judge_merge:
        summary = merge_judge(args.judge_merge, args.judge, RESULTS)
        j, both = summary["judge"], summary["both"]
        print(f"{both['passed']} of {summary['metrics']['answers']} passed by code and were "
              f"judged sound; {j['sound']} of {j['rated']} sound, "
              f"{j['contradicted']} contradicted, "
              f"{j['unsupported']} unsupported")
        return 0
    path, pinned, each = ((FRESH, FRESH_PINNED, config.LIVE_EVAL_FRESH_PER_CATEGORY) if args.fresh
                          else (GOLDEN, PINNED, config.LIVE_EVAL_PER_CATEGORY))
    golden = desk_scoring.load_golden(path)
    problems = desk_scoring.validate(golden, per_category=each)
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
        pin(expected, snapshot, pinned)
        print(f"pinned {len(expected)} facts for {snapshot}")
        return 0
    return live(golden, args.repeats, args.only, path, pinned)  # pragma: no cover - paid


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
