"""Step D2 tests: the dashboard's endpoints stream what ran and never leak an error (P17)."""

import json

import pytest
from fastapi.testclient import TestClient

from api import main
from plab.data import ValidationError
from tests.test_desk import Clock, live_feed, make_desk, quotes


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
