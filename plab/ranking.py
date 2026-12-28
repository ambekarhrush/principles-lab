"""From a headline's record to its place in the ranking (P14, P16, Step D3).

    record (drivers, direction, severity)  ->  market moves        plab.shocks
    market moves  ->  every holding valued again, less its value now  =  the effect
    size of the net effect / portfolio x freshness                    =  the score

Nothing here calls a model or reads a clock: the same headlines, portfolio and time always give
the same order. A score is not a forecast; it asks what a move of this size has typically meant.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from datetime import datetime

from plab import config, holdings, shocks
from plab.shocks import Driver, Move, Shocks
from plab.valuation import Market

SEVERITY = {0: "no market effect"} | {
    n: "a typical day" if p == 0.5 else f"a 1-in-{round(1 / (1 - p))} day"
    for n, p in enumerate(config.LIVE_SHOCK_PERCENTILES, start=1)
}


@dataclass(frozen=True)
class Reading:
    """What was read from one headline. In Step D4 a model fills this in."""

    drivers: tuple[Driver, ...]
    severity: int
    quote: str  # the exact words of the headline that support it
    reason: str
    read_by: str


@dataclass(frozen=True)
class Headline:
    id: str
    headline: str
    source: str
    published: datetime
    reading: Reading
    invented: bool = False
    url: str = ""
    also: int = 0  # how many other sources carried the same story


@dataclass(frozen=True)
class Feed:
    """The headlines on screen, and what the page says about where they came from."""

    headlines: tuple[Headline, ...]
    as_of: datetime  # ages are measured from here
    source: str  # "live" or "sample"
    label: str
    note: str
    counts: dict[str, int] | None = None  # read, no_effect, set_aside
    credit: dict[str, str] | None = None  # text, url
    no_effect: tuple[Headline, ...] = ()  # read, but severity 0: not ranked, only searched


@dataclass(frozen=True)
class Because:
    """Why a headline changed place: the holding whose effect changed most, or none."""

    id: str | None
    name: str | None
    before: float
    after: float
    text: str


@dataclass(frozen=True)
class Item:
    headline: Headline
    moves: dict[str, Move]
    effects: dict[str, float]  # holding: change in dollars, without effects too small to list
    net: float
    gains: float
    losses: float
    freshness: float
    score: float
    rank: int = 0
    previous_rank: int | None = None
    because: Because | None = None


@dataclass(frozen=True)
class Ranking:
    items: tuple[Item, ...]  # in rank order
    as_of: datetime  # ages are measured from here
    used: frozenset[str] = frozenset()  # the market inputs these holdings are valued on
    aside: tuple[str, ...] = ()  # ids of headlines whose move no price could take

    def moved(self) -> int:
        return sum(i.previous_rank not in (None, i.rank) for i in self.shown())

    def shown(self) -> tuple[Item, ...]:
        return self.items[:config.NEWS_SHOWN]


def check_reading(h: Headline) -> None:
    """Refuse a record that breaks the rules, whoever or whatever wrote it (P16)."""
    r = h.reading
    if type(r.severity) is not int or r.severity not in SEVERITY:
        raise ValueError(f"severity must be 0 to 3, not {r.severity!r}")
    # Whole words only: "yields surg" is in "yields surge", but nobody wrote it.
    if not r.quote.strip() or not re.search(rf"(?<!\w){re.escape(r.quote)}(?!\w)", h.headline):
        raise ValueError("the quoted words must appear in the headline word for word")
    for d in r.drivers:
        if d.driver not in (*config.LIVE_DRIVERS, "company") or d.direction not in (1, -1):
            raise ValueError(f"not a driver and a direction: {d}")
    names = [d.key for d in r.drivers]
    if len(names) > config.LIVE_MAX_DRIVERS or len(set(names)) < len(names):
        raise ValueError(f"a headline moves at most {config.LIVE_MAX_DRIVERS} different drivers")
    if r.severity and not names:
        raise ValueError("a headline with a market effect needs a driver")


def effects(book: holdings.Book, now: Market, drivers: tuple[Driver, ...],
            moved: dict[str, Move]) -> dict[str, float]:
    """The change in each holding's value if the market moved like this."""
    if not moved:
        return {}
    units = {r.id: r.units for r in book.rows}
    after = {r.id: r.value for r in holdings.value_book(units, shocks.apply(now, moved)).rows}
    changes = {r.id: after[r.id] - r.value for r in book.rows}
    if any(d.driver == "property" for d in drivers):
        # Property shares already react to rates, so buildings take half their move and no more.
        share = moved[config.LIVE_DRIVERS["property"][1]].size * config.LIVE_PROPERTY_PASS_THROUGH
        changes |= {r.id: r.value * share for r in book.rows
                    if holdings.HOLDINGS[r.id][4] == "property"}
    return {h: x for h, x in changes.items() if abs(x) >= config.LIVE_EFFECT_MIN}


def rank(headlines: Iterable[Headline], book: holdings.Book, now: Market, measured: Shocks,
         as_of: datetime, previous: Ranking | None = None) -> Ranking:
    # Headlines with the same record share one repricing.
    done: dict[tuple, tuple[dict, dict] | None] = {}
    items, aside = [], []
    for h in headlines:
        r = h.reading
        key = (r.drivers, r.severity)
        if key not in done:
            moved = shocks.moves(measured, r.drivers, r.severity)
            try:
                done[key] = moved, effects(book, now, r.drivers, moved)
            except ValueError:  # one extreme story must not stop the others or an edit
                done[key] = None
        if done[key] is None:
            aside.append(h.id)
            continue
        moved, changes = done[key]
        gains = sum(x for x in changes.values() if x > 0)
        losses = sum(x for x in changes.values() if x < 0)
        age = max((as_of - h.published).total_seconds() / 3600, 0.0)
        freshness = 0.5 ** (age / config.LIVE_NEWS_HALF_LIFE_HOURS)
        net = gains + losses
        items.append(Item(h, moved, changes, net, gains, losses, freshness,
                          abs(net) / book.total * freshness))
    items.sort(key=_order)
    before = {i.headline.id: i for i in previous.items} if previous else {}
    return Ranking(tuple(_placed(i, n, before.get(i.headline.id), items)
                         for n, i in enumerate(items, start=1)), as_of,
                   _inputs(book, now), tuple(aside))


def _order(i: Item) -> tuple:
    return -i.score, -i.headline.published.timestamp(), i.headline.id


def _placed(item: Item, place: int, before: Item | None, items: list[Item]) -> Item:
    """The item with its rank, its earlier rank, and what moved it."""
    if before is None:
        return replace(item, rank=place)
    because = None
    if before.rank != place:
        # Its own effect is the reason only if its score went the same way as its place, and if
        # it would stand somewhere else with its old score. Otherwise the others moved it.
        same = _order(replace(item, score=before.score))
        anyway = place == 1 + sum(_order(i) < same for i in items if i is not item)
        agrees = (item.score > before.score) == (place < before.rank)
        if anyway or not agrees or item.net == before.net:
            because = Because(None, None, before.net, item.net, "Moved because other headlines did")
        else:
            because = _main_cause(before, item)
    return replace(item, rank=place, previous_rank=before.rank, because=because)


def _main_cause(before: Item, after: Item) -> Because:
    """The holding that did most to push the net effect the way it went."""
    way = 1 if after.net > before.net else -1
    top = max(sorted(before.effects.keys() | after.effects.keys()),
              key=lambda h: way * (after.effects.get(h, 0.0) - before.effects.get(h, 0.0)))
    name, old, new = (holdings.HOLDINGS[top][1], before.effects.get(top, 0.0),
                      after.effects.get(top, 0.0))
    shown = _short(old), _short(new)
    if shown[0] == shown[1]:  # a change too small to see in short amounts
        shown = f"{_sign(old)}${abs(old):,.0f}", f"{_sign(new)}${abs(new):,.0f}"
    return Because(top, name, old, new, f"{name}: {shown[0]} → {shown[1]}")


def _sign(x: float) -> str:
    return "−" if x < 0 else "+" if x > 0 else ""


def _short(x: float) -> str:
    sign, x = _sign(x), abs(x)
    if x >= 999_500:
        return f"{sign}${x / 1e6:.2f}m"
    if x >= 999.5:
        return f"{sign}${x / 1e3:.{1 if x < 9_950 else 0}f}k"
    return f"{sign}${x:.0f}"


# --- what the page shows ----------------------------------------


def _names() -> dict[str, str]:
    listed = {h[5]["ticker"]: h[1] for h in holdings.HOLDINGS.values() if h[4] == "market"}
    return listed | config.LIVE_LEVEL_NAMES


class _Watched(dict):
    """A table that remembers which of its entries were read."""

    def __init__(self, table: dict[str, float], seen: set[str]):
        super().__init__(table)
        self.seen = seen

    def get(self, key, default=None):
        self.seen.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.seen.add(key)
        return super().__getitem__(key)


def _inputs(book: holdings.Book, now: Market) -> frozenset[str]:
    """The market inputs these holdings are valued on, seen by valuing them on watched tables.

    A list kept by hand would miss an input as soon as a contract changed.
    """
    seen: set[str] = set()
    watched = replace(now, close=_Watched(now.close, seen), adjusted=_Watched(now.adjusted, seen),
                      levels=_Watched(now.levels, seen))
    holdings.value_book({r.id: r.units for r in book.rows}, watched)
    if shocks.INDEX_LEVEL in seen:
        seen.add(shocks.INDEX_FUND)  # the level moves with its fund
    return frozenset(seen)


def _driver(d: Driver) -> dict:
    up = d.direction > 0
    if d.driver == "company":
        name = config.LIVE_COMPANIES.get(d.ticker, d.ticker)
        text = f"{name} shares {'rise' if up else 'fall'}"
    else:
        name, _, rises, falls = config.LIVE_DRIVERS[d.driver]
        text = rises if up else falls
    return {"driver": d.driver, "name": name, "direction": "up" if up else "down", "text": text}


def _move(m: Move, names: dict[str, str]) -> dict:
    return {"input": m.input, "name": names.get(m.input, m.input), "size": m.size,
            "unit": "percent" if shocks.is_ratio(m.input) else "points", "kind": m.kind,
            "t": m.link.t if m.link else None, "weeks": m.link.weeks if m.link else None}


def view(ranked: Ranking, book: holdings.Book) -> dict:
    names, used = _names(), ranked.used
    buildings = any(holdings.HOLDINGS[r.id][4] == "property" for r in book.rows)
    items = []
    for i in ranked.shown():
        h, r = i.headline, i.headline.reading
        moves = [m for m in i.moves.values() if m.kind == "direct" or m.input in used]
        moves.sort(key=lambda m: m.kind != "direct")  # stable: the driver first
        shown = [_move(m, names) for m in moves]
        if buildings and i.moves and any(d.driver == "property" for d in r.drivers):
            shares = i.moves[config.LIVE_DRIVERS["property"][1]].size
            shown.append({"input": "buildings", "name": "Private buildings", "unit": "percent",
                          "size": shares * config.LIVE_PROPERTY_PASS_THROUGH, "kind": "assumed",
                          "t": None, "weeks": None})
        items.append({
            "id": h.id, "rank": i.rank, "previous_rank": i.previous_rank,
            "headline": h.headline, "source": h.source, "published": h.published.isoformat(),
            "age_hours": max((ranked.as_of - h.published).total_seconds() / 3600, 0.0),
            "invented": h.invented, "url": h.url or None, "also": h.also,
            "drivers": [_driver(d) for d in r.drivers],
            "severity": r.severity, "severity_text": SEVERITY[r.severity],
            "quote": r.quote, "reason": r.reason, "read_by": r.read_by,
            "net": i.net, "net_share": i.net / book.total, "gains": i.gains, "losses": i.losses,
            "freshness": i.freshness, "score": i.score,
            "moves": shown,
            "effects": [{"id": k, "name": holdings.HOLDINGS[k][1], "change": x,
                         "share": x / book.total}
                        for k, x in sorted(i.effects.items(), key=lambda e: -abs(e[1]))],
            "because": asdict(i.because) if i.because else None,
        })
    return {"as_of": ranked.as_of.isoformat(),
            "half_life_hours": config.LIVE_NEWS_HALF_LIFE_HOURS, "items": items}
