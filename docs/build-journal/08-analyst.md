# Step 8 — MCP server and AI analyst

Date: 2026-12-20 · Author: Hrush Ambekar

## Goal

Build the analyst that answers questions about the portfolio in plain English, where every number comes from a tool call and carries a citation (P11). It serves the job description's "use and evaluate AI-enabled tools to support research synthesis, portfolio analysis and decision-making". The aim is an AI that explains its logic and can be checked, not one that is trusted.

## Decisions

Hrush approved the plan's six recommendations. The rules were written into P11 before the analyst was first run (change log 0.11). The review and the first live run changed them (0.12), and that row says so.

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| How the analyst reaches the tools | Calls the tool registry in-process; the MCP server serves the same registry; a test checks both give identical results | Analyst goes through MCP | One code path for numbers, without a subprocess and a protocol in every answer; MCP still shows the tools work for any client |
| Interface | Command line, `make ask Q="..."`; the web endpoint waits for Step 10 | FastAPI now | Step 10 builds the app; an endpoint now would be designed twice |
| Model | DeepSeek `deepseek-flash`, reasoning at high effort; the model name the API reports is stored with each answer | `deepseek-reasoner` | Read in DeepSeek's documentation on 2026-12-20: the reasoner model was retired from 2026-07-24; reasoning is now a request setting |
| What-if funding | The change is paid for from cash; measured at that day's covariance; nothing traded | Scale other holdings down | Funding from cash changes one thing at a time, so the result is easy to explain; scaling would mix two changes |
| Client | About 50 lines of urllib | The `openai` SDK | No new dependency for one HTTP call; the key handling is visible and tested |
| Testing | Unit tests with a scripted model; eight live questions, the six spec examples plus two the analyst must decline | The 30 golden questions now | The golden set and its scoring are Step 9; eight questions show the build works end to end |

## What was built

- **`plab/tools.py`:**
  - Eleven read-only tools.
  - `Portfolio`, which loads a snapshot and runs the engines once (about 15 seconds).
  - `Registry`: schemas, argument checks, and a result envelope with as-of date, snapshot hash, source and inputs.
  - Errors are returned as errors, never as estimates.
- **`agent/verify.py`:** the number check. It is code, not a model.
- **`agent/llm.py`:** the DeepSeek client. The key appears in no error message or log, and a test checks this.
- **`agent/analyst.py`:**
  - The tool loop, with citation ids T1, T2, ….
  - The model's reasoning is passed back with every later request, as DeepSeek requires.
  - The check, then one retry.
  - Statuses: verified, flagged or incomplete.
  - A JSON log per answer (git-ignored) and the command line.
- **`agent/system_prompt.md`:** the contract the model is given.
- **`mcp_server/server.py`:** the MCP server over stdio.
- **Changes to the engines:** `risk.measure` became public, and `attribution.run` also returns its daily effects so that any period can be linked.
- **`plab/config.py`:** the analyst section (model, prices with their date, limits).
- **Tests:** `tests/test_tools.py`, `test_verify.py`, `test_analyst.py` and `test_mcp_server.py`, 84 tests. The suite has 348 tests and covers 97% of `plab`, `agent` and `mcp_server`.
- **Evidence:** [reports/analyst/cf6160b6d859a91b/live-check.md](../../reports/analyst/cf6160b6d859a91b/live-check.md).

## How it was verified

- **Tools against the committed reports (real data, snapshot `cf6160b6d859a91b`):**
  - `get_performance` gives a CAGR of 4.46%, matching the back-test summary.
  - `get_attribution` for 2022 gives active return −0.0410684, the −4.11 points in the Step 6 report.
  - `get_risk` gives volatility 0.0979331 and VaR 0.018615, equal to the last row of the risk report.
  - The environment contributions sum to volatility (each about 25%, as the design intends).
- **Hand examples:**
  - A what-if: weights 0.6 and 0.5, variances 0.04 and 0.01, volatility 0.13.
  - Cost: 1,000 cache-hit, 2,000 cache-miss and 500 output tokens cost $0.001206.
  - Each rule of the number check.
- **MCP:** every tool called through an MCP client returns exactly what the analyst gets.
- **Independent review** (`principles-reviewer`, run as a general-purpose agent). It found nothing critical and no look-ahead. Six findings were important:
  - **What-if** ignored a change to an asset with no covariance that day. Volatility came out unchanged and gross exposure was wrong (2.04 where it should have been 2.24), so the gross-cap flag was computed from the wrong number.
  - **Numbers in tool inputs** counted as tool numbers, so the model could put a number into a call and then cite it.
  - **Numbers could skip the check:**
    - anything inside other brackets;
    - numbers in words;
    - numbers joined to letters ("7.1pc");
    - "$2,000" read as a year.
  - **Matching was loose.** "0" matched any value below 0.5, and the check did not say which field a number matched.
  - **The round limit** restarted on the retry, so a question could make 16 requests. Tools run in the last round were never shown to the model, and a retry with no answer threw the first answer away.
  - **The MCP test** compared one tool, not all eleven.
  - Ten minor findings, among them:
    - the factor-contribution note called annualised numbers "weekly";
    - literals that should come from config;
    - NaN accepted as a what-if change;
    - error results without provenance.
  
  All were fixed test-first, except four that are recorded as limitations below.
- **Live check, run 1** (after the review fixes): 7 of 8 verified, $0.0255, 74 seconds.
  - The data-quality answer was flagged with 18 numbers. That tool reported materiality in basis points while every other tool uses decimals. Numbers inside the tool's own sentences ("60 of 60 differing prices") were not read. And the model copied scientific notation.
  - Most answers copied raw decimals, writing "−0.0410684" for −4.11 points, because the system prompt said to write numbers as the tools give them.
  - Six of eight needed the retry.
  - All of this was fixed test-first, and the prompt now asks for percentages, points and basis points.
- **Live check, run 2:** 7 of 8 verified, $0.0212, 68 seconds, two retries.
  - The answers read naturally ("fell 20.68% against 60/40's 16.57%, a shortfall of 4.11 points").
  - The one flag is a false alarm: "5-point" for a question that said "5%".
  - Both runs declined the advice and forecast questions and offered measured facts instead.

## The AI engineer's view

The first design trusted the number check more than it deserved. On paper it was strict: every number had to be found in a cited tool at the precision written. The review showed how much got past it:
- a number in words;
- a number in brackets;
- a number the model had put into the tool call itself;
- a "0" that matched any value below 0.5.

Each was fixed, but the deeper limit stays. The check confirms a number came from a tool; it cannot confirm it is the right number for the claim. Logging which field each number matched makes that visible instead of hiding it, and measuring it is Step 9's job.

The first live run found what unit tests could not. One tool spoke in basis points while the others spoke in decimals. And the prompt's own rule produced unreadable answers. Both are interface problems between code and model, and only a real model showed them. The cost of finding them was under three cents.

What the agent got wrong:
- It wrote two strategy names into the first prompt draft that do not exist ("naive_risk_parity", "inverse_volatility"); it checked `config.STRATEGIES` and corrected them before the first run.
- It wrote the `get_risk` description as an unreadable one-line expression that printed "97.5%%/99.0%"; it replaced it with a two-line helper.
- Before the run it told Hrush the key was missing. In fact the line was in `.env` but its value had not been saved.

## Results

Eight questions, run twice on snapshot `cf6160b6d859a91b`; full answers in the live-check report.

| Run | Verified | Flagged | Retried | Time | Cost |
| --- | --- | --- | --- | --- | --- |
| 1 (before the live-run fixes) | 7 | 1 (data quality, 18 numbers) | 6 | 74s | $0.0255 |
| 2 (after) | 7 | 1 (false alarm) | 2 | 68s | $0.0212 |

## Limitations and next

- **Verified is not correct.** A wrong number that equals another value in a cited result passes. In the review's measurement, 6 or 7 of 20 random whole-number percentages passed against one real result.
- **A number from the question is exempt anywhere in the answer**, even uncited.
- **The sign is not checked**, so a gain written as a loss passes.
- **Rounding can hide a small change**: answer 1 says expected shortfall rose but shows "2.20% to 2.20%".
- **Eight questions, each asked once,** are a smoke test; answers vary between runs.
- **`get_data_quality` takes no date**, although the build spec lists one.
- **The tool tests check wiring:** that each tool calls the engines with the right weights, day and window. The maths was tested in Steps 4–6.
- **No spend cap in code.** A cap on the DeepSeek account is needed before the public demo.
- **Next: Step 9, the evaluation harness.** Thirty golden questions, scored for:
  - numbers that are right, not just traced;
  - direction;
  - declines;
  - the question-exemption and value-coincidence gaps above.
