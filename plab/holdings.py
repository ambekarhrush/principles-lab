"""The dashboard's one portfolio: holdings, units, values and weights (P13, Step D1).

Units are set once, from the approved target weights at the start date. After that the value of
a holding is units x the value of one unit, so weights drift with markets as they really would.

Run: python -m plab.holdings            value the latest saved market data
     python -m plab.holdings --refresh  download it first (or: make live)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date

from plab import config
from plab.valuation import Market, Valuation, ValuationError, value

__all__ = ["Book", "Row", "ValuationError", "render", "starting_units", "value_book"]

def _money(x: float) -> str:
    return f"{'−' if x < 0 else ''}${abs(x) / 1e6:,.2f}m"


# Every holding that can be priced: the 36, then the ones modelled in advance so they can be added.
HOLDINGS = {h[0]: h for h in config.LIVE_HOLDINGS} | {
    ticker.lower(): (ticker.lower(), name, asset_class, 0.0, "market", {"ticker": ticker})
    for ticker, (name, asset_class) in config.LIVE_CANDIDATES.items()
}


@dataclass(frozen=True)
class Row:
    id: str
    name: str
    asset_class: str
    units: float
    value: float  # dollars
    weight: float  # share of the portfolio's value
    exposure: float  # dollars; differs from value only for derivatives
    valuation: Valuation  # one unit, with its working

    @property
    def steps(self) -> tuple[str, ...]:
        """The full working, from inputs to the value in the table."""
        units = f"{self.units:,.4f}".rstrip("0").rstrip(".")
        last = f"× {units} unit{'' if units == '1' else 's'} held = {_money(self.value)}"
        return (*self.valuation.steps, last)


@dataclass(frozen=True)
class Book:
    rows: tuple[Row, ...]
    total: float
    market: Market

    def row(self, holding: str) -> Row:
        return next(r for r in self.rows if r.id == holding)

    def by_class(self) -> list[dict]:
        """Value and weight per asset class, in the approved order."""
        out = []
        for name in config.ASSET_CLASSES:
            total = sum(r.value for r in self.rows if r.asset_class == name)
            out.append({"asset_class": name, "value": total, "weight": total / self.total})
        return out


def starting_units(market: Market) -> dict[str, float]:
    """Units that put every holding at its target weight on the start date."""
    return {
        name: weight * config.LIVE_NAV / value(method, terms, market).amount
        for name, _, _, weight, method, terms in config.LIVE_HOLDINGS
    }


def value_book(units: dict[str, float], market: Market) -> Book:
    unknown = sorted(set(units) - set(HOLDINGS))
    if unknown:
        raise ValuationError(f"unknown holding: {', '.join(unknown)}")
    valued = [(HOLDINGS[name], n, value(*HOLDINGS[name][4:6], market)) for name, n in units.items()]
    total = sum(n * v.amount for _, n, v in valued)
    if total <= 0:
        raise ValuationError("the portfolio has no value")
    rows = tuple(
        Row(h[0], h[1], h[2], n, n * v.amount, n * v.amount / total, n * v.exposure, v)
        for h, n, v in valued
    )
    return Book(rows, total, market)


def render(book: Book) -> str:
    """The portfolio as a plain-text table."""
    lines = [f"Prices as of {book.market.day} · total {_money(book.total)}", "",
             f"{'Holding':30}{'Value':>10}{'Weight':>9}{'Exposure':>11}  Method (confidence)"]
    for r in book.rows:
        lines.append(f"{r.name:30}{_money(r.value):>10}{r.weight:>9.2%}{_money(r.exposure):>11}"
                     f"  {r.valuation.method} ({r.valuation.confidence})")
    lines += ["", *(f"{c['asset_class']:30}{_money(c['value']):>10}{c['weight']:>9.2%}"
                    for c in book.by_class())]
    lines += ["", "Levels: " + ", ".join(
        f"{config.LIVE_LEVEL_NAMES[s]} {book.market.dates[s]}"
        for s in config.LIVE_LEVEL_NAMES if s in book.market.dates)]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs saved market data
    from plab import data, market

    argv = sys.argv[1:] if argv is None else argv
    result, failed = None, False
    if "--refresh" in argv:
        try:
            result = market.refresh()
        except (data.DownloadError, data.ValidationError) as error:
            print(f"REFRESH FAILED: {error}\nShowing the data already saved.\n")
            failed = True
    if result:
        print(f"Saved market data {result.snapshot}")
        old = 0
        for f in result.findings:
            if f.rule == "large_move" and (config.LIVE_START - f.date).days > 0:
                old += 1  # known history, in the manifest
            else:
                print(f"  {f.severity}: {f.rule} {f.subject} {f.date or ''} {f.detail}")
        print(f"  {old} large moves before the start date are listed in the manifest")
    tables = market.load()
    now = market.at(tables)
    print(render(value_book(starting_units(market.at_start(tables)), now)))
    for warning in market.warnings(now, date.today()):
        print(f"OLD DATA: {warning}")
    return 1 if failed else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
