"""The morning brief (Step 11): fixed tool calls, a written brief checked like any answer (P11),
a facts-only fallback written by code, and a run log for every scheduled run. The model is
scripted and the snapshot synthetic: no network."""

import csv
import json
import re
from pathlib import Path

import pytest
import yaml
from test_analyst import Script, answer
from test_tools import portfolio  # noqa: F401 - the synthetic snapshot fixture

from agent import brief, llm
from agent.verify import verify
from plab import config, tools

ROOT = Path(__file__).resolve().parents[1]
ERP = config.BRIEF_STRATEGY


@pytest.fixture(scope="module")
def reg(portfolio):  # noqa: F811
    return tools.Registry(portfolio)


@pytest.fixture(scope="module")
def gathered(reg):
    return brief.gather(reg)


def results_of(calls):
    return {c["id"]: c["result"] for c in calls}


# --- the facts ---


def test_the_calls_cover_the_day_the_year_risk_its_change_and_the_regime(reg, gathered):
    pf = reg.portfolio
    d1, d0 = pf.days[-1], pf.days[-2]
    by_tool = [(c["id"], c["tool"]) for c in gathered]
    assert by_tool == [("T1", "get_performance"), ("T2", "get_performance"), ("T3", "get_risk"),
                       ("T4", "explain_risk_change"), ("T5", "get_regime")]
    assert all("error" not in c["result"] for c in gathered)
    day = gathered[0]["result"]["data"]
    nav = pf.results[ERP].nav
    # tools round to config.TOOL_SIGNIFICANT_DIGITS
    assert day["strategy"]["total_return"] == pytest.approx(nav[d1] / nav[d0] - 1, rel=1e-5)
    year = gathered[1]["result"]["data"]
    before = nav[nav.index < f"{d1.year}-01-01"]
    base = before.iloc[-1] if len(before) else nav.iloc[0]
    assert year["strategy"]["total_return"] == pytest.approx(nav[d1] / base - 1, rel=1e-5)
    change = gathered[3]["result"]["data"]
    assert change["date_from"] == str(pf.days[-1 - config.BRIEF_RISK_CHANGE_DAYS].date())


def test_the_facts_only_brief_passes_its_own_number_check(gathered):
    text = brief.facts_only(gathered)
    assert verify(text, results_of(gathered)) == []
    assert all("[T" in line for line in text.splitlines()[1:] if line.strip())
    assert len(text.split()) <= config.BRIEF_MAX_WORDS


# --- writing ---


def written(gathered):
    """A brief the model might write: the facts' lines, cited, under a headline."""
    lines = brief.facts_only(gathered).splitlines()[1:]
    return "**Risk was steady overnight.**\n" + "\n".join(lines)


def test_a_cited_brief_is_kept_and_the_model_sees_every_result_but_no_tools(reg, gathered):
    client = Script(answer(written(gathered)))
    out = brief.write(reg, client, gathered)
    assert out.status == "verified" and out.issues == [] and out.matched
    assert client.tools == [[]]
    prompt = client.requests[0][-1]["content"]
    for c in gathered:
        assert f'"citation": "{c["id"]}"' in prompt
    assert out.cost == pytest.approx(llm.cost(out.usage))


def test_an_unsupported_number_gets_one_retry_then_the_facts_are_published(reg, gathered):
    bad = "**Volatility jumped to 99.9% [T3].**"
    client = Script(answer(bad), answer(bad))
    out = brief.write(reg, client, gathered)
    assert len(client.requests) == 1 + config.ANALYST_RETRIES
    assert out.status == "facts_only"
    assert out.text == brief.facts_only(gathered)
    assert out.draft == bad and out.issues  # the failed draft is kept, with why it failed


def test_a_retry_that_fixes_the_brief_is_kept(reg, gathered):
    client = Script(answer("**Volatility jumped to 99.9% [T3].**"), answer(written(gathered)))
    out = brief.write(reg, client, gathered)
    assert out.status == "verified" and out.retried


def test_a_brief_over_the_word_limit_fails_its_check(gathered):
    long = written(gathered) + "\n" + "Steady. " * config.BRIEF_MAX_WORDS
    issues = brief.check(long, results_of(gathered))
    assert any("words" in i.reason for i in issues)


def test_a_model_error_still_publishes_the_facts(reg, gathered):
    class Down:
        def chat(self, messages, tools):
            raise llm.LLMError("could not reach the model API")

    out = brief.write(reg, Down(), gathered)
    assert out.status == "facts_only" and "could not reach" in out.reason


# --- the scheduled run ---


class Run:
    """Stand-ins for the data build, the snapshot's manifest and the engines."""

    def __init__(self, reg, code=0, load_error=None):
        self.reg, self.code, self.load_error = reg, code, load_error
        self.as_of = reg.portfolio.as_of

    def data_main(self, argv):
        return self.code

    def manifest(self):
        return {"snapshot_hash": self.reg.portfolio.snapshot, "as_of": self.as_of,
                "passed": self.code == 0, "excused": [], "checks_not_run": ["second_source"],
                "blocking": [] if self.code == 0 else [{"rule": "coverage", "severity": "critical",
                                                     "subject": "SPY", "detail": "gap"}]}

    def load(self, snapshot):
        if self.load_error:
            raise ValueError(self.load_error)
        return self.reg

    def go(self, folder, client):
        return brief.run(folder, client, data_main=self.data_main, manifest=self.manifest,
                         load=self.load, now="2026-12-19T11:30:00Z", trigger="schedule")


def runs(folder):
    with open(folder / "runs.csv") as fh:
        return list(csv.DictReader(fh))


def test_a_good_run_writes_the_dated_brief_and_one_log_row(tmp_path, reg, gathered):
    day = reg.portfolio.as_of
    code = Run(reg).go(tmp_path, Script(answer(written(gathered))))
    assert code == 0
    saved = json.loads((tmp_path / f"{day}.json").read_text())
    assert saved["status"] == "verified" and saved["date"] == day
    assert saved["snapshot"] == reg.portfolio.snapshot
    assert saved["data"]["checks_not_run"] == ["second_source"]
    assert (tmp_path / f"{day}.md").read_text().startswith(f"# Morning brief, {day}")
    rows = runs(tmp_path)
    assert [r["status"] for r in rows] == ["verified"] and rows[0]["brief_date"] == day
    assert rows[0]["trigger"] == "schedule"


def test_blocked_data_is_a_dated_no_brief_entry_not_a_brief_from_old_data(tmp_path, reg):
    client = Script()
    assert Run(reg, code=1).go(tmp_path, client) == 0  # the job worked; the data did not pass
    saved = json.loads((tmp_path / "2026-12-19.json").read_text())
    assert saved["status"] == "no_brief" and "coverage" in saved["reason"]
    assert client.requests == []
    assert runs(tmp_path)[0]["status"] == "no_brief"


def test_a_failed_download_is_recorded(tmp_path, reg):
    Run(reg, code=2).go(tmp_path, Script())
    assert "download" in json.loads((tmp_path / "2026-12-19.json").read_text())["reason"]


def test_engines_that_fail_their_checks_give_no_brief(tmp_path, reg):
    Run(reg, load_error="engines failed their checks: weights").go(tmp_path, Script())
    saved = json.loads((tmp_path / "2026-12-19.json").read_text())
    assert saved["status"] == "no_brief" and "engines failed" in saved["reason"]


def test_no_new_close_logs_the_run_without_a_second_brief(tmp_path, reg, gathered):
    day = reg.portfolio.as_of
    Run(reg).go(tmp_path, Script(answer(written(gathered))))
    first = (tmp_path / f"{day}.json").read_text()
    client = Script()
    assert Run(reg).go(tmp_path, client) == 0
    assert client.requests == [] and (tmp_path / f"{day}.json").read_text() == first
    assert [r["status"] for r in runs(tmp_path)] == ["verified", "no_new_data"]


def test_a_brief_over_budget_is_kept_but_fails_the_run(tmp_path, reg, gathered, monkeypatch):
    monkeypatch.setattr(config, "BRIEF_MAX_COST_USD", 0.0)
    assert Run(reg).go(tmp_path, Script(answer(written(gathered)))) == 1
    assert runs(tmp_path)[0]["status"] == "verified"
    assert "over budget" in runs(tmp_path)[0]["reason"]


# --- the workflow ---


def test_the_workflow_runs_on_schedule_with_only_the_named_secrets():
    text = (ROOT / ".github" / "workflows" / "morning-brief.yml").read_text()
    wf = yaml.safe_load(text)
    triggers = wf[True] if True in wf else wf["on"]  # YAML 1.1 reads `on` as true
    assert triggers["schedule"] == [{"cron": config.BRIEF_CRON}]
    assert "workflow_dispatch" in triggers
    assert wf["permissions"] == {"contents": "read"}
    assert wf["jobs"]["brief"]["permissions"] == {"contents": "write"}
    assert wf["jobs"]["site"]["permissions"] == {"contents": "read", "pages": "write",
                                                 "id-token": "write"}
    assert set(re.findall(r"secrets\.([A-Z_]+)", text)) == {
        "FRED_API_KEY", "PRICE_DATA_API_KEY", config.LLM_KEY_NAME}
    assert "--offline" not in text


def test_a_run_outside_the_workflow_is_logged_as_local(tmp_path, reg, monkeypatch):
    monkeypatch.delenv("GITHUB_EVENT_NAME", raising=False)
    brief.run(tmp_path, Script(), data_main=lambda argv: 2, manifest=dict, load=None,
              now="2026-12-19T11:30:00Z")
    assert runs(tmp_path)[0]["trigger"] == "local"


# --- from the Step 11 review ---


def test_a_crash_is_logged_as_an_error_and_fails_the_job(tmp_path, reg):
    def boom(argv):
        raise RuntimeError("sk-secret-should-not-be-logged")

    code = brief.run(tmp_path, Script(), data_main=boom, manifest=dict, load=None,
                     now="2026-12-19T11:30:00Z", trigger="schedule")
    assert code == 1
    row = runs(tmp_path)[0]
    assert row["status"] == "error" and row["reason"] == "RuntimeError"
    assert "sk-secret" not in (tmp_path / "runs.csv").read_text()


def test_facts_that_fail_their_own_check_give_no_brief(reg, gathered, monkeypatch):
    monkeypatch.setattr(brief, "facts_only", lambda calls: "**Facts.**\n- Volatility is 55% [T3].")
    client = Script(answer("**Wrong: 99.9% [T3].**"), answer("**Still 99.9% [T3].**"))
    out = brief.write(reg, client, gathered)
    assert out.status == "no_brief" and out.text == ""
    assert "facts-only brief also failed" in out.reason


def test_facts_only_survives_a_missing_contributor_and_a_tool_error(gathered):
    calls = json.loads(json.dumps(gathered))
    calls[2]["result"]["data"]["top_contributors"] = []
    calls[4]["result"] = {"tool": "get_regime", "inputs": {}, "error": "no month labelled"}
    text = brief.facts_only(calls)
    assert "carries the most risk" not in text and "no month labelled" in text
    assert verify(text, results_of(calls)) == []


def test_a_no_brief_entry_never_overwrites_a_brief(tmp_path, reg, gathered):
    day = reg.portfolio.as_of
    Run(reg).go(tmp_path, Script(answer(written(gathered))))
    kept = (tmp_path / f"{day}.json").read_text()
    brief.run(tmp_path, Script(), data_main=lambda argv: 2, manifest=dict, load=None,
              now=f"{day}T23:00:00Z", trigger="local")
    assert (tmp_path / f"{day}.json").read_text() == kept
    assert runs(tmp_path)[-1]["status"] == "no_brief"


def test_the_brief_records_how_many_numbers_were_traced(tmp_path, reg, gathered):
    Run(reg).go(tmp_path, Script(answer(written(gathered))))
    saved = json.loads((tmp_path / f"{reg.portfolio.as_of}.json").read_text())
    assert saved["numbers_traced"] == len(saved["matched"]) > 0
