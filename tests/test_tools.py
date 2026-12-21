"""Tests for the analyst's read-only tools (P11, Step 8), on a synthetic snapshot. Each tool is
checked against the engines it wraps: right weights, right day, right window, and the sum
identities. The engines' own maths is tested in Steps 4-6; these tests check the wiring."""

import json
import math

import numpy as np
import pandas as pd
import pytest
from test_quality import write_dividend_raw

from plab import config, construct, covariance, data, risk, tools

SPEC = [
    "get_portfolio",
    "get_performance",
    "get_risk",
    "explain_risk_change",
    "get_risk_contributions",
    "get_attribution",
    "run_stress",
    "get_regime",
    "regime_history",
    "get_data_quality",
    "what_if",
    "search_docs",
]
ERP = "environment_risk_parity"
EXAMPLE_CALLS = {  # one valid call per tool, shared with tests/test_mcp_server.py
    "get_portfolio": {"strategy": ERP},
    "get_performance": {"strategy": ERP},
    "get_risk": {"strategy": ERP},
    "explain_risk_change": {"strategy": ERP, "date_from": "2009-06-30"},
    "get_risk_contributions": {"strategy": ERP, "by": "factor"},
    "get_attribution": {"strategy": ERP},
    "run_stress": {"strategy": ERP, "scenario": "gfc_2008"},
    "get_regime": {},
    "regime_history": {"strategy": ERP},
    "get_data_quality": {},
    "what_if": {"strategy": ERP, "changes": {"GLD": 0.05}},
    "search_docs": {"query": "How much borrowing is allowed?"},
}


@pytest.fixture(scope="module")
def portfolio(tmp_path_factory):
    root = tmp_path_factory.mktemp("tools")
    write_dividend_raw(root / "raw" / "run1")
    snap = data.build(root / "raw" / "run1", root).snapshot_hash
    quality = root / "reports" / "quality" / snap
    quality.mkdir(parents=True)
    summary = {
        "synthetic": True,
        "demo": {
            "breaks": [{"break_id": "B01", "kind": "stale_price",
                        "first": "2026-09-23T00:00:00.000", "last": "2026-12-18T00:00:00.000"}],
            "score": {"planted": 5},
        },
        "status": [{"check": "Data build (P1)", "status": "pass", "detail": ""}],
    }
    (quality / "summary.json").write_text(json.dumps(summary))
    return tools.Portfolio.load(root, root / "reports", snap)


@pytest.fixture(scope="module")
def reg(portfolio, tmp_path_factory):
    from test_retrieval import FakeEmbedder, fake_index

    index = fake_index(tmp_path_factory.mktemp("docs"))
    return tools.Registry(portfolio, docs=index, embedder=FakeEmbedder())


def call(reg, name, **args):
    out = reg.call(name, args)
    assert "error" not in out, out
    return out["data"]


def test_registry_lists_the_twelve_tools_with_closed_schemas(reg):
    assert reg.names() == SPEC
    for schema in reg.schemas():
        assert schema["type"] == "function"
        params = schema["function"]["parameters"]
        assert params["type"] == "object" and params["additionalProperties"] is False
        assert set(params.get("required", [])) <= set(params["properties"])
        assert schema["function"]["description"]


def test_every_result_says_where_it_came_from(reg, portfolio):
    out = reg.call("get_portfolio", {"strategy": ERP})
    assert set(out) == {"tool", "as_of", "snapshot_hash", "source", "inputs", "data"}
    assert out["snapshot_hash"] == portfolio.snapshot
    assert out["inputs"] == {"strategy": ERP}


def test_portfolio_weights_sum_to_one_and_match_the_backtest(reg, portfolio):
    got = call(reg, "get_portfolio", strategy=ERP)
    assert sum(got["weights"].values()) == pytest.approx(1.0, abs=1e-5)
    held = portfolio.results[ERP].weights.iloc[-1]
    for ticker, weight in got["weights"].items():
        assert weight == pytest.approx(held[ticker], rel=1e-5)
    assert got["gross"] == pytest.approx(held.drop(config.CASH_ASSET).abs().sum(), rel=1e-5)
    assert got["borrowed"] == pytest.approx(max(-held[config.CASH_ASSET], 0.0), rel=1e-5)


def test_dates_resolve_to_the_last_close_and_out_of_range_dates_are_errors(reg):
    got = call(reg, "get_portfolio", strategy=ERP, date="2009-06-07")  # a Sunday
    assert got["date"] == "2009-06-05"
    for date, word in (("2001-01-01", "before"), ("2030-01-01", "after"), ("June", "date")):
        out = reg.call("get_portfolio", {"strategy": ERP, "date": date})
        assert word in out["error"]


def test_a_period_overlapping_the_start_begins_at_the_first_close_and_says_so(reg, portfolio):
    # "How did it do in 2008?" asks from 1 January; the back-test starts later that month.
    first = str(portfolio.days[0].date())
    year = portfolio.days[0].year
    for name, extra in (("get_performance", {}), ("get_attribution", {})):
        out = reg.call(name, {"strategy": ERP, "start": f"{year}-01-01", "end": f"{year}-12-31",
                              **extra})
        assert "error" not in out, out
        assert first in out["data"]["period_note"]
    whole = call(reg, "get_performance", strategy=ERP)
    assert "period_note" not in whole
    args = {"strategy": ERP, "start": "2001-01-01", "end": "2001-12-31"}
    gone = reg.call("get_performance", args)
    assert "before" in gone["error"]  # wholly before the data: still an error
    # A start long before the data is an error even when the period runs into it: clamping
    # 2001 to the back-test would silently answer a different question.
    far = reg.call("get_performance", {"strategy": ERP, "start": "2001-01-01"})
    assert "before" in far["error"]


def test_bad_arguments_are_errors_not_guesses(reg):
    assert "unknown tool" in reg.call("buy_stock", {})["error"]
    assert "strategy" in reg.call("get_portfolio", {"strategy": "momentum"})["error"]
    assert "missing" in reg.call("get_portfolio", {})["error"]
    assert "unexpected" in reg.call("get_portfolio", {"strategy": ERP, "x": 1})["error"]


def test_performance_over_a_calendar_year_matches_the_nav(reg, portfolio):
    got = call(reg, "get_performance", strategy=ERP, start="2009-01-01", end="2009-12-31")
    nav = portfolio.results[ERP].nav
    expected = nav.loc[:"2009-12-31"].iloc[-1] / nav.loc[:"2008-12-31"].iloc[-1] - 1
    assert got["strategy"]["total_return"] == pytest.approx(expected, rel=1e-5)
    bench = portfolio.results["sixty_forty"].nav
    b = bench.loc[:"2009-12-31"].iloc[-1] / bench.loc[:"2008-12-31"].iloc[-1] - 1
    assert got["benchmark"]["total_return"] == pytest.approx(b, rel=1e-5)
    # named for what it is: a difference in total returns over the period, not a year
    assert "active_return" not in got
    assert got["active_total_return"] == pytest.approx(expected - b, rel=1e-4)
    assert "active_total_return" in got["note"]


def independent_vol(portfolio, weights: pd.Series, day) -> float:
    risky = [t for t in portfolio.prices.columns if t != config.CASH_ASSET]
    returns = covariance.daily_returns(portfolio.prices)
    window = covariance.estimation_window(returns, pd.Timestamp(day), risky)
    shrunk, _ = covariance.ledoit_wolf(window.returns)
    return construct.portfolio_vol(weights.reindex(shrunk.index, fill_value=0.0), shrunk)


def test_risk_matches_an_independent_calculation(reg, portfolio):
    got = call(reg, "get_risk", strategy=ERP)
    held = portfolio.results[ERP].weights.iloc[-1]
    day = portfolio.results[ERP].weights.index[-1]
    expected = independent_vol(portfolio, held.drop(config.CASH_ASSET), day)
    assert got["volatility"] == pytest.approx(expected, rel=1e-5)
    assert 1 <= len(got["top_contributors"]) <= 3
    assert got["var_99"]["historical"] > 0 and got["es_975"]["normal"] > 0


def test_contributions_sum_to_their_total_in_every_view(reg):
    for by in ("asset", "environment", "factor"):
        got = call(reg, "get_risk_contributions", strategy=ERP, by=by)
        assert sum(got["contributions"].values()) == pytest.approx(got["total"], rel=1e-4)
    vol = call(reg, "get_risk", strategy=ERP)["volatility"]
    asset = call(reg, "get_risk_contributions", strategy=ERP, by="asset")
    assert asset["total"] == pytest.approx(vol, rel=1e-5)


def test_risk_change_splits_exactly_into_exposure_and_market(reg):
    got = call(
        reg, "explain_risk_change", strategy=ERP, date_from="2009-06-30", date_to="2009-12-31"
    )
    assert got["exposure"] + got["market"] == pytest.approx(got["total"], abs=1e-5)
    before = call(reg, "get_risk", strategy=ERP, date="2009-06-30")["volatility"]
    assert got["before"] == pytest.approx(before, rel=1e-5)


def test_attribution_over_a_year_matches_the_linked_report(reg, portfolio):
    got = call(reg, "get_attribution", strategy=ERP, start="2009-01-01", end="2009-12-31")
    year = portfolio.attribution["periods"][ERP]["Y"]["by_environment"]["2009"]
    assert got["active"] == pytest.approx(year["active"], rel=1e-5)
    total = sum(v for effects in got["effects"].values() for v in effects.values())
    assert total == pytest.approx(got["active"], abs=config.ATTRIBUTION_TOLERANCE)
    by_asset = call(
        reg, "get_attribution", strategy=ERP, start="2009-01-01", end="2009-12-31", view="asset"
    )
    assert by_asset["active"] == pytest.approx(got["active"], rel=1e-6)
    out = reg.call("get_attribution", {"strategy": "sixty_forty"})
    assert "benchmark" in out["error"]


def test_attribution_gives_each_segments_total_so_the_model_never_adds(reg):
    got = call(reg, "get_attribution", strategy=ERP, start="2009-01-01", end="2009-12-31")
    for segment, effects in got["effects"].items():
        assert got["by_segment"][segment] == pytest.approx(sum(effects.values()), abs=1e-6)


def test_stress_replay_adds_up_and_unknown_or_uncovered_scenarios_are_errors(reg):
    got = call(reg, "run_stress", strategy=ERP, scenario="gfc_2008")
    assert sum(got["by_asset"].values()) == pytest.approx(got["total"], abs=1e-5)
    assert sum(got["by_environment"].values()) == pytest.approx(got["total"], abs=1e-5)
    assert "scenario" in reg.call("run_stress", {"strategy": ERP, "scenario": "dotcom"})["error"]
    out = reg.call("run_stress", {"strategy": ERP, "scenario": "taper_2013"})
    assert "cover" in out["error"]


def test_regime_and_regime_history(reg):
    got = call(reg, "get_regime")
    assert {"month", "growth", "inflation", "regime"} <= set(got)
    history = call(reg, "regime_history", strategy=ERP)
    assert "unlabelled" in history["by_regime"]
    for row in history["by_regime"].values():
        assert {"months", "strategy", "benchmark"} <= set(row)


def test_data_quality_is_read_from_the_reconciliation_report_and_labelled_synthetic(reg):
    got = call(reg, "get_data_quality")
    assert got["synthetic"] is True
    assert got["breaks"][0]["break_id"] == "B01"
    # dates as dates, so the answer check treats them as dates (agent/verify.py)
    assert (got["breaks"][0]["first"], got["breaks"][0]["last"]) == ("2026-09-23", "2026-12-18")


def test_data_quality_materiality_is_a_share_of_nav_like_every_other_tool(portfolio, tmp_path):
    folder = tmp_path / "quality" / portfolio.snapshot
    folder.mkdir(parents=True)
    report = {"synthetic": True, "status": [],
              "demo": {"breaks": [{"break_id": "B01", "materiality_bp": 18.4665}]}}
    (folder / "summary.json").write_text(json.dumps(report))
    got = tools.Registry(portfolio, reports_dir=tmp_path).call("get_data_quality", {})["data"]
    assert got["breaks"][0]["materiality"] == pytest.approx(0.00184665)
    assert "materiality_bp" not in got["breaks"][0]


def test_data_quality_without_a_report_is_an_error(portfolio, tmp_path):
    other = tools.Registry(portfolio, reports_dir=tmp_path)
    assert "make quality" in other.call("get_data_quality", {})["error"]


def test_what_if_hand_example():
    # Add 10 points of A, paid for from cash: weights (0.6, 0.5) and cash -0.1. With
    # variances 0.04 and 0.01 and no correlation, volatility = sqrt(0.36*0.04 + 0.25*0.01)
    # = sqrt(0.0169) = 0.13.
    before = pd.Series({"A": 0.5, "B": 0.5, "BIL": 0.0})
    after = tools.apply_changes(before, {"A": 0.1})
    assert after.to_dict() == pytest.approx({"A": 0.6, "B": 0.5, "BIL": -0.1})
    sigma = pd.DataFrame(np.diag([0.04, 0.01]), index=["A", "B"], columns=["A", "B"])
    assert construct.portfolio_vol(after.drop("BIL"), sigma) == pytest.approx(0.13)


def test_what_if_funds_the_change_from_cash(reg, portfolio):
    got = call(reg, "what_if", strategy=ERP, changes={"GLD": 0.05})
    b, a = got["before"], got["after"]
    assert a["weights"]["GLD"] == pytest.approx(b["weights"]["GLD"] + 0.05, abs=1e-5)
    assert a["cash"] == pytest.approx(b["cash"] - 0.05, abs=1e-5)
    held = portfolio.results[ERP].weights.iloc[-1].drop(config.CASH_ASSET)
    held["GLD"] += 0.05
    day = portfolio.results[ERP].weights.index[-1]
    assert a["volatility"] == pytest.approx(independent_vol(portfolio, held, day), rel=1e-5)
    assert sum(a["environment_shares"].values()) == pytest.approx(1.0, abs=1e-4)


def test_what_if_limits(reg):
    for changes, word in (
        ({"GLD": 0.3}, "limit"),
        ({"GLD": -5.0}, "limit"),
        ({config.CASH_ASSET: 0.1}, "cash"),
        ({"XYZ": 0.1}, "unknown"),
        ({}, "no change"),
    ):
        out = reg.call("what_if", {"strategy": ERP, "changes": changes})
        assert word in out["error"], (changes, out)
    held = call(reg, "get_portfolio", strategy=ERP)["weights"]
    smallest = min((t for t in held if t != config.CASH_ASSET), key=lambda t: held[t])
    out = reg.call("what_if", {"strategy": ERP, "changes": {smallest: -held[smallest] - 0.01}})
    assert "below zero" in out["error"]


def test_every_tool_gives_finite_json(reg):
    assert sorted(EXAMPLE_CALLS) == sorted(SPEC)
    for name, args in EXAMPLE_CALLS.items():
        out = reg.call(name, args)
        assert "error" not in out, (name, out)
        json.dumps(out, allow_nan=False)
        assert all(math.isfinite(v) for v in _numbers(out))


def _numbers(obj):
    if isinstance(obj, bool):
        return []
    if isinstance(obj, int | float):
        return [obj]
    if isinstance(obj, dict):
        return [x for v in obj.values() for x in _numbers(v)]
    if isinstance(obj, list):
        return [x for v in obj for x in _numbers(v)]
    return []


def test_what_if_states_its_confidence_levels(reg):
    got = call(reg, "what_if", strategy=ERP, changes={"GLD": 0.05})
    assert got["confidence"] == {"var": config.VAR_CONFIDENCE, "es": list(config.ES_CONFIDENCES)}


def test_what_if_refuses_an_asset_without_a_covariance(reg, portfolio, monkeypatch):
    # An asset with no covariance that day cannot be measured: an error, not a zero.
    day = portfolio.days[-1]
    m = portfolio.market(day)
    keep = [a for a in m.shrunk.index if a != "GLD"]
    thinner = risk.Market(m.window[keep], m.shrunk.loc[keep, keep], m.ewma.loc[keep, keep])
    monkeypatch.setitem(portfolio._markets, day, thinner)
    out = reg.call("what_if", {"strategy": ERP, "changes": {"GLD": 0.05}})
    assert "covariance" in out["error"] and "GLD" in out["error"]


def test_what_if_flags_gross_exposure_above_the_cap(reg, portfolio):
    held = portfolio.weights(ERP, portfolio.days[-1]).drop(config.CASH_ASSET)
    largest = held.idxmax()
    small = call(reg, "what_if", strategy=ERP, changes={largest: -0.1})  # cuts gross by 0.1
    gross = small["before"]["gross"]
    assert small["after"]["gross"] < config.MAX_GROSS_LEVERAGE
    assert small["exceeds_gross_cap"] is False
    need = int((config.MAX_GROSS_LEVERAGE - gross) / config.WHAT_IF_MAX_CHANGE) + 1
    assets = [a for a in portfolio.risky][:need]
    assert len(assets) == need  # enough assets to cross the cap
    big = call(reg, "what_if", strategy=ERP,
               changes={a: config.WHAT_IF_MAX_CHANGE for a in assets})
    assert big["after"]["gross"] > config.MAX_GROSS_LEVERAGE and big["exceeds_gross_cap"]


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_what_if_refuses_numbers_that_are_not_finite(reg, bad):
    out = reg.call("what_if", {"strategy": ERP, "changes": {"GLD": bad}})
    assert "finite" in out["error"]


def test_errors_say_where_they_came_from(reg, portfolio):
    out = reg.call("get_attribution", {"strategy": "sixty_forty"})
    assert out["snapshot_hash"] == portfolio.snapshot and out["as_of"] == portfolio.as_of
    assert out["source"].startswith("plab.attribution") and "benchmark" in out["error"]


def test_notes_and_lists_follow_config(reg):
    got = call(reg, "get_risk", strategy=ERP)
    assert len(got["top_contributors"]) == config.TOOL_TOP_CONTRIBUTORS
    assert str(config.EWMA_LAMBDA) in got["note"]
    factor = call(reg, "get_risk_contributions", strategy=ERP, by="factor")
    assert "annualised" in factor["note"] and str(config.FACTOR_WINDOW_WEEKS) in factor["note"]
    assert "current-vintage" in factor["note"]


def test_every_result_states_its_period_and_what_adds_up(reg):
    """Change log 0.17: run 3's judge found answers that read the right value with the wrong
    meaning (a split of the total read as the market part, the cash line read alone, a period
    other than the one asked). Every result now says which dates it covers and what its parts
    sum to, in words with no number of their own to cite."""
    for name, args in EXAMPLE_CALLS.items():
        got = call(reg, name, **args)
        assert set(got["period"]) in ({"start", "end"}, {"date"}), name
        assert isinstance(got["adds_up"], str) and got["adds_up"], name
        assert not any(ch.isdigit() for ch in got["adds_up"]), name


def test_the_period_is_the_window_actually_measured(reg):
    perf = call(reg, "get_performance", strategy=ERP, start="2009-01-01", end="2009-06-30")
    assert perf["period"] == {"start": perf["strategy"]["start"], "end": perf["strategy"]["end"]}
    attr = call(reg, "get_attribution", strategy=ERP, start="2009-01-01", end="2009-06-30")
    assert attr["period"] == {"start": attr["start"], "end": attr["end"]}
    port = call(reg, "get_portfolio", strategy=ERP)
    assert port["period"] == {"date": port["date"]}


def test_adds_up_names_the_parts_a_model_misread(reg):
    change = call(reg, "explain_risk_change", strategy=ERP, date_from="2009-06-30")
    assert "by_asset" in change["adds_up"] and "total" in change["adds_up"]
    assert "not" in change["adds_up"]  # by_asset is not the market part
    attr = call(reg, "get_attribution", strategy=ERP)
    assert "cash" in attr["adds_up"] and "together" in attr["adds_up"]
    top = call(reg, "get_risk", strategy=ERP)
    assert "top_contributors" in top["adds_up"] and "not" in top["adds_up"]


def test_regime_history_lists_regimes_from_most_to_fewest_months(reg):
    got = call(reg, "regime_history", strategy=ERP)
    months = [got["by_regime"][r]["months"] for r in got["by_months"]]
    assert months == sorted(months, reverse=True)
    assert set(got["by_months"]) == set(got["by_regime"])
