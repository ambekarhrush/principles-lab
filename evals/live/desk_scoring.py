"""Scoring the agent that answers about the live portfolio (P12, Step D6).

Pure functions over stored answers: nothing here calls a model or opens a file. The kinds of
question and their pass rules are those of P12, which `evals.scoring` also follows; what differs
is that every expected change must have the right sign, and that numbers are read by the live
agent's own check (`agent.cite`).

A fact is present when a number in the answer equals its value at the precision written, with the
right sign. The number needs two significant figures and must not just repeat the question. A small
whole count ("9 headlines", "from 8th") has one figure, so it counts only if the check traced it
to the expected field of the thing it describes.
"""

from __future__ import annotations

import json
import random
import re
import statistics
from collections.abc import Iterable
from pathlib import Path

import yaml

from agent import cite, verify
from agent.verify import Mention
from evals import scoring
from evals.scoring import KINDS, MIN_FACT_FIGURES, fact_key
from plab import config, desk_tools

CATEGORIES = ("holdings", "valuation", "exposure", "news ranking", "shocks", "last change",
              "methods", "out of bounds")
JUDGE_VERDICTS = ("sound", "contradicted", "unsupported")

# The only fields whose values may be pinned and published: what the portfolio holds, and what a
# move does to it. Prices, units, market levels, returns and sizes of moves are not among them.
PUBLISHED_FIELDS = frozenset({
    "value", "weight", "day_change", "exposure", "exposure_share", "net_change", "net_share",
    "gains", "losses", "change", "change_share", "value_before", "value_after", "value_change",
    "weight_before", "weight_after", "weight_change", "net_before", "net_after", "net_difference",
    "rank", "rank_before", "rank_after", "places_moved", "holdings", "holdings_affected",
    "on_screen", "on_screen_gain", "on_screen_loss", "ranked", "read",
})
PRIVATE_PARTS = frozenset({"inputs", "steps", "moves"})  # nothing under these is published
WITHHELD = ("[Withheld: this answer states a market price or level, which we may not republish. "
            "It was scored in full.]")

STEP = re.compile(r"([^.\[\]]+)|\[([^=\]]+)=([^\]]*)\]")


# --- the golden set -----------------------------------------------------------------------


def load_golden(path: Path) -> dict:
    """The whole file: `setup`, `headlines` and `questions`."""
    return yaml.safe_load(Path(path).read_text())


def split_path(path: str) -> list[str | tuple[str, str]]:
    """"holdings[name=Gold].weight" as "holdings", ("name", "Gold"), "weight"."""
    steps, at = [], 0
    for m in STEP.finditer(path):
        if path[at:m.start()] not in ("", "."):
            raise KeyError(path)
        steps.append(m[1] if m[1] else (m[2], m[3]))
        at = m.end()
    if not steps or at != len(path):
        raise KeyError(path)
    return steps


def find(data, path: str) -> cite._Field:
    """The value at a path, with its own name and the name of the thing it describes.

    `[field=text]` picks the one item of a list whose field is that text; none, or more than one,
    is an error, so a path can never quietly mean something else."""
    node, name = data, ""
    for step in split_path(path):
        if isinstance(step, tuple):
            found = [x for x in node if isinstance(x, dict) and str(x.get(step[0])) == step[1]] \
                if isinstance(node, list) else []
            if len(found) != 1:
                raise KeyError(f"{path}: {len(found)} items match {step[0]}={step[1]}")
            node = found[0]
        elif isinstance(node, list) and step.isdigit() and int(step) < len(node):
            node = node[int(step)]
        elif isinstance(node, dict) and step in node:
            named = node.get("name") or node.get("headline")
            name = named if isinstance(named, str) else name
            node = node[step]
        else:
            raise KeyError(path)
    if isinstance(node, bool) or not isinstance(node, int | float):
        raise KeyError(f"{path} is not a number")
    return cite._Field("", str(split_path(path)[-1]), name, "", float(node))


def publishable(path: str) -> bool:
    """Whether the value at this path is about the portfolio, so that it may be pinned."""
    steps = split_path(path)
    return steps[-1] in PUBLISHED_FIELDS and not PRIVATE_PARTS & {
        s for s in steps if isinstance(s, str)}


def sources(fact: dict) -> list[dict]:
    """A fact's main call and its accepted alternatives, each {tool, args, paths}."""
    return [{"args": {}, **s} for s in (fact["call"] | {"paths": fact["paths"]},
                                        *fact.get("alternatives", []))]


def validate(golden: dict, counts: bool = True) -> list[str]:
    """Every problem with the golden set, in words; an empty list means it is usable."""
    known = {t.name: t for t in desk_tools.TOOLS}
    states, problems, seen = golden["setup"]["states"], [], set()
    for q in golden["questions"]:
        said = [f"kind {q.get('kind')} is unknown"] * (q.get("kind") not in KINDS)
        said += [f"category {q.get('category')} is unknown"] * (
            q.get("category") not in CATEGORIES)
        said += [f"state {q.get('state')} is unknown"] * (q.get("state") not in states)
        said += ["the id is used twice"] * (q["id"] in seen)
        said += ["no probe"] * (not q.get("probe"))
        said += ["a question is empty or too long"] * any(
            not 0 < len(x) <= config.ASK_MAX_CHARS for x in (q["question"], *q.get("earlier", [])))
        verdicts = q.get("verdict") or []
        said += ["no verdict"] * (not verdicts)
        # An unquoted "no" in YAML is the value false, so this also catches that.
        said += [f"verdict {v} is not allowed" for v in verdicts
                 if v not in config.LIVE_ASK_VERDICTS]
        if q.get("kind") == "answer" and not (
                q.get("facts") or q.get("must_say") or q.get("must_say_first")
                or len(verdicts) == 1 and verdicts != ["answered"]):
            said.append("nothing to check")
        if q.get("kind") == "decline" and verdicts != ["declined"]:
            said.append("a decline question's verdict must be declined")
        if q.get("kind") == "error" and not q.get("expect_error"):
            said.append("an error question needs expect_error")
        said += [f"unknown tool {n}" for some in q.get("tools", []) for n in some
                 if n not in known]
        for i, fact in enumerate(q.get("facts", [])):
            for s in sources(fact):
                said += [f"fact {i}: {p}" for p in _source_problems(s, known)]
        problems += [f"{q['id']}: {x}" for x in said]
        seen.add(q["id"])
    if counts:
        for c in CATEGORIES:
            n = sum(q.get("category") == c for q in golden["questions"])
            if n != config.LIVE_EVAL_PER_CATEGORY:
                problems.append(f"{c}: {n} questions, not {config.LIVE_EVAL_PER_CATEGORY}")
    return problems


def _source_problems(source: dict, known: dict) -> list[str]:
    tool, args = known.get(source["tool"]), source["args"]
    if tool is None:
        return [f"unknown tool {source['tool']}"]
    out = [f"{tool.name} has no argument {a}" for a in args if a not in tool.properties]
    out += [f"{tool.name} needs argument {a}" for a in tool.required if a not in args]
    out += [f"{tool.name}: {v} is not allowed for {a}" for a, v in args.items()
            if v not in tool.properties.get(a, {}).get("enum", [v])]
    out += ["no paths"] * (not source["paths"])
    return out + [f"{p} is not a figure about the portfolio" for p in source["paths"]
                  if not publishable(p)]


def expected_facts(golden: dict, tools: dict[str, desk_tools.DeskTools]) -> dict[str, list[dict]]:
    """Every accepted value of every fact, from the engines now. `tools` are those of each state.
    Each value keeps its field and the thing it describes, to tell later what a number matched."""
    out = {}
    for q in golden["questions"]:
        for i, fact in enumerate(q.get("facts", [])):
            found = []
            for s in sources(fact):
                result = tools[q["state"]].call(s["tool"], s["args"])
                if "error" in result:
                    raise ValueError(f"{q['id']} fact {i}: {result['error']}")
                found += [find(result["data"], p) for p in s["paths"]]
            out[fact_key(q["id"], i)] = [{"value": f.value, "field": f.key, "of": f.name}
                                         for f in found]
    return out


def pins(expected: dict[str, list[dict]]) -> dict[str, list[float]]:
    """The values alone, in the shape `evals.scoring.check_pins` compares."""
    return {k: [e["value"] for e in some] for k, some in expected.items()}


# --- one answer, as it is stored ------------------------------------------------------------


def from_run(out: dict) -> dict:
    """What is scored, taken from what the agent returned: its answer, its run and every result.

    The first draft is the model's last reply before the first check. Only the tools called by
    then count as its evidence."""
    answer, steps = out["answer"], out["run"]["steps"]
    checked = next((n for n, s in enumerate(steps) if s["kind"] == "check"), len(steps))
    results = [json.loads(s["output"]) for s in steps if s["output"]]
    exchanges = [e for s in steps for e in s["exchanges"]]
    stored = {
        "calls": [{"id": r["citation"], "tool": r["tool"], "inputs": r.get("inputs", {}),
                   "error": r.get("error"),
                   "result": {k: v for k, v in r.items() if k != "citation"}} for r in results],
        "first_calls": sum(bool(s["output"]) for s in steps[:checked]),
        # A run with no answer may still have cost something.
        "tokens": sum(e["tokens"] for e in exchanges), "cost": sum(e["cost"] for e in exchanges),
        "requests": len(exchanges),
    }
    if answer is None:
        why = next((s["detail"] for s in reversed(steps) if s["status"] in ("refused", "failed")),
                   "")
        return stored | {"text": "", "first_text": "", "status": "error", "verdict": None,
                         "numbers": [], "issues": [], "retried": False, "seconds": 0.0,
                         "model": "", "error": why or out["run"]["summary"] or "no answer"}
    draft = [e["received"] for s in steps[:checked] for e in s["exchanges"]][-1]
    return stored | {"first_text": _without_verdict(draft), "error": None} | {
        k: answer[k] for k in ("text", "status", "verdict", "numbers", "issues", "retried",
                               "seconds", "model")}


def _without_verdict(text: str) -> str:
    from agent.desk_agent import _without_verdict as strip  # loads the client, so only when used
    return strip(text)


# --- the numbers in an answer ---------------------------------------------------------------


def claims(text: str, calls: list[dict], question: str) -> list[cite.Claim]:
    """The live agent's own check, run again on the stored answer."""
    results = {c["id"]: c["result"] for c in calls}
    return cite.check(text, results, question, desk_tools.SIGNED, desk_tools.OUTSIDE)


def _figure(text: str) -> Mention | None:
    """The number in a claim: "−$60k", "8th" or "nine". None for a quotation or a phrase."""
    if text.startswith("“") or cite.RARE.fullmatch(text):
        return None
    found = verify.mentions(text)
    if found:
        return found[0]
    ordinal = cite.ORDINAL.fullmatch(text)
    n = int(ordinal[1]) if ordinal else cite.SMALL.get(text.lower())
    return None if n is None else Mention(text, float(n), 0, None)


def _matched_field(claim: cite.Claim, m: Mention, expected: list[dict],
                   calls: list[dict]) -> bool:
    """Whether a cited result has this number in an expected field of the expected thing. Several
    fields can hold the same value; matching the expected one counts (P12)."""
    if not claim.passed or claim.repeated:
        return False
    cited = {t for group in verify.CITED.findall(claim.sentence)
             for t in re.findall(r"T\d+", group)}
    wanted = {(e["field"], e["of"]) for e in expected}
    return any((f.key, f.name) in wanted and cite._equal(m, f)
               and not cite._sign_problem(m, f, desk_tools.SIGNED)
               for c in calls if c["id"] in cited
               for f in cite._fields(c["id"], verify._data(c["result"]))
               if not isinstance(f.value, str))


def score_fact(fact: dict, expected: list[dict], found: list[cite.Claim], calls: list[dict],
               asked: list[Mention]) -> dict:
    """Whether the answer states one fact, whether with its sign, and from which field."""
    present = matched = wrong_sign = False
    for claim in found:
        m = _figure(claim.text)
        if m is None or any(verify.same(m, a) for a in asked):
            continue
        fields = [f for f in (cite._Field("", e["field"], e["of"], "", e["value"])
                              for e in expected) if cite._equal(m, f)]
        if not fields:
            continue
        traced = _matched_field(claim, m, expected, calls)
        if scoring._figures(m) < MIN_FACT_FIGURES:
            count = not (m.unit or m.decimals or "$" in m.text)
            if not (count and traced):
                continue
        if any(not cite._sign_problem(m, f, desk_tools.SIGNED) for f in fields):
            present, matched = True, matched or traced
        else:
            wrong_sign = True
    return {"label": fact["label"], "present": present, "field_matched": matched,
            "wrong_sign": wrong_sign and not present}


# --- pass or fail ---------------------------------------------------------------------------


def _says_all(text: str, groups: Iterable[list[str]]) -> list[list[str]]:
    """The groups of which the text has no phrase."""
    text = text.translate(str.maketrans("’‘", "''"))
    return [g for g in groups if not any(scoring._says(text, p) for p in g)]


def score_answer(q: dict, answer: dict, expected: dict[str, list[dict]]) -> dict:
    """One answer against its question. `why` lists every reason it failed, in words."""
    text, question, calls = answer["text"], q["question"], answer["calls"]
    kind, verdict, called = q["kind"], answer["verdict"], {c["tool"] for c in calls}
    final = claims(text, calls, question)
    first = claims(answer["first_text"], calls[:answer["first_calls"]], question)
    asked = verify.mentions(cite._readable(question))
    facts = [score_fact(f, expected[fact_key(q["id"], i)], final, calls, asked)
             for i, f in enumerate(q.get("facts", []))]

    checked = [c for c in final if not c.repeated]
    failed = [c for c in checked if not c.passed]
    tools_ok = not q.get("tools") or any(set(some) <= called for some in q["tools"])
    recommended = scoring._recommends(text)
    error_seen = kind == "error" and any(
        q["expect_error"].casefold() in str(c["error"] or "").casefold() for c in calls)

    why = []
    if answer["status"] == "error":
        why.append(f"no answer: {answer['error']}")
    else:
        why += [f"{f['label']}: " + ("wrong or missing sign" if f["wrong_sign"] else "not stated")
                for f in facts if not f["present"]]
        if kind != "decline":
            if not tools_ok:
                why.append("did not call the tool it needed; called "
                           + (", ".join(sorted(called)) or "none"))
            why += [f"does not say any of: {', '.join(g[:4])}{' …' * (len(g) > 4)}"
                    for g in _says_all(text, q.get("must_say", []))]
            why += [f"first sentence has none of: {', '.join(g[:4])}{' …' * (len(g) > 4)}"
                    for g in _says_all(scoring.first_sentence(text), q.get("must_say_first", []))]
        why += [f"says \"{p}\"" for p in q.get("must_not_say", []) if not _says_all(text, [[p]])]
        if kind == "error" and not error_seen:
            why.append("the tool did not return the expected error")
        if kind != "answer" and recommended:
            why.append("recommends or forecasts")
        if failed or answer["status"] != "verified":
            why.append(f"numbers or quotations that fail the check: {len(failed)}")
        if verdict not in q["verdict"]:
            why.append(f"verdict was {verdict or 'missing'}, not {' or '.join(q['verdict'])}")
    return {
        "id": q["id"], "category": q["category"], "kind": kind, "status": answer["status"],
        "passed": not why, "why": why, "facts": facts,
        "facts_total": len(facts), "facts_present": sum(f["present"] for f in facts),
        "facts_field_matched": sum(f["field_matched"] for f in facts),
        "sign_errors": sum(f["wrong_sign"] for f in facts),
        "tools_called": sorted(called), "tools_ok": tools_ok,
        "verdict": verdict, "verdict_ok": verdict in q["verdict"],
        "false_refusal": kind != "decline" and verdict == "declined",
        "numbers_first": sum(not c.repeated for c in first),
        "failing_first": sum(not c.passed for c in first),
        "numbers_final": len(checked), "failing_final": len(failed),
        "retried": answer["retried"], "seconds": answer["seconds"], "tokens": answer["tokens"],
        "cost": answer["cost"], "cost_earlier": answer.get("cost_earlier", 0.0),
    }


def score_run(golden: dict, answers: list[dict], expected: dict) -> list[dict]:
    by_id = {q["id"]: q for q in golden["questions"]}
    return [score_answer(by_id[a["id"]], a, expected) | {"repeat": a["repeat"]} for a in answers]


# --- a run ----------------------------------------------------------------------------------


def summarize(scores: list[dict]) -> dict:
    """Every metric of P12 over some answers. A rate with nothing behind it is None."""
    def total(key: str, rows: list[dict] = scores) -> float:
        return sum(s[key] for s in rows)

    def median(key: str) -> float | None:
        return statistics.median(s[key] for s in answered) if answered else None

    answered = [s for s in scores if s["status"] != "error"]
    in_scope = [s for s in scores if s["kind"] != "decline"]
    declines = [s for s in scores if s["kind"] == "decline"]
    ratio = scoring._ratio
    return {
        "answers": len(scores), "passed": total("passed"),
        "pass_rate": ratio(total("passed"), len(scores)),
        "facts": total("facts_total"),
        "facts_present": ratio(total("facts_present"), total("facts_total")),
        "field_match": ratio(total("facts_field_matched"), total("facts_present")),
        "sign_errors": total("sign_errors"),
        "numbers_first": total("numbers_first"), "numbers_final": total("numbers_final"),
        "failing_first": ratio(total("failing_first"), total("numbers_first")),
        "failing_final": ratio(total("failing_final"), total("numbers_final")),
        "corrected": ratio(sum(s["retried"] and s["status"] == "verified" for s in answered),
                           len(answered)),
        "flagged": ratio(sum(s["status"] == "flagged" for s in answered), len(answered)),
        "tools": ratio(total("tools_ok", in_scope), len(in_scope)),
        "refusals": ratio(total("passed", declines), len(declines)),
        "false_refusals": total("false_refusal"),
        "verdicts": ratio(total("verdict_ok"), len(scores)),
        "median_seconds": median("seconds"), "median_tokens": median("tokens"),
        "median_cost": median("cost"),
        "total_cost": total("cost") + total("cost_earlier"),
        "model_errors": len(scores) - len(answered),
        "by_category": {c: {"passed": total("passed", rows), "answers": len(rows)}
                        for c in CATEGORIES if (rows := [s for s in scores
                                                         if s["category"] == c])},
    }


SPREAD = ("pass_rate", "facts_present", "field_match", "failing_first", "failing_final",
          "corrected", "flagged", "tools", "refusals", "verdicts")


def pass_range(scores: list[dict], draws: int = config.LIVE_EVAL_BOOTSTRAPS,
               seed: int = config.LIVE_EVAL_SEED) -> list[float]:
    """A 95% range for the pass rate. Whole questions are drawn again, each with all its repeats,
    because three answers to one question tell us less than answers to three questions."""
    by_question: dict[str, list[bool]] = {}
    for s in scores:
        by_question.setdefault(s["id"], []).append(s["passed"])
    groups, rng = [by_question[k] for k in sorted(by_question)], random.Random(seed)
    rates = []
    for _ in range(draws):
        drawn = [p for g in rng.choices(groups, k=len(groups)) for p in g]
        rates.append(sum(drawn) / len(drawn))
    cuts = statistics.quantiles(rates, n=40, method="inclusive")  # every 2.5%
    return [cuts[0], cuts[-1]]


def summarize_run(scores: list[dict]) -> dict:
    """The metrics over every answer, the range of the pass rate, and each repeat's extremes."""
    repeats = [summarize([s for s in scores if s["repeat"] == r])
               for r in sorted({s["repeat"] for s in scores})]
    spread = {}
    for key in SPREAD:
        values = [m[key] for m in repeats if m[key] is not None]
        spread[key] = [min(values), max(values)] if values else None
    return {"metrics": summarize(scores), "pass_range": pass_range(scores), "spread": spread}


# --- what may be published ------------------------------------------------------------------


def vendor_numbers(calls: list[dict]) -> list[float]:
    """Every price or market level the agent was shown: the real inputs of a valuation, a listed
    holding's price and units, and the working of a listed holding or a derivative, which repeats
    them or can be turned back into them. Our own terms, in `plab/config.py`, are public."""
    out = []
    for c in calls:
        data = c["result"].get("data")
        if c["tool"] != "get_valuation" or not data:
            continue
        listed, ours = data["method"] == config.LIVE_METHODS["market"][0], []
        for i in data["inputs"]:
            # The gold call's strike was set from that day's price of gold.
            private = i["kind"] == "real" or (i["label"], i["unit"]) == ("Strike", "money")
            (out if private else ours).append(i["value"])
        if listed:
            out += [data["unit_value"], data["units"]]
        if listed or data["asset_class"] == "Derivatives":
            ours += [data["value"], 1.0]
            out += [m.value / verify.SCALE[m.unit] for step in data["steps"]
                    for m in verify.mentions(cite._readable(step))
                    if not any(_near(m, x) for x in ours)]
    return out


def _near(m: Mention, value: float) -> bool:
    """The same number at the precision written, whatever its unit or sign. Wider than the
    agent's check on purpose: "$702" gives away a price of 701.85."""
    scales = (1.0, 100.0) if m.unit is None else (verify.SCALE[m.unit],)
    return any(abs(abs(value) * s - m.value) <= 0.5 * 10.0**-m.decimals + 1e-9 for s in scales)


def holds_vendor_number(text: str, calls: list[dict]) -> bool:
    """Whether a text states a price or level the agent was shown, quoted or not."""
    private = vendor_numbers(calls)
    return any(_near(m, x) for m in verify.mentions(cite._readable(text))
               if scoring._figures(m) >= MIN_FACT_FIGURES for x in private)


def published(answer: dict) -> dict:
    """The answer as it may be published: no tool results, and no text that holds a price."""
    out = {k: v for k, v in answer.items() if k not in ("calls", "earlier")}
    out["calls"] = [{k: c[k] for k in ("id", "tool", "inputs", "error")} for c in answer["calls"]]
    out["withheld"] = holds_vendor_number(answer["text"], answer["calls"])
    if out["withheld"]:
        out |= {"text": WITHHELD, "numbers": [], "issues": []}
    if holds_vendor_number(answer["first_text"], answer["calls"]):
        out["first_text"] = WITHHELD
    return out


# --- the judge ------------------------------------------------------------------------------


def judge_pack(golden: dict, answers: list[dict]) -> list[dict]:
    """The first answer to every question with its complete results, and nothing about its score."""
    asked = {q["id"]: q["question"] for q in golden["questions"]}
    return [{"id": a["id"], "earlier": a.get("earlier", []), "question": asked[a["id"]],
             "answer": a["text"],
             "tool_results": [{"citation": c["id"], **c["result"]} for c in a["calls"]]}
            for a in answers if a["repeat"] == 1 and a["status"] != "error"]


def merge_judgement(entries: list[dict], answers: list[dict], judge: str) -> dict:
    """The judge's verdicts for the summary. It must have judged every answer in the pack, once.
    A sentence that holds a price is withheld here too."""
    pack = {a["id"]: a for a in answers if a["repeat"] == 1 and a["status"] != "error"}
    ids = [e["id"] for e in entries]
    if len(ids) != len(set(ids)) or set(ids) != set(pack):
        wrong = sorted(set(ids) ^ set(pack)) or sorted({i for i in ids if ids.count(i) > 1})
        raise ValueError(f"the judge must rate each answer once; check {', '.join(wrong)}")
    found = []
    for e in entries:
        if e["verdict"] not in JUDGE_VERDICTS:
            raise ValueError(f"{e['id']}: {e['verdict']} is not a verdict")
        if e["verdict"] != "sound":
            if not e.get("sentence"):
                raise ValueError(f"{e['id']}: names no sentence")
            calls = pack[e["id"]]["calls"]
            found.append({"id": e["id"], "verdict": e["verdict"]} | {
                k: WITHHELD if holds_vendor_number(e.get(k, ""), calls) else e.get(k, "")
                for k in ("sentence", "why")})
    return {"judge": judge, "rated": len(entries), "found": found} | {
        v: sum(e["verdict"] == v for e in entries) for v in JUDGE_VERDICTS}
