"""Live market levels for the dashboard's portfolio (P1, P13, Step D1).

    refresh -> data/live/<hash>/  closes, adjusted closes and levels, validated, with a manifest
               data/live/latest   the hash in use; changed only after the new data passes
    load    -> the tables, re-hashed, so an edited file is refused
    at      -> a `Market`: what was known at the close of one day

"Live" means the latest daily close and the latest published level, each with its own date.
Vendor prices stay in this git-ignored folder. The 12-fund back-test keeps its own snapshot.
"""

from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path

import pandas as pd

from plab import config, data
from plab.findings import Finding
from plab.valuation import Market

LIVE_DIR = data.DATA_DIR / config.LIVE_DIR
_get_soon = partial(data.http_get, timeout=config.LIVE_HTTP_SECONDS)  # someone is waiting
TABLES = ("close", "adjusted", "levels", "splits")


@dataclass(frozen=True)
class Tables:
    snapshot: str
    close: pd.DataFrame  # date x ticker
    adjusted: pd.DataFrame
    levels: pd.DataFrame  # series, date, value (decimals)
    splits: pd.DataFrame  # ticker, date, factor: new shares per old share


@dataclass(frozen=True)
class Refresh:
    snapshot: str
    findings: list[Finding]


def tickers() -> list[str]:
    """Every price a holding uses, directly or as an index, plus the ones ready to add."""
    held = {terms[key] for *_, terms in config.LIVE_HOLDINGS
            for key in ("ticker", "index", "peer") if key in terms}
    return sorted(held | set(config.LIVE_CANDIDATES))


def _download(get: data.Get) -> tuple[dict, dict]:
    fred_key, price_key = data.read_key("FRED_API_KEY"), data.read_key("PRICE_DATA_API_KEY")

    def prices(ticker: str) -> list[dict]:
        return data.fetch_tiingo(ticker, price_key, get, config.LIVE_HISTORY_START)

    def level(series: str) -> pd.DataFrame:
        return data.parse_fred(data.fetch_fred(series, fred_key, False, get))

    names, series = tickers(), list(config.LIVE_LEVELS_AT_START)
    with ThreadPoolExecutor(config.LIVE_DOWNLOAD_WORKERS) as pool:
        raw = dict(zip(names, pool.map(prices, names), strict=True))
        levels = dict(zip(series, pool.map(level, series), strict=True))
    # On some holidays the vendor repeats every last close with no volume (P1).
    holidays = data.untraded_days(raw)
    quotes = {}
    for ticker, rows in raw.items():
        traded = [r for r in rows if r["date"][:10] not in holidays]
        splits = [(ticker, pd.Timestamp(r["date"][:10]), float(r["splitFactor"]))
                  for r in traded if r.get("splitFactor", 1.0) != 1.0]
        quotes[ticker] = data.parse_tiingo(traded), splits
    return quotes, levels


def _levels(raw: dict[str, pd.DataFrame]) -> pd.DataFrame:
    frames = []
    for series, table in raw.items():
        scale = 1.0 if series in config.LIVE_NOT_PERCENT else 0.01
        rows = table.dropna(subset=["value"])
        rows = rows[rows["date"] >= pd.Timestamp(config.LIVE_HISTORY_START)]
        frames.append(pd.DataFrame({"series": series, "date": rows["date"],
                                    "value": rows["value"] * scale}))
    return pd.concat(frames, ignore_index=True)


def validate(close: pd.DataFrame, levels: pd.DataFrame) -> list[Finding]:
    """The price rules the back-test uses, plus the age of each level."""
    findings = data.validate_prices(close, tickers())
    last_close = close.index[-1]
    for series in config.LIVE_LEVELS_AT_START:
        dates = levels.loc[levels["series"] == series, "date"]
        if dates.empty:
            findings.append(Finding("macro_coverage", "critical", series, None, "no values"))
            continue
        age = (last_close - dates.max()).days
        if age > config.LIVE_MAX_AGE_EXCEPTIONS.get(series, config.LIVE_MAX_AGE_DAYS):
            findings.append(Finding("stale_level", "high", series, dates.max().date(),
                                    f"{age} days older than the latest close"))
    return findings


def refresh(folder: Path = LIVE_DIR, get: data.Get = data.http_get) -> Refresh:
    """Download, validate and save. If anything fails, the data already in use stays in use."""
    downloaded, raw_levels = _download(get)
    prices = {t: table for t, (table, _) in downloaded.items()}
    splits = pd.DataFrame([s for _, found in downloaded.values() for s in found],
                          columns=["ticker", "date", "factor"])
    splits["date"] = pd.to_datetime(splits["date"])
    splits["factor"] = splits["factor"].astype(float)
    findings = [f for t, table in prices.items() for f in data.duplicate_dates(table, t)]
    if data.blocking(findings):
        raise data.ValidationError(_describe(data.blocking(findings)))
    close = pd.DataFrame({t: p["close"] for t, p in prices.items()}).sort_index()
    adjusted = pd.DataFrame({t: p["adjClose"] for t, p in prices.items()}).sort_index()
    levels = _levels(raw_levels)
    # Splits make raw closes jump, so moves are checked on adjusted prices.
    findings += validate(adjusted, levels)
    if data.blocking(findings):
        raise data.ValidationError(_describe(data.blocking(findings)))

    tables = dict(zip(TABLES, (close, adjusted, levels, splits), strict=True))
    snapshot = data.content_hash(tables)
    target = folder / snapshot
    target.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_parquet(target / f"{name}.parquet")
    (target / "manifest.json").write_text(json.dumps({
        "snapshot": snapshot,
        "downloaded": datetime.now(UTC).isoformat(timespec="seconds"),
        "last_close": str(close.index[-1].date()),
        "level_dates": {s: str(g["date"].max().date()) for s, g in levels.groupby("series")},
        "findings": [f"{f.severity}: {f.rule} {f.subject} {f.date} {f.detail}" for f in findings],
    }, indent=2) + "\n")
    (folder / "latest").write_text(snapshot + "\n")
    return Refresh(snapshot, findings)


def _describe(findings: list[Finding]) -> str:
    shown = "; ".join(f"{f.subject} {f.rule} {f.date or ''}: {f.detail}" for f in findings[:5])
    return f"{len(findings)} blocking finding(s): {shown}"


def load(folder: Path = LIVE_DIR) -> Tables:
    pointer = folder / "latest"
    if not pointer.exists():
        raise data.ValidationError("no live market data yet; run `make live`")
    return _open(folder, pointer.read_text().strip())


def _open(folder: Path, snapshot: str) -> Tables:
    files = {name: folder / snapshot / f"{name}.parquet" for name in TABLES}
    if not all(path.exists() for path in files.values()):
        raise data.ValidationError(f"live data {snapshot} is incomplete; run `make live`")
    tables = {name: pd.read_parquet(path) for name, path in files.items()}
    if data.content_hash(tables) != snapshot:
        raise data.ValidationError(f"live data {snapshot} does not match its hash; refresh it")
    return Tables(snapshot, **tables)


def fetch_quotes(get: data.Get = _get_soon) -> list[dict]:
    """The latest quote for every ticker, in one request (a full refresh takes one for each)."""
    key = data.read_key("PRICE_DATA_API_KEY")
    url = config.LIVE_QUOTES_URL.format(tickers=",".join(tickers()))
    body = data._request("quotes", url, {"Authorization": f"Token {key}"}, get)
    if not isinstance(body, list):
        raise data._vendor_error("quotes", body, "detail", key)
    return body


@dataclass(frozen=True)
class Quoted:
    market: Market | None  # None if nothing has traded since the saved close
    traded: int = 0  # tickers with a new price
    day: date | None = None  # the latest date stamped on a quote
    largest_gap: float = 0.0  # between a quote's previous close and ours


def with_quotes(tables: Tables, rows: list[dict]) -> Quoted:
    """The market on the latest quotes.

    A quote's own timestamp is not proof of trading: on 2026-12-25 the vendor stamped the previous
    close with the holiday's date. So a ticker's quote is used only if it is dated after our saved
    close and has volume; otherwise the ticker keeps its saved close and that close's date.

    A quote that is used must follow our saved close. A gap means a split or a day we never saved,
    and so does a very large move; both need the full download (`make live`). Adjusted prices move
    by the same ratio, which leaves out a dividend paid today until that download.
    """
    names, quotes = tickers(), {str(q.get("ticker")).upper(): q for q in rows}
    days = {t: _quote_day(quotes.get(t, {})) for t in names}
    bad = [t for t in names if days[t] is None
           or not all(_is_price(quotes[t].get(k)) for k in ("tngoLast", "prevClose"))]
    if bad:
        raise data.ValidationError(f"no usable quote for {', '.join(bad)}")
    saved, latest = at(tables), max(days.values())
    dated = [t for t in names if days[t] > saved.day]
    if dated and all(quotes[t].get("volume") is None for t in dated):
        raise data.ValidationError("the quotes give no volume, so they do not show any trading")
    new = [t for t in dated if quotes[t].get("volume")]
    if not new:
        return Quoted(None, day=latest)

    gap = {t: abs(quotes[t]["prevClose"] / saved.close[t] - 1) for t in new}
    ratio = {t: quotes[t]["tngoLast"] / saved.close[t] for t in new}
    broken = [t for t in new if gap[t] > config.LIVE_QUOTES_TOLERANCE
              or abs(ratio[t] - 1) > config.LIVE_QUOTES_MAX_MOVE]
    if broken:
        raise data.ValidationError(
            f"the saved closes are from {saved.day} and do not lead up to these quotes "
            f"({', '.join(broken)}); run `make live`, then refresh again")
    levels, dates, notes = dict(saved.levels), saved.dates | {t: days[t] for t in new}, saved.notes
    if "SPY" in ratio:
        levels["SP500"] *= ratio["SPY"]
        dates["SP500"] = days["SPY"]
        notes = notes | {"SP500": f"FRED SP500, moved with SPY to {days['SPY']}"}
    now = replace(
        saved, day=max(days[t] for t in new), levels=levels, dates=dates, notes=notes,
        close=saved.close | {t: float(quotes[t]["tngoLast"]) for t in new},
        adjusted=saved.adjusted | {t: saved.adjusted[t] * ratio[t] for t in new},
    )
    return Quoted(now, len(new), latest, max(gap.values()))


def _quote_day(quote: dict) -> date | None:
    """The New York date of a quote, or None if it has no readable time."""
    stamp = pd.to_datetime(quote.get("timestamp"), utc=True, errors="coerce")
    return None if pd.isna(stamp) else stamp.tz_convert(config.LIVE_QUOTES_TIMEZONE).date()


def _is_price(x: object) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def newest(folder: Path = LIVE_DIR) -> str:
    """The snapshot `load` would give now, so a running server can see that it has changed."""
    pointer = folder / "latest"
    return pointer.read_text().strip() if pointer.exists() else ""


def _row(table: pd.DataFrame, day: date) -> dict[str, float]:
    """The last row on or before `day`, without tickers that had no price that day."""
    known = table.loc[:pd.Timestamp(day)]
    if known.empty:
        raise data.ValidationError(f"no prices on or before {day}")
    return known.iloc[-1].dropna().astype(float).to_dict()


def at(tables: Tables, day: date | None = None) -> Market:
    """The market at the close of `day` (default: the latest close), with nothing dated later.

    Levels are chosen by the day they describe. Some are published a day or more after that, so
    this is for valuing the portfolio now, not for a point-in-time back-test (P2)."""
    day = day or tables.close.index[-1].date()
    close, adjusted = _row(tables.close, day), _row(tables.adjusted, day)
    priced = tables.close.loc[:pd.Timestamp(day)].index[-1].date()
    known = tables.levels[tables.levels["date"] <= pd.Timestamp(day)]
    latest = known.sort_values("date").groupby("series").tail(1).set_index("series")
    levels = latest["value"].astype(float).to_dict()
    dates = {s: d.date() for s, d in latest["date"].items()}
    notes = {}
    # The index level arrives after share prices; bring it to the same close, or the put would
    # be priced on an older index than the S&P 500 holding beside it.
    if "SP500" in levels and dates["SP500"] < priced:
        levels["SP500"] *= adjusted["SPY"] / _row(tables.adjusted, dates["SP500"])["SPY"]
        notes["SP500"] = f"FRED SP500, moved with SPY since {dates['SP500']}"
        dates["SP500"] = priced
    since = tables.splits[(tables.splits["date"] > pd.Timestamp(config.LIVE_START))
                          & (tables.splits["date"] <= pd.Timestamp(day))]
    splits = since.groupby("ticker")["factor"].prod().to_dict()
    return Market(
        day=priced,
        close=close,
        adjusted=adjusted,
        anchors={d: _row(tables.adjusted, d) for d in (config.LIVE_START, config.LIVE_REPORTED)
                 if d <= day},
        levels=levels,
        dates={t: priced for t in close} | dates,
        start_close=_row(tables.close, config.LIVE_START) if config.LIVE_START <= day else {},
        splits=splits,
        dividends=_dividends(tables, day, splits) if config.LIVE_START < day else {},
        notes=notes,
    )


def _dividends(tables: Tables, day: date, splits: dict[str, float]) -> dict[str, float]:
    """How much one share's worth has grown from dividends put back into it since the start: the
    growth of the adjusted price over that of the close, splits included. Those without any are
    left out."""
    (c0, a0), (c1, a1) = ((_row(tables.close, d), _row(tables.adjusted, d))
                          for d in (config.LIVE_START, day))
    grown = {t: (a1[t] / a0[t]) / (c1[t] * splits.get(t, 1.0) / c0[t])
             for t in c1 if t in a1 and t in a0 and t in c0}
    return {t: x for t, x in grown.items() if abs(x - 1) > config.LIVE_DIVIDEND_MIN}


def levels_in_use(day: date, folder: Path = LIVE_DIR) -> pd.DataFrame | None:
    """The levels the portfolio was valued on after the close of `day`: those of the last download
    that ended on it, or None. Many levels are published late, so a later download knows more about
    that day than anyone did at the time. An older download is not used instead: every move since
    then would count as one day's change."""
    snapshot = download_for(day, folder)
    return _open(folder, snapshot).levels if snapshot else None


def download_for(day: date, folder: Path = LIVE_DIR) -> str | None:
    """The last undamaged download that ended on the close of `day`."""
    found = []
    for path in folder.glob("*/manifest.json"):
        try:
            m = json.loads(path.read_text())
            if date.fromisoformat(m["last_close"]) == day:
                found.append((datetime.fromisoformat(m["downloaded"]), path.parent.name))
        except (OSError, ValueError, KeyError):
            continue  # a damaged download is not used here either
    for _, snapshot in sorted(found, reverse=True):
        try:
            _open(folder, snapshot)
            return snapshot
        except (data.ValidationError, OSError, ValueError):  # changed, unreadable or cut short
            continue
    return None


def warnings(market: Market, today: date) -> list[str]:
    """Prices or levels too old to call current, judged on the day they are used."""
    out = []
    if (today - market.day).days > config.LIVE_MAX_PRICE_AGE_DAYS:
        out.append(f"prices are from {market.day}")
    for series, name in config.LIVE_LEVEL_NAMES.items():
        limit = config.LIVE_MAX_AGE_EXCEPTIONS.get(series, config.LIVE_MAX_AGE_DAYS)
        if series in market.dates and (today - market.dates[series]).days > limit:
            out.append(f"{name} is from {market.dates[series]}")
    return out


def at_start(tables: Tables) -> Market:
    """The start date with the approved levels, so later revisions cannot change the units."""
    start = at(tables, config.LIVE_START)
    return Market(start.day, start.close, start.adjusted, start.anchors,
                  dict(config.LIVE_LEVELS_AT_START), start.dates, start.start_close)
