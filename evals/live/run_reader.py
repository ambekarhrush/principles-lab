"""Read the sampled headlines with the model and score them against the labels (P12, Step D6).

    python -m evals.live.run_reader --half development            read, score, store
    python -m evals.live.run_reader --half development --dry-run  what it would send and cost
    python -m evals.live.run_reader --rescore <folder>            score a stored run again

A run starts only if the labels and the sample are committed and unchanged. The held-out half
also needs a development run first and committed code, and it is scored once: a second look needs
new headlines. If a run stops part-way, the same command continues it. Each run is stored in
evals/live/results/reader-<half>-<time>-<commit>/:

    readings.jsonl   every reading by story number: no titles, reasons or quotes
    labels.jsonl     the labels used
    labellers.jsonl  what each of the two labellers said, and what the third settled
    sample.json      each story's group, and the size of each group
    summary.json     results, and the hashes of everything that produced them
    report.md        the readable report

The files are enough to score the run again without a headline or a model.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from agent import llm, reader
from evals.live import reader_scoring as scoring
from plab import config

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
# The code and rules a run depends on: hashed into its summary.
CODE = ("evals/live/reader_scoring.py", "evals/live/run_reader.py", "evals/live/keyword_reader.py",
        "evals/live/sample.py", "agent/reader.py", "agent/llm.py", "agent/reading_rules.md",
        "plab/ranking.py", "plab/config.py")
READERS = ("model", "keyword", "thinking")
# What reading once with thinking off cost: 878 stories for $0.1007, second tries included, from
# docs/build-journal/16-real-headlines.md ("The same stories, corrected rulebook").
MEASURED_COST, MEASURED_STORIES = 0.1007, 878
NO_THINKING = {  # fixed words, so nothing the service said is published
    "unanswered": "the service left a whole batch of its requests unanswered",
    "unusable": "the model answered, but none of its replies was a record that passes the rules",
}
UNFINISHED = "readings.partial.jsonl"
# The start of every reason agent/reader.py can give. Only these words are published, because the
# rest of a reason can repeat what the model wrote, and so a headline.
NOTES = ("the request to the model failed", "the model's reply did not have the expected shape",
         "something unexpected went wrong", "the reply must be one JSON object",
         "the fields must be exactly", "reason must be one short sentence",
         "quote must be words copied from the headline", "drivers must be a list of objects",
         "driver must be one from the table", "direction must be up or down",
         "a company driver needs the company's name",
         "the company must be named as it is in the headline", "severity must be 0 to 3",
         "the quoted words must appear in the headline word for word", "a headline moves at most",
         "a headline with a market effect needs a driver")
OTHER_NOTE = "another rule was broken"


class Refused(RuntimeError):
    """The run may not start, or cannot go on."""


class ThinkingDeepSeek(llm.DeepSeek):
    """The same request with thinking on, for one pass.

    Thinking counts towards the length of a reply, so the limits are those `chat` already uses
    with thinking, not the reader's 400 tokens and 30 seconds. No temperature is sent, as in
    `chat`: the setting is for replies without thinking."""

    def record(self, messages: list[dict]) -> dict:
        return self._send({
            "model": config.LLM_MODEL,
            "messages": messages,
            "max_tokens": config.LLM_MAX_TOKENS,
            "reasoning_effort": config.LLM_REASONING_EFFORT,
            "thinking": {"type": "enabled"},
            "response_format": {"type": "json_object"},
            "stream": False,
        }, config.LLM_TIMEOUT_SECONDS)


def committed(path: Path) -> bool:
    """Whether git holds this file exactly as it is on disk."""
    path = Path(path).resolve()
    for command in (["ls-files", "--error-unmatch"], ["diff", "--quiet", "HEAD"]):
        done = subprocess.run(["git", *command, "--", path.name], cwd=path.parent,
                              capture_output=True, check=False)
        if done.returncode:
            return False
    return True


@dataclass(frozen=True)
class Setup:
    """Where the files are and what reads them. Tests pass their own."""

    sample: Any  # evals.live.sample
    keyword: Callable[[str], dict]
    private: Path  # holds sample-<half>.jsonl, with the titles
    commit: str
    committed: Callable[[Path], bool] = committed
    public: Path = HERE
    root: Path = ROOT

    def labels(self, half: str) -> Path:
        return self.public / f"labels-{half}.jsonl"

    def labellers(self, half: str) -> Path:
        return self.public / f"labellers-{half}.jsonl"


def real_setup() -> Setup:  # pragma: no cover - the real files
    from evals.live import keyword_reader, sample

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True,
                            capture_output=True, check=False).stdout.strip()
    return Setup(sample, keyword_reader.read, sample.PRIVATE, commit)


# --- may it start? -------------------------------------------------------------------------------


def stored(public: Path, half: str) -> list[tuple[Path, dict]]:
    """The finished runs of one half, oldest first, each with its details."""
    return [(p.parent, json.loads(p.read_text())["meta"])
            for p in sorted(Path(public, "results").glob(f"reader-{half}-*/summary.json"))]


def problems(half: str, setup: Setup) -> list[str]:
    """Every reason this run may not start. Empty when it may."""
    labels, sample = setup.labels(half), setup.private / f"sample-{half}.jsonl"
    meta = setup.public / "sample.json"
    labellers = setup.labellers(half)
    missing = [p.name for p in (labels, labellers, sample, meta) if not p.exists()]
    if missing:
        return [f"{name} is missing" for name in missing]
    found = []
    found += [f"{p.name} is not committed, or was changed after its commit"
              for p in (labels, labellers, meta) if not setup.committed(p)]
    try:
        about = setup.sample.load_meta()[half]
        if setup.sample.sha(sample) != about["sample_sha"]:
            found.append(f"{sample.name} is not the file that sample.json describes")
        final = setup.sample.load_labels(half)
        scoring.frame(setup.sample.load_sample(half), about["groups"], final)
        scoring.labellers(_lines(labellers), final)
    except (KeyError, TypeError, ValueError) as error:
        # The type and story numbers only: a damaged line could hold a title.
        why = str(error) if type(error) is ValueError else type(error).__name__
        found.append(f"the sample and the labels do not fit together: {why}")
    if half == "held_out":
        found += [f"{path} is not committed, or was changed after its commit"
                  for path in CODE if not setup.committed(setup.root / path)]
        if not stored(setup.public, "development"):
            found.append("the development half must be scored first")
        found += [f"{run.name} already scored the held-out half: a second look needs new headlines"
                  for run, _ in stored(setup.public, half)]
    return found


def estimate(half: str, repeats: int, setup: Setup) -> str:
    """The requests, what they are likely to cost, and the most they can cost: nothing cached, and
    every reply as long as allowed. A token is taken as three characters, which overstates
    English text."""
    titles = [r["title"] for r in setup.sample.load_sample(half) if r["read"]]
    sent = sum(len(reader.rulebook()) + len(t) + 50 for t in titles) / 3
    price, lines, total = config.LLM_PRICES, [], 0.0
    for name, times, longest in (("thinking off", repeats, config.READ_MAX_TOKENS),
                                 ("thinking on", 1, config.LLM_MAX_TOKENS)):
        most = times * (sent * price["input_cache_miss"]
                        + len(titles) * longest * price["output"]) / 1e6
        total += most
        lines.append(f"{name}: {len(titles)} headlines x {times} = {len(titles) * times} requests, "
                     f"at most ${most:.2f}")
    lines.append(f"in all: at most ${total:.2f}, or "
                 f"${total * (1 + config.READ_RETRIES):.2f} if every record is refused once "
                 "(the second request is then a little longer)")
    likely = len(titles) * repeats * MEASURED_COST / MEASURED_STORIES
    lines.append(f"thinking off, likely: ${likely:.3f}, at the ${MEASURED_COST} measured for "
                 f"{MEASURED_STORIES} stories read once (docs/build-journal/16-real-headlines.md)")
    lines.append("thinking on, likely: no measurement exists, so only the bound above")
    return "\n".join(lines)


# --- reading -------------------------------------------------------------------------------------


def note(reason: str) -> str:
    """The fixed part of a reason, which cannot hold a word of a headline."""
    return next((n for n in NOTES if reason.startswith(n)), OTHER_NOTE) if reason else ""


def row(who: str, repeat: int, story: str, done: reader.Read, as_label: Callable) -> dict:
    """What is stored of one reading. `ms` and `cost` include a second try."""
    label = as_label(done.reading) if done.reading else {"severity": None, "drivers": []}
    out = {"id": story, "reader": who, "repeat": repeat, "severity": label["severity"],
           "drivers": label["drivers"], "refused": done.reading is None, "failed": done.failed,
           "note": note(done.reason), "tries": len(done.tries),
           "ms": round(sum(t.ms for t in done.tries), 1),
           "tokens": sum(t.tokens for t in done.tries),
           "cost": round(sum(t.cost for t in done.tries), 9)}
    scoring.check_record(out)
    return out


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def _write(path: Path, text: str) -> None:
    """Whole or not at all, so a crash cannot leave half a file."""
    new = path.with_name(path.name + ".new")
    new.write_text(text)
    os.replace(new, path)


def read_sample(folder: Path, headlines: Sequence[Mapping], repeats: int, setup: Setup,
                clients: Mapping[str, reader.Client]) -> list[dict]:
    """Every reading of a run, saved after each batch. Readings already saved are not repeated.

    If the model leaves a whole batch unanswered, the run stops and can be continued. The thinking
    pass is an extra, so there the run goes on without it."""
    saved = folder / UNFINISHED
    rows = _lines(saved) if saved.exists() else []
    done = {(r["reader"], r["repeat"], r["id"]) for r in rows}
    plan = [("model", n) for n in range(1, repeats + 1)] + [("thinking", 1)]
    for who, repeat in plan:
        left = [h for h in headlines if (who, repeat, h["id"]) not in done]
        for start in range(0, len(left), config.READ_SAVE_EVERY):
            batch = left[start:start + config.READ_SAVE_EVERY]
            reads = reader.read_all(clients[who], [h["title"] for h in batch])
            if all(r.failed for r in reads):
                if who == "thinking":
                    print(f"thinking: {NO_THINKING['unanswered']}", flush=True)
                    break
                raise Refused("no request in this batch was answered, so it was not saved. Run the "
                              "same command again to continue.")
            rows += [row(who, repeat, h["id"], r, setup.sample.as_label)
                     for h, r in zip(batch, reads, strict=True)]
            _write(saved, _jsonl(rows))
            print(f"{who} {repeat}: {start + len(batch)} of {len(left)}", flush=True)
    for h in headlines:
        found = setup.keyword(h["title"])
        rows.append({"id": h["id"], "reader": "keyword", "repeat": 1,
                     "severity": found["severity"], "drivers": [list(d) for d in found["drivers"]],
                     "refused": False, "failed": False, "note": "", "tries": 0, "ms": 0.0,
                     "tokens": 0, "cost": 0.0})
        scoring.check_record(rows[-1])
    return rows


def _jsonl(rows: Sequence[Mapping]) -> str:
    return "".join(json.dumps(r) + "\n" for r in rows)


def _meta(half: str, repeats: int, setup: Setup, started: datetime) -> dict:
    sha = setup.sample.sha
    return {
        "started": started.isoformat(timespec="seconds"), "half": half, "repeats": repeats,
        "commit": setup.commit, "model": config.LLM_MODEL, "rulebook": reader.version(),
        "uncommitted_code": [p for p in CODE if not setup.committed(setup.root / p)],
        "sample_sha": setup.sample.load_meta()[half]["sample_sha"],
        "labels_sha": sha(setup.labels(half)), "labellers_sha": sha(setup.labellers(half)),
        "code_sha": {p: sha(setup.root / p) for p in CODE},
        "seed": config.LIVE_EVAL_SEED, "resamples": config.LIVE_EVAL_BOOTSTRAPS,
        "price_date": str(config.LLM_PRICE_DATE), "numpy": np.__version__,
        "earlier_runs": [p.name for p, _ in stored(setup.public, half)],
    }


def _open(meta: dict, half: str, setup: Setup, started: datetime) -> tuple[Path, dict]:
    """The folder of a run that stopped part-way under the same conditions, or a new one."""
    results = setup.public / "results"
    for old in sorted(results.glob(f"reader-{half}-*/run.json")):
        about = json.loads(old.read_text())
        if {**about, "started": ""} == {**meta, "started": ""}:
            print(f"continuing {old.parent.name}")
            return old.parent, about
    folder = results / f"reader-{half}-{started:%Y%m%d-%H%M%S}-{setup.commit or 'nocommit'}"
    folder.mkdir(parents=True)
    shutil.copyfile(setup.labels(half), folder / "labels.jsonl")
    shutil.copyfile(setup.labellers(half), folder / "labellers.jsonl")
    _write(folder / "sample.json", json.dumps({
        "groups": setup.sample.load_meta()[half]["groups"],
        "headlines": [{k: r[k] for k in ("id", "group", "read")}
                      for r in setup.sample.load_sample(half)]}, indent=1) + "\n")
    _write(folder / "run.json", json.dumps(meta, indent=1) + "\n")  # last: marks it as usable
    return folder, meta


def run(half: str, repeats: int, setup: Setup,
        clients: Callable[[], Mapping[str, reader.Client]], started: datetime) -> Path:
    """Read, score and store. Raises Refused, before any request, if the run may not start."""
    found = problems(half, setup)
    if repeats < 1:
        found.append("at least one repeat is needed")
    if found:
        raise Refused("\n".join(found))
    folder, meta = _open(_meta(half, repeats, setup, started), half, setup, started)
    headlines = [r for r in setup.sample.load_sample(half) if r["read"]]
    rows = read_sample(folder, headlines, repeats, setup, clients())
    _write(folder / "readings.jsonl", _jsonl(rows))
    summary = {"meta": meta, "readings_sha": setup.sample.sha(folder / "readings.jsonl"),
               "results": results(folder), "use": usage(rows)}
    _write(folder / "report.md", report(summary))
    _write(folder / "summary.json", json.dumps(summary, indent=1) + "\n")  # last: it is finished
    (folder / UNFINISHED).unlink()
    (folder / "run.json").unlink()
    return folder


# --- scoring from the stored files ---------------------------------------------------------------


def results(folder: Path) -> dict:
    """Every score, from the run's own files. A first scoring and a repeat both come here."""
    sample = json.loads((folder / "sample.json").read_text())
    labels = {r["id"]: r for r in _lines(folder / "labels.jsonl")}
    return scoring.score_all(sample["headlines"], sample["groups"], labels,
                             _lines(folder / "readings.jsonl"), _lines(folder / "labellers.jsonl"))


def usage(rows: Sequence[Mapping]) -> dict:
    """What each way of reading cost and how long a headline took, a second try included."""
    out = {}
    for who in ("model", "thinking"):
        mine = [r for r in rows if r["reader"] == who]
        answered = [r["ms"] for r in mine if not r["failed"]]
        out[who] = {
            "readings": len(mine), "requests": sum(r["tries"] for r in mine),
            "refused": sum(r["refused"] and not r["failed"] for r in mine),
            "failed": sum(r["failed"] for r in mine), "tokens": sum(r["tokens"] for r in mine),
            "cost": round(sum(r["cost"] for r in mine), 6),
            "median_ms": statistics.median(answered) if answered else None,
            "slowest_ms": max(answered, default=None),
            "notes": {n: sum(r["note"] == n for r in mine)
                      for n in sorted({r["note"] for r in mine} - {""})},
        }
    return out


def rescore(folder: Path, sha: Callable[[Path], str]) -> int:
    """Score a stored run again and compare. The stored files are never rewritten."""
    folder = Path(folder)
    summary = json.loads((folder / "summary.json").read_text())
    for name, wanted in (("labels.jsonl", summary["meta"]["labels_sha"]),
                         ("labellers.jsonl", summary["meta"]["labellers_sha"]),
                         ("readings.jsonl", summary["readings_sha"])):
        if sha(folder / name) != wanted:
            print(f"{folder.name}: {name} was changed after the run")
            return 1
    if json.loads(json.dumps(results(folder))) != summary["results"]:
        print(f"{folder.name}: the scores DIFFER from the stored ones. The scoring code or its "
              "settings have changed since; the stored files are left as they are.")
        return 1
    print(f"{folder.name}: scored again, identical")
    return 0


# --- the report ----------------------------------------------------------------------------------

ROWS = (  # metric, name shown, what the counts are
    ("important_listed", "Important headlines listed", "important"),
    ("important_as_important", "Important headlines rated important", "important"),
    ("precision", "Precision", "listed by the reader"),
    ("recall", "Recall", "labelled as listed"),
    ("f1", "F1", "listed by either"),
    ("market_and_direction", "Same market and direction", "listed by both"),
    ("severity_exact", "Same severity", "listed by either"),
    ("severity_within_one", "Severity within one", "listed by either"),
)


def _pct(x: float | None) -> str:
    """A whole percentage. Only an exact 0 or 1 is shown as 0% or 100%."""
    if x is None:
        return "n/a"
    if 0 < x < 0.005:
        return "under 1%"
    if 0.995 <= x < 1:
        return "over 99%"
    return f"{x:.0%}"


def _shown(rate: Mapping) -> str:
    """"82% (60% to 95%)"."""
    if rate["value"] is None:
        return "n/a"
    return f"{_pct(rate['value'])} ({_pct(rate['low'])} to {_pct(rate['high'])})"


def _counts(rate: Mapping) -> str:
    """"9 of 11", or "9, 9, 10 of 11" over three repeats."""
    if len(set(rate["n"])) == 1:
        return f"{', '.join(map(str, rate['k']))} of {rate['n'][0]}"
    return ", ".join(f"{k} of {n}" for k, n in zip(rate["k"], rate["n"], strict=True))


def _verdict(against: Mapping) -> str:
    if against["difference"] is None:
        return "The model cannot be compared with the keyword baseline: neither F1 can be measured."
    gap = (f"{against['difference'] * 100:+.1f} points, 95% range "
           f"{against['low'] * 100:+.1f} to {against['high'] * 100:+.1f}")
    if not against["earns_its_cost"]:
        return (f"**It did not beat the keyword baseline on F1 ({gap}), so it does not earn its "
                "cost.**")
    chance = (" The range includes zero, so the difference may be chance."
              if against["range_includes_zero"] else "")
    return f"It beat the keyword baseline on F1 ({gap}).{chance}"


def _thinking(gap: Mapping | None, missing: str | None) -> str:
    if missing:
        return f"The thinking pass has no result: {NO_THINKING[missing]}."
    if gap["difference"] is None:
        return "Thinking on and off cannot be compared: neither F1 can be measured."
    chance = ("The range includes zero, so no difference is shown."
              if gap["range_includes_zero"] else "The range does not include zero.")
    return (f"Thinking on changed F1 by {gap['difference'] * 100:+.1f} points (95% range "
            f"{gap['low'] * 100:+.1f} to {gap['high'] * 100:+.1f}). {chance}")


def _filter_lines(found: Mapping) -> list[str]:
    lines = ["## What the free filter dropped", "",
             "| Group dropped | Stories | Labelled | Listable found | Listable lost (estimate) | "
             "Important found | Important lost (estimate) |",
             "| --- | --- | --- | --- | --- | --- | --- |"]

    def lost(x: Mapping) -> str:
        if not x["found"]:
            return f"0 (at most {x['high']:,.0f})"
        return f"{x['lost']:,.0f} ({x['low']:,.0f} to {x['high']:,.0f})"

    for name, g in found["dropped_groups"].items():
        lines.append(f"| {name} | {g['population']:,} | {g['drawn']} | {g['listable']['found']} | "
                     f"{lost(g['listable'])} | {g['important']['found']} | "
                     f"{lost(g['important'])} |")
    lines.append("")
    for kind in ("listable", "important"):
        x = found[kind]
        if x["recall"] is None:
            lines.append(f"- No {kind} headline was labelled, so the filter's recall on them "
                         f"cannot be measured. At most {x['lost_high']:,.0f} were lost.")
        else:
            lines.append(
                f"- The filter kept {_pct(x['recall'])} of {kind} headlines (95% range "
                f"{_pct(x['recall_low'])} to {_pct(x['recall_high'])}): about {x['kept']:,.0f} "
                f"kept and {x['lost']:,.0f} lost, at most {x['lost_high']:,.0f} lost. Behind it: "
                f"{x['found_kept']} labelled among those kept, {x['found_lost']} among those "
                "dropped.")
    return [*lines, ""]


def _label_lines(found: Mapping) -> list[str]:
    lines = ["## How far the labellers agreed", ""]
    same = found["settled_though_same"]
    settled = (f"The third agent settled {found['settled']} headlines."
               + (f" On {same} of them the two had agreed: those were given a second look, for the "
                  "reason in [labelling.md](../../labelling.md)." if same else ""))
    kappa = "n/a" if found["kappa"] is None else f"{found['kappa']:.2f}"
    return [*lines, "Before the third agent settled the differences, the two agreed on:", "",
            *(f"- {name}: {_pct(found[key]['value'])} ({_counts_one(found[key])})"
              for key, name in (("severity", "severity"), ("listed", "listed or not"),
                                ("drivers", "market and direction, where both listed it"))),
            f"- listed or not, beyond chance (Cohen's kappa; 1 is perfect, 0 is chance): {kappa}",
            "", settled, "", "A reader cannot be expected to agree with the labels more than the "
            "labellers agreed with each other.", ""]


def _counts_one(share: Mapping) -> str:
    return f"{share['k']} of {share['n']}"


def _repeat_lines(found: Mapping | None, model: Mapping) -> list[str]:
    lines = ["## Repeats", ""]
    if found is None:
        return [*lines, "The headlines were read once, so agreement was not measured.", ""]
    spread = [(name, [v for v in model["metrics"][key]["each"] if v is not None])
              for key, name, _ in ROWS]
    return [*lines, "The same severity, markets and directions in every repeat:", "",
            f"- all headlines read: {_shown(found['all'])}, {_counts(found['all'])}. Most are "
            "severity 0 each time, which flatters this figure.",
            f"- headlines listed at least once: {_shown(found['listed_at_least_once'])}, "
            f"{_counts(found['listed_at_least_once'])}", "",
            "Lowest and highest repeat: "
            + "; ".join(f"{name.lower() if name != 'F1' else name} {_pct(min(v))} to "
                        f"{_pct(max(v))}" for name, v in spread if v) + ".", ""]


def _use_lines(use: Mapping, readers: Mapping, price_date: str) -> list[str]:
    def seconds(ms: float | None) -> str:
        return "n/a" if ms is None else f"{ms / 1000:.1f}s"

    lines = ["## Cost, time and refusals", "",
             "| | Headlines read | Requests | Refused | Failed | Cost | Per 1,000 | "
             "Median time | Slowest |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for who, name in (("model", "Thinking off"), ("thinking", "Thinking on")):
        u = use[who]
        if not u["readings"]:
            lines.append(f"| {name} | not run |" + " - |" * 7)
            continue
        lines.append(f"| {name} | {u['readings']} | {u['requests']} | {u['refused']} | "
                     f"{u['failed']} | ${u['cost']:.3f} | "
                     f"${1000 * u['cost'] / u['readings']:.2f} | {seconds(u['median_ms'])} | "
                     f"{seconds(u['slowest_ms'])} |")
    notes = [f"{who}: {n} ({count})" for who in ("model", "thinking")
             for n, count in use[who]["notes"].items()]
    wrong = "; ".join(f"{who} {', '.join(map(str, readers[who]['wrong_direction']))}"
                      for who in READERS if who in readers)
    return [*lines, "",
            f"Time is per headline, a second try included, with {config.READ_WORKERS} requests at "
            f"once. Prices are the peak prices of {price_date}. A refused or failed reading counts "
            "as not listed.",
            *([f"Reasons: {'; '.join(notes)}."] if notes else []),
            f"Right market, opposite direction: {wrong}.", ""]


def report(summary: Mapping) -> str:
    """Short and plain: the first metric, the baseline, then the tables."""
    meta, r, use = summary["meta"], summary["results"], summary["use"]
    readers, labelled = r["readers"], r["labelled"]
    first = readers["model"]["metrics"]["important_listed"]
    if first["value"] is None:
        opening = ("No headline in this half was labelled important (severity 2 or 3), so the "
                   "first metric cannot be measured.")
    else:
        opening = (f"The model listed **{_pct(first['value'])}** of important headlines (severity "
                   f"2 or 3), 95% range {_pct(first['low'])} to {_pct(first['high'])}. Behind it: "
                   f"{_counts(first)}{' over the repeats' if meta['repeats'] > 1 else ''}. As "
                   "some stand for many more stories than others, they tell us as much as about "
                   f"{first['effective']:.0f} equally weighted headlines.")
    half = meta["half"].replace("_", "-")
    lines = [f"# Headline reader: {half} half, {meta['started'][:10]}", "", opening,
             _verdict(r["against_keyword"]),
             _thinking(r["thinking_less_model"], r["thinking_missing"]), ""]
    if meta["earlier_runs"]:
        lines += [f"This half was scored before ({', '.join(meta['earlier_runs'])}).", ""]
    if meta["uncommitted_code"]:
        lines += [f"Uncommitted changes in: {', '.join(meta['uncommitted_code'])}.", ""]
    lines += ["| Metric | Model | Keyword baseline | Thinking on | Behind it |",
              "| --- | --- | --- | --- | --- |"]
    for key, name, of in ROWS:
        found = {who: readers[who]["metrics"][key] for who in READERS if who in readers}
        cells = [_shown(found[who]) if who in found else "not run" for who in READERS]
        behind = "; ".join(f"{who} {_counts(rate)}" for who, rate in found.items())
        lines.append(f"| {name} | {' | '.join(cells)} | {behind} {of} |")
    lines += ["",
              f"{labelled['read']} headlines were read, standing for "
              f"{labelled['stories_read']:,.0f} stories. {labelled['listable']} were labelled "
              f"severity 1 or more, and {labelled['important']} of those 2 or 3. Percentages are "
              "weighted back to all stories read, so they differ from the counts beside them. "
              f"The model's figures are the average of {meta['repeats']} "
              f"repeat{'s' if meta['repeats'] > 1 else ''}. Each percentage except F1 has the "
              "wider of two ranges: one from redrawing the headlines at random, one from a "
              "standard formula for small counts.", ""]
    lines += _filter_lines(r["filter"]) + _repeat_lines(r["repeats"], readers["model"])
    lines += _label_lines(r["label_agreement"])
    lines += _use_lines(use, readers, meta["price_date"])
    lines += [
        "## Limits", "",
        "- The headlines are AI-labelled under published rules. The labels are not proof of what "
        "is correct.",
        "- Important headlines are rare, so a few of them decide the first metric. Read the range, "
        "not only the percentage.",
        "- F1 and the F1 differences are not proportions of headlines, so their ranges come from "
        "the redraws alone. With few headlines, those are probably too narrow.",
        "- A range covers the draw of headlines within these files. It does not cover other weeks, "
        "or mistakes in the labels.",
        "- A group with no labelled example adds nothing to a range, except in the filter's table, "
        "where its worst case is included.",
        "- All companies we have not modelled count as one market, \"other\". Naming the wrong one "
        "can therefore count as a match, which slightly flatters \"same market and direction\".",
        "- Titles stay private, so others can repeat the scoring but not the reading.", "",
        f"Rules: [P12](../../../../PRINCIPLES.md#p12-measure-the-ai-publish-the-result). Model "
        f"`{meta['model']}`, rulebook `{meta['rulebook']}`, commit `{meta['commit']}`, labels "
        f"`{meta['labels_sha']}`, sample `{meta['sample_sha']}`."]
    return "\n".join(lines) + "\n"


# --- command line --------------------------------------------------------------------------------


def dry_run(half: str, repeats: int, setup: Setup) -> int:
    """Print the estimate and anything that would stop the run. Sends nothing."""
    if (setup.private / f"sample-{half}.jsonl").exists():
        print(estimate(half, repeats, setup))
    found = problems(half, setup)
    print("It would not start:\n  " + "\n  ".join(found) if found else "It can start.")
    return 2 if found else 0


def _clients() -> dict[str, reader.Client]:  # pragma: no cover - needs the key
    from plab import data

    key = data.read_key(config.LLM_KEY_NAME, ROOT / ".env")
    return {"model": llm.DeepSeek(key), "thinking": ThinkingDeepSeek(key)}


def main(argv: list[str] | None = None, setup: Setup | None = None,
         clients: Callable[[], Mapping[str, reader.Client]] = _clients) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--half", choices=tuple(config.LIVE_EVAL_DAYS))
    what.add_argument("--rescore", metavar="FOLDER", type=Path)
    parser.add_argument("--repeats", type=int, default=config.EVAL_REPEATS)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    setup = setup or real_setup()
    if args.rescore:
        return rescore(args.rescore, setup.sample.sha)
    if args.dry_run:
        return dry_run(args.half, args.repeats, setup)
    try:
        folder = run(args.half, args.repeats, setup, clients, datetime.now())
    except Refused as why:
        print(f"Stopped: {why}")
        return 2
    print((folder / "report.md").read_text())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
