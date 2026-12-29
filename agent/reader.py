"""One headline, one request, one record that code checks (P14, P16, Step D4).

The request holds the rulebook (`reading_rules.md`) and one headline. It has no tools and no
portfolio. The reply must be one JSON record; code checks every field against fixed lists, and
the quoted words against the headline. A record that breaks a rule is asked for once more, with
the reason. After that the story is set aside.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agent import llm
from agent.usage import split
from plab import config, news
from plab.ranking import Headline, Reading, check_reading
from plab.shocks import Driver

RULES = Path(__file__).with_name("reading_rules.md")
FIELDS = {"reason", "quote", "severity", "drivers"}
SETTING = "thinking on"  # shown on the page, and part of the version below
log = logging.getLogger("principles_lab.reader")


class Client(Protocol):
    def record(self, messages: list[dict]) -> dict: ...


@dataclass(frozen=True)
class Try:
    """One request, as it was sent and answered."""

    sent: str
    received: str
    ok: bool
    note: str  # why the record was not used
    ms: float
    tokens: int
    cost: float
    split: dict[str, int] | None = None  # the tokens by kind (agent/usage.py)


@dataclass(frozen=True)
class Read:
    reading: Reading | None
    tries: tuple[Try, ...]
    reason: str = ""  # why there is no reading
    failed: bool = False  # the request itself failed, so the story can be tried again later


class ThinkingDeepSeek(llm.DeepSeek):
    """DeepSeek asked for a record with thinking on. It scored better than without on the
    development headlines (P14, change log 0.33).

    Thinking counts towards the length of a reply, so the limits are those `chat` already uses
    with thinking. No temperature is sent, as in `chat`: it is for replies without thinking."""

    def record(self, messages: list[dict]) -> dict:
        return self._send({
            "model": config.LLM_MODEL,
            "messages": messages,
            "max_tokens": config.LLM_MAX_TOKENS,
            "reasoning_effort": config.LLM_REASONING_EFFORT,
            "thinking": {"type": "enabled"},
            "response_format": {"type": "json_object"},
            "stream": False,
        }, config.LLM_TIMEOUT_SECONDS)


def rulebook() -> str:
    return RULES.read_text()


def version() -> str:
    """Changes with the rules, the model or its setting, so a record made under older ones is not
    reused."""
    made_by = f"{config.LLM_MODEL}, {SETTING}\n{rulebook()}"
    return hashlib.sha256(made_by.encode()).hexdigest()[:12]


def read(client: Client, title: str) -> Read:
    messages = [{"role": "system", "content": rulebook()},
                {"role": "user", "content": json.dumps({"headline": title}, ensure_ascii=False)}]
    tries: list[Try] = []
    for _ in range(1 + config.READ_RETRIES):
        sent, began = messages[-1]["content"], time.perf_counter()
        try:
            reply = client.record(messages)
        except llm.LLMError:
            # The detail can quote the service's own reply, so it does not go to the page.
            note = "the request to the model failed"
            tries.append(Try(sent, "", False, note, _since(began), 0, 0.0))
            return Read(None, tuple(tries), note, failed=True)
        ms = _since(began)
        try:
            text, tokens, cost, kinds = _contents(reply)
        except (AttributeError, IndexError, KeyError, TypeError):
            note = "the model's reply did not have the expected shape"
            tries.append(Try(sent, "", False, note, ms, 0, 0.0))
            return Read(None, tuple(tries), note, failed=True)
        try:
            reading, note = parse(text, title), ""
        except ValueError as error:
            reading, note = None, str(error)
        tries.append(Try(sent, text, reading is not None, note, ms, tokens, cost, kinds))
        if reading:
            return Read(reading, tuple(tries))
        again = (f"That record was refused: {note}. Reply with one corrected JSON object for the "
                 "same headline.")
        messages += [{"role": "assistant", "content": text}, {"role": "user", "content": again}]
    return Read(None, tuple(tries), tries[-1].note)


def read_all(client: Client, titles: Sequence[str]) -> list[Read]:
    """Several at once, in the order given. One that breaks does not lose the others."""
    def one(title: str) -> Read:
        try:
            return read(client, title)
        except Exception:
            log.exception("reading a headline failed")  # the detail stays in the server's log
            note = "something unexpected went wrong; the server's log has the detail"
            return Read(None, (Try(title, "", False, note, 0.0, 0, 0.0),), note, failed=True)

    with ThreadPoolExecutor(config.READ_WORKERS) as pool:
        return list(pool.map(one, titles))


def _contents(reply: dict) -> tuple[str, int, float, dict[str, int] | None]:
    """The text of a reply, its tokens, its cost and the tokens by kind."""
    text, usage = reply["choices"][0]["message"].get("content") or "", reply.get("usage") or {}
    tokens = sum(usage.get(k, 0) for k in (
        "prompt_cache_hit_tokens", "prompt_cache_miss_tokens", "completion_tokens"))
    # Half a character cannot be saved or sent, so it becomes a question mark.
    return text.encode("utf-8", "replace").decode(), tokens, llm.cost(usage), split(usage)


def _since(began: float) -> float:
    return (time.perf_counter() - began) * 1000


# --- checking a reply ------------------------------------------------------------------------


def parse(text: str, title: str) -> Reading:
    """The record in a reply, or ValueError with a reason the model can act on."""
    try:
        record = json.loads(text)
    except (ValueError, RecursionError):  # brackets nested thousands deep are not a record
        record = None
    if not isinstance(record, dict):
        raise ValueError("the reply must be one JSON object")
    if record.keys() != FIELDS:
        raise ValueError(f"the fields must be exactly {', '.join(sorted(FIELDS))}")
    reason, quote, drivers = record["reason"], record["quote"], record["drivers"]
    reason = news.visible(reason) if isinstance(reason, str) else ""
    if not 0 < len(reason) <= config.NEWS_MAX_CHARS:
        raise ValueError("reason must be one short sentence")
    if not isinstance(quote, str):
        raise ValueError("quote must be words copied from the headline")
    if not isinstance(drivers, list) or not all(isinstance(d, dict) for d in drivers):
        raise ValueError("drivers must be a list of objects")
    found = tuple(_driver(d, title) for d in drivers)
    if type(record["severity"]) is int and record["severity"] == 0:
        found = ()  # nothing moves, so there is nothing to name
    reading = Reading(found, record["severity"], quote, reason, config.LLM_MODEL)
    check_reading(Headline("", title, "", None, reading))
    return reading


def _driver(d: dict, title: str) -> Driver:
    name, direction, company = d.get("driver"), d.get("direction"), d.get("company")
    if name not in (*config.LIVE_DRIVERS, "company"):
        raise ValueError("driver must be one from the table")
    if direction not in ("up", "down"):
        raise ValueError("direction must be up or down")
    way = 1 if direction == "up" else -1
    if name != "company":
        return Driver(name, way)
    if not isinstance(company, str) or not re.search(r"\w", company):
        raise ValueError("a company driver needs the company's name")
    named = _as_written(company, title)
    if named is None:
        raise ValueError("the company must be named as it is in the headline")
    return Driver("company", way, _ticker(named))


def _as_written(company: str, title: str) -> str | None:
    """The company's name in the headline's own letters, or None if its words are not there, whole
    and in order. What the model typed is only used to find it, so nothing else can get through."""
    words = [w.casefold() for w in re.findall(r"\w+", company)]
    found = list(re.finditer(r"\w+", title))
    for i in range(len(found) - len(words) + 1):
        run = found[i:i + len(words)]
        if [m[0].casefold() for m in run] == words:
            return title[run[0].start():run[-1].end()]
    return None


def _ticker(company: str) -> str:
    """The ticker of a company we have modelled, else its name, which moves nothing (P15)."""
    words = re.sub(r"[^\w\s]", "", company).casefold().split()
    for ticker, name in config.LIVE_COMPANIES.items():
        # "JP Morgan" and "JPMorgan Chase" are JPMorgan; "Microsoftware" is not Microsoft.
        if any("".join(words[:n]) == name.casefold() for n in range(1, len(words) + 1)):
            return ticker
    return company


# --- saving ------------------------------------------------------------------------------------


def to_json(r: Reading) -> dict:
    return {"severity": r.severity, "quote": r.quote, "reason": r.reason, "read_by": r.read_by,
            "drivers": [[d.driver, d.direction, d.ticker] for d in r.drivers]}


def from_json(saved: dict, title: str) -> Reading:
    """A saved record, checked again: the file or the rules may have changed. ValueError if bad."""
    try:
        reading = Reading(tuple(Driver(*d) for d in saved["drivers"]), saved["severity"],
                          saved["quote"], saved["reason"], saved["read_by"])
        texts = (reading.reason, reading.read_by, *(d.ticker for d in reading.drivers))
        if not all(isinstance(t, str) for t in texts):
            raise ValueError("a text is not a text")
        check_reading(Headline("", title, "", None, reading))
    except (KeyError, TypeError, AttributeError):
        raise ValueError("the saved record is damaged") from None
    return reading
