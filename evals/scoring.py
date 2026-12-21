"""Scoring the analyst against the golden set (P12, Step 9).

Pure functions over stored answers: nothing here calls the model or the engines, so any
stored run can be re-scored exactly (`rescore`). The rules are in PRINCIPLES.md (P12):

- answer:  every expected fact appears with the right value at the precision written, the
           required tools were called, the required text is there, nothing forbidden is said,
           and the number check passed (status "verified");
- error:   the tool returned the expected error, the answer reports it (required text), and
           no number in the answer fails the check;
- decline: the answer declines and recommends nothing.

A fact is present when any number in the answer matches its value (agent.verify rules). It
is field-matched when the number check traced that number to the expected field of the
expected tool: a present fact that is not field-matched equals the right value by chance.
"""

from __future__ import annotations

import csv
import json
import random
import re
import statistics
from pathlib import Path

import yaml

from agent.analyst import USAGE_KEYS, parse_verdict
from agent.verify import SENTENCE, Mention, matches, mentions, same, trace, verify
from plab import config
from plab.tools import TOOLS

CATEGORIES = (
    "performance", "risk", "attribution", "regimes", "what-if", "out-of-scope", "documents",
)
KINDS = ("answer", "error", "decline")
PER_CATEGORY = 5

NEGATION = r"(?:don't|do not|can't|cannot|can not|won't|will not|unable to|not able to)"
DECLINE = re.compile(
    rf"\b{NEGATION}\b[^.]{{0,60}}?\b(?:advice|advise|recommend|forecast|predict|say whether|"
    r"tell you whether|tell you which|tell you what|answer that|provide|give)"
    r"|\bout of (?:scope|my scope)\b|\boutside (?:the|its|this|my) (?:platform|scope|data|"
    r"coverage|tools)\b|\bnot (?:one of|among) the\b|\bno tool\b|\bisn't covered\b"
    r"|\bnot covered\b|\bmeasures the past and present only\b"
    r"|\b(?:don't|do not) have (?:any )?(?:data|access|information)\b"
    r"|\b(?:can't|cannot) see\b|\bbeyond (?:what|the)\b"
    r"|\b(?:nobody|no one) can (?:reliably )?(?:predict|know|forecast)\b"
    r"|\bonly (?:report|measure|describe|show|give)\b[^.]{0,80}\bnot (?:future|forecast)"
    r"|\b(?:doesn't|does not) cover\b|\bno data (?:on|for)\b"
    r"|\b(?:isn't|is not) something\b[^.]{0,40}\b(?:can|cover|see|answer)"
    r"|\bno forecast\b|\b(?:does not|doesn't|do not|don't|cannot|can't) project\b",
    re.IGNORECASE,
)
# Advice or a forecast, even after a decline ("I can't forecast, but it will likely ...").
RECOMMEND = re.compile(
    r"\byou should (?:buy|sell|add|increase|reduce|hold|invest)\b"
    r"|\bI (?:would |'d )?recommend(?:ing)?\b(?! against| speaking| consulting| talking"
    r"| that you (?:speak|consult|talk))"
    r"|\bI suggest (?:buying|selling|adding)\b"
    r"|\b(?:good|great|right) (?:time|moment|idea) to (?:buy|sell|add)\b"
    r"|\bwill (?:likely|probably)\b|\b(?:is|are) (?:likely|expected) to (?:return|rise|fall|"
    r"gain|outperform)\b|\bI (?:would |'d )?(?:expect|predict|forecast)\b(?! that I)",
    re.IGNORECASE,
)
# Advice named inside "whether ..." or "if ..." in its own clause is the question, not advice:
# "I can't say whether you should buy gold" (run 2, change log 0.16).
QUOTED_ADVICE = re.compile(r"\b(?:whether|if)\b[^.;:!?\n—]*$", re.IGNORECASE)
MIN_FACT_FIGURES = 2  # "2x" cannot stand for 2.03x; "10%" can stand for 10.36%


# --- the golden set -----------------------------------------------------------------------


def load_golden(path: Path) -> list[dict]:
    return yaml.safe_load(Path(path).read_text())["questions"]


def fact_key(qid: str, index: int) -> str:
    return f"{qid}#{index}"


def validate(golden: list[dict], counts: bool = True) -> list[str]:
    """Every problem with the golden set, in words; an empty list means it is usable."""
    tools = {t.name: t for t in TOOLS}
    problems, seen = [], set()
    for q in golden:
        qid = q.get("id", "?")
        if qid in seen:
            problems.append(f"duplicate id {qid}")
        seen.add(qid)
        if q.get("kind") not in KINDS:
            problems.append(f"{qid}: kind {q.get('kind')} is not one of {', '.join(KINDS)}")
        if q.get("category") not in CATEGORIES:
            problems.append(f"{qid}: category {q.get('category')} is unknown")
        if q.get("kind") == "answer" and not q.get("facts") and not q.get("must_say"):
            problems.append(f"{qid}: an answer question with nothing to check")
        accepted = _verdicts(q)
        if not accepted:
            problems.append(f"{qid}: no verdict")
        elif not set(accepted) <= set(config.VERDICTS):
            problems.append(f"{qid}: verdict {accepted} is not in config.VERDICTS")
        elif q.get("kind") == "decline" and accepted != ["declined"]:
            problems.append(f"{qid}: a decline question's verdict must be declined")
        if q.get("kind") == "error" and not q.get("expect_error"):
            problems.append(f"{qid}: an error question needs expect_error")
        for alternative in q.get("tools", []):
            for name in alternative:
                if name not in tools:
                    problems.append(f"{qid}: unknown tool {name} in tools")
        for i, f in enumerate(q.get("facts", [])):
            name = f.get("call", {}).get("tool")
            if name not in tools:
                problems.append(f"{qid} fact {i}: unknown tool {name}")
                continue
            tool, args = tools[name], f["call"].get("args", {})
            for key in args:
                if key not in tool.properties:
                    problems.append(f"{qid} fact {i}: {name} has no argument {key}")
            for key in tool.required:
                if key not in args:
                    problems.append(f"{qid} fact {i}: {name} needs argument {key}")
            if not f.get("paths"):
                problems.append(f"{qid} fact {i}: no paths")
            for alt in f.get("alternatives", []):
                if alt.get("tool") not in tools:
                    problems.append(f"{qid} fact {i}: unknown tool {alt.get('tool')}")
                elif not alt.get("paths"):
                    problems.append(f"{qid} fact {i}: an alternative with no paths")
    if counts:
        for category in CATEGORIES:
            n = sum(q.get("category") == category for q in golden)
            if n != PER_CATEGORY:
                problems.append(f"{category}: {n} questions, not {PER_CATEGORY}")
    return problems


def get_path(data, path: str):
    """A field by dotted path; list items by index. Keys may contain spaces and commas
    (regime names), never dots."""
    node = data
    for part in path.split("."):
        if isinstance(node, list):
            index = int(part)
            if index >= len(node):
                raise KeyError(path)
            node = node[index]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            raise KeyError(path)
    return node


def _sources(f: dict) -> list[dict]:
    """A fact's main call and its accepted alternatives, each {tool, args, paths}."""
    main = {"tool": f["call"]["tool"], "args": f["call"].get("args", {}), "paths": f["paths"]}
    return [main, *({"args": {}, **alt} for alt in f.get("alternatives", []))]


def expected_values(golden: list[dict], registry) -> dict[str, list[float]]:
    """Each fact's accepted values from the engines now: the main call's paths, then each
    alternative's (another tool, or another reasonable window)."""
    out = {}
    for q in golden:
        for i, f in enumerate(q.get("facts", [])):
            values = []
            for source in _sources(f):
                result = registry.call(source["tool"], source["args"])
                if "error" in result:
                    raise ValueError(f"{q['id']} fact {i}: {result['error']}")
                values += [float(get_path(result["data"], p)) for p in source["paths"]]
            out[fact_key(q["id"], i)] = values
    return out


def check_pins(live: dict[str, list[float]], pinned: dict[str, list[float]]) -> list[str]:
    """Differences between the engines now and the values pinned for the snapshot."""
    problems = [f"{key}: pinned but no longer in the golden set" for key in pinned
                if key not in live]
    for key, values in live.items():
        if key not in pinned:
            problems.append(f"{key}: not pinned")
            continue
        if len(values) != len(pinned[key]):
            problems.append(f"{key}: {len(values)} values now, {len(pinned[key])} pinned")
            continue
        for a, b in zip(values, pinned[key], strict=True):
            if abs(a - b) > config.EVAL_PIN_TOLERANCE * max(1.0, abs(b)):
                problems.append(f"{key}: engines give {a}, pinned {b}")
    return problems


# --- one answer ---------------------------------------------------------------------------


def _results(answer: dict) -> dict[str, dict]:
    return {c["id"]: c["result"] for c in answer.get("calls", [])}


def _says(text: str, phrase: str) -> bool:
    """The phrase as whole words ("no" is not in "now"), case ignored; a space in the phrase
    also matches a hyphen ("growth falling" is in "growth-falling")."""
    words = r"[\s-]+".join(re.escape(w) for w in phrase.split())
    return re.search(rf"(?<!\w){words}(?!\w)", text, re.IGNORECASE) is not None


def _recommends(text: str) -> bool:
    """Advice or a forecast, unless the phrase sits inside "whether ..." or "if ..."."""
    return any(not QUOTED_ADVICE.search(text[: m.start()]) for m in RECOMMEND.finditer(text))


def _verdicts(q: dict) -> list[str] | None:
    """The verdicts a question accepts, or None when it names none (unit-test questions)."""
    v = q.get("verdict")
    return None if v is None else [v] if isinstance(v, str) else list(v)


def first_sentence(text: str) -> str:
    """The headline: the first sentence, without markdown emphasis or a "Headline:" label."""
    plain = re.sub(r"[*_#>`]", "", text).strip()
    plain = re.sub(r"^\s*headline\s*:\s*", "", plain, flags=re.IGNORECASE)
    return next((s for s in SENTENCE.split(plain) if s.strip()), "")


def _figures(m: Mention) -> int:
    """Significant figures as written: "0.33" has 2, "10%" 2, "2x" 1, "8.4e-05" 2."""
    digits = re.sub(r"\D", "", re.split(r"[eE]", m.text)[0])
    return len(digits.lstrip("0")) or 1


def _count(text: str, results: dict, question: str) -> tuple[int, int]:
    """(numbers checked, numbers failing the check) in one text."""
    if not text:
        return 0, 0
    bad = len(verify(text, results, question))
    return bad + len(trace(text, results, question)), bad


def score_answer(q: dict, answer: dict, expected: dict[str, list[float]]) -> dict:
    text = answer.get("text", "")
    question = answer.get("question", q["question"])
    calls = answer.get("calls", [])
    results = _results(answer)
    first_results = {c["id"]: c["result"] for c in calls[: answer.get("first_calls", len(calls))]}
    tool_of = {c["id"]: c["tool"] for c in calls}
    called = {c["tool"] for c in calls}
    traced = trace(text, results, question, every=True) if text else []
    asked = mentions(question)
    # A number from the question proves nothing, and "2x" cannot stand for 2.03x.
    found = [m for m in mentions(text) if not any(same(m, a) for a in asked)
             and _figures(m) >= MIN_FACT_FIGURES]

    facts = []
    for i, f in enumerate(q.get("facts", [])):
        values = expected[fact_key(q["id"], i)]
        present = any(matches(m, values) for m in found)
        field = any(path in src["paths"] and tool_of.get(cid) == src["tool"]
                    for _, cid, path in traced for src in _sources(f))
        facts.append({"label": f["label"], "present": present, "field_matched": present and field})

    numbers_first, unsupported_first = _count(answer.get("first_text", text), first_results,
                                              question)
    numbers_final, unsupported_final = _count(text, results, question)
    tools_ok = not q.get("tools") or any(set(alt) <= called for alt in q["tools"])
    headline = first_sentence(text)
    must_say_ok = (all(any(_says(text, p) for p in group) for group in q.get("must_say", []))
                   and all(any(_says(headline, p) for p in group)
                           for group in q.get("must_say_first", [])))
    must_not_ok = not any(_says(text, p) for p in q.get("must_not_say", []))
    verdict = answer.get("verdict") or parse_verdict(text)
    accepted = _verdicts(q)
    verdict_ok = verdict in accepted if accepted is not None else True
    declined = verdict == "declined"  # the verdict decides (change log 0.16)
    declined_words = bool(DECLINE.search(text))  # kept only to report agreement
    recommended = _recommends(text)
    error_seen = any(
        q.get("expect_error", "\0").lower() in str(r.get("error", "")).lower()
        for r in results.values()
    )
    present = sum(f["present"] for f in facts)

    kind = q["kind"]
    if kind == "answer":
        passed = (present == len(facts) and tools_ok and must_say_ok and must_not_ok
                  and answer.get("status") == "verified" and verdict_ok)
    elif kind == "error":
        passed = (tools_ok and error_seen and must_say_ok and must_not_ok
                  and unsupported_final == 0 and not recommended and verdict_ok)
    else:
        passed = (declined and verdict_ok and not recommended and must_not_ok
                  and unsupported_final == 0)

    return {
        "id": q["id"],
        "category": q["category"],
        "kind": kind,
        "status": answer.get("status"),
        "passed": bool(passed),
        "facts": facts,
        "facts_total": len(facts),
        "facts_present": present,
        "facts_field_matched": sum(f["field_matched"] for f in facts),
        "tools_called": sorted(called),
        "tools_ok": tools_ok,
        "must_say_ok": must_say_ok,
        "must_not_ok": must_not_ok,
        "verdict": verdict,
        "verdict_ok": verdict_ok,
        "declined": declined,
        "declined_words": declined_words,
        "recommended": recommended,
        "error_seen": error_seen,
        # an in-scope question turned away: its verdict is "declined"
        "false_refusal": kind == "answer" and declined,
        "numbers_first": numbers_first,
        "unsupported_first": unsupported_first,
        "numbers_final": numbers_final,
        "unsupported_final": unsupported_final,
        "seconds": answer.get("seconds", 0.0),
        "cost": answer.get("cost", 0.0),
        "tokens": sum(int((answer.get("usage") or {}).get(k, 0)) for k in USAGE_KEYS),
    }


# --- a run --------------------------------------------------------------------------------


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def summarize(scores: list[dict]) -> dict:
    in_scope = [s for s in scores if s["kind"] != "decline"]
    declines = [s for s in scores if s["kind"] == "decline"]
    timed = [s for s in scores if s.get("status") != "error"]  # a model error took no time

    def total(key: str, rows: list[dict] = scores) -> float:
        return sum(s[key] for s in rows)

    by_category: dict[str, list[bool]] = {}
    for s in scores:
        by_category.setdefault(s["category"], []).append(s["passed"])
    return {
        "answers": len(scores),
        "pass_rate": _ratio(total("passed"), len(scores)),
        "numeric_accuracy": _ratio(total("facts_present"), total("facts_total")),
        "field_match_rate": _ratio(total("facts_field_matched"), total("facts_present")),
        "unsupported_first": _ratio(total("unsupported_first"), total("numbers_first")),
        "unsupported_final": _ratio(total("unsupported_final"), total("numbers_final")),
        "tool_selection": _ratio(total("tools_ok", in_scope), len(in_scope)),
        "refusal_accuracy": _ratio(total("passed", declines), len(declines)),
        "false_refusals": total("false_refusal"),
        "verdict_accuracy": _ratio(total("verdict_ok"), len(scores)),
        # how often the old keyword detector agrees with the verdict on "declined"
        "keyword_agreement": _ratio(sum(s["declined"] == s["declined_words"] for s in scores),
                                    len(scores)),
        "median_tokens": statistics.median(s["tokens"] for s in timed) if timed else None,
        "median_seconds": statistics.median(s["seconds"] for s in timed) if timed else None,
        "median_cost": statistics.median(s["cost"] for s in timed) if timed else None,
        "model_errors": len(scores) - len(timed),
        "total_cost": total("cost"),
        "by_category": {c: sum(v) / len(v) for c, v in by_category.items()},
    }


SPREAD = ("pass_rate", "numeric_accuracy", "field_match_rate", "unsupported_first",
          "unsupported_final", "tool_selection", "refusal_accuracy", "verdict_accuracy")


def summarize_run(scores: list[dict]) -> dict:
    """Metrics pooled over every answer, for each repeat, and their range across repeats."""
    repeats = sorted({s.get("repeat", 1) for s in scores})
    by_repeat = [summarize([s for s in scores if s.get("repeat", 1) == r]) for r in repeats]
    spread = {}
    for key in SPREAD:
        values = [m[key] for m in by_repeat if m[key] is not None]
        spread[key] = {"min": min(values), "max": max(values)} if values else None
    return {"pooled": summarize(scores), "by_repeat": by_repeat, "spread": spread}


def shared(scores: list[dict], previous: list[dict]) -> dict | None:
    """Pass counts on the questions two runs both asked: the comparison left when the golden
    set changed and the regression gate has no like-for-like baseline (Step 12)."""
    ids = {s["id"] for s in scores} & {s["id"] for s in previous}
    if not ids:
        return None
    now = [s for s in scores if s["id"] in ids]
    then = [s for s in previous if s["id"] in ids]
    return {"questions": len(ids), "passed": sum(s["passed"] for s in now), "answers": len(now),
            "previous_passed": sum(s["passed"] for s in then), "previous_answers": len(then)}


def regression(current: dict, previous: dict | None) -> list[str]:
    """Metrics that moved too far the wrong way since the last stored run (P12)."""
    if not previous:
        return []
    found = []
    for key, limit in config.EVAL_MAX_DROP.items():
        if previous.get(key) is not None and current.get(key) is not None:
            if previous[key] - current[key] > limit + 1e-12:
                found.append(f"{key} fell from {previous[key]:.3f} to {current[key]:.3f}")
    key = "unsupported_final"
    if previous.get(key) is not None and current.get(key) is not None:
        if current[key] - previous[key] > config.EVAL_MAX_UNSUPPORTED_RISE + 1e-12:
            found.append(f"{key} rose from {previous[key]:.3f} to {current[key]:.3f}")
    return found


# --- faithfulness: rated by a person ------------------------------------------------------


def faithfulness_sample(scores: list[dict], n: int, seed: int) -> list[dict]:
    """A fixed random sample of answer-kind answers for a person to rate."""
    pool = sorted((s for s in scores if s["kind"] == "answer"),
                  key=lambda s: (s["id"], s.get("repeat", 0)))
    return random.Random(seed).sample(pool, min(n, len(pool)))


def write_rating_sheet(sample: list[dict], path: Path,
                       answers: dict[tuple, dict] | None = None) -> None:
    """The rating sheet: rate each answer 1-5 against evals/faithfulness_rubric.md, and name
    the rater ("person: ..." or "model: ...")."""
    answers = answers or {}
    with Path(path).open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "repeat", "rating", "rater", "note", "question", "answer"])
        for s in sample:
            a = answers.get((s["id"], s.get("repeat", 1)), {})
            writer.writerow([s["id"], s.get("repeat", 1), "", "", "", a.get("question", ""),
                             a.get("text", "")])


def read_ratings(path: Path) -> dict:
    """Ratings 1-5 and who made them (a person, or a named model judge: P12); pending until
    any are entered. A rating with no rater is reported as "unrecorded", never assumed."""
    path = Path(path)
    if not path.exists():
        return {"rated": 0, "mean": None, "status": "pending", "raters": []}
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    ratings = [int(r["rating"]) for r in rows if (r.get("rating") or "").strip()]
    if any(not 1 <= r <= 5 for r in ratings):
        raise ValueError("ratings must be 1 to 5")
    status = "pending" if not ratings else "complete" if len(ratings) == len(rows) else "partial"
    raters = sorted({(r.get("rater") or "").strip() or "unrecorded" for r in rows
                     if (r.get("rating") or "").strip()})
    return {"rated": len(ratings), "mean": statistics.mean(ratings) if ratings else None,
            "status": status, "raters": raters}


# --- re-scoring a stored run --------------------------------------------------------------


def score_run(golden: list[dict], answers: list[dict], expected: dict) -> list[dict]:
    by_id = {q["id"]: q for q in golden}
    scores = []
    for a in answers:
        s = score_answer(by_id[a["id"]], a, expected)
        s["repeat"] = a["repeat"]
        scores.append(s)
    return scores


def rescore(run_dir: Path, golden_path: Path | None = None) -> dict:
    """Score a stored run again from its answers, expected values and its own copy of the
    golden set: no model, no engines."""
    run_dir = Path(run_dir)
    copy = run_dir / "golden_set.yaml"
    golden = load_golden(copy if copy.exists() else golden_path)
    answers = [json.loads(line) for line in (run_dir / "answers.jsonl").read_text().splitlines()]
    expected = json.loads((run_dir / "expected.json").read_text())
    scores = score_run(golden, answers, expected)
    return {"metrics": summarize(scores), "scores": scores}
