"""Tests for the web app export (P10, Step 10). Run against the committed reports, because the
export only reads them: every figure on a page must equal a report figure, every file must say
which snapshot it came from, every chart title must state numbers that are in its data, and no
vendor price may leave the repository."""

import json
import re
from pathlib import Path

import pytest
import yaml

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
    assert export.compare(erp["2008"], bench["2008"]) + " in calendar 2008" in lede["title"]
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


def test_the_ask_page_shows_every_answer_not_a_chosen_few(pages):
    """The site is static, so Ask shows stored answers: every golden-set question with every
    repeat, failures included, and the run's overall pass count, so nothing is cherry-picked."""
    ask = pages["ask"]
    run = export.latest_run(ROOT / "evals" / "results")
    scores = json.loads((run / "scores.json").read_text())
    ids = list(dict.fromkeys(s["id"] for s in scores))
    assert [q["id"] for q in ask["questions"]] == ids
    score = {(s["id"], s["repeat"]): s for s in scores}
    for q in ask["questions"]:
        assert [a["repeat"] for a in q["answers"]] == sorted(
            r for (i, r) in score if i == q["id"])
        for a in q["answers"]:
            assert a["passed"] == score[(q["id"], a["repeat"])]["passed"]
            assert a["run"] == run.name
            assert a["numbers_traced"] == len(a["matched"])
    assert ask["total"] == len(scores) and ask["passed"] == sum(s["passed"] for s in scores)
    assert ask["question_count"] == len(ids)


def test_an_answer_missing_from_the_run_stops_the_export(tmp_path):
    run = tmp_path / "evals" / "results" / "20260101-000000-abc"
    run.mkdir(parents=True)
    (run / "summary.json").write_text("{}")
    (run / "scores.json").write_text(json.dumps([
        {"id": "q1", "repeat": 1, "category": "risk", "kind": "answer", "passed": True}]))
    (run / "answers.jsonl").write_text("")
    with pytest.raises(SystemExit, match="q1"):
        export.ask(tmp_path)


def _brief(folder, day, status, text="**Headline [T1].**\n- a point [T1].", reason=""):
    calls = [{"id": "T1", "tool": "get_risk", "inputs": {},
              "result": {"data": {"volatility": 0.1}}}]
    (folder / f"{day}.json").write_text(json.dumps({
        "date": day, "snapshot": "s1", "status": status, "text": text, "reason": reason,
        "calls": calls, "matched": [], "data": {"as_of": day}, "cost": 0.004,
    }))


def test_briefs_are_exported_newest_first_with_the_run_log(tmp_path, monkeypatch):
    folder = tmp_path / "briefs"
    folder.mkdir()
    for day in ("2026-12-15", "2026-12-16", "2026-12-17"):
        _brief(folder, day, "verified")
    _brief(folder, "2026-12-18", "no_brief", text="", reason="data validation blocked")
    (folder / "runs.csv").write_text(
        "run_at,trigger,brief_date,snapshot,status,reason,seconds,cost_usd\n"
        "2026-12-16T11:30:00Z,local,2026-12-15,s1,verified,,90,0.0040\n"
        "2026-12-17T11:30:00Z,schedule,2026-12-16,s1,verified,,90,0.0040\n"
        "2026-12-18T11:30:00Z,schedule,2026-12-17,s1,verified,,90,0.0040\n"
        "2026-12-19T11:30:00Z,schedule,2026-12-19,,no_brief,blocked,30,0.0000\n"
        "2026-12-20T11:30:00Z,schedule,2026-12-17,s1,no_new_data,,20,0.0000\n")
    monkeypatch.setattr(config, "BRIEF_ARCHIVE_FULL", 2)
    out = export.briefs(folder)
    assert [b["date"] for b in out["briefs"]] == ["2026-12-18", "2026-12-17", "2026-12-16",
                                                    "2026-12-15"]
    assert [("calls" in b) for b in out["briefs"]] == [True, True, False, False]
    assert out["briefs"][3]["headline"] == "Headline [T1]."
    runs = out["runs"]
    assert runs["total"] == 5 and runs["first"] == "2026-12-16" and runs["last"] == "2026-12-20"
    assert runs["by_status"] == {"verified": 3, "no_brief": 1, "no_new_data": 1}
    assert runs["by_trigger"] == {"local": 1, "schedule": 4} and runs["scheduled"] == 4
    assert runs["cost_usd"] == pytest.approx(0.012)
    export.check_no_prices(out)


def test_no_briefs_yet_is_an_empty_archive_not_an_error(tmp_path):
    out = export.briefs(tmp_path / "briefs")
    assert out["briefs"] == [] and out["runs"]["total"] == 0


def test_the_report_example_is_the_configured_answer_with_its_whole_record(pages):
    """The PDF shows one stored answer, named in config, with how many of its repeats passed."""
    ex = pages["report"]["example"]
    q = next(q for q in pages["ask"]["questions"] if q["id"] == config.REPORT_EXAMPLE_ID)
    assert ex["id"] == config.REPORT_EXAMPLE_ID
    assert ex["text"] == q["answers"][0]["text"] and ex["repeat"] == q["answers"][0]["repeat"]
    assert ex["passed_repeats"] == sum(a["passed"] for a in q["answers"])
    assert ex["repeats"] == len(q["answers"])
    assert ex["matched"] and all(len(m) == 3 for m in ex["matched"])


def test_the_engineering_page_takes_every_figure_from_its_source(pages):
    """The harness note (Step 12): retrieval scores, tool and question counts and build counts
    come from the committed files that hold them, never typed into the page."""
    eng = pages["engineering"]
    stored = json.loads((ROOT / config.RAG_INDEX_DIR / "retrieval-eval.json").read_text())
    assert eng["retrieval"]["methods"] == stored["methods"]
    assert eng["retrieval"]["k"] == stored["k"] == config.RAG_TOP_K
    assert eng["retrieval"]["count"] == stored["count"]
    assert eng["retrieval"]["passages"] == stored["index"]["passages"]
    from plab.tools import TOOLS

    assert eng["tools"] == [t.name for t in TOOLS]
    golden = yaml.safe_load((ROOT / "evals" / "golden_set.yaml").read_text())["questions"]
    assert eng["golden"]["questions"] == len(golden)
    assert eng["golden"]["categories"] == len({q["category"] for q in golden})
    build = json.loads((ROOT / "docs" / "build-journal" / "harness-stats.json").read_text())
    assert eng["build"] == build
    assert eng["build"]["source"] and eng["build"]["as_of"]


def test_the_engineering_page_says_when_fusion_does_not_beat_both_rankings(pages):
    r = pages["engineering"]["retrieval"]
    fused, others = r["methods"]["fused"], [r["methods"][m] for m in ("keyword", "meaning")]
    beats = all(fused["recall"] > o["recall"] for o in others)
    assert r["fusion_beats_both_on_recall"] == beats
    assert ("did not" in r["title"]) == (not beats)
