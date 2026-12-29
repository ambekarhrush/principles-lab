"""The record of a run, which is what the mechanism panel shows (P17, Step D2).

A `Run` is one action: an edit, a price refresh, later a question or a news refresh. Work is done
inside `with run.step(...)`, so a step exists only if it ran, its time is measured around the work
itself, and it is announced to `emit` when it starts and again when it ends. The panel draws
those announcements; it has no other source.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

KINDS = ("data", "maths", "check", "ai")
Emit = Callable[[dict], None]


class Refused(ValueError):
    """The action was not carried out, for a reason written to be shown to the user."""


@dataclass
class Step:
    id: int
    title: str
    kind: str  # one of KINDS
    status: str = "running"  # then ok, refused or failed
    detail: str = ""  # one line: what this step found or did
    ms: float = 0.0
    facts: list[tuple[str, str]] = field(default_factory=list)  # what went in and came out
    checks: list[dict] = field(default_factory=list)  # name, found, passed
    prompt: str = ""  # for a step that calls a model: the instructions every request carried
    exchanges: list[dict] = field(default_factory=list)  # one for each request to a model
    output: str = ""  # for a tool the model called: what it returned, as the model received it

    def fact(self, label: str, value: object) -> None:
        self.facts.append((label, str(value)))

    def check(self, name: str, found: str, passed: bool) -> None:
        self.checks.append({"name": name, "found": found, "passed": bool(passed)})

    def exchange(self, title: str, sent: str, received: str, ok: bool, note: str, ms: float,
                 tokens: int, cost: float, split: dict[str, int] | None = None) -> None:
        """One request to a model, as it was sent and answered. `note` says why it was not used.
        `split` is the same tokens by kind (agent/usage.py), None if the service gave none."""
        self.exchanges.append({"title": title, "sent": sent, "received": received, "ok": ok,
                               "note": note, "ms": ms, "tokens": tokens, "cost": cost,
                               "split": split})


class Run:
    def __init__(self, action: str, emit: Emit | None = None):
        self.action, self.steps, self.summary = action, [], ""
        self.started = datetime.now(UTC).isoformat(timespec="seconds")
        self.status = "running"
        self._emit = emit or (lambda _: None)

    @contextmanager
    def step(self, title: str, kind: str) -> Iterator[Step]:
        if kind not in KINDS:
            raise ValueError(f"unknown kind of step: {kind}")
        step = Step(len(self.steps) + 1, title, kind)
        self.steps.append(step)
        self._announce(step)
        began = time.perf_counter()
        try:
            yield step
            if step.status == "running":  # else the step marked its own check as failed
                step.status = "ok"
        except Refused as reason:
            step.status = "failed" if any(not c["passed"] for c in step.checks) else "refused"
            step.detail = str(reason)
            self.status = "refused"
            raise
        except Exception as error:
            # An unexpected message could carry a key or a path, so only its type is kept.
            step.status, step.detail, self.status = "failed", type(error).__name__, "failed"
            raise
        finally:
            step.ms = (time.perf_counter() - began) * 1000
            self._announce(step)

    def close(self) -> None:
        """Called when the action ends, however it ended: a run is never left `running`."""
        if self.status == "running":
            self.status = "failed"

    def refuse(self, reason: str) -> None:
        """Keep the reason when no step has it, because the run was refused outside every step."""
        if self.status == "running":
            self.summary, self.status = reason, "refused"

    def finish(self, summary: str) -> None:
        self.summary, self.status = summary, "ok"

    def record(self) -> dict:
        return {"action": self.action, "started": self.started, "status": self.status,
                "summary": self.summary, "ms": sum(s.ms for s in self.steps),
                "ai_calls": sum(len(s.exchanges) for s in self.steps),
                "steps": [asdict(s) for s in self.steps]}

    def _announce(self, step: Step) -> None:
        self._emit({"type": "step", "action": self.action, "started": self.started,
                    "step": asdict(step)})
