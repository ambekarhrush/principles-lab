"""MCP server for the analyst's tools (P11, Step 8).

Serves the same `plab.tools.Registry` the analyst calls in-process, so an MCP client (Claude
Desktop, an IDE, another agent) sees the same twelve read-only tools, the same schemas and
identical results; `tests/test_mcp_server.py` checks this. A tool error comes back with
is_error set and the registry's message, never an estimate.

Run over stdio: python -m mcp_server.server   (or: make mcp)
"""

from __future__ import annotations

import json

import anyio
import mcp.server.stdio
from mcp import types
from mcp.server.lowlevel import Server

from plab import tools


def build(registry: tools.Registry) -> Server:
    schemas = {s["function"]["name"]: s["function"] for s in registry.schemas()}

    async def list_tools(ctx, params) -> types.ListToolsResult:
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=name, description=s["description"], input_schema=s["parameters"]
                )
                for name, s in schemas.items()
            ]
        )

    async def call_tool(ctx, params) -> types.CallToolResult:
        result = registry.call(params.name, params.arguments or {})
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(result))],
            is_error="error" in result,
        )

    return Server("principles-lab", on_list_tools=list_tools, on_call_tool=call_tool)


async def serve(registry: tools.Registry) -> None:  # pragma: no cover - stdio transport
    server = build(registry)
    async with mcp.server.stdio.stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main() -> None:  # pragma: no cover
    anyio.run(serve, tools.Registry(tools.Portfolio.load()))


if __name__ == "__main__":  # pragma: no cover
    main()
