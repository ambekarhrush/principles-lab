"""Step D2 tests: the dashboard's endpoints stream what ran and never leak an error (P17)."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import live, main
from plab import market
from plab.data import ValidationError
from tests.test_desk import Clock, live_feed, make_desk, quotes
from tests.test_desk_agent import Model, agent_for, calls, says


def client_for(make, tmp_path):
    return TestClient(main.create_app(lambda: None, log_dir=tmp_path, make_desk=make))


@pytest.fixture
def client(tmp_path):
    return client_for(lambda: make_desk(Clock(), quotes(last={"SPY": 101.0, "GLD": 110.0})),
                      tmp_path)


def lines(response) -> list[dict]:
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines()]


def test_the_portfolio_and_the_run_that_opened_it(client):
    body = client.get("/live").json()
    assert len(body["portfolio"]["rows"]) == 36
    assert body["run"]["action"] == "Open the portfolio"


def test_an_edit_streams_its_steps_then_the_new_portfolio(client):
    sent = lines(client.post("/live/weight", json={"holding": "gold", "weight": 0.08}))
    assert [s["type"] for s in sent] == ["step"] * 14 + ["done"]  # seven steps, start and end
    done = sent[-1]
    gold = next(r for r in done["portfolio"]["rows"] if r["id"] == "gold")
    assert gold["weight"] == pytest.approx(0.08)
    body = client.get("/live").json()
    assert (body["portfolio"], body["news"]) == (done["portfolio"], done["news"])
    assert done["news"]["source"] == "sample"


def test_a_refused_edit_says_why_and_returns_the_same_portfolio(client):
    before = client.get("/live").json()["portfolio"]
    done = lines(client.post("/live/weight", json={"holding": "gold", "weight": 0.9}))[-1]
    assert done["run"]["status"] == "refused"
    assert "cash" in done["run"]["steps"][-1]["detail"]
    assert done["portfolio"] == before


def test_refresh_and_reset(client):
    assert lines(client.post("/live/refresh"))[-1]["portfolio"]["as_of"] == "2026-12-28"
    client.post("/live/weight", json={"holding": "office", "weight": 0})
    done = lines(client.post("/live/reset"))[-1]
    assert not done["portfolio"]["edited"] and done["portfolio"]["as_of"] == "2026-12-28"


def test_another_website_cannot_change_the_portfolio(client):
    elsewhere = client.post("/live/reset", headers={"Origin": "https://example.com"})
    assert elsewhere.status_code == 403
    ours = client.post("/live/reset", headers={"Origin": "http://localhost:3000"})
    assert ours.status_code == 200


def test_no_saved_data_says_what_to_run(tmp_path):
    def missing():
        raise ValidationError("no live market data yet; run `make live`")

    response = client_for(lambda: make_desk(Clock(), load=missing), tmp_path).get("/live")
    assert response.status_code == 503 and "make live" in response.json()["detail"]


def test_an_unexpected_error_is_not_sent_to_the_page(tmp_path):
    def broken():
        raise RuntimeError("token abc-secret")

    text = client_for(lambda: make_desk(Clock(), broken), tmp_path).post("/live/refresh").text
    assert "abc-secret" not in text
    assert json.loads(text.splitlines()[-1])["run"]["status"] == "failed"


def test_a_news_refresh_streams_and_is_closed_to_other_websites(tmp_path):
    def read(run):
        with run.step("Look for new files", "data") as step:
            step.detail = "1 to fetch"
        return live_feed()

    c = client_for(lambda: make_desk(Clock(), collect_news=read), tmp_path)
    assert c.post("/live/news", headers={"Origin": "https://example.com"}).status_code == 403
    sent = lines(c.post("/live/news"))
    assert sent[0]["step"]["title"] == "Look for new files"
    assert sent[-1]["news"]["source"] == "live" and sent[-1]["run"]["status"] == "ok"


# --- asking (P11, Step D5) ------------------------------------------------------------------


def asking(tmp_path, *replies):
    agent = agent_for(Model(*replies), tmp_path)
    made = main.create_app(lambda: None, log_dir=tmp_path, make_desk=lambda: make_desk(Clock()),
                           make_desk_agent=lambda: agent)
    return TestClient(made), agent


def test_a_question_streams_its_steps_then_the_answer(tmp_path):
    c, _ = asking(tmp_path, calls(("get_holdings", "{}")), says(
        "Gold is worth $6.0m [T1].\n\nVerdict: answered"))
    sent = lines(c.post("/live/ask", json={"question": " How much gold? "}))
    assert [s["type"] for s in sent] == ["step"] * 10 + ["answer"]
    assert sent[0]["action"] == "Ask: How much gold?"
    assert sent[-1]["answer"]["status"] == "verified"
    # The dashboard's own last run is untouched.
    assert c.get("/live").json()["run"]["action"] == "Open the portfolio"


def test_what_is_not_a_question_is_refused_before_the_model(tmp_path):
    c, agent = asking(tmp_path)
    assert c.post("/live/ask", json={"question": "  "}).status_code == 400
    assert c.post("/live/ask", json={"question": "x" * 501}).status_code == 413
    elsewhere = c.post("/live/ask", json={"question": "Hi"}, headers={"Origin": "https://a.com"})
    assert elsewhere.status_code == 403
    assert agent.claim()
    assert c.post("/live/ask", json={"question": "Hi"}).status_code == 409


def test_the_tools_answer_about_the_portfolio_on_screen(tmp_path):
    c, _ = asking(tmp_path)
    names = [t["function"]["name"] for t in c.get("/live/tools").json()["tools"]]
    assert "get_holdings" in names and len(names) == 9
    lines(c.post("/live/weight", json={"holding": "gold", "weight": 0.08}))
    result = c.post("/live/tools/get_holdings", json={}).json()
    assert result["portfolio_version"] == 2
    gold = next(h for h in result["data"]["holdings"] if h["name"] == "Gold")
    assert gold["weight"] == pytest.approx(0.08)
    assert "error" in c.post("/live/tools/nothing", json={}).json()
    assert c.post("/live/tools/get_holdings", json={}, headers={"Origin": "https://a.com"}
                  ).status_code == 403


def test_a_follow_up_sends_the_earlier_answers_along(tmp_path):
    model = Model(says("First.\nVerdict: yes"), says("Second.\nVerdict: yes"))
    agent = agent_for(model, tmp_path)
    c = TestClient(main.create_app(lambda: None, log_dir=tmp_path,
                                   make_desk=lambda: make_desk(Clock()),
                                   make_desk_agent=lambda: agent))
    first = lines(c.post("/live/ask", json={"question": "One?"}))[-1]["answer"]["id"]
    lines(c.post("/live/ask", json={"question": "Two?", "earlier": [first]}))
    assert "First." in model.sent[1][0][-1]["content"]


def test_the_dashboard_uses_saved_news_and_earlier_levels(monkeypatch):
    """Each has a default that switches it off, so leaving one out would go unnoticed."""
    given = {}

    def opened(**parts):
        given.update(parts)
        return SimpleNamespace(feed=SimpleNamespace(headlines=(), no_effect=()))

    monkeypatch.setattr(live.desk, "Desk", opened)
    monkeypatch.setattr(live.collect, "_embedder", lambda: None)
    monkeypatch.setattr(live.desk_tools, "title_vectors", lambda titles, embedder: None)
    live.with_news()
    assert given == {"saved_news": live.collect.saved_feed, "collect_news": live.collect.refresh,
                     "levels_in_use": market.levels_in_use}
