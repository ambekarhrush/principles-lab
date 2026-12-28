"""The live portfolio's read-only tools: what the agent may look up (P11, Step D5).

Nine tools about one `desk.Screen`: the portfolio, prices and headlines on screen when a question
was asked. The figures come from the engines that drew the screen (`plab.holdings`,
`plab.shocks`, `plab.ranking`). This module only looks them up, names them, and adds up groups,
so that the model never has to do arithmetic.

Words from the internet or from a model sit only in the fields listed in OUTSIDE. Every note,
label and error message is written by code and never repeats a headline (P16).
"""

from __future__ import annotations

import difflib
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import asdict, replace
from functools import cached_property

import numpy as np

from plab import config, desk, holdings, ranking, retrieval, tools
from plab.shocks import Driver
from plab.tools import Tool, ToolError

# Fields that hold a change. An answer must write them with their sign (P11, "Signs").
SIGNED = frozenset({
    "change", "change_share", "holding_return", "net_change", "net_share", "gains", "losses",
    "day_change", "day_return", "move", "value_change", "weight_change",
    "net_before", "net_after", "net_difference",
    "effect_before", "effect_after", "effect_difference",
})
# Fields that hold words from the internet or from a model: never evidence for a number (P16).
OUTSIDE = frozenset({"headline", "source_name", "company", "quote", "reason"})
# Tools whose answers go out of date when the headlines do.
NEWS_TOOLS = frozenset({"get_ranked_news", "explain_rank", "search_news", "get_last_change"})

NOT_A_FORECAST = ("not a forecast: it asks what a move of this measured size would do to the "
                  "holdings now on screen")

# The most stories one feed can hold, so the vectors kept below cannot grow without limit.
VECTORS_KEPT = (config.NEWS_PER_FILE * config.NEWS_HOURS * 60) // config.NEWS_FILE_MINUTES
_vectors: OrderedDict[tuple[str, str], np.ndarray] = OrderedDict()  # (model, title): vector
_vectors_lock = threading.Lock()


class DeskTools(tools.Registry):
    """The nine tools over one screen. The screen never changes, so any number of calls agree
    with each other, whatever the user edits meanwhile."""

    def __init__(self, screen: desk.Screen, docs: tuple | None = None, embedder=None):
        self.screen = screen
        index, docs_embedder = docs or (None, None)
        # The registry hands its "portfolio" to every tool. Here that is this object, which has
        # the two things the registry reads from it (`as_of`, `snapshot`) and the screen.
        super().__init__(self, tools.REPORTS_DIR, index, embedder or docs_embedder)
        self.tools = {t.name: t for t in TOOLS}

    @property
    def as_of(self) -> str:
        return str(self.screen.market.day)

    @property
    def snapshot(self) -> str:
        return self.screen.snapshot

    def schemas(self) -> list[dict]:
        """Tool definitions in the OpenAI-compatible format."""
        return [{"type": "function", "function": {
            "name": t.name, "description": t.description, "parameters": self.parameters(t.name)}}
            for t in self.tools.values()]

    def call(self, name: str, args: dict | None) -> dict:
        """The registry's result, with the version of the portfolio it is about, and dollars to
        the cent so that they match the screen."""
        args = dict(args or {})
        envelope = {"portfolio_version": self.screen.version, "tool": name, "as_of": self.as_of,
                    "snapshot_hash": self.snapshot, "inputs": args}
        tool = self.tools.get(name)
        try:
            # These two messages never repeat the model's words: an error is evidence for a
            # number (P11), and the model could otherwise write its own.
            if tool is None:
                raise ToolError("there is no tool with that name")
            if not args.keys() <= tool.properties.keys():
                raise ToolError("that argument does not exist. This tool takes: "
                                + (", ".join(tool.properties) or "no arguments"))
            self._check(tool, args)
            extra = dict(zip(("index", "embedder"), self.docs(), strict=True)) \
                if name == "search_docs" else {}
            return {**envelope, "source": tool.source,
                    "data": _rounded(tool.handler(self, **args, **extra))}
        except ToolError as error:
            return {**envelope, "source": tool.source if tool else None, "error": str(error)}

    @cached_property
    def listed(self) -> list[dict]:
        """The headlines on screen, exactly as the page is given them."""
        return ranking.view(self.screen.news, self.screen.book)["items"]

    def embedder(self, search: str = "news search") -> retrieval.Embedder:
        """The model that compares meanings: the caller's, or our own. It loads on the first
        search, and the model is told if it cannot."""
        embedder = self._embedder or retrieval.LocalEmbedder()
        try:
            getattr(embedder, "load", lambda: None)()
        except (ImportError, OSError) as error:
            raise ToolError(f"{search} unavailable: the embedding model could not load "
                            f"({type(error).__name__})") from None
        self._embedder = embedder
        return embedder

    def docs(self) -> tuple:
        if self._embedder is not None:
            self.embedder("document search")
        return super().docs()


def _rounded(data):
    """Numbers from a thousand up to the cent; smaller ones to the usual significant digits."""
    if isinstance(data, dict):
        return {k: _rounded(v) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return [_rounded(v) for v in data]
    if isinstance(data, float) and abs(data) >= 1000:
        return round(data, 2)
    return tools.clean(data)


# --- reading the arguments --------------------------------------------------------------------


def _plain(text: str) -> str:
    """Lower case, single spaces and simple hyphens, so "treasuries 7-10 YEAR" finds its row."""
    return " ".join(text.casefold().replace("–", "-").replace("−", "-").split())


def _held(screen: desk.Screen, text: str) -> holdings.Row:
    """The holding with this id or name. An unknown one is an error that helps the next try."""
    wanted = _plain(text)
    for row in screen.book.rows:
        if wanted in (row.id, _plain(row.name)):
            return row
    for holding, name, *_ in holdings.HOLDINGS.values():
        if wanted in (holding, _plain(name)):
            raise ToolError(f"{name} is not held in the portfolio on screen")
    names = {_plain(r.name): r.name for r in screen.book.rows}
    ids = {r.id: r.name for r in screen.book.rows}
    close = difflib.get_close_matches(wanted, [*names, *ids])
    if close:
        found = dict.fromkeys((names | ids)[c] for c in close)
        raise ToolError(f"no holding has that name. The closest: {', '.join(found)}")
    raise ToolError(f"no holding has that name. Holdings: {', '.join(names.values())}")


def _whole(label: str, number: float, most: int) -> int:
    """A whole number from 1 to `most`. JSON has one number type, so 3.0 is accepted as 3."""
    if number != int(number) or not 1 <= number <= most:
        raise ToolError(f"{label} must be a whole number from 1 to {most}")
    return int(number)


# --- holdings ---------------------------------------------------------------------------------


def _day(screen: desk.Screen) -> dict[str, float]:
    """Each holding's value at the close before, for the same units."""
    return {r.id: r.value for r in screen.previous.rows} if screen.previous else {}


def _day_figures(now: float, before: float | None) -> dict:
    """The change since the close before. A return on nothing, or on a debt, has no meaning."""
    return {"day_change": None if before is None else now - before,
            "day_return": now / before - 1 if before and before > 0 else None}


def _terms(row: holdings.Row) -> str:
    return "invented" if any(i.kind == "assumed" for i in row.valuation.inputs) else "real"


def _all_terms(rows: Iterable[holdings.Row]) -> str:
    """For a group: one class can hold a listed fund beside buildings on invented terms."""
    found = {_terms(r) for r in rows}
    return found.pop() if len(found) == 1 else "part invented"


def _group(name: str, rows: list[holdings.Row], before: dict[str, float], total: float) -> dict:
    """One line for several holdings, so that no sum is left to the model."""
    value = sum(r.value for r in rows)
    earlier = sum(before[r.id] for r in rows) if before else None
    return {"name": name, "holdings": len(rows), "value": value, "weight": value / total,
            **_day_figures(value, earlier)}


def _groups(rows: list[holdings.Row], before: dict[str, float], total: float,
            label: Callable[[holdings.Row], str]) -> list[dict]:
    """The rows gathered under a label, in the order the labels first appear."""
    found: dict[str, list[holdings.Row]] = {}
    for row in rows:
        found.setdefault(label(row), []).append(row)
    return [_group(name, some, before, total) for name, some in found.items()]


def _without_return(groups: list[dict]) -> list[dict]:
    """A return says something about an asset class, but little about a valuation method."""
    return [{k: v for k, v in g.items() if k != "day_return"} for g in groups]


def get_holdings(t: DeskTools, asset_class: str | None = None) -> dict:
    screen, before = t.screen, _day(t.screen)
    total = screen.book.total
    everything = list(screen.book.rows)
    rows = [r for r in everything if asset_class in (None, r.asset_class)]
    if not rows:
        raise ToolError(f"nothing is held in {asset_class}")
    lines = []
    for r in sorted(rows, key=lambda r: -r.value):
        line = {"name": r.name, "asset_class": r.asset_class, "value": r.value,
                "weight": r.weight, **_day_figures(r.value, before.get(r.id)), "terms": _terms(r)}
        if asset_class:  # on every row of the whole list, the method makes the result too long
            line["method"] = r.valuation.method
        lines.append(line)
    return {
        "portfolio": _group("Whole portfolio", everything, before, total),
        "holdings": lines,
        "by_class": [g | {"terms": _all_terms(r for r in rows if r.asset_class == g["name"])}
                     for g in _groups(rows, before, total, lambda r: r.asset_class)],
        "by_terms": _without_return(_groups(rows, before, total, _terms)),
        "by_method": _without_return(
            _groups(rows, before, total, lambda r: r.valuation.method)),
        "by_confidence": _without_return(
            _groups(rows, before, total, lambda r: r.valuation.confidence)),
        "period": _period(screen),
        "adds_up": "each of the four by_ lists sums to the holdings listed; portfolio is the "
                   "whole, and weights are shares of it",
        "note": "largest value first. Ask for one asset class to see each holding's method. The "
                "day change is about prices only: units held now, against the close before. "
                "Terms are invented where any input is our assumption",
    }


def _period(screen: desk.Screen) -> dict:
    return {"date": str(screen.market.day),
            "day_change_since": str(screen.compared_with) if screen.previous else None}


def get_valuation(t: DeskTools, holding: str) -> dict:
    screen = t.screen
    row = _held(screen, holding)
    v = row.valuation
    return {
        "name": row.name, "asset_class": row.asset_class, "method": v.method,
        "confidence": v.confidence, "terms": _terms(row),
        "value": row.value, "weight": row.weight,
        **_day_figures(row.value, _day(screen).get(row.id)),
        "units": row.units, "unit_value": v.amount,
        "exposure": row.exposure, "exposure_to": v.exposure_to,
        "inputs": [asdict(i) for i in v.inputs],
        "steps": list(row.steps),
        "period": _period(screen),
        "adds_up": "value is units times unit_value; steps show the whole calculation in order",
        "note": "an input marked real is a published price or level; one marked assumed is an "
                "invented term of this example portfolio",
    }


def get_exposure(t: DeskTools) -> dict:
    book = t.screen.book

    def line(name: str, rows: Iterable[holdings.Row]) -> dict:
        rows = list(rows)
        exposure = sum(r.exposure for r in rows)
        return {"name": name, "holdings": len(rows), "value": sum(r.value for r in rows),
                "exposure": exposure, "exposure_share": exposure / book.total,
                "terms": _all_terms(rows)}

    classes = dict.fromkeys(r.asset_class for r in book.rows)
    return {
        "derivatives": [line(r.name, [r]) | {"exposure_to": r.valuation.exposure_to}
                        for r in book.rows if r.asset_class == "Derivatives"],
        "by_class": [line(c, (r for r in book.rows if r.asset_class == c)) for c in classes],
        "overall": line("Whole portfolio", book.rows),
        "period": {"date": t.as_of},
        "adds_up": "by_class sums to overall; the derivatives sum to their line in by_class; "
                   "exposure_share is exposure over the value of the whole portfolio",
        "note": "terms are invented where any input is our assumption, and are then valued from "
                "real market levels. A negative exposure gains when the thing it is exposed to "
                "falls. For anything but a derivative, exposure equals value. Exposures to "
                "different things are netted in the totals, which does not mean their risks cancel",
    }


# --- headlines --------------------------------------------------------------------------------


def _read_as(reading: ranking.Reading) -> dict:
    """What the model read from a headline, in the fixed words of the driver list. The name of a
    company we have not modelled comes from the headline, so it goes in its own outside field."""
    texts, extra = [], {}
    for d in reading.drivers:
        if d.driver == "company" and d.ticker not in config.LIVE_COMPANIES:
            texts.append("A company this portfolio has not modelled: shares "
                         + ("rise" if d.direction > 0 else "fall"))
            extra["company"] = d.ticker
        else:
            texts.append(ranking._driver(d)["text"])
    return {"read_as": texts, **extra, "severity_text": ranking.SEVERITY[reading.severity]}


def _news_period(screen: desk.Screen) -> dict:
    return {"date": str(screen.market.day), "headlines_as_of": screen.news.as_of.isoformat()}


def _counts(screen: desk.Screen) -> dict:
    """The same counts as the page. Invented headlines come without any, so they are counted."""
    feed, news = screen.feed, screen.news
    counts = feed.counts or {"read": len(feed.headlines) + len(feed.no_effect),
                             "no_effect": len(feed.no_effect), "set_aside": 0}
    return {"read": counts["read"], "no_effect": counts["no_effect"],
            "set_aside": counts["set_aside"] + len(news.aside),
            "ranked": len(news.items), "on_screen": len(news.shown()),
            "on_screen_gain": sum(i.net > 0 for i in news.shown()),
            "on_screen_loss": sum(i.net < 0 for i in news.shown())}


def _invented(screen: desk.Screen) -> str:
    return (" These headlines are invented examples; none of the events happened."
            if screen.feed.source == "sample" else "")


def get_ranked_news(t: DeskTools, limit: float = config.LIVE_TOOL_EFFECTS,
                    holding: str | None = None) -> dict:
    screen = t.screen
    limit = _whole("limit", limit, config.NEWS_SHOWN)
    readings = {i.headline.id: i.headline.reading for i in screen.news.shown()}
    chosen = [(v, None) for v in t.listed]
    order = "highest score first"
    if holding is not None:
        row = _held(screen, holding)
        chosen = [(v, e) for v in t.listed for e in v["effects"] if e["id"] == row.id]
        chosen.sort(key=lambda pair: -abs(pair[1]["change"]))
        order = "largest effect on that holding first; rank is still the place in the whole list"
    rows = []
    for v, effect in chosen[:limit]:
        line = {"rank": v["rank"], "headline": v["headline"], "net_change": v["net"],
                "net_share": v["net_share"]}
        if effect:
            line["on_holding"] = _effect(screen, effect)
        # A long list gets short lines after the first few, to stay readable.
        if len(rows) < config.LIVE_TOOL_EFFECTS:
            top = v["effects"][:1]  # the largest comes first
            line |= {"source_name": v["source"], "age_hours": round(v["age_hours"], 1),
                     **_read_as(readings[v["id"]]), "gains": v["gains"], "losses": v["losses"],
                     "score": v["score"],
                     "most_affected": {"name": top[0]["name"], "change": top[0]["change"]}
                     if top else None}
        rows.append(line)
    ups = sum(e["change"] > 0 for _, e in chosen if e)
    both = {"matching_raise_it": ups, "matching_lower_it": len(chosen) - ups} if holding else {}
    return {
        "headlines": rows, "returned": len(rows), "matching": len(chosen), **both,
        "counts": _counts(screen),
        "period": _news_period(screen),
        "adds_up": "net_change is gains plus losses; score is the size of net_share, reduced "
                   "with age. The matching figures count the headlines on screen. In counts, read "
                   "is no_effect plus set_aside plus ranked. Do not add headlines together: "
                   "several can describe the same move",
        "note": f"Order: {order}. Each effect is {NOT_A_FORECAST}. Later lines are short; "
                "explain_rank gives the rest." + _invented(screen),
    }


def _effect(screen: desk.Screen, e: dict) -> dict:
    """One holding's effect, also as a return on that holding where it has a positive value."""
    value = screen.book.row(e["id"]).value
    return {"name": e["name"], "change": e["change"], "change_share": e["share"],
            "holding_return": e["change"] / value if value > 0 else None}


def _impact(screen: desk.Screen, v: dict) -> dict:
    """What one headline or shock does: the moves, the largest effects, and sums of the rest."""
    top, rest = (v["effects"][:config.LIVE_TOOL_EFFECTS], v["effects"][config.LIVE_TOOL_EFFECTS:])
    classes: dict[str, list[dict]] = {}
    for e in v["effects"]:
        classes.setdefault(holdings.HOLDINGS[e["id"]][2], []).append(e)
    sums = {name: sum(e["change"] for e in some) for name, some in classes.items()}

    def largest(way: int) -> dict | None:
        e = max(v["effects"], key=lambda e: way * e["change"], default=None)
        return {"name": e["name"], "change": e["change"]} if e and way * e["change"] > 0 else None

    return {
        "moves": [{"name": m["name"], "move": m["size"], "unit": m["unit"], "kind": m["kind"]}
                  | ({"t": m["t"]} if m["t"] is not None else {}) for m in v["moves"]],
        "net_change": v["net"], "net_share": v["net_share"],
        "gains": v["gains"], "losses": v["losses"],
        "holdings_affected": len(v["effects"]),
        "holdings_gaining": sum(e["change"] > 0 for e in v["effects"]),
        "holdings_losing": sum(e["change"] < 0 for e in v["effects"]),
        "largest_gain": largest(1), "largest_loss": largest(-1),
        "effects": [_effect(screen, e) for e in top],
        "rest": {"name": "All other affected holdings", "holdings": len(rest),
                 "change": sum(e["change"] for e in rest),
                 "change_share": sum(e["share"] for e in rest)},
        "by_class": [{"name": name, "holdings": len(classes[name]), "change": x,
                      "change_share": x / screen.book.total,
                      "terms": _all_terms(screen.book.row(e["id"]) for e in classes[name])}
                     for name, x in sorted(sums.items(), key=lambda c: -abs(c[1]))],
    }


IMPACT_ADDS_UP = ("effects plus rest equal net_change, and so do gains plus losses, and by_class; "
                  "holdings_affected is holdings_gaining plus holdings_losing; by_class covers "
                  "every affected holding of a class; "
                  "shares are of the whole portfolio, holding_return is of the holding itself. "
                  "Moves are not added together")
IMPACT_NOTE = ("a direct move is the driver itself, a measured one follows from past weekly links "
               "(t is how reliable the link is), an assumed one is our rule for buildings. A move "
               "in percent is a price change; one in points is a change in a rate or spread")


def _item_view(screen: desk.Screen, item: ranking.Item) -> dict:
    """One item as the page shows it, also for a headline below the end of the list."""
    return ranking.view(replace(screen.news, items=(item,)), screen.book)["items"][0]


def explain_rank(t: DeskTools, rank: float) -> dict:
    screen = t.screen
    if not screen.news.items:
        raise ToolError("no headline is ranked at the moment")
    last = len(screen.news.items)
    try:
        item = screen.news.items[_whole("rank", rank, last) - 1]
    except ToolError as wrong:
        past = "; no headline is ranked after that" if rank > last else ""
        raise ToolError(f"{wrong}{past}") from None
    v, reading = _item_view(screen, item), item.headline.reading
    return {
        "rank": item.rank, "ranked": len(screen.news.items),
        "headline": v["headline"], "source_name": v["source"],
        "quote": reading.quote, "reason": reading.reason,
        **_read_as(reading), "severity": reading.severity,
        **_impact(screen, v),
        "age_hours": round(v["age_hours"], 1), "half_life_hours": config.LIVE_NEWS_HALF_LIFE_HOURS,
        "freshness": v["freshness"], "score": v["score"],
        "last_change": _since_last_change(screen, item),
        "period": _news_period(screen),
        "adds_up": IMPACT_ADDS_UP + ". Score is the size of net_share times freshness, and "
                   "freshness halves every half_life_hours",
        "note": f"{IMPACT_NOTE}. The effect is {NOT_A_FORECAST}. Effects are the largest first, "
                "gains and losses mixed." + _invented(screen),
    }


def _since_last_change(screen: desk.Screen, item: ranking.Item) -> dict:
    """What the last change did to this headline, if that change is about these headlines."""
    change = screen.change
    if change is not None and change.news_after is screen.news:
        for old in change.news_before.items:
            if old.headline.id == item.headline.id:
                return {"action": change.action} | _move(old, item)
    return {"why_place": "there is no earlier order to compare with: the portfolio has not changed "
                   "since these headlines were loaded"}


def _move(old: ranking.Item, new: ranking.Item) -> dict:
    """A headline's place and net effect before and after a change. Two different whys: what
    moved its place, as the ranking gave it, and the holding that moved its effect."""
    places, because = old.rank - new.rank, new.because
    out = {"rank_before": old.rank, "rank_after": new.rank, "places_moved": abs(places),
           "direction": "up" if places > 0 else "down" if places < 0 else "same place",
           "net_before": old.net, "net_after": new.net, "net_difference": new.net - old.net,
           "why_place": "It did not change place" if not because else because.text if because.id
           else "The scores of other headlines changed, after the same edit, reset or refresh"}
    if new.net != old.net:
        cause = because if because and because.id else ranking._main_cause(old, new)
        out["main_cause"] = {"name": cause.name, "effect_before": cause.before,
                             "effect_after": cause.after,
                             "effect_difference": cause.after - cause.before}
    return out


# --- a shock ----------------------------------------------------------------------------------


def _company(text: str) -> str:
    """The ticker of a company we have modelled, from its ticker or name."""
    for ticker, name in config.LIVE_COMPANIES.items():
        if _plain(text) in (ticker.casefold(), _plain(name)):
            return ticker
    raise ToolError(f"company must be one of: {', '.join(config.LIVE_COMPANIES.values())}")


def shock_portfolio(t: DeskTools, driver: str, direction: str, severity: float,
                    company: str | None = None) -> dict:
    """The shock goes through the ranking as a stand-in headline, so it cannot be worked out in a
    different way from the headlines on screen."""
    screen = t.screen
    level = _whole("severity", severity, len(config.LIVE_SHOCK_PERCENTILES))
    if (driver == "company") != (company is not None):
        raise ToolError("give a company with the driver company, and only then")
    shock = Driver(driver, 1 if direction == "up" else -1, _company(company) if company else "")
    if not screen.shocks.days[shock.key]:
        raise ToolError("there is no price history to measure this shock from")
    reading = ranking.Reading((shock,), level, "", "", "")
    stand_in = ranking.Headline("shock", "", "", screen.news.as_of, reading)
    ranked = ranking.rank([stand_in], screen.book, screen.market, screen.shocks,
                          screen.news.as_of)
    if ranked.aside:
        raise ToolError("a holding cannot be priced after a move of this size")
    v = _item_view(screen, ranked.items[0])
    total = screen.book.total
    return {
        "name": _read_as(reading)["read_as"][0],
        "severity": level, "severity_text": ranking.SEVERITY[level],
        "days_measured": screen.shocks.days[shock.key],
        **_impact(screen, v),
        "total_before": total, "total_after": total + v["net"],
        "period": {"date": t.as_of},
        "adds_up": IMPACT_ADDS_UP + ". Total_after is total_before plus net_change",
        "note": f"{IMPACT_NOTE}. This is {NOT_A_FORECAST}. Nothing on screen was changed",
    }


# --- news search ------------------------------------------------------------------------------


def title_vectors(titles: list[str], embedder: retrieval.Embedder) -> np.ndarray:
    """One vector for each title. Those already seen are kept, because reading a day of titles
    takes seconds. The lock covers the reading too: two questions must not repeat it."""
    with _vectors_lock:
        new = [x for x in dict.fromkeys(titles) if (embedder.model, x) not in _vectors]
        if new:
            found = embedder.passages(new)
            _vectors.update({(embedder.model, x): v for x, v in zip(new, found, strict=True)})
        out = np.array([_vectors[embedder.model, x] for x in titles])
        while len(_vectors) > VECTORS_KEPT:
            _vectors.popitem(last=False)  # the oldest
        return out


def search_news(t: DeskTools, query: str) -> dict:
    screen, query = t.screen, query.strip()
    if not query:
        raise ToolError("query is empty")
    if len(query) > config.RAG_MAX_QUERY_CHARS:
        raise ToolError(f"query is longer than {config.RAG_MAX_QUERY_CHARS} characters")
    found = [*screen.feed.headlines, *screen.feed.no_effect]
    if not found:
        raise ToolError("no headline has been read yet")
    titles = [h.headline for h in found]
    scores = retrieval.BM25([retrieval.tokens(x) for x in titles]).scores(retrieval.tokens(query))
    keyword = [int(i) for i in np.argsort(-scores, kind="stable") if scores[i] > 0]
    embedder = t.embedder()
    alike = title_vectors(titles, embedder) @ embedder.query(query)
    meaning = [int(i) for i in np.argsort(-alike, kind="stable")]
    best = retrieval.rrf([keyword, meaning])[0][:config.LIVE_SEARCH_TOP_K]
    ranked = {i.headline.id: i for i in screen.news.items}
    note = ("Closest first, by shared words and by meaning; a result can still be about something "
            "else, so read it before using it.")
    if not keyword:
        note = "No headline shares a word with the query; these are only the closest by meaning, " \
               "and may not be about it."
    return {
        "headlines": [_found(screen, found[i], ranked.get(found[i].id), scores[i] > 0)
                      for i in best],
        "keyword_match": bool(keyword), "headlines_with_a_shared_word": len(keyword),
        "searched": len(found),
        "period": _news_period(screen),
        "adds_up": "nothing adds up: this is a search. A rank of null means the headline is not "
                   "in the ranking, for the reason in place",
        "note": note + _invented(screen),
    }


def _found(screen: desk.Screen, h: ranking.Headline, item: ranking.Item | None,
           shares_a_word: bool) -> dict:
    if item:
        place = "on screen" if item.rank <= config.NEWS_SHOWN else "ranked below the list on screen"
    elif h.id in screen.news.aside:
        place = "set aside: a holding could not be priced after its move"
    else:
        place = "read, but no market effect"
    age = max((screen.news.as_of - h.published).total_seconds() / 3600, 0.0)
    return {"headline": h.headline, "source_name": h.source, "age_hours": round(age, 1),
            **_read_as(h.reading), "rank": item.rank if item else None, "place": place,
            "net_change": item.net if item else None, "shares_a_word": shares_a_word}


# --- the last change --------------------------------------------------------------------------


def get_last_change(t: DeskTools) -> dict:
    screen, change = t.screen, t.screen.change
    if change is None:
        raise ToolError("nothing has been changed since the dashboard opened")
    before, after = ({r.id: r for r in b.rows} for b in (change.before, change.after))
    rows = []
    for h in before | after:
        old, new = ((b[h].value, b[h].weight) if h in b else (0.0, 0.0) for b in (before, after))
        if abs(new[0] - old[0]) > config.LIVE_BOOK_TOLERANCE:
            rows.append({"name": holdings.HOLDINGS[h][1],
                         "asset_class": holdings.HOLDINGS[h][2],
                         "terms": _terms((after if h in after else before)[h]),
                         "value_before": old[0], "value_after": new[0],
                         "value_change": new[0] - old[0], "weight_before": old[1],
                         "weight_after": new[1], "weight_change": new[1] - old[1]})
    rows.sort(key=lambda r: -abs(r["value_change"]))
    top, rest = rows[:config.LIVE_TOOL_EFFECTS], rows[config.LIVE_TOOL_EFFECTS:]
    classes = dict.fromkeys(r["asset_class"] for r in rows)
    old_items = {i.headline.id: i for i in change.news_before.items}
    moved = [i for i in change.news_after.shown() if i.previous_rank not in (None, i.rank)]
    left = [i for i in change.news_after.items[config.NEWS_SHOWN:]
            if i.previous_rank and i.previous_rank <= config.NEWS_SHOWN]
    difference = change.after.total - change.before.total
    if abs(difference) <= config.LIVE_BOOK_TOLERANCE:
        difference = 0.0  # an edit is paid from cash; what is left is rounding
    # At the same prices, a value can only change because units were bought or sold. An edit is
    # paid from cash. A reset puts the starting units back and pays for nothing.
    if change.before.market is not change.after.market:
        note = "Prices moved, so values changed; units may have changed as well."
    elif difference:
        note = ("The starting units were put back at the same prices, and nothing was paid for, so "
                "the total changed. That is not a gain or a loss from the market.")
    else:
        note = ("These holdings were bought or sold at the same prices, paid from or into cash. A "
                "value_change here is a trade, not a gain or a loss.")
    note += (" For a headline, why_place says why it changed place, and main_cause names the "
             "holding that did most to move its effect the way it went.")
    if change.news_after is not screen.news:
        note += " The headlines were refreshed after this change, so these ranks are the ones " \
                "from the time of the change, not the ones on screen now."
    return {
        "action": change.action,
        "total_before": change.before.total, "total_after": change.after.total,
        "value_change": difference,
        "holdings_changed": len(rows), "holdings": top,
        "rest": _summed("All other changed holdings", rest),
        "by_class": [_summed(c, [r for r in rows if r["asset_class"] == c]) for c in classes],
        "headlines_moved": len(moved), "headlines_left_the_screen": len(left),
        "headlines": [{"headline": i.headline.headline} | _move(old_items[i.headline.id], i)
                      for i in moved[:config.LIVE_TOOL_EFFECTS]],
        "period": _news_period(screen),
        "adds_up": "holdings plus rest equal the change in the total, and so does by_class; "
                   "each change is after less before",
        "note": note + _invented(screen),
    }


def _summed(name: str, rows: list[dict]) -> dict:
    return {"name": name, "holdings": len(rows),
            "value_change": sum(r["value_change"] for r in rows),
            "weight_change": sum(r["weight_change"] for r in rows)}


# --- the list the model reads -----------------------------------------------------------------

HOLDING = {"type": "string", "description": "a holding's name as shown, such as Gold"}

TOOLS = (
    Tool(
        "get_holdings",
        "What is held now: every holding's value, weight and change on the day, largest first, "
        "with sums by asset class, valuation method, confidence, and real or invented terms. Use "
        "it for what do we own, how much, and what moved today. Not for how one value was worked "
        "out (get_valuation).",
        {"asset_class": {"type": "string", "enum": list(config.ASSET_CLASSES),
                         "description": "only this class; leave out for everything"}},
        (),
        "plab.holdings (Step D1)",
        get_holdings,
    ),
    Tool(
        "get_valuation",
        "How one holding is valued: method, confidence, each input with its source and whether "
        "it is real or assumed, and the calculation step by step. Use it for why is this worth "
        "that. Not for a list of holdings.",
        {"holding": HOLDING},
        ("holding",),
        "plab.valuation (Step D1)",
        get_valuation,
    ),
    Tool(
        "get_exposure",
        "Value and exposure of each derivative, and totals by asset class. Use it for hedges, "
        "options, swaps and leverage, where a small value can carry a large exposure.",
        {},
        (),
        "plab.holdings (Step D1)",
        get_exposure,
    ),
    Tool(
        "get_ranked_news",
        "The headlines on screen, in order of what each would do to this portfolio, with the net "
        "effect and the holding affected most. Give a holding to see only the headlines that "
        "move it. Not for finding a topic (search_news) or one headline's full working "
        "(explain_rank).",
        {"limit": {"type": "number",
                   "description": f"how many, up to {config.NEWS_SHOWN}; "
                                  f"{config.LIVE_TOOL_EFFECTS} if left out"},
         "holding": HOLDING},
        (),
        "plab.ranking (Step D3)",
        get_ranked_news,
    ),
    Tool(
        "explain_rank",
        "Why one headline has its rank: what was read from it, the market moves, the effect on "
        "each holding, its freshness and score, and what the last change to the portfolio did to "
        "it. Needs the rank; find it with get_ranked_news or search_news.",
        {"rank": {"type": "number", "description": "the headline's place; 1 is the top"}},
        ("rank",),
        "plab.ranking and plab.shocks (Step D3)",
        explain_rank,
    ),
    Tool(
        "shock_portfolio",
        "What a move in one market would do to this portfolio: the net, each holding and each "
        "asset class. The size is measured from past daily moves, so you choose how rare it is, "
        "not a percentage. Use it for what if questions. It is not a forecast and changes "
        "nothing.",
        {"driver": {"type": "string", "enum": [*config.LIVE_DRIVERS, "company"],
                    "description": "the market that moves; company for one company's shares"},
         "direction": {"type": "string", "enum": ["up", "down"],
                       "description": "for credit, up means spreads widen; for rates, yields "
                                      "rise"},
         "severity": {"type": "number", "description": "; ".join(
             f"{n} is {text}" for n, text in ranking.SEVERITY.items() if n)},
         "company": {"type": "string", "description": "only with the driver company: "
                     + ", ".join(config.LIVE_COMPANIES.values())}},
        ("driver", "direction", "severity"),
        "plab.shocks and plab.ranking (Step D3)",
        shock_portfolio,
    ),
    Tool(
        "search_news",
        "Find headlines on a topic among all those read in the last day, including those with no "
        "market effect. Use it for is there any news about something. Not for the most important "
        "news (get_ranked_news).",
        {"query": {"type": "string", "description": "the topic, in a few words"}},
        ("query",),
        "plab.retrieval over the headlines read (Step D5)",
        search_news,
    ),
    Tool(
        "get_last_change",
        "What the last edit, reset or price refresh did: the holdings whose value changed, before "
        "and after, and the headlines that changed place, with why. Use it for what did my change "
        "do. Not for the change on the day (get_holdings).",
        {},
        (),
        "plab.desk (Steps D2 and D3)",
        get_last_change,
    ),
    replace(
        next(tool for tool in tools.TOOLS if tool.name == "search_docs"),
        description="Passages from the project's method documents for how or why something is "
        "done: how a holding is valued in general, how shocks are measured, how the ranking "
        "works, and its limits. Not for figures about this portfolio: those come from the other "
        "tools.",
    ),
)
