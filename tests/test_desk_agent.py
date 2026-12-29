"""Step D5 tests: a question about the screen, from the model's calls to a checked answer.

The model is a script, so no test uses the network or a key.
"""

import json
import threading
import time
from dataclasses import asdict

import numpy as np
import pytest

from agent import desk_agent, llm
from plab.runlog import Refused
from tests.test_desk import Clock, make_desk

USAGE = {"prompt_cache_miss_tokens": 1000, "completion_tokens": 100,
         "completion_tokens_details": {"reasoning_tokens": 40}}


def says(text, finish="stop"):
    return {"model": "deepseek-flash", "usage": USAGE, "choices": [
        {"message": {"content": text, "reasoning_content": "private"}, "finish_reason": finish}]}


def closes(text):
    """A complete answer: with the verdict line that is asked for when it is missing."""
    return says(text + "\n\nVerdict: answered")


def calls(*asked):
    return {"model": "deepseek-flash", "usage": USAGE, "choices": [{"message": {
        "content": "", "reasoning_content": "private", "tool_calls": [
            {"id": f"c{n}", "function": {"name": name, "arguments": arguments}}
            for n, (name, arguments) in enumerate(asked)]}, "finish_reason": "tool_calls"}]}


class Model:
    ran_out: list[str] = []  # requests no script expected; the agent would hide the error

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def chat(self, messages, tools):
        self.sent.append((json.loads(json.dumps(messages)), tools))
        if not self.replies:
            Model.ran_out.append(messages[-1]["content"][:80])  # tests/conftest.py fails the test
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class NoEmbedder:
    model = "none"

    def passages(self, texts):
        return np.zeros((len(texts), 2))

    def query(self, text):
        return np.zeros(2)


@pytest.fixture
def screen():
    return make_desk(Clock()).screen


def agent_for(model, tmp_path):
    return desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path)


def ask(agent, screen, question="How much gold is there?", **more):
    assert agent.claim()
    return agent.ask(question, screen, **more)


HOLDINGS = ("get_holdings", "{}")


def test_a_checked_answer_and_every_step_that_led_to_it(screen, tmp_path):
    heard = []
    model = Model(calls(HOLDINGS), says("Gold is worth $6.0m [T1].\n\nVerdict: answered"))
    out = ask(agent_for(model, tmp_path), screen, emit=heard.append)
    answer, run = out["answer"], out["run"]
    assert answer["text"] == "Gold is worth $6.0m [T1]."
    assert (answer["status"], answer["verdict"], answer["retried"]) == ("verified", "answered",
                                                                        False)
    assert answer["numbers"] == [{"text": "$6.0m", "citation": "T1", "source": "Gold, value"}]
    assert (answer["version"], answer["news_as_of"]) == (1, screen.news.as_of.isoformat())
    assert [s["title"] for s in run["steps"]] == [
        "Hold the screen still", "Ask the model", "T1 · get_holdings",
        "Give the model the results", "Check the numbers and quotes"]
    assert run["status"] == "ok" and run["ai_calls"] == 2
    assert answer["tokens"] == 2200
    split = {"cached": 0, "new": 1000, "thinking": 40, "answer": 60}
    assert [e["split"] for s in run["steps"] for e in s["exchanges"]] == [split, split]
    assert answer["cost"] == pytest.approx(2 * (1000 * 0.30 + 100 * 1.20) / 1e6)
    assert len(heard) == 2 * len(run["steps"])
    # What the step shows is what the model received.
    assert run["steps"][2]["output"] == model.sent[1][0][-1]["content"]
    assert "private" not in json.dumps(out)


def test_a_wrong_sign_is_sent_back_once_and_corrected(screen, tmp_path):
    # The S&P 500 fund rose 1% on the 24th: +$60,000.
    model = Model(calls(HOLDINGS), says("S&P 500 lost −$60k today [T1]."),
                  closes("S&P 500 gained +$60k today [T1]."))
    out = ask(agent_for(model, tmp_path), screen)
    assert out["answer"]["status"] == "verified" and out["answer"]["retried"]
    assert out["answer"]["text"] == "S&P 500 gained +$60k today [T1]."
    steps = {s["title"]: s for s in out["run"]["steps"]}
    first = steps["Check the numbers and quotes"]
    assert first["status"] == "failed" and not first["checks"][0]["passed"]
    assert steps["Check the correction"]["status"] == "ok"
    assert out["run"]["status"] == "ok"
    assert "the tool's value is positive" in model.sent[-1][0][-1]["content"]


def test_an_answer_that_fails_twice_is_flagged_not_hidden(screen, tmp_path):
    model = Model(calls(HOLDINGS), says("Gold is 77% [T1]."), closes("Gold is 78% [T1]."))
    out = ask(agent_for(model, tmp_path), screen)
    assert out["answer"]["status"] == "flagged"
    assert [i["number"] for i in out["answer"]["issues"]] == ["78%"]
    assert "could not be matched" in out["run"]["summary"]


@pytest.mark.parametrize("second", [says(""), llm.LLMError("down")])
def test_if_the_correction_never_comes_the_first_draft_is_shown_flagged(screen, tmp_path, second):
    out = ask(agent_for(Model(calls(HOLDINGS), says("Gold is 77% [T1]."), second), tmp_path),
              screen)
    assert out["answer"]["text"] == "Gold is 77% [T1]."
    assert out["answer"]["status"] == "flagged" and out["run"]["status"] == "ok"


@pytest.mark.parametrize("replies, reason", [
    ([llm.LLMError("HTTP 500 secret")], "could not be reached"),
    ([says("")], "gave no answer"),
    ([says("Gold is", finish="length")], "cut off"),
])
def test_no_answer_says_why_and_the_next_question_can_be_asked(screen, tmp_path, replies, reason):
    agent = agent_for(Model(*replies, closes("Fine.")), tmp_path)
    out = ask(agent, screen)
    assert out["answer"] is None and out["run"]["status"] == "refused"
    assert reason in json.dumps(out["run"]) and "secret" not in json.dumps(out)
    assert ask(agent, screen)["answer"]["text"] == "Fine."


def test_a_missing_key_is_refused_with_its_reason(screen, tmp_path):
    def no_key():
        raise Refused("DEEPSEEK_API_KEY is not set")

    agent = desk_agent.DeskAgent(no_key, embedder=NoEmbedder, folder=tmp_path)
    out = ask(agent, screen)
    assert out["answer"] is None and out["run"]["summary"] == "DEEPSEEK_API_KEY is not set"


def test_a_failed_tool_call_is_told_to_the_model_and_the_question_goes_on(screen, tmp_path):
    model = Model(calls(("get_valuation", '{"holding": "tin"}'), ("nothing", "{}"),
                        ("get_holdings", "{not json"), ("get_holdings", "[1]")),
                  says("There is no holding called tin [T1].\nVerdict: tool error"))
    out = ask(agent_for(model, tmp_path), screen)
    assert out["answer"]["verdict"] == "tool error"
    assert all(c["error"] for c in out["answer"]["calls"])
    assert [s["status"] for s in out["run"]["steps"]][2:6] == ["failed"] * 4
    assert out["run"]["status"] == "ok"


def test_after_the_last_round_no_tools_are_offered(screen, tmp_path):
    rounds = desk_agent.config.LIVE_ASK_TOOL_ROUNDS
    model = Model(*[calls(HOLDINGS)] * rounds, closes("Done."))
    assert ask(agent_for(model, tmp_path), screen)["answer"]["text"] == "Done."
    assert [bool(tools) for _, tools in model.sent] == [True] * rounds + [False]


def test_a_follow_up_carries_the_last_answers_without_their_citations(screen, tmp_path):
    model = Model(calls(HOLDINGS), closes("Gold is worth $6.0m [T1]."), closes("Because."),
                  closes("Alone."))
    agent = agent_for(model, tmp_path)
    first = ask(agent, screen)["answer"]
    ask(agent, screen, "Why?", earlier=[first["id"], "unknown"])
    sent = model.sent[2][0][-1]["content"]
    assert "How much gold is there?" in sent and "Gold is worth $6.0m." in sent
    assert "[T1]" not in sent and sent.endswith("The question now: Why?")
    ask(agent, screen, "And now?")
    assert model.sent[3][0][-1]["content"] == "And now?"


def test_a_number_from_an_earlier_answer_must_be_looked_up_again(screen, tmp_path):
    model = Model(calls(HOLDINGS), closes("Gold is worth $6.0m [T1]."), closes("Still $6.0m."),
                  closes("Still $6.0m."))
    agent = agent_for(model, tmp_path)
    first = ask(agent, screen)["answer"]
    assert ask(agent, screen, "Sure?", earlier=[first["id"]])["answer"]["status"] == "flagged"


def test_the_answer_is_about_the_screen_it_was_asked_on(tmp_path):
    d = make_desk(Clock())
    held = d.screen
    d.set_weight("gold", 0.0)
    model = Model(calls(HOLDINGS), closes("Gold is worth $6.0m [T1]."))
    out = ask(agent_for(model, tmp_path), held)
    assert out["answer"]["status"] == "verified" and out["answer"]["version"] == 1


def test_one_question_at_a_time(screen, tmp_path):
    agent = agent_for(Model(closes("Yes.")), tmp_path)
    assert agent.claim() and not agent.claim()
    agent.ask("Is it?", screen)
    assert agent.claim()


def test_an_unexpected_error_frees_the_place_and_keeps_its_detail_out(screen, tmp_path):
    agent = agent_for(Model(RuntimeError("abc-secret")), tmp_path)
    out = ask(agent, screen)
    assert out["answer"] is None and out["run"]["status"] == "failed"
    assert "abc-secret" not in json.dumps(out) and agent.claim()


def test_the_whole_run_is_saved_for_the_evaluation(screen, tmp_path):
    ask(agent_for(Model(closes("Hello.")), tmp_path / "answers"), screen)
    saved = json.loads(next((tmp_path / "answers").glob("*.json")).read_text())
    assert saved["answer"]["text"] == "Hello." and saved["run"]["ai_calls"] == 1


def test_a_disk_that_cannot_be_written_does_not_lose_the_answer(screen, tmp_path):
    (tmp_path / "file").write_text("")
    out = ask(agent_for(Model(closes("Hello.")), tmp_path / "file"), screen)
    assert out["answer"]["text"] == "Hello." and out["run"]["status"] == "ok"


# --- what the review of Step D5 found -------------------------------------------------------


def test_questions_go_on_working_after_a_search_of_the_documents(screen, tmp_path):
    search = ("search_docs", '{"query": "how is a shock measured"}')
    model = Model(calls(search), closes("From history."), calls(search), closes("Again."),
                  closes("And again."))
    agent = agent_for(model, tmp_path)
    for expected in ("From history.", "Again.", "And again."):
        assert ask(agent, screen)["answer"]["text"] == expected


def test_a_number_from_the_question_is_listed_as_repeated_not_as_matched(screen, tmp_path):
    out = ask(agent_for(Model(closes("Suppose it is 77%.")), tmp_path), screen, "What if 77%?")
    assert out["answer"]["repeated"] == ["77%"] and out["answer"]["numbers"] == []
    check = out["run"]["steps"][-1]
    assert check["checks"] == [] and check["facts"][0][1] == "77%"
    assert out["run"]["summary"] == "The check found no numbers in the answer"


def test_only_the_last_answers_go_along_and_old_portfolios_are_named(tmp_path):
    d = make_desk(Clock())
    model = Model(*[closes(f"Answer {word}.") for word in "ABCDE"])
    agent = agent_for(model, tmp_path)
    ids = [ask(agent, d.screen, f"Question {word}?")["answer"]["id"] for word in "ABCD"]
    d.set_weight("gold", 0.08)
    ask(agent, d.screen, "Now?", earlier=ids)
    sent = model.sent[-1][0][-1]["content"]
    assert "Question A?" not in sent and all(f"Question {w}?" in sent for w in "BCD")
    assert "about an earlier version of the portfolio" in sent


def test_answers_are_not_kept_for_ever(screen, tmp_path, monkeypatch):
    monkeypatch.setattr(desk_agent.config, "LIVE_ASK_KEPT", 1)
    agent = agent_for(Model(closes("One."), closes("Two.")), tmp_path)
    ask(agent, screen)
    second = ask(agent, screen)["answer"]["id"]
    assert list(agent._kept) == [second]


def test_a_verdict_outside_the_list_is_no_verdict(screen, tmp_path):
    out = ask(agent_for(Model(says("Fine.\nVerdict: buy"), says("Verdict: buy")), tmp_path), screen)
    assert out["answer"]["verdict"] is None


def test_no_correction_is_asked_for_if_the_settings_allow_none(screen, tmp_path, monkeypatch):
    monkeypatch.setattr(desk_agent.config, "ANALYST_RETRIES", 0)
    out = ask(agent_for(Model(closes("Gold is 77%.")), tmp_path), screen)
    assert out["answer"]["status"] == "flagged" and not out["answer"]["retried"]


def test_an_answer_that_is_only_a_verdict_is_no_answer(screen, tmp_path):
    assert ask(agent_for(Model(says("Verdict: yes")), tmp_path), screen)["answer"] is None


def test_a_broken_reply_to_the_correction_keeps_the_first_draft(screen, tmp_path):
    out = ask(agent_for(Model(says("Gold is 77%."), {"choices": [None]}), tmp_path), screen)
    assert out["answer"]["text"] == "Gold is 77%." and out["answer"]["status"] == "flagged"
    assert out["run"]["status"] == "ok"


@pytest.mark.parametrize("ending", [" Verdict: yes", "\nVerdict: yes", " **Verdict: yes**"])
def test_a_verdict_on_the_same_line_is_read_and_not_shown(screen, tmp_path, ending):
    out = ask(agent_for(Model(says("It is a hedge." + ending)), tmp_path), screen)["answer"]
    assert (out["verdict"], out["text"]) == ("yes", "It is a hedge.")


@pytest.mark.parametrize("last", ["It fell [T1]", 'He said "no"', "It is a hedge."])
def test_a_verdict_is_split_off_after_a_citation_or_a_quote(last):
    assert desk_agent._without_verdict(last + " Verdict: tool error") == last
    assert desk_agent._verdict(last + " Verdict: tool error") == "tool error"


def test_a_sentence_about_a_verdict_is_left_alone(screen, tmp_path):
    said = "The court gave its verdict: guilty on all counts, and shares fell."
    assert ask(agent_for(Model(closes(said)), tmp_path), screen)["answer"]["text"] == said


GOLD = "Gold is worth $6.0m [T1]."


def test_a_missing_verdict_is_asked_for_alone_and_the_answer_is_not_reopened(screen, tmp_path):
    model = Model(calls(HOLDINGS), says(GOLD), says("Verdict: answered"))
    out = ask(agent_for(model, tmp_path), screen)
    assert (out["answer"]["text"], out["answer"]["verdict"]) == (GOLD, "answered")
    assert out["answer"]["status"] == "verified" and not out["answer"]["retried"]
    messages, tools = model.sent[-1]
    assert tools == [] and [m["role"] for m in messages[-2:]] == ["assistant", "user"]
    assert messages[-2]["content"] == GOLD
    # The choices are those of the instructions, word for word, so neither can favour one.
    rules = [line.strip() for line in desk_agent.PROMPT.read_text().splitlines()]
    choices = messages[-1]["content"].splitlines()[1:]
    assert choices == [line for line in rules if line.startswith("- `Verdict:")]
    for verdict in desk_agent.config.LIVE_ASK_VERDICTS:
        assert f"`Verdict: {verdict}`" in messages[-1]["content"]
    steps = out["run"]["steps"]
    assert steps[-1]["title"] == "Ask for the verdict" and steps[-1]["status"] == "ok"
    assert out["answer"]["tokens"] == sum(e["tokens"] for s in steps for e in s["exchanges"])


def test_a_verdict_that_is_there_is_not_asked_for(screen, tmp_path):
    model = Model(calls(HOLDINGS), says(GOLD + "\n\nVerdict: answered"))
    ask(agent_for(model, tmp_path), screen)
    assert len(model.sent) == 2


def test_a_verdict_missing_after_a_correction_is_asked_for_after_it(screen, tmp_path):
    model = Model(calls(HOLDINGS), says("Gold is 77% [T1].\n\nVerdict: no"), says(GOLD),
                  says("**Verdict: answered**"))
    out = ask(agent_for(model, tmp_path), screen)["answer"]
    assert (out["text"], out["verdict"], out["retried"]) == (GOLD, "answered", True)


@pytest.mark.parametrize("reply", [
    says("Correction: no, it is $2m.\nVerdict: no"), says("Verdict: no\nIt is $2m."),
    says("I would call it answered."), says("Verdict: perhaps"), says(""), calls(HOLDINGS),
    says("Verdict: ans", finish="length"), llm.LLMError("down"), {"choices": [None]}])
def test_if_the_verdict_never_comes_the_answer_stands_without_one(screen, tmp_path, reply):
    model = Model(calls(HOLDINGS), says(GOLD), reply)
    out = ask(agent_for(model, tmp_path), screen)
    assert (out["answer"]["text"], out["answer"]["verdict"]) == (GOLD, None)
    assert out["answer"]["status"] == "verified" and out["run"]["status"] == "ok"
    assert len(model.sent) == 3 and len(out["answer"]["calls"]) == 1  # asked once, no new tools


@pytest.mark.parametrize("line", ["`Verdict: tool error`", "- Verdict: tool error",
                                  "- `Verdict: tool error`", "Verdict: `tool error`\n"])
def test_a_verdict_written_as_the_request_shows_it_is_read(screen, tmp_path, line):
    model = Model(calls(HOLDINGS), says(GOLD), says(line))
    assert ask(agent_for(model, tmp_path), screen)["answer"]["verdict"] == "tool error"


def test_a_verdict_beside_a_tool_call_is_not_used(screen, tmp_path):
    reply = calls(HOLDINGS)
    reply["choices"][0]["message"]["content"] = "Verdict: answered"
    out = ask(agent_for(Model(calls(HOLDINGS), says(GOLD), reply), tmp_path), screen)
    assert out["answer"]["verdict"] is None and len(out["answer"]["calls"]) == 1


def test_a_checked_answer_waits_only_briefly_for_its_verdict(screen, tmp_path, monkeypatch):
    monkeypatch.setattr(desk_agent.config, "LIVE_ASK_VERDICT_SECONDS", 0.2)
    model = Stuck(calls(HOLDINGS), says(GOLD))
    agent = desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path, seconds=20)
    began = time.monotonic()
    out = ask(agent, screen)
    model.let_go.set()
    assert time.monotonic() - began < 2
    assert (out["answer"]["text"], out["answer"]["verdict"]) == (GOLD, None)
    assert "within 0.2 seconds" in out["run"]["steps"][-1]["detail"]


def test_no_verdict_is_asked_for_a_draft_whose_correction_failed(screen, tmp_path):
    # The model's last word is then not the answer on screen, so its verdict could be about another.
    model = Model(calls(HOLDINGS), says("Gold is 77% [T1]."), says(""), says("Verdict: yes"))
    out = ask(agent_for(model, tmp_path), screen)["answer"]
    assert (out["status"], out["verdict"], len(model.sent)) == ("flagged", None, 3)


def test_no_verdict_is_asked_for_if_the_settings_allow_none(screen, tmp_path, monkeypatch):
    monkeypatch.setattr(desk_agent.config, "LIVE_ASK_VERDICT_RETRIES", 0)
    model = Model(calls(HOLDINGS), says(GOLD))
    assert ask(agent_for(model, tmp_path), screen)["answer"]["verdict"] is None
    assert len(model.sent) == 2


# --- without a connection (P17, Step D7) ----------------------------------------------------


class Stuck:
    """A model behind a connection that stays open and sends nothing."""

    def __init__(self, *first):
        self.replies, self.let_go, self.daemon = list(first), threading.Event(), None

    def chat(self, messages, tools):
        if self.replies:
            return self.replies.pop(0)
        self.daemon = threading.current_thread().daemon
        self.let_go.wait(5)
        raise llm.LLMError("too late")


def saved(question, screen):
    answer = desk_agent.Answer(
        "r1", question, "Gold is $6.0m [T1].", "verified", "answered", [], [], [], [],
        screen.version, "", "", "deepseek-flash", 1.0, 100, 0.001, False)
    return {"recorded": "2026-12-29T10:00:00+00:00", "answer": asdict(answer)}


def test_a_question_is_given_up_in_time(screen, tmp_path):
    model = Stuck(calls(HOLDINGS))  # the first request is answered; the limit covers them all
    agent = desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path, seconds=0.3)
    began = time.monotonic()
    out = ask(agent, screen)
    model.let_go.set()
    assert time.monotonic() - began < 2
    assert out["answer"] is None and out["run"]["status"] == "refused"
    assert "did not answer within" in out["run"]["steps"][-1]["detail"]
    assert agent.claim()  # the next question can be asked
    assert model.daemon  # the request left behind does not keep the server from closing


def test_the_time_limit_is_for_the_whole_question(screen, tmp_path):
    class Slow(Model):
        def chat(self, messages, tools):
            time.sleep(0.2)
            return super().chat(messages, tools)

    model = Slow(calls(HOLDINGS), calls(HOLDINGS), says("Fine."))  # done after 0.6 seconds
    agent = desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path, seconds=0.5)
    assert ask(agent, screen)["answer"] is None


def test_nothing_is_sent_once_the_tools_have_used_up_the_time(screen, tmp_path, monkeypatch):
    use = desk_agent._use
    monkeypatch.setattr(desk_agent, "_use", lambda talk, call: (time.sleep(0.4), use(talk, call)))
    model = Model(calls(HOLDINGS), says("Fine."))
    agent = desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path, seconds=0.3)
    out = ask(agent, screen)
    assert out["answer"] is None and len(model.sent) == 1 and out["run"]["ai_calls"] == 1


def test_a_follow_up_knows_what_a_recorded_answer_said(screen, tmp_path):
    model = Model(llm.LLMError("no route"), says("Fine.\nVerdict: answered"))
    agent = desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path,
                                 recorded=saved)
    shown = ask(agent, screen)["recorded"]["answer"]["id"]
    ask(agent, screen, "And silver?", earlier=[shown])
    assert "Gold is $6.0m" in model.sent[-1][0][-1]["content"]


def test_a_correction_that_takes_too_long_leaves_the_flagged_draft(screen, tmp_path):
    model = Stuck(calls(HOLDINGS), says("Gold is worth $7.7m [T1].\n\nVerdict: answered"))
    agent = desk_agent.DeskAgent(lambda: model, embedder=NoEmbedder, folder=tmp_path, seconds=0.3,
                                 recorded=saved)
    out = ask(agent, screen)
    model.let_go.set()
    assert out["answer"]["status"] == "flagged" and out["recorded"] is None


def test_a_recorded_answer_is_offered_only_when_the_model_cannot_be_reached(screen, tmp_path):
    def offered(*replies):
        agent = desk_agent.DeskAgent(lambda: Model(*replies), embedder=NoEmbedder,
                                     folder=tmp_path, recorded=saved)
        out = ask(agent, screen)
        return out["answer"], out["recorded"]

    assert offered(llm.LLMError("no route")) == (None, saved("How much gold is there?", screen))
    assert offered(says("")) == (None, None)  # it answered, badly: that is not hidden
    answer, recorded = offered(closes("Fine."))
    assert answer["text"] == "Fine." and recorded is None


def test_without_a_pack_nothing_is_offered(screen, tmp_path):
    assert ask(agent_for(Model(llm.LLMError("no route")), tmp_path), screen)["recorded"] is None
