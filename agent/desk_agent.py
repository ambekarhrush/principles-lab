"""The agent on the dashboard: a question about the portfolio on screen (P11, P17, Step D5).

    hold the screen still -> ask the model -> run the tools it asks for -> give it the results
    -> check every number, sign and quote -> ask once for a correction if any failed
    -> ask once for the verdict line if it is missing

Every stage is a step of a run, sent to the page as it happens. The model has read-only tools and
sees nothing else. The other agent (`agent.analyst`) answers about the back-tested portfolios; its
published evaluation names its exact code, so this one is separate and shares only the client, the
verdict line and the parts of the number check that suit both.
"""

from __future__ import annotations

import json
import logging
import math
import queue
import re
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

from agent import cite, collect, llm
from agent.analyst import USAGE_KEYS, VERDICT, parse_verdict
from agent.usage import split
from agent.verify import MARKER
from plab import config, data, desk_tools
from plab.desk import Screen
from plab.runlog import Emit, Refused, Run

PROMPT = Path(__file__).with_name("desk_prompt.md")
ANSWERS = data.DATA_DIR / config.LIVE_DIR / config.ANSWERS_DIR  # git-ignored: holds headlines
# The space between a finished sentence and a verdict at the very end of the answer.
SAME_LINE = re.compile(r"(?<=[.!?\])\"”*])[ \t]+(?=\**verdict\**:\**\s*(?:"
                       + "|".join(config.LIVE_ASK_VERDICTS) + r")[*.\s]*\Z)", re.IGNORECASE)
# The answer stands as it is. Only its missing last line is asked for (P11).
NO_VERDICT = ("Your answer has no verdict line. The answer stands; do not repeat or change it. "
              "Reply with that one line only, for the answer you just gave:\n"
              "- `Verdict: yes` or `Verdict: no` if the question asks yes or no\n"
              "- `Verdict: declined` if you declined\n"
              "- `Verdict: tool error` if a tool refused what was asked and you report that\n"
              "- `Verdict: answered` otherwise")
log = logging.getLogger("principles_lab.desk_agent")


class Unreachable(Refused):
    """The model could not be reached, returned an error or did not answer in time."""


class Client(Protocol):
    def chat(self, messages: list[dict], tools: list[dict]) -> dict: ...


@dataclass(frozen=True)
class Answer:
    id: str
    question: str
    text: str  # without its verdict line
    status: str  # verified, or flagged when a number still fails after the correction
    verdict: str | None
    numbers: list[dict]  # text, citation, source: what each number matched
    repeated: list[str]  # numbers that only repeat the question: nothing confirms them
    issues: list[dict]  # number, sentence, reason
    calls: list[dict]  # id, tool, inputs, error; the results are in the run's steps
    version: int  # the portfolio it is about
    news_as_of: str  # and the headlines
    as_of: str
    model: str
    seconds: float
    tokens: int
    cost: float
    retried: bool


@dataclass
class _Talk:
    """One question while it is being answered."""

    run: Run
    tools: desk_tools.DeskTools
    messages: list[dict]
    prompt: str
    new: int = 0  # messages the model has already been sent, or wrote itself
    results: dict[str, dict] = field(default_factory=dict)
    calls: list[dict] = field(default_factory=list)
    requests: int = 0
    seconds: float = config.LIVE_ASK_SECONDS  # for the whole question
    until: float = math.inf  # on the clock of time.monotonic
    rounds: int = 0
    model: str = ""
    tokens: int = 0
    cost: float = 0.0


def _client() -> llm.DeepSeek:  # pragma: no cover - reads the key
    try:
        return llm.DeepSeek(data.read_key(config.LLM_KEY_NAME))
    except data.DownloadError as error:
        raise Refused(str(error)) from None


class DeskAgent:
    """Answers one question at a time, and remembers the last few for follow-up questions."""

    def __init__(self, client: Callable[[], Client] = _client, docs=None,
                 embedder: Callable | None = None, folder: Path = ANSWERS,
                 seconds: float = config.LIVE_ASK_SECONDS,
                 recorded: Callable[[str, Screen], dict | None] = lambda question, screen: None):
        self._client, self._docs, self._folder = client, docs, folder
        self._embedder = embedder or collect._embedder  # the one that also filters the news
        self._seconds = seconds
        self._recorded = recorded  # an answer kept for when the model cannot be reached (P17)
        self._kept: OrderedDict[str, Answer] = OrderedDict()
        self._busy = threading.Lock()

    def claim(self) -> bool:
        """Take the one place for a question; False if another is being answered. Whoever claims
        it must call `ask`, which gives it back."""
        return self._busy.acquire(blocking=False)

    def ask(self, question: str, screen: Screen, emit: Emit | None = None,
            earlier: Sequence[str] = ()) -> dict:
        """Answer one question. Returns the run's record and the answer, None if there is none.
        If the model could not be reached, also the recorded answer that fits, if there is one."""
        run, answer, recorded = Run(f"Ask: {question}", emit), None, None
        try:
            answer = self._answer(run, question, screen, earlier)
        except Refused as reason:
            run.refuse(str(reason))
            if isinstance(reason, Unreachable):
                recorded = self._recorded(question, screen)
                if recorded:  # so that a follow-up question knows what was said
                    self._keep(Answer(**recorded["answer"]))
        except Exception:
            log.exception("the question failed")  # the detail stays in the server's log
        finally:
            run.close()
            self._busy.release()
        return {"run": run.record(), "answer": asdict(answer) if answer else None,
                "recorded": recorded}

    def _answer(self, run: Run, question: str, screen: Screen, earlier: Sequence[str]) -> Answer:
        began = time.monotonic()
        with run.step("Hold the screen still", "data") as step:
            tools = desk_tools.DeskTools(screen, self._docs, self._embedder())
            before = [self._kept[i] for i in earlier if i in self._kept][-config.LIVE_ASK_HISTORY:]
            step.detail = "The answer is about this portfolio, whatever is edited meanwhile"
            step.fact("Portfolio version", screen.version)
            step.fact("Holdings", len(screen.book.rows))
            step.fact("Portfolio value", f"${screen.book.total:,.0f}")
            step.fact("Prices as of", screen.market.day)
            step.fact("Ranked headlines", len(screen.news.shown()))
            step.fact("Earlier questions sent along", len(before))
        prompt = PROMPT.read_text()
        talk = _Talk(run, tools, [{"role": "system", "content": prompt},
                                  {"role": "user", "content": _asked(question, before, screen)}],
                     f"{prompt}\n\n# Tools offered\n\n{json.dumps(tools.schemas(), indent=1)}", 1,
                     seconds=self._seconds, until=began + self._seconds)
        client = self._client()
        first = self._talk(talk, client, "Ask the model")
        if not first or not _without_verdict(first):
            raise Refused("the model gave no answer, so there is nothing to show")
        text = first
        claims = _check(talk, "Check the numbers and quotes", text, question)
        retried = any(not c.passed for c in claims) and config.ANALYST_RETRIES > 0
        if retried:
            talk.messages.append({"role": "user", "content": _correction(claims)})
            second = self._after(talk, lambda: self._talk(talk, client, "Ask for a correction"))
            if second and _without_verdict(second):  # else the first draft is shown, flagged
                text = second
                claims = _check(talk, "Check the correction", text, question)
        verdict = _verdict(text) or self._missing_verdict(talk, client, text)
        if tools._docs is not None:  # read from disk on the first search, then kept
            self._docs = (tools._docs, None)
        failed = [c for c in claims if not c.passed]
        answer = Answer(
            id=uuid.uuid4().hex[:12], question=question, text=_without_verdict(text),
            status="flagged" if failed else "verified", verdict=verdict,
            numbers=[{"text": c.text, "citation": c.citation, "source": c.source}
                     for c in claims if c.passed and not c.repeated],
            repeated=[c.text for c in claims if c.repeated],
            issues=[{"number": c.text, "sentence": c.sentence, "reason": c.reason}
                    for c in failed],
            calls=talk.calls, version=screen.version, news_as_of=screen.news.as_of.isoformat(),
            as_of=str(screen.market.day), model=talk.model, seconds=time.monotonic() - began,
            tokens=talk.tokens, cost=talk.cost, retried=retried)
        self._keep(answer)
        run.finish(_outcome(claims, retried))
        self._save(answer, run)
        return answer

    def _keep(self, answer: Answer) -> None:
        """Remember it for follow-up questions, and forget the oldest."""
        self._kept[answer.id] = answer
        while len(self._kept) > config.LIVE_ASK_KEPT:
            self._kept.popitem(last=False)

    def _missing_verdict(self, talk: _Talk, client: Client, text: str) -> str | None:
        """The verdict of an answer that came without one, asked for on its own. Not asked if the
        model's last word is not the answer shown, which is so after a correction that failed."""
        last = talk.messages[-1]
        if last["role"] != "assistant" or last["content"].strip() != text:
            return None
        # A checked answer is waiting, so this gets a few seconds and not all that are left.
        talk.seconds = config.LIVE_ASK_VERDICT_SECONDS
        talk.until = min(talk.until, time.monotonic() + talk.seconds)
        for _ in range(config.LIVE_ASK_VERDICT_RETRIES):
            talk.messages.append({"role": "user", "content": NO_VERDICT})
            reply = self._after(talk, lambda: _request(talk, client, "Ask for the verdict", False))
            if reply is None:
                return None
            if verdict := _lone_verdict(reply):
                return verdict
        return None

    @staticmethod
    def _after(talk: _Talk, request: Callable):
        """What a request made after there is an answer returns; None if it failed."""
        try:
            return request()
        except Exception as error:  # an answer is already there, so nothing here may lose it
            if not isinstance(error, Refused):
                log.exception("a request after the answer failed")
            talk.run.status = "running"  # the step says it failed; the question goes on
            return None

    def _talk(self, talk: _Talk, client: Client, title: str) -> str | None:
        """Let the model call tools until it answers. After the last round it is offered none."""
        while True:
            offered = talk.rounds < config.LIVE_ASK_TOOL_ROUNDS
            message = _request(talk, client, title, offered)
            calls = message.get("tool_calls") or []
            if not calls:
                return (message.get("content") or "").strip() or None
            if not offered:
                return None
            talk.rounds += 1
            for call in calls:
                _use(talk, call)
            title = "Give the model the results"

    def _save(self, answer: Answer, run: Run) -> None:
        """Keep the answer and its whole run, for the evaluation. Failing to is not the user's
        problem."""
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            name = re.sub(r"[^0-9]", "", run.started)[:14]
            path = self._folder / f"{name}-{answer.id}.json"
            path.write_text(json.dumps({"answer": asdict(answer), "run": run.record()}, indent=1))
        except OSError:
            log.exception("the answer could not be saved")


def _asked(question: str, before: list[Answer], screen: Screen) -> str:
    """The question, after any earlier ones. Their citations are removed: those tools are gone,
    so a number has to be looked up again."""
    if not before:
        return question
    said = []
    for a in before:
        old = "" if a.version == screen.version else " (about an earlier version of the portfolio)"
        said.append(f"Question: {a.question}\nAnswer{old}: {re.sub(rf' ?{MARKER}', '', a.text)}")
    return ("Earlier in this conversation, for context only. Look every number up again.\n\n"
            + "\n\n".join(said) + f"\n\nThe question now: {question}")


def _reply(talk: _Talk, client: Client, offered: list[dict]) -> dict:
    """The model's reply, or `queue.Empty` once the question's time is up. The wait is timed here
    because a slow connection can stay open, and then its own time limit starts again and again."""
    got: queue.SimpleQueue = queue.SimpleQueue()
    messages = list(talk.messages)

    def send() -> None:
        try:
            got.put(client.chat(messages, offered))
        except Exception as error:
            got.put(error)

    threading.Thread(target=send, daemon=True).start()
    reply = got.get(timeout=max(talk.until - time.monotonic(), 0.0))
    if isinstance(reply, Exception):
        raise reply
    return reply


def _request(talk: _Talk, client: Client, title: str, offered: bool) -> dict:
    """One request to the model, recorded as it was sent and answered."""
    with talk.run.step(title, "ai") as step:
        step.prompt = talk.prompt
        late = f"the model did not answer within {talk.seconds:g} seconds"
        if time.monotonic() >= talk.until:  # the tools used up the time: do not pay for a reply
            raise Unreachable(late)
        talk.requests += 1
        name, sent = f"Request {talk.requests}", _sent(talk.messages[talk.new:])
        began = time.perf_counter()
        try:
            reply = _reply(talk, client, talk.tools.schemas() if offered else [])
        except llm.LLMError as error:
            log.warning("model error: %s", error)  # the key is already removed from it
            step.exchange(name, sent, "", False, "the request failed; its cost is not known",
                          (time.perf_counter() - began) * 1000, 0, 0.0)
            raise Unreachable("the model could not be reached; try again in a moment") from None
        except queue.Empty:
            step.exchange(name, sent, "", False, "no reply in time; its cost is not known",
                          (time.perf_counter() - began) * 1000, 0, 0.0)
            raise Unreachable(late) from None
        ms = (time.perf_counter() - began) * 1000
        choice, usage = reply["choices"][0], reply.get("usage") or {}
        message = choice.get("message") or {}
        calls = message.get("tool_calls") or []
        content = message.get("content") or ""
        cut = choice.get("finish_reason") == "length"
        tokens = sum(usage.get(k, 0) for k in USAGE_KEYS)
        talk.model, talk.tokens = reply.get("model", talk.model), talk.tokens + tokens
        talk.cost += llm.cost(usage)
        note = ("cut off at the length limit" if cut else
                "asked for tools when none were offered" if calls and not offered else
                "" if calls or content.strip() else "empty")
        step.exchange(name, sent, _received(content, calls), not note, note, ms, tokens,
                      llm.cost(usage), split(usage))
        names = [(c.get("function") or {}).get("name", "?") for c in calls]
        step.detail = (f"It asked for {', '.join(names)}" if calls else
                       note.capitalize() if note else "It answered")
        step.fact("Model", talk.model)
        step.fact("Tools it could call", len(talk.tools.names()) if offered else "none")
        thinking = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        if thinking:
            step.fact("Tokens spent thinking, not shown", f"{thinking:,}")
        if cut:
            raise Refused("the model's answer was cut off at the length limit")
        # DeepSeek needs the reasoning back in later requests. It is not shown: it is not a
        # reliable account of how the answer came about.
        talk.messages.append({"role": "assistant", "content": content,
                              "reasoning_content": message.get("reasoning_content") or "",
                              **({"tool_calls": calls} if calls else {})})
        talk.new = len(talk.messages)
    return message


def _sent(messages: list[dict]) -> str:
    """What this request added, in words: the question or correction, or the results by name."""
    parts = [m["content"] if m["role"] == "user" else
             f"Result {json.loads(m['content'])['citation']}: {len(m['content']):,} characters, "
             "shown in full in its own step" for m in messages]
    return "\n".join(parts)


def _received(content: str, calls: list[dict]) -> str:
    if not calls:
        return content
    asked = [{"tool": (c.get("function") or {}).get("name", ""),
              "arguments": (c.get("function") or {}).get("arguments", "")} for c in calls]
    return json.dumps({"tool_calls": asked, **({"content": content} if content else {})},
                      ensure_ascii=False)


def _use(talk: _Talk, call: dict) -> None:
    """Run one tool the model asked for and hand the result back with its citation."""
    function = call.get("function") or {}
    name, citation = str(function.get("name", "")), f"T{len(talk.calls) + 1}"
    kind = "maths" if name == "shock_portfolio" else "data"
    with talk.run.step(f"{citation} · {name}", kind) as step:
        inputs, problem = _arguments(function.get("arguments"))
        try:
            result = ({"tool": name, "inputs": {}, "error": problem} if problem
                      else talk.tools.call(name, inputs))
        except Exception:
            log.exception("tool %s failed", name)
            result = {"tool": name, "inputs": inputs, "error": "the tool failed"}
        error = result.get("error")
        step.output = json.dumps({"citation": citation, **result}, ensure_ascii=False)
        for key, value in inputs.items():
            step.fact(key.replace("_", " ").capitalize(), value)
        step.fact("Returned", f"{len(step.output):,} characters")
        step.detail = error or ", ".join(f"{k} {v}" for k, v in inputs.items()) or "no arguments"
        if error:
            step.status = "failed"
    talk.results[citation] = result
    talk.calls.append({"id": citation, "tool": name, "inputs": inputs, "error": error})
    talk.messages.append({"role": "tool", "tool_call_id": call.get("id", citation),
                          "content": step.output})


def _arguments(raw) -> tuple[dict, str]:
    try:
        inputs = json.loads(raw or "{}")
    except (TypeError, ValueError, RecursionError):
        return {}, "the arguments are not valid JSON"
    return (inputs, "") if isinstance(inputs, dict) else ({}, "the arguments must be an object")


def _check(talk: _Talk, title: str, text: str, question: str) -> list[cite.Claim]:
    with talk.run.step(title, "check") as step:
        claims = cite.check(_without_verdict(text), talk.results, question, desk_tools.SIGNED,
                            desk_tools.OUTSIDE)
        for c in claims:
            if not c.repeated:
                step.check(f"{c.text} = {c.source} [{c.citation}]" if c.passed else c.text,
                           f"the tool gave {c.value}" if c.passed else c.reason, c.passed)
        repeated = [c.text for c in claims if c.repeated]
        if repeated:
            step.fact("Only repeated from the question, not checked", ", ".join(repeated))
        step.detail = _outcome(claims, False)
        if not all(c.passed for c in claims):
            step.status = "failed"
    return claims


def _outcome(claims: list[cite.Claim], retried: bool) -> str:
    checked = [c for c in claims if not c.repeated]
    failed = sum(not c.passed for c in checked)
    if not checked:
        text = "The check found no numbers in the answer"
    elif failed:
        text = f"{failed} of {len(checked)} numbers and quotes could not be matched"
    else:
        text = f"{len(checked)} of {len(checked)} numbers and quotes match their source"
    return text + (", after one correction" if retried else "")


def _correction(claims: list[cite.Claim]) -> str:
    lines = [f'- {c.text} in "{c.sentence}": {c.reason}' for c in claims if not c.passed]
    return ("Your answer failed the check:\n" + "\n".join(lines) + "\n\nFor each one, cite the "
            "result that gives it in the same sentence, write it as the tool gives it with its "
            "sign, quote word for word, call a tool that gives it, or leave it out. Do not "
            "calculate. Reply with the whole corrected answer, and end it with its verdict line.")


def _own_line(text: str) -> str:
    """The answer with its verdict on a line of its own, if the model wrote it after a sentence."""
    return SAME_LINE.sub("\n", text.strip())


def _verdict(text: str) -> str | None:
    verdict = parse_verdict(_own_line(text))
    return verdict if verdict in config.LIVE_ASK_VERDICTS else None


def _lone_verdict(reply: dict) -> str | None:
    """The verdict in a reply that is that one line and nothing else. With more around it, it may
    belong to an answer the model has changed. The list mark and quotes of the request may stay."""
    lines = (reply.get("content") or "").strip().splitlines()
    if reply.get("tool_calls") or len(lines) != 1:
        return None
    return _verdict(lines[0].replace("`", "").removeprefix("- "))


def _without_verdict(text: str) -> str:
    """The answer without its last line, if that is the verdict: it is for code, not the reader."""
    lines = _own_line(text).splitlines()
    return "\n".join(lines[:-1] if lines and VERDICT.match(lines[-1]) else lines).strip()
