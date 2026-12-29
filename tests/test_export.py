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


def test_principles_page_lists_every_principle_with_status(pages):
    rules = pages["principles"]["principles"]
    assert [p["id"] for p in rules] == [f"P{i}" for i in range(1, 18)]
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
    if summary["baseline"]:
        assert summary["baseline"] in ev["regression_note"]
    else:
        # Step 12: a changed golden set has no like-for-like baseline, but the run compared
        # itself on the questions it shares with the last run; the note must say that, not
        # "no earlier run".
        sh = summary["shared"]
        assert sh["run"] in ev["regression_note"]
        assert f"{sh['passed']} of {sh['answers']}" in ev["regression_note"]
        assert f"{sh['previous_passed']} of {sh['previous_answers']}" in ev["regression_note"]
        assert "did not run" in ev["regression_note"]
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


def test_the_christmas_brief_is_published_with_its_correction():
    out = {b["date"]: b for b in export.briefs(export.ROOT / config.BRIEF_DIR)["briefs"]}
    assert "markets were closed" in out["2026-12-25"]["correction"]["text"]
    assert "slipped 0.010%" in out["2026-12-25"]["text"]  # what was published is not rewritten
    assert out["2026-12-24"]["correction"] is None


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


def test_the_engineering_page_sums_the_latest_runs_tokens_and_prices_them_from_config(pages):
    """Prompt-cache savings are a claim about cost (P11): every token is summed from the
    stored answers of the latest run, and both costs use the dated prices in config."""
    run = export.latest_run(ROOT / "evals" / "results")
    hit = miss = out = 0
    with open(run / "answers.jsonl") as fh:
        for line in fh:
            u = json.loads(line).get("usage") or {}
            hit += u.get("prompt_cache_hit_tokens", 0)
            miss += u.get("prompt_cache_miss_tokens", 0)
            out += u.get("completion_tokens", 0)
    t = pages["engineering"]["tokens"]
    p = config.LLM_PRICES
    assert t["run"] == run.name
    assert (t["cache_hit"], t["cache_miss"], t["output"]) == (hit, miss, out)
    assert t["hit_share"] == pytest.approx(hit / (hit + miss))
    assert t["cost"] == pytest.approx((hit * p["input_cache_hit"] + miss * p["input_cache_miss"]
                                       + out * p["output"]) / 1e6)
    assert t["cost_uncached"] == pytest.approx(((hit + miss) * p["input_cache_miss"]
                                                + out * p["output"]) / 1e6)
    assert t["cost_uncached"] >= t["cost"]
    assert t["price_date"] == config.LLM_PRICE_DATE.isoformat()


def test_the_engineering_page_measures_what_document_search_did_to_other_answers(pages):
    """Step 12 cost finding: how often the analyst searched the documents when the question
    was not about the method, and median tokens on the questions both runs asked."""
    import statistics

    results = ROOT / "evals" / "results"
    runs = export._runs(results)
    now, before = runs[-1], runs[-2]

    def answers(run):
        with open(run / "answers.jsonl") as fh:
            return [json.loads(line) for line in fh]

    def total(a):
        u = a.get("usage") or {}
        return sum(u.get(k, 0) for k in ("prompt_cache_hit_tokens", "prompt_cache_miss_tokens",
                                         "completion_tokens"))

    a_now, a_before = answers(now), answers(before)
    golden = {q["id"]: q["category"]
              for q in yaml.safe_load((now / "golden_set.yaml").read_text())["questions"]}
    other = [a for a in a_now if golden[a["id"]] != "documents"]
    searched = [a for a in other if any(c["tool"] == "search_docs" for c in a["calls"])]
    shared = {a["id"] for a in a_before} & {a["id"] for a in a_now}
    t = pages["engineering"]["tokens"]
    assert t["previous_run"] == before.name
    assert t["searched_other"] == len(searched) and t["other_answers"] == len(other)
    assert t["median_shared"] == statistics.median(total(a) for a in a_now if a["id"] in shared)
    assert t["median_shared_before"] == statistics.median(total(a) for a in a_before
                                                          if a["id"] in shared)


def test_the_engineering_page_quotes_the_agents_settings_from_config(pages):
    s = pages["engineering"]["settings"]
    assert s == {"model": config.LLM_MODEL, "reasoning": config.LLM_REASONING_EFFORT,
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
                 "llm_host": "api.deepseek.com", "llm_timeout": config.LLM_TIMEOUT_SECONDS,
                 "http_timeout": config.HTTP_TIMEOUT_SECONDS,
                 "brief_cron": config.BRIEF_CRON, "embed_model": config.RAG_EMBED_MODEL,
                 "ask_rate_limit": config.ASK_RATE_LIMIT, "ask_max_chars": config.ASK_MAX_CHARS}
    assert config.LLM_BASE_URL.endswith(s["llm_host"])


def test_the_engineering_note_quotes_the_dashboards_settings_from_config(pages):
    assert pages["engineering"]["desk"] == {
        "nav": config.LIVE_NAV, "methods": len(config.LIVE_METHODS),
        "file_minutes": config.NEWS_FILE_MINUTES, "similar": config.NEWS_CLOSE,
        "same": config.NEWS_SAME, "per_file": config.NEWS_PER_FILE,
        "workers": config.READ_WORKERS, "half_life_hours": config.LIVE_NEWS_HALF_LIFE_HOURS,
        "tool_rounds": config.LIVE_ASK_TOOL_ROUNDS, "seconds": config.LIVE_ASK_SECONDS,
        "quote_words": config.LIVE_ASK_QUOTE_WORDS}


def test_the_readme_quotes_the_exported_figures_and_its_pictures_exist(pages):
    """The README is typed by hand, so its figures are compared with the export here (P10)."""
    import re

    text = (ROOT / "README.md").read_text()
    eng, dash, news = pages["engineering"], pages["dashboard"], pages["summary"]["news"]
    facts, tokens, rag = pages["home"]["headline"]["facts"], eng["tokens"], eng["retrieval"]
    reader, last = dash["reader"], dash["runs"][-1]

    def found(method):
        return f"{round(rag['methods'][method]['recall'] * rag['count'])} of {rag['count']}"

    quoted = [
        f"{facts['passed']} of {facts['answers']}", f"{facts['first']} to {facts['final']}",
        f"{news['found']:,}", f"{news['read']} headlines read in {news['seconds']} seconds",
        f"{pages['summary']['agent_runs']} scored agent runs", found("fused"), found("keyword"),
        found("meaning"), f"{rag['passages']} passages",
        f"{1 - tokens['cost'] / tokens['cost_uncached']:.0%} less",
        f"{tokens['median_shared'] / tokens['median_shared_before']:.2f} times as many tokens",
        f"${last['median_cost']:.4f}", f"{last['median_seconds']:.1f} seconds",
        f"{reader['model']['value']:.0%}", f"{reader['keyword']['value']:.0%}",
        f"{reader['kept']['value']:.0%} of the headlines that could move a market",
        f"{reader['kept_important']['value']:.0%} of the important ones",
        f"{len(eng['tools'])} read-only tools", f"{dash['tools']} read-only tools",
        f"{dash['holdings']} holdings", f"{dash['invented']} of the {dash['holdings']}",
    ] + [f"[{r['both']} of {r['answers']}](evals/live/results/{r['id']}/report.md)"
         for r in dash["runs"]]
    assert [q for q in quoted if q not in text] == []
    paths = re.findall(r"\]\((?!http|#)([^)#]+)", text)
    assert len(paths) > 10
    assert [p for p in paths if not (ROOT / p).exists()] == []


def _stored(run: str, qid: str, repeat: int) -> dict:
    with open(ROOT / "evals" / "results" / run / "answers.jsonl") as fh:
        return next(a for a in map(json.loads, fh) if (a["id"], a["repeat"]) == (qid, repeat))


def test_the_home_replay_is_the_configured_answer_as_the_run_recorded_it(pages):
    """The home page replays one real retried answer (config HOME_REPLAY): the first draft's
    flagged numbers, the tool calls and the final answer, copied from the run's record."""
    rp = pages["home"]["replay"]
    qid, repeat = config.HOME_REPLAY
    a = _stored(rp["run"], qid, repeat)
    assert rp["run"] == pages["ask"]["run"]
    assert (rp["id"], rp["repeat"], rp["question"]) == (qid, repeat, a["question"])
    assert a["retried"] and rp["first_issues"]
    assert [(i["number"], i["reason"]) for i in rp["first_issues"]] == [
        (i["number"], i["reason"]) for i in a["first_issues"]]
    assert all("**" not in i["sentence"] for i in rp["first_issues"])
    assert [(c["id"], c["tool"], c["inputs"]) for c in rp["calls"]] == [
        (c["id"], c["tool"], c["inputs"]) for c in a["calls"]]
    assert rp["text"] == a["text"] and rp["status"] == a["status"] == "verified"
    assert rp["numbers_traced"] == len(a["matched"])
    scored = next(s for s in json.loads((ROOT / "evals" / "results" / rp["run"] / "scores.json")
                                        .read_text()) if (s["id"], s["repeat"]) == (qid, repeat))
    assert rp["passed"] == scored["passed"]


def test_the_home_replay_must_be_an_answer_the_checker_sent_back(monkeypatch):
    """A replay of an answer that was never retried would show a catch that did not happen."""
    monkeypatch.setattr(config, "HOME_REPLAY", ("perf-drawdown", 2))
    a = _stored(export.latest_run(ROOT / "evals" / "results").name, "perf-drawdown", 2)
    assert not a.get("retried")
    with pytest.raises(SystemExit, match="HOME_REPLAY"):
        export.home(ROOT)


def test_the_home_page_links_and_figures_come_from_config_and_the_run(pages):
    home, ev = pages["home"], pages["evaluation"]
    assert home["links"]["repo"] == config.REPO_URL
    assert home["links"]["engineering_note"].startswith(config.REPO_URL)
    assert home["links"]["research_note"].startswith(config.REPO_URL)
    assert home["headline"] == ev["headline"]
    assert home["refusal_accuracy"] == ev["metrics"]["refusal_accuracy"]


LIVE = ROOT / "evals" / "live" / "results"


def test_the_dashboard_page_lists_every_scored_run_of_the_agent(pages):
    d = pages["dashboard"]
    names = {p.name for p in LIVE.glob("desk-*")}
    assert {r["id"] for r in d["runs"]} == names  # none left out, whatever its score
    for r in d["runs"]:
        s = json.loads((LIVE / r["id"] / "summary.json").read_text())
        assert (r["code"], r["sound"], r["both"], r["answers"]) == (
            s["metrics"]["passed"], s["judge"]["sound"], s["both"]["passed"], s["judge"]["rated"])
        assert (r["rate"], r["range"]) == (s["both"]["rate"], s["both"]["range"])
        assert (r["started"], r["commit"], r["model"]) == tuple(
            s["meta"][k] for k in ("started", "commit", "model"))
        assert r["judge"] == s["judge"]["judge"]
        assert (r["median_seconds"], r["median_cost"]) == (
            s["metrics"]["median_seconds"], s["metrics"]["median_cost"])
        assert r["before"] == config.DASHBOARD_RUNS[r["id"]]
        assert r["set"] == ("later" if r["id"].startswith("desk-fresh-") else "first")
    for which in ("first", "later"):  # oldest first within each set of questions
        started = [r["started"] for r in d["runs"] if r["set"] == which]
        assert started == sorted(started) and len(started) >= 2


def test_the_dashboard_headline_gives_the_new_questions_and_the_later_run(pages):
    d = pages["dashboard"]
    later = [r for r in d["runs"] if r["set"] == "later"]
    assert d["headline"]["facts"]["new"] == str(later[0]["both"])
    assert d["headline"]["facts"]["again"] == str(later[-1]["both"])


def test_the_reader_is_shown_beside_the_keyword_baseline(pages):
    got = pages["dashboard"]["reader"]
    run = json.loads((LIVE / got["id"] / "summary.json").read_text())["results"]
    assert "held_out" in got["id"]
    for ours, theirs in (("model", "model"), ("keyword", "keyword")):
        want = run["readers"][theirs]["metrics"]["important_listed"]
        assert got[ours] == {"value": want["value"], "range": [want["low"], want["high"]]}
    assert got["headlines"] == run["labelled"]["read"]
    kept = run["filter"]["listable"]
    assert got["kept"] == {"value": kept["recall"],
                           "range": [kept["recall_low"], kept["recall_high"]]}
    important = run["filter"]["important"]
    assert got["kept_important"] == {
        "value": important["recall"],
        "range": [important["recall_low"], important["recall_high"]]}


def test_the_mistake_shown_is_real_and_passed_the_checks_in_code(pages):
    got = pages["dashboard"]["mistake"]
    folder = LIVE / got["run"]
    judge = json.loads((folder / "summary.json").read_text())["judge"]
    found = {f["id"]: f for f in judge["found"]}
    assert got["sentence"] == found[got["id"]]["sentence"]
    assert got["why"] == found[got["id"]]["why"]
    question, repeat = got["id"].rsplit(".", 1)
    score = next(s for s in json.loads((folder / "scores.json").read_text())
                 if (s["id"], str(s["repeat"])) == (question, repeat))
    assert score["passed"]
    golden = yaml.safe_load((folder / "desk_golden.yaml").read_text())
    assert got["question"] in json.dumps(golden, ensure_ascii=False)


@pytest.mark.parametrize("answer", ["fresh-exposure-1.2", "fresh-shocks-2.2", "nothing-9.1"])
def test_an_answer_that_is_not_such_a_mistake_stops_the_export(monkeypatch, answer):
    # judged sound; judged wrong but already failed by code; not in the run at all
    monkeypatch.setattr(config, "DASHBOARD_MISTAKE", (config.DASHBOARD_MISTAKE[0], answer))
    with pytest.raises(SystemExit, match="DASHBOARD_MISTAKE"):
        export.dashboard(ROOT)


def test_the_dashboard_counts_come_from_the_config_and_the_tool_registry(pages):
    from plab.desk_tools import TOOLS

    d = pages["dashboard"]
    assert d["holdings"] == len(config.LIVE_HOLDINGS) == 36
    assert d["invented"] == 16  # the count the dashboard itself shows
    assert d["tools"] == len(TOOLS)
    assert d["shock_years"] == config.LIVE_SHOCK_YEARS


def test_a_run_with_no_note_on_what_came_before_it_stops_the_export(monkeypatch):
    # A reader must see that a later run followed a change, so a new run needs its note.
    monkeypatch.setattr(config, "DASHBOARD_RUNS", {})
    with pytest.raises(SystemExit, match="DASHBOARD_RUNS"):
        export.dashboard(ROOT)


def test_the_summary_quotes_the_reading_run_as_the_journal_records_it(pages):
    news = pages["summary"]["news"]
    journal = (ROOT / "docs" / "build-journal" / "16-real-headlines.md").read_text()
    row = next(x for x in journal.splitlines() if x.startswith("| The same stories"))
    assert f"| {news['read']} | {news['could_move']} | ${news['cost']:.4f} |" in row
    assert f"{news['seconds']} s of reading" in row
    assert f"| {news['found']:,} | {news['read']} |" in journal
    assert news["date"] in journal and news["workers"] == config.READ_WORKERS


def test_the_summary_counts_every_scored_run_of_both_agents(pages):
    s = pages["summary"]
    assert s["agent_runs"] == (len(pages["evaluation"]["history"])
                               + len(pages["dashboard"]["runs"]))
    assert s["desk"] == {"tool_rounds": config.LIVE_ASK_TOOL_ROUNDS,
                         "seconds": config.LIVE_ASK_SECONDS, "retries": config.ANALYST_RETRIES}
