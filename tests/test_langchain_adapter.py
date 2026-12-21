"""The optional LangChain adapter (P11, Step 12): the registry's twelve tools as LangChain
tools, with the same schemas and results, and the number check carried over through a call log,
so a LangChain or LangGraph agent's answer can be held to the same rule as the analyst's."""

import pytest
from test_tools import EXAMPLE_CALLS, portfolio, reg  # noqa: F401  (shared synthetic snapshot)

pytest.importorskip("langchain_core")

from agent import langchain_adapter  # noqa: E402


def test_every_registry_tool_becomes_a_langchain_tool_with_the_same_schema(reg):  # noqa: F811
    log = langchain_adapter.CallLog()
    lc = langchain_adapter.as_langchain_tools(reg, log)
    assert [t.name for t in lc] == reg.names()
    for tool, schema in zip(lc, reg.schemas(), strict=True):
        assert tool.description == schema["function"]["description"]
        assert tool.args == schema["function"]["parameters"]["properties"]


@pytest.mark.parametrize("name", list(EXAMPLE_CALLS))
def test_invoking_returns_the_registry_result_with_a_citation_id(reg, name):  # noqa: F811
    log = langchain_adapter.CallLog()
    tool = {t.name: t for t in langchain_adapter.as_langchain_tools(reg, log)}[name]
    out = tool.invoke(EXAMPLE_CALLS[name])
    assert out["citation"] == "T1"
    assert {k: v for k, v in out.items() if k != "citation"} == reg.call(name, EXAMPLE_CALLS[name])
    assert list(log.results) == ["T1"]


def test_a_tool_error_is_returned_as_data_not_raised(reg):  # noqa: F811
    log = langchain_adapter.CallLog()
    tool = {t.name: t for t in langchain_adapter.as_langchain_tools(reg, log)}["get_attribution"]
    out = tool.invoke({"strategy": "sixty_forty"})
    assert "error" in out and out["citation"] == "T1"


def test_the_call_log_applies_the_analysts_number_check(reg):  # noqa: F811
    log = langchain_adapter.CallLog()
    tools = {t.name: t for t in langchain_adapter.as_langchain_tools(reg, log)}
    out = tools["get_performance"].invoke({"strategy": "environment_risk_parity"})
    vol = out["data"]["strategy"]["volatility"] * 100
    assert log.verify(f"Volatility was {vol:.2f}% [T1].") == []
    issues = log.verify(f"Volatility was {vol + 5:.2f}% [T1].")
    assert issues and issues[0].reason == "not in cited tools"
    assert log.verify("Volatility was 12.34%.")[0].reason == "uncited"
