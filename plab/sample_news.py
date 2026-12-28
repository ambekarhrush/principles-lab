"""Invented headlines, to test the ranking before any real news is connected (Step D3).

None of these events happened. Each record was written by hand, by the rules the model will follow
in Step D4, so the ranking can be checked without a model. The page labels every one of them.
Ages are hours before the dashboard opened, so the set behaves the same on any day.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from plab.ranking import Feed, Headline, Reading
from plab.shocks import Driver

LABEL = "Invented headlines"
NOTE = "None of these events happened. They were written by hand to test the ranking."

UP, DOWN = 1, -1

# (id, hours old, headline, drivers, severity, the words that support it, reason)
_ROWS = (
    ("rates-jump", 2.0,
     "Bond yields surge after unexpectedly strong jobs data",
     (Driver("rates", UP),), 3, "yields surge",
     "A surge in yields is an extreme move in interest rates."),
    ("shares-slide", 1.0,
     "US shares tumble in heaviest selling of the year",
     (Driver("equities", DOWN),), 3, "shares tumble in heaviest selling of the year",
     "The heaviest selling of the year is an extreme fall."),
    ("inflation-up", 5.0,
     "Inflation reading comes in above forecasts",
     (Driver("inflation", UP),), 2, "above forecasts",
     "A surprise in the main inflation figure usually moves expectations."),
    ("credit-strain", 7.0,
     "Two large borrowers miss payments, lenders demand higher spreads",
     (Driver("credit", UP),), 2, "lenders demand higher spreads",
     "Lenders asking for more is a clear widening in credit spreads."),
    ("emerging-outflow", 9.0,
     "Investors pull money from emerging markets for a third week",
     (Driver("emerging", DOWN),), 2, "pull money from emerging markets",
     "Steady withdrawals push emerging-market shares down."),
    ("oil-supply", 3.0,
     "Pipeline shutdown cuts oil supply, crude jumps",
     (Driver("commodities", UP),), 2, "crude jumps",
     "A supply cut with a jump in price is a large move for oil."),
    ("gold-demand", 4.0,
     "Gold climbs to record as central banks step up buying",
     (Driver("gold", UP),), 2, "Gold climbs to record",
     "A record price on official buying is a large move for gold."),
    ("dollar-soft", 11.0,
     "Dollar drifts lower in quiet trading",
     (Driver("dollar", DOWN),), 1, "drifts lower in quiet trading",
     "A drift in quiet trading is an ordinary day."),
    ("india-budget", 6.0,
     "Indian shares rally as budget lifts infrastructure spending",
     (Driver("india", UP),), 2, "Indian shares rally",
     "A rally on a budget surprise is a large move."),
    ("china-exports", 13.0,
     "China export orders weaken more than expected",
     (Driver("china", DOWN),), 2, "weaken more than expected",
     "A surprise fall in orders weighs on Chinese shares."),
    ("office-vacancy", 8.0,
     "Office vacancies hit new high, property shares sink",
     (Driver("property", DOWN),), 3, "property shares sink",
     "Property shares sinking on record vacancies is an extreme move."),
    ("chip-orders", 2.5,
     "Technology shares drop as chip orders are cancelled",
     (Driver("technology", DOWN),), 2, "Technology shares drop",
     "Cancelled orders and a sector-wide drop is a large move."),
    ("bitcoin-inflow", 10.0,
     "Bitcoin gains as fund inflows pick up",
     (Driver("crypto", UP),), 1, "Bitcoin gains",
     "A gain without unusual size is an ordinary day for Bitcoin."),
    ("microsoft-cloud", 1.5,
     "Microsoft cloud sales beat expectations",
     (Driver("company", UP, "MSFT"),), 2, "beat expectations",
     "A sales surprise is a large day for one share."),
    ("stagflation", 0.5,
     "Yields rise and shares fall as growth slows and prices climb",
     (Driver("rates", UP), Driver("equities", DOWN)), 2, "Yields rise and shares fall",
     "Two markets move together, each by more than usual."),
    ("museum", 0.2,
     "City museum extends weekend opening hours",
     (), 0, "extends weekend opening hours",
     "Nothing here moves a market."),
)


def headlines(opened: datetime) -> tuple[Headline, ...]:
    return tuple(
        Headline(name, text, "Invented example", opened - timedelta(hours=age),
                 Reading(drivers, severity, quote, reason, "Written by hand"), invented=True)
        for name, age, text, drivers, severity, quote, reason in _ROWS
    )


def feed(opened: datetime) -> Feed:
    return Feed(headlines(opened), opened, "sample", LABEL, NOTE)
