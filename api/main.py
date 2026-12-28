"""The web app's server: "Ask the portfolio" (P11, Step 10), and the dashboard (`api/live.py`).

The public pages read static JSON exported from the reports (`plab/export.py`); only a question
needs the model, and only the dashboard needs live prices, so only they need a server. It holds
the DeepSeek key, which is read from `.env` and never sent to the browser or put in a response.

Guards (P11, `plab/config.py`): a question longer than ASK_MAX_CHARS is refused; each visitor may
ask ASK_RATE_LIMIT questions per ASK_RATE_WINDOW_SECONDS, counted only for questions sent to the
model. These guard against abuse; spend itself is watched by the token watch (`make usage`),
which reads the answer logs this endpoint writes. Visitors are told apart by the connecting
address; behind a proxy, run uvicorn with --proxy-headers so that is the visitor's, not the
proxy's.

Run: `make api` (http://localhost:8000). The analyst loads the snapshot on the first question,
which takes a few seconds; `/health` answers at once.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from agent import analyst, llm
from api import live
from plab import config

log = logging.getLogger("principles_lab.api")


class Question(BaseModel):
    question: str


class RateLimiter:
    """A sliding window per visitor: at most `limit` hits in any `window` seconds."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float]):
        self.limit, self.window, self.clock = limit, window, clock
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, visitor: str) -> float:
        """Record a hit and return 0, or return the seconds to wait if over the limit."""
        now = self.clock()
        with self.lock:
            # Forget visitors whose every hit has left the window, so memory stays bounded.
            for other in [v for v, h in self.hits.items() if not h or now - h[-1] >= self.window]:
                del self.hits[other]
            hits = self.hits[visitor]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return self.window - (now - hits[0])
            hits.append(now)
            return 0.0


def default_analyst() -> analyst.Analyst:  # pragma: no cover - loads the snapshot and the key
    from plab import data, tools

    registry = tools.Registry(tools.Portfolio.load())
    key = data.read_key(config.LLM_KEY_NAME, analyst.ROOT / ".env")
    return analyst.Analyst(registry, llm.DeepSeek(key))


def _public(answer: analyst.Answer) -> dict:
    """What the page shows: the answer, its verdict and check, and each call's computed data."""
    body = asdict(answer)
    body["calls"] = [{"id": c["id"], "tool": c["tool"], "inputs": c["inputs"],
                      "result": (c.get("result") or {}).get("data"),
                      "error": (c.get("result") or {}).get("error")} for c in answer.calls]
    keep = ("question", "text", "status", "verdict", "issues", "calls", "matched",
            "snapshot_hash", "as_of", "model", "seconds", "retried")
    return {k: body[k] for k in keep}


def create_app(
    make_analyst: Callable[[], analyst.Analyst] = default_analyst,
    clock: Callable[[], float] = time.monotonic,
    log_dir: Path = analyst.ANSWERS_DIR,
    make_desk: Callable[[], live.desk.Desk] = live.with_news,
    make_desk_agent: Callable[[], live.desk_agent.DeskAgent] = live.desk_agent.DeskAgent,
) -> FastAPI:
    app = FastAPI(title="Principles Lab: Ask the portfolio", docs_url=None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=list(config.ASK_ALLOWED_ORIGINS),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                       expose_headers=["Retry-After"])
    app.include_router(live.create_router(make_desk, make_desk_agent))
    limiter = RateLimiter(config.ASK_RATE_LIMIT, config.ASK_RATE_WINDOW_SECONDS, clock)
    state: dict = {}
    loading = threading.Lock()

    def get_analyst() -> analyst.Analyst:
        with loading:
            if "analyst" not in state:
                state["analyst"] = make_analyst()
            return state["analyst"]

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "loaded": "analyst" in state}

    @app.post("/ask")
    def ask(q: Question, request: Request):
        question = q.question.strip()
        if not question:
            raise HTTPException(400, "Ask a question.")
        if len(question) > config.ASK_MAX_CHARS:
            raise HTTPException(413, f"Questions are limited to {config.ASK_MAX_CHARS} characters.")
        visitor = request.client.host if request.client else "unknown"
        wait = limiter.check(visitor)
        if wait:
            return JSONResponse(
                {"detail": f"Limit of {config.ASK_RATE_LIMIT} questions in "
                           f"{config.ASK_RATE_WINDOW_SECONDS // 60} minutes reached."},
                status_code=429, headers={"Retry-After": str(int(wait) + 1)},
            )
        try:
            answer = get_analyst().ask(question)
        except llm.LLMError:
            log.exception("model error")  # the server log keeps the (key-scrubbed) detail
            raise HTTPException(
                502, "The model could not answer just now. Try again later.") from None
        except Exception:
            log.exception("ask failed")
            raise HTTPException(500, "Something went wrong answering that question.") from None
        analyst.save(answer, log_dir)
        return _public(answer)

    return app


app = create_app()
