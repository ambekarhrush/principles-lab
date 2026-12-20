"""Tests for the web app export (P10, Step 10). Run against the committed reports, because the
export only reads them: every figure on a page must equal a report figure, every file must say
which snapshot it came from, every chart title must state numbers that are in its data, and no
vendor price may leave the repository."""

import json
import re
from pathlib import Path

import pytest

from plab import config, export

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
SNAP = "cf6160b6d859a91b"
pytestmark = pytest.mark.skipif(
    not (REPORTS / "backtest" / SNAP / "summary.json").exists(), reason="committed reports absent"
)
NUMBER = re.compile(r"\d{4}-\d{2}-\d{2}|[−-]?\d+(?:,\d{3})*(?:\.\d+)?")  # a date is one token


@pytest.fixture(scope="module")
def pages():
    return export.build(ROOT, SNAP)


def _walk(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield path + "/" + str(key), key, value
            yield from _walk(value, path + "/" + str(key))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _walk(value, f"{path}[{i}]")


def _titles(node):
    for path, _key, value in _walk(node):
        if isinstance(value, dict) and "title" in value and "facts" in value:
            yield path, value


def test_every_page_is_stamped_with_the_snapshot_and_as_of_date(pages):
    assert set(pages) == set(export.PAGES)
    for name, page in pages.items():
        assert page["meta"]["snapshot"] == SNAP, name
        assert page["meta"]["as_of"] == "2026-12-18", name


def test_headline_figures_equal_the_reports(pages):
    bt = json.loads((REPORTS / "backtest" / SNAP / "summary.json").read_text())
    perf = pages["overview"]["performance"]
    for strategy, row in bt["strategies"].items():
        assert perf[strategy]["cagr"] == row["performance"]["cagr"]
        assert perf[strategy]["max_drawdown"] == row["performance"]["max_drawdown"]["depth"]
    years = pages["overview"]["calendar_years"]["environment_risk_parity"]
    assert years == bt["strategies"]["environment_risk_parity"]["calendar_years"]


def test_display_series_agree_with_published_figures(pages):
    bt = json.loads((REPORTS / "backtest" / SNAP / "summary.json").read_text())
    dd = pages["overview"]["drawdown"]
    for strategy in config.STRATEGIES:
        published = bt["strategies"][strategy]["performance"]["max_drawdown"]["depth"]
        assert min(dd["series"][strategy]) == pytest.approx(published, abs=1e-4)
    for strategy, latest in pages["risk"]["latest"].items():
        assert sum(latest["risk_share"].values()) == pytest.approx(1.0, abs=1e-9), strategy
    water = pages["attribution"]["year_2022"]
    assert sum(w["value"] for w in water["bars"]) == pytest.approx(water["active"], abs=5e-5)


def test_every_title_states_only_numbers_found_in_its_facts(pages):
    seen = 0
    for name, page in pages.items():
        for path, chart in _titles(page):
            seen += 1
            facts = {str(v) for v in chart["facts"].values()}
            for number in NUMBER.findall(chart["title"].replace("60/40", "")):  # a name
                assert any(number in fact for fact in facts), (name, path, number, chart["title"])
    assert seen >= 12


def test_titles_are_written_from_the_data_not_typed(pages):
    hero = pages["overview"]["hero"]
    assert hero["facts"]["cagr"] == "4.5%" and hero["facts"]["benchmark_cagr"] == "8.2%"
    assert "4.5%" in hero["title"] and "8.2%" in hero["title"]


def test_titles_use_display_names_not_code_keys(pages):
    for name, page in pages.items():
        for path, chart in _titles(page):
            assert "_" not in chart["title"], (name, path, chart["title"])


def test_no_vendor_price_is_exported(pages):
    for name, page in pages.items():
        for path, key, _ in _walk(page):
            assert str(key).lower() not in config.APP_FORBIDDEN_COLUMNS, (name, path)


def test_the_guard_catches_a_price_column():
    with pytest.raises(ValueError, match="close"):
        export.check_no_prices({"chart": [{"date": "2026-12-18", "close": 1.0}]})


def test_a_display_series_that_disagrees_with_the_report_stops_the_export():
    with pytest.raises(ValueError, match="drawdown"):
        export.check_close(-0.25, -0.30, "drawdown")


def test_evaluation_page_uses_the_latest_scored_run_and_labels_the_judge(pages):
    ev = pages["evaluation"]
    assert ev["run"]["id"] == export.latest_run(ROOT / "evals" / "results").name
    assert "-partial" not in ev["run"]["id"] and "-prereview" not in ev["run"]["id"]
    assert ev["history"] and all("pass_rate" in run for run in ev["history"])
    if ev["faithfulness"]:
        assert ev["faithfulness"]["label"] == "model-rated"


def test_principles_page_lists_all_twelve_with_status(pages):
    rules = pages["principles"]["principles"]
    assert [p["id"] for p in rules] == [f"P{i}" for i in range(1, 13)]
    assert all(p["rule"] and p["status"] for p in rules)
    assert pages["principles"]["changes"][-1]["version"].startswith("0.")


def test_write_creates_one_json_file_per_page(tmp_path, pages):
    export.write(pages, tmp_path)
    assert sorted(p.stem for p in tmp_path.glob("*.json")) == sorted(export.PAGES)
    assert json.loads((tmp_path / "overview.json").read_text())["meta"]["snapshot"] == SNAP


@pytest.mark.parametrize("ours, theirs, word", [
    (-0.142, -0.162, "lost less"), (-0.207, -0.166, "lost more"),
    (0.10, 0.05, "did better"), (0.02, 0.05, "did worse"), (-0.01, 0.03, "did worse"),
])
def test_comparison_words_follow_the_numbers(ours, theirs, word):
    assert export.compare(ours, theirs) == word


def test_the_lede_is_written_from_the_data(pages):
    lede = pages["overview"]["lede"]
    years = pages["overview"]["calendar_years"]
    erp, bench = years["environment_risk_parity"], years["sixty_forty"]
    assert export.compare(erp["2008"], bench["2008"]) + " in 2008" in lede["title"]
    assert export.compare(erp["2022"], bench["2022"]) in lede["title"]
    perf = pages["overview"]["performance"]
    led = perf["environment_risk_parity"]["cagr"] > perf["sixty_forty"]["cagr"]
    assert ("led 60/40" if led else "trailed 60/40") in lede["title"]


def test_drawdown_markers_are_the_configured_stress_periods(pages):
    events = pages["overview"]["events"]
    assert [e["date"] for e in events] == [str(a) for a, _ in config.STRESS_PERIODS.values()]
    assert all("_" not in e["label"] for e in events)


def test_the_regression_note_is_the_run_s_own_check(pages):
    ev = pages["evaluation"]
    run = ROOT / "evals" / "results" / ev["run"]["id"]
    summary = json.loads((run / "summary.json").read_text())
    assert ev["regression"] == summary["regression"]
    assert summary["baseline"] in ev["regression_note"]
    if summary["regression"]:
        assert "refusal accuracy fell from 100.0% to 93.3%" in ev["regression_note"]


def test_the_faithfulness_note_names_its_rater_and_run(pages):
    ev = pages["evaluation"]
    f = ev["faithfulness"]
    assert f["rater"] in ev["faithfulness_note"] and f["run"] in ev["faithfulness_note"]
    if f["run"] != ev["run"]["id"]:
        assert f"not repeated for run {ev['run']['id']}" in ev["faithfulness_note"]


def test_figures_pages_show_are_exported_not_computed_in_the_page(pages):
    """P10: pages format numbers; they do not compute them."""
    ov = pages["overview"]
    years = ov["calendar_years"]
    for y, d in ov["year_differences"].items():
        assert d == pytest.approx(years["environment_risk_parity"][y] - years["sixty_forty"][y])
    rg = pages["regimes"]
    assert rg["months_labelled"] == len(rg["timeline"])
    assert rg["months_with_returns"] == sum(r["months"] for r in rg["by_regime"].values())
