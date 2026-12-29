"""Data layer: download, validate, version and load prices and macro series (P1, P2).

The flow is one direction only:

    download -> data/raw/<run>/   vendor responses, never edited
    build    -> data/clean/<hash>/  tables used by every engine
                data/manifests/<hash>.json and .md  what was built and what was wrong with it

The hash covers the cleaned values only, so the same vendor values always give the same
hash, whichever day they were downloaded. Loading recomputes it, so an edited table is refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from plab import cfnai_archive, config
from plab.findings import Finding

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RUN_FORMAT = "%Y%m%dT%H%M%S%fZ"
Get = Callable[[str, dict[str, str]], object]


class DownloadError(RuntimeError):
    """A source could not be reached or a key is missing. Messages never contain keys."""


class ValidationError(RuntimeError):
    """Raised when something asks for data that did not pass validation (P1)."""


@dataclass(frozen=True)
class BuildResult:
    snapshot_hash: str
    findings: list[Finding]
    blocking: list[Finding]


# --- download ----------------------------------------------------------------------


def read_key(name: str, env_file: Path = Path(".env")) -> str:
    """Return an API key from the environment, falling back to a local .env file."""
    value = os.environ.get(name, "")
    if not value and env_file.exists():
        for line in env_file.read_text().splitlines():
            key, _, rest = line.partition("=")
            if key.strip() == name:
                value = rest.strip().strip("\"'")
    if not value:
        raise DownloadError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value


def http_get(url: str, headers: dict[str, str],
             timeout: float = config.HTTP_TIMEOUT_SECONDS) -> object:
    request = urllib.request.Request(url, headers={"User-Agent": "plab", **headers})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _request(label: str, url: str, headers: dict[str, str], get: Get) -> object:
    try:
        return get(url, headers)
    except Exception as error:
        # The URL can hold a key, so neither it nor the original error is passed on.
        status = getattr(error, "code", type(error).__name__)
        raise DownloadError(f"Download of {label} failed ({status})") from None


def _vendor_error(label: str, body: object, message_field: str, secret: str) -> DownloadError:
    """Turn a vendor's error body into a readable error with the key blanked out."""
    message = body.get(message_field) if isinstance(body, dict) else None
    text = str(message or f"unexpected {type(body).__name__} response")[:200]
    return DownloadError(f"Download of {label} failed: {text.replace(secret, '***')}")


def fetch_tiingo(
    ticker: str, token: str, get: Get = http_get, start: date = config.DATA_START
) -> list[dict]:
    query = urllib.parse.urlencode({"startDate": start.isoformat()})
    url = f"{config.TIINGO_URL.format(ticker=ticker)}?{query}"
    body = _request(ticker, url, {"Authorization": f"Token {token}"}, get)
    if not isinstance(body, list):
        raise _vendor_error(ticker, body, "detail", token)
    return body


def fetch_fred(series: str, key: str, vintages: bool, get: Get = http_get) -> list[dict]:
    """Fetch a FRED series; with vintages=True, every value ever published (ALFRED)."""
    params = {
        "series_id": series,
        "api_key": key,
        "file_type": "json",
        "limit": config.FRED_PAGE_SIZE,
    }
    if vintages:
        params |= {"realtime_start": "1776-07-04", "realtime_end": "9999-12-31"}
    rows: list[dict] = []
    while True:
        url = f"{config.FRED_URL}?{urllib.parse.urlencode(params | {'offset': len(rows)})}"
        page = _request(series, url, {}, get)
        if not isinstance(page, dict) or "observations" not in page:
            raise _vendor_error(series, page, "error_message", key)
        rows += page["observations"]
        if not page["observations"] or len(rows) >= page["count"]:
            return rows


def download(raw_root: Path, get: Get = http_get) -> Path:
    """Save every source response to a new folder. A failed run leaves nothing behind."""
    fred_key, price_key = read_key("FRED_API_KEY"), read_key("PRICE_DATA_API_KEY")
    run = raw_root / datetime.now(UTC).strftime(RUN_FORMAT)
    partial = run.with_suffix(".partial")
    partial.mkdir(parents=True)
    try:
        for ticker in config.UNIVERSE:
            rows = fetch_tiingo(ticker, price_key, get)
            (partial / f"price_{ticker}.json").write_text(json.dumps(rows))
        for series in config.VINTAGE_SERIES + config.LATEST_SERIES:
            rows = fetch_fred(series, fred_key, series in config.VINTAGE_SERIES, get)
            (partial / f"macro_{series}.json").write_text(json.dumps(rows))
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return partial.rename(run)


# --- parsing and point-in-time -------------------------------------------------------


def parse_tiingo(rows: list[dict]) -> pd.DataFrame:
    """Daily close and dividend/split adjusted close, indexed by date. Duplicates are kept."""
    index = pd.to_datetime([row["date"][:10] for row in rows])
    values = {col: [row[col] for row in rows] for col in ("close", "adjClose")}
    return pd.DataFrame(values, index=index, dtype=float).sort_index(kind="stable")


def untraded_days(raw: dict[str, list[dict]]) -> set[str]:
    """Dates on which no fund traded. On some holidays the vendor repeats every fund's last
    close with zero volume (2026-12-25), which is not a trading day. A quiet day for one fund
    alone (EMB, 2008-02-20) keeps its price, and a row that states no volume counts as traded.
    """
    rows = [row for fund in raw.values() for row in fund]
    traded = {row["date"][:10] for row in rows if row.get("volume") != 0}
    return {row["date"][:10] for row in rows} - traded


def parse_fred(rows: list[dict]) -> pd.DataFrame:
    """One row per (observation date, publication date). FRED writes missing values as '.'."""
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime([row["date"] for row in rows]),
            "published": pd.to_datetime([row["realtime_start"] for row in rows]),
            "value": pd.to_numeric([row["value"] for row in rows], errors="coerce"),
        }
    )
    return frame.sort_values(["date", "published"], ignore_index=True)


def as_of_series(vintages: pd.DataFrame, as_of: date) -> pd.Series:
    """The series exactly as it looked on `as_of` (P2).

    Each period takes its most recent value published by then. If that value is missing
    (withdrawn), the result is NaN: an earlier figure is not brought back.
    """
    known = vintages[vintages["published"] <= pd.Timestamp(as_of)]
    latest = known.sort_values(["date", "published"]).drop_duplicates("date", keep="last")
    return latest.set_index("date")["value"]


# --- validation --------------------------------------------------------------------


def validate_prices(prices: pd.DataFrame, universe: list[str]) -> list[Finding]:
    """Check a date-by-ticker price panel. Trading days are days any asset has a price."""
    findings: list[Finding] = []
    trading_days = prices.dropna(how="all").index
    for ticker in universe:
        series = prices[ticker].dropna() if ticker in prices else pd.Series(dtype=float)

        def add(rule, severity, day, detail, subject=ticker):
            findings.append(Finding(rule, severity, subject, day and day.date(), detail))

        if series.empty:
            add("missing_price", "critical", None, "no price history at all")
            continue
        for day in trading_days[trading_days >= series.index[0]].difference(series.index):
            add("missing_price", "critical", day, "no price on a trading day")
        for day, price in series[series <= 0].items():
            add("non_positive_price", "critical", day, f"price {price}")

        # Volatility uses earlier returns only, so later data cannot change a past flag.
        returns = series.pct_change()
        sigma = (
            returns.rolling(config.OUTLIER_WINDOW_DAYS, min_periods=config.OUTLIER_MIN_OBSERVATIONS)
            .std()
            .shift(1)
        )
        large = (sigma > 0) & (returns.abs() > config.OUTLIER_SIGMAS * sigma)
        for day in returns[large].index:
            add("large_move", "high", day, f"return {returns[day]:+.2%}")

        # One finding per run of identical closes, on the day it becomes stale.
        if ticker in config.STALE_CHECK_EXEMPT:
            continue
        run_id = series.ne(series.shift()).cumsum()
        position = series.groupby(run_id).cumcount() + 1
        for day in series[position == config.STALE_PRICE_DAYS].index:
            add("stale_price", "high", day, f"unchanged for {config.STALE_PRICE_DAYS} days")
    return findings


def validate_coverage(prices: pd.DataFrame, universe: list[str], needed_from: date) -> list:
    """Every asset must have prices from the back-test start (a short history is critical)."""
    latest_allowed = pd.Timestamp(needed_from + timedelta(days=config.PRICE_COVERAGE_GRACE_DAYS))
    findings = []
    for ticker in universe:
        series = prices[ticker].dropna() if ticker in prices else pd.Series(dtype=float)
        if not series.empty and series.index[0] > latest_allowed:
            first = series.index[0].date()
            detail = f"first price {first}; prices are needed from {needed_from}"
            findings.append(Finding("price_coverage", "critical", ticker, first, detail))
    return findings


def duplicate_dates(frame: pd.DataFrame, subject: str) -> list[Finding]:
    return [
        Finding("duplicate_date", "critical", subject, day.date(), "date appears more than once")
        for day in frame.index[frame.index.duplicated()].unique()
    ]


def compare_sources(primary: pd.DataFrame, second: pd.DataFrame) -> list[Finding]:
    """Flag dates where two vendors' unadjusted closes differ by more than the tolerance."""
    primary, second = primary.align(second, join="inner")
    gap = (second / primary - 1).abs()
    return [
        Finding("second_source", "medium", ticker, day.date(), f"differs by {value:.2%}")
        for ticker in gap.columns
        for day, value in gap[ticker][gap[ticker] > config.SECOND_SOURCE_TOLERANCE].items()
    ]


def validate_vintages(series: str, vintages: pd.DataFrame, needed_from: date) -> list[Finding]:
    """Check macro vintages can support point-in-time use from `needed_from` (P2).

    The vintage series are monthly, so a value must be published after its month ends.
    """
    period_end = vintages["date"] + pd.offsets.MonthEnd(0)
    findings = [
        Finding(
            "vintage_order",
            "critical",
            series,
            row.date.date(),
            f"published {row.published.date()}, before the month it describes ended",
        )
        for row in vintages[vintages["published"] <= period_end].itertuples()
    ]
    first = vintages["published"].min()
    if pd.isna(first) or first.date() > needed_from:
        day = None if pd.isna(first) else first.date()
        detail = f"first vintage {day}; point-in-time values are needed from {needed_from}"
        findings.append(Finding("vintage_coverage", "critical", series, day, detail))
    return findings


def validate_macro(series: str, table: pd.DataFrame, needed_from: date | None) -> list:
    """A macro series must have values, starting no later than `needed_from` if given."""
    observed = table.dropna(subset=["value"])
    if observed.empty:
        return [Finding("macro_coverage", "critical", series, None, "no values")]
    first = observed["date"].min().date()
    if needed_from and first > needed_from:
        detail = f"first value {first}; values are needed from {needed_from}"
        return [Finding("macro_coverage", "critical", series, first, detail)]
    return []


def _exception_reasons(known) -> dict:
    known = config.KNOWN_EXCEPTIONS if known is None else known
    return {(rule, subject, day): reason for rule, subject, day, reason in known}


def blocking(findings: list[Finding], known=None) -> list[Finding]:
    """Critical findings that nobody has investigated and recorded."""
    reasons = _exception_reasons(known)
    return [
        f
        for f in findings
        if f.severity == "critical" and (f.rule, f.subject, f.date) not in reasons
    ]


def excused(findings: list[Finding], known=None) -> list[tuple[Finding, str]]:
    """Critical findings let through by a recorded exception, with the recorded reason."""
    reasons = _exception_reasons(known)
    return [
        (f, reasons[(f.rule, f.subject, f.date)])
        for f in findings
        if f.severity == "critical" and (f.rule, f.subject, f.date) in reasons
    ]


# --- build and load ------------------------------------------------------------------


def content_hash(tables: dict[str, pd.DataFrame]) -> str:
    """Hash table contents, independent of row order, column order and file format."""
    digest = hashlib.sha256()
    for name in sorted(tables):
        table = tables[name].sort_index().sort_index(axis=1)
        digest.update(name.encode())
        digest.update(table.to_csv(float_format="%.10g", lineterminator="\n").encode())
    return digest.hexdigest()[:16]


def raw_hash(raw_run: Path) -> str:
    """Hash of the vendor files exactly as received, for the audit trail."""
    digest = hashlib.sha256()
    for path in sorted(raw_run.glob("*.json")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def build(raw_run: Path, data_dir: Path = DATA_DIR) -> BuildResult:
    """Turn one raw download into cleaned tables, a manifest and a validation report."""

    def read(name):
        return json.loads((raw_run / f"{name}.json").read_text())

    findings: list[Finding] = []
    quotes = {}
    raw = {ticker: read(f"price_{ticker}") for ticker in config.UNIVERSE}
    holidays = untraded_days(raw)
    for ticker, rows in raw.items():
        quote = parse_tiingo([row for row in rows if row["date"][:10] not in holidays])
        findings += duplicate_dates(quote, ticker)
        quotes[ticker] = quote[~quote.index.duplicated(keep="last")]

    series_ids = config.VINTAGE_SERIES + config.LATEST_SERIES
    archive_path = data_dir / config.CFNAI_ARCHIVE_FILE
    reconciliation = None  # archive missing: the vintage coverage check then blocks
    tables = {
        "prices_adjusted": pd.DataFrame({t: q["adjClose"] for t, q in quotes.items()}),
        "prices_close": pd.DataFrame({t: q["close"] for t, q in quotes.items()}),
    }
    for series in series_ids:
        table = parse_fred(read(f"macro_{series}"))
        if series not in config.VINTAGE_SERIES:
            # FRED stamps today's date as `published` for current values. Keeping it would
            # change the hash on every download even when no value changed.
            table = table.drop(columns="published").reset_index(drop=True)
        else:
            table["source"] = "ALFRED"
        if series == config.GROWTH_SERIES and archive_path.exists():
            archive = cfnai_archive.read_archive(archive_path)
            reconciliation = cfnai_archive.reconciliation_summary(table, archive)
            table, archive_findings = cfnai_archive.merge(table, archive)
            findings += archive_findings
        tables[f"macro_{series}"] = table

    universe = list(config.UNIVERSE)
    findings += validate_prices(tables["prices_adjusted"], universe)
    findings += validate_coverage(tables["prices_adjusted"], universe, config.BACKTEST_START)
    close = tables["prices_close"]
    findings += [
        Finding("non_positive_price", "critical", t, day.date(), f"unadjusted close {p}")
        for t in close
        for day, p in close[t][close[t] <= 0].items()
    ]
    for series in series_ids:
        table = tables[f"macro_{series}"]
        findings += validate_macro(series, table, config.MACRO_REQUIRED_FROM[series])
        if series in config.VINTAGE_SERIES:
            findings += validate_vintages(series, table, config.BACKTEST_START)
    blocked, let_through = blocking(findings), excused(findings)
    snapshot = content_hash(tables)

    # Write to a temporary folder, then rename, so a half-written snapshot never exists.
    clean = data_dir / "clean" / snapshot
    staging = data_dir / "clean" / f".{snapshot}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for name, table in tables.items():
        table.to_parquet(staging / f"{name}.parquet")
    if clean.exists():
        shutil.rmtree(clean)
    staging.rename(clean)

    try:
        downloaded_at = datetime.strptime(raw_run.name, RUN_FORMAT).isoformat() + "Z"
    except ValueError:
        downloaded_at = None
    prices = tables["prices_adjusted"].dropna(how="all")
    rows = {f"price_{t}": len(q) for t, q in quotes.items()}
    rows |= {f"macro_{s}": len(tables[f"macro_{s}"]) for s in series_ids}
    manifest = {
        "snapshot_hash": snapshot,
        "as_of": str(prices.index.max().date()) if len(prices) else None,
        "download": raw_run.name,
        "downloaded_at": downloaded_at,
        "raw_hash": raw_hash(raw_run),
        "sources": {
            "prices": "Tiingo",
            "macro": "FRED and ALFRED",
            config.GROWTH_SERIES: "Chicago Fed release PDFs before ALFRED's first vintage"
            if archive_path.exists()
            else "ALFRED only",
        },
        "cfnai_archive_hash": hashlib.sha256(archive_path.read_bytes()).hexdigest()[:16]
        if archive_path.exists()
        else None,
        "rows": rows,
        "archive_reconciliation": reconciliation,
        "passed": not blocked,
        "blocking": [asdict(f) for f in blocked],
        "excused": [asdict(f) | {"reason": reason} for f, reason in let_through],
        "checks_not_run": ["second_source"],  # no second vendor chosen yet
    }
    manifests = data_dir / "manifests"
    manifests.mkdir(parents=True, exist_ok=True)
    (manifests / f"{snapshot}.json").write_text(json.dumps(manifest, indent=2, default=str))
    (manifests / f"{snapshot}.md").write_text(report(manifest, findings))
    return BuildResult(snapshot, findings, blocked)


def report(manifest: dict, findings: list[Finding]) -> str:
    blocked = {(f["rule"], f["subject"], f["date"]) for f in manifest["blocking"]}
    reasons = {(f["rule"], f["subject"], f["date"]): f["reason"] for f in manifest["excused"]}

    def status(f):
        key = (f.rule, f.subject, f.date)
        if key in blocked:
            return "**blocks**"
        return f"excused: {reasons[key]}" if key in reasons else "reported"

    lines = [
        f"# Validation report {manifest['snapshot_hash']}",
        "",
        f"Prices as of {manifest['as_of']}. Download {manifest['download']} "
        f"(raw hash {manifest['raw_hash']}). "
        f"Result: **{'passed' if manifest['passed'] else 'BLOCKED'}**.",
        "",
        f"Checks not run: {', '.join(manifest['checks_not_run'])}.",
        "",
        f"CFNAI archive against ALFRED: {manifest['archive_reconciliation']}.",
        "",
        "| Severity | Rule | Subject | Date | Detail | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    order = ("critical", "high", "medium")
    lines += [
        f"| {f.severity} | {f.rule} | {f.subject} | {f.date or ''} | {f.detail} | {status(f)} |"
        for f in sorted(findings, key=lambda f: (order.index(f.severity), f.rule, f.subject))
    ]
    return "\n".join(lines) + "\n"


def _read_snapshot(data_dir: Path, snapshot: str) -> dict[str, pd.DataFrame]:
    """All tables of a snapshot that passed validation and still matches its hash."""
    manifest = json.loads((data_dir / "manifests" / f"{snapshot}.json").read_text())
    if not manifest["passed"]:
        subjects = sorted({f["subject"] for f in manifest["blocking"]})
        raise ValidationError(f"Snapshot {snapshot} failed validation: {', '.join(subjects)}")
    clean = data_dir / "clean" / snapshot
    tables = {path.stem: pd.read_parquet(path) for path in clean.glob("*.parquet")}
    if content_hash(tables) != snapshot:
        raise ValidationError(f"Snapshot {snapshot} no longer matches its hash; rebuild it.")
    return tables


def latest_passing_snapshot(data_dir: Path) -> str:
    manifests = sorted((data_dir / "manifests").glob("*.json"), key=lambda p: p.stat().st_mtime)
    passing = [p.stem for p in manifests if json.loads(p.read_text())["passed"]]
    if not passing:
        raise ValidationError("No snapshot has passed validation. Run `make data`.")
    return passing[-1]


def load_prices(data_dir: Path, snapshot: str) -> pd.DataFrame:
    """Adjusted total-return prices, one column per ticker, from a snapshot that passed."""
    return _read_snapshot(data_dir, snapshot)["prices_adjusted"].sort_index(axis=1)


def load_close(data_dir: Path, snapshot: str) -> pd.DataFrame:
    """Unadjusted closes, one column per ticker: what an administrator prices positions at."""
    return _read_snapshot(data_dir, snapshot)["prices_close"].sort_index(axis=1)


def load_macro(data_dir: Path, snapshot: str) -> dict[str, pd.DataFrame]:
    """Macro series by id. Vintage series have a `published` column for `as_of_series`."""
    tables = _read_snapshot(data_dir, snapshot)
    return {s: tables[f"macro_{s}"] for s in config.VINTAGE_SERIES + config.LATEST_SERIES}


def main(argv: list[str] | None = None, data_dir: Path = DATA_DIR, get: Get = http_get) -> int:
    """`make data`: download (unless --offline), build, report. Exit 1 if blocked."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--offline", action="store_true", help="rebuild the latest raw download")
    args = parser.parse_args(argv)
    try:
        if args.offline:
            runs = sorted(p for p in (data_dir / "raw").glob("*Z") if p.is_dir())
            if not runs:
                raise DownloadError("No raw download to rebuild from. Run without --offline.")
            raw_run = runs[-1]
        else:
            raw_run = download(data_dir / "raw", get)
    except DownloadError as error:
        print(error)
        return 2
    result = build(raw_run, data_dir)
    print(
        f"Snapshot {result.snapshot_hash}: {len(result.findings)} findings, "
        f"{len(result.blocking)} blocking"
    )
    print(f"Report: {data_dir / 'manifests' / (result.snapshot_hash + '.md')}")
    return 1 if result.blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
