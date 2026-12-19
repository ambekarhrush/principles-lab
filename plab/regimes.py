"""Regime engine: label each month's growth and inflation direction as known at the time (P2, P3).

At each month-end the engine reads the latest values published by that day. It never uses a
figure for the month it is labelling, compares the latest month with an earlier one, and
names one of four quadrants. A tie counts as falling; missing history leaves the month
unlabelled rather than defaulting to falling.

The labels then describe how each asset behaved in each environment, which tests the asset
map in P4. All Weather does not time environments, so none of this is a trading signal.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from functools import cache
from pathlib import Path

import pandas as pd

from plab import config, data

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports" / "regimes"
DIRECTIONS = ("rising", "falling")
QUADRANTS = tuple(f"growth {g}, inflation {i}" for g in DIRECTIONS for i in DIRECTIONS)
UNLABELLED = "unlabelled"
BENCHMARK = "60/40"
Reader = Callable[[pd.Timestamp], pd.Series]  # month-end -> monthly series known by then


# --- reading what was known --------------------------------------------------------------


def vintage_reader(vintages: pd.DataFrame) -> Reader:
    """Read a vintage table (date, published, value) as it looked at a given month-end."""

    @cache
    def read(month_end: pd.Timestamp) -> pd.Series:
        return data.as_of_series(vintages, month_end)

    return read


def market_reader(daily: pd.DataFrame) -> Reader:
    """Monthly averages of a market series (date, value), for months complete by then.

    Market prices are not revised, so a month's average is known once the month ends.
    """
    values = daily.set_index("date")["value"]
    monthly = values.groupby(values.index.to_period("M")).mean()
    monthly.index = monthly.index.to_timestamp()

    def read(month_end: pd.Timestamp) -> pd.Series:
        return monthly[monthly.index + pd.offsets.MonthEnd(0) <= month_end]

    return read


def year_on_year(levels: pd.Series) -> pd.Series:
    """Change over the same month a year earlier, matched by date so gaps never misalign."""
    year_ago = levels.reindex(levels.index - pd.DateOffset(months=12)).to_numpy()
    return levels / year_ago - 1


def unchanged(series: pd.Series) -> pd.Series:
    return series


# --- labelling (P3) ----------------------------------------------------------------------


def _direction(series: pd.Series, lookback: int) -> dict:
    """Compare the latest month with `lookback` months earlier. None when either is missing."""
    if series.empty:
        return {"month": pd.NaT, "now": float("nan"), "then": float("nan"), "direction": None}
    latest = series.index.max()
    now = series[latest]
    then = series.get(latest - pd.DateOffset(months=lookback), float("nan"))
    known = pd.notna(now) and pd.notna(then)
    direction = ("rising" if now > then else "falling") if known else None
    return {"month": latest, "now": now, "then": then, "direction": direction}


def classify_regimes(
    month_ends: pd.DatetimeIndex,
    growth_at: Reader,
    inflation_at: Reader,
    growth_lookback: int = config.GROWTH_LOOKBACK_MONTHS,
    inflation_lookback: int = config.INFLATION_LOOKBACK_MONTHS,
    inflation_transform: Callable[[pd.Series], pd.Series] = year_on_year,
    lag: int = config.PUBLICATION_LAG_MONTHS,
) -> pd.DataFrame:
    """One row per month-end: the signals used, each direction, and the quadrant."""
    rows = []
    for month_end in month_ends:
        # Only months at least `lag` before the one being labelled may be used (P2).
        cutoff = (month_end.to_period("M") - lag).to_timestamp()

        def known(read: Reader, cutoff=cutoff, month_end=month_end) -> pd.Series:
            series = read(month_end)
            return series[series.index <= cutoff]

        g = _direction(known(growth_at), growth_lookback)
        i = _direction(inflation_transform(known(inflation_at)), inflation_lookback)
        both = g["direction"] and i["direction"]
        rows.append(
            {
                "growth_month": g["month"],
                "growth_now": g["now"],
                "growth_then": g["then"],
                "growth": g["direction"],
                "inflation_month": i["month"],
                "inflation_now": i["now"],
                "inflation_then": i["then"],
                "inflation": i["direction"],
                "regime": f"growth {g['direction']}, inflation {i['direction']}" if both else None,
            }
        )
    columns = list(rows[0]) if rows else ["growth", "inflation", "regime"]
    return pd.DataFrame(rows, index=month_ends, columns=columns)


# --- returns by environment -----------------------------------------------------------------


def monthly_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Simple returns from month-end prices. An unfinished final month is dropped.

    "Unfinished" means the last price is before the month's last weekday. Exchange holidays
    are not known here, so a complete month ending on a holiday is also dropped: a safe
    failure. Validated prices have no gaps (P1), so no price is carried forward.
    """
    month_end = prices.resample("ME").last()
    last_day = prices.index.max()
    if len(prices) and last_day < last_day + pd.offsets.BMonthEnd(0):
        month_end = month_end.iloc[:-1]
    return month_end.pct_change(fill_method=None).iloc[1:]


def benchmark_returns(returns: pd.DataFrame) -> pd.Series:
    """60/40 rebalanced to its weights every month."""
    return sum(weight * returns[ticker] for ticker, weight in config.BENCHMARK_WEIGHTS.items())


def _average(returns: pd.DataFrame, groups: dict[str, pd.Series]) -> pd.DataFrame:
    """Months in each group, and annualised mean monthly return (mean x 12) of each column."""
    rows = {}
    for name, mask in groups.items():
        selected = returns[mask.reindex(returns.index, fill_value=False)]
        rows[name] = {"months": len(selected)} | (
            selected.mean() * config.MONTHS_PER_YEAR
        ).to_dict()
    return pd.DataFrame.from_dict(rows, orient="index", columns=["months", *returns.columns])


def regime_performance(returns: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Months and annualised mean returns by quadrant. Unlabelled months are counted only."""
    regime = labels["regime"].fillna(UNLABELLED)
    table = _average(returns, {name: regime == name for name in (*QUADRANTS, UNLABELLED)})
    table.loc[UNLABELLED, returns.columns] = float("nan")
    return table


def axis_performance(returns: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Returns on each half of each axis: the environments P4's baskets are built for."""
    groups = {
        f"{direction}_{axis}": labels[axis] == direction
        for axis in ("growth", "inflation")
        for direction in DIRECTIONS
    }
    return _average(returns, groups)


def opposite(environment: str) -> str:
    direction, axis = environment.split("_")
    return f"{'falling' if direction == 'rising' else 'rising'}_{axis}"


def axis_check(table: pd.DataFrame, environment_map=config.ENVIRONMENT_MAP) -> list[dict]:
    """Does each asset earn more in the environment it is held for than in the opposite one?"""
    checks = []
    for environment, assets in environment_map.items():
        other = opposite(environment)
        for asset in assets:
            inside, outside = table.loc[environment, asset], table.loc[other, asset]
            checks.append(
                {
                    "asset": asset,
                    "environment": environment,
                    "opposite": other,
                    "in_environment": float(inside),
                    "in_opposite": float(outside),
                    "difference": float(inside - outside),
                    "holds": bool(inside > outside),
                }
            )
    return checks


def agreement(base: pd.Series, variant: pd.Series) -> dict:
    """Share of months, labelled by both definitions, on which they agree."""
    both = base.notna() & variant.notna()
    compared = int(both.sum())
    share = float((base[both] == variant[both]).mean()) if compared else None
    return {"months_compared": compared, "share_agreeing": share}


# --- report ------------------------------------------------------------------------------


def latest_passing_snapshot(data_dir: Path) -> str:
    manifests = sorted((data_dir / "manifests").glob("*.json"), key=lambda p: p.stat().st_mtime)
    passing = [p.stem for p in manifests if json.loads(p.read_text())["passed"]]
    if not passing:
        raise data.ValidationError("No snapshot has passed validation. Run `make data`.")
    return passing[-1]


def build_report(snapshot: str, data_dir: Path) -> dict:
    prices = data.load_prices(data_dir, snapshot)
    macro = data.load_macro(data_dir, snapshot)
    returns = monthly_returns(prices)
    returns = returns[returns.index >= pd.Timestamp(config.BACKTEST_START)]
    returns[BENCHMARK] = benchmark_returns(returns)
    months = returns.index

    growth_at = vintage_reader(macro[config.GROWTH_SERIES])
    cpi_at = vintage_reader(macro[config.INFLATION_SERIES])
    labels = classify_regimes(months, growth_at, cpi_at)

    sensitivity = {}
    for name, settings in config.REGIME_SENSITIVITY.items():
        kwargs = dict(settings)
        inflation_at, transform = cpi_at, year_on_year
        if source := kwargs.pop("inflation_source", None):
            inflation_at, transform = market_reader(macro[source]), unchanged
        variant = classify_regimes(
            months, growth_at, inflation_at, inflation_transform=transform, **kwargs
        )
        sensitivity[name] = {
            column: agreement(labels[column], variant[column])
            for column in ("regime", "growth", "inflation")
        }

    axes = axis_performance(returns, labels)
    return {
        "labels": labels,
        "quadrants": regime_performance(returns, labels),
        "axes": axes,
        "checks": axis_check(axes),
        "sensitivity": sensitivity,
        "first_month": str(months.min().date()) if len(months) else None,
        "last_month": str(months.max().date()) if len(months) else None,
    }


def _percent(value) -> str:
    return "" if pd.isna(value) else f"{value:+.1%}"


def _markdown_table(table: pd.DataFrame) -> list[str]:
    header = ["", "months", *table.columns[1:]]
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    for name, row in table.iterrows():
        cells = [name, str(int(row["months"]))] + [_percent(v) for v in row.iloc[1:]]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def render(snapshot: str, report: dict) -> str:
    labels = report["labels"]
    held = [c for c in report["checks"] if c["holds"]]
    exceptions = [c for c in report["checks"] if not c["holds"]]
    lines = [
        f"# Regime report, snapshot {snapshot}",
        "",
        f"Months {report['first_month']} to {report['last_month']}: "
        f"{labels['regime'].notna().sum()} labelled, {labels['regime'].isna().sum()} unlabelled. "
        "Each month is labelled with data published by its last day (P2, P3). Returns are "
        "arithmetic means of monthly returns x 12, not compound returns; unlabelled months are "
        "counted, not averaged. This describes how assets behaved "
        "in each environment; it is not a trading signal.",
        "",
        "## Returns by quadrant",
        "",
        *_markdown_table(report["quadrants"]),
        "",
        "## Returns by axis (the environments in P4)",
        "",
        *_markdown_table(report["axes"]),
        "",
        f"## P4 axis test: {len(held)} of {len(report['checks'])} hold",
        "",
        "Each asset against the environment it is held for, compared with the opposite one. "
        "Exceptions are discussed in METHODOLOGY.md; the map is not changed to fit them.",
        "",
        "| Asset | Held for | Return there | In the opposite | Difference | Holds |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in exceptions + held:
        lines.append(
            f"| {c['asset']} | {c['environment']} | {_percent(c['in_environment'])} | "
            f"{_percent(c['in_opposite'])} | {_percent(c['difference'])} | "
            f"{'yes' if c['holds'] else '**no**'} |"
        )
    lines += [
        "",
        "## Sensitivity: agreement with the base labels",
        "",
        "Fixed alternatives from P3. The base definition does not change because of them.",
        "",
        "| Variant | Quadrant | Growth | Inflation | Months compared |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, result in report["sensitivity"].items():
        shares = [result[k]["share_agreeing"] for k in ("regime", "growth", "inflation")]
        cells = ["" if s is None else f"{s:.0%}" for s in shares]
        compared = result["regime"]["months_compared"]
        lines.append(f"| {name} | {' | '.join(cells)} | {compared} |")
    return "\n".join(lines) + "\n"


def write_report(snapshot: str, report: dict, reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    report["labels"].to_csv(reports_dir / f"{snapshot}_labels.csv", index_label="month_end")
    report["quadrants"].to_csv(reports_dir / f"{snapshot}_quadrants.csv", float_format="%.6f")
    report["axes"].to_csv(reports_dir / f"{snapshot}_axes.csv", float_format="%.6f")
    labels = report["labels"]
    summary = {
        "snapshot_hash": snapshot,
        "first_month": report["first_month"],
        "last_month": report["last_month"],
        "months_by_regime": labels["regime"].fillna(UNLABELLED).value_counts().to_dict(),
        "axis_check": report["checks"],
        "sensitivity": report["sensitivity"],
    }
    (reports_dir / f"{snapshot}.json").write_text(json.dumps(summary, indent=2))
    path = reports_dir / f"{snapshot}.md"
    path.write_text(render(snapshot, report))
    return path


def main(
    argv: list[str] | None = None, data_dir: Path = data.DATA_DIR, reports_dir: Path = REPORTS_DIR
) -> int:
    """`make regimes`: label months and write the regime report for a validated snapshot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--snapshot", help="snapshot hash (default: latest that passed)")
    args = parser.parse_args(argv)
    snapshot = args.snapshot or latest_passing_snapshot(data_dir)
    path = write_report(snapshot, build_report(snapshot, data_dir), reports_dir)
    print(f"Regime report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
