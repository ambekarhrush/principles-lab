"""The dashboard's server for a demo (P17, Step D7): the same one, opened on the demo pack.

Everything works as in `make dashboard`. The one difference is that when the model cannot be
reached, the agent offers the answer recorded for that question and that screen, if there is one.

Run: `make demo`, which checks the pack first.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI

from agent import desk_agent, pack
from api import live, main


def create(open_desk: Callable[[], live.desk.Desk] = pack.open_desk,
           make_agent: Callable[[], desk_agent.DeskAgent] | None = None) -> FastAPI:
    agent = make_agent or (
        lambda: desk_agent.DeskAgent(recorded=pack.Recordings().find))
    return main.create_app(make_desk=lambda: live.warm(open_desk()), make_desk_agent=agent)
