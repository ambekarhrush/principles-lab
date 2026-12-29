"""The working portfolio behind the dashboard: open, edit, refresh, reset (P13, P17, Steps D2-D3).

One `Desk` holds the units on screen and the market they are valued on. Every action is a
recorded run (`plab.runlog`), and each works on a copy: the portfolio on screen is replaced only
after the last check passes, so a refused or failed action leaves it exactly as it was.

A weight change is paid from cash or into it, so it never changes the total value. Every change
ranks the headlines again (`plab.ranking`), with the same rule: nothing is shown until checked.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import Counter, deque
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime

import pandas as pd

from plab import config, data, holdings, market, ranking, sample_news, shocks
from plab.runlog import Emit, Refused, Run, Step
from plab.valuation import Market, ValuationError, value

CASH = config.LIVE_CASH_HOLDING
log = logging.getLogger("principles_lab.desk")


class EditRefused(Refused):
    """The portfolio was left as it was. The message says why, in words for the screen."""


@dataclass(frozen=True)
class Change:
    """The last action that changed the portfolio: what it was, and what it replaced."""

    action: str
    before: holdings.Book
    after: holdings.Book
    news_before: ranking.Ranking
    news_after: ranking.Ranking


@dataclass(frozen=True)
class Screen:
    """Everything on screen at one moment. Nothing in it changes, so a question can be answered
    about it while the user goes on editing (P11)."""

    version: int
    book: holdings.Book
    market: Market
    previous: holdings.Book | None  # the same units at the close before, for the day change
    compared_with: date | None
    shocks: shocks.Shocks
    news: ranking.Ranking
    feed: ranking.Feed
    snapshot: str
    change: Change | None = None


def _money(x: float) -> str:
    return f"{'−' if x < 0 else ''}${abs(x):,.0f}"


class Desk:
    def __init__(
        self,
        load: Callable[[], market.Tables] = market.load,
        newest: Callable[[], str] = market.newest,
        fetch_quotes: Callable[[], list[dict]] = market.fetch_quotes,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = date.today,
        measure: Callable[[market.Tables], shocks.Shocks] = shocks.measure,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        saved_news: Callable[[], ranking.Feed | None] = lambda: None,
        collect_news: Callable[[Run], ranking.Feed] | None = None,
        levels_in_use: Callable[[date], pd.DataFrame | None] = lambda day: None,
        reset_reopens: bool = False,
    ):
        self._load, self._newest, self._fetch = load, newest, fetch_quotes
        self._clock, self._today, self._measure = clock, today, measure
        self._reset_reopens = reset_reopens  # a demo starts again as if just opened (P17)
        self._levels_in_use = levels_in_use  # what was known at an earlier close, if saved
        self._levels_before: tuple[tuple[str, date], pd.DataFrame] | None = None  # last ones used
        self._collect = collect_news  # reading news needs a model, so `agent/collect.py` gives it
        self.feed = self._opening_news(saved_news, now)
        self.shocks: shocks.Shocks | None = None
        self.news: ranking.Ranking | None = None
        self.change: Change | None = None
        self.runs: deque[Run] = deque(maxlen=config.LIVE_RUNS_KEPT)
        self.version = 0
        self._quotes: tuple[float, list[dict]] | None = None  # when fetched, and the rows
        self._lock = threading.RLock()  # one action at a time
        with self._run("Open the portfolio", None) as run:
            tables = self._load_step(run)
            with run.step("Set the units", "maths") as step:
                start = market.at_start(tables)
                self.start = holdings.starting_units(start)
                total = holdings.value_book(self.start, start).total
                step.check("The portfolio starts at its set size",
                           f"{_money(total)} against {_money(config.LIVE_NAV)}",
                           abs(total - config.LIVE_NAV) <= config.LIVE_BOOK_TOLERANCE)
                step.detail = (f"{len(self.start)} holdings at their target weights on "
                               f"{config.LIVE_START}")
            self._commit(run, dict(self.start), tables, market.at(tables))
            run.finish(f"{len(self.start)} holdings valued at {_money(self.book.total)}, "
                       f"{len(self.news.items)} headlines ranked")

    # --- actions -------------------------------------------------------------------------

    def set_weight(self, holding: str, weight: float, emit: Emit | None = None) -> None:
        """Set one holding's weight; 0 removes it. Cash takes the other side."""
        known = holdings.HOLDINGS.get(holding)
        name = known[1] if known else holding
        limit = config.LIVE_BOOK_TOLERANCE
        with self._run(f"Set {name} to {weight:.2%}", emit) as run:
            with run.step("Check the edit", "check") as step:
                if known is None:
                    raise EditRefused(f"{holding} is not a holding this portfolio can price")
                if holding == CASH:
                    raise EditRefused(f"{name} is the cash holding: it takes the other side of "
                                      "every edit, so change another holding instead")
                if not (math.isfinite(weight) and 0 <= weight <= 1):
                    raise EditRefused("a weight must be between 0% and 100%")
                if not weight and holding not in self.units:
                    raise EditRefused(f"{name} is not held, so there is nothing to remove")
                unit = value(*known[4:6], self.market).amount
                if weight and unit <= 0:
                    raise EditRefused(f"{name} is worth less than nothing today, so it can be "
                                      "removed but not given a weight")
                held = self.units.get(holding, 0.0) * unit
                target, cash = weight * self.book.total, self.book.row(CASH).value
                cost = target - held
                step.fact("Weight now", f"{held / self.book.total:.2%}")
                step.fact("New weight", f"{weight:.2%}")
                step.fact("Cash needed", _money(cost))
                step.fact("Cash available", _money(cash))
                # The screen shows two decimals; retyping what it shows is not a trade.
                if weight and f"{weight:.2%}" == f"{held / self.book.total:.2%}":
                    raise EditRefused(f"{name} is already at {weight:.2%}")
                if cost > cash + limit:
                    raise EditRefused(f"this needs {_money(cost)} and there is {_money(cash)} of "
                                      "cash; reduce something else first")
                step.detail = f"Needs {_money(cost)}; cash holds {_money(cash)}" if cost > 0 \
                    else f"Frees {_money(-cost)}"
            with run.step("Move the cash", "maths") as step:
                units, left = dict(self.units), cash - cost
                units[holding] = target / unit
                if not weight:
                    units.pop(holding)
                # Rounding can leave a hair above or below zero when every dollar is used.
                units[CASH] = (0.0 if abs(left) <= limit
                               else left / self.book.row(CASH).valuation.amount)
                step.detail = f"Cash {_money(cash)} → {_money(self._zero(left))}"
                step.fact(f"{name}, units", f"{self.units.get(holding, 0):,.4f} → "
                                            f"{units.get(holding, 0):,.4f}")
                step.fact("T-bills, units", f"{self.units[CASH]:,.4f} → {units[CASH]:,.4f}")
            self._commit(run, units, self.tables, self.market, (holding, target, left))
            done = (f"{name} is now {weight:.2%}; the total did not change" if weight
                    else f"{name} removed; its value moved to cash")
            run.finish(f"{done}; {self._moved()}")

    def reset(self, emit: Emit | None = None) -> None:
        with self._run("Reset to the starting portfolio", emit) as run:
            self._commit(run, dict(self.start), self.tables, self.market,
                         reopen=self._reset_reopens)
            run.finish(f"Back to the starting units, on prices for {self.market.day}; "
                       f"{self._moved()}")

    def refresh(self, emit: Emit | None = None) -> None:
        """Bring prices up to the latest quotes: one request for every ticker."""
        with self._run("Refresh prices", emit) as run:
            tables = self.tables
            if self._newest() != tables.snapshot:  # `make live` has run since we loaded
                tables = self._load_step(run)
            rows = self._quote_step(run)
            with run.step("Check them against saved closes", "check") as step:
                saved = market.at(tables)
                step.fact("Saved closes", saved.day)
                try:
                    quoted = market.with_quotes(tables, rows)
                except data.ValidationError as error:
                    raise EditRefused(str(error)) from None
                step.fact("Latest date on a quote", quoted.day)
                if quoted.market:
                    step.check(f"{quoted.traded} quotes follow our saved closes",
                               f"largest gap {quoted.largest_gap:.3%}, limit "
                               f"{config.LIVE_QUOTES_TOLERANCE:.1%}",
                               quoted.largest_gap <= config.LIVE_QUOTES_TOLERANCE)
                    step.detail = f"{quoted.traded} of {len(rows)} tickers have traded"
                else:
                    step.detail = f"No ticker has traded since the close of {saved.day}"
            if quoted.market or tables is not self.tables:
                self._commit(run, dict(self.units), tables, quoted.market or saved)
                run.finish(f"Portfolio valued on prices for {self.market.day}; {self._moved()}")
            else:
                run.finish("No newer prices: nothing has traded on the date of the quotes. "
                           f"Prices on screen are from {self.market.day}"
                           if quoted.day > self.market.day else
                           f"No newer prices. Prices on screen are from {self.market.day}")

    def refresh_news(self, emit: Emit | None = None) -> None:
        """Fetch and read new headlines, then rank them. The portfolio and prices do not change."""
        with self._run("Refresh the news", emit) as run:
            if self._collect is None:
                raise EditRefused("this server was started without a news reader")
            feed = self._collect(run)
            # No earlier order is passed: ages and stories changed too, so a move would not say
            # anything about the portfolio.
            measured, news = self._rank(run, self.tables, self.book, self.market, feed, None)
            self.feed, self.shocks, self.news = feed, measured, news
            self._show()
            run.finish(f"{len(news.shown())} headlines ranked")

    def perform(self, action: Callable[[Emit | None], None], emit: Emit | None = None) -> dict:
        """Run one action and return its own record with the portfolio it left behind. Both are
        taken before another action can start, so they always belong together."""
        with self._lock:
            try:
                action(emit)
            except Refused:
                pass  # the record says so, and why
            except Exception:
                log.exception("dashboard action failed")  # the detail stays in the server's log
            return self.latest()

    def latest(self) -> dict:
        """The last finished action and the screen it left. Both were stored together, so this
        never waits for an action that is still running, such as a minute of reading news."""
        s, run = self._finished
        f, counts = s.feed, s.feed.counts
        if counts is not None:
            counts = counts | {"listed": len(s.news.shown()),
                               "set_aside": counts["set_aside"] + len(s.news.aside)}
        news = ranking.view(s.news, s.book) | {
            "source": f.source, "label": f.label, "note": f.note, "counts": counts,
            "credit": f.credit}
        return {"run": run.record(), "portfolio": self.view(s), "news": news}

    @staticmethod
    def _opening_news(saved_news: Callable[[], ranking.Feed | None],
                      now: Callable[[], datetime]) -> ranking.Feed:
        """The last headlines read, or invented ones if there are none or they cannot be used."""
        invented = sample_news.feed(now())
        try:
            return saved_news() or invented
        except Refused as error:
            log.warning("saved headlines not used: %s", error)
            return replace(invented, note=f"{error} {invented.note}")

    # --- shared steps ----------------------------------------------------------------------

    @contextmanager
    def _run(self, action: str, emit: Emit | None):
        with self._lock:
            run = Run(action, emit)
            self.runs.append(run)
            try:
                yield run
            except Refused as error:
                run.refuse(str(error))
                raise
            finally:
                run.close()
                if hasattr(self, "screen"):  # not if the desk could not be opened
                    self._finished = self.screen, run

    @staticmethod
    def _zero(x: float) -> float:
        return 0.0 if abs(x) <= config.LIVE_BOOK_TOLERANCE else x

    def _moved(self) -> str:
        n = self.news.moved()
        return f"{n} headline{'' if n == 1 else 's'} changed place"

    def _load_step(self, run: Run) -> market.Tables:
        with run.step("Load saved market data", "data") as step:
            try:
                tables = self._load()
            except data.ValidationError as error:
                raise EditRefused(str(error)) from None
            now = market.at(tables)
            step.detail = f"Prices to {now.day}, {len(now.close)} tickers"
            step.fact("Snapshot (hash of the contents)", tables.snapshot)
            for series, name in config.LIVE_LEVEL_NAMES.items():
                step.fact(name, f"as of {now.dates[series]}")
        return tables

    def _quote_step(self, run: Run) -> list[dict]:
        """Fetch quotes, or reuse the last ones if they are under a minute old."""
        age = None if self._quotes is None else self._clock() - self._quotes[0]
        if age is not None and age < config.LIVE_QUOTES_MIN_SECONDS:
            with run.step("Reuse the last quotes", "data") as step:
                step.detail = f"Fetched {age:.0f} seconds ago; no new request"
            return self._quotes[1]
        with run.step("Fetch quotes", "data") as step:
            try:
                rows = self._fetch()
            except data.DownloadError as error:
                reason = str(error).rstrip(".")
                raise EditRefused(f"{reason}. The prices on screen are unchanged") from None
            self._quotes = (self._clock(), rows)
            step.detail = f"1 request, {len(rows)} tickers"
            step.fact("Source", "Tiingo IEX quotes")
        return rows

    def _commit(self, run: Run, units: dict[str, float], tables: market.Tables, now: Market,
                edit: tuple[str, float, float] | None = None, reopen: bool = False) -> None:
        """Reprice, check, and only then replace the portfolio on screen. `edit` is the holding
        changed, the value it should have, and the cash that should be left. `reopen` forgets what
        was on screen before, so nothing is shown as changed."""
        with run.step("Reprice the portfolio", "maths") as step:
            earlier = tables.close.index[tables.close.index < str(now.day)]
            try:
                book = holdings.value_book(units, now)
                # The same units at the close before, so the day change leaves out any edit.
                previous = self._close_before(tables, earlier[-1].date())
                before = (holdings.value_book(units, previous)
                          if previous.day >= config.LIVE_START else None)
            except ValuationError as error:
                raise EditRefused(str(error)) from None
            step.detail = f"{len(book.rows)} holdings = {_money(book.total)}"
            for method, count in Counter(r.valuation.method for r in book.rows).most_common():
                worth = sum(r.value for r in book.rows if r.valuation.method == method)
                step.fact(method, f"{count} holding{'s' if count > 1 else ''}, {_money(worth)}")
        with run.step("Check the result", "check") as step:
            self._check(step, book, now, edit)
            self._all_passed(step)
        measured, news = self._rank(run, tables, book, now, self.feed,
                                    None if reopen else self.news)
        if reopen or self.news is None:  # when opening there was nothing before
            self.change = None
        else:
            self.change = Change(run.action, self.book, book, self.news, news)
        self.units, self.tables, self.market = units, tables, now
        self.book, self.before, self.compared_with = book, before, previous.day if before else None
        self.shocks, self.news = measured, news
        self.version += 1
        self._show()

    def _close_before(self, tables: market.Tables, day: date) -> Market:
        """The market at an earlier close, on the levels in use at the time. A level published
        since then therefore counts in today's change, and the daily changes add up (P13). Read
        from disk once for each download, so an edit does not wait for it."""
        key = tables.snapshot, day
        if self._levels_before is None or self._levels_before[0] != key:
            levels = self._levels_in_use(day)
            if levels is None:
                levels = tables.levels
            else:  # a series that download lacks comes from the latest one
                missing = tables.levels[~tables.levels["series"].isin(levels["series"])]
                if len(missing):
                    levels = pd.concat([levels, missing], ignore_index=True)
            self._levels_before = key, levels
        return market.at(replace(tables, levels=self._levels_before[1]), day)

    def _show(self) -> None:
        """Keep what is on screen as one object. It is replaced whole, so it can be read without
        waiting for an action that is still running."""
        self.screen = Screen(self.version, self.book, self.market, self.before, self.compared_with,
                             self.shocks, self.news, self.feed, self.tables.snapshot, self.change)

    @staticmethod
    def _all_passed(step: Step) -> None:
        failed = [c["name"] for c in step.checks if not c["passed"]]
        if failed:
            raise EditRefused(f"a check failed ({'; '.join(failed)}), so nothing was changed")
        step.detail = f"{len(step.checks)} of {len(step.checks)} passed"

    def _rank(self, run: Run, tables: market.Tables, book: holdings.Book, now: Market,
              feed: ranking.Feed, previous: ranking.Ranking | None,
              ) -> tuple[shocks.Shocks, ranking.Ranking]:
        """Order the headlines by what each would do to this portfolio (P14, P15)."""
        with run.step("Check the records", "check") as step:
            broken = []
            for h in feed.headlines:
                try:
                    ranking.check_reading(h)
                except ValueError as error:
                    broken.append(f"{h.id}: {error}")
            step.check("Every record follows the rules and quotes its headline",
                       "; ".join(broken) or f"{len(feed.headlines)} records", not broken)
            self._all_passed(step)
        measured = self.shocks
        if measured is None or measured.snapshot != tables.snapshot:
            with run.step("Measure the shocks", "maths") as step:
                measured = self._measure(tables)
                links = [k for found in measured.links.values() for k in found.values()]
                step.detail = f"{len(measured.sizes)} drivers, from saved history"
                step.fact("Size of a move", f"daily moves, up to {config.LIVE_SHOCK_YEARS} years")
                step.fact("Shortest history", f"{min(measured.days.values()):,} days")
                step.fact("Links measured", f"{len(links):,}, over {config.LIVE_LINK_WEEKS} weeks")
                step.fact("Reliable enough to use", f"{sum(k.reliable for k in links):,}")
        with run.step("Rank the headlines", "maths") as step:
            news = ranking.rank(feed.headlines, book, now, measured, feed.as_of, previous)
            step.detail = f"{len(news.items)} headlines, each against {len(book.rows)} holdings"
            step.fact("Score", "net change ÷ portfolio × freshness")
            if news.aside:
                step.fact("Set aside, no price could take the move", len(news.aside))
            if previous:
                step.fact("Changed place", str(news.moved()))
        with run.step("Check the ranking", "check") as step:
            self._check_news(step, news, book)
            self._all_passed(step)
        return measured, news

    @staticmethod
    def _check_news(step: Step, news: ranking.Ranking, book: holdings.Book) -> None:
        # A listed holding must change by its value × its ticker's move: no valuation engine.
        gap, count = 0.0, 0
        for item in news.items:
            for r in book.rows:
                _, _, _, _, method, terms = holdings.HOLDINGS[r.id][:6]
                if method == "market":
                    move = item.moves.get(terms["ticker"])
                    expected = r.value * move.size if move else 0.0
                    gap = max(gap, abs(item.effects.get(r.id, 0.0) - expected))
                    count += 1
        # Effects under this size are left out of the list, so a gap can be as large as that.
        step.check("Listed holdings change by value × move",
                   f"{count} recomputed, largest difference ${gap:,.2f}",
                   gap <= config.LIVE_EFFECT_MIN)
        # Worked out again from the listed effects and the values on screen.
        total = sum(r.value for r in book.rows)
        again = [abs(sum(i.effects.values())) / total * 2 ** (
                 -max((news.as_of - i.headline.published).total_seconds(), 0)
                 / 3600 / config.LIVE_NEWS_HALF_LIFE_HOURS) for i in news.items]
        gap = max((abs(a - i.score) * total
                   for a, i in zip(again, news.items, strict=True)), default=0.0)
        falling = all(a >= b - config.LIVE_BOOK_TOLERANCE / total
                      for a, b in zip(again, again[1:], strict=False))
        step.check("Scores and order are right when worked out again",
                   f"{max(again, default=0):.2%} down to {min(again, default=0):.2%}, "
                   f"largest difference ${gap:,.4f}",
                   falling and gap <= config.LIVE_BOOK_TOLERANCE)

    def _check(self, step: Step, book: holdings.Book, now: Market, edit) -> None:
        """Compare the repriced portfolio with figures worked out another way."""
        limit = config.LIVE_BOOK_TOLERANCE
        values = {r.id: r.value for r in book.rows}
        # Straight from the price table, without the valuation engine.
        listed = [(r, holdings.HOLDINGS[r.id][5]["ticker"]) for r in book.rows
                  if holdings.HOLDINGS[r.id][4] == "market"]
        gap = max((abs(r.units * now.close[t] * now.splits.get(t, 1.0)
                       * now.dividends.get(t, 1.0) - r.value)
                   for r, t in listed), default=0.0)
        step.check("Listed holdings equal units × price",
                   f"{len(listed)} recomputed, largest difference ${gap:,.4f}", gap <= limit)
        step.check("Cash is not negative", _money(values[CASH]), values[CASH] >= 0)
        if edit is None:
            return
        holding, target, left = edit
        gap = abs(values.get(holding, 0.0) - target)
        step.check("The holding has the value asked for", f"difference ${gap:,.4f}", gap <= limit)
        gap = abs(values[CASH] - left)
        step.check("Cash moved by the cost of the edit", f"difference ${gap:,.4f}", gap <= limit)
        gap = abs(book.total - self.book.total)
        step.check("The total did not change", f"difference ${gap:,.4f}", gap <= limit)
        others = [r for r in self.book.rows if r.id not in (holding, CASH)]
        gap = max((abs(values.get(r.id, 0.0) - r.value) for r in others), default=0.0)
        step.check("No other holding changed value",
                   f"{len(others)} compared, largest difference ${gap:,.4f}", gap <= limit)

    # --- what the page shows ------------------------------------------------------------------

    def view(self, screen: Screen | None = None) -> dict:
        s = screen or self.screen
        before = {r.id: r.value for r in s.previous.rows} if s.previous else {}
        rows = [self._row(r, before.get(r.id)) for r in s.book.rows]
        change = s.book.total - s.previous.total if s.previous else None
        marked = sum(r["value"] for r in rows if r["confidence"] == "high")
        held = {r.id for r in s.book.rows}
        return {
            "version": s.version,
            "as_of": str(s.market.day),
            "compared_with": str(s.compared_with) if s.previous else None,
            "snapshot": s.snapshot,
            "total": s.book.total,
            "day_change": change,
            "day_return": change / s.previous.total if s.previous else None,
            "cash": s.book.row(CASH).value,
            "market_priced": marked / s.book.total,
            "classes": [c for c in s.book.by_class() if c["value"]],
            "rows": rows,
            "available": [{"id": h[0], "name": h[1], "asset_class": h[2]}
                          for h in holdings.HOLDINGS.values() if h[0] not in held],
            "edited": any(r["edited"] for r in rows) or held != self.start.keys(),
            "warnings": market.warnings(s.market, self._today()),
        }

    def _row(self, r: holdings.Row, before: float | None) -> dict:
        v = r.valuation
        return {
            "id": r.id, "name": r.name, "asset_class": r.asset_class, "units": r.units,
            "value": r.value, "weight": r.weight, "exposure": r.exposure,
            "exposure_to": v.exposure_to,
            "day_change": None if before is None else r.value - before,
            # A return on a contract that was worth nothing or less has no meaning.
            "day_return": r.value / before - 1 if before and before > 0 else None,
            "method": v.method, "confidence": v.confidence,
            "terms": "invented" if any(i.kind == "assumed" for i in v.inputs) else "real",
            "inputs": [asdict(i) | {"as_of": str(i.as_of) if i.as_of else None}
                       for i in v.inputs],
            "steps": list(r.steps), "cash": r.id == CASH,
            # By value: an edit and its undo can leave a hair of a unit, which is not a change.
            "edited": abs((r.units - self.start.get(r.id, 0.0)) * v.amount)
                      > config.LIVE_BOOK_TOLERANCE,
        }
