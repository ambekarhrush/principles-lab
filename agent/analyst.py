"""The AI analyst (P11, Step 8): a question in, a cited answer out, every number checked.

The loop: the model sees the question and the tool schemas; each tool call it makes runs on
the registry and comes back tagged with a citation id (T1, T2, ... in call order across the
whole question). When the model answers without calling a tool, `verify` checks every number
against the tools the sentence cites. A failing answer gets one retry with the failures
listed; if it still fails it is returned flagged, never silently fixed.

Tool rounds are counted across the whole question, retry included. After the last allowed
round the model is asked once more with no tools offered, so it must answer from what it has.

Status: verified (every number traced), flagged (numbers failed the check after the retry;
if the retry gave no answer, the first answer is shown with its failures), incomplete (no
answer: the model still asked for tools when none were offered, or replied empty).

Run: python -m agent.analyst "question" ["another question" ...]
"""

from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from agent import llm
from agent.verify import Issue, trace, verify
from plab import config

PROMPT_PATH = Path(__file__).with_name("system_prompt.md")
ROOT = Path(__file__).resolve().parents[1]
ANSWERS_DIR = ROOT / "data" / config.ANSWERS_DIR
USAGE_KEYS = ("prompt_cache_hit_tokens", "prompt_cache_miss_tokens", "completion_tokens")


def system_prompt() -> str:
    return PROMPT_PATH.read_text()


VERDICT = re.compile(r"^[*_\s]*verdict[*_\s]*:[*_\s]*(?P<v>.+?)[*_.\s]*$", re.IGNORECASE)


def parse_verdict(text: str) -> str | None:
    """The verdict from the answer's last non-empty line ("Verdict: beat 60/40"), lowercased;
    None when the last line is not a verdict. Whether it is one of config.VERDICTS is for
    the caller to judge (P11)."""
    lines = [line for line in (text or "").splitlines() if line.strip()]
    m = VERDICT.match(lines[-1]) if lines else None
    return " ".join(m["v"].lower().split()) if m else None


@dataclass
class Answer:
    question: str
    text: str
    status: str  # verified | flagged | incomplete
    issues: list[Issue]
    calls: list[dict]  # {"id": "T1", "tool", "inputs", "result"}
    model: str
    snapshot_hash: str
    as_of: str
    usage: dict
    cost: float
    seconds: float
    rounds: int  # requests to the model
    tool_rounds: int = 0  # requests that ran tools
    matched: list[tuple] = field(default_factory=list)  # (number, citation, field path)
    retried: bool = False
    first_text: str = ""  # the first draft, before any retry (scored in Step 9)
    first_calls: int = 0  # tool calls made before the first draft
    first_issues: list[Issue] = field(default_factory=list)  # before the retry, if any
    verdict: str | None = None  # from the last line (P11); None if there is none


class Analyst:
    def __init__(self, registry, client):
        self.registry = registry
        self.client = client

    def ask(self, question: str) -> Answer:
        started = time.monotonic()
        state = {
            "messages": [
                {"role": "system", "content": system_prompt()},
                {"role": "user", "content": question},
            ],
            "results": {},
            "calls": [],
            "usage": dict.fromkeys(USAGE_KEYS, 0),
            "model": "",
            "rounds": 0,
            "tool_rounds": 0,
        }
        text = self._run(state)
        first_text = text or ""
        first_calls = len(state["calls"])
        issues = verify(text, state["results"], question) if text is not None else []
        first, retried = [], False
        if text is not None and issues and config.ANALYST_RETRIES > 0:
            first, retried = issues, True
            state["messages"].append({"role": "user", "content": _retry_message(issues)})
            second = self._run(state)
            if second is not None:  # else keep the first answer, flagged with its failures
                text = second
                issues = verify(text, state["results"], question)
        if text is None:
            status = "incomplete"
        else:
            status = "flagged" if issues else "verified"
        return Answer(
            question=question,
            text=text or "",
            status=status,
            issues=issues,
            calls=state["calls"],
            model=state["model"],
            snapshot_hash=self.registry.portfolio.snapshot,
            as_of=self.registry.portfolio.as_of,
            usage=state["usage"],
            cost=llm.cost(state["usage"]),
            seconds=time.monotonic() - started,
            rounds=state["rounds"],
            tool_rounds=state["tool_rounds"],
            matched=trace(text, state["results"], question) if text else [],
            retried=retried,
            first_text=first_text,
            first_calls=first_calls,
            first_issues=first,
            verdict=parse_verdict(text or ""),
        )

    def _run(self, state: dict) -> str | None:
        """Call the model until it answers without tools; None if it never does. Once the
        question has used its tool rounds, one last request offers no tools."""
        messages = state["messages"]
        while True:
            offered = state["tool_rounds"] < config.ANALYST_MAX_TOOL_ROUNDS
            reply = self.client.chat(messages, self.registry.schemas() if offered else [])
            state["rounds"] += 1
            state["model"] = reply.get("model", state["model"])
            for key in USAGE_KEYS:
                state["usage"][key] += (reply.get("usage") or {}).get(key, 0)
            message = reply["choices"][0].get("message") or {}
            tool_calls = message.get("tool_calls") or []
            # DeepSeek requires the reasoning to come back in every later request.
            messages.append({
                "role": "assistant",
                "content": message.get("content") or "",
                "reasoning_content": message.get("reasoning_content") or "",
                **({"tool_calls": tool_calls} if tool_calls else {}),
            })
            if not tool_calls:
                return message.get("content") or None
            if not offered:
                return None  # asked for tools when none were offered
            state["tool_rounds"] += 1
            for tool_call in tool_calls:
                citation = f"T{len(state['calls']) + 1}"
                result = self._call(tool_call)
                state["results"][citation] = result
                state["calls"].append({
                    "id": citation,
                    "tool": result["tool"],
                    "inputs": result["inputs"],
                    "result": result,
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.get("id", citation),
                    "content": json.dumps({"citation": citation, **result}),
                })

    def _call(self, tool_call: dict) -> dict:
        function = tool_call.get("function") or {}
        name = function.get("name", "")
        raw = function.get("arguments") or "{}"
        try:
            args = json.loads(raw)
        except json.JSONDecodeError:
            return {"tool": name, "inputs": {}, "error": f"arguments are not valid JSON: {raw}"}
        if not isinstance(args, dict):
            return {"tool": name, "inputs": {}, "error": "arguments must be a JSON object"}
        return self.registry.call(name, args)


def _retry_message(issues: list[Issue]) -> str:
    lines = [f'- "{i.number}" in "{i.sentence}": {i.reason}' for i in issues]
    return (
        "Your answer failed the number check:\n" + "\n".join(lines) + "\n\n"
        "For each, cite the tool result that gives the number in the same sentence, write "
        "it as the tool gives it, call a tool that gives it, or remove it. Do not compute "
        "numbers yourself. Reply with the full corrected answer."
    )


def save(answer: Answer, folder: Path = ANSWERS_DIR) -> Path:
    """Write the answer, every tool call and its result, and the cost as one JSON log."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", answer.question.lower()).strip("-")[:40]
    path = folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{slug}.json"
    log = asdict(answer)
    log["price_date"] = str(config.LLM_PRICE_DATE)
    path.write_text(json.dumps(log, indent=2, default=str) + "\n")
    return path


def _report(answer: Answer, path: Path) -> str:
    lines = [
        f"Q: {answer.question}",
        "",
        answer.text or "(no answer)",
        "",
        f"Status: {answer.status}" + (" (after one retry)" if answer.retried else ""),
    ]
    lines += [f"  {i.number}: {i.reason}" for i in answer.issues]
    lines += [f"  [{c['id']}] {c['tool']} {json.dumps(c['inputs'])}" for c in answer.calls]
    lines.append(
        f"Model {answer.model} · {answer.rounds} requests · {answer.seconds:.0f}s · "
        f"${answer.cost:.4f} · snapshot {answer.snapshot_hash} · log {path}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs the network
    from plab import data, tools

    questions = argv if argv is not None else sys.argv[1:]
    if not questions:
        print('usage: python -m agent.analyst "question" ["question" ...]')
        return 2
    registry = tools.Registry(tools.Portfolio.load())
    key = data.read_key(config.LLM_KEY_NAME, ROOT / ".env")
    analyst = Analyst(registry, llm.DeepSeek(key))
    for question in questions:
        try:
            answer = analyst.ask(question)
        except llm.LLMError as exc:
            print(f"Q: {question}\nModel error: {exc}\n")
            continue
        print(_report(answer, save(answer)) + "\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
