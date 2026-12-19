"""Back-test engine: simulate each strategy day by day, with costs and financing (P7-P10).

The portfolio starts at the first month-end signal's close with 1.0 of net asset value (NAV)
held in the cash ETF (BIL). Each day, in this order:

1. Interest accrues on any borrowing: the loan grows by the overnight rate plus the spread
   for every calendar night since the last close (actual/360).
2. Holdings are valued at the close. NAV = value of every ETF held - loan.
3. A trade due today is executed at today's close:
   - a month-end target, `lag` trading days after the month-end it was computed on (P8);
   - otherwise a band rebalance, back to the current target, `lag` days after the drift
     was seen. A month-end trade replaces a band trade due the same day.
   Every ETF trade, BIL included, costs 5bp of the value traded. Changes in borrowing are
   free. The cost is paid from the cash line.
4. Drift is checked against the current target: if any weight, the cash line included, is
   more than the band away, a band rebalance is scheduled (unless a month-end trade is
   already on its way).

The cash line is the BIL weight: positive means BIL is held and earns BIL's return;
negative means money is borrowed and pays the financing rate. Holdings are tracked as ETF
units and a loan balance in dollars. `recalculate` reaches the same NAV a different way,
from weights and returns alone, as an independent check (P10).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from plab import config, construct, data, metrics, regimes

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports" / "backtest"
CASH = config.CASH_ASSET
ROUNDING = config.BAND_ROUNDING


@dataclass(frozen=True)
class BacktestResult:
    nav: pd.Series  # end-of-day NAV
    weights: pd.DataFrame  # end-of-day weights; the cash column is negative when borrowing
    trades: pd.DataFrame  # date, signal_date, reason, drift, turnover, traded, cost
    targets: pd.DataFrame  # the target each trade moved to, indexed by trade date
    costs: pd.Series  # trading cost paid each day, in NAV units
    financing: pd.Series  # interest charged each day on borrowing, in NAV units


# --- rates ----------------------------------------------------------------------------------


def _rate_series(table: pd.DataFrame) -> pd.Series:
    """A FRED table (date, value in percent) as a decimal annual rate by date."""
    rows = table.dropna(subset=["value"])
    return rows.set_index("date")["value"].sort_index() / 100


def _on_days(
    rates: pd.Series, index: pd.DatetimeIndex, max_age: int = config.MAX_RATE_AGE_DAYS
) -> pd.Series:
    """The latest published rate on each day; days without a print (holidays) carry the last
    one, but never a print more than `max_age` calendar days old: that day gets no rate."""
    days = rates.index.union(index)
    carried = rates.reindex(days).ffill().reindex(index)
    printed = pd.Series(rates.index, index=rates.index).reindex(days).ffill().reindex(index)
    stale = (index - pd.DatetimeIndex(printed)).days > max_age
    return carried.mask(stale)


def borrowing_rate(
    macro: dict[str, pd.DataFrame],
    index: pd.DatetimeIndex,
    spread: float = config.FINANCING_SPREAD,
) -> pd.Series:
    """Annual cost of borrowing on each day: EFFR until SOFR's first print, SOFR from then,
    plus the spread."""
    old, new = (_rate_series(macro[s]) for s in config.FINANCING_SERIES)
    overnight = pd.concat([old[old.index < new.index[0]], new])
    return _on_days(overnight, index) + spread


def money_market_yield(discount: pd.Series, days: int = config.TBILL_DAYS) -> pd.Series:
    """A T-bill discount rate as the actual/360 yield it pays: 360 d / (360 - days x d).

    The discount is quoted on face value; the yield is on the price paid, which is lower,
    so the yield is slightly higher than the quote.
    """
    basis = config.DAY_COUNT_BASIS
    return basis * discount / (basis - days * discount)


def risk_free_rate(macro: dict[str, pd.DataFrame], index: pd.DatetimeIndex) -> pd.Series:
    """Annual risk-free yield on each day, from the 3-month T-bill discount rate."""
    return money_market_yield(_on_days(_rate_series(macro[config.RISK_FREE_SERIES]), index))


def accrual(rates: pd.Series) -> pd.Series:
    """Simple interest per unit for the period ending on each day: the previous day's annual
    rate times the calendar days since then, over 360. The first day accrues nothing."""
    nights = rates.index.to_series().diff().dt.days
    accrued = rates.shift(1) * nights / config.DAY_COUNT_BASIS
    accrued.iloc[0] = 0.0
    return accrued


# --- the engine -----------------------------------------------------------------------------


def rebalance_schedule(index: pd.DatetimeIndex, signals, lag: int) -> dict[int, int]:
    """Trade position -> signal position: each trade is `lag` trading days after its signal.
    Signals too close to the end of the data to be traded are dropped."""
    positions = index.get_indexer(pd.DatetimeIndex(signals))
    if (positions < 0).any():
        raise ValueError("Every signal date must be a trading day in the price data.")
    return {int(p) + lag: int(p) for p in positions if p + lag < len(index)}


def max_drift(weights: pd.Series, goal: pd.Series) -> float:
    """Largest absolute gap between current and target weights, cash line included."""
    return float((weights - goal.reindex(weights.index, fill_value=0.0)).abs().max())


def breaches_band(weights: pd.Series, goal: pd.Series, band: float) -> bool:
    return max_drift(weights, goal) > band + ROUNDING


def run_backtest(
    prices: pd.DataFrame,
    targets: pd.DataFrame,
    borrow_rate: pd.Series,
    *,
    band: float = config.REBALANCE_BAND,
    cost: float = config.TRANSACTION_COST_ONE_WAY,
    lag: int = config.EXECUTION_LAG_DAYS,
) -> BacktestResult:
    """Simulate one strategy. `targets` holds month-end target weights (cash line included,
    summing to 1); `borrow_rate` the annual borrowing rate on each trading day.

    The BIL part of a trade's cost is measured on the BIL target before the cost is taken
    out of it, which overstates it by 5bp of the cost itself (about 1e-7 of NAV a trade).
    That keeps the cost a single formula instead of an equation to solve.
    """
    tickers = list(targets.columns)
    c = tickers.index(CASH)
    risky = np.arange(len(tickers)) != c
    days = prices.index[prices.index >= targets.index[0]]
    price = prices.reindex(columns=tickers).loc[days].to_numpy(float)
    rate = borrow_rate.reindex(days).to_numpy(float)
    schedule = rebalance_schedule(days, targets.index, lag)
    goal_of = {pos: targets.loc[days[sig]].to_numpy(float) for pos, sig in schedule.items()}

    n, m = len(days), len(tickers)
    units = np.zeros(m)
    units[c] = 1.0 / price[0, c]
    loan = 0.0
    nav_out, weights_out = np.empty(n), np.empty((n, m))
    cost_out, financing_out = np.zeros(n), np.zeros(n)
    trades, trade_targets = [], []
    current: np.ndarray | None = None
    band_due: tuple[int, int, float] | None = None  # trade position, signal position, drift

    def values(i: int) -> np.ndarray:
        held = units != 0
        missing = held & np.isnan(price[i])
        if missing.any():
            names = ", ".join(t for t, x in zip(tickers, missing, strict=True) if x)
            raise ValueError(f"No price on {days[i].date()} for held asset(s): {names}")
        return np.where(held, units * np.nan_to_num(price[i]), 0.0)

    def state(i: int) -> tuple[float, np.ndarray]:
        """NAV and weights now; the cash weight nets BIL held against the loan."""
        v = values(i)
        nav = v.sum() - loan
        w = v / nav
        w[c] = (v[c] - loan) / nav
        return nav, w

    def trade(i: int, goal: np.ndarray, signal: int, reason: str, drift: float) -> None:
        nonlocal loan
        v = values(i)
        nav, before = state(i)
        desired = goal * nav
        missing = risky & (desired != 0) & np.isnan(price[i])
        if missing.any():
            names = ", ".join(t for t, x in zip(tickers, missing, strict=True) if x)
            raise ValueError(f"No price on {days[i].date()} for asset(s) to buy: {names}")
        traded = np.abs(desired[risky] - v[risky]).sum() + abs(max(desired[c], 0.0) - v[c])
        fee = cost * traded
        cash_line = desired[c] - fee
        units[risky] = np.divide(
            desired[risky],
            np.nan_to_num(price[i, risky], nan=1.0),
            out=np.zeros(m - 1),
            where=desired[risky] != 0,
        )
        units[c] = max(cash_line, 0.0) / price[i, c]
        loan = max(-cash_line, 0.0)
        cost_out[i] += fee
        trades.append(
            {
                "date": days[i],
                "signal_date": days[signal],
                "reason": reason,
                "drift": drift,
                "turnover": float(np.abs(goal - before).sum() / 2),
                "traded": float(traded / nav),
                "cost": float(fee / nav),
            }
        )
        trade_targets.append(pd.Series(goal, index=tickers, name=days[i]))

    for i in range(n):
        if i > 0 and loan > 0:
            if np.isnan(rate[i - 1]):
                raise ValueError(f"No borrowing rate on {days[i - 1].date()}.")
            interest = loan * rate[i - 1] * (days[i] - days[i - 1]).days / config.DAY_COUNT_BASIS
            loan += interest
            financing_out[i] = interest

        if i in schedule:
            reason = "initial" if current is None else "month_end"
            current = goal_of[i]
            trade(i, current, schedule[i], reason, float("nan"))
        elif band_due is not None and band_due[0] == i:
            trade(i, current, band_due[1], "band", band_due[2])
        if band_due is not None and band_due[0] <= i:
            band_due = None

        nav, w = state(i)
        month_end_coming = any(p in schedule for p in range(i + 1, i + lag + 1))
        if current is not None and band_due is None and not month_end_coming:
            drift = float(np.abs(w - current).max())
            if drift > band + ROUNDING:
                if lag == 0:
                    trade(i, current, i, "band", drift)
                    nav, w = state(i)
                elif i + lag < n:
                    band_due = (i + lag, i, drift)

        nav_out[i] = nav
        weights_out[i] = w

    columns = ["date", "signal_date", "reason", "drift", "turnover", "traded", "cost"]
    return BacktestResult(
        nav=pd.Series(nav_out, index=days, name="nav"),
        weights=pd.DataFrame(weights_out, index=days, columns=tickers),
        trades=pd.DataFrame(trades, columns=columns),
        targets=pd.DataFrame(trade_targets, columns=tickers),
        costs=pd.Series(cost_out, index=days, name="cost"),
        financing=pd.Series(financing_out, index=days, name="financing"),
    )


@dataclass(frozen=True)
class Recalculation:
    nav: pd.Series
    trades: pd.DataFrame  # date, signal_date, reason


def recalculate(
    prices: pd.DataFrame,
    targets: pd.DataFrame,
    borrow_rate: pd.Series,
    *,
    band: float = config.REBALANCE_BAND,
    cost: float = config.TRANSACTION_COST_ONE_WAY,
    lag: int = config.EXECUTION_LAG_DAYS,
) -> Recalculation:
    """The same back-test written a second way, as a check on the engine (P10).

    It starts from the month-end targets, not from the engine's trades, so it decides for
    itself when to trade, to which target, and when the band fires. It keeps no units or
    loan balance: only weights (the cash weight negative when borrowing) and NAV.

    - Each day every weight grows by its asset's gross return; a negative cash weight grows
      by the borrowing accrual instead. NAV grows by the weighted sum, and weights are
      re-normalised.
    - Trade dates are found by counting `lag` trading days on from each signal. Band trades
      are found from the drifting weights, the same way, against the latest target.
    - A trade sets the weights to the target, then takes the cost (5bp of every ETF value
      traded, BIL included when held) from the cash weight.

    The engine must match both the trade list and NAV (to 1e-10). The cost convention is
    written the same way in both, so a wrong convention would not show up here; it is
    pinned by the hand-checked tests instead.
    """
    tickers = list(targets.columns)
    c = tickers.index(CASH)
    risky = np.arange(len(tickers)) != c
    days = prices.index[prices.index >= targets.index[0]]
    level = prices.reindex(columns=tickers).loc[days]
    growth = (level / level.shift(1)).to_numpy(float)
    borrowing = accrual(borrow_rate.reindex(days)).to_numpy(float)

    # Month-end trades: day number -> signal day number, counted from each signal.
    month_end = {}
    for signal in targets.index:
        k = days.searchsorted(signal)
        if k + lag < len(days):
            month_end[k + lag] = k

    w = np.zeros(len(tickers))
    w[c] = 1.0
    nav, navs, made = 1.0, [], []
    goal = None
    band_at: dict[int, int] = {}  # day number of a band trade -> day it was seen

    def rebalance(to: np.ndarray) -> None:
        nonlocal w, nav
        traded = np.abs(to[risky] - w[risky]).sum() + abs(max(to[c], 0) - max(w[c], 0))
        fee = cost * traded
        w = to.copy()
        w[c] -= fee
        w /= 1 - fee
        nav *= 1 - fee

    for i in range(len(days)):
        if i > 0:
            g = growth[i].copy()
            if w[c] < 0:
                g[c] = 1 + borrowing[i]
            g = np.where(w == 0, 1.0, g)
            step = float((w * g).sum())
            nav *= step
            w = w * g / step
        if i in month_end:
            first = goal is None
            goal = targets.loc[days[month_end[i]]].to_numpy(float)
            rebalance(goal)
            made.append((days[i], days[month_end[i]], "initial" if first else "month_end"))
            band_at.pop(i, None)
        elif i in band_at:
            rebalance(goal)
            made.append((days[i], days[band_at.pop(i)], "band"))
        waiting = bool(band_at) or any(i < k <= i + lag for k in month_end)
        if goal is not None and not waiting and np.abs(w - goal).max() > band + ROUNDING:
            if lag == 0:
                rebalance(goal)
                made.append((days[i], days[i], "band"))
            elif i + lag < len(days):
                band_at[i + lag] = i
        navs.append(nav)
    trades = pd.DataFrame(made, columns=["date", "signal_date", "reason"])
    return Recalculation(pd.Series(navs, index=days, name="nav"), trades)


def reconcile(result: BacktestResult, check: Recalculation) -> list[str]:
    """Differences between the engine and the recalculation: trade list and NAV."""
    problems = []
    mine = result.trades[["date", "signal_date", "reason"]].reset_index(drop=True)
    if not mine.equals(check.trades):
        problems.append(f"trade lists differ ({len(mine)} engine vs {len(check.trades)} check)")
    gap = float((result.nav - check.nav).abs().max())
    if not gap <= config.RECALCULATION_TOLERANCE:
        problems.append(f"NAV differs from the recalculation by {gap:.2e}")
    return problems


# --- the full run -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Run:
    results: dict[str, BacktestResult]
    no_lag: dict[str, BacktestResult]  # the same targets traded at the signal close
    targets: construct.Targets
    risk_free: pd.Series  # accrued per day
    labels: pd.DataFrame
    recalculation_gap: dict[str, float]
    failures: list[str]


def run_all(prices: pd.DataFrame, macro: dict[str, pd.DataFrame]) -> Run:
    """Targets from Step 3, then every strategy back-tested, recalculated and checked."""
    built = construct.build_targets(prices)
    borrow = borrowing_rate(macro, prices.index)
    risk_free = accrual(risk_free_rate(macro, prices.index))
    # A stale or missing rate would silently misstate financing or Sharpe: stop instead.
    start = built.weights[config.STRATEGIES[0]].index[0]
    held = prices.index[prices.index >= start]
    for name, rate in (("borrowing", borrow), ("risk-free", risk_free)):
        missing = rate.reindex(held).isna()
        if missing.any():
            raise ValueError(
                f"{name.capitalize()} rate missing or older than {config.MAX_RATE_AGE_DAYS}"
                f" days on {int(missing.sum())} days from {held[missing.to_numpy()][0].date()}."
            )
    results, no_lag, gaps, failures = {}, {}, {}, []
    for strategy in config.STRATEGIES:
        goal = built.weights[strategy]
        for lag, store in ((config.EXECUTION_LAG_DAYS, results), (0, no_lag)):
            result = run_backtest(prices, goal, borrow, lag=lag)
            store[strategy] = result
            check = recalculate(prices, goal, borrow, lag=lag)
            label = strategy if store is results else f"{strategy} (same-close sensitivity)"
            failures += [f"{label}: {p}" for p in reconcile(result, check)]
            if (result.nav <= 0).any():
                failures.append(f"{label}: NAV fell to zero or below")
            gap = float((result.nav - check.nav).abs().max())
            gaps[strategy] = max(gaps.get(strategy, 0.0), gap)
        trades = results[strategy].trades
        early = trades[trades["date"] <= trades["signal_date"]]
        if config.EXECUTION_LAG_DAYS > 0 and len(early):
            failures.append(f"{strategy}: {len(early)} trades on or before their signal")
    months = metrics.monthly_from_nav(results[config.STRATEGIES[0]].nav).index
    labels = regimes.classify_regimes(
        months,
        regimes.vintage_reader(macro[config.GROWTH_SERIES]),
        regimes.vintage_reader(macro[config.INFLATION_SERIES]),
    )
    return Run(results, no_lag, built, risk_free, labels, gaps, failures + built.failures)


# --- report -----------------------------------------------------------------------------------


def _years(nav: pd.Series) -> float:
    return (nav.index[-1] - nav.index[0]).days / metrics.DAYS_PER_YEAR


def governing_signal(result: BacktestResult) -> pd.Series:
    """For each day, the month-end signal whose target was held over the day's return: the
    latest month-end (or initial) trade made at an earlier close."""
    scheduled = result.trades[result.trades["reason"] != "band"]
    signal = pd.Series(scheduled["signal_date"].to_numpy(), index=scheduled["date"].to_numpy())
    return signal.reindex(result.nav.index).ffill().shift(1)


def realised_vs_target(result: BacktestResult, explanations: pd.DataFrame) -> dict:
    """Realised volatility of daily returns against expected volatility at construction:
    overall, when the leverage cap bound and when it did not, and by calendar year."""
    returns = metrics.daily_returns(result.nav)
    signal = governing_signal(result).reindex(returns.index)
    rows = explanations.set_index("date")
    expected = signal.map(rows["expected_vol"])
    binding = signal.map(rows["cap_binding"])
    held = signal.notna()
    masks = {
        "all": held,
        "cap binding": held & binding.eq(True),
        "cap not binding": held & binding.eq(False),
    }
    groups = {
        name: {
            "days": int(mask.sum()),
            "realised": metrics.annual_volatility(returns[mask]) if mask.sum() > 1 else None,
            "expected": float(expected[mask].mean()) if mask.any() else None,
        }
        for name, mask in masks.items()
    }
    by_year = {
        str(year): {
            "realised": metrics.annual_volatility(chunk),
            "expected": float(expected.loc[chunk.index].mean()),
        }
        for year, chunk in returns.groupby(returns.index.year)
        if len(chunk) > 1
    }
    return {"groups": groups, "by_year": by_year}


def strategy_summary(run: Run, strategy: str) -> dict:
    result = run.results[strategy]
    nav, trades = result.nav, result.trades
    years = _years(nav)
    later = trades[trades["reason"] != "initial"]
    count = {r: int((trades["reason"] == r).sum()) for r in ("initial", "month_end", "band")}
    summary = {
        "performance": metrics.perf_summary(nav, run.risk_free),
        "calendar_years": {str(k): float(v) for k, v in metrics.calendar_year_returns(nav).items()},
        "stress": {
            name: {
                "return": metrics.window_return(nav, start, end),
                "max_drawdown": metrics.window_drawdown(nav, start, end),
            }
            for name, (start, end) in config.STRESS_PERIODS.items()
        },
        "trading": {
            "trades": count,
            "band_trades_per_year": count["band"] / years,
            "turnover_per_year": float(later["turnover"].sum() / years),
            "etf_traded_per_year": float(later["traded"].sum() / years),
            "initial_cost": float(trades.loc[trades["reason"] == "initial", "cost"].sum()),
            "cost_per_year": float((result.costs / (nav + result.costs)).sum() / years),
            "financing_per_year": float((result.financing / nav.shift(1)).sum() / years),
            "mean_borrowing": float((-result.weights[CASH]).clip(lower=0).mean()),
        },
        "no_lag": {
            key: metrics.perf_summary(run.no_lag[strategy].nav, run.risk_free)[key]
            for key in ("cagr", "volatility", "sharpe")
        },
        "recalculation_gap": run.recalculation_gap[strategy],
    }
    if strategy in config.VOL_TARGETED:
        rows = run.targets.explanations
        own = rows[rows["strategy"] == strategy]
        summary["volatility_target"] = realised_vs_target(result, own)
    return summary


def regime_table(run: Run) -> pd.DataFrame:
    """Annualised mean monthly return by regime quadrant, months grouped as in Step 2."""
    navs = pd.DataFrame({s: r.nav for s, r in run.results.items()})
    monthly = regimes.monthly_returns(navs)
    return regimes.regime_performance(monthly, run.labels.reindex(monthly.index))


def summarise(snapshot: str, run: Run) -> dict:
    gaps = list(run.recalculation_gap.values())
    return {
        "snapshot_hash": snapshot,
        "settings": {
            "band": config.REBALANCE_BAND,
            "cost_one_way": config.TRANSACTION_COST_ONE_WAY,
            "lag_days": config.EXECUTION_LAG_DAYS,
            "financing": f"{' then '.join(config.FINANCING_SERIES)}"
            f" + {config.FINANCING_SPREAD:.1%}",
            "risk_free": config.RISK_FREE_SERIES,
        },
        "strategies": {s: strategy_summary(run, s) for s in config.STRATEGIES},
        "regimes": json.loads(regime_table(run).to_json(orient="index")),
        "unlabelled_months": [str(d.date()) for d in run.labels.index[run.labels["regime"].isna()]],
        "recalculation_max_gap": max(gaps),
        "failures": run.failures,
    }


NAMES = {
    "environment_risk_parity": "Environment risk parity",
    "asset_risk_parity": "Asset risk parity",
    "mean_variance": "Mean-variance",
    "sixty_forty": "60/40",
}


def _pct(value, digits: int = 1) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{value:.{digits}%}"


def _num(value, digits: int = 2) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{value:.{digits}f}"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + " --- |" * len(header),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def render(summary: dict) -> str:
    s = summary["strategies"]
    settings = summary["settings"]
    first = next(iter(s.values()))["performance"]
    lines = [
        f"# Back-test, snapshot {summary['snapshot_hash']}",
        "",
        f"From {first['start']} to {first['end']}. Trades at the close {settings['lag_days']}"
        f" trading day after the signal; rebalancing when any weight, cash included, drifts more"
        f" than {settings['band'] * 100:.1f} percentage points from target;"
        f" {settings['cost_one_way'] * 1e4:.0f}bp per ETF trade;"
        f" borrowing at {settings['financing']}."
        f" Sharpe and Sortino are over {settings['risk_free']}."
        " Every figure is after costs and financing.",
        "",
        "## Performance",
        "",
    ]
    rows = []
    for name, row in s.items():
        p, dd = row["performance"], row["performance"]["max_drawdown"]
        rows.append(
            [
                NAMES[name],
                _pct(p["cagr"]),
                _pct(p["volatility"]),
                _num(p["sharpe"]),
                _num(p["sortino"]),
                _pct(dd["depth"]),
                f"{dd['peak']} → {dd['trough']}",
                dd["recovery"] or "not yet",
                _num(p["calmar"]),
                _pct(p["hit_rate"], 0),
            ]
        )
    lines += _table(
        [
            "Strategy",
            "CAGR",
            "Volatility",
            "Sharpe",
            "Sortino",
            "Max drawdown",
            "Peak → trough",
            "Recovered",
            "Calmar",
            "Positive months",
        ],
        rows,
    )

    periods = list(config.STRESS_PERIODS)
    lines += [
        "",
        "## Stress periods (return; deepest drawdown within)",
        "",
        "Each window runs from the close before its start date to its end date.",
        "",
    ]
    lines += _table(
        [
            "Strategy",
            *(
                f"{p} ({config.STRESS_PERIODS[p][0]} to {config.STRESS_PERIODS[p][1]})"
                for p in periods
            ),
        ],
        [
            [
                NAMES[n],
                *(
                    f"{_pct(r['stress'][p]['return'])}; {_pct(r['stress'][p]['max_drawdown'])}"
                    for p in periods
                ),
            ]
            for n, r in s.items()
        ],
    )

    years = sorted({y for row in s.values() for y in row["calendar_years"]})
    lines += [
        "",
        "## Calendar years",
        "",
        f"{years[0] if years else ''} starts at the {first['start']} close, fully in cash (BIL),"
        " with the first trade the next day; the last year is to date.",
        "",
    ]
    lines += _table(
        ["Year", *(NAMES[n] for n in s)],
        [[y, *(_pct(r["calendar_years"].get(y)) for r in s.values())] for y in years],
    )

    lines += [
        "",
        "## Realised against expected volatility (P7)",
        "",
        "Expected is the construction estimate for the month being held, averaged over"
        " the days in each group. The target is "
        f"{config.VOL_TARGET:.0%}; it is out of reach when the leverage cap binds.",
        "",
    ]
    rows = [
        [NAMES[n], group, str(g["days"]), _pct(g["realised"]), _pct(g["expected"])]
        for n, r in s.items()
        for group, g in r.get("volatility_target", {}).get("groups", {}).items()
    ]
    lines += _table(["Strategy", "Days held under", "Days", "Realised", "Expected"], rows)

    lines += ["", "## Trading, costs and financing (P8)", ""]
    rows = []
    for name, row in s.items():
        t = row["trading"]
        rows.append(
            [
                NAMES[name],
                str(t["trades"]["month_end"]),
                str(t["trades"]["band"]),
                _num(t["band_trades_per_year"], 1),
                _pct(t["turnover_per_year"], 0),
                _pct(t["etf_traded_per_year"], 0),
                _pct(t["cost_per_year"], 2),
                _pct(t["financing_per_year"], 2),
                _pct(t["mean_borrowing"], 0),
            ]
        )
    lines += _table(
        [
            "Strategy",
            "Month-end trades",
            "Band trades",
            "Band trades a year",
            "One-way turnover a year",
            "ETF value traded a year",
            "Costs a year",
            "Financing a year",
            "Average borrowing",
        ],
        rows,
    )
    lines += [
        "",
        "One-way turnover is half the sum of absolute weight changes, the cash/borrowing"
        " line included, as in Step 3. ETF value traded is what the 5bp is charged on:"
        " buys plus sells of every ETF (BIL included when held), not changes in borrowing."
        " Both count every trade after the first purchase. Costs and financing a year are"
        " the sum of each day's charge as a share of NAV, divided by the years; costs"
        " include the first purchase.",
        "",
        "A band trade can fall on a month-end signal day: it goes to the old target, and the"
        " month-end trade follows the next day. This follows from trading only after a"
        " signal is seen.",
        "",
    ]

    lines += [
        "## By regime (annualised mean monthly return)",
        "",
        "Months are labelled exactly as in the Step 2 regime report. Unlabelled months"
        f" ({', '.join(summary['unlabelled_months']) or 'none'}) are counted, not averaged.",
        "",
    ]
    lines += _table(
        ["Regime", "Months", *(NAMES[n] for n in s)],
        [
            [regime, str(row["months"]), *(_pct(row.get(n)) for n in s)]
            for regime, row in summary["regimes"].items()
        ],
    )

    lines += [
        "",
        "## Sensitivity: trading at the signal's own close",
        "",
        "Not used for any result above; it shows what a one-day delay costs or adds.",
        "",
    ]
    lines += _table(
        [
            "Strategy",
            "CAGR, next close",
            "CAGR, same close",
            "Sharpe, next close",
            "Sharpe, same close",
        ],
        [
            [
                NAMES[n],
                _pct(r["performance"]["cagr"], 2),
                _pct(r["no_lag"]["cagr"], 2),
                _num(r["performance"]["sharpe"], 3),
                _num(r["no_lag"]["sharpe"], 3),
            ]
            for n, r in s.items()
        ],
    )

    lines += [
        "",
        "## Checks (P10)",
        "",
        "- Second implementation (`recalculate`): works from the month-end targets and"
        " weights alone, finds its own trade dates and band trades, and must match the"
        " engine's trade list exactly and its NAV to within"
        f" {config.RECALCULATION_TOLERANCE:.0e}, for the main run and the same-close"
        f" sensitivity. Largest NAV gap {summary['recalculation_max_gap']:.1e}. It writes"
        " the cost rule the same way as the engine, so that rule is pinned by hand-checked"
        " tests instead.",
        f"- Failures: {len(summary['failures'])}.",
    ]
    lines += [f"  - {f}" for f in summary["failures"]]
    return "\n".join(lines) + "\n"


def main(
    argv: list[str] | None = None, data_dir: Path = data.DATA_DIR, reports_dir: Path = REPORTS_DIR
) -> int:
    """`make backtest`: back-test every strategy on a validated snapshot and write the report."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--snapshot", help="snapshot hash (default: latest that passed)")
    args = parser.parse_args(argv)
    snapshot = args.snapshot or data.latest_passing_snapshot(data_dir)
    run = run_all(data.load_prices(data_dir, snapshot), data.load_macro(data_dir, snapshot))
    summary = summarise(snapshot, run)
    folder = reports_dir / snapshot
    folder.mkdir(parents=True, exist_ok=True)
    navs = pd.DataFrame({s: r.nav for s, r in run.results.items()})
    navs.to_csv(folder / "nav.csv", index_label="date", float_format="%.10f")
    trades = pd.concat(
        [r.trades.assign(strategy=s) for s, r in run.results.items()], ignore_index=True
    )
    trades.to_csv(folder / "trades.csv", index=False, float_format="%.10g")
    for strategy, result in run.results.items():
        month_end = result.weights.groupby(result.weights.index.to_period("M")).tail(1)
        month_end.to_csv(
            folder / f"{strategy}_month_end_weights.csv", index_label="date", float_format="%.8f"
        )
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    (folder / "summary.md").write_text(render(summary))
    print(f"Back-test report: {folder / 'summary.md'} ({len(run.failures)} failures)")
    return 1 if run.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
