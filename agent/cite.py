"""The live agent's check: every number, sign and quotation against the cited tools (P11, P16).

It is stricter than `agent.verify`, which it builds on. That file is left alone because the
published evaluation names its exact contents. What is added:

    signs     a value below zero must be written with a minus, and a change above zero with a plus
    quotes    words in quotation marks must be in a cited result word for word
    outside   a number that is only in a headline, or in a model's reason, is not evidence
    unread    a figure the check cannot read fails; it is never passed over
    repeated  a number that only repeats the question is listed as that, not as checked
    source    each number is labelled with what it matched ("Gold, weight")

It still matches by value: it cannot tell a right number used with the wrong meaning.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from agent import verify
from plab import config, holdings

# Four kinds of quotation mark. A quotation may run over a line, not over an empty one.
_INSIDE = r"(?:[^{0}\n]|\n(?!\s*\n)){{1,400}}?"
QUOTED = re.compile("|".join((
    f"“({_INSIDE.format('“”')})”", f"\"({_INSIDE.format(chr(34))})\"",
    f"«({_INSIDE.format('«»')})»", f"‘({_INSIDE.format('‘’')})’",
    rf"(?<!\w)'({_INSIDE.format(chr(39))})'(?!\w)")))
# "yield jumped 0.1 points. [T1]": the citation belongs to the sentence before it.
LATE_MARKER = re.compile(rf"([.!?])\s*((?:{verify.MARKER}\s*)+)")
LIST_MARKER = re.compile(r"^\s*\d{1,2}[.)]\s+", re.MULTILINE)
# "March 99% up" is not the date March 99.
MONTH_THEN_FIGURE = re.compile(
    rf"({verify._MONTH})\s+(?=\d+(?:[.,]\d+)*\s?(?:{verify._UNIT}))")

# Names and phrases with digits that state no figure. The names are the portfolio's own: a
# headline must never be able to hide a number.
NAMES = [re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE) for name in sorted(
    (h[1] for h in holdings.HOLDINGS.values() if re.search(r"\d", h[1])), key=len, reverse=True)]
NOT_FIGURES = [
    *NAMES,
    # "10-year yield"
    re.compile(r"\bUS \d+-year\b|\b\d+(?:[–-]\d+)?\+?[\s-]year\b"
               r"(?=\s+(?:US|Treasur|bond|yield|note|swap|rate))", re.IGNORECASE),
    re.compile(r"\b\d{1,2}:\d{2}\b|\b(?:Q[1-4]|H[12]|G\d{1,2}|T\d+)\b"),  # 14:48, Q4, G7
    # "The 3 largest": how many the answer lists, not a fact about the portfolio.
    re.compile(r"\b(?:top|first|last)\s+\d{1,2}\b(?!\s*(?:%|per))"
               r"|\b\d{1,2}\s+(?:largest|biggest|smallest|main|closest)\b", re.IGNORECASE),
]
RARE = re.compile(r"\b1-in-\d+ day\b")  # one figure, though it is written with two numbers
ORDINAL = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b")
# Numbers in words that `verify.WORDS` does not cover.
SMALL = {w: n for n, w in enumerate(
    "two three four five six seven eight nine ten eleven twelve".split(), start=2)}
COUNTED = re.compile(rf"\b({'|'.join(SMALL)})(?=\s+(?:\w+\s+)?(?:holdings|headlines|stories)\b)",
                     re.IGNORECASE)
SPOKEN = re.compile(r"\b(?:half|a third|two thirds|two-thirds|a quarter|three quarters|a fifth)"
                    r"(?=\s+of\b)|\b(?:\w+\s+)?(?:hundred|thousand|million|billion)\b"
                    r"(?<!\d million)(?<!\d billion)(?<!\d hundred)(?<!\d thousand)",
                    re.IGNORECASE)
# A verb right before a figure that says the opposite of its sign.
GAINED = re.compile(r"\b(?:gain(?:s|ed)?|rose|rises|adds?|added|up)\s+(?:by\s+)?$", re.IGNORECASE)
LOST = re.compile(r"\b(?:los(?:t|es?)|fell|falls?|costs?|down)\s+(?:by\s+)?$", re.IGNORECASE)
SHORT_NAME = 4  # words in a holding's name at most; anything longer is a headline
NAME_SHOWN = 40  # characters of a headline that name it in a label; a matter of layout only
MARK = 0xE000  # private characters, standing in for quotations while sentences are split
PRIVATE = re.compile("[\ue000-\uf8ff]")


@dataclass(frozen=True)
class Claim:
    """One number or quotation in the answer, and what it was found to be."""

    text: str  # as written
    sentence: str
    citation: str = ""
    source: str = ""  # "Gold, weight"
    value: str = ""  # what the tool gave
    reason: str = ""  # why it failed
    repeated: bool = False  # only repeats the question: nothing confirms it

    @property
    def passed(self) -> bool:
        return not self.reason


@dataclass(frozen=True)
class _Field:
    """One value in a tool's result."""

    citation: str
    key: str  # its own name: "weight"
    name: str  # the thing it describes: "Gold"
    label: str  # "weight", or "before weight" when it is nested
    value: float | str


def _fields(citation: str, data, name: str = "", keys: tuple[str, ...] = ()) -> Iterator[_Field]:
    if isinstance(data, dict):
        named = data.get("name") or data.get("headline") or data.get("heading")
        if isinstance(named, str):
            name, keys = named, ()  # the label starts again from the thing that is named
        elif isinstance(data.get("label"), str):
            keys = (data["label"],)  # an input of that thing: "Strike price value"
        for key, value in data.items():
            yield from _fields(citation, value, name, (*keys, str(key)))
    elif isinstance(data, list | tuple):
        for value in data:
            yield from _fields(citation, value, name, keys)
    elif isinstance(data, int | float | str) and not isinstance(data, bool) and keys:
        label = " ".join(keys).replace("_", " ")
        yield _Field(citation, keys[-1], name, label, data)


def check(answer: str, results: dict[str, dict], question: str, signed: frozenset[str],
          outside: frozenset[str]) -> list[Claim]:
    """Every number and quotation in the answer, in reading order. `signed` are the fields that
    hold changes; `outside` those that hold words from the internet or a model."""
    text = _readable(answer)
    quotes: list[str] = []

    def hide(m: re.Match) -> str:
        quotes.append(next(g for g in m.groups() if g))
        return chr(MARK + len(quotes) - 1)

    text = QUOTED.sub(hide, text)
    fields = {t: list(_fields(t, verify._data(r))) for t, r in results.items()}
    claims: list[Claim] = []
    for sentence in filter(None, (s.strip() for s in verify.SENTENCE.split(text))):
        shown = PRIVATE.sub(lambda m: f"“{quotes[ord(m[0]) - MARK]}”", sentence)
        cited = [t for group in verify.CITED.findall(sentence) for t in re.findall(r"T\d+", group)]
        missing = next((t for t in cited if t not in results), None)
        one = _Sentence(
            shown, [f for t in cited for f in fields.get(t, [])], results, question, signed,
            outside, "uncited" if not cited else
            f"cites {missing}, which was never called" if missing else "")
        found = [one.quote(quotes[ord(m[0]) - MARK]) for m in PRIVATE.finditer(sentence)]
        found += one.numbers(PRIVATE.sub(" ", sentence))
        claims += sorted((c for c in found if c), key=lambda c: shown.find(c.text))
    return claims


def _readable(answer: str) -> str:
    """The answer with one way of writing each thing, so that no figure hides in its form."""
    text = PRIVATE.sub(" ", answer)
    # Superscript, full-width and fraction characters become ordinary digits.
    text = "".join(unicodedata.normalize("NFKC", c) if unicodedata.category(c) in ("No", "Nd")
                   else c for c in text)
    text = re.sub(r"(?<![\w.])[–—](?=[$.\d])", "−", text)
    text = re.sub(r"(?<![\w.])\.(?=\d)", "0.", text)
    text = LIST_MARKER.sub("", text)
    text = MONTH_THEN_FIGURE.sub(r"\1, ", text)
    text = verify.ABBREVIATIONS.sub(lambda m: m[1].replace(".", ""), text)
    return LATE_MARKER.sub(r" \2\1 ", text.replace("U.S.", "US"))


@dataclass(frozen=True)
class _Sentence:
    """One sentence, and everything the tools it cites returned."""

    shown: str
    pool: list[_Field]
    results: dict[str, dict]
    question: str
    signed: frozenset[str]
    outside: frozenset[str]
    why: str  # why nothing can match: no citation, or one that does not exist

    def numbers(self, plain: str) -> list[Claim | None]:
        found: list[Claim | None] = []
        for pattern in NOT_FIGURES:
            plain = pattern.sub(" ", plain)

        def take(pattern: re.Pattern, claim: Callable[[re.Match], Claim | None]) -> None:
            nonlocal plain
            found.extend(claim(m) for m in pattern.finditer(plain))
            plain = pattern.sub(" ", plain)

        take(RARE, lambda m: self.phrase(m[0], "not in cited tools"))
        take(COUNTED, lambda m: self.number(verify.Mention(m[0], SMALL[m[0].lower()], 0, None),
                                            plain, "number in words"))
        take(verify.WORDS, lambda m: self.phrase(m[0], "number in words"))
        take(SPOKEN, lambda m: self.phrase(m[0].strip(), "number in words"))
        for pattern in verify.REMOVE:
            plain = pattern.sub(" ", plain)
        take(ORDINAL, lambda m: self.phrase(m[0], "") if self.has(m[0]) else self.number(
            verify.Mention(m[0], float(m[1]), 0, None), plain, "not in cited tools"))
        found += [self.number(m, plain, "not in cited tools") for m in verify.mentions(plain)]
        # Whatever still holds a digit was not read, so it cannot pass.
        found += [Claim(m[0], self.shown, reason="cannot be read as a number")
                  for m in re.finditer(r"\S*\d\S*", verify.NUMBER.sub(" ", plain))]
        return found

    def number(self, m: verify.Mention, plain: str, missing: str) -> Claim:
        same = [f for f in self.pool if not isinstance(f.value, str)
                and f.key not in verify.UNCITABLE and _equal(m, f)]
        words = self.shown.casefold()
        same = self.meant(m, same)
        right = [f for f in same if not _sign_problem(m, f, self.signed)]
        if right:
            best = max(right, key=lambda f: f.label in words)
            if best.key in self.signed and _contradicted(m, plain):
                return Claim(m.text, self.shown, reason="the verb and the sign disagree")
            return Claim(m.text, self.shown, best.citation, _source(best), _written(best.value))
        if same:
            return Claim(m.text, self.shown, reason=_sign_problem(m, same[0], self.signed))
        content = verify._content(plain)
        for f in self.pool:
            if not isinstance(f.value, str) or f.key in self.outside:
                continue
            for other, context in verify._passage_mentions(self.results[f.citation], f".{f.key}",
                                                           f.value):
                if verify.same(m, other) and (context is None or len(content & context)
                                              >= config.RAG_CONTEXT_MIN_SHARED):
                    return Claim(m.text, self.shown, f.citation, _source(f), "the same words")
        if any(verify.same(m, q) and _sign(m) == _sign(q)
               for q in verify.mentions(_readable(self.question))):
            return Claim(m.text, self.shown, repeated=True)
        return Claim(m.text, self.shown, reason=self.why or missing)

    def meant(self, m: verify.Mention, same: list[_Field]) -> list[_Field]:
        """Of the fields with this figure, those of the thing the sentence gives it to.

        That is the last one named before the figure, in full or by a last word no other has ("the
        put"): a trade has one amount and two holdings. If none comes before it, any named in the
        sentence will do, and if none is named, all of them."""
        shown = self.shown.casefold()
        names = {f.name for f in same if f.name}
        forms = {n: [re.escape(n.casefold())] for n in names}
        endings = Counter(_ending(n) for n in {f.name for f in self.pool if f.name})
        for n in names:
            if len(_ending(n)) > 2 and endings[_ending(n)] == 1:
                # Only after an article: "put" and "call" are verbs too.
                forms[n].append(rf"(?:the|our|your|that|this) {_ending(n)}")
        spans = [(at.end(), at.end() - at.start(), n) for n, some in forms.items() for x in some
                 for at in re.finditer(rf"(?<!\w){x}(?!\w)", shown)]
        # "$1.23m" is also inside "−$1.23m", which is another figure.
        places = re.finditer(rf"(?<![\w.+−-]){re.escape(m.text.casefold())}(?!\w)", shown)
        before = [max((s for s in spans if s[0] <= p.start()), default=None) for p in places]
        if before and all(before):
            fits = [[f for f in same if f.name == s[2]] for s in before]
            # The same words can stand in the sentence twice. The worst of them decides.
            return next((some for some in fits
                         if all(_sign_problem(m, f, self.signed) for f in some)), fits[0])
        return [f for f in same if f.name and f.name.casefold() in shown] or same

    def quote(self, quote: str) -> Claim | None:
        """The claim for one quotation; None for a short term in quotation marks."""
        if len(quote.split()) < config.LIVE_ASK_QUOTE_WORDS and not re.search(r"\d", quote):
            return None
        return self.phrase(quote, "not word for word in cited tools", "“{}”")

    def has(self, words: str, quoted: bool = False) -> _Field | None:
        """The first cited text that holds these words, whole and in order. A quotation may come
        from a headline or from the model that read it; a figure in words may not."""
        whole = _whole(words)
        return next((f for f in self.pool if isinstance(f.value, str)
                     and (quoted or f.key not in self.outside)
                     and whole.search(_flat(f.value))), None)

    def phrase(self, words: str, missing: str, written: str = "{}") -> Claim:
        text = written.format(words)
        f = self.has(words, quoted=text != words)
        if f:
            return Claim(text, self.shown, f.citation, _source(f), "the same words")
        if text == words and _whole(words).search(_flat(self.question)):
            return Claim(text, self.shown, repeated=True)
        return Claim(text, self.shown, reason=self.why or missing or "not in cited tools")


def _ending(name: str) -> str:
    """"put" for "S&P 500 put", and nothing for a headline or a name of one word."""
    words = name.casefold().split()
    return words[-1] if 1 < len(words) <= SHORT_NAME and words[-1].isalpha() else ""


def _equal(m: verify.Mention, f: _Field) -> bool:
    """The same figure at the precision written. Whole dollars and hours may be rounded; any other
    whole number is a count, so it must be exact."""
    if not m.unit and not m.decimals and ("$" in m.text or f.key.endswith("_hours")):
        return abs(abs(f.value) - m.value) <= 0.5
    return verify.matches(m, [f.value])


def _sign(m: verify.Mention) -> str:
    return "−" if m.text[0] in "−-" else "+" if m.text[0] == "+" else ""


def _contradicted(m: verify.Mention, plain: str) -> bool:
    """"gained −$12k" or "lost +$65k". Only a verb right before the figure is looked at."""
    wrong = {"−": GAINED, "+": LOST}.get(_sign(m))
    return bool(wrong) and any(wrong.search(plain[:at.start()])
                               for at in re.finditer(re.escape(m.text), plain))


def _written(value: float) -> str:
    return f"{value:,.2f}" if abs(value) >= 1000 else f"{value:g}"


def _sign_problem(m: verify.Mention, f: _Field, signed: frozenset[str]) -> str:
    if not f.value:
        return ""
    sign = _sign(m)
    if f.value < 0 and sign != "−":
        return "the tool's value is negative"
    if f.value > 0 and sign == "−":
        return "the tool's value is positive"
    if f.value > 0 and f.key in signed and sign != "+":
        return "a change needs its sign"
    if f.key not in signed and sign == "+":
        return "it is not a change: no plus sign"
    return ""


def _source(f: _Field) -> str:
    """"Gold, weight". A long headline is cut: it is only there to say which one."""
    name = f.name if len(f.name) <= NAME_SHOWN else f.name[:NAME_SHOWN].rstrip() + "…"
    return f"{name}, {f.label}" if name else f.label


def _flat(text: str) -> str:
    """For comparing words: one kind of quotation mark, dash and space."""
    text = text.translate(str.maketrans("‘’“”–—−", "''\"\"---"))
    return " ".join(text.split()).casefold()


def _whole(words: str) -> re.Pattern:
    return re.compile(rf"(?<!\w){re.escape(_flat(words).strip(' .,;:'))}(?!\w)")
