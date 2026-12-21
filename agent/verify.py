"""The analyst's number check (P11): every number in an answer must appear in the data of a
tool result that the same sentence cites, at the precision the answer writes it.

A percentage is the tool value x 100, basis points x 10,000, points x 100, "m" / "bn" / "k"
the value in millions, billions or thousands. "4.5%" matches any value within half a unit of
the last digit written (0.0445 to 0.0455). A whole number with no unit is a count and must
match exactly, so "a Sharpe of 0" cannot pass against 0.41. The sign is not compared, so
"lost 20.7%" matches -0.207; whether the direction is right is left to the evaluation
(Step 9). Only what a tool wrote counts, its data or its error message; its "inputs" were
chosen by the model.

Exempt: years (plain whole numbers in config.VERIFY_YEARS), dates, "60/40", index names
("S&P 500", "Russell 2000": a name, not a figure), "2-for-1"-style
ratios, ordinals ("2nd"), the citation markers themselves, and any number that also appears
in the question. A number inside a cited tool's own text ("60 of 60 differing prices") counts
when it is written the same way: those sentences are written by code, not the model.
"Points" may be joined by a hyphen ("a 20-point cut", "0.19 percentage-point").
A number written in words with a unit ("five percent", "doubled") is flagged: it must be
written in digits and cited.

What the check cannot see: it matches by value, not by meaning, so a wrong number that
happens to equal another value in a cited result passes. `trace` records which field each
number matched, so a reader (and Step 9) can see when that happened.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from plab import config

UNITS = {
    "%": "%",
    "percent": "%",
    "per cent": "%",
    "pct": "%",
    "pc": "%",
    "bp": "bp",
    "bps": "bp",
    "basis points": "bp",
    "percentage points": "points",
    "percentage point": "points",
    "points": "points",
    "point": "points",
    "pts": "points",
    "pp": "points",
    "x": "x",
    "×": "x",
    "bn": "bn",
    "billion": "bn",
    "m": "m",
    "mn": "m",
    "million": "m",
    "k": "k",
}
SCALE = {
    None: 1.0,
    "%": 100.0,
    "bp": 1e4,
    "points": 100.0,
    "x": 1.0,
    "bn": 1e-9,
    "m": 1e-6,
    "k": 1e-3,
}

_UNIT = (
    r"%|×|percentage[\s-]points?\b|per cent\b|percent\b|pct\b|pc\b|basis points\b|points?\b|pts\b"
    r"|pp\b|bps?\b|x\b|bn\b|billion\b|million\b|mn\b|m\b|k\b"
)
NUMBER = re.compile(
    r"(?<![\w.])(?P<sign>[−\-+]?)(?P<dollar>\$?)(?P<int>\d{1,3}(?:,\d{3})+|\d+)"
    r"(?:\.(?P<dec>\d+))?(?:[eE](?P<exp>[−\-+]?\d+))?(?!\d)(?![.,]\d)"
    # a hyphen joins only a points unit ("a 20-point cut"), never "10-year"
    rf"(?:(?:\s|-(?=(?:percentage[\s-])?points?\b))?(?P<unit>{_UNIT})|(?P<rest>[A-Za-z]+))?"
)
ORDINALS = {"st", "nd", "rd", "th"}
_MONTH = (
    r"(?:January|February|March|April|May|June|July|August|September|October|November"
    r"|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.?"
)
MARKER = r"\[\s*T\d+(?:\s*,\s*T\d+)*\s*\]"
REMOVE = [
    re.compile(MARKER),  # citation markers, and nothing else in brackets
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),  # ISO dates
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH}(?!\w)"),  # 18 December
    re.compile(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?\b"),  # December 18
    re.compile(r"\b60/40\b"),
    re.compile(r"\bS&P\s?500\b|\b(?:Russell|Nasdaq|FTSE|Stoxx)\s?\d{2,4}\b", re.IGNORECASE),
    re.compile(r"\b\d+-for-\d+\b"),
]
CITED = re.compile(r"\[\s*(T\d+(?:\s*,\s*T\d+)*)\s*\]")
_SMALL = (
    "zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen"
    "|fifteen|sixteen|seventeen|eighteen|nineteen"
)
_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred"
WORDS = re.compile(
    rf"\b(?:(?:(?:{_TENS})(?:[- ](?:{_SMALL}))?|{_SMALL}|half|a third|a quarter)\s+"
    r"(?:percentage points|per cent|percent|basis points|points|bps?|times)\b"
    r"|\b(?:doubled|tripled|quadrupled|halved)\b)",
    re.IGNORECASE,
)
ABBREVIATIONS = re.compile(r"\b(e\.g|i\.e|vs|etc|approx|cf)\.", re.IGNORECASE)
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass(frozen=True)
class Mention:
    text: str  # as written
    value: float  # magnitude as written, without sign
    decimals: int
    unit: str | None


@dataclass(frozen=True)
class Issue:
    number: str
    sentence: str
    reason: str


def mentions(text: str) -> list[Mention]:
    """The numbers a reader would check, with years and the exempt patterns left out."""
    for pattern in REMOVE:
        text = pattern.sub(" ", text)
    out = []
    for m in NUMBER.finditer(text):
        rest = (m["rest"] or "").lower()
        if rest in ORDINALS:
            continue
        unit = UNITS[re.sub(r"[\s-]+", " ", m["unit"].lower())] if m["unit"] else None
        digits = m["int"].replace(",", "")
        decimals = len(m["dec"] or "")
        value = float(f"{digits}.{m['dec']}" if decimals else digits)
        if m["exp"]:  # 8.4e-05: precision is the mantissa's, shifted by the exponent
            exp = int(m["exp"].replace("−", "-"))
            value *= 10.0**exp
            decimals -= exp
        low, high = config.VERIFY_YEARS
        plain = not (unit or decimals or m["sign"] or m["dollar"] or rest or m["exp"]
                     or "," in m["int"])
        if plain and low <= value <= high:
            continue  # a year
        out.append(Mention(m.group(0).strip(), value, decimals, unit))
    return out


def tool_paths(result, prefix: str = "") -> list[tuple[str, float]]:
    """Every number in a result with its path (e.g. "top.0.share"); booleans and text are
    not numbers."""
    if isinstance(result, bool):
        return []
    if isinstance(result, int | float):
        return [(prefix, float(result))]
    if isinstance(result, dict):
        items = result.items()
    elif isinstance(result, list | tuple):
        items = enumerate(result)
    else:
        return []
    return [p for k, v in items for p in tool_paths(v, f"{prefix}.{k}" if prefix else str(k))]


def tool_texts(result, prefix: str = "") -> list[tuple[str, str]]:
    """Every text value in a result with its path."""
    if isinstance(result, str):
        return [(prefix, result)]
    if isinstance(result, dict):
        items = result.items()
    elif isinstance(result, list | tuple):
        items = enumerate(result)
    else:
        return []
    return [p for k, v in items for p in tool_texts(v, f"{prefix}.{k}" if prefix else str(k))]


def tool_values(result) -> list[float]:
    return [v for _, v in tool_paths(result)]


def _data(result) -> dict:
    """The part of a result the tool wrote: its data, or its error message (code-written
    text, so a limit it states can be cited). Inputs never count."""
    if not isinstance(result, dict):
        return {}
    if "error" in result:
        return {"error": result["error"]}
    return result.get("data", {})


def _tolerance(mention: Mention) -> float:
    if mention.unit is None and mention.decimals == 0:
        return 1e-9  # a count: exact
    return 0.5 * 10 ** (-mention.decimals) + 1e-9


def matches(mention: Mention, values: list[float]) -> bool:
    scale, tol = SCALE[mention.unit], _tolerance(mention)
    return any(abs(abs(v) * scale - mention.value) <= tol for v in values)


def _match_all(mention: Mention, pool: list[tuple[str, str, float]]) -> list[tuple[str, str]]:
    """Every (citation, field) whose value the mention matches, in tool and field order."""
    scale, tol = SCALE[mention.unit], _tolerance(mention)
    return [(citation, path) for citation, path, v in pool
            if abs(abs(v) * scale - mention.value) <= tol]


def _same(a: Mention, b: Mention) -> bool:
    return a.unit == b.unit and abs(a.value - b.value) < 1e-12


SHARE_UNITS = {"%", "points"}  # both are a share of NAV x 100


def same(a: Mention, b: Mention) -> bool:
    """The same number written the same way; percent and points count as one unit, since
    both are x 100 (a "25% of NAV" limit is a 25-point change)."""
    if a.unit in SHARE_UNITS and b.unit in SHARE_UNITS:
        return abs(a.value - b.value) < 1e-12
    return _same(a, b)


# Fields that order things rather than measure them: search_docs' passage ranks (Step 12).
# They are never evidence for a number in an answer.
UNCITABLE = frozenset({"keyword_rank", "meaning_rank"})


def _citable(path: str) -> bool:
    return path.rsplit(".", 1)[-1] not in UNCITABLE


def _content(text: str) -> set[str]:
    """Content words of a sentence: no numbers, no function words (plab.retrieval.tokens)."""
    from plab.retrieval import tokens

    return {w for w in tokens(text) if not w.isdigit()}


def _passage_mentions(result, path: str, text: str) -> list[tuple[Mention, set[str] | None]]:
    """Numbers in a tool's text, each with the content words of its sentence when the text is
    a search_docs passage (else None: other tools' text is short and written by code). A
    passage's heading and file name are labels, not evidence."""
    if not (isinstance(result, dict) and result.get("tool") == "search_docs"):
        return [(m, None) for m in mentions(text)]
    if not path.endswith(".text"):
        return []
    return [(m, _content(s)) for s in SENTENCE.split(text) if s.strip() for m in mentions(s)]


def _check(answer: str, results: dict[str, dict], question: str, every: bool = False):
    asked = mentions(question)
    issues, traced = [], []
    answer = ABBREVIATIONS.sub(lambda m: m.group(1).replace(".", ""), answer)
    for sentence in filter(None, (s.strip() for s in SENTENCE.split(answer))):
        issues += [Issue(w.group(0), sentence, "number in words") for w in WORDS.finditer(sentence)]
        cited = [t for group in CITED.findall(sentence) for t in re.findall(r"T\d+", group)]
        unknown = [t for t in cited if t not in results]
        pool = [(t, p, v) for t in cited if t in results
                for p, v in tool_paths(_data(results[t])) if _citable(p)]
        # Numbers inside a cited tool's own text ("60 of 60 differing prices") are written by
        # code too; they match only as written: same value, same unit.
        texts = [(t, p, m, ctx) for t in cited if t in results
                 for p, text in tool_texts(_data(results[t]))
                 for m, ctx in _passage_mentions(results[t], p, text)]
        words = _content(sentence)
        for mention in mentions(sentence):
            if any(_same(mention, q) for q in asked):
                continue
            found = _match_all(mention, pool) if cited else []
            if not found:
                found = [(t, p) for t, p, m, ctx in texts if same(mention, m)
                         and (ctx is None or len(words & ctx) >= config.RAG_CONTEXT_MIN_SHARED)]
            if found:
                traced += [(mention.text, *f) for f in (found if every else found[:1])]
                continue
            if not cited:
                reason = "uncited"
            elif unknown:
                reason = f"cites {unknown[0]}, which was never called"
            else:
                reason = "not in cited tools"
            issues.append(Issue(mention.text, sentence, reason))
    return issues, traced


def verify(answer: str, results: dict[str, dict], question: str = "") -> list[Issue]:
    """Issues with an answer's numbers: uncited, citing a tool never called, not found in
    any cited tool's data, or written in words."""
    return _check(answer, results, question)[0]


def trace(answer: str, results: dict[str, dict], question: str = "",
          every: bool = False) -> list[tuple]:
    """(number as written, citation, field path) for every number that matched: its first
    matching field, or with `every` each field it matches (one number can equal several
    fields, such as a total and its only part)."""
    return _check(answer, results, question, every)[1]
