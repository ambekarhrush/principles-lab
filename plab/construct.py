"""Construction engine: target weights for four strategies at each month-end (P5, P6, P7).

At every rebalance date, using prices up to that close:

1. Estimate covariance from the shared window of included assets (`plab.covariance`).
2. Build each strategy's risky weights:
   - environment risk parity: equal risk within each basket, then equal risk across
     the four baskets (P5);
   - asset risk parity: equal risk from every asset;
   - mean-variance: best expected excess return per unit of risk, long-only, capped;
   - 60/40: fixed SPY/IEF benchmark.
3. Scale the first three to the volatility target, capped at the gross limit; the rest is
   cash (BIL), negative when borrowing (P7).
4. Check every invariant and record why the weights are what they are.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from plab import config, covariance, data

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports" / "construction"
CASH = config.CASH_ASSET


# --- risk arithmetic --------------------------------------------------------------------


def _aligned(weights: pd.Series, sigma: pd.DataFrame) -> np.ndarray:
    return weights.reindex(sigma.index, fill_value=0.0).to_numpy(dtype=float)


def portfolio_vol(weights: pd.Series, sigma: pd.DataFrame) -> float:
    w = _aligned(weights, sigma)
    return float(np.sqrt(w @ sigma.to_numpy() @ w))


def risk_contributions(weights: pd.Series, sigma: pd.DataFrame) -> pd.Series:
    """Each asset's contribution w_i (Sigma w)_i / vol. They sum to the portfolio volatility."""
    w = _aligned(weights, sigma)
    vol = portfolio_vol(weights, sigma)
    return pd.Series(w * (sigma.to_numpy() @ w) / vol, index=sigma.index)


def _largest_gap(contributions: pd.Series) -> float:
    shares = contributions / contributions.sum()
    return float((shares - 1 / len(shares)).abs().max())


def equal_risk_weights(sigma: pd.DataFrame) -> pd.Series:
    """Long-only weights, summing to 1, with every asset contributing equal risk.

    Solves the convex problem min 0.5 y'Sigma y - (1/n) sum log y_i by damped Newton steps
    (Spinu, 2013); its solution, rescaled to sum to 1, is the equal-risk portfolio.
    """
    s = sigma.to_numpy(dtype=float)
    n = len(s)
    budget = np.full(n, 1 / n)

    def objective(y):
        return 0.5 * y @ s @ y - budget @ np.log(y)

    y = 1 / np.sqrt(np.diag(s))
    for _ in range(200):
        gradient = s @ y - budget / y
        if np.abs(gradient * y).max() < 1e-14:
            break
        step = np.linalg.solve(s + np.diag(budget / y**2), gradient)
        length = 1.0
        while np.any(y - length * step <= 0) or objective(y - length * step) > objective(y):
            length /= 2
            if length < 1e-12:
                break
        y = y - length * step
    weights = pd.Series(y / y.sum(), index=sigma.index)
    gap = _largest_gap(risk_contributions(weights, sigma))
    if gap > config.RISK_PARITY_TOLERANCE:
        raise RuntimeError(f"Equal-risk solver missed tolerance: largest gap {gap:.2e}")
    return weights


# --- environment risk parity (P5) ---------------------------------------------------------


@dataclass(frozen=True)
class EnvironmentResult:
    weights: pd.Series  # risky weights summing to 1
    baskets: dict[str, pd.Series]  # each basket's own equal-risk weights, summing to 1
    basket_scale: pd.Series  # how much of each basket portfolio is held
    environment_risk: pd.Series  # each environment's contribution; sums to volatility


def environment_risk_parity(
    sigma: pd.DataFrame, baskets: dict[str, tuple[str, ...]] = config.ENVIRONMENT_MAP
) -> EnvironmentResult:
    """Equal risk within each basket, then equal risk from each basket (P5)."""
    basket_weights = {}
    for environment, assets in baskets.items():
        held = [a for a in assets if a in sigma.index]
        if not held:
            raise ValueError(f"Basket {environment} has no asset with enough history")
        basket_weights[environment] = equal_risk_weights(sigma.loc[held, held])

    # Each column is one basket portfolio expressed over all assets.
    holdings = pd.DataFrame(basket_weights).reindex(sigma.index).fillna(0.0)
    basket_sigma = holdings.T @ sigma @ holdings
    scale = equal_risk_weights(basket_sigma)
    weights = holdings @ scale
    environment_risk = scale * (basket_sigma @ scale) / np.sqrt(scale @ basket_sigma @ scale)
    return EnvironmentResult(weights, basket_weights, scale, environment_risk)


# --- mean-variance ------------------------------------------------------------------------


@dataclass(frozen=True)
class MeanVarianceResult:
    weights: pd.Series
    fallback: bool  # True when no capped portfolio could reach a positive excess return


def _solve(objective, constraints, n, bounds, start):
    result = minimize(
        objective,
        start,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000},
    )
    if not result.success:
        raise RuntimeError(f"Mean-variance solver failed: {result.message}")
    return result.x


def best_capped_return(mu: np.ndarray, cap: float) -> float:
    """Highest expected return any fully invested, long-only, capped portfolio can reach."""
    remaining, total = 1.0, 0.0
    for value in sorted(mu, reverse=True):
        take = min(cap, remaining)
        total, remaining = total + take * value, remaining - take
    return total


def mean_variance(
    excess: pd.Series, sigma: pd.DataFrame, max_weight: float = config.MV_MAX_WEIGHT
) -> MeanVarianceResult:
    """Long-only, capped portfolio with the highest expected excess return per unit of risk.

    Solved in its convex form: minimise y'Sigma y subject to excess'y = 1, y >= 0 and
    y_i <= cap x sum(y); the weights are y / sum(y). If no fully invested, capped portfolio
    can reach a positive expected excess return, that problem has no solution and the
    minimum-variance portfolio is held instead.
    """
    s = sigma.to_numpy(dtype=float)
    mu = excess.reindex(sigma.index).to_numpy(dtype=float)
    n = len(s)
    cap = max(max_weight, 1 / n)  # with very few assets, the cap must allow full investment

    def variance(y):
        return y @ s @ y

    if best_capped_return(mu, cap) <= 0:
        start = np.full(n, 1 / n)
        constraints = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
        w = _solve(variance, constraints, n, [(0, cap)] * n, start)
        return MeanVarianceResult(pd.Series(w / w.sum(), index=sigma.index), True)

    # Scaling expected returns leaves the weights unchanged (they are y / sum(y)) and keeps
    # the problem well conditioned for the solver.
    mu = mu / mu.max()
    positive = np.where(mu > 0, mu, 0)
    start = positive / (positive @ positive)
    constraints = [
        {"type": "eq", "fun": lambda y: mu @ y - 1},
        {"type": "ineq", "fun": lambda y: cap * y.sum() - y},
    ]
    y = _solve(variance, constraints, n, [(0, None)] * n, start)
    weights = np.clip(y, 0, None)
    return MeanVarianceResult(pd.Series(weights / weights.sum(), index=sigma.index), False)


# --- volatility target (P7) ---------------------------------------------------------------


@dataclass(frozen=True)
class VolTargetResult:
    weights: pd.Series  # includes cash; sums to 1
    scale: float
    cap_binding: bool
    risky_vol: float  # before scaling
    expected_vol: float  # after scaling


def vol_target(weights: pd.Series, sigma: pd.DataFrame) -> VolTargetResult:
    """Scale risky weights to the volatility target, within the gross cap; the rest is cash."""
    risky_vol = portfolio_vol(weights, sigma)
    gross = float(weights.abs().sum())
    wanted = config.VOL_TARGET / risky_vol
    cap = config.MAX_GROSS_LEVERAGE / gross
    scale = min(wanted, cap)
    scaled = weights * scale
    scaled[CASH] = 1.0 - scaled.sum()
    return VolTargetResult(scaled, scale, wanted > cap, risky_vol, risky_vol * scale)


# --- building targets --------------------------------------------------------------------


@dataclass(frozen=True)
class Targets:
    weights: dict[str, pd.DataFrame]  # strategy -> dates x tickers (including cash)
    explanations: pd.DataFrame  # one row per date and strategy
    failures: list[str]  # invariant breaches; any one blocks publication (P10)


def rebalance_dates(prices: pd.DataFrame, start) -> pd.DatetimeIndex:
    """The last trading day of each month from `start`; an unfinished final month is skipped."""
    days = prices.dropna(how="all").index
    days = days[days >= pd.Timestamp(start)]
    month_ends = pd.Series(days, index=days).groupby(days.to_period("M")).max()
    if len(days) and days[-1] < days[-1] + pd.offsets.BMonthEnd(0):
        month_ends = month_ends.iloc[:-1]
    return pd.DatetimeIndex(month_ends.to_numpy())


def turnover(after: pd.Series, before: pd.Series) -> float:
    """One-way turnover including cash: half the sum of absolute changes in every holding.

    Including cash matters when leverage changes: gearing up is all buying, funded by cash.
    """
    index = after.index.union(before.index)
    change = after.reindex(index, fill_value=0.0) - before.reindex(index, fill_value=0.0)
    return float(change.abs().sum() / 2)


def _describe(series: pd.Series, limit: int = 3) -> str:
    top = series[series.abs() > 1e-12].sort_values(key=abs, ascending=False).head(limit)
    return "; ".join(f"{name} {value:+.1%}" for name, value in top.items())


def risky_assets(prices: pd.DataFrame) -> list[str]:
    """The risky assets targets are built from, in universe order. The order matters a little:
    the covariance estimate and the solvers see assets in this order."""
    return [t for t in config.UNIVERSE if t != CASH and t in prices]


def build_targets(
    prices: pd.DataFrame, start=config.BACKTEST_START, estimator=covariance.ledoit_wolf
) -> Targets:
    """Month-end targets for every strategy. `estimator` is swapped only to test P6's claim
    that shrinkage makes weights more stable (`covariance.sample_covariance`)."""
    returns = covariance.daily_returns(prices)
    risky = risky_assets(prices)
    tickers = sorted(config.UNIVERSE)
    rows: dict[str, list[pd.Series]] = {s: [] for s in config.STRATEGIES}
    explanations, failures = [], []
    previous = {s: pd.Series(0.0, index=tickers) for s in config.STRATEGIES}

    for date in rebalance_dates(prices, start):
        window = covariance.estimation_window(returns, date, risky)
        common = {
            "date": date,
            "excluded": ", ".join(window.excluded),
            "window_days": len(window.returns),
        }
        sigma, intensity, excess, cash_days = None, float("nan"), None, 0
        if window.included:
            sigma, intensity = estimator(window.returns)
            cash_returns = (
                returns[CASH].reindex(window.returns.index) if CASH in returns else pd.Series()
            )
            cash_days = int(cash_returns.notna().sum())
            cash = cash_returns.mean() if cash_days else 0.0
            excess = (window.returns.mean() - cash) * config.TRADING_DAYS_PER_YEAR

        for strategy in config.STRATEGIES:
            note, gap, environment_shares = "", float("nan"), ""
            risky_weights = pd.Series(dtype=float)
            try:
                if strategy == "sixty_forty":
                    risky_weights = pd.Series(config.BENCHMARK_WEIGHTS, dtype=float)
                elif sigma is None:
                    note = "no asset has a year of history: all cash"
                elif strategy == "environment_risk_parity":
                    result = environment_risk_parity(sigma)
                    risky_weights = result.weights
                    gap = _largest_gap(result.environment_risk)
                    shares = result.environment_risk / result.environment_risk.sum()
                    environment_shares = "; ".join(f"{k} {v:.1%}" for k, v in shares.items())
                    if gap > config.RISK_PARITY_TOLERANCE:
                        failures.append(f"{date.date()} environment risk gap {gap:.2e}")
                elif strategy == "asset_risk_parity":
                    risky_weights = equal_risk_weights(sigma)
                else:
                    result = mean_variance(excess, sigma)
                    risky_weights = result.weights
                    if result.fallback:
                        note = "no reachable positive excess return: minimum variance"
                    elif cash_days < len(window.returns):
                        note = (
                            f"cash return from {cash_days} of {len(window.returns)} days "
                            "(BIL history shorter than the window)"
                        )
            except (ValueError, RuntimeError) as error:
                failures.append(f"{date.date()} {strategy}: {error}")
                note = f"failed: {error}; all cash"
                risky_weights = pd.Series(dtype=float)

            if strategy in config.VOL_TARGETED and len(risky_weights):
                target = vol_target(risky_weights, sigma)
                weights, scale, binding = target.weights, target.scale, target.cap_binding
                risky_vol, expected = target.risky_vol, target.expected_vol
            else:
                weights = risky_weights.copy()
                weights[CASH] = 1.0 - weights.sum()
                scale, binding = 1.0, False
                covered = sigma is not None and set(risky_weights.index) <= set(sigma.index)
                risky_vol = portfolio_vol(risky_weights, sigma) if covered else float("nan")
                expected = risky_vol

            weights = weights.reindex(tickers, fill_value=0.0)
            if abs(weights.sum() - 1) > config.WEIGHT_SUM_TOLERANCE:
                failures.append(f"{date.date()} {strategy}: weights sum to {weights.sum():.6f}")
            contributors = ""
            if (
                sigma is not None
                and len(risky_weights)
                and set(risky_weights.index) <= set(sigma.index)
            ):
                held = weights.drop(CASH)
                contributions = risk_contributions(held, sigma)
                if (
                    abs(contributions.sum() - portfolio_vol(held, sigma))
                    > config.RISK_CONTRIB_TOLERANCE
                ):
                    failures.append(f"{date.date()} {strategy}: risk contributions do not sum")
                contributors = _describe(contributions / contributions.sum())
            explanations.append(
                common
                | {
                    "strategy": strategy,
                    "shrinkage": intensity,
                    "risky_vol": risky_vol,
                    "scale": scale,
                    "cap_binding": binding,
                    "expected_vol": expected,
                    "gross": float(weights.drop(CASH).abs().sum()),
                    "cash": float(weights[CASH]),
                    "environment_risk": environment_shares,
                    "largest_environment_gap": gap,
                    "top_risk": contributors,
                    "largest_changes": _describe(weights - previous[strategy]),
                    "turnover": turnover(weights, previous[strategy]),
                    "note": note,
                }
            )
            rows[strategy].append(weights.rename(date))
            previous[strategy] = weights

    frames = {s: pd.DataFrame(r, columns=tickers) for s, r in rows.items()}
    return Targets(frames, pd.DataFrame(explanations), failures)


# --- report ------------------------------------------------------------------------------


def summarise(targets: Targets) -> dict:
    e = targets.explanations
    strategies = {}
    for strategy in config.STRATEGIES:
        rows = e[e["strategy"] == strategy]
        later = rows.iloc[1:]  # the first month's turnover is the initial purchase
        strategies[strategy] = {
            "mean_expected_vol": float(rows["expected_vol"].mean()),
            "mean_gross": float(rows["gross"].mean()),
            "mean_cash": float(rows["cash"].mean()),
            "months_cap_binding": int(rows["cap_binding"].sum()),
            "mean_monthly_turnover": float(later["turnover"].mean()) if len(later) else None,
            "months_with_note": int((rows["note"] != "").sum()),
        }
    first_held = {}
    for ticker in sorted({t for x in e["excluded"] for t in x.split(", ") if t}):
        held = e[~e["excluded"].str.contains(ticker)]
        first_held[ticker] = str(held["date"].min().date()) if len(held) else None
    return {
        "rebalance_dates": int(e["date"].nunique()),
        "first_date": str(e["date"].min().date()) if len(e) else None,
        "last_date": str(e["date"].max().date()) if len(e) else None,
        "mean_shrinkage": float(e["shrinkage"].mean()) if len(e) else None,
        "first_held": first_held,
        "strategies": strategies,
        "failures": targets.failures,
    }


def render(snapshot: str, targets: Targets, summary: dict) -> str:
    def pct(value):
        return "" if value is None or pd.isna(value) else f"{value:.1%}"

    lines = [
        f"# Construction report, snapshot {snapshot}",
        "",
        f"{summary['rebalance_dates']} month-end rebalances, {summary['first_date']} to "
        f"{summary['last_date']}, each using prices up to that close. Invariant failures: "
        f"**{len(summary['failures'])}**.",
        "",
        "## Strategies on average",
        "",
        "| Strategy | Expected vol | Gross | Cash | Months at the leverage cap | "
        "Monthly turnover | Months with a note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, s in summary["strategies"].items():
        lines.append(
            f"| {name} | {pct(s['mean_expected_vol'])} | {s['mean_gross']:.2f}x | "
            f"{pct(s['mean_cash'])} | {s['months_cap_binding']} | "
            f"{pct(s['mean_monthly_turnover'])} | {s['months_with_note']} |"
        )
    lines += [
        "",
        "Turnover is one-way and includes cash: half the sum of absolute changes in every "
        "holding from one month-end target to the next, before any drift. Step 4 measures what "
        "is actually traded.",
        "",
        "## Latest targets",
        "",
    ]
    tickers = sorted(config.UNIVERSE)
    lines += ["| Strategy | " + " | ".join(tickers) + " |", "|" + " --- |" * (len(tickers) + 1)]
    for name, frame in targets.weights.items():
        if len(frame):
            latest = frame.iloc[-1]
            lines.append(f"| {name} | " + " | ".join(f"{latest[t]:.1%}" for t in tickers) + " |")
    e = targets.explanations
    erp = e[e["strategy"] == "environment_risk_parity"]
    if len(erp):
        last = erp.iloc[-1]
        lines += [
            "",
            f"Environment risk on {last['date'].date()}: {last['environment_risk']}. Largest gap "
            f"from an equal share on any date: {erp['largest_environment_gap'].max():.2e} "
            f"(tolerance {config.RISK_PARITY_TOLERANCE:.0e}).",
        ]
    lines += [
        "",
        "## Assets held only once they had a year of history",
        "",
        *[f"- {t}: first held {d}" for t, d in summary["first_held"].items()],
        "",
        f"Average shrinkage toward constant correlation: {pct(summary['mean_shrinkage'])}.",
        "",
        "Every rebalance, with the reasons behind it, is in `explanations.csv`.",
    ]
    if summary["failures"]:
        lines += ["", "## Failures", "", *[f"- {f}" for f in summary["failures"]]]
    return "\n".join(lines) + "\n"


def main(
    argv: list[str] | None = None, data_dir: Path = data.DATA_DIR, reports_dir: Path = REPORTS_DIR
) -> int:
    """`make construct`: build month-end targets for every strategy from a validated snapshot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--snapshot", help="snapshot hash (default: latest that passed)")
    args = parser.parse_args(argv)
    snapshot = args.snapshot or data.latest_passing_snapshot(data_dir)
    targets = build_targets(data.load_prices(data_dir, snapshot))
    folder = reports_dir / snapshot
    folder.mkdir(parents=True, exist_ok=True)
    for strategy, frame in targets.weights.items():
        # Full precision, so the back-test can be reproduced from these files to 1e-10.
        frame.to_csv(folder / f"{strategy}_weights.csv", index_label="date", float_format="%.17g")
    # Ten significant figures, so tiny values such as solver gaps stay visible.
    targets.explanations.to_csv(folder / "explanations.csv", index=False, float_format="%.10g")
    summary = {"snapshot_hash": snapshot} | summarise(targets)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    (folder / "summary.md").write_text(render(snapshot, targets, summary))
    print(f"Construction report: {folder / 'summary.md'} ({len(targets.failures)} failures)")
    return 1 if targets.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
