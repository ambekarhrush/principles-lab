"""The dashboard's endpoints (P17, Step D2): the portfolio, and the actions that change it.

An action answers with a stream, one JSON object a line, sent while the work happens:

    {"type": "step", ...}      a step started, or ended with its time and findings
    {"type": "done", ...}      last line: the run's record and the portfolio, changed or not

There is one portfolio per server, because this runs on the presenter's own machine (`make api`).
The public site is static and does not use it.
"""

from __future__ import annotations

import json
import queue
import threading
from collections.abc import Callable, Iterator

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent import collect
from plab import config, desk
from plab.runlog import Emit, Refused


class Weight(BaseModel):
    holding: str
    weight: float  # a share: 0.08 is 8%; 0 removes the holding


def _stream(d: desk.Desk, action: Callable[[Emit], None]) -> Iterator[str]:
    """Run the action on its own thread and pass each step on as soon as it is announced."""
    lines: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            lines.put({"type": "done", **d.perform(action, lines.put)})
        finally:
            lines.put(None)  # whatever happened, end the response

    threading.Thread(target=work, daemon=True).start()
    while (line := lines.get()) is not None:
        yield json.dumps(line) + "\n"


def _own_page_only(origin: str | None = Header(None)) -> None:
    """Browsers name the page that sends a request. Another website open on this machine must not
    be able to change the portfolio; a request with no origin did not come from a web page."""
    if origin is not None and origin not in config.ASK_ALLOWED_ORIGINS:
        raise HTTPException(403, "This page may not change the portfolio.")


def with_news() -> desk.Desk:
    """The dashboard as it runs: it opens on the last headlines read, and can read new ones."""
    return desk.Desk(saved_news=collect.saved_feed, collect_news=collect.refresh)


def create_router(make_desk: Callable[[], desk.Desk] = with_news) -> APIRouter:
    router = APIRouter(prefix="/live")
    state: dict = {}
    loading = threading.Lock()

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
        return StreamingResponse(_stream(d, lambda emit: action(d, emit)),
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

    return router
