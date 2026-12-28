"""From a headline to a new market: how big a shock is, and what else it moves (P15, Step D3).

    measure -> the size of a normal, a large and a rare move for each driver, and its links to
               every other market, all from saved history
    moves   -> one headline's drivers and severity, as a set of market moves
    apply   -> today's market after those moves, ready for the engine that values the portfolio

A share or index moves by a percentage; a yield, spread or volatility by points. Nothing here
knows what the portfolio holds. Buildings under a property headline are the caller's job.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from plab import config, market
from plab.valuation import Market

INDEX_LEVEL, INDEX_FUND = "SP500", "SPY"  # the level follows the fund, so it has no link itself

# Computer arithmetic keeps about 16 digits. Variation smaller than this share of a series' own
# squared size is rounding, not movement. It is not a modelling choice, so it is not in config.
ROUNDING = 1e-20


@dataclass(frozen=True)
class Driver:
    driver: str  # a key of config.LIVE_DRIVERS, or "company"
    direction: int  # +1 up, -1 down
    ticker: str = ""  # only for "company": a key of config.LIVE_COMPANIES

    @property
    def key(self) -> str:
        """The name its size and links are stored under."""
        return self.ticker if self.driver == "company" else self.driver

    @property
    def input(self) -> str:
        """The market input that measures it: a ticker or a FRED series."""
        return self.ticker if self.driver == "company" else config.LIVE_DRIVERS[self.driver][1]


@dataclass(frozen=True)
class Link:
    slope: float  # weekly change in the market per 1.0 of the driver's change
    t: float
    weeks: int
    reliable: bool  # enough weeks and a large enough t; otherwise treated as zero


@dataclass(frozen=True)
class Move:
    input: str  # ticker or FRED series
    size: float  # 0.01 = +1% for a price or index; 0.0016 = 0.16 points for other levels
    kind: str  # "direct" (the driver itself) or "measured" (through a link)
    link: Link | None  # None when direct
    via: str  # the Driver.key it came from


@dataclass(frozen=True)
class Shocks:
    snapshot: str
    sizes: dict[str, tuple[float, float, float]]  # driver key: size at severity 1, 2, 3
    days: dict[str, int]  # driver key: number of daily moves measured
    links: dict[str, dict[str, Link]]  # driver key: market input: link


def is_ratio(input: str) -> bool:
    """True if this input moves by a percentage: every ticker, and the levels that are not rates."""
    return input not in config.LIVE_LEVELS_AT_START or input in config.LIVE_NOT_PERCENT


# --- measuring ---------------------------------------------------------------------------


def measure(tables: market.Tables) -> Shocks:
    """Every driver's sizes and links, from the saved history up to the last close.

    A driver with no history gets a size of zero and `days` of zero, so it moves nothing.
    """
    history = _history(tables)
    weekly = _weekly_changes(history)
    inputs = {key: spec[1] for key, spec in config.LIVE_DRIVERS.items()}
    inputs |= {ticker: ticker for ticker in config.LIVE_COMPANIES}
    linked = [i for i in history if i != INDEX_LEVEL and i not in config.LIVE_UNLINKED]
    sizes, days, links = {}, {}, {}
    for key, input in inputs.items():
        sizes[key], days[key] = _sizes(history[input])
        # A driver's link to itself says nothing: its own move is direct.
        # A company's news moves its own share only, so its links are not measured (P15).
        links[key] = {} if key in config.LIVE_COMPANIES else _links(
            weekly[input], weekly[[i for i in linked if i != input]])
    return Shocks(tables.snapshot, sizes, days, links)


def _history(tables: market.Tables) -> pd.DataFrame:
    """Adjusted closes and levels side by side: one row a date, one column an input.

    A date with no value stays empty. An input we have no data for is an empty column.
    """
    levels = tables.levels.pivot(index="date", columns="series", values="value")
    prices = tables.adjusted.reindex(columns=market.tickers())
    both = prices.join(levels.reindex(columns=list(config.LIVE_LEVELS_AT_START)), how="outer")
    return both.loc[:tables.adjusted.index[-1]].astype(float)


def _changes(values: pd.DataFrame | pd.Series, ratio: bool | np.ndarray) -> pd.DataFrame:
    """Each row's change from the row before: a percentage where `ratio` is true, else points."""
    before = values.shift(1)
    return (values - before) / np.where(ratio, before, 1.0)


def _sizes(values: pd.Series) -> tuple[tuple[float, float, float], int]:
    """The chosen percentiles of the absolute daily moves in the window, and how many there were.

    A move is from one published value to the next, so a day with no value is skipped rather
    than counted as a day with no move.
    """
    start = values.index[-1] - pd.DateOffset(years=config.LIVE_SHOCK_YEARS)
    daily = _changes(values.dropna(), is_ratio(str(values.name))).dropna().abs()
    daily = daily[daily.index > start]
    if daily.empty:
        return (0.0, 0.0, 0.0), 0
    small, large, rare = np.quantile(daily, config.LIVE_SHOCK_PERCENTILES)
    return (float(small), float(large), float(rare)), len(daily)


def _weekly_changes(history: pd.DataFrame) -> pd.DataFrame:
    """Changes over the last complete weeks, from each week's last value to the next week's.

    A week runs to its Friday, and is complete once that Friday is not after the last close. A
    week with no value stays empty, so the changes into and out of it are empty too: carrying
    the old value forward would invent a week in which nothing moved.
    """
    dates = history.index
    friday = dates + pd.to_timedelta((4 - dates.day_of_week) % 7, unit="D")
    last_value = history.groupby(friday).last()  # the last value present in each week
    last_friday = dates[-1] - pd.Timedelta(days=(dates[-1].weekday() - 4) % 7)
    # One more week than changes: the first is only a starting point.
    weeks = pd.date_range(end=last_friday, periods=config.LIVE_LINK_WEEKS + 1, freq="7D")
    ratio = np.array([is_ratio(i) for i in history])
    return _changes(last_value.reindex(weeks), ratio).iloc[1:]


def _links(driver: pd.Series, markets: pd.DataFrame) -> dict[str, Link]:
    """A straight-line fit, with an intercept, of each market's weekly change on the driver's.

    Every column is fitted at once, each over the weeks in which both it and the driver have a
    change. A driver or market that never varies has no slope to measure, so its link is zero.
    """
    both = markets.notna().to_numpy() & driver.notna().to_numpy()[:, None]
    weeks = both.sum(axis=0)
    x = np.where(both, driver.to_numpy()[:, None], 0.0)  # weeks not shared add nothing
    y = np.where(both, markets.to_numpy(), 0.0)
    count = np.maximum(weeks, 1)  # avoids dividing by zero; such a link is dropped below
    dx = np.where(both, x - x.sum(axis=0) / count, 0.0)  # distance from the average change
    dy = np.where(both, y - y.sum(axis=0) / count, 0.0)
    xx, yy, xy = (dx**2).sum(axis=0), (dy**2).sum(axis=0), (dx * dy).sum(axis=0)

    varies = ((weeks > 2) & (xx > ROUNDING * (x**2).sum(axis=0))
              & (yy > ROUNDING * (y**2).sum(axis=0)))
    slope = np.divide(xy, xx, out=np.zeros_like(xy), where=varies)
    errors = ((dy - slope * dx) ** 2).sum(axis=0)
    errors = np.maximum(errors, ROUNDING * yy)  # a perfect fit gets a huge t, not an infinite one
    variance = errors / np.maximum(weeks - 2, 1)  # two numbers fitted: slope and intercept
    t = np.divide(slope * np.sqrt(xx), np.sqrt(variance), out=np.zeros_like(xy), where=varies)
    reliable = (weeks >= config.LIVE_LINK_MIN_WEEKS) & (np.abs(t) >= config.LIVE_LINK_MIN_T)
    return {name: Link(float(slope[i]), float(t[i]), int(weeks[i]), bool(reliable[i]))
            for i, name in enumerate(markets)}


# --- one headline ------------------------------------------------------------------------


def moves(shocks: Shocks, drivers: tuple[Driver, ...], severity: int) -> dict[str, Move]:
    """The market moves one headline stands for.

    Each driver moves its own input by the measured size. Every other input moves through a
    reliable link; with two drivers it takes the larger of the two moves, never their sum. A
    company we have not modelled moves nothing.
    """
    _check(drivers, severity)
    if severity == 0:
        return {}
    direct: dict[str, Move] = {}
    measured: dict[str, Move] = {}
    for driver in drivers:
        if driver.driver == "company" and driver.ticker not in config.LIVE_COMPANIES:
            continue
        size = driver.direction * shocks.sizes[driver.key][severity - 1]
        direct[driver.input] = Move(driver.input, size, "direct", None, driver.key)
        if driver.driver == "company":
            continue  # nothing else moves (P15)
        for input, link in shocks.links[driver.key].items():
            implied = Move(input, link.slope * size, "measured", link, driver.key)
            if link.reliable and (input not in measured
                                  or abs(implied.size) > abs(measured[input].size)):
                measured[input] = implied
    return measured | direct  # where an input has both, the direct move wins


def _check(drivers: tuple[Driver, ...], severity: int) -> None:
    """Refuse a record that does not describe a headline we can price."""
    if severity not in range(len(config.LIVE_SHOCK_PERCENTILES) + 1):
        raise ValueError(f"severity must be 0, 1, 2 or 3, not {severity}")
    if len(drivers) > config.LIVE_MAX_DRIVERS:
        raise ValueError(f"a headline has at most {config.LIVE_MAX_DRIVERS} drivers, "
                         f"not {len(drivers)}")
    for d in drivers:
        if d.driver != "company" and d.driver not in config.LIVE_DRIVERS:
            raise ValueError(f"{d.driver!r} is not a driver")
        if d.direction not in (1, -1):
            raise ValueError(f"direction must be +1 or -1, not {d.direction}")
    if len({d.key for d in drivers}) < len(drivers):
        raise ValueError("the same driver is named twice")


def apply(now: Market, moved: dict[str, Move]) -> Market:
    """A new market after these moves; the one given is not changed.

    The S&P 500 level moves with its fund, so the put and the shares it protects see the same
    shock. An input this market has no value for is skipped: there is nothing to move.
    """
    sizes = {input: move.size for input, move in moved.items()}
    if INDEX_FUND in sizes:
        sizes[INDEX_LEVEL] = sizes[INDEX_FUND]
    close, adjusted, levels = dict(now.close), dict(now.adjusted), dict(now.levels)
    for input, size in sizes.items():
        if is_ratio(input) and not 1 + size > 0:  # written this way so that NaN is refused too
            raise ValueError(f"a move of {size:.0%} would leave {input} without a positive price")
        for table in (close, adjusted, levels):
            if input in table:
                table[input] = table[input] * (1 + size) if is_ratio(input) else table[input] + size
    return replace(now, close=close, adjusted=adjusted, levels=levels)
