"""Export the committed reports as the JSON files the web app reads (P10, Step 10).

The export only reads: `reports/` for one snapshot, the stored evaluation runs and PRINCIPLES.md.
No engine is run. The only arithmetic is for display (weekly drawdowns from the published NAV,
shares from published contributions, a waterfall's running total), and each derived series is
checked against a published figure; the export stops if one differs. Every chart title states
its takeaway and is written here from the data, with the formatted numbers it uses kept beside
it in `facts`, so a test can check that a title never says anything its data does not.
No price column leaves the repository (P10): `check_no_prices` scans every key before writing.

Run: `make export` (writes web/public/data/*.json).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from pathlib import Path

import pandas as pd

from plab import config

ROOT = Path(__file__).resolve().parents[1]
PAGES = (
    "overview", "construction", "risk", "regimes", "attribution",
    "quality", "evaluation", "principles", "ask", "brief", "report", "engineering", "home",
    "dashboard", "summary",
)
ERP, BENCH = "environment_risk_parity", "sixty_forty"
NAMES = {  # display names, not parameters
    "environment_risk_parity": "All Weather (environment risk parity)",
    "asset_risk_parity": "Asset risk parity",
    "mean_variance": "Mean-variance",
    "sixty_forty": "60/40",
}
SCENARIOS = {  # display names for config.STRESS_PERIODS keys
    "gfc_2008": "the 2008 financial crisis",
    "taper_2013": "the 2013 taper tantrum",
    "covid_2020": "the 2020 Covid crash",
    "inflation_2022": "the 2022 inflation shock",
}
def compare(ours: float, theirs: float) -> str:
    """How our return compares with theirs, in words: losses compare as losses."""
    if ours < 0 and theirs < 0:
        return "lost less" if ours > theirs else "lost more"
    return "did better" if ours > theirs else "did worse"


def event_label(key: str) -> str:
    """'gfc_2008' -> 'GFC 2008', 'covid_2020' -> 'Covid 2020': a short chart marker."""
    name, year = key.rsplit("_", 1)
    return f"{name.upper() if len(name) <= 3 else name.capitalize()} {year}"


ENVIRONMENTS = ("rising_growth", "falling_growth", "rising_inflation", "falling_inflation")
MINUS = "\u2212"


# --- formatting (the same rules as the pages' own formatter) ------------------------------

def pct(x: float, digits: int = 1) -> str:
    """0.0446 -> '4.5%', with a true minus sign."""
    text = f"{abs(x) * 100:.{digits}f}%"
    return (MINUS if x < 0 and text.strip("0.%") else "") + text


def points(x: float, digits: int = 2) -> str:
    """A difference of returns in percentage points: -0.0411 -> '4.11' (sign said in words)."""
    return f"{abs(x) * 100:.{digits}f}"


def signed_points(x: float, digits: int = 2) -> str:
    text = points(x, digits)
    return ("+" if x > 0 else MINUS if x < 0 else "") + text


def chart(title: str, **facts: str | int) -> dict:
    """A title with the formatted values it states."""
    return {"title": title, "facts": {k: str(v) for k, v in facts.items()}}


# --- guards ------------------------------------------------------------------------------

def check_close(derived: float, published: float, what: str, tol: float = 5e-5) -> None:
    """Stop the export when a display series disagrees with the report it came from."""
    if abs(derived - published) > tol:
        raise ValueError(f"{what}: derived {derived:.6f} but the report says {published:.6f}")


def check_no_prices(node, path: str = "") -> None:
    """Refuse any key that names a vendor price field, anywhere in the tree (P10)."""
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).lower() in config.APP_FORBIDDEN_COLUMNS:
                raise ValueError(f"price field {key!r} at {path or '/'}: not exported (P10)")
            check_no_prices(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            check_no_prices(value, f"{path}[{i}]")


# --- inputs ------------------------------------------------------------------------------

class Reports:
    def __init__(self, root: Path, snapshot: str):
        self.root, self.snapshot = root, snapshot
        self.dir = root / "reports"

    def json(self, *parts: str) -> dict:
        return json.loads(self.dir.joinpath(*parts).read_text())

    def csv(self, *parts: str, **kwargs) -> pd.DataFrame:
        return pd.read_csv(self.dir.joinpath(*parts), **kwargs)

    def summary(self, engine: str) -> dict:
        return self.json(engine, self.snapshot, "summary.json")


def find_snapshot(root: Path) -> str:
    found = sorted(p.name for p in (root / "reports" / "backtest").iterdir() if p.is_dir())
    if len(found) != 1:
        raise SystemExit(f"pass --snapshot: found {found or 'no snapshot'}")
    return found[0]


def latest_run(results: Path) -> Path:
    """The newest complete evaluation run (not partial, not the unread pre-review run)."""
    runs = [p for p in results.iterdir() if p.is_dir() and (p / "summary.json").exists()
            and not p.name.endswith(("-partial", "-prereview"))]
    if not runs:
        raise SystemExit("no evaluation run: run make eval")
    return max(runs, key=lambda p: p.name)


# --- pages -------------------------------------------------------------------------------

def _weekly(series: pd.Series, how: str) -> pd.Series:
    grouped = series.resample(config.APP_DRAWDOWN_SAMPLE)
    return (grouped.min() if how == "min" else grouped.last()).dropna()


def overview(r: Reports) -> dict:
    bt = r.summary("backtest")["strategies"]
    perf = {}
    for s, v in bt.items():
        p = v["performance"]
        perf[s] = {
            "cagr": p["cagr"], "volatility": p["volatility"], "sharpe": p["sharpe"],
            "sortino": p["sortino"], "max_drawdown": p["max_drawdown"]["depth"],
            "drawdown_peak": p["max_drawdown"]["peak"],
            "drawdown_trough": p["max_drawdown"]["trough"],
            "drawdown_recovery": p["max_drawdown"]["recovery"],
            "total_return": p["total_return"], "calmar": p["calmar"], "hit_rate": p["hit_rate"],
        }
    nav = r.csv("backtest", r.snapshot, "nav.csv", index_col="date", parse_dates=True)
    drawdown = nav / nav.cummax() - 1
    weekly_dd = {s: _weekly(drawdown[s], "min") for s in nav.columns}
    weekly_nav = {s: _weekly(nav[s], "last") for s in nav.columns}
    for s in nav.columns:
        check_close(float(weekly_dd[s].min()), perf[s]["max_drawdown"], f"{s} drawdown")
        check_close(float(nav[s].iloc[-1] - 1), perf[s]["total_return"], f"{s} total return")
    index = weekly_dd[ERP].index
    dates = [d.strftime("%Y-%m-%d") for d in index]
    years = {s: v["calendar_years"] for s, v in bt.items()}
    diff = {y: years[ERP][y] - years[BENCH][y] for y in years[ERP]}
    beat = sum(1 for d in diff.values() if d > 0)
    worst_year = min(diff, key=diff.get)
    e, b = perf[ERP], perf[BENCH]
    same = pct(e["max_drawdown"]) == pct(b["max_drawdown"])
    fall = (f"for the same {pct(e['max_drawdown'])} worst fall" if same else
            f"with a worst fall of {pct(e['max_drawdown'])} against {pct(b['max_drawdown'])}")
    stress = {s: v["stress"] for s, v in bt.items()}
    s22, b22 = stress[ERP]["inflation_2022"]["return"], stress[BENCH]["inflation_2022"]["return"]
    end_erp, end_bench = f"${nav[ERP].iloc[-1]:.2f}", f"${nav[BENCH].iloc[-1]:.2f}"
    start, end = bt[ERP]["performance"]["start"], bt[ERP]["performance"]["end"]
    return {
        "hero": chart(
            f"All Weather earned {pct(e['cagr'])} a year to 60/40's {pct(b['cagr'])}, {fall}",
            cagr=pct(e["cagr"]), benchmark_cagr=pct(b["cagr"]),
            drawdown=pct(e["max_drawdown"]), benchmark_drawdown=pct(b["max_drawdown"]),
        ),
        "lede": chart(
            f"From {start} to {end}. It {compare(years[ERP]['2008'], years[BENCH]['2008'])} "
            f"in calendar 2008 ({pct(years[ERP]['2008'])} against {pct(years[BENCH]['2008'])}) and "
            f"{compare(years[ERP]['2022'], years[BENCH]['2022'])} in calendar 2022 "
            f"({pct(years[ERP]['2022'])} against {pct(years[BENCH]['2022'])}); over the whole "
            f"period it {'led' if e['cagr'] > b['cagr'] else 'trailed'} 60/40",
            start=start, end=end, y2008=pct(years[ERP]["2008"]), b2008=pct(years[BENCH]["2008"]),
            y2022=pct(years[ERP]["2022"]), b2022=pct(years[BENCH]["2022"]),
            years="2008 2022",
        ),
        "events": [{"label": event_label(k), "date": str(a)}
                   for k, (a, _) in config.STRESS_PERIODS.items()],
        "performance": perf,
        "drawdown": {
            **chart(
                f"Its worst fall, {pct(e['max_drawdown'])} from {e['drawdown_peak']} to "
                f"{e['drawdown_trough']}, was recovered by {e['drawdown_recovery']}",
                drawdown=pct(e["max_drawdown"]), peak=e["drawdown_peak"],
                trough=e["drawdown_trough"], recovery=e["drawdown_recovery"],
            ),
            "dates": dates,
            "series": {s: [round(float(x), 5) for x in weekly_dd[s].reindex(index)]
                       for s in nav.columns},
        },
        "growth": {
            **chart(f"$1 in All Weather became {end_erp}; in 60/40, {end_bench}",
                    erp=end_erp, bench=end_bench, one="$1"),
            "dates": dates,
            "series": {s: [round(float(x), 4) for x in weekly_nav[s].reindex(index)]
                       for s in nav.columns},
        },
        "calendar_years": years,
        "year_differences": diff,
        "years_chart": chart(
            f"It beat 60/40 in {beat} of {len(diff)} calendar years; its biggest shortfall "
            f"was in {worst_year}",
            beat=beat, years=len(diff), worst=worst_year,
        ),
        "stress": stress,
        "stress_chart": chart(
            f"In the 2022 inflation shock it returned {pct(s22)}, against {pct(b22)} for 60/40",
            erp=pct(s22), bench=pct(b22), year="2022",
        ),
        "stress_periods": {k: list(v) for k, v in config.STRESS_PERIODS.items()},
    }


def construction(r: Reports) -> dict:
    summary = r.summary("construction")
    weights = {}
    for s in config.STRATEGIES:
        table = r.csv("backtest", r.snapshot, f"{s}_month_end_weights.csv", index_col="date")
        weights[s] = {"dates": list(table.index), "assets": list(table.columns),
                      "rows": [[round(float(x), 5) for x in row] for row in table.to_numpy()]}
    explanations = r.csv("construction", r.snapshot, "explanations.csv")
    latest = explanations.sort_values("date").groupby("strategy").tail(1).set_index("strategy")
    erp = summary["strategies"][ERP]
    months = summary["rebalance_dates"]
    keep = ["date", "expected_vol", "gross", "cash", "cap_binding", "environment_risk",
            "top_risk", "largest_changes", "turnover", "note"]
    return {
        "headline": chart(
            f"To reach a {pct(config.VOL_TARGET, 0)} volatility target, All Weather held "
            f"{erp['mean_gross']:.2f}x its capital on average; the "
            f"{config.MAX_GROSS_LEVERAGE:.0f}x cap bound in {erp['months_cap_binding']} of "
            f"{months} months",
            target=pct(config.VOL_TARGET, 0), gross=f"{erp['mean_gross']:.2f}x",
            cap=f"{config.MAX_GROSS_LEVERAGE:.0f}x", binding=erp["months_cap_binding"],
            months=months,
        ),
        "strategies": summary["strategies"],
        "weights": weights,
        "latest": {s: {k: (None if pd.isna(row[k]) else row[k]) for k in keep}
                   for s, row in latest.iterrows()},
        "environments": {k: list(v) for k, v in config.ENVIRONMENT_MAP.items()},
        "vol_target": config.VOL_TARGET,
        "gross_cap": config.MAX_GROSS_LEVERAGE,
        "first_held": summary["first_held"],
    }


def risk(r: Reports) -> dict:
    rs = r.summary("risk")["strategies"]
    latest = {}
    for s, v in rs.items():
        lat = v["latest"]
        risky = {t: w for t, w in lat["holdings"].items() if t != "BIL"}
        gross = sum(risky.values())
        check_close(gross, lat["gross"], f"{s} gross", 1e-9)
        latest[s] = {
            "date": lat["date"], "volatility": lat["volatility"],
            "volatility_ewma": lat["volatility_ewma"], "gross": lat["gross"],
            "cash": lat["holdings"].get("BIL", 0.0),
            "var": {m: lat[f"var_{m}"] for m in ("historical", "normal", "ewma")},
            "es975": lat["es975_historical"], "es990": lat["es990_historical"],
            "capital_share": {t: w / gross for t, w in risky.items()},
            "risk_share": {t: c / lat["volatility"] for t, c in lat["by_asset"].items()},
            "by_environment": lat["by_environment"], "by_factor": lat["by_factor"],
            "factor_exposure": lat["factor_exposure"],
        }
    e = latest[ERP]
    top = sorted(e["risk_share"], key=lambda t: -e["risk_share"][t])[:3]
    cap = sum(e["capital_share"][t] for t in top)
    rsk = sum(e["risk_share"][t] for t in top)
    var_bt = {s: {m: {"rate": x["rate"], "exceptions": x["exceptions"], "days": x["days"],
                      "passes": x["passes"], "kupiec_p": x["kupiec"]["p_value"]}
                  for m, x in v["var_backtest"].items()} for s, v in rs.items()}
    hist_pass = sum(var_bt[s]["historical"]["passes"] for s in var_bt)
    other_pass = sum(var_bt[s][m]["passes"] for s in var_bt for m in ("normal", "ewma"))
    stress = {s: {k: x["total"] for k, x in v["stress"].items()} for s, v in rs.items()}
    worst = min(stress[ERP], key=stress[ERP].get)
    env = e["by_environment"]
    return {
        "headline": chart(
            f"{top[0]}, {top[1]} and {top[2]} hold {pct(cap, 0)} of All Weather's capital "
            f"and carry {pct(rsk, 0)} of its risk",
            cap=pct(cap, 0), risk=pct(rsk, 0),
        ),
        "environment_chart": chart(
            f"Each environment adds between {pct(min(env.values()))} and "
            f"{pct(max(env.values()))} to its {pct(e['volatility'])} volatility",
            least=pct(min(env.values())), most=pct(max(env.values())), vol=pct(e["volatility"]),
        ),
        "var_chart": chart(
            f"Historical VaR passed its backtest for {hist_pass} of {len(var_bt)} strategies; "
            f"the normal and EWMA methods passed {other_pass} of {2 * len(var_bt)}",
            passed=hist_pass, strategies=len(var_bt), other=other_pass,
            other_total=2 * len(var_bt),
        ),
        "stress_chart": chart(
            f"Today's holdings would lose {pct(-stress[ERP][worst])} in a replay of "
            f"{SCENARIOS[worst]}, their worst scenario",
            loss=pct(-stress[ERP][worst]), scenario=SCENARIOS[worst],
        ),
        "latest": latest,
        "var_backtest": var_bt,
        "stress": stress,
        "settings": r.summary("risk")["settings"],
    }


def regimes(r: Reports) -> dict:
    rg = r.json("regimes", f"{r.snapshot}.json")
    bt = r.summary("backtest")["regimes"]
    quad = r.csv("regimes", f"{r.snapshot}_quadrants.csv")
    labels = r.csv("regimes", f"{r.snapshot}_labels.csv")
    labelled = {k: v for k, v in bt.items() if k.startswith("growth")}
    worst = min(labelled, key=lambda k: labelled[k][ERP])
    g, f = re.match(r"growth (\w+), inflation (\w+)", worst).groups()
    holds = sum(1 for a in rg["axis_check"] if a["holds"])
    return {
        "headline": chart(
            f"All Weather's worst environment is {g} growth with {f} inflation: "
            f"{pct(labelled[worst][ERP])} a year, against {pct(labelled[worst][BENCH])} "
            "for 60/40",
            erp=pct(labelled[worst][ERP]), bench=pct(labelled[worst][BENCH]),
        ),
        "axis_chart": chart(
            f"The environment map holds for {holds} of {len(rg['axis_check'])} asset tests",
            holds=holds, tests=len(rg["axis_check"]),
        ),
        "by_regime": bt,
        "asset_returns": quad.to_dict(orient="records"),
        "axis_check": rg["axis_check"],
        "sensitivity": rg["sensitivity"],
        "months_by_regime": rg["months_by_regime"],
        "timeline": [{"month": row.month_end,
                      "regime": row.regime if isinstance(row.regime, str) else None}
                     for row in labels.itertuples()],
        # The strategy has no return in its first month, so it counts one month fewer.
        "months_labelled": len(labels),
        "months_with_returns": sum(v["months"] for v in bt.values()),
    }


def attribution(r: Reports) -> dict:
    at = r.summary("attribution")["strategies"]
    full = {}
    for s, v in at.items():
        fp = v["full_period"]
        env = fp["by_environment"]
        full[s] = {
            "return": fp["return"], "benchmark": fp["benchmark"], "active": fp["active"],
            "segments": {k: sum(x.values()) for k, x in env["segments"].items()},
            "effects": env["segments"],
            "financing": env["financing"], "trading_costs": env["trading_costs"],
        }
    years = {}
    for y, v in at[ERP]["years"].items():
        env = v["by_environment"]
        segments = {k: sum(x.values()) for k, x in env["segments"].items()}
        risky = {k: segments[k] for k in ENVIRONMENTS}
        best, worst = max(risky, key=risky.get), min(risky, key=risky.get)
        verb = "beat" if v["active"] > 0 else "trailed"
        years[y] = {
            **chart(
                f"In {y} it {verb} 60/40 by {points(v['active'])} points; among the "
                f"environments, {best.replace('_', ' ')} gave most "
                f"({signed_points(risky[best])}) and {worst.replace('_', ' ')} least "
                f"({signed_points(risky[worst])})",
                year=y, active=points(v["active"]), best=signed_points(risky[best]),
                worst=signed_points(risky[worst]),
            ),
            "start": v["start"], "end": v["end"],
            "return": v["return"], "benchmark": v["benchmark"], "active": v["active"],
            "segments": segments, "financing_costs": env["financing"] + env["trading_costs"],
        }
    for y, row in years.items():
        row["bars"] = [{"key": k, "value": row["segments"][k]} for k in (*ENVIRONMENTS, "cash")]
        row["bars"].append({"key": "financing_costs", "value": row["financing_costs"]})
        check_close(sum(b["value"] for b in row["bars"]), row["active"], f"{y} attribution")
    y22 = years["2022"]
    bars = y22["bars"]
    erp = full[ERP]
    infl = signed_points(y22["segments"]["rising_inflation"])
    return {
        "headline": chart(
            f"Over the full period All Weather returned {pct(erp['return'])} against "
            f"{pct(erp['benchmark'])} for 60/40, trailing by {points(erp['active'])} points",
            ret=pct(erp["return"]), bench=pct(erp["benchmark"]), active=points(erp["active"]),
        ),
        "year_2022": {
            **chart(
                f"In 2022 it trailed 60/40 by {points(y22['active'])} points, even though "
                f"its rising-inflation assets added {infl}",
                active=points(y22["active"]), inflation=infl, year="2022",
            ),
            "active": y22["active"], "bars": bars,
        },
        "full_period": full,
        "years": years,
    }


def quality(r: Reports) -> dict:
    q = r.summary("quality")
    score = q["demo"]["score"]
    with open(r.dir / "quality" / r.snapshot / "break_register.csv") as fh:
        breaks = list(csv.DictReader(fh))
    clean = sum(v["positions"] for v in q["clean"]["full_period"].values())
    keys = ("break_id", "ticker", "first", "last", "days", "check", "kind", "cause",
            "evidence", "materiality_bp", "material", "action")
    return {
        "headline": chart(
            f"{score['classified']} of {score['planted']} planted breaks were found and "
            f"correctly classified, with {score['false_alarms']} false alarms",
            classified=score["classified"], planted=score["planted"],
            false_alarms=score["false_alarms"],
        ),
        "clean_chart": chart(f"The clean file raised no break across {clean:,} position-days",
                             positions=f"{clean:,}"),
        "synthetic": q["synthetic"],
        "score": score,
        "scenarios": q["scenarios"],
        "window": {k: v for k, v in q["window"].items() if k != "tickers"},
        "breaks": [{k: b[k] for k in keys} for b in breaks],
        "clean": q["clean"],
        "status": q["status"],
    }


def _faithfulness(run: Path) -> dict | None:
    path = run / "faithfulness.csv"
    if not path.exists():
        return None
    with open(path) as fh:
        rows = [row for row in csv.DictReader(fh) if row.get("rating", "").strip()]
    if not rows:
        return None
    raters = sorted({row.get("rater", "") for row in rows})
    ratings = [int(row["rating"]) for row in rows]
    return {
        "run": run.name, "mean": sum(ratings) / len(ratings), "ratings": ratings,
        "label": "model-rated" if all(x.startswith("model") for x in raters) else "human-rated",
        "rater": "; ".join(r.removeprefix("model: ") for r in raters),
        "items": [{"id": row["id"], "repeat": row["repeat"], "rating": int(row["rating"]),
                   "note": row.get("note", "")} for row in rows],
    }


def _regression_note(found: list[str], baseline: str | None, shared: dict | None = None) -> str:
    """The run's own regression check (evals/scoring.regression), in words. When the golden
    set changed there is no like-for-like baseline; the run's comparison on the questions it
    shares with the last run (evals/scoring.shared) is reported instead (P12, Step 12)."""
    if not baseline and shared:
        return (f"The golden set changed, so the regression gate did not run. On the "
                f"{shared['questions']} questions shared with run {shared['run']}, "
                f"{shared['passed']} of {shared['answers']} answers passed, against "
                f"{shared['previous_passed']} of {shared['previous_answers']} then.")
    if not baseline:
        return "No earlier run to compare with."
    if not found:
        return f"No regression against run {baseline}."
    parts = []
    for item in found:
        m = re.match(r"(\w+) (fell|rose) from ([\d.]+) to ([\d.]+)$", item)
        parts.append(f"{m[1].replace('_', ' ')} {m[2]} from {pct(float(m[3]))} to "
                     f"{pct(float(m[4]))}" if m else item)
    return f"The latest run tripped the regression check against run {baseline}: " + \
        "; ".join(parts) + "."


def _faithfulness_note(faith: dict | None, latest: str) -> str:
    if not faith:
        return "Faithfulness has not been rated."
    note = (f"Faithfulness is {faith['label']}: {faith['rater']} rated {len(faith['ratings'])} "
            f"sampled answers from run {faith['run']} against their tool results.")
    if faith["label"] == "model-rated":
        note += " It is not a human rating."
    if faith["run"] != latest:
        note += f" It was not repeated for run {latest}."
    return note


def _runs(results: Path) -> list[Path]:
    return [p for p in sorted(results.iterdir()) if p.is_dir()
            and (p / "summary.json").exists()
            and not p.name.endswith(("-partial", "-prereview"))]


def evaluation(root: Path) -> dict:
    results = root / "evals" / "results"
    run = latest_run(results)
    summary = json.loads((run / "summary.json").read_text())
    m = summary["metrics"]
    history = []
    for p in _runs(results):
        s = json.loads((p / "summary.json").read_text())
        history.append({"id": p.name, "commit": s["meta"].get("commit"),
                        **{k: s["metrics"].get(k) for k in (
                            "pass_rate", "unsupported_first", "unsupported_final",
                            "verdict_accuracy", "refusal_accuracy", "total_cost", "answers")}})
    scores = json.loads((run / "scores.json").read_text())
    failures = [{k: x[k] for k in ("id", "repeat", "category", "kind", "status", "verdict",
                                    "verdict_ok", "reasons") if k in x}
                for x in scores if not x.get("passed")]
    faith = next((f for f in (_faithfulness(p) for p in reversed(_runs(results))) if f), None)
    regression = summary.get("regression", [])
    baseline = summary.get("baseline")
    passed = round(m["pass_rate"] * m["answers"])
    return {
        "headline": chart(
            f"{passed} of {m['answers']} answers passed; unsupported numbers fell from "
            f"{pct(m['unsupported_first'])} in first drafts to {pct(m['unsupported_final'])} "
            "in final answers",
            passed=passed, answers=m["answers"], first=pct(m["unsupported_first"]),
            final=pct(m["unsupported_final"]),
        ),
        "history_chart": chart(
            f"Pass rate across {len(history)} runs went from {pct(history[0]['pass_rate'])} "
            f"to {pct(history[-1]['pass_rate'])}",
            runs=len(history), first=pct(history[0]["pass_rate"]),
            last=pct(history[-1]["pass_rate"]),
        ),
        "run": {"id": run.name, **summary["meta"]},
        "metrics": m,
        "by_repeat": summary.get("by_repeat", []),
        "history": history,
        "failures": failures,
        "regression": regression,
        "regression_note": _regression_note(regression, baseline, summary.get("shared")),
        "faithfulness_note": _faithfulness_note(faith, run.name),
        "faithfulness": faith,
    }


def _section(body: str, label: str) -> str:
    match = re.search(rf"\*\*{label}\.\*\*\s*(.+?)(?:\n\n|\s·\s|$)", body, re.S)
    return match.group(1).strip() if match else ""


def principles(root: Path) -> dict:
    text = (root / "PRINCIPLES.md").read_text()
    parts = re.split(r"^## (P\d+)\. (.+)$", text, flags=re.M)
    rules = []
    for i in range(1, len(parts) - 2, 3):
        pid, title, body = parts[i], parts[i + 1].strip(), parts[i + 2]
        status = re.search(r"\*\*Status\.\*\*\s*([^\n·]+)", body)
        rules.append({"id": pid, "title": title, "rule": _section(body, "Rule"),
                      "because": _section(body, "Because"),
                      "status": status.group(1).strip() if status else ""})
    changes = [{"version": v, "date": d, "change": c.strip()} for v, d, c in
               re.findall(r"^\| (0\.\d+) \| (\d{4}-\d{2}-\d{2}) \| (.+) \|$", text, flags=re.M)]
    return {
        "headline": chart(f"{len(rules)} rules, each with its code, evidence and status, "
                          f"and {len(changes)} logged changes",
                          rules=len(rules), changes=len(changes)),
        "principles": rules,
        "changes": changes,
    }


def ask(root: Path) -> dict:
    """Stored answers from the latest run: every golden-set question, in order, with every
    repeat, failures included, and the run's overall pass count, so the page cannot
    cherry-pick. Labelled stored on the page, never presented as live."""
    run = latest_run(root / "evals" / "results")
    scores = json.loads((run / "scores.json").read_text())
    found: dict[tuple, dict] = {}
    with open(run / "answers.jsonl") as fh:
        for line in fh:
            a = json.loads(line)
            found[(a["id"], a.get("repeat"))] = a
    questions: dict[str, dict] = {}
    for s in scores:
        a = found.get((s["id"], s["repeat"]))
        if a is None:
            raise SystemExit(f"run {run.name} has a score but no answer for {s['id']} "
                             f"repeat {s['repeat']}")
        q = questions.setdefault(s["id"], {"id": s["id"], "category": s["category"],
                                           "question": a["question"], "answers": []})
        q["answers"].append({
            "repeat": s["repeat"], "kind": s["kind"], "passed": s["passed"],
            "question": a["question"], "text": a["text"], "verdict": a.get("verdict"),
            "status": a["status"],
            "issues": [i["reason"] + ": " + i["number"] for i in a.get("issues") or []],
            "matched": a.get("matched", []), "numbers_traced": len(a.get("matched", [])),
            "calls": [{"id": c["id"], "tool": c["tool"], "inputs": c["inputs"],
                       "error": c.get("error"),
                       "result": (c.get("result") or {}).get("data")} for c in a["calls"]],
            "run": run.name,
        })
    for q in questions.values():
        q["answers"].sort(key=lambda x: x["repeat"])
    return {"questions": list(questions.values()), "question_count": len(questions),
            "run": run.name, "total": len(scores), "passed": sum(s["passed"] for s in scores),
            "repeats": len({s["repeat"] for s in scores}),
            "max_chars": config.ASK_MAX_CHARS,
            "rate_limit": config.ASK_RATE_LIMIT,
            "rate_window_seconds": config.ASK_RATE_WINDOW_SECONDS}


def report(ask_page: dict) -> dict:
    """What the PDF report needs beyond the other pages: its example answer (config
    REPORT_EXAMPLE_ID, first repeat) and how many of that question's repeats passed."""
    q = next((q for q in ask_page["questions"] if q["id"] == config.REPORT_EXAMPLE_ID), None)
    if q is None:
        raise SystemExit(f"REPORT_EXAMPLE_ID {config.REPORT_EXAMPLE_ID} is not in the latest run")
    a = q["answers"][0]
    return {"example": {"id": q["id"], "question": q["question"], "text": a["text"],
                        "repeat": a["repeat"], "matched": a["matched"],
                        "tools": [c["tool"] for c in a["calls"]], "run": a["run"],
                        "passed_repeats": sum(x["passed"] for x in q["answers"]),
                        "repeats": len(q["answers"])}}


def engineering(root: Path) -> dict:
    """What the engineering note (Step 12) needs beyond the other pages: the retrieval
    evaluation as stored, the tool registry, the golden set's size, and the dated build counts
    (docs/build-journal/harness-stats.json, counted from the build's session transcript). The
    title says plainly when fused ranking did not beat both single rankings on recall (P12)."""
    import yaml

    from plab.tools import TOOLS

    stored = root / config.RAG_INDEX_DIR / "retrieval-eval.json"
    if not stored.exists():
        raise SystemExit(f"no retrieval evaluation in {stored.parent}; run make rag-eval")
    rev = json.loads(stored.read_text())
    m = rev["methods"]
    beats = all(m["fused"]["recall"] > m[o]["recall"] for o in ("keyword", "meaning"))
    k = rev["k"]
    if beats:
        title = (f"Fused ranking found the right passage in the top {k} for "
                 f"{pct(m['fused']['recall'])} of questions, ahead of either ranking alone")
    else:
        best = max(("keyword", "meaning"), key=lambda o: m[o]["recall"])
        title = (f"Fused ranking found the right passage in the top {k} for "
                 f"{pct(m['fused']['recall'])} of questions and did not beat {best} ranking "
                 f"alone ({pct(m[best]['recall'])})")
        if m["fused"]["mrr"] > m[best]["mrr"]:
            title += (f", though it placed the right passage higher on average (mean "
                      f"reciprocal rank {m['fused']['mrr']:.2f} against {m[best]['mrr']:.2f})")
    golden = yaml.safe_load((root / "evals" / "golden_set.yaml").read_text())["questions"]
    build = json.loads((root / "docs" / "build-journal" / "harness-stats.json").read_text())
    return {
        "retrieval": {"methods": m, "k": k, "count": rev["count"],
                      "passages": rev["index"]["passages"], "model": rev["index"]["model"],
                      "fusion_beats_both_on_recall": beats, "title": title},
        "tools": [t.name for t in TOOLS],
        "golden": {"questions": len(golden), "categories": len({q["category"] for q in golden}),
                   "repeats": config.EVAL_REPEATS},
        "tokens": {**_tokens(latest_run(root / "evals" / "results")),
                   **_search_cost(_runs(root / "evals" / "results"))},
        "settings": {"model": config.LLM_MODEL, "reasoning": config.LLM_REASONING_EFFORT,
                     "max_tool_rounds": config.ANALYST_MAX_TOOL_ROUNDS,
                     "retries": config.ANALYST_RETRIES, "max_tokens": config.LLM_MAX_TOKENS,
                     "spike_factor": config.USAGE_SPIKE_FACTOR,
                     "max_drop": config.EVAL_MAX_DROP["pass_rate"],
                     "max_unsupported_rise": config.EVAL_MAX_UNSUPPORTED_RISE,
                     "rrf_k": config.RAG_RRF_K, "chunk_words": config.RAG_CHUNK_WORDS,
                     "context_min_shared": config.RAG_CONTEXT_MIN_SHARED,
                     "brief_max_cost": config.BRIEF_MAX_COST_USD,
                     "etfs": len(config.UNIVERSE), "cash": config.CASH_ASSET,
                     "macro_series": len(config.VINTAGE_SERIES) + len(config.LATEST_SERIES),
                     "vintage_series": len(config.VINTAGE_SERIES),
                     "strategies": len(config.STRATEGIES),
                     "llm_host": config.LLM_BASE_URL.split("//")[-1].rstrip("/"),
                     "llm_timeout": config.LLM_TIMEOUT_SECONDS,
                     "http_timeout": config.HTTP_TIMEOUT_SECONDS,
                     "brief_cron": config.BRIEF_CRON, "embed_model": config.RAG_EMBED_MODEL,
                     "ask_rate_limit": config.ASK_RATE_LIMIT,
                     "ask_max_chars": config.ASK_MAX_CHARS},
        "desk": {"nav": config.LIVE_NAV, "methods": len(config.LIVE_METHODS),
                 "file_minutes": config.NEWS_FILE_MINUTES, "similar": config.NEWS_CLOSE,
                 "same": config.NEWS_SAME, "per_file": config.NEWS_PER_FILE,
                 "workers": config.READ_WORKERS,
                 "half_life_hours": config.LIVE_NEWS_HALF_LIFE_HOURS,
                 "tool_rounds": config.LIVE_ASK_TOOL_ROUNDS, "seconds": config.LIVE_ASK_SECONDS,
                 "quote_words": config.LIVE_ASK_QUOTE_WORDS},
        "build": build,
    }


def _tokens(run: Path) -> dict:
    """Every prompt and output token of a run's stored answers, and what they cost at the dated
    list prices in config, with and without the provider's prompt cache. The uncached figure
    prices cache hits as misses: the saving from keeping the system prompt and tool schemas a
    fixed prefix. It is arithmetic on recorded tokens, not a second run."""
    hit = miss = out = 0
    with open(run / "answers.jsonl") as fh:
        for line in fh:
            u = json.loads(line).get("usage") or {}
            hit += u.get("prompt_cache_hit_tokens", 0)
            miss += u.get("prompt_cache_miss_tokens", 0)
            out += u.get("completion_tokens", 0)
    p = config.LLM_PRICES
    return {"run": run.name, "cache_hit": hit, "cache_miss": miss, "output": out,
            "hit_share": hit / (hit + miss) if hit + miss else 0.0,
            "cost": (hit * p["input_cache_hit"] + miss * p["input_cache_miss"]
                     + out * p["output"]) / 1e6,
            "cost_uncached": ((hit + miss) * p["input_cache_miss"] + out * p["output"]) / 1e6,
            "prices": dict(p), "price_date": config.LLM_PRICE_DATE.isoformat()}


def _answer_tokens(a: dict) -> int:
    u = a.get("usage") or {}
    return sum(u.get(k, 0) for k in ("prompt_cache_hit_tokens", "prompt_cache_miss_tokens",
                                     "completion_tokens"))


def _search_cost(runs: list[Path]) -> dict:
    """What adding document search did to everything else (Step 12): how many answers to
    questions outside the documents category still searched the documents, and median tokens
    per answer on the questions the latest run shares with the one before. Read from the
    stored answers and the run's own copy of the golden set; nothing is re-run."""
    if len(runs) < 2:
        return {}
    now, before = runs[-1], runs[-2]

    def answers(run: Path) -> list[dict]:
        with open(run / "answers.jsonl") as fh:
            return [json.loads(line) for line in fh]

    import yaml

    a_now, a_before = answers(now), answers(before)
    category = {q["id"]: q["category"]
                for q in yaml.safe_load((now / "golden_set.yaml").read_text())["questions"]}
    other = [a for a in a_now if category.get(a["id"]) != "documents"]
    searched = [a for a in other if any(c["tool"] == "search_docs" for c in a["calls"])]
    shared = {a["id"] for a in a_before} & {a["id"] for a in a_now}
    return {"previous_run": before.name, "searched_other": len(searched),
            "other_answers": len(other),
            "median_shared": statistics.median(
                _answer_tokens(a) for a in a_now if a["id"] in shared),
            "median_shared_before": statistics.median(
                _answer_tokens(a) for a in a_before if a["id"] in shared)}


def briefs(folder: Path) -> dict:
    """The morning-brief archive (Step 11), newest first. The newest config.BRIEF_ARCHIVE_FULL
    keep their tool calls, for the citation chips; older ones keep the text and headline. A
    brief found wrong after publication keeps its text and carries a dated correction. The
    run log is summarised as written, so the page can say how many scheduled runs there were
    and what each produced (the evidence for "runs unattended")."""
    folder = Path(folder)
    found = sorted(folder.glob("*.json"), reverse=True) if folder.exists() else []
    out = []
    for i, path in enumerate(found):
        b = json.loads(path.read_text())
        first = next((line for line in b.get("text", "").splitlines() if line.strip()), "")
        item = {"date": b["date"], "snapshot": b.get("snapshot", ""), "status": b["status"],
                "headline": first.strip("* "), "text": b.get("text", ""),
                "numbers_traced": b.get("numbers_traced", len(b.get("matched", []))),
                "reason": b.get("reason", ""), "data": b.get("data", {}),
                "correction": b.get("correction")}
        if i < config.BRIEF_ARCHIVE_FULL:
            item.update({"calls": [{"id": c["id"], "tool": c["tool"], "inputs": c["inputs"],
                                    "error": c["result"].get("error"),
                                    "result": c["result"].get("data")} for c in b.get("calls", [])],
                         "matched": b.get("matched", []), "model": b.get("model", ""),
                         "cost": b.get("cost", 0.0)})
        out.append(item)
    rows = []
    if (folder / "runs.csv").exists():
        with open(folder / "runs.csv") as fh:
            rows = list(csv.DictReader(fh))
    by_status: dict[str, int] = {}
    by_trigger: dict[str, int] = {}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        how = r.get("trigger") or "local"
        by_trigger[how] = by_trigger.get(how, 0) + 1
    runs = {"total": len(rows), "by_status": by_status, "by_trigger": by_trigger,
            "scheduled": by_trigger.get("schedule", 0),
            "first": rows[0]["run_at"][:10] if rows else None,
            "last": rows[-1]["run_at"][:10] if rows else None,
            "cost_usd": sum(float(r["cost_usd"] or 0) for r in rows),
            "schedule": config.BRIEF_CRON, "max_words": config.BRIEF_MAX_WORDS}
    return {"briefs": out, "runs": runs}


# --- assembly ----------------------------------------------------------------------------

def home(root: Path) -> dict:
    """The home page: one real retried answer to replay (config HOME_REPLAY) and the links.
    Copied from the run's record, never rewritten; an answer the checker did not send back
    stops the export, because the replay would then show a catch that did not happen."""
    run = latest_run(root / "evals" / "results")
    qid, repeat = config.HOME_REPLAY
    with open(run / "answers.jsonl") as fh:
        a = next((x for x in map(json.loads, fh) if (x["id"], x.get("repeat")) == (qid, repeat)),
                 None)
    if a is None or not a.get("retried") or not a.get("first_issues"):
        raise SystemExit(f"HOME_REPLAY {qid} repeat {repeat} is not a retried answer in "
                         f"run {run.name}")
    scored = next(s for s in json.loads((run / "scores.json").read_text())
                  if (s["id"], s["repeat"]) == (qid, repeat))
    blob = f"{config.REPO_URL}/blob/main/docs"
    return {
        "replay": {
            "run": run.name, "id": qid, "repeat": repeat, "question": a["question"],
            "calls": [{"id": c["id"], "tool": c["tool"], "inputs": c["inputs"]}
                      for c in a["calls"]],
            "first_issues": [{"number": i["number"], "reason": i["reason"],
                              "sentence": i["sentence"].replace("**", "")}
                             for i in a["first_issues"]],
            "text": a["text"], "verdict": a.get("verdict"), "status": a["status"],
            "numbers_traced": len(a.get("matched", [])), "passed": scored["passed"],
            "model": a.get("model"),
        },
        "links": {"repo": config.REPO_URL,
                  "engineering_note": f"{blob}/principles-lab-agent-harness.pdf",
                  "research_note": f"{blob}/principles-lab-research-note.pdf"},
    }


def dashboard(root: Path) -> dict:
    """The page about the live dashboard (P17): every scored run of its agent, the headline
    reader's held-out result, and one real mistake (config DASHBOARD_MISTAKE). Copied from the
    committed runs; the export stops if the mistake is not one that code let through."""
    import yaml

    from plab.desk_tools import TOOLS

    results = root / "evals" / "live" / "results"
    runs = []
    for p in _runs(results):
        if not p.name.startswith("desk-"):
            continue
        s = json.loads((p / "summary.json").read_text())
        meta, m, both = s["meta"], s["metrics"], s["both"]
        if p.name not in config.DASHBOARD_RUNS:
            raise SystemExit(f"{p.name} has no note in DASHBOARD_RUNS on what came before it")
        runs.append({
            "id": p.name, "set": "later" if p.name.startswith("desk-fresh-") else "first",
            "before": config.DASHBOARD_RUNS[p.name],
            "started": meta["started"], "commit": meta["commit"], "model": meta["model"],
            "questions": len(meta["questions"]), "repeats": meta["repeats"],
            "answers": m["answers"], "code": m["passed"], "sound": s["judge"]["sound"],
            "both": both["passed"], "rate": both["rate"], "range": both["range"],
            "judge": s["judge"]["judge"],
            "median_seconds": m["median_seconds"], "median_cost": m["median_cost"],
        })
    runs.sort(key=lambda r: (r["set"], r["started"]))
    later = [r for r in runs if r["set"] == "later"]
    new, again = later[0], later[-1]

    held = [p for p in _runs(results) if p.name.startswith("reader-held_out-")][-1]
    r = json.loads((held / "summary.json").read_text())["results"]

    def rate(m: dict, prefix: str = "", value: str = "value") -> dict:
        return {"value": m[value], "range": [m[f"{prefix}low"], m[f"{prefix}high"]]}

    return {
        "headline": chart(
            f"{new['both']} of {new['answers']} answers to new questions passed both checks; "
            f"asked again after a later change, {again['both']} of {again['answers']}",
            new=new["both"], answers=new["answers"], again=again["both"],
            answers_again=again["answers"]),
        "runs": runs,
        "reader": {
            "id": held.name, "headlines": r["labelled"]["read"],
            "important": r["labelled"]["important"],
            "model": rate(r["readers"]["model"]["metrics"]["important_listed"]),
            "keyword": rate(r["readers"]["keyword"]["metrics"]["important_listed"]),
            # the filter's share kept, of headlines that could move a market and of important ones
            "kept": rate(r["filter"]["listable"], "recall_", "recall"),
            "kept_important": rate(r["filter"]["important"], "recall_", "recall"),
        },
        "mistake": _mistake(results, yaml),
        "holdings": len(config.LIVE_HOLDINGS),
        "classes": len({h[2] for h in config.LIVE_HOLDINGS}),
        "invented": sum(h[4] != "market" for h in config.LIVE_HOLDINGS),
        "tools": len(TOOLS), "shock_years": config.LIVE_SHOCK_YEARS,
    }


def summary(root: Path) -> dict:
    """What the project summary (Step 23) adds to the other pages' figures: the dated reading
    run in config, the live tools' limits, and every scored run counted for both agents."""
    return {
        "news": {**config.SUMMARY_NEWS_RUN, "workers": config.READ_WORKERS},
        "desk": {"tool_rounds": config.LIVE_ASK_TOOL_ROUNDS, "seconds": config.LIVE_ASK_SECONDS,
                 "retries": config.ANALYST_RETRIES},
        "agent_runs": len(_runs(root / "evals" / "results"))
        + sum(p.name.startswith("desk-") for p in _runs(root / "evals" / "live" / "results")),
    }


def _mistake(results: Path, yaml) -> dict:
    name, answer = config.DASHBOARD_MISTAKE
    folder = results / name
    question, _, repeat = answer.rpartition(".")
    found = next((f for f in json.loads((folder / "summary.json").read_text())["judge"]["found"]
                  if f["id"] == answer), None)
    passed = any(s["passed"] for s in json.loads((folder / "scores.json").read_text())
                 if (s["id"], str(s["repeat"])) == (question, repeat))
    if found is None or not passed:
        raise SystemExit(f"DASHBOARD_MISTAKE {answer} is not an answer of run {name} that passed "
                         "the checks in code and was judged wrong")
    golden = yaml.safe_load((folder / "desk_golden.yaml").read_text())
    asked = next(q["question"] for q in golden["questions"] if q["id"] == question)
    return {"run": name, "id": answer, "question": asked, "verdict": found["verdict"],
            "sentence": found["sentence"], "why": found["why"]}


def build(root: Path = ROOT, snapshot: str | None = None) -> dict[str, dict]:
    snapshot = snapshot or find_snapshot(root)
    r = Reports(root, snapshot)
    as_of = r.summary("backtest")["strategies"][ERP]["performance"]["end"]
    pages = {
        "overview": overview(r), "construction": construction(r), "risk": risk(r),
        "regimes": regimes(r), "attribution": attribution(r), "quality": quality(r),
        "evaluation": evaluation(root), "principles": principles(root), "ask": ask(root),
        "brief": briefs(root / config.BRIEF_DIR),
    }
    pages["report"] = report(pages["ask"])
    pages["engineering"] = engineering(root)
    pages["home"] = {**home(root), "headline": pages["evaluation"]["headline"],
                     "refusal_accuracy": pages["evaluation"]["metrics"]["refusal_accuracy"]}
    pages["dashboard"] = dashboard(root)
    pages["summary"] = summary(root)
    meta = {"snapshot": snapshot, "as_of": as_of, "names": NAMES, "scenarios": SCENARIOS,
            "methodology": "METHODOLOGY.md"}
    out = {name: {"meta": meta, **page} for name, page in pages.items()}
    check_no_prices(out)
    return clean(out)


def clean(node):
    """NaN (an unlabelled month's mean, a missing week) becomes null: JSON has no NaN."""
    if isinstance(node, dict):
        return {k: clean(v) for k, v in node.items()}
    if isinstance(node, list):
        return [clean(v) for v in node]
    if isinstance(node, float) and node != node:
        return None
    return node


def write(pages: dict[str, dict], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, page in pages.items():
        path = folder / f"{name}.json"
        path.write_text(json.dumps(page, separators=(",", ":"), allow_nan=False, default=str))
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot")
    args = parser.parse_args(argv)
    for p in write(build(ROOT, args.snapshot), ROOT / config.APP_DATA_DIR):
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
