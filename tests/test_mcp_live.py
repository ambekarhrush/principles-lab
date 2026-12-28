"""Step D5 tests: the live tools over MCP. The server only forwards, so a stand-in dashboard that
answers from `DeskTools` must give a client the very same results. No request leaves the test."""

import io
import json
import urllib.error
import urllib.request

import pytest

from mcp_server import live
from plab import config
from plab.desk_tools import DeskTools
from tests.test_desk import Clock, make_desk
from tests.test_mcp_server import run


@pytest.fixture
def registry():
    return DeskTools(make_desk(Clock()).screen)


@pytest.fixture
def dashboard(registry, monkeypatch):
    """The two endpoints of api/live.py, in place of the network. Returns the requests seen."""
    seen = []

    def answer(request, timeout):
        assert timeout == config.HTTP_TIMEOUT_SECONDS
        seen.append((request.get_method(), request.full_url))
        if request.get_method() == "GET":
            return io.BytesIO(json.dumps({"tools": registry.schemas()}).encode())
        name = request.full_url.removeprefix(config.LIVE_TOOLS_URL + "/")
        return io.BytesIO(json.dumps(registry.call(name, json.loads(request.data))).encode())

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    return seen


def fail_with(monkeypatch, error):
    def answer(request, timeout):
        raise error

    monkeypatch.setattr(urllib.request, "urlopen", answer)


def http_error(body, code=503):
    return urllib.error.HTTPError(config.LIVE_TOOLS_URL, code, "", {}, io.BytesIO(body))


def test_a_client_sees_the_dashboards_tools(registry, dashboard):
    async def work(client):
        return (await client.list_tools()).tools

    listed = run(live.LiveTools(), work)
    assert [t.name for t in listed] == registry.names()
    assert listed[1].input_schema == registry.parameters("get_valuation")


@pytest.mark.parametrize(("name", "args", "wrong"), [
    ("get_valuation", {"holding": "Gold"}, False),
    ("get_exposure", {}, False),
    ("get_valuation", {"holding": "Tulips"}, True),
])
def test_a_call_gives_the_dashboards_result_exactly(registry, dashboard, name, args, wrong):
    async def work(client):
        return await client.call_tool(name, args)

    result = run(live.LiveTools(), work)
    assert json.loads(result.content[0].text) == registry.call(name, args)
    assert bool(result.is_error) is wrong
    assert dashboard[-1] == ("POST", f"{config.LIVE_TOOLS_URL}/{name}")


def test_a_tool_name_cannot_reach_another_address(monkeypatch):
    seen = []
    tools = live.LiveTools("http://here/tools", lambda url, body: seen.append(url) or {})
    tools.call("../weight?x=1", None)
    assert seen == ["http://here/tools/..%2Fweight%3Fx%3D1"]


def test_a_closed_dashboard_is_said_clearly(monkeypatch, capsys):
    fail_with(monkeypatch, urllib.error.URLError("refused"))
    assert live.main() == 1
    out = capsys.readouterr()
    assert "not running" in out.err and "make dashboard" in out.err and not out.out
    result = live.LiveTools().call("get_exposure", {})
    assert result["tool"] == "get_exposure" and "not running" in result["error"]


@pytest.mark.parametrize(("body", "said"), [
    (b'{"detail": "no saved market data"}', "503, no saved market data"),
    (b"<html>", "503"), (b"[]", "503"),
])
def test_the_dashboards_own_reason_is_passed_on(monkeypatch, body, said):
    fail_with(monkeypatch, http_error(body))
    assert live.LiveTools().call("get_exposure", {})["error"].endswith(said)


def test_an_answer_that_is_not_json_is_an_error(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: io.BytesIO(b"<html>"))
    assert "not JSON" in live.LiveTools().call("get_exposure", {})["error"]
