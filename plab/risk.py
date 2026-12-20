"""Risk engine: daily risk of the holdings each strategy actually held (P6, P10).

For every trading day, on that close's holdings from the Step 4 back-test, using only data
up to that close:

- volatility from the shrinkage covariance (Step 3's window) and from EWMA (λ = 0.94);
- one-day VaR and expected shortfall (ES) by three methods: historical, normal with the
  shrinkage covariance, normal with the EWMA covariance;
- risk contributions by asset and by environment, which must sum to volatility (P10);
- the next day's return on the same holdings, unchanged, to backtest each VaR.

On the latest day it also measures macro factor exposures and factor contributions,
replays named stress windows, and splits the change in volatility since the previous
month-end into an exposure part and a market part. Factor exposures are also written for
every month-end.

Risk is measured on the risky assets; cash and borrowing are treated as riskless (P7). The
next-day return includes the cash line at BIL's return.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm

from plab import backtest, config, construct, covariance, data

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports" / "risk"
CASH = config.CASH_ASSET
ROOT_YEAR = math.sqrt(config.TRADING_DAYS_PER_YEAR)
METHODS = ("historical", "normal", "ewma")  # normal = shrinkage covariance


# --- VaR and expected shortfall ------------------------------------------------------------


def normal_var(sigma: float, confidence: float) -> float:
    """One-day VaR of a zero-mean normal return with daily volatility `sigma`, as a loss."""
    return float(norm.ppf(confidence) * sigma)


def normal_es(sigma: float, confidence: float) -> float:
    """Expected loss beyond the VaR of a zero-mean normal: sigma x phi(z) / (1 - c)."""
    return float(sigma * norm.pdf(norm.ppf(confidence)) / (1 - confidence))


def tail_count(n: int, confidence: float) -> int:
    """How many of n days lie in the tail: n(1 - c) rounded up. Rounding to 9 decimals first
    stops floating-point noise (100 x 0.01 = 1.0000000000000009) adding a day."""
    return max(1, math.ceil(round(n * (1 - confidence), 9)))


def _worst(returns: np.ndarray, k: int) -> np.ndarray:
    return np.sort(np.partition(returns, k - 1)[:k])


def historical_var(returns: np.ndarray, confidence: float) -> float:
    """The k-th worst return in the window, as a loss (k = `tail_count`)."""
    k = tail_count(len(returns), confidence)
    return float(-_worst(np.asarray(returns, float), k)[-1])


def historical_es(returns: np.ndarray, confidence: float) -> float:
    """The mean of the k worst returns, as a loss."""
    k = tail_count(len(returns), confidence)
    return float(-_worst(np.asarray(returns, float), k).mean())


def ewma_cov(returns: pd.DataFrame, lam: float = config.EWMA_LAMBDA) -> pd.DataFrame:
    """Daily covariance with weight λ^k on the return k days before the last, normalised to
    sum to one, around a zero mean (RiskMetrics). Over a 756-day window the weight left out
    beyond it is below 1e-20, so normalising changes nothing material."""
    x = returns.to_numpy(float)
    weights = lam ** np.arange(len(x) - 1, -1, -1, dtype=float)
    weights /= weights.sum()
    cov = (x * weights[:, None]).T @ x
    return pd.DataFrame(cov, index=returns.columns, columns=returns.columns)


# --- contributions -------------------------------------------------------------------------


def equal_split(assets) -> pd.DataFrame:
    """Each asset's holding split equally across the environments it belongs to (P4)."""
    rows = {}
    for asset in assets:
        homes = config.environments_for(asset)
        rows[asset] = {e: (1 / len(homes) if e in homes else 0.0) for e in config.ENVIRONMENTS}
    return pd.DataFrame.from_dict(rows, orient="index", columns=list(config.ENVIRONMENTS))


def basket_split(sigma: pd.DataFrame) -> pd.DataFrame:
    """Environment risk parity's split: each asset's holding divided across baskets in the
    proportions of its basket positions in the target built from `sigma` (Step 3)."""
    built = construct.environment_risk_parity(sigma)
    positions = pd.DataFrame(
        {
            e: built.baskets[e].reindex(sigma.index, fill_value=0.0) * built.basket_scale[e]
            for e in config.ENVIRONMENTS
        }
    )
    return positions.div(positions.sum(axis=1), axis=0).fillna(0.0)


def environment_contributions(
    weights: pd.Series, sigma: pd.DataFrame, split: pd.DataFrame
) -> pd.Series:
    """Each environment's contribution: its sleeve h_e (holdings times the split) times the
    marginal risk Sigma w, over volatility. Sleeves add up to the holdings, so contributions
    add up to volatility."""
    w = weights.reindex(sigma.index, fill_value=0.0)
    marginal = sigma @ w
    vol = math.sqrt(float(w @ marginal))
    shares = split.reindex(sigma.index, fill_value=0.0)
    return pd.Series({e: float((w * shares[e]) @ marginal) / vol for e in shares.columns})


# --- factors -------------------------------------------------------------------------------


@dataclass(frozen=True)
class FactorModel:
    betas: pd.DataFrame  # assets x factors
    factor_cov: pd.DataFrame  # annualised
    specific: pd.Series  # annualised residual variance per asset
    r_squared: pd.Series


def _level(table: pd.DataFrame) -> pd.Series:
    rows = table.dropna(subset=["value"])
    return rows.set_index("date")["value"].sort_index().astype(float)


def weekly_factors(prices: pd.DataFrame, macro: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Weekly factor moves, Wednesday close to Wednesday close (P6). Levels quoted in
    percent move by their change over 100; prices and the dollar index by their return.

    A week whose last observation is more than a day before its Wednesday (a source that
    has stopped publishing, such as the dollar index ending before the prices do) has no
    level, so its move is missing rather than a flat zero from a carried-forward value.
    These are current-vintage series used as risk descriptors, not point-in-time signals."""
    columns = {}
    for name, (source, how) in config.FACTORS.items():
        level = (prices[source] if source in prices else _level(macro[source])).dropna()
        weekly = level.resample(config.FACTOR_WEEK).last()
        seen = pd.Series(level.index, index=level.index).resample(config.FACTOR_WEEK).last()
        weekly[seen.reindex(weekly.index) < weekly.index - pd.Timedelta(days=1)] = np.nan
        columns[name] = weekly.diff() / 100 if how == "change" else weekly.pct_change()
    return pd.DataFrame(columns).iloc[1:]


def factor_model(assets: pd.DataFrame, factors: pd.DataFrame) -> FactorModel:
    """Ordinary least squares of each asset on every factor, with an intercept. Variances
    are sample variances (residuals over T - K - 1), annualised by 52 weeks."""
    x = np.column_stack([np.ones(len(factors)), factors.to_numpy(float)])
    y = assets.to_numpy(float)
    coef, *_ = np.linalg.lstsq(x, y, rcond=None)
    residual = y - x @ coef
    dof = max(len(y) - x.shape[1], 1)
    per_year = config.WEEKS_PER_YEAR
    specific = pd.Series((residual**2).sum(axis=0) / dof * per_year, index=assets.columns)
    total = ((y - y.mean(axis=0)) ** 2).sum(axis=0)
    r2 = 1 - (residual**2).sum(axis=0) / np.where(total > 0, total, np.nan)
    return FactorModel(
        betas=pd.DataFrame(coef[1:].T, index=assets.columns, columns=factors.columns),
        factor_cov=factors.cov() * per_year,
        specific=specific,
        r_squared=pd.Series(r2, index=assets.columns),
    )


def factor_model_at(
    weekly_assets: pd.DataFrame, factors: pd.DataFrame, day: pd.Timestamp
) -> FactorModel | None:
    """The model from the last 156 weeks ending on or before `day`, for assets with enough
    weeks; None when fewer than the minimum are available. The week containing `day` is
    used only if it has ended (its Wednesday is on or before `day`)."""
    both = factors.loc[:day].join(weekly_assets.loc[:day], how="inner")
    assets = [a for a in weekly_assets if both[a].notna().sum() >= config.FACTOR_MIN_WEEKS]
    window = both[list(factors.columns) + assets].dropna().tail(config.FACTOR_WINDOW_WEEKS)
    if len(window) < config.FACTOR_MIN_WEEKS or not assets:
        return None
    return factor_model(window[assets], window[list(factors.columns)])


def factor_exposure(weights: pd.Series, model: FactorModel) -> pd.Series:
    """Portfolio exposure to each factor: the holdings-weighted sum of asset betas. A
    holding the model does not cover (too few weeks of history) is an error, not a zero."""
    missing = sorted(set(weights[weights != 0].index) - set(model.betas.index))
    if missing:
        raise ValueError(f"factor model has no betas for held assets: {', '.join(missing)}")
    w = weights.reindex(model.betas.index, fill_value=0.0)
    return model.betas.T @ w


def factor_contributions(weights: pd.Series, model: FactorModel) -> pd.Series:
    """Factor and specific contributions to the factor model's volatility; they sum to it."""
    b = factor_exposure(weights, model)
    w = weights.reindex(model.betas.index, fill_value=0.0)
    common = model.factor_cov @ b
    specific = float((w**2 * model.specific).sum())
    vol = math.sqrt(float(b @ common) + specific)
    return pd.concat([b * common / vol, pd.Series({"specific": specific / vol})])


# --- stress and change -----------------------------------------------------------------------


def stress_replay(weights: pd.Series, prices: pd.DataFrame, start, end) -> pd.Series:
    """Profit or loss by asset, as a share of NAV, if today's holdings had been held through
    the window: from the close before `start` to the close on or before `end`. Empty when
    the data do not cover the window."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    before = prices.index[prices.index < start]
    if not len(before) or prices.index[-1] < end:
        return pd.Series(dtype=float)
    base, last = prices.loc[before[-1]], prices.loc[:end].iloc[-1]
    held = weights[weights != 0]
    return held * (last[held.index] / base[held.index] - 1)


def _vol(w: pd.Series, sigma: pd.DataFrame) -> float:
    w = w.reindex(sigma.index, fill_value=0.0)
    return math.sqrt(float(w @ sigma @ w))


def risk_change(w0: pd.Series, sigma0: pd.DataFrame, w1: pd.Series, sigma1: pd.DataFrame) -> dict:
    """Split vol(w1, Sigma1) - vol(w0, Sigma0) into exposure and market parts, each the
    average over both orders of change (a two-player Shapley split), so they sum exactly.
    By asset: the change in each asset's contribution. Assets missing from one date's
    covariance count as zero variance there."""
    assets = sigma0.index.union(sigma1.index)
    s0 = sigma0.reindex(index=assets, columns=assets, fill_value=0.0)
    s1 = sigma1.reindex(index=assets, columns=assets, fill_value=0.0)
    v = {(i, j): _vol(w, s) for i, w in ((0, w0), (1, w1)) for j, s in ((0, s0), (1, s1))}
    after = construct.risk_contributions(w1.reindex(assets, fill_value=0.0), s1)
    before = construct.risk_contributions(w0.reindex(assets, fill_value=0.0), s0)
    return {
        "before": v[0, 0],
        "after": v[1, 1],
        "total": v[1, 1] - v[0, 0],
        "exposure": 0.5 * ((v[1, 0] - v[0, 0]) + (v[1, 1] - v[0, 1])),
        "market": 0.5 * ((v[0, 1] - v[0, 0]) + (v[1, 1] - v[1, 0])),
        "by_asset": {a: float(x) for a, x in (after - before).items() if abs(x) > 0},
    }


# --- VaR backtest -----------------------------------------------------------------------------


def _loglik(n: int, x: int, p: float) -> float:
    """Binomial log-likelihood, with 0 x log 0 taken as 0."""
    out = 0.0
    if n - x:
        out += (n - x) * math.log(1 - p)
    if x:
        out += x * math.log(p)
    return out


def kupiec(n: int, x: int, p: float) -> dict:
    """Kupiec's proportion-of-failures test: is x exceptions in n days consistent with a
    true rate p? Likelihood ratio against the observed rate, chi-squared with 1 degree."""
    lr = -2 * (_loglik(n, x, p) - _loglik(n, x, x / n)) if n else 0.0
    p_value = float(chi2.sf(lr, 1))
    return {"lr": lr, "p_value": p_value, "reject": p_value < config.VAR_BACKTEST_SIGNIFICANCE}


def christoffersen(exceptions: np.ndarray) -> dict:
    """Christoffersen's independence test: is an exception more likely the day after one?
    Compares the chance of an exception after a quiet day and after an exception."""
    e = np.asarray(exceptions, dtype=bool)
    prev, curr = e[:-1], e[1:]
    n00, n01 = int((~prev & ~curr).sum()), int((~prev & curr).sum())
    n10, n11 = int((prev & ~curr).sum()), int((prev & curr).sum())
    total = n00 + n01 + n10 + n11
    if not total or not (n01 + n11):
        return {"lr": 0.0, "p_value": 1.0, "reject": False}
    pi = (n01 + n11) / total
    pi0 = n01 / (n00 + n01) if n00 + n01 else 0.0
    pi1 = n11 / (n10 + n11) if n10 + n11 else 0.0
    restricted = _loglik(total, n01 + n11, pi)
    unrestricted = _loglik(n00 + n01, n01, pi0) + _loglik(n10 + n11, n11, pi1)
    lr = -2 * (restricted - unrestricted)
    p_value = float(chi2.sf(lr, 1))
    return {"lr": lr, "p_value": p_value, "reject": p_value < config.VAR_BACKTEST_SIGNIFICANCE}


def traffic_light(count: int) -> str:
    """Basel zone for the exceptions in one 250-day window."""
    if count <= config.TRAFFIC_LIGHT_GREEN_MAX:
        return "green"
    return "amber" if count <= config.TRAFFIC_LIGHT_AMBER_MAX else "red"


def exceptions(var: pd.Series, next_day: pd.Series) -> pd.Series:
    """True where the next day's return lost more than today's VaR. Days without a next
    return (the last) are left out."""
    known = var.notna() & next_day.notna()
    return (next_day[known] < -var[known]).astype(bool)


def var_backtest(var: pd.Series, next_day: pd.Series) -> dict:
    """Every test, for one VaR series against the next day's returns."""
    hits = exceptions(var, next_day)
    n, x = len(hits), int(hits.sum())
    rate = 1 - config.VAR_CONFIDENCE
    pof = kupiec(n, x, rate)
    counts = hits.astype(int).rolling(config.TRAFFIC_LIGHT_WINDOW_DAYS).sum().dropna().astype(int)
    zones = counts.map(traffic_light)
    return {
        "days": n,
        "exceptions": x,
        "rate": x / n if n else None,
        "kupiec": pof,
        "christoffersen": christoffersen(hits.to_numpy()),
        "passes": None if not n else not pof["reject"],
        "worst_window": int(counts.max()) if len(counts) else None,
        "worst_window_end": str(counts.idxmax().date()) if len(counts) else None,
        "latest_zone": zones.iloc[-1] if len(zones) else None,
        "share_of_windows": (
            {z: float((zones == z).mean()) for z in ("green", "amber", "red")} if len(zones) else {}
        ),
    }


# --- the daily engine ------------------------------------------------------------------------


@dataclass(frozen=True)
class Market:
    """What is known at one close: the window and both covariance estimates."""

    window: pd.DataFrame  # shared daily returns of included assets
    shrunk: pd.DataFrame  # annualised
    ewma: pd.DataFrame  # daily


def measure(w: pd.Series, market: Market, split: pd.DataFrame) -> dict:
    """Every risk measure of holdings `w` at one close: volatility (shrunk and EWMA), gross,
    99% VaR and 97.5%/99% ES by three methods, and the two contribution gaps."""
    risky = w.reindex(market.shrunk.index, fill_value=0.0)
    vol = _vol(risky, market.shrunk)
    daily = vol / ROOT_YEAR
    ewma_daily = _vol(risky, market.ewma)
    pnl = market.window.to_numpy(float) @ risky.to_numpy(float)
    row = {
        "volatility": vol,
        "volatility_ewma": ewma_daily * ROOT_YEAR,
        "gross": float(risky.abs().sum()),
        "var_historical": historical_var(pnl, config.VAR_CONFIDENCE),
        "var_normal": normal_var(daily, config.VAR_CONFIDENCE),
        "var_ewma": normal_var(ewma_daily, config.VAR_CONFIDENCE),
    }
    for c in config.ES_CONFIDENCES:
        tag = f"{c * 1000:.0f}"
        row[f"es{tag}_historical"] = historical_es(pnl, c)
        row[f"es{tag}_normal"] = normal_es(daily, c)
        row[f"es{tag}_ewma"] = normal_es(ewma_daily, c)
    contributions = construct.risk_contributions(risky, market.shrunk)
    row["contribution_gap"] = abs(float(contributions.sum()) - vol)
    environments = environment_contributions(risky, market.shrunk, split)
    row["environment_gap"] = abs(float(environments.sum()) - vol)
    return row


def active_split(
    name: str, day: pd.Timestamp, schedules: dict, splits_at: dict, included
) -> pd.DataFrame:
    """The environment split in force on `day`: environment risk parity's basket split from
    the signal behind its latest month-end trade; other strategies use the equal split. A
    scheduled strategy without a split for its latest signal is an error, not a fallback."""
    if name in schedules:
        traded = schedules[name][schedules[name].index <= day]
        signal = traded.iloc[-1] if len(traded) else None
        if signal not in splits_at:
            raise ValueError(f"{name}: no environment split for the signal behind {day.date()}")
        return splits_at[signal]
    return equal_split(included)


def daily_risk_many(
    prices: pd.DataFrame,
    holdings: dict[str, pd.DataFrame],
    schedules: dict[str, pd.Series] | None = None,
    navs: dict[str, pd.Series] | None = None,
    keep: set | None = None,
) -> tuple[dict[str, pd.DataFrame], dict[pd.Timestamp, Market], dict]:
    """Daily risk for several strategies, estimating each day's covariance once.

    `schedules` maps a strategy to its month-end trades (trade date -> signal date); for
    those strategies the environment split is environment risk parity's basket split from
    the signal date, used from the trade date. Other strategies use the equal split.
    `navs` adds the actual next-day return. Markets on the `keep` days are returned, with
    the basket splits computed on signal days.
    """
    schedules, navs, keep = schedules or {}, navs or {}, keep or set()
    returns = covariance.daily_returns(prices)
    risky = [t for t in prices.columns if t != CASH]
    days = sorted(set().union(*(h.index for h in holdings.values())))
    signals = {pd.Timestamp(s) for schedule in schedules.values() for s in schedule.to_numpy()}
    position = {d: i for i, d in enumerate(prices.index)}
    splits_at: dict[pd.Timestamp, pd.DataFrame] = {}
    rows: dict[str, dict] = {name: {} for name in holdings}
    kept: dict[pd.Timestamp, Market] = {}

    for day in days:
        window = covariance.estimation_window(returns, day, risky)
        if not window.included:
            continue
        shrunk, _ = covariance.ledoit_wolf(window.returns)
        market = Market(window.returns, shrunk, ewma_cov(window.returns))
        if day in keep:
            kept[day] = market
        if day in signals:
            splits_at[day] = basket_split(shrunk)
        i = position[day]
        following = returns.iloc[i + 1] if i + 1 < len(returns) else None
        for name, frame in holdings.items():
            if day not in frame.index:
                continue
            w = frame.loc[day]
            held = w.drop(CASH, errors="ignore")
            if not (held != 0).any():
                continue
            if set(held[held != 0].index) - set(window.included):
                raise ValueError(f"{name} holds an asset without a covariance on {day.date()}")
            split = active_split(name, day, schedules, splits_at, window.included)
            row = measure(w, market, split)
            row["next_hypothetical"] = np.nan
            if following is not None:
                move = following.reindex(w.index)
                if not move[w != 0].isna().any():
                    row["next_hypothetical"] = float((w[w != 0] * move[w != 0]).sum())
            if name in navs:
                nav = navs[name]
                k = nav.index.get_indexer([day])[0]
                row["next_actual"] = (
                    float(nav.iloc[k + 1] / nav.iloc[k] - 1) if 0 <= k < len(nav) - 1 else np.nan
                )
            rows[name][day] = row
    tables = {
        name: pd.DataFrame.from_dict(r, orient="index").rename_axis("date")
        for name, r in rows.items()
    }
    return tables, kept, splits_at


def daily_risk(prices: pd.DataFrame, holdings: pd.DataFrame) -> pd.DataFrame:
    """Daily risk of one set of holdings (equal environment split)."""
    return daily_risk_many(prices, {"portfolio": holdings})[0]["portfolio"]


# --- the full run -----------------------------------------------------------------------------


def month_ends(index: pd.DatetimeIndex) -> list[pd.Timestamp]:
    return list(pd.Series(index, index=index).groupby(index.to_period("M")).max())


def shrinkage_stability(prices: pd.DataFrame, shrunk: construct.Targets) -> dict:
    """P6's claim, tested: rebuild environment risk parity with the plain sample covariance
    and compare how much its weights move month to month."""
    plain = construct.build_targets(prices, estimator=covariance.sample_covariance)
    out = {}
    for name, targets in (("shrinkage", shrunk), ("sample", plain)):
        w = targets.weights["environment_risk_parity"].drop(columns=CASH)
        moves = w.diff().iloc[1:]  # change at each rebalance after the first purchase
        rows = targets.explanations[targets.explanations["strategy"] == "environment_risk_parity"]
        out[name] = {
            "mean_turnover": float(rows["turnover"].iloc[1:].mean()) if len(rows) > 1 else None,
            "mean_largest_move": float(moves.abs().max(axis=1).mean()) if len(moves) else None,
            "largest_move": float(moves.abs().max().max()) if len(moves) else None,
            "mean_gross": float(rows["gross"].mean()) if len(rows) else None,
            "mean_intensity": (
                float(rows["shrinkage"].mean()) if "shrinkage" in rows and len(rows) else None
            ),
        }
    return out


def run(prices: pd.DataFrame, macro: dict[str, pd.DataFrame]) -> dict:
    """Back-test holdings (Step 4), then every risk measure, check and report section."""
    tested = backtest.run_all(prices, macro)
    holdings = {s: r.weights for s, r in tested.results.items()}
    navs = {s: r.nav for s, r in tested.results.items()}
    erp = tested.results["environment_risk_parity"].trades
    scheduled = erp[erp["reason"] != "band"]
    schedules = {
        "environment_risk_parity": pd.Series(
            pd.DatetimeIndex(scheduled["signal_date"]), index=pd.DatetimeIndex(scheduled["date"])
        )
    }
    days = holdings[config.STRATEGIES[0]].index
    ends = month_ends(days)
    keep = set(ends) | {days[-1]}
    tables, markets, splits_at = daily_risk_many(prices, holdings, schedules, navs, keep)

    failures = list(tested.failures)
    for name, table in tables.items():
        for column in ("contribution_gap", "environment_gap"):
            worst = float(table[column].max()) if len(table) else 0.0
            if worst > config.RISK_CONTRIB_TOLERANCE:
                failures.append(f"{name}: {column} {worst:.2e} above tolerance")

    weekly = prices.resample(config.FACTOR_WEEK).last().pct_change()
    factors = weekly_factors(prices, macro)
    models = {d: factor_model_at(weekly.drop(columns=CASH), factors, d) for d in sorted(keep)}
    return {
        "tested": tested,
        "tables": tables,
        "markets": markets,
        "splits_at": splits_at,
        "models": models,
        "holdings": holdings,
        "schedules": schedules,
        "month_ends": [d for d in ends if d in markets],
        "stability": shrinkage_stability(prices, tested.targets),
        "prices": prices,
        "failures": failures,
    }


def _latest(result: dict, name: str) -> dict | None:
    table = result["tables"][name]
    if not len(table):
        return None
    day = table.index[-1]
    w = result["holdings"][name].loc[day]
    market = result["markets"][day]
    risky = w.reindex(market.shrunk.index, fill_value=0.0)
    split = active_split(name, day, result["schedules"], result["splits_at"], market.shrunk.index)
    out = {
        "date": str(day.date()),
        **{k: float(v) for k, v in table.iloc[-1].items() if not k.startswith("next_")},
        "by_asset": {
            a: float(x)
            for a, x in construct.risk_contributions(risky, market.shrunk).items()
            if risky[a] != 0
        },
        "by_environment": environment_contributions(risky, market.shrunk, split).to_dict(),
        "holdings": {a: float(x) for a, x in w.items() if x != 0},
    }
    model = result["models"].get(day)
    if model is not None:
        out["factor_exposure"] = factor_exposure(risky, model).to_dict()
        contributions = factor_contributions(risky, model)
        out["by_factor"] = contributions.to_dict()
        out["factor_model_volatility"] = float(contributions.sum())
        out["factor_r_squared"] = model.r_squared.to_dict()
    month_start = day.to_period("M").to_timestamp()
    previous = [d for d in result["month_ends"] if d < month_start]
    if previous:
        before = previous[-1]
        out["change"] = {
            "since": str(before.date()),
            **risk_change(
                result["holdings"][name].loc[before].drop(CASH),
                result["markets"][before].shrunk,
                w.drop(CASH),
                market.shrunk,
            ),
        }
    return out


def summarise(snapshot: str, result: dict) -> dict:
    strategies = {}
    for name in config.STRATEGIES:
        table = result["tables"][name]
        w = result["holdings"][name].iloc[-1]
        tests = {}
        for method in METHODS:
            column = f"var_{method}"
            if column in table:
                tests[method] = var_backtest(table[column], table["next_hypothetical"])
                actual = exceptions(table[column], table["next_actual"])
                tests[method]["actual_exceptions"] = int(actual.sum())
        stress = {}
        for period, (start, end) in config.STRESS_PERIODS.items():
            replay = stress_replay(w, result["prices"], start, end)
            stress[period] = (
                {"total": float(replay.sum()), "by_asset": replay.to_dict()}
                if len(replay)
                else None
            )
        strategies[name] = {
            "latest": _latest(result, name),
            "var_backtest": tests,
            "stress": stress,
            "mean_volatility": float(table["volatility"].mean()) if len(table) else None,
            "mean_volatility_ewma": float(table["volatility_ewma"].mean()) if len(table) else None,
            "max_contribution_gap": float(table["contribution_gap"].max()) if len(table) else None,
            "max_environment_gap": float(table["environment_gap"].max()) if len(table) else None,
        }
    return {
        "snapshot_hash": snapshot,
        "settings": {
            "var_confidence": config.VAR_CONFIDENCE,
            "es_confidences": list(config.ES_CONFIDENCES),
            "ewma_lambda": config.EWMA_LAMBDA,
            "significance": config.VAR_BACKTEST_SIGNIFICANCE,
            "factor_window_weeks": config.FACTOR_WINDOW_WEEKS,
        },
        "strategies": strategies,
        "shrinkage_stability": result["stability"],
        "failures": result["failures"],
    }


# --- report ---------------------------------------------------------------------------------

NAMES = backtest.NAMES


def _pct(value, digits: int = 1) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{value:.{digits}%}"


def _num(value, digits: int = 3) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{value:.{digits}f}"


def render(summary: dict) -> str:
    table = backtest._table
    s = summary["strategies"]
    settings = summary["settings"]
    first = next((r["latest"] for r in s.values() if r["latest"]), None)
    lines = [f"# Risk, snapshot {summary['snapshot_hash']}", ""]
    if first is None:
        lines += ["No strategy held risky assets in this snapshot.", ""]
    else:
        lines += [
            f"Holdings at the {first['date']} close, from the Step 4 back-test. One-day"
            f" {settings['var_confidence']:.0%} VaR and ES, as a share of NAV. Volatility is"
            " annualised. Cash and borrowing are treated as riskless.",
            "",
            "## Latest snapshot",
            "",
        ]
        lines += table(
            [
                "Strategy",
                "Volatility (shrinkage)",
                "Volatility (EWMA)",
                "VaR historical",
                "VaR normal",
                "VaR EWMA",
                "ES 97.5% historical",
                "ES 99% historical",
            ],
            [
                [
                    NAMES[n],
                    _pct(x["volatility"]),
                    _pct(x["volatility_ewma"]),
                    _pct(x["var_historical"], 2),
                    _pct(x["var_normal"], 2),
                    _pct(x["var_ewma"], 2),
                    _pct(x["es975_historical"], 2),
                    _pct(x["es990_historical"], 2),
                ]
                for n, r in s.items()
                if (x := r["latest"])
            ],
        )
        environments = list(config.ENVIRONMENTS)
        lines += ["", "## Risk by environment (shrinkage covariance)", ""]
        lines += table(
            ["Strategy", *environments],
            [
                [NAMES[n], *(_pct(r["latest"]["by_environment"].get(e)) for e in environments)]
                for n, r in s.items()
                if r["latest"]
            ],
        )
        lines += [
            "",
            "Each environment's contribution to annualised volatility. A holding in two"
            " baskets is split by environment risk parity's basket positions for that"
            " strategy, and equally for the others. Contributions sum to volatility.",
            "",
        ]
        factors = list(config.FACTORS)
        rows = [
            [
                NAMES[n],
                *(f"{r['latest']['factor_exposure'][f]:+.2f}" for f in factors),
                *(_pct(r["latest"]["by_factor"][f]) for f in [*factors, "specific"]),
            ]
            for n, r in s.items()
            if r["latest"] and "factor_exposure" in r["latest"]
        ]
        if rows:
            lines += ["## Macro factors", ""]
            lines += table(
                [
                    "Strategy",
                    *(f"{f} exposure" for f in factors),
                    *(f"{f} risk" for f in [*factors, "specific"]),
                ],
                rows,
            )
            lines += [
                "",
                "Exposures are NAV-weighted betas from weekly regressions over the last"
                f" {settings['factor_window_weeks']} weeks. For real rates, breakeven"
                " inflation and credit, an exposure of -5 loses 5% of NAV when the level"
                " rises one percentage point; for the dollar and equities it is per unit"
                " return. SPY's equity beta is 1 by construction. Risk columns are"
                " contributions to the factor model's own volatility. Factor levels are"
                " today's published values (current vintage), used to describe risk, not as"
                " point-in-time signals; a week in which a source published nothing new is"
                " left out rather than counted as no change.",
                "",
            ]

    periods = list(config.STRESS_PERIODS)
    lines += ["## Stress replays (today's holdings, unchanged)", ""]
    lines += table(
        ["Strategy", *(f"{p} ({a} to {b})" for p, (a, b) in config.STRESS_PERIODS.items())],
        [
            [NAMES[n], *(_pct((r["stress"][p] or {}).get("total")) for p in periods)]
            for n, r in s.items()
        ],
    )

    lines += [
        "",
        "## VaR backtest",
        "",
        f"Each day's {settings['var_confidence']:.0%} VaR against the next day's return on the"
        " same holdings, held unchanged; this hypothetical P&L, like the stress replays,"
        " charges borrowing at BIL's return. A method passes if Kupiec's test does not reject a 1%"
        f" exception rate at {settings['significance']:.0%} significance; this criterion was"
        " fixed before the test was run.",
        "",
    ]
    lines += table(
        [
            "Strategy",
            "Method",
            "Days",
            "Exceptions",
            "Rate",
            "Kupiec p",
            "Result",
            "Clustering p",
            "Worst 250 days",
            "Red windows",
            "Exceptions, actual P&L",
        ],
        [
            [
                NAMES[n],
                method,
                str(t["days"]),
                str(t["exceptions"]),
                _pct(t["rate"], 2),
                _num(t["kupiec"]["p_value"]),
                "n/a" if t["passes"] is None else "pass" if t["passes"] else "**fail**",
                _num(t["christoffersen"]["p_value"]),
                f"{t['worst_window']} (to {t['worst_window_end']})",
                _pct(t["share_of_windows"].get("red"), 0),
                str(t["actual_exceptions"]),
            ]
            for n, r in s.items()
            for method, t in r["var_backtest"].items()
        ],
    )
    lines += [
        "",
        "Clustering p is Christoffersen's test that exceptions are independent from one day"
        " to the next. Red windows is the share of 250-day windows with 10 or more"
        " exceptions. Actual P&L includes trades, costs and financing.",
        "",
    ]

    rows = [
        [
            NAMES[n],
            c["since"],
            _pct(c["before"]),
            _pct(c["after"]),
            f"{c['total'] * 100:+.2f}",
            f"{c['exposure'] * 100:+.2f}",
            f"{c['market'] * 100:+.2f}",
        ]
        for n, r in s.items()
        if (c := (r["latest"] or {}).get("change"))
    ]
    if rows:
        lines += ["## Change in volatility since the last month-end", ""]
        lines += table(
            ["Strategy", "Since", "Then", "Now", "Change (points)", "Holdings", "Markets"], rows
        )
        lines += [
            "",
            "Holdings and markets each average both orders of change, so they sum to the total.",
            "",
        ]

    lines += [
        "## Does shrinkage make weights more stable? (P6)",
        "",
        "Environment risk parity rebuilt with the plain sample covariance, all else equal.",
        "",
    ]
    lines += table(
        [
            "Covariance",
            "Mean monthly turnover",
            "Mean largest monthly move",
            "Largest move",
            "Mean gross",
        ],
        [
            [
                name,
                _pct(v["mean_turnover"], 2),
                _pct(v["mean_largest_move"], 2),
                _pct(v["largest_move"], 1),
                "n/a" if v["mean_gross"] is None else f"{v['mean_gross']:.2f}x",
            ]
            for name, v in summary["shrinkage_stability"].items()
        ],
    )
    stability = summary["shrinkage_stability"]
    with_, without = stability["shrinkage"], stability["sample"]
    if with_["mean_turnover"] and without["mean_turnover"]:
        change = with_["mean_turnover"] / without["mean_turnover"] - 1
        lines += [
            "",
            f"Mean monthly turnover is {_pct(with_['mean_turnover'], 2)} with shrinkage and"
            f" {_pct(without['mean_turnover'], 2)} without ({change:+.1%}). Shrinkage moved"
            f" the correlations on average {_pct(with_['mean_intensity'], 1)} of the way to"
            " their common average, so on this data it changes the weights very little;"
            " the result neither supports nor refutes a stability benefit at higher"
            " intensities.",
        ]

    asset_gap = max((r["max_contribution_gap"] or 0.0) for r in s.values())
    env_gap = max((r["max_environment_gap"] or 0.0) for r in s.values())
    lines += [
        "",
        "## Checks (P10)",
        "",
        f"- Asset contributions sum to volatility on every day: largest gap {asset_gap:.1e}."
        " Euler contributions sum to volatility by construction, so this check guards the"
        " code (missing assets, misaligned weights), not the mathematics.",
        f"- Environment contributions sum to volatility on every day: largest gap {env_gap:.1e}."
        " Each holding's contribution is split across environments by shares that sum to 1,"
        " so this too guards the code, not the mathematics.",
        f"- Failures: {len(summary['failures'])}.",
    ]
    lines += [f"  - {f}" for f in summary["failures"]]
    return "\n".join(lines) + "\n"


def main(
    argv: list[str] | None = None, data_dir: Path = data.DATA_DIR, reports_dir: Path = REPORTS_DIR
) -> int:
    """`make risk`: daily risk of every strategy's back-test holdings, with the report."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--snapshot", help="snapshot hash (default: latest that passed)")
    args = parser.parse_args(argv)
    snapshot = args.snapshot or data.latest_passing_snapshot(data_dir)
    result = run(data.load_prices(data_dir, snapshot), data.load_macro(data_dir, snapshot))
    summary = summarise(snapshot, result)
    folder = reports_dir / snapshot
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in result["tables"].items():
        frame.to_csv(folder / f"{name}_daily.csv", float_format="%.10g")
    exposures = {
        (name, str(day.date())): factor_exposure(
            result["holdings"][name].loc[day].drop(CASH), model
        )
        for day, model in result["models"].items()
        if model is not None
        for name in config.STRATEGIES
        if day in result["holdings"][name].index
    }
    if exposures:
        frame = pd.DataFrame(exposures).T.rename_axis(["strategy", "date"]).sort_index()
        frame.to_csv(folder / "factor_exposures.csv", float_format="%.10g")
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    (folder / "summary.md").write_text(render(summary))
    print(f"Risk report: {folder / 'summary.md'} ({len(result['failures'])} failures)")
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
