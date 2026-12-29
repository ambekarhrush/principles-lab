"""The dashboard's endpoints (P17, Step D2): the portfolio, and the actions that change it.

An action answers with a stream, one JSON object a line, sent while the work happens:

    {"type": "step", ...}      a step started, or ended with its time and findings
    {"type": "done", ...}      last line: the run's record and the portfolio, changed or not
    {"type": "answer", ...}    last line for a question: the run's record and the answer, if any

A question (Step D5) runs beside the actions. It is about the screen as it was when asked, so an
edit does not wait for it. `/live/tools` offers the same read-only tools to the MCP server.

There is one portfolio per server, because this runs on the presenter's own machine (`make api`).
The public site is static and does not use it.
"""

from __future__ import annotations

import json
import queue
import threading
from collections.abc import Callable, Iterator

from fastapi import APIRouter, Body, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent import collect, desk_agent
from plab import config, desk, desk_tools, market
from plab.runlog import Emit, Refused


class Weight(BaseModel):
    holding: str
    weight: float  # a share: 0.08 is 8%; 0 removes the holding


class Question(BaseModel):
    question: str
    earlier: list[str] = []  # the ids of the answers on screen, oldest first


def _stream(work: Callable[[Emit], dict]) -> Iterator[str]:
    """Start the work on its own thread and pass each step on as soon as it is announced. It
    starts at once, not when the page reads, so what it holds is always given back."""
    lines: queue.Queue = queue.Queue()

    def run() -> None:
        try:
            lines.put(work(lines.put))
        finally:
            lines.put(None)  # whatever happened, end the response

    threading.Thread(target=run, daemon=True).start()
    return (json.dumps(line) + "\n" for line in iter(lines.get, None))


def _own_page_only(origin: str | None = Header(None)) -> None:
    """Browsers name the page that sends a request. Another website open on this machine must not
    be able to change the portfolio; a request with no origin did not come from a web page."""
    if origin is not None and origin not in config.ASK_ALLOWED_ORIGINS:
        raise HTTPException(403, "This page may not change the portfolio.")


def with_news() -> desk.Desk:
    """The dashboard as it runs: it opens on the last headlines read, and can read new ones."""
    return warm(desk.Desk(saved_news=collect.saved_feed, collect_news=collect.refresh,
                          levels_in_use=market.levels_in_use))


def warm(opened: desk.Desk) -> desk.Desk:
    """The news search needs a day of titles read first. That takes seconds, so it starts now."""
    titles = [h.headline for h in (*opened.feed.headlines, *opened.feed.no_effect)]
    threading.Thread(target=desk_tools.title_vectors, args=(titles, collect._embedder()),
                     daemon=True).start()
    return opened


def create_router(make_desk: Callable[[], desk.Desk] = with_news,
                  make_agent: Callable[[], desk_agent.DeskAgent] = desk_agent.DeskAgent,
                  ) -> APIRouter:
    router = APIRouter(prefix="/live")
    state: dict = {}
    loading = threading.Lock()
    agent = make_agent()

    def get_desk() -> desk.Desk:
        with loading:
            if "desk" not in state:
                try:
                    state["desk"] = make_desk()
                except Refused as error:
                    raise HTTPException(503, str(error)) from None
            return state["desk"]

    def answer(action: Callable[[desk.Desk, Emit], None]) -> StreamingResponse:
        d = get_desk()
        return StreamingResponse(
            _stream(lambda emit: {"type": "done", **d.perform(lambda e: action(d, e), emit)}),
            media_type="application/x-ndjson")

    @router.get("")
    def show() -> dict:
        return get_desk().latest()

    @router.post("/weight", dependencies=[Depends(_own_page_only)])
    def weight(w: Weight) -> StreamingResponse:
        return answer(lambda d, emit: d.set_weight(w.holding, w.weight, emit))

    @router.post("/reset", dependencies=[Depends(_own_page_only)])
    def reset() -> StreamingResponse:
        return answer(lambda d, emit: d.reset(emit))

    @router.post("/refresh", dependencies=[Depends(_own_page_only)])
    def refresh() -> StreamingResponse:
        return answer(lambda d, emit: d.refresh(emit))

    @router.post("/news", dependencies=[Depends(_own_page_only)])
    def news() -> StreamingResponse:
        return answer(lambda d, emit: d.refresh_news(emit))

    @router.post("/ask", dependencies=[Depends(_own_page_only)])
    def ask(q: Question) -> StreamingResponse:
        question = q.question.strip()
        if not question:
            raise HTTPException(400, "Ask a question.")
        if len(question) > config.ASK_MAX_CHARS:
            raise HTTPException(413, f"Questions are limited to {config.ASK_MAX_CHARS} characters.")
        screen = get_desk().screen
        if not agent.claim():
            raise HTTPException(409, "Another question is still being answered.")
        return StreamingResponse(
            _stream(lambda emit: {"type": "answer",
                                  **agent.ask(question, screen, emit, q.earlier)}),
            media_type="application/x-ndjson")

    def tools() -> desk_tools.DeskTools:
        return desk_tools.DeskTools(get_desk().screen, embedder=collect._embedder())

    @router.get("/tools")
    def list_tools() -> dict:
        return {"tools": tools().schemas()}

    @router.post("/tools/{name}", dependencies=[Depends(_own_page_only)])
    def use_tool(name: str, inputs: dict = Body(default={})) -> dict:  # noqa: B008
        return tools().call(name, inputs)

    return router
