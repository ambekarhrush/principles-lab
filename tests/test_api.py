"""Tests for the web app's Ask endpoint (P11, Step 10), with a scripted analyst: no model is
called. The endpoint must return the answer with everything the page shows (citations, tool
results, verdict, check status), refuse long questions, limit each visitor, never put the model
key or an internal error into a response, and log every answer for the token watch."""

import json

import pytest
from fastapi.testclient import TestClient

from agent import analyst, llm
from api import main
from plab import config

SECRET = "sk-test-not-a-real-key-0123456789"


def make_answer(question: str) -> analyst.Answer:
    return analyst.Answer(
        question=question,
        text="Volatility is 9.79% [T1].\n\nVerdict: answered",
        status="verified",
        issues=[],
        calls=[{"id": "T1", "tool": "get_risk", "inputs": {"strategy": "x"},
                "result": {"tool": "get_risk", "data": {"volatility": 0.0979}}}],
        model="scripted",
        snapshot_hash="abc123",
        as_of="2026-12-18",
        usage={"completion_tokens": 10},
        cost=0.001,
        seconds=0.1,
        rounds=1,
        matched=[("9.79%", "T1", "volatility")],
        verdict="answered",
    )


class Scripted:
    def __init__(self, fail: Exception | None = None):
        self.fail, self.asked = fail, []

    def ask(self, question: str) -> analyst.Answer:
        self.asked.append(question)
        if self.fail:
            raise self.fail
        return make_answer(question)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def setup(tmp_path):
    bot, clock = Scripted(), Clock()
    app = main.create_app(lambda: bot, clock=clock, log_dir=tmp_path)
    return TestClient(app), bot, clock, tmp_path


def test_an_answer_comes_back_with_what_the_page_shows(setup):
    client, bot, _, _ = setup
    got = client.post("/ask", json={"question": "How volatile is it?"})
    assert got.status_code == 200
    body = got.json()
    assert body["status"] == "verified" and body["verdict"] == "answered"
    assert body["calls"][0]["id"] == "T1" and body["calls"][0]["result"]["volatility"] == 0.0979
    assert body["matched"] == [["9.79%", "T1", "volatility"]]
    assert body["snapshot_hash"] == "abc123" and body["as_of"] == "2026-12-18"
    assert bot.asked == ["How volatile is it?"]


def test_empty_and_overlong_questions_are_refused_before_the_model(setup):
    client, bot, _, _ = setup
    assert client.post("/ask", json={"question": "   "}).status_code == 400
    long = "x" * (config.ASK_MAX_CHARS + 1)
    got = client.post("/ask", json={"question": long})
    assert got.status_code == 413 and str(config.ASK_MAX_CHARS) in got.json()["detail"]
    assert client.post("/ask", json={"question": "x" * config.ASK_MAX_CHARS}).status_code == 200
    assert len(bot.asked) == 1


def test_each_visitor_is_limited_per_window(setup):
    client, bot, clock, _ = setup
    for _ in range(config.ASK_RATE_LIMIT):
        assert client.post("/ask", json={"question": "q"}).status_code == 200
    blocked = client.post("/ask", json={"question": "q"})
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    assert len(bot.asked) == config.ASK_RATE_LIMIT
    clock.now += config.ASK_RATE_WINDOW_SECONDS + 1
    assert client.post("/ask", json={"question": "q"}).status_code == 200


def test_refused_questions_do_not_use_up_the_limit(setup):
    client, _, _, _ = setup
    for _ in range(config.ASK_RATE_LIMIT + 3):
        client.post("/ask", json={"question": ""})
    assert client.post("/ask", json={"question": "q"}).status_code == 200


@pytest.mark.parametrize("error", [llm.LLMError(f"HTTP 401: bad key {SECRET}"),
                                   RuntimeError(f"boom {SECRET}")])
def test_errors_never_reveal_the_key_or_internals(tmp_path, error):
    app = main.create_app(lambda: Scripted(fail=error), clock=Clock(), log_dir=tmp_path)
    got = TestClient(app, raise_server_exceptions=False).post("/ask", json={"question": "q"})
    assert got.status_code in (502, 500)
    assert SECRET not in got.text and "boom" not in got.text and "401" not in got.text


def test_every_answer_is_logged_for_the_token_watch(setup):
    client, _, _, folder = setup
    client.post("/ask", json={"question": "How volatile is it?"})
    logs = list(folder.glob("*.json"))
    assert len(logs) == 1
    assert json.loads(logs[0].read_text())["usage"] == {"completion_tokens": 10}


def test_health_reports_ready_without_calling_the_model(setup):
    client, bot, _, _ = setup
    got = client.get("/health")
    assert got.status_code == 200 and got.json()["ok"] is True
    assert bot.asked == []


def test_only_the_configured_origins_may_call_from_a_browser(setup):
    client, _, _, _ = setup
    allowed = config.ASK_ALLOWED_ORIGINS[0]
    ok = client.options("/ask", headers={"Origin": allowed,
                                         "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == allowed
    bad = client.options("/ask", headers={"Origin": "https://evil.example",
                                          "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_a_browser_page_can_read_when_to_retry(setup):
    """Retry-After is not a CORS-safelisted header, so the page sees it only if it is exposed."""
    client, _, _, _ = setup
    origin = {"Origin": config.ASK_ALLOWED_ORIGINS[0]}
    for _ in range(config.ASK_RATE_LIMIT):
        client.post("/ask", json={"question": "q"}, headers=origin)
    blocked = client.post("/ask", json={"question": "q"}, headers=origin)
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers.get("access-control-expose-headers", "").lower()


def test_visitors_whose_window_has_passed_are_forgotten():
    """The limiter must not grow without bound as new visitors arrive and leave."""
    clock = Clock()
    limiter = main.RateLimiter(2, 60, clock)
    for i in range(100):
        limiter.check(f"10.0.0.{i}")
    clock.now += 61
    limiter.check("10.0.1.1")
    assert set(limiter.hits) == {"10.0.1.1"}
