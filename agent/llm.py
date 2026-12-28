"""A thin client for DeepSeek's OpenAI-compatible chat API (P11, Step 8).

Plain urllib, so the analyst adds no SDK dependency. The request follows DeepSeek's
documentation as read on 2026-12-20: thinking enabled, a reasoning effort, tools in the
OpenAI function format. The key is passed in by the caller (read from .env by
`plab.data.read_key`) and never appears in an error message or a log.
"""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable

from plab import config


class LLMError(RuntimeError):
    """The model could not be reached or replied with something unusable."""


def http_post(url: str, headers: dict[str, str], body: dict, timeout: float) -> dict:
    data = json.dumps(body).encode()
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def cost(usage: dict) -> float:
    """Dollars for one or more requests at the prices in config (dated LLM_PRICE_DATE)."""
    prices = config.LLM_PRICES
    return (
        usage.get("prompt_cache_hit_tokens", 0) * prices["input_cache_hit"]
        + usage.get("prompt_cache_miss_tokens", 0) * prices["input_cache_miss"]
        + usage.get("completion_tokens", 0) * prices["output"]
    ) / 1e6


class DeepSeek:
    def __init__(self, key: str, post: Callable = http_post):
        self._key = key
        self._post = post

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        """One chat completion. Returns the raw reply; raises LLMError without the key."""
        body = {
            "model": config.LLM_MODEL,
            "messages": messages,
            "max_tokens": config.LLM_MAX_TOKENS,
            "reasoning_effort": config.LLM_REASONING_EFFORT,
            "thinking": {"type": "enabled"},
            "stream": False,
        }
        if tools:
            body["tools"] = tools
        return self._send(body, config.LLM_TIMEOUT_SECONDS)

    def record(self, messages: list[dict]) -> dict:
        """One reply as a JSON object: no tools, no thinking, as repeatable as the API allows.

        DeepSeek's documentation (read 2026-12-28) promises JSON, not a particular shape, and
        says the content can be blank, so the caller must check what comes back.
        """
        return self._send({
            "model": config.LLM_MODEL,
            "messages": messages,
            "max_tokens": config.READ_MAX_TOKENS,
            "thinking": {"type": "disabled"},
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "stream": False,
        }, config.READ_TIMEOUT_SECONDS)

    def _send(self, body: dict, timeout: float) -> dict:
        url = f"{config.LLM_BASE_URL}/chat/completions"
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            reply = self._post(url, headers, body, timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise LLMError(self._scrub(f"HTTP {exc.code} from the model API: {detail}")) from None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            reason = getattr(exc, "reason", exc)
            raise LLMError(self._scrub(f"could not reach the model API: {reason!r}")) from None
        except ValueError as exc:  # the reply was not JSON
            raise LLMError(self._scrub(f"reply was not JSON: {exc}")) from None
        if not isinstance(reply, dict) or not reply.get("choices"):
            raise LLMError(self._scrub(f"reply has no choices: {str(reply)[:300]}"))
        return reply

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "[key]") if self._key else text
