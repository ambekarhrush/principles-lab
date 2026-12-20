"""Performance attribution against 60/40 (Step 6, P10).

Each day, the previous close's holdings and that day's returns are split into Brinson-Fachler
allocation, selection and interaction for each segment, plus financing and trading costs.
The daily effects sum to the day's active return; Carino's factors link them into months,
years and the full period so that they still sum, now to the compounded active return.

Two views of segments: by asset (the ETFs and the cash/borrowing line) and by environment
(the four baskets and cash). Against a benchmark of the same ETFs at the same returns, the
asset view has no selection or interaction: every effect is allocation. The environment view
has selection because each strategy's baskets hold different assets from 60/40's.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from plab import backtest, config, construct, covariance, data, risk

CASH = config.CASH_ASSET
CASH_SEGMENT = "cash"
EFFECTS = ("allocation", "selection", "interaction")
OTHER = ("financing", "trading_costs")
VIEWS = ("by_environment", "by_asset")
REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports" / "attribution"


# --- the daily decomposition of a back-test --------------------------------------------------


@dataclass(frozen=True)
class DailyParts:
    """One strategy's daily NAV return, split exactly into what it is made of."""

    weights: pd.DataFrame  # the previous close's weights, after its trades; cash line net
    returns: pd.DataFrame  # each asset's return over the day
    financing: pd.Series  # the loan's BIL return added back, less the interest charged
    costs: pd.Series  # minus the day's trading costs
    total: pd.Series  # the NAV return
    gap: pd.Series  # total less holdings, financing and costs: zero up to rounding


def daily_parts(result: backtest.BacktestResult, prices: pd.DataFrame) -> DailyParts:
    """Split each day's NAV return into holdings, financing and costs (all shares of the
    previous day's NAV).

    The back-test holds BIL or borrows, never both, so the loan is the negative part of the
    cash line. Holdings earn their returns, with the loan counted as negative BIL; financing
    adds back the loan at BIL's return and charges the interest actually accrued; costs are
    the 5bp paid on the day's trades. Their sum must equal the NAV return.
    """
    nav = result.nav
    weights = result.weights.shift(1).iloc[1:]
    previous = nav.shift(1).iloc[1:]
    prices = prices.reindex(index=nav.index, columns=result.weights.columns)
    returns = prices.pct_change(fill_method=None).iloc[1:]
    # skipna=False: a held asset without a return must surface as a gap, not vanish.
    held = (weights * returns).where(weights != 0, 0.0).sum(axis=1, skipna=False)
    loan = (-weights[CASH]).clip(lower=0.0)
    financing = loan * returns[CASH] - result.financing.iloc[1:] / previous
    costs = -result.costs.iloc[1:] / previous
    total = nav.pct_change().iloc[1:]
    gap = total - (held + financing + costs)
    return DailyParts(weights, returns, financing, costs, total, gap)


# --- segments ---------------------------------------------------------------------------------


def environment_segments(
    weights: pd.DataFrame,
    returns: pd.DataFrame,
    split_for: Callable[[pd.Timestamp], pd.DataFrame],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Weights and returns of the four environment sleeves and cash. Each holding is divided
    across environments by `split_for(day)`, which gives each asset's shares (summing to 1);
    a sleeve's return is its holdings' return. A held asset without a full split is an error.
    """
    envs = list(config.ENVIRONMENTS)
    assets = [a for a in weights.columns if a != CASH]
    w_all = weights[assets].to_numpy(float)
    r_all = returns.reindex(columns=assets).to_numpy(float)
    seg_w = np.zeros((len(weights), len(envs)))
    seg_c = np.zeros((len(weights), len(envs)))
    cache: dict[int, tuple[pd.DataFrame, np.ndarray]] = {}
    for i, day in enumerate(weights.index):
        held = w_all[i] != 0
        if not held.any():
            continue  # only cash, as before the first purchase: no split is needed
        split = split_for(day)
        hit = cache.get(id(split))
        if hit is None or hit[0] is not split:
            hit = (split, split.reindex(index=assets, columns=envs).to_numpy(float))
            cache[id(split)] = hit  # holding `split` keeps its id from being reused
        shares = hit[1][held]
        bad = np.isnan(shares).any(axis=1) | (
            np.abs(np.nan_to_num(shares).sum(axis=1) - 1) > config.WEIGHT_SUM_TOLERANCE
        )
        if bad.any():
            names = ", ".join(np.array(assets)[held][bad])
            raise ValueError(f"No full environment split on {day.date()} for: {names}")
        sleeve = w_all[i, held, None] * shares
        seg_w[i] = sleeve.sum(axis=0)
        seg_c[i] = (sleeve * r_all[i, held, None]).sum(axis=0)
    seg_r = np.divide(seg_c, seg_w, out=np.full_like(seg_c, np.nan), where=seg_w != 0)
    out_w = pd.DataFrame(seg_w, index=weights.index, columns=envs)
    out_r = pd.DataFrame(seg_r, index=weights.index, columns=envs)
    out_w[CASH_SEGMENT] = weights[CASH]
    out_r[CASH_SEGMENT] = returns[CASH]
    return out_w, out_r


# --- Brinson-Fachler and Carino ---------------------------------------------------------------


def brinson_fachler(
    wp: pd.DataFrame, rp: pd.DataFrame, wb: pd.DataFrame, rb: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """Allocation (w_p - w_b)(r_b - B), selection w_b(r_p - r_b) and interaction
    (w_p - w_b)(r_p - r_b) for each period (row) and segment (column). B is the benchmark's
    holdings return. A segment outside the benchmark takes r_b = r_p, and one the strategy
    does not hold takes r_p = r_b, so neither has selection or interaction. With weights
    summing to 1 on both sides, the effects sum to the strategy's holdings return less B."""
    segments = list(dict.fromkeys([*wp.columns, *wb.columns]))
    wp = wp.reindex(columns=segments, fill_value=0.0).fillna(0.0)
    wb = wb.reindex(index=wp.index, columns=segments, fill_value=0.0).fillna(0.0)
    rp = rp.reindex(index=wp.index, columns=segments)
    rb = rb.reindex(index=wp.index, columns=segments)
    rp = rp.where(wp != 0, rb)
    rb = rb.where(wb != 0, rp)
    neither = (wp == 0) & (wb == 0)
    rp, rb = rp.mask(neither, 0.0), rb.mask(neither, 0.0)
    bench = (wb * rb).sum(axis=1)
    active_w = wp - wb
    return {
        "allocation": active_w * rb.sub(bench, axis=0),
        "selection": wb * (rp - rb),
        "interaction": active_w * (rp - rb),
    }


def carino_factor(r, b):
    """k = [ln(1 + R) - ln(1 + B)] / (R - B), or 1 / (1 + R) when R = B. Written as
    log1p(x) / x / (1 + B) with x = (R - B) / (1 + B), which stays accurate as R nears B."""
    r, b = np.asarray(r, float), np.asarray(b, float)
    x = (r - b) / (1 + b)
    ratio = np.divide(np.log1p(x), x, out=np.ones_like(x), where=x != 0)
    k = ratio / (1 + b)
    return float(k) if k.ndim == 0 else k


def link_carino(effects: pd.DataFrame, r: pd.Series, b: pd.Series) -> pd.Series:
    """Daily effects linked over the period: sum of effect_t k_t, over K. When each day's
    effects sum to R_t - B_t, the linked effects sum to the compounded R - B."""
    total_r = float(np.prod(1 + r.to_numpy()) - 1)
    total_b = float(np.prod(1 + b.to_numpy()) - 1)
    k = carino_factor(r.to_numpy(), b.to_numpy())
    return effects.mul(k, axis=0).sum(skipna=False) / carino_factor(total_r, total_b)


# --- one strategy against the benchmark -------------------------------------------------------


def daily_effects(
    wp: pd.DataFrame,
    rp: pd.DataFrame,
    wb: pd.DataFrame,
    rb: pd.DataFrame,
    strategy: DailyParts,
    bench: DailyParts,
) -> pd.DataFrame:
    """Every daily effect: columns (segment, effect) for Brinson-Fachler, then financing and
    trading costs, each the strategy's less the benchmark's."""
    effects = brinson_fachler(wp, rp, wb, rb)
    segments = list(effects["allocation"].columns)
    table = pd.DataFrame({(s, e): effects[e][s] for s in segments for e in EFFECTS}, index=wp.index)
    table[("other", "financing")] = strategy.financing - bench.financing
    table[("other", "trading_costs")] = strategy.costs - bench.costs
    return table


def linked(table: pd.DataFrame, r: pd.Series, b: pd.Series, freq: str | None) -> dict:
    """Linked effects for each period ("M" months, "Y" years, None the whole run)."""
    keys = pd.Series("full", index=table.index) if freq is None else table.index.to_period(freq)
    out = {}
    for key, days in table.groupby(keys).groups.items():
        rr, bb = r.loc[days], b.loc[days]
        period_r = float(np.prod(1 + rr.to_numpy()) - 1)
        period_b = float(np.prod(1 + bb.to_numpy()) - 1)
        effects = link_carino(table.loc[days], rr, bb)
        out[str(key)] = {
            "start": str(days.min().date()),
            "end": str(days.max().date()),
            "return": period_r,
            "benchmark": period_b,
            "active": period_r - period_b,
            "effects": effects,
            "gap": abs(float(effects.sum(skipna=False)) - (period_r - period_b)),
        }
    return out


def _view(effects: pd.Series) -> dict:
    segments = [s for s in dict.fromkeys(effects.index.get_level_values(0)) if s != "other"]
    return {
        "segments": {s: {e: float(effects[(s, e)]) for e in EFFECTS} for s in segments},
        **{o: float(effects[("other", o)]) for o in OTHER},
    }


# --- the full run -----------------------------------------------------------------------------


def signal_covariance(prices: pd.DataFrame, signal: pd.Timestamp) -> pd.DataFrame:
    """The covariance a month-end target was built from: the same assets, order, window and
    estimator as `construct.build_targets` (P6)."""
    window = covariance.estimation_window(
        covariance.daily_returns(prices), signal, construct.risky_assets(prices)
    )
    return covariance.ledoit_wolf(window.returns)[0]


def environment_splits(prices: pd.DataFrame, result: backtest.BacktestResult) -> tuple:
    """The split strategy's month-end schedule (trade date -> signal date) and its basket
    split at each signal. Band trades return to the same target, so they are left out."""
    trades = result.trades[result.trades["reason"] != "band"]
    schedule = pd.Series(
        pd.DatetimeIndex(trades["signal_date"]), index=pd.DatetimeIndex(trades["date"])
    )
    splits = {s: risk.basket_split(signal_covariance(prices, s)) for s in sorted(set(schedule))}
    return schedule, splits


def split_lookup(
    schedule: pd.Series, splits: dict, days: pd.DatetimeIndex, assets: list[str]
) -> Callable[[pd.Timestamp], pd.DataFrame]:
    """The split behind each day's holdings. A day's return is earned on the previous close's
    holdings, so a target traded at a close is first used the day after its trade."""
    previous = dict(zip(days[1:], days[:-1], strict=True))
    name = config.ENVIRONMENT_SPLIT_STRATEGY
    schedules = {name: schedule}
    return lambda day: risk.active_split(name, previous[day], schedules, splits, assets)


def check_parts(name: str, parts: DailyParts) -> list[str]:
    """P10 on the daily decomposition: every day explained, weights summing to 1. A missing
    value fails the check rather than being skipped."""
    failures = []
    gap = parts.gap.abs().to_numpy()
    if not (np.isfinite(gap).all() and gap.max(initial=0.0) <= config.DECOMPOSITION_TOLERANCE):
        worst = float(np.nanmax(gap, initial=0.0))
        failures.append(
            f"{name}: NAV return not explained by its parts"
            f" (gap {worst:.1e}, {int((~np.isfinite(gap)).sum())} days missing)"
        )
    off = (parts.weights.sum(axis=1, skipna=False) - 1).abs().to_numpy()
    if not (np.isfinite(off).all() and off.max(initial=0.0) <= config.WEIGHT_SUM_TOLERANCE):
        failures.append(f"{name}: weights do not sum to 1 (off by {np.nanmax(off):.1e})")
    return failures


def check_periods(name: str, periods: dict) -> list[str]:
    """P10 on linked effects: each period's effects sum to its active return."""
    failures = []
    for freq, by_view in periods.items():
        for view, rows in by_view.items():
            bad = [k for k, r in rows.items() if not r["gap"] <= config.ATTRIBUTION_TOLERANCE]
            if bad:
                label = freq or "full period"
                failures.append(f"{name} {view} ({label}): effects off in {', '.join(bad[:5])}")
    return failures


def require_same_days(name: str, parts: DailyParts, bench: DailyParts) -> None:
    if not parts.total.index.equals(bench.total.index):
        raise ValueError(f"{name} and {config.ATTRIBUTION_BENCHMARK} cover different days")


def run(prices: pd.DataFrame, macro: dict[str, pd.DataFrame]) -> dict:
    """Back-test (Step 4), then daily and linked attribution of each strategy against 60/40."""
    tested = backtest.run_all(prices, macro)
    bench_name = config.ATTRIBUTION_BENCHMARK
    names = (*config.ATTRIBUTION_STRATEGIES, bench_name)
    parts = {n: daily_parts(tested.results[n], prices) for n in names}
    failures = list(tested.failures)
    for name, p in parts.items():
        failures += check_parts(name, p)

    bench = parts[bench_name]
    splitter = config.ENVIRONMENT_SPLIT_STRATEGY
    risky = construct.risky_assets(prices)
    equal = risk.equal_split(risky)
    schedule, splits = environment_splits(prices, tested.results[splitter])
    by_split = split_lookup(schedule, splits, tested.results[bench_name].nav.index, risky)

    def split_for(name: str) -> Callable[[pd.Timestamp], pd.DataFrame]:
        return by_split if name == splitter else (lambda _: equal)

    bench_env = environment_segments(bench.weights, bench.returns, split_for(bench_name))
    periods, daily = {}, {}
    for name in config.ATTRIBUTION_STRATEGIES:
        p = parts[name]
        require_same_days(name, p, bench)
        env = environment_segments(p.weights, p.returns, split_for(name))
        views = {
            "by_environment": daily_effects(*env, *bench_env, p, bench),
            "by_asset": daily_effects(p.weights, p.returns, bench.weights, bench.returns, p, bench),
        }
        daily[name] = views
        periods[name] = {
            freq: {v: linked(t, p.total, bench.total, freq) for v, t in views.items()}
            for freq in (*config.ATTRIBUTION_PERIODS, None)
        }
        failures += check_periods(name, periods[name])
    totals = {n: p.total for n, p in parts.items()}
    return {
        "tested": tested,
        "periods": periods,
        "failures": failures,
        "daily": daily,  # daily effects by strategy and view, for linking any period (Step 8)
        "totals": totals,  # daily NAV returns, strategies and benchmark
    }


def summarise(snapshot: str, result: dict) -> dict:
    strategies = {}
    for name, by_freq in result["periods"].items():
        full = {v: by_freq[None][v]["full"] for v in VIEWS}
        first = full["by_environment"]
        years = by_freq["Y"]["by_environment"]
        strategies[name] = {
            "full_period": {
                **{k: first[k] for k in ("start", "end", "return", "benchmark", "active")},
                **{v: _view(full[v]["effects"]) for v in VIEWS},
            },
            "years": {
                y: {
                    **{k: row[k] for k in ("start", "end", "return", "benchmark", "active")},
                    **{v: _view(by_freq["Y"][v][y]["effects"]) for v in VIEWS},
                }
                for y, row in years.items()
            },
            "max_gap": float(
                np.max(
                    [
                        row["gap"]
                        for rows in by_freq.values()
                        for view in rows.values()
                        for row in view.values()
                    ]
                )
            ),
        }
    return {
        "snapshot_hash": snapshot,
        "benchmark": config.ATTRIBUTION_BENCHMARK,
        "tolerance": config.ATTRIBUTION_TOLERANCE,
        "strategies": strategies,
        "failures": result["failures"],
    }


def monthly_table(periods: dict) -> pd.DataFrame:
    """Every linked monthly effect, one row per month, view, segment and effect."""
    rows = []
    for view in VIEWS:
        for month, row in periods["M"][view].items():
            for (segment, effect), value in row["effects"].items():
                rows.append((month, view, segment, effect, value))
            for key in ("return", "benchmark", "active"):
                rows.append((month, view, "total", key, row[key]))
    return pd.DataFrame(rows, columns=["month", "view", "segment", "effect", "value"])


# --- the report -------------------------------------------------------------------------------

NAMES = backtest.NAMES
SEGMENT_NAMES = {
    "rising_growth": "Rising growth",
    "falling_growth": "Falling growth",
    "rising_inflation": "Rising inflation",
    "falling_inflation": "Falling inflation",
    CASH_SEGMENT: "Cash and borrowing (at BIL's return)",
    CASH: "BIL: cash and borrowing (at BIL's return)",
}


def _pts(value: float) -> str:
    return f"{value * 100:+.2f}"


def _cash_allocation(view: dict) -> float:
    return view["segments"][CASH_SEGMENT]["allocation"]


def _risky_allocation(view: dict) -> float:
    return sum(e["allocation"] for k, e in view["segments"].items() if k != CASH_SEGMENT)


def _years(period: dict) -> float:
    return (pd.Timestamp(period["end"]) - pd.Timestamp(period["start"])).days / 365.25


def _segment_rows(view: dict) -> list[list[str]]:
    rows = []
    for segment, e in view["segments"].items():
        name = SEGMENT_NAMES.get(segment, segment)
        rows.append([name, *(_pts(e[k]) for k in EFFECTS), _pts(sum(e.values()))])
    rows.append(["Financing above BIL's return", "", "", "", _pts(view["financing"])])
    rows.append(["Trading costs", "", "", "", _pts(view["trading_costs"])])
    return rows


def render(summary: dict) -> str:
    s = summary["strategies"]
    first = next(iter(s.values()))["full_period"]
    lines = [
        f"# Attribution against 60/40, snapshot {summary['snapshot_hash']}",
        "",
        f"Daily Brinson-Fachler from {first['start']} to {first['end']}, linked with Carino's"
        " factors, after costs and financing. The benchmark is the Step 4 60/40 back-test."
        " Effects are in percentage points of compounded return and sum to the active return.",
        "",
        "## Full period (environment view)",
        "",
    ]
    header = ["Strategy", "Return", "60/40", "Active", *(e.capitalize() for e in EFFECTS)]
    header += ["Financing", "Trading costs"]
    rows = []
    for name, r in s.items():
        full = r["full_period"]
        view = full["by_environment"]
        sums = {e: sum(v[e] for v in view["segments"].values()) for e in EFFECTS}
        rows.append(
            [
                NAMES[name],
                backtest._pct(full["return"]),
                backtest._pct(full["benchmark"]),
                _pts(full["active"]),
                *(_pts(sums[e]) for e in EFFECTS),
                _pts(view["financing"]),
                _pts(view["trading_costs"]),
            ]
        )
    lines += backtest._table(header, rows)
    lines += [
        "",
        "How to read the segments:",
        "",
        "- **Cash and borrowing.** Every allocation is measured against the benchmark's"
        " return. Borrowing is an underweight in cash, so in years when 60/40 beat cash it"
        " shows a positive allocation, and each risky overweight shows a negative one"
        " wherever its segment earned less than 60/40. Neither side means much alone: added"
        " together, they are the Allocation column above. "
        + "; ".join(
            f"{NAMES[n]}: cash {_pts(_cash_allocation(r['full_period']['by_environment']))},"
            f" risky segments {_pts(_risky_allocation(r['full_period']['by_environment']))}"
            for n, r in s.items()
        )
        + ".",
        "- **Rising inflation** has no 60/40 holding, so its whole effect is allocation.",
        "- **Falling inflation.** 60/40's sleeve holds half of each of its two assets, so it"
        " earns 60/40's return almost exactly (apart from the small loan its trading fees"
        " leave) and its allocation is zero to two decimals; its effect shows as selection"
        " and interaction.",
        f"- Effects compound over {_years(first):.1f} years, so full-period points are large;"
        " the yearly table is easier to read.",
    ]

    for name, r in s.items():
        lines += [
            "",
            f"## {NAMES[name]}: by environment, full period",
            "",
            *backtest._table(
                ["Segment", *(e.capitalize() for e in EFFECTS), "Total"],
                _segment_rows(r["full_period"]["by_environment"]),
            ),
        ]

    erp = config.ENVIRONMENT_SPLIT_STRATEGY
    if erp in s:
        by_asset = s[erp]["full_period"]["by_asset"]
        lines += [
            "",
            f"## {NAMES[erp]}: by asset, full period",
            "",
            "Strategy and benchmark hold the same ETFs at the same returns, so selection and"
            " interaction are zero and every effect is allocation.",
            "",
        ]
        rows = [
            [SEGMENT_NAMES.get(a, a), _pts(e["allocation"])]
            for a, e in sorted(by_asset["segments"].items(), key=lambda x: x[1]["allocation"])
        ]
        rows.append(["Financing above BIL's return", _pts(by_asset["financing"])])
        rows.append(["Trading costs", _pts(by_asset["trading_costs"])])
        lines += backtest._table(["Asset", "Allocation"], rows)

        lines += ["", f"## {NAMES[erp]}: by year (environment view)", ""]
        envs = list(config.ENVIRONMENTS)
        rows = []
        years = s[erp]["years"]
        for year, y in years.items():
            seg = y["by_environment"]["segments"]
            other = y["by_environment"]["financing"] + y["by_environment"]["trading_costs"]
            label = year
            if year == next(iter(years)):
                label = f"{year} (from {pd.Timestamp(y['start']):%-d %b})"
            elif year == next(reversed(years)):
                label = f"{year} (to {pd.Timestamp(y['end']):%-d %b})"
            rows.append(
                [
                    label,
                    backtest._pct(y["return"]),
                    backtest._pct(y["benchmark"]),
                    _pts(y["active"]),
                    *(_pts(sum(seg[e].values())) for e in [*envs, CASH_SEGMENT]),
                    _pts(other),
                ]
            )
        lines += backtest._table(
            [
                "Year",
                "Return",
                "60/40",
                "Active",
                *(SEGMENT_NAMES[e] for e in envs),
                "Cash",
                "Financing and costs",
            ],
            rows,
        )

    lines += [
        "",
        "## Checks (P10)",
        "",
        "- Each day, holdings, financing and costs must explain the NAV return to"
        f" {config.DECOMPOSITION_TOLERANCE:.0e}, with no day missing.",
        f"- Linked effects must sum to active return within {summary['tolerance'] * 1e4:.1f}bp"
        " for every month, year and the full period, in both views. Largest gap:"
        f" {max(r['max_gap'] for r in s.values()):.1e}.",
        f"- Failures: {len(summary['failures'])}.",
    ]
    lines += [f"  - {f}" for f in summary["failures"]]
    return "\n".join(lines) + "\n"


def main(
    argv: list[str] | None = None, data_dir: Path = data.DATA_DIR, reports_dir: Path = REPORTS_DIR
) -> int:
    """`make attribution`: Brinson-Fachler against 60/40, linked by month, year and in full."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--snapshot", help="snapshot hash (default: latest that passed)")
    args = parser.parse_args(argv)
    snapshot = args.snapshot or data.latest_passing_snapshot(data_dir)
    result = run(data.load_prices(data_dir, snapshot), data.load_macro(data_dir, snapshot))
    summary = summarise(snapshot, result)
    folder = reports_dir / snapshot
    folder.mkdir(parents=True, exist_ok=True)
    for name, periods in result["periods"].items():
        table = monthly_table(periods)
        table.to_csv(folder / f"{name}_monthly.csv", index=False, float_format="%.10g")
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    (folder / "summary.md").write_text(render(summary))
    print(f"Attribution report: {folder / 'summary.md'} ({len(summary['failures'])} failures)")
    return 1 if summary["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
