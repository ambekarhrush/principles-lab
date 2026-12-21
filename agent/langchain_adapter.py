"""The analyst's tools for LangChain and LangGraph agents (optional; Step 12).

`as_langchain_tools(registry, log)` wraps every tool in the registry as a LangChain
`StructuredTool` with the registry's own JSON schema and description, so a LangChain or
LangGraph agent sees exactly what the analyst and the MCP server see. Each call is recorded in a
`CallLog` under a citation id (T1, T2, ... in call order) and the id is returned with the result.

Why the project's own loop stays the default: LangChain runs tools, but nothing in it checks the
final answer's numbers against the tool results before the answer is shown. P11 makes that
check the point of the analyst. `CallLog.verify(answer)` runs the same check
(`agent.verify.verify`) on a LangChain agent's answer, so swapping the orchestration does not
drop the guarantee: an answer with an issue is retried or shown flagged, as in `agent.analyst`.

Install with the `langchain` extra: pip install -e ".[langchain]".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from langchain_core.tools import StructuredTool

from agent import verify as number_check
from plab.tools import Registry


@dataclass
class CallLog:
    """Tool results by citation id, in call order."""

    results: dict[str, dict] = field(default_factory=dict)

    def record(self, result: dict) -> str:
        cid = f"T{len(self.results) + 1}"
        self.results[cid] = result
        return cid

    def verify(self, answer: str, question: str = "") -> list[number_check.Issue]:
        """The analyst's number check (P11) on an answer that cites this log's ids."""
        return number_check.verify(answer, self.results, question)


def as_langchain_tools(registry: Registry, log: CallLog) -> list[StructuredTool]:
    def make(name: str, schema: dict) -> StructuredTool:
        def run(**kwargs) -> dict:
            result = registry.call(name, kwargs)  # errors come back as data, never raised
            return {**result, "citation": log.record(result)}

        return StructuredTool.from_function(
            func=run, name=name, description=schema["description"],
            args_schema=schema["parameters"],
        )

    return [make(s["function"]["name"], s["function"]) for s in registry.schemas()]
