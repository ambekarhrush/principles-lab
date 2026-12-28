"""MCP server for the live portfolio's tools (P11, Step D5).

It holds no portfolio. Every call goes to the dashboard already running on this machine, so an
outside program sees the portfolio on screen, edits included, and gets the same result as the
dashboard's own agent. The tools are read-only.

Run over stdio, with the dashboard open (make dashboard): python -m mcp_server.live
(or: make mcp-live)
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import quote

import anyio

from mcp_server import server
from plab import config


class DashboardError(Exception):
    """The dashboard gave no usable answer. The message says why, and what to do."""


def fetch(url: str, body: dict | None = None) -> dict:
    """One JSON request: GET, or POST if there is a body."""
    request = urllib.request.Request(
        url, None if body is None else json.dumps(body).encode(),
        {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=config.HTTP_TIMEOUT_SECONDS) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as error:  # it is running, and refused
        raise DashboardError(f"the dashboard answered with an error: {_detail(error)}") from None
    except OSError:  # nothing is listening, or it did not answer in time
        raise DashboardError(f"the dashboard is not running at {config.LIVE_TOOLS_URL}. Start it "
                             "with: make dashboard") from None
    except ValueError:
        raise DashboardError("the dashboard's answer was not JSON") from None


def _detail(error: urllib.error.HTTPError) -> str:
    """The reason the dashboard gave, or only the status if it gave none."""
    try:
        return f"{error.code}, {json.load(error)['detail']}"
    except (ValueError, KeyError, TypeError):
        return str(error.code)


class LiveTools:
    """The two methods `mcp_server.server.build` needs, answered by the dashboard."""

    def __init__(self, url: str = config.LIVE_TOOLS_URL,
                 send: Callable[[str, dict | None], dict] = fetch):
        self.url, self._send = url, send

    def schemas(self) -> list[dict]:
        return self._send(self.url, None)["tools"]

    def call(self, name: str, args: dict | None) -> dict:
        """The tool's result. A dashboard closed meanwhile is a tool error, not a crash."""
        args = dict(args or {})
        try:
            return self._send(f"{self.url}/{quote(name, safe='')}", args)
        except DashboardError as error:
            return {"tool": name, "inputs": args, "error": str(error)}


def main() -> int:
    try:
        live = LiveTools()
        live.schemas()  # so a closed dashboard is reported in one line, before serving starts
    except DashboardError as error:
        print(error, file=sys.stderr)  # stdout belongs to the MCP messages
        return 1
    anyio.run(server.serve, live)  # pragma: no cover - stdio transport
    return 0  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
