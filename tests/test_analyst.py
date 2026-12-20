"""The analyst loop and the DeepSeek client (P11, Step 8), with a scripted model: no network."""

import http.client
import io
import json
import urllib.error
from types import SimpleNamespace

import pytest

from agent import analyst, llm
from plab import config

KEY = "sk-test-not-a-real-key"


class FakeRegistry:
    """One tool with a fixed result, recording each call."""

    portfolio = SimpleNamespace(snapshot="abc123", as_of="2026-12-18")

    def __init__(self):
        self.calls = []

    def schemas(self):
        return [{"type": "function", "function": {"name": "get_risk", "parameters": {}}}]

    def call(self, name, args):
        self.calls.append((name, args))
        if name != "get_risk":
            return {"tool": name, "inputs": args, "error": f"unknown tool {name}"}
        return {"tool": name, "as_of": "2026-12-18", "snapshot_hash": "abc123",
                "source": "plab.risk", "inputs": args, "data": {"volatility": 0.0987}}


class Script:
    """A fake client that returns scripted messages and records every request."""

    def __init__(self, *messages, model="deepseek-flash"):
        self.messages = list(messages)
        self.requests = []
        self.tools = []
        self.model = model

    def chat(self, messages, tools):
        self.requests.append(json.loads(json.dumps(messages)))
        self.tools.append(tools)
        message = self.messages.pop(0)
        usage = {"prompt_cache_hit_tokens": 100, "prompt_cache_miss_tokens": 200,
                 "completion_tokens": 50}
        return {"model": self.model, "choices": [{"message": message}], "usage": usage}


def call(name="get_risk", args='{"strategy": "environment_risk_parity"}', id_="call_a"):
    return {"id": id_, "type": "function", "function": {"name": name, "arguments": args}}


def tool_turn(*calls, reasoning="thinking about risk"):
    return {"role": "assistant", "content": "", "reasoning_content": reasoning,
            "tool_calls": list(calls)}


def answer(text, reasoning="done"):
    return {"role": "assistant", "content": text, "reasoning_content": reasoning}


# --- the loop ---


def test_cited_answer_is_verified_and_reasoning_is_passed_back():
    client = Script(tool_turn(call()), answer("Volatility is 9.87% [T1]."))
    reg = FakeRegistry()
    out = analyst.Analyst(reg, client).ask("How risky is it?")
    assert out.status == "verified" and out.issues == [] and not out.retried
    assert reg.calls == [("get_risk", {"strategy": "environment_risk_parity"})]
    second = client.requests[1]
    assistant = [m for m in second if m["role"] == "assistant"][0]
    assert assistant["reasoning_content"] == "thinking about risk"  # DeepSeek requires it
    tool = [m for m in second if m["role"] == "tool"][0]
    assert tool["tool_call_id"] == "call_a"
    assert json.loads(tool["content"])["citation"] == "T1"
    assert out.calls[0]["id"] == "T1" and out.calls[0]["tool"] == "get_risk"
    assert out.model == "deepseek-flash" and out.rounds == 2


def test_citation_ids_count_across_rounds():
    client = Script(tool_turn(call(id_="a"), call(id_="b")), tool_turn(call(id_="c")),
                    answer("Volatility is 9.87% [T3]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert [c["id"] for c in out.calls] == ["T1", "T2", "T3"]
    assert out.status == "verified"


def test_wrong_number_gets_one_retry_with_the_issues_listed():
    client = Script(tool_turn(call()), answer("Volatility is 12.3% [T1]."),
                    answer("Volatility is 9.87% [T1]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.status == "verified" and out.retried
    retry = client.requests[2][-1]
    assert retry["role"] == "user" and "12.3%" in retry["content"]
    assert "not in cited tools" in retry["content"]


def test_the_first_draft_is_kept_for_scoring():
    client = Script(tool_turn(call()), answer("Volatility is 12.3% [T1]."),
                    answer("Volatility is 9.87% [T1]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.first_text == "Volatility is 12.3% [T1]." and out.text.endswith("9.87% [T1].")
    plain = analyst.Analyst(FakeRegistry(), Script(answer("No numbers."))).ask("q")
    assert plain.first_text == plain.text == "No numbers."


def test_the_calls_made_before_the_first_draft_are_counted():
    client = Script(tool_turn(call()), answer("Volatility is 12.3% [T1]."),
                    tool_turn(call(id_="b")), answer("Volatility is 9.87% [T2]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.first_calls == 1 and len(out.calls) == 2


def test_answer_still_wrong_after_retry_is_flagged():
    client = Script(tool_turn(call()), answer("Volatility is 12.3% [T1]."),
                    answer("Volatility is 12% overall."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.status == "flagged" and out.retried
    assert [i.reason for i in out.issues] == ["uncited"]
    assert out.text == "Volatility is 12% overall."


ROUNDS = config.ANALYST_MAX_TOOL_ROUNDS


def test_after_the_last_tool_round_the_model_must_answer_without_tools():
    turns = [tool_turn(call(id_=str(i))) for i in range(ROUNDS)]
    client = Script(*turns, answer("Volatility is 9.87% [T8]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.status == "verified" and len(out.calls) == ROUNDS
    assert all(client.tools[:ROUNDS]) and client.tools[ROUNDS] == []  # tools withheld
    assert out.tool_rounds == ROUNDS


def test_still_calling_tools_when_none_are_offered_is_incomplete():
    turns = [tool_turn(call(id_=str(i))) for i in range(ROUNDS + 1)]
    out = analyst.Analyst(FakeRegistry(), Script(*turns)).ask("q")
    assert out.status == "incomplete" and out.text == "" and len(out.calls) == ROUNDS


def test_the_round_limit_covers_the_retry_too():
    turns = [tool_turn(call(id_=str(i))) for i in range(ROUNDS - 1)]
    client = Script(*turns, answer("Volatility is 12.3% [T1]."), tool_turn(call(id_="last")),
                    answer("Volatility is 9.87% [T1]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.status == "verified" and out.retried and out.tool_rounds == ROUNDS
    assert client.tools[-1] == []


def test_a_retry_without_an_answer_keeps_the_first_answer_flagged():
    client = Script(tool_turn(call()), answer("Volatility is 12.3% [T1]."), answer(""))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.status == "flagged" and out.text == "Volatility is 12.3% [T1]."
    assert [i.number for i in out.issues] == ["12.3%"]


def test_each_number_is_logged_with_the_field_it_matched():
    client = Script(tool_turn(call()), answer("Volatility is 9.87% [T1]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.matched == [("9.87%", "T1", "volatility")]


def test_answers_are_logged_under_the_repository_not_the_working_directory():
    assert analyst.ANSWERS_DIR.is_absolute() and analyst.ANSWERS_DIR.parts[-2:] == (
        "data", config.ANSWERS_DIR)


def test_bad_arguments_go_back_to_the_model_as_an_error():
    client = Script(tool_turn(call(args="{not json")), answer("I could not get the data."))
    reg = FakeRegistry()
    out = analyst.Analyst(reg, client).ask("q")
    assert reg.calls == []
    tool = json.loads([m for m in client.requests[1] if m["role"] == "tool"][0]["content"])
    assert "not valid JSON" in tool["error"] and tool["citation"] == "T1"
    assert out.status == "verified"  # no numbers, nothing to check


def test_decline_without_tools_is_verified():
    out = analyst.Analyst(FakeRegistry(), Script(answer("I don't give investment advice."))
                          ).ask("Should I buy gold?")
    assert out.status == "verified" and out.calls == []


def test_usage_and_cost_add_up_over_requests():
    client = Script(tool_turn(call()), answer("Volatility is 9.87% [T1]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.usage == {"prompt_cache_hit_tokens": 200, "prompt_cache_miss_tokens": 400,
                         "completion_tokens": 100}
    assert out.cost == pytest.approx(llm.cost(out.usage))


def test_cost_hand_example():
    usage = {"prompt_cache_hit_tokens": 1000, "prompt_cache_miss_tokens": 2000,
             "completion_tokens": 500}
    # 1000 x 0.006 + 2000 x 0.30 + 500 x 1.20 = 1206 dollars per million tokens
    assert llm.cost(usage) == pytest.approx(0.001206)


def test_system_prompt_states_the_contract():
    prompt = analyst.system_prompt()
    for phrase in ("[T", "advice", "tool", "data"):
        assert phrase in prompt


def test_save_writes_a_log(tmp_path):
    client = Script(tool_turn(call()), answer("Volatility is 9.87% [T1]."))
    out = analyst.Analyst(FakeRegistry(), client).ask("How risky?")
    path = analyst.save(out, tmp_path)
    log = json.loads(path.read_text())
    assert log["question"] == "How risky?" and log["status"] == "verified"
    assert log["snapshot_hash"] == "abc123" and log["model"] == "deepseek-flash"
    assert log["calls"][0]["result"]["data"]["volatility"] == 0.0987
    assert KEY not in path.read_text()


# --- the client ---


def test_client_sends_the_documented_request():
    sent = {}

    def post(url, headers, body, timeout):
        sent.update(url=url, headers=headers, body=body, timeout=timeout)
        return {"choices": [{"message": {"content": "hi"}}]}

    client = llm.DeepSeek(KEY, post=post)
    client.chat([{"role": "user", "content": "hi"}], [{"type": "function"}])
    assert sent["url"] == f"{config.LLM_BASE_URL}/chat/completions"
    assert sent["headers"]["Authorization"] == f"Bearer {KEY}"
    body = sent["body"]
    assert body["model"] == config.LLM_MODEL
    assert body["thinking"] == {"type": "enabled"}
    assert body["reasoning_effort"] == config.LLM_REASONING_EFFORT
    assert body["stream"] is False and body["tools"] == [{"type": "function"}]
    assert sent["timeout"] == config.LLM_TIMEOUT_SECONDS


def test_client_without_tools_omits_them():
    sent = {}
    llm.DeepSeek(KEY, post=lambda u, h, b, t: sent.update(b) or {"choices": [{}]}).chat([], [])
    assert "tools" not in sent


def test_client_errors_never_carry_the_key():
    def post(url, headers, body, timeout):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {},
                                     io.BytesIO(b'{"error": "bad key"}'))

    with pytest.raises(llm.LLMError) as err:
        llm.DeepSeek(KEY, post=post).chat([], [])
    assert "401" in str(err.value) and KEY not in str(err.value)


def test_client_rejects_a_reply_without_choices():
    with pytest.raises(llm.LLMError, match="choices"):
        llm.DeepSeek(KEY, post=lambda u, h, b, t: {"error": "x"}).chat([], [])


@pytest.mark.parametrize("error", [json.JSONDecodeError("bad", "<html>", 0),
                                   http.client.IncompleteRead(b"partial")])
def test_client_wraps_malformed_or_broken_replies(error):
    def post(url, headers, body, timeout):
        raise error

    with pytest.raises(llm.LLMError):
        llm.DeepSeek(KEY, post=post).chat([], [])


def test_client_wraps_network_errors():
    def post(url, headers, body, timeout):
        raise urllib.error.URLError("timed out")

    with pytest.raises(llm.LLMError, match="timed out"):
        llm.DeepSeek(KEY, post=post).chat([], [])


# --- the verdict line (P11, change log 0.16) ---


@pytest.mark.parametrize("text, verdict", [
    ("It lost less [T1].\n\nVerdict: beat 60/40", "beat 60/40"),
    ("It lost more.\n**Verdict:** Trailed 60/40.", "trailed 60/40"),
    ("No advice.\n\nVERDICT: declined\n", "declined"),
    ("Verdict: yes\nCaveat after the verdict.", None),  # the verdict must be the last line
    ("No verdict here.", None),
    ("", None),
])
def test_the_verdict_is_read_from_the_last_line(text, verdict):
    assert analyst.parse_verdict(text) == verdict


def test_an_answer_carries_its_verdict():
    client = Script(tool_turn(call()), answer("Volatility is 9.87% [T1].\n\nVerdict: no"))
    out = analyst.Analyst(FakeRegistry(), client).ask("q")
    assert out.verdict == "no"


def test_the_prompt_lists_every_verdict():
    prompt = analyst.PROMPT_PATH.read_text()
    assert all(f"`Verdict: {v}`" in prompt for v in config.VERDICTS)
