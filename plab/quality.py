"""Reconciliation against a second source (P10, Step 7).

Our book is one strategy's daily positions from the back-test. The second source is a
synthetic administrator file: the same positions rounded as an administrator reports them,
with five breaks planted on purpose. The module finds every difference rounding cannot
explain, matches it to a known pattern and records it in a break register with its cause,
size and a suggested fix. Anything no pattern fits is logged as unexplained.

Order of work:
1. Read dividends and splits from the gap between adjusted and unadjusted closes.
2. Build the book (shares, price, market value, dividend income) and the administrator file.
3. Plant the breaks (a 2-for-1 split, a stale price, one-day-late pricing, a missing
   dividend, a duplicate record), find them, and score what was found against what was
   planted. Repeat with 50 random placements, and run the clean file over the full
   back-test for every strategy, where any break is a false alarm.

Everything here is synthetic except the prices and dividends themselves. The administrator
file is built from Tiingo prices, so it stays with the git-ignored data, not in reports.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from plab import backtest, config, data

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports" / "quality"
CASH = config.CASH_ASSET
FIELDS = ["date", "account", "ticker", "quantity", "price", "market_value", "income"]
KEY = ["date", "account", "ticker"]
PLANTED_KINDS = (
    "split_not_applied",
    "stale_price",
    "valuation_timing",
    "missing_dividend",
    "duplicate_record",
)
N = len(PLANTED_KINDS)
PERFECT = {"planted": N, "detected": N, "classified": N, "false_alarms": 0}
CAUSES = {
    "split_not_applied": "Corporate action",
    "missing_dividend": "Corporate action",
    "dividend_amount": "Corporate action",
    "stale_price": "Pricing source",
    "valuation_timing": "Valuation timing",
    "duplicate_record": "Data load",
    "conflicting_duplicate": "Data load",
    "incomplete_record": "Data load",
    "missing_record": "Data load",
    "unexpected_record": "Data load",
    "unexplained": "Unexplained",
}
ACTIONS = {
    "split_not_applied": "Ask the administrator to apply the split to the position from that date.",
    "missing_dividend": "Ask the administrator to book the dividend; confirm ex-date and rate.",
    "dividend_amount": "Compare the rate per share with the fund's announcement.",
    "stale_price": "Ask which pricing source was used; re-price from the exchange close.",
    "valuation_timing": "Agree a common valuation point; the administrator uses the prior close.",
    "duplicate_record": "Remove the duplicate row and check the load's de-duplication.",
    "conflicting_duplicate": "Ask which copy is right; remove the other and fix the load.",
    "incomplete_record": "Ask the administrator to resend the record with every field filled.",
    "missing_record": "Check the administrator's position load for the missing holding.",
    "unexpected_record": "Check where the administrator's extra holding came from.",
    "unexplained": "Investigate by hand: no known pattern fits.",
}


@dataclass(frozen=True)
class Plant:
    kind: str
    ticker: str
    first: date
    last: date


@dataclass(frozen=True)
class Break:
    ticker: str
    first: date
    last: date
    days: int
    check: str  # which comparison caught it: duplicate key, record, quantity, price, income
    kind: str
    cause: str
    evidence: str
    materiality_bp: float  # largest daily difference, basis points of that day's NAV
    material: bool


@dataclass(frozen=True)
class Comparison:
    """Both sources side by side: one date-by-ticker frame per field (NaN where absent)."""

    book_q: pd.DataFrame
    admin_q: pd.DataFrame
    book_p: pd.DataFrame
    admin_p: pd.DataFrame
    book_i: pd.DataFrame
    admin_i: pd.DataFrame


# --- corporate actions and the book -----------------------------------------------------------


def corporate_actions(close: pd.DataFrame, adjusted: pd.DataFrame) -> tuple:
    """Dividends per share and split factors, from how the adjusted close moved against the
    unadjusted one. The ratio (adj_t/adj_t-1) / (close_t/close_t-1) is 1 on an ordinary day,
    1 + dividend/close on an ex-date, and the split factor on a split day (3 for 3-for-1,
    0.5 for a 1-for-2 reverse split). Ratios within the noise floor of 1 are rounding."""
    close = close.reindex(index=adjusted.index, columns=adjusted.columns)
    if (close.isna() != adjusted.isna()).any().any():
        raise ValueError("adjusted and unadjusted closes disagree on which days have prices")
    factor = (adjusted / adjusted.shift()) / (close / close.shift())
    split_day = (factor >= config.SPLIT_MIN_FACTOR) | (factor <= 1 / config.SPLIT_MIN_FACTOR)
    splits = factor.where(split_day, 1.0)
    paid = ~split_day & (factor - 1 > config.DIVIDEND_NOISE)
    dividends = (close * (factor - 1)).where(paid, 0.0)
    return dividends, splits


def fund_nav(nav: pd.Series, days: pd.DatetimeIndex, fund_size: float) -> pd.Series:
    """The notional fund's NAV in USD: `fund_size` on the first day of `days`."""
    return fund_size * nav.loc[days] / nav.loc[days[0]]


def long_positions(
    quantity: pd.DataFrame, price: pd.DataFrame, income: pd.DataFrame, account: str
) -> pd.DataFrame:
    """Date-by-ticker frames to one row per held position, columns `FIELDS`."""
    names = {"index": "date", "columns": "ticker"}
    q = quantity.rename_axis(**names).stack().rename("quantity")
    q = q[q.notna() & (q > 0)]
    out = q.to_frame()
    out["price"] = price.rename_axis(**names).stack().reindex(q.index)
    out["income"] = income.rename_axis(**names).stack().reindex(q.index).fillna(0.0)
    out["market_value"] = out["quantity"] * out["price"]
    out["account"] = account
    return out.reset_index()[FIELDS].sort_values(["date", "ticker"], ignore_index=True)


def book_positions(
    weights: pd.DataFrame,
    nav: pd.Series,
    close: pd.DataFrame,
    dividends: pd.DataFrame,
    splits: pd.DataFrame,
    trade_dates,
    days: pd.DatetimeIndex,
    fund_size: float,
    account: str,
) -> pd.DataFrame:
    """Our book on `days`, as a custodian would hold it.

    On a trade date (and the first day), shares = weight x fund NAV / unadjusted close.
    Between trades the share count is carried forward and changes only by splits; dividends
    are paid as cash income (shares held the day before x that day's dividend), not
    reinvested. A negative cash weight is borrowing: a loan, not a position, so it is left
    out. Any other short position, or a held asset without a close, stops the run."""
    risky = weights.drop(columns=CASH).loc[days]
    if (risky < 0).any().any():
        raise ValueError(f"short position in {sorted(risky.columns[(risky < 0).any()])}")
    held = weights.copy()
    held[CASH] = held[CASH].clip(lower=0.0)
    close = close.reindex(index=held.index, columns=held.columns)
    lacking = (held.loc[days] > 0) & close.loc[days].isna()
    if lacking.any().any():
        raise ValueError(f"held without a close: {sorted(held.columns[lacking.any()])}")
    value = held.mul(fund_size * nav / nav.loc[days[0]], axis=0)
    traded = (value / close).where(value != 0, 0.0)
    growth = splits.reindex(index=held.index, columns=held.columns).fillna(1.0).cumprod()
    at_trade = held.index.isin(pd.DatetimeIndex(trade_dates)) | (held.index == held.index[0])
    quantity = (traded / growth).where(pd.Series(at_trade, index=held.index), axis=0).ffill()
    quantity = quantity * growth
    income = quantity.shift() * dividends.reindex(index=held.index, columns=held.columns)
    return long_positions(quantity.loc[days], close.loc[days], income.loc[days], account)


def administrator_file(book: pd.DataFrame) -> pd.DataFrame:
    """The clean second source: our positions as an administrator reports them (whole
    shares, prices and income to the cent)."""
    admin = book.copy()
    admin["quantity"] = admin["quantity"].round()
    admin["price"] = admin["price"].round(2)
    admin["income"] = admin["income"].round(2)
    return _revalue(admin)


def _revalue(admin: pd.DataFrame) -> pd.DataFrame:
    admin["market_value"] = (admin["quantity"] * admin["price"]).round(2)
    return admin


# --- planting breaks (synthetic) --------------------------------------------------------------


def _rows(frame: pd.DataFrame, ticker: str) -> pd.Index:
    return frame.index[frame["ticker"] == ticker].sort_values()


def _book_price(book: pd.DataFrame, ticker: str) -> pd.Series:
    rows = book.loc[_rows(book, ticker)]
    return pd.Series(rows["price"].to_numpy(), index=pd.DatetimeIndex(rows["date"]))


def _span(kind: str, ticker: str, dates: pd.Series) -> Plant:
    return Plant(kind, ticker, dates.min().date(), dates.max().date())


def plant_split(book, admin, ticker: str, day: pd.Timestamp, ratio: int) -> tuple:
    """A synthetic `ratio`-for-1 split from `day`: our book takes it (shares x ratio, price /
    ratio); the administrator's price follows, but its quantity is not adjusted."""
    book, admin = book.copy(), admin.copy()
    hit = (book["ticker"] == ticker) & (book["date"] >= day)
    book.loc[hit, "price"] /= ratio
    book.loc[hit, "quantity"] *= ratio
    price = _book_price(book, ticker)
    on = (admin["ticker"] == ticker) & (admin["date"] >= day)
    admin.loc[on, "price"] = admin.loc[on, "date"].map(price).round(2).to_numpy()
    return book, _revalue(admin), _span("split_not_applied", ticker, book.loc[hit, "date"])


def plant_stale(book, admin, ticker: str, start: pd.Timestamp, days: int) -> tuple:
    """The administrator repeats `start`'s price for `days` days in a row."""
    admin = admin.copy()
    rows = admin.loc[_rows(admin, ticker)]
    pos = int(np.flatnonzero(rows["date"].to_numpy() == np.datetime64(start))[0])
    stuck = rows.index[pos + 1 : pos + days]
    admin.loc[stuck, "price"] = rows["price"].iloc[pos]
    return book, _revalue(admin), _span("stale_price", ticker, admin.loc[stuck, "date"])


def plant_timing(book, admin, ticker: str) -> tuple:
    """The administrator values `ticker` at the previous day's close, as a fund priced abroad
    at an earlier cut-off would be."""
    admin = admin.copy()
    rows = _rows(admin, ticker)
    price = _book_price(book, ticker)
    admin.loc[rows[1:], "price"] = price.iloc[:-1].round(2).to_numpy()
    return book, _revalue(admin), _span("valuation_timing", ticker, admin.loc[rows[1:], "date"])


def plant_missing_dividend(book, admin, ticker: str, day: pd.Timestamp) -> tuple:
    """The administrator records no income on one of our ex-dates."""
    admin = admin.copy()
    admin.loc[(admin["ticker"] == ticker) & (admin["date"] == day), "income"] = 0.0
    return book, admin, Plant("missing_dividend", ticker, day.date(), day.date())


def plant_duplicate(book, admin, ticker: str, day: pd.Timestamp) -> tuple:
    """One administrator row loaded twice."""
    row = admin[(admin["ticker"] == ticker) & (admin["date"] == day)]
    admin = pd.concat([admin, row], ignore_index=True)
    return book, admin, Plant("duplicate_record", ticker, day.date(), day.date())


def plant_breaks(book: pd.DataFrame, admin: pd.DataFrame, seed: int) -> tuple:
    """Plant the five breaks on five different tickers, placed at random by `seed`.

    The dividend goes on one of our ex-dates and the timing break on a fund priced abroad.
    A stale run is redrawn until our price moves during it: a stale price on days the market
    did not move is not a difference, so it could not be found."""
    rng = np.random.default_rng(seed)
    held = sorted(book["ticker"].unique())
    risky = [t for t in held if t != CASH]
    paid = book[(book["income"] > config.RECON_INCOME_TOLERANCE) & book["ticker"].isin(risky)]
    if paid.empty:
        raise ValueError("no dividend in the window to plant a missing dividend on")

    def pick(options: list[str], what: str) -> str:
        if not options:
            raise ValueError(f"no ticker left to plant a {what} on")
        return str(options[rng.integers(len(options))])

    def dates(ticker: str) -> pd.DatetimeIndex:
        return pd.DatetimeIndex(book.loc[_rows(book, ticker), "date"])

    row = paid.iloc[rng.integers(len(paid))]
    book, admin, dividend = plant_missing_dividend(book, admin, row["ticker"], row["date"])
    used = {dividend.ticker}
    candidates = [t for t in config.RECON_TIMING_CANDIDATES if t in risky and t not in used]
    book, admin, timing = plant_timing(book, admin, pick(candidates, "timing difference"))
    used.add(timing.ticker)

    ticker = pick([t for t in risky if t not in used], "split")
    day = dates(ticker)[rng.integers(1, len(dates(ticker)))]
    book, admin, split = plant_split(book, admin, ticker, day, config.RECON_PLANTED_SPLIT)
    used.add(ticker)

    ticker = pick([t for t in risky if t not in used], "stale price")
    days, price, run = dates(ticker), _book_price(book, ticker), config.RECON_PLANTED_STALE_DAYS
    for _ in range(config.RECON_STALE_REDRAWS):
        start = int(rng.integers(0, len(days) - run + 1))
        moved = (price.iloc[start + 1 : start + run] - round(float(price.iloc[start]), 2)).abs()
        if moved.max() > config.RECON_PRICE_TOLERANCE:
            break
    else:
        raise ValueError(f"{ticker} never moved enough to plant a stale price")
    book, admin, stale = plant_stale(book, admin, ticker, days[start], run)
    used.add(ticker)

    ticker = pick([t for t in held if t not in used], "duplicate")
    day = dates(ticker)[rng.integers(len(dates(ticker)))]
    book, admin, duplicate = plant_duplicate(book, admin, ticker, day)
    return book, admin, [dividend, timing, split, stale, duplicate]


# --- finding and classifying breaks --------------------------------------------------------


def basis_points(value: float, nav: float) -> float:
    return value / nav * 1e4


def classify_break(kind: str) -> str:
    """Root cause of a break type: corporate action, pricing source, valuation timing or data
    load; anything no pattern fits is unexplained."""
    return CAUSES[kind]


def _make(ticker, first, last, days, check, kind, evidence, size) -> Break:
    return Break(
        ticker=ticker,
        first=first,
        last=last,
        days=days,
        check=check,
        kind=kind,
        cause=classify_break(kind),
        evidence=evidence,
        materiality_bp=size,
        material=size >= config.RECON_MATERIALITY_BP,
    )


def _break(ticker, days, check, kind, evidence, diff: pd.Series, nav: pd.Series) -> Break:
    size = float((diff.loc[days].abs() / nav.loc[days]).max() * 1e4)
    first, last = days[0].date(), days[-1].date()
    return _make(ticker, first, last, len(days), check, kind, evidence, size)


VALUE_FIELDS = ("quantity", "price", "income")
TOLERANCES = {
    "quantity": "RECON_QUANTITY_TOLERANCE",
    "price": "RECON_PRICE_TOLERANCE",
    "income": "RECON_INCOME_TOLERANCE",
}


def _matches(row: pd.Series, ours: pd.Series | None) -> bool:
    if ours is None:
        return False
    return all(
        abs(row[f] - ours[f]) <= getattr(config, TOLERANCES[f]) for f in VALUE_FIELDS
    )


def find_duplicates(admin: pd.DataFrame, nav: pd.Series, book: pd.DataFrame) -> tuple:
    """Rows sharing a (date, account, ticker) key. They are reported, then dropped (first row
    kept) before values are compared, so one duplicate is one break. If the copies differ,
    the break says in which fields and which copies match our book. Size: the value the
    extra rows would add if summed."""
    breaks = []
    repeated = admin[admin.duplicated(KEY, keep=False)]
    ours_by_key = book.set_index(KEY)
    for (day, account, ticker), group in repeated.groupby(KEY, sort=True):
        extra = float(group["market_value"].iloc[1:].sum())
        text = f"key ({day.date()}, {account}, {ticker}) appears {len(group)} times; "
        differ = [f for f in VALUE_FIELDS if group[f].nunique(dropna=False) > 1]
        kind = "conflicting_duplicate" if differ else "duplicate_record"
        if differ:
            key = (day, account, ticker)
            ours = ours_by_key.loc[key] if key in ours_by_key.index else None
            verdicts = [
                f"copy {i} {'matches' if _matches(row, ours) else 'does not match'} our book"
                for i, (_, row) in enumerate(group.iterrows(), start=1)
            ]
            text += f"the copies differ in {', '.join(differ)}; " + ", ".join(verdicts)
            text += "; copy 1 was compared"
        else:
            text += f"summing the rows would add {extra / 1e6:.2f}m USD"
        size = abs(basis_points(extra, float(nav.loc[day])))
        d = day.date()
        breaks.append(_make(ticker, d, d, 1, "duplicate key", kind, text, size))
    return admin.drop_duplicates(KEY, keep="first"), breaks


def compare(book: pd.DataFrame, admin: pd.DataFrame) -> Comparison:
    """Line the two sources up by date and ticker. One account per reconciliation."""
    accounts = set(book["account"]) | set(admin["account"])
    if len(accounts) > 1:
        raise ValueError(f"one account per reconciliation, got {sorted(accounts)}")
    days = pd.DatetimeIndex(sorted(set(book["date"]) | set(admin["date"])))
    tickers = sorted(set(book["ticker"]) | set(admin["ticker"]))

    def wide(frame: pd.DataFrame, field: str) -> pd.DataFrame:
        table = frame.pivot(index="date", columns="ticker", values=field)
        return table.reindex(index=days, columns=tickers)

    fields = ("quantity", "price", "income")
    return Comparison(*(wide(f, field) for field in fields for f in (book, admin)))


def _runs(mask: pd.Series) -> list[pd.DatetimeIndex]:
    """Consecutive days on which `mask` is true."""
    if not mask.any():
        return []
    run_id = mask.ne(mask.shift()).cumsum()
    return [pd.DatetimeIndex(g.index) for _, g in mask[mask].groupby(run_id[mask])]


def _whole_factor(ratio: pd.Series) -> float | None:
    """The whole-number factor (k or 1/k, k >= 2) that every ratio is within tolerance of."""
    if not np.isfinite(ratio).all() or (ratio <= 0).any():
        return None
    middle = float(ratio.median())
    k = float(round(middle)) if middle >= 1 else 1 / round(1 / middle)
    if max(k, 1 / k) < 2:
        return None
    return k if ((ratio / k - 1).abs() <= config.RECON_SPLIT_TOLERANCE).all() else None


def _quantity_breaks(t: str, c: Comparison, differs: pd.Series, mv: pd.Series, nav) -> list:
    """A run of quantity differences is a split not applied only if our quantity is a whole
    number k >= 2 times the administrator's on every day and our own price fell to 1/k on
    the first day. Anything else, including a whole-number gap with no split in our prices,
    is unexplained."""
    out = []
    for days in _runs(differs):
        k = _whole_factor(c.book_q.loc[days, t] / c.admin_q.loc[days, t])
        before = c.book_p[t].loc[: days[0]].dropna()
        fell = (
            k is not None
            and k > 1
            and len(before) >= 2
            and abs(before.iloc[-2] / before.iloc[-1] / k - 1) <= config.RECON_SPLIT_PRICE_TOLERANCE
        )
        if fell:
            text = (
                f"our quantity is {k:g} times the administrator's on all {len(days)} days from "
                f"{days[0].date()}; our price fell to 1/{k:g} that day: a split not applied "
                "to the position"
            )
            out.append(_break(t, days, "quantity", "split_not_applied", text, mv, nav))
            continue
        gap = (c.admin_q.loc[days, t] / c.book_q.loc[days, t] - 1).abs().max()
        text = f"quantities differ by up to {gap:.2%} on {len(days)} day(s)"
        if k is not None:
            text += f", a whole-number factor ({k:g}), but our prices show no split that day"
        else:
            text += ", not by a whole-number ratio"
        out.append(_break(t, days, "quantity", "unexplained", text, mv, nav))
    return out


def _price_breaks(t: str, c: Comparison, differs: pd.Series, mv: pd.Series, nav) -> list:
    """Stale runs first: three or more identical administrator prices in a row (a day the
    ticker is not held ends a run) during which prices differ. Then one-day-late pricing:
    if at least five differing prices remain and nine in ten equal our previous day's close,
    those that match are a timing break. Every other differing day is unexplained."""
    out, used = [], set()
    admin_p = c.admin_p[t]
    run_id = admin_p.ne(admin_p.shift()).cumsum()  # NaN never equals NaN: gaps split runs
    for _, run in admin_p.dropna().groupby(run_id[admin_p.notna()]):
        stale = [d for d in run.index if differs[d]]
        if len(run) < config.RECON_STALE_MIN_DAYS or not stale:
            continue
        move = (c.book_p.loc[run.index, t] / run - 1).abs().max()
        text = (
            f"administrator price unchanged for {len(run)} days in a row "
            f"({run.index[0].date()} to {run.index[-1].date()}) while ours moved up to {move:.2%}"
        )
        out.append(_break(t, pd.DatetimeIndex(stale), "price", "stale_price", text, mv, nav))
        used.update(stale)

    rest = differs & ~differs.index.isin(list(used))
    days = differs.index[rest]
    yesterday = c.book_p[t].shift()
    late = (c.admin_p.loc[days, t] - yesterday.loc[days]).abs() <= config.RECON_PRICE_TOLERANCE
    if len(days) >= config.RECON_TIMING_MIN_DAYS and late.mean() >= config.RECON_TIMING_MATCH_SHARE:
        matched = days[late.to_numpy()]
        text = (
            f"{len(matched)} of {len(days)} differing prices equal our previous day's close: "
            "the administrator values this fund one day late"
        )
        out.append(_break(t, matched, "price", "valuation_timing", text, mv, nav))
        rest = rest & ~rest.index.isin(matched)
    for run_days in _runs(rest):
        gap = (c.admin_p.loc[run_days, t] / c.book_p.loc[run_days, t] - 1).abs().max()
        text = f"prices differ by up to {gap:.2%} on {len(run_days)} day(s); no known pattern fits"
        out.append(_break(t, run_days, "price", "unexplained", text, mv, nav))
    return out


def _income_breaks(t: str, c: Comparison, differs: pd.Series, inc: pd.Series, nav) -> list:
    out = []
    tol = config.RECON_INCOME_TOLERANCE
    for day in differs.index[differs]:
        ours, theirs = float(c.book_i.loc[day, t]), float(c.admin_i.loc[day, t])
        if ours > tol and abs(theirs) <= tol:
            kind = "missing_dividend"
            text = f"our income {ours:,.2f} USD on this ex-date; administrator recorded none"
        elif ours > tol:
            kind = "dividend_amount"
            text = f"our income {ours:,.2f} USD; administrator {theirs:,.2f} USD"
            text += f" ({theirs / ours - 1:+.1%})"
        else:
            kind = "unexplained"
            text = f"administrator recorded {theirs:,.2f} USD of income on a day with no ex-date"
        out.append(_break(t, pd.DatetimeIndex([day]), "income", kind, text, inc, nav))
    return out


def detect_breaks(c: Comparison, nav: pd.Series) -> list[Break]:
    """Every difference rounding cannot explain, matched to a known pattern ticker by ticker.

    Sizes: quantity, price and record breaks by the market-value difference; income breaks
    by the income difference; both in basis points of that day's NAV."""
    nav = nav.reindex(c.book_q.index).ffill().bfill()  # dates our book lacks: nearest NAV
    mv = (c.admin_q * c.admin_p).fillna(0.0) - (c.book_q * c.book_p).fillna(0.0)
    inc = c.admin_i.fillna(0.0) - c.book_i.fillna(0.0)
    breaks: list[Break] = []
    for t in c.book_q.columns:
        ours, theirs = c.book_q[t].notna(), c.admin_q[t].notna()
        for kind, mask, side in (
            ("missing_record", ours & ~theirs, "administrator's file"),
            ("unexpected_record", theirs & ~ours, "our book"),
        ):
            for days in _runs(mask):
                text = f"{len(days)} day(s) with no {t} record in the {side}"
                breaks.append(_break(t, days, "record", kind, text, mv[t], nav))
        for field, frame in (("price", c.admin_p), ("income", c.admin_i)):
            for days in _runs(theirs & frame[t].isna()):
                text = f"{len(days)} day(s) where the administrator's {t} record has no {field}"
                breaks.append(_break(t, days, "record", "incomplete_record", text, mv[t], nav))
        both = ours & theirs
        q_off = both & ((c.admin_q[t] - c.book_q[t]).abs() > config.RECON_QUANTITY_TOLERANCE)
        p_off = both & ((c.admin_p[t] - c.book_p[t]).abs() > config.RECON_PRICE_TOLERANCE)
        i_off = both & ((c.admin_i[t] - c.book_i[t]).abs() > config.RECON_INCOME_TOLERANCE)
        breaks += _quantity_breaks(t, c, q_off, mv[t], nav)
        breaks += _price_breaks(t, c, p_off, mv[t], nav)
        breaks += _income_breaks(t, c, i_off, inc[t], nav)
    return breaks


def reconcile(book: pd.DataFrame, admin: pd.DataFrame, nav: pd.Series) -> list[Break]:
    """Duplicates first, then every value difference; breaks in date order."""
    admin, breaks = find_duplicates(admin, nav, book)
    breaks += detect_breaks(compare(book, admin), nav)
    return sorted(breaks, key=lambda b: (b.first, b.ticker, b.kind))


def score(plants: list[Plant], breaks: list[Break]) -> dict:
    """A plant is detected when a break on its ticker overlaps its dates, and classified when
    one of those breaks has its kind. Only a break of the plant's own kind explains it: any
    other break, even one overlapping a plant, is a false alarm."""
    explained: set[int] = set()
    detected = classified = 0
    for plant in plants:
        hits = [
            i
            for i, b in enumerate(breaks)
            if b.ticker == plant.ticker and b.first <= plant.last and b.last >= plant.first
        ]
        right = [i for i in hits if breaks[i].kind == plant.kind]
        detected += bool(hits)
        classified += bool(right)
        explained.update(right)
    return {
        "planted": len(plants),
        "detected": detected,
        "classified": classified,
        "false_alarms": len(breaks) - len(explained),
    }


def register(breaks: list[Break]) -> pd.DataFrame:
    """The break register: one row per break, numbered in date order, with a suggested fix."""
    rows = sorted(breaks, key=lambda b: (b.first, b.ticker, b.kind))
    table = pd.DataFrame([asdict(b) for b in rows], columns=list(Break.__dataclass_fields__))
    table.insert(0, "break_id", [f"B{i:02d}" for i in range(1, len(rows) + 1)])
    table["materiality_bp"] = table["materiality_bp"].astype(float).round(4)
    table["action"] = table["kind"].map(ACTIONS)
    return table


# --- validation status across the build -------------------------------------------------------

STATUS_CHECKS = (
    ("Construction invariants (P5-P7)", "construction", None),
    ("Back-test recalculation (P10)", "backtest", "recalculation"),
    ("Risk contributions sum (P10)", "risk", "risk"),
    ("Attribution sums (P10)", "attribution", "attribution"),
)


def _gap(summary: dict, kind: str | None) -> str:
    strategies = summary.get("strategies", {}).values()
    if kind == "recalculation":
        return f"largest NAV gap {summary['recalculation_max_gap']:.1e}"
    if kind == "risk":
        gaps = [max(s["max_contribution_gap"], s["max_environment_gap"]) for s in strategies]
        return f"largest gap {max(gaps):.1e}"
    if kind == "attribution":
        return f"largest gap {max(s['max_gap'] for s in strategies):.1e}"
    return ""


def _status(check: str, status: str, detail: str) -> dict:
    return {"check": check, "status": status, "detail": detail}


def validation_status(snapshot: str, data_dir: Path, reports_root: Path) -> list[dict]:
    """One row per invariant check already run on this snapshot, read from the data manifest
    and the committed report summaries (Steps 1-6), for the app's data-quality page."""
    rows = []
    manifest = data_dir / "manifests" / f"{snapshot}.json"
    if manifest.exists():
        m = json.loads(manifest.read_text())
        ok = bool(m.get("passed")) and not m.get("blocking")
        blocking, excused = len(m.get("blocking", [])), len(m.get("excused", []))
        detail = f"{blocking} blocking findings, {excused} excused"
        rows.append(_status("Data build (P1)", "pass" if ok else "fail", detail))
    else:
        rows.append(_status("Data build (P1)", "not run", "no manifest"))
    for name, folder, kind in STATUS_CHECKS:
        path = reports_root / folder / snapshot / "summary.json"
        if not path.exists():
            rows.append(_status(name, "not run", "no report for this snapshot"))
            continue
        summary = json.loads(path.read_text())
        failures = summary.get("failures", [])
        detail = "; ".join(x for x in (f"{len(failures)} failures", _gap(summary, kind)) if x)
        rows.append(_status(name, "fail" if failures else "pass", detail))
    return rows


# --- the run and the report -------------------------------------------------------------------


def _book_and_nav(result: backtest.BacktestResult, close, actions, days) -> tuple:
    size, account = config.RECON_FUND_SIZE, config.RECON_ACCOUNT
    dividends, splits = actions
    trades = pd.DatetimeIndex(result.trades["date"])
    book = book_positions(
        result.weights, result.nav, close, dividends, splits, trades, days, size, account
    )
    return book, fund_nav(result.nav, days, size)


def _clean_full_period(tested: backtest.Run, close, actions) -> dict:
    """The clean administrator file over every back-test day, for every strategy."""
    out = {}
    for name in config.STRATEGIES:
        result = tested.results[name]
        book, nav = _book_and_nav(result, close, actions, result.nav.index)
        breaks = reconcile(book, administrator_file(book), nav)
        out[name] = {"days": len(result.nav), "positions": len(book), "breaks": len(breaks)}
    return out


def _plants_text(plants: list[Plant]) -> str:
    return "; ".join(f"{p.kind}:{p.ticker}@{p.first}" for p in plants)


def run(prices: pd.DataFrame, close: pd.DataFrame, macro: dict[str, pd.DataFrame]) -> dict:
    """Back-test (Step 4), then the demo, the random scenarios and the clean-data runs."""
    tested = backtest.run_all(prices, macro)
    failures = list(tested.failures)
    actions = corporate_actions(close, prices)
    splits = actions[1]
    result = tested.results[config.RECON_STRATEGY]
    days = result.nav.index[-config.RECON_WINDOW_DAYS :]
    book, nav = _book_and_nav(result, close, actions, days)
    clean = administrator_file(book)
    clean_breaks = reconcile(book, clean, nav)

    demo_book, demo_admin, plants = plant_breaks(book, clean, config.RECON_DEMO_SEED)
    demo_breaks = reconcile(demo_book, demo_admin, nav)
    demo_score = score(plants, demo_breaks)

    rows = []
    for seed in range(1, config.RECON_SCENARIOS + 1):
        b, a, p = plant_breaks(book, clean, seed)
        found = reconcile(b, a, nav)
        s = score(p, found)
        passed = s == PERFECT
        placed = _plants_text(p)
        rows.append({"seed": seed, **s, "breaks": len(found), "passed": passed, "plants": placed})
    scenarios = pd.DataFrame(rows)
    full = _clean_full_period(tested, close, actions)

    if demo_score != PERFECT:
        failures.append(f"demo: {demo_score}")
    failed = scenarios.loc[~scenarios["passed"], "seed"]
    failures += [f"scenario {s}: not every break found and classified" for s in failed]
    if clean_breaks:
        failures.append(f"clean window: {len(clean_breaks)} false alarms")
    for name, v in full.items():
        if v["breaks"]:
            failures.append(f"clean full period, {name}: {v['breaks']} false alarms")
    window = {
        "first": str(days[0].date()),
        "last": str(days[-1].date()),
        "days": len(days),
        "positions": len(book),
        "tickers": sorted(book["ticker"].unique()),
        "ex_dates": int((book["income"] > 0).sum()),
        "real_splits": int((splits.loc[days] != 1.0).sum().sum()),
    }
    return {
        "window": window,
        "plants": plants,
        "demo_breaks": demo_breaks,
        "demo_score": demo_score,
        "demo_admin": demo_admin,
        "clean_breaks": clean_breaks,
        "scenarios": scenarios,
        "full_period": full,
        "failures": failures,
    }


def summarise(snapshot: str, result: dict, status: list[dict]) -> dict:
    scenarios = result["scenarios"]
    breaks = register(result["demo_breaks"]).to_json(orient="records", date_format="iso")
    return {
        "snapshot_hash": snapshot,
        "synthetic": True,
        "settings": {
            "strategy": config.RECON_STRATEGY,
            "account": config.RECON_ACCOUNT,
            "fund_size": config.RECON_FUND_SIZE,
            "price_tolerance": config.RECON_PRICE_TOLERANCE,
            "quantity_tolerance": config.RECON_QUANTITY_TOLERANCE,
            "income_tolerance": config.RECON_INCOME_TOLERANCE,
            "materiality_bp": config.RECON_MATERIALITY_BP,
            "demo_seed": config.RECON_DEMO_SEED,
        },
        "window": result["window"],
        "demo": {
            "plants": [{k: str(v) for k, v in asdict(p).items()} for p in result["plants"]],
            "breaks": json.loads(breaks),
            "score": result["demo_score"],
        },
        "scenarios": {
            "count": len(scenarios),
            "passed": int(scenarios["passed"].sum()),
            "false_alarms": int(scenarios["false_alarms"].sum()),
            "failed_seeds": [int(s) for s in scenarios.loc[~scenarios["passed"], "seed"]],
        },
        "clean": {
            "window_breaks": len(result["clean_breaks"]),
            "full_period": result["full_period"],
        },
        "status": status,
        "failures": result["failures"],
    }


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def _dates(first: str, last: str) -> str:
    return first[:10] if first[:10] == last[:10] else f"{first[:10]} to {last[:10]}"


def _cause(cause: str, kind: str) -> str:
    kind = kind.replace("_", " ")
    return cause if kind == cause.lower() else f"{cause}: {kind}"


def render(summary: dict) -> str:
    w, demo, sc, clean = summary["window"], summary["demo"], summary["scenarios"], summary["clean"]
    s, settings = demo["score"], summary["settings"]
    full = clean["full_period"].values()
    failed = f"; failed seeds: {sc['failed_seeds']}." if sc["failed_seeds"] else "."
    lines = [
        "# Reconciliation against a synthetic administrator",
        "",
        f"Snapshot `{summary['snapshot_hash']}` · {settings['strategy'].replace('_', ' ')}, "
        "account "
        f"{settings['account']}, a notional {settings['fund_size'] / 1e6:.0f}m USD on "
        f"{w['first']} · {w['days']} trading days to {w['last']} · {w['positions']} "
        f"position-days, {w['ex_dates']} dividend payments.",
        "",
        "**Synthetic data.** The administrator file is built from our own book, rounded as an "
        "administrator reports it (whole shares, cents), with five breaks planted on purpose. "
        "The split is invented: no ETF in the universe split in this window "
        f"(real splits found: {w['real_splits']}). This tests the detector, not a real vendor.",
        "",
        "## Result",
        "",
        f"- Demo: {s['detected']} of {s['planted']} planted breaks found, {s['classified']} "
        f"correctly classified, {s['false_alarms']} other breaks.",
        f"- {sc['passed']} of {sc['count']} random placements (seeds 1 to {sc['count']}) found "
        f"and classified all five with no other break{failed} The placements vary tickers and "
        "dates; each break is planted exactly as the generator defines it (an exact 2-for-1 "
        "split, an exact one-day lag, a dividend set to zero, an identical copy).",
        f"- Clean file: {clean['window_breaks']} breaks in the window; over the full back-test, "
        f"{sum(v['breaks'] for v in full)} breaks across "
        f"{sum(v['positions'] for v in full):,} position-days and {len(full)} strategies. "
        "This is expected by construction: the tolerances are wider than rounding. It shows "
        "that no check fires on rounding, dividends or real splits over 18 years, not that "
        "the detector copes with a real vendor's noise.",
        "",
        "## Break register",
        "",
    ]
    rows = [
        [
            b["break_id"],
            b["ticker"],
            _dates(b["first"], b["last"]),
            b["check"],
            _cause(b["cause"], b["kind"]),
            f"{b['materiality_bp']:.2f}" + (" (material)" if b["material"] else ""),
            b["evidence"],
        ]
        for b in demo["breaks"]
    ]
    header = ["ID", "ETF", "Dates", "Caught by", "Cause", "Size, bp of NAV", "Evidence"]
    lines += _table(header, rows)
    lines += ["", "Suggested fixes:", ""]
    lines += [f"- {b['break_id']}: {b['action']}" for b in demo["breaks"]]
    lines += ["", "## What was planted", ""]
    planted = [
        [p["kind"].replace("_", " "), p["ticker"], _dates(p["first"], p["last"])]
        for p in demo["plants"]
    ]
    lines += _table(["Break", "ETF", "Dates"], planted)
    lines += ["", "## Clean file over the full back-test", ""]
    lines += _table(
        ["Strategy", "Days", "Position-days", "Breaks"],
        [
            [n, str(v["days"]), f"{v['positions']:,}", str(v["breaks"])]
            for n, v in clean["full_period"].items()
        ],
    )
    lines += ["", "## Validation status across the build", ""]
    status = [[r["check"], r["status"], r["detail"]] for r in summary["status"]]
    lines += _table(["Check", "Status", "Detail"], status)
    lines += [
        "",
        "## How to read this",
        "",
        "- A difference is anything rounding cannot explain: price more than one cent apart, "
        "quantity more than one share, income more than one cent, or a record in one source only.",
        "- Size is the largest daily value difference in basis points of that day's NAV; "
        f"{settings['materiality_bp']:g}bp or more is material. A small break is still a break: "
        "it is wrong, just not large.",
        "- Limitations: one account; the borrowing line is a loan and is not reconciled; the "
        "administrator's market value is checked only through its quantity and price; both "
        "sources share our prices, so this shows the detector works, not that a real "
        "administrator agrees with us.",
    ]
    if summary["failures"]:
        lines += ["", "## Failures", ""] + [f"- {f}" for f in summary["failures"]]
    return "\n".join(lines) + "\n"


def main(
    argv: list[str] | None = None, data_dir: Path = data.DATA_DIR, reports_dir: Path = REPORTS_DIR
) -> int:
    """`make quality`: reconcile the book against a synthetic administrator with planted breaks."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--snapshot", help="snapshot hash (default: latest that passed)")
    args = parser.parse_args(argv)
    snapshot = args.snapshot or data.latest_passing_snapshot(data_dir)
    prices = data.load_prices(data_dir, snapshot)
    close = data.load_close(data_dir, snapshot)
    result = run(prices, close, data.load_macro(data_dir, snapshot))
    status = validation_status(snapshot, data_dir, reports_dir.parent)
    summary = summarise(snapshot, result, status)
    folder = reports_dir / snapshot
    folder.mkdir(parents=True, exist_ok=True)
    register(result["demo_breaks"]).to_csv(folder / "break_register.csv", index=False)
    result["scenarios"].to_csv(folder / "scenarios.csv", index=False)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    (folder / "summary.md").write_text(render(summary))
    private = data_dir / "quality" / snapshot  # built from licensed prices: never committed
    private.mkdir(parents=True, exist_ok=True)
    admin = result["demo_admin"].assign(date=lambda f: f["date"].dt.date)
    admin.to_csv(private / "administrator_positions.csv", index=False)
    print(f"Reconciliation report: {folder / 'summary.md'} ({len(summary['failures'])} failures)")
    return 1 if summary["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
