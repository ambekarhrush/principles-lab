"""The MCP server serves the same registry the analyst uses (P11, Step 8): same tools, same
schemas, identical results. Run in-process with the SDK's client; no subprocess."""

import json

import anyio
import pytest
from mcp import Client
from test_tools import EXAMPLE_CALLS, portfolio, reg  # noqa: F401  (shared synthetic snapshot)

from mcp_server import server


def run(registry, work):
    async def main():
        async with Client(server.build(registry)) as client:
            return await work(client)

    return anyio.run(main)


def test_lists_the_registry_tools_with_their_schemas(reg):  # noqa: F811
    async def work(client):
        return (await client.list_tools()).tools

    listed = run(reg, work)
    assert [t.name for t in listed] == reg.names()
    for tool, schema in zip(listed, reg.schemas(), strict=True):
        assert tool.description == schema["function"]["description"]
        assert tool.input_schema == schema["function"]["parameters"]


@pytest.mark.parametrize("name", list(EXAMPLE_CALLS))
def test_every_tool_gives_the_registry_result_exactly(reg, name):  # noqa: F811
    args = EXAMPLE_CALLS[name]

    async def work(client):
        return await client.call_tool(name, args)

    result = run(reg, work)
    assert not result.is_error
    assert json.loads(result.content[0].text) == reg.call(name, args)


def test_tool_errors_are_marked_and_identical(reg):  # noqa: F811
    args = {"strategy": "sixty_forty"}

    async def work(client):
        return await client.call_tool("get_attribution", args)

    result = run(reg, work)
    assert result.is_error
    out = json.loads(result.content[0].text)
    assert out == reg.call("get_attribution", args) and "benchmark" in out["error"]


def test_unknown_tool_is_an_error(reg):  # noqa: F811
    async def work(client):
        return await client.call_tool("place_trade", {})

    result = run(reg, work)
    assert result.is_error and "unknown tool" in result.content[0].text
