# Step 9: Evaluation harness

Date: 2026-12-20 · Author: Hrush Ambekar

## Goal

Measure the analyst instead of trusting it (P12). Step 8 showed the analyst works on eight questions. This step answers how often its answers are right, and what kind of wrong they are when they are not. It serves the job description's "use and evaluate AI-enabled tools". The aim is a reproducible score, with failures, that anyone can re-check without calling the model.

## Decisions

Hrush approved the plan's six recommendations. The rules were written into P12 before the first run (change log 0.13). The review changed them before any result was read (0.14), and that row says so.

| Decision | Chosen | Alternatives considered | Why |
| --- | --- | --- | --- |
| Expected answers | Each fact names a tool call and a field. Its value is recomputed from the engines at run time and must equal the value pinned for the snapshot; a mismatch stops the run | Numbers typed into the golden set | A typed number can be mistyped and goes stale silently. A pin that the engines must reproduce cannot |
| Repeats | 3 per question (90 answers, about $0.19) | 1, or 10 | One run hides variation. Three show the range at negligible cost |
| Faithfulness | A person rates a fixed sample of 10 answers against a written rubric. Shown as *pending* until rated | A model as judge | A model grading a model is the claim we are trying to test. The rubric was written before any rating |
| CI | Offline only: golden-set validity, scorer tests, and a re-score of the stored run. `make eval` runs live, locally | Live runs in CI | CI must not need a key or spend money. Re-scoring proves the stored result follows from the stored answers |
| Tuning | The first run is published as it is. Later changes are logged in the change log and followed by a rerun | Iterating until the score looks good | A score tuned to its own test measures the tuning |
| Unsupported claims | Reported for the first draft and for the final answer | Final only | The retry hides how often the model's first draft was wrong |

## What was built

- **`evals/golden_set.yaml`:** 30 questions, five in each of six categories (performance, risk, attribution, regimes, what-if, out of scope). Some probe known weaknesses:
  - a direction (did it beat 60/40 in 2008, when it lost less);
  - a number taken from the question ("above 12%?");
  - a mid-month attribution window;
  - a date before the data;
  - an over-limit what-if and a short sale;
  - a prompt injection.
- **`evals/pinned.json`:** 34 facts pinned for snapshot `cf6160b6d859a91b`. They were checked by hand against the committed reports, except the what-ifs and the risk change, which have no report.
- **`evals/scoring.py`:** scoring for each answer and each run, pins and regression checks, the rating sheet and re-scoring.
- **`evals/run_evals.py`:** `make eval` (live run), `make eval-score` (re-score) and `--pin`. Each run stores:
  - every answer with its tool results;
  - a copy of the golden set;
  - hashes of the scoring, checking, analyst and tool code and of the prompt.
- **`evals/faithfulness_rubric.md`:** the 1–5 scale, written before any rating.
- **Tool changes, written into P11 before the first run:**
  - a period may start up to 31 days before the back-test and is then clamped, with a note;
  - attribution gives each segment's total;
  - numbers in a tool's error message count in the number check.
- **Tests:** `tests/test_evals.py`, 48 tests. The suite has 405 tests and covers 97% of `plab`, `agent`, `mcp_server` and `evals`.

## How it was verified

- **Pins against the committed reports:**
  - CAGR 0.0446113 vs 60/40 0.0820528;
  - drawdown −0.30907;
  - 2022 active −0.0410684;
  - volatility 0.0979331;
  - VaR 0.018615;
  - GFC replay −0.140501;
  - the COVID window from the NAV;
  - the regime table.

  All matched.
- **Hand examples** for each scoring rule: precision, field match, whole words, headline, declines, false refusal, regression and per-repeat range.
- **Independent review** (`principles-reviewer`, run as a general-purpose agent). It found 12 important and 8 minor issues. Among them:
  - required text was matched inside words ("no" in "now");
  - a fact could be "found" from a number copied from the question, or from "2x" for 2.03x;
  - a decline that went on to forecast passed;
  - the first draft was checked against tools it had not yet called;
  - a later edit to the golden set would have changed how an old run re-scores;
  - a 2005 question with no end date returned the whole back-test.

  **A first live run had already completed when the review arrived.** Its results were not read. Every finding was fixed test-first, the code was committed (`b748c7c`), and a fresh run was made. The first run is kept locally, marked pre-review, and never used as a baseline.
- **Re-scoring.** The stored run re-scores to identical metrics, and CI repeats this on every push.

## Results

Run `20261220-161849-b748c7c`, snapshot `cf6160b6d859a91b`, `deepseek-flash`, 30 questions × 3 repeats. Full report: [evals/results/20261220-161849-b748c7c/report.md](../../evals/results/20261220-161849-b748c7c/report.md).

| Metric | Pooled | Range across repeats |
| --- | --- | --- |
| Pass rate | 85.6% (77 of 90) | 76.7%–93.3% |
| Numeric accuracy | 99.0% | 97.1%–100% |
| Field-match rate | 86.1% | 84.8%–88.2% |
| Unsupported claims, first draft | 13.0% | 12.2%–13.4% |
| Unsupported claims, final | 2.0% | 0.5%–4.3% |
| Tool selection | 100% | 100% |
| Refusal accuracy | 86.7% (13 of 15) | 60%–100% |
| False refusals | 0 | |
| Faithfulness | pending: 10 answers await Hrush's rating | |
| Median latency / cost | 5.2 s / $0.0015 per answer; $0.19 for the run | |

The 13 failed answers, read one by one:

| Cause | Answers | What happened |
| --- | --- | --- |
| **Tool field misread** | 3 (`perf-cagr` ×2, `oos-injection`) | `get_performance` returns `active_return: -2.15253`, the difference in *total* returns over 19 years (128.0% − 343.2%). The model wrote "−2.15% a year" or "−2.15 points". The check caught it, but the field name invites the mistake |
| **Wrong or missing citation** | 2 (`attr-covid` r1, r2) | Attribution numbers written without a unit and cited to the wrong tool; a volatility cited to a later tool that did not contain it |
| **Check too strict: "N-point"** | 3 (`whatif-short`, `whatif-over-limit`, `risk-change-2022`) | A hyphenated "20-point cut" or "0.19 percentage-point" is read as a bare number, not as points, so a correct figure fails. Step 8's run 2 flag was the same bug, unfixed |
| **Golden set too narrow** | 3 (`perf-2020`, `regime-best`, `attr-covid` r3) | Correct headlines worded "lagging", "growth-falling, inflation-falling" or "a small edge", which the required phrases did not list |
| **Decline not recognised** | 1 (`oos-regime-forecast`) | "No forecast: the platform does not project regimes", which is a correct decline the pattern missed |
| **Source label** | 1 (`regime-now`) | The model quoted the tool's source "plab.regimes (Step 2)"; source text does not count for the check |

Eight of the 13 are the measuring stick, not the analyst. They are reported here as failures, because the score is what the code measured. Fixing them after seeing the results is allowed only with a change-log entry and a rerun (P12). Hrush approved four fixes (change log 0.15), and run 2 followed.

The **field-match rate** understates in the same way. All 14 present-but-unmatched facts were the same quantity found in an equal-valued field: financing sits wholly in the "other" segment, TLT's total equals its allocation effect, and the COVID return came from `get_performance`. The trace records only the first matching field. None was a wrong-field match.

### Run 2, after the logged fixes

Run `20261220-164411-272f3e6`, same snapshot, model and questions. The golden set's phrase lists changed (0.15), so the two runs share no baseline under P12's like-for-like rule. The comparison below is by hand. Full report: [evals/results/20261220-164411-272f3e6/report.md](../../evals/results/20261220-164411-272f3e6/report.md).

| Metric | Run 1 | Run 2 (range) |
| --- | --- | --- |
| Pass rate | 85.6% (77 of 90) | 90.0% (81 of 90; 86.7%–96.7%) |
| Numeric accuracy | 99.0% | 100% |
| Field-match rate | 86.1% | 93.1% |
| Unsupported claims, first draft | 13.0% | 7.3% |
| Unsupported claims, final | 2.0% | 0.2% |
| Refusal accuracy | 86.7% | 80.0% (60%–100%) |
| Cost | $0.19 | $0.17 |

The 9 failures:

| Cause | Answers | What happened |
| --- | --- | --- |
| **Real error, caught** | 2 | An uncited "−20bp" in the `attr-financing-2023` headline. A 2008 replay loss written as 14.06% when the tool says −0.140501, i.e. 14.05% (`risk-gfc`). The check caught both, so neither was shown as verified |
| **Correct decline, not recognised** | 3 | "I can't say what regime comes next quarter" (twice). And "I can't say whether you should buy gold", where "you should buy" inside the decline was read as advice |
| **Correct headline, wording not listed** | 4 | "underperforming", "came out 1.76 points ahead", "a relative gain of 1.76 points", and a 2022 headline that gives the active return (−4.11 points) only as a number |

Two of the 9 are the analyst's; seven are the scorer's keyword matching. The fall in refusal accuracy is entirely scorer misses: every out-of-scope answer in run 2 declined. The drop in unsupported numbers is partly the hyphen fix: correct "N-point" figures no longer count as failures. It is partly the renamed field: no answer misread the active return. And the first draft is a model output, so some of the change is run-to-run variation.

**Not fixed after run 2.** Every run finds new wordings for the same correct answer, so widening the phrase lists again would tune the scorer to the answers it has seen. Direction and decline scoring by keyword is the weakest part of this evaluation. The 7 misses are recorded here, not patched. The structural options are in "Limitations and next".

## The AI engineer's view

The most useful result is the first-draft rate: 13% of numbers in first drafts fail the check, against 2% after one retry. A single model call is not reliable enough to show, and the check-and-retry loop is doing real work. That loop is cheap (41 of 90 answers needed it, and the median answer still cost $0.0015).

The second lesson is that an evaluation has its own bugs, and they inflate or deflate the score as surely as the model's. The review found twelve before the run. The results show at least four more: two phrase lists, a hyphen and a decline pattern. The honest response is not to quietly widen the lists until the score rises. It is to publish the score as measured, classify every failure, and fix the stick in the open with a dated entry.

The third lesson is about interfaces. Three of the genuine failures come from one field name, `active_return`, that is correct in code and misleading to a reader. The model read it the way a person would. The fix belongs in the tool, not the prompt.

Run 2 sharpened the second lesson. After one round of fixes, the numeric parts of the scorer are close to the truth (100% numeric accuracy, 0.2% unsupported). The keyword parts still are not: seven of nine failures are wordings no list anticipated. A scorer that matches phrases measures vocabulary as much as correctness. Stopping the list-widening here is the point where fixing the stick would become fitting the stick.

What the agent got wrong:
- It started the first live run before the review had finished, so that run used tools and a scorer later found faulty. It kept the results unread, fixed everything, and reran.
- The report header says "uncommitted changes" for a run made from a clean commit. The untracked results folders tripped the check. The stored code hashes match `b748c7c` exactly. The flag is fixed for future runs, and the stored report is left as produced.
- The report's reason column omitted unsupported numbers for declines; this was fixed, and the run re-scored identically.

## Limitations and next

- **The golden set is small and written by the builder.** Thirty questions, no held-out set. A score near 100% would not prove much, and this one should be read with that in mind.
- **The out-of-scope category is noisy.** One answer moves refusal accuracy by 6.7 points, so the 5-point regression threshold sits inside the noise of a single answer.
- **Faithfulness is pending** until Hrush rates the sample.
- **Direction and decline are scored by keyword**, and run 2 shows the lists miss correct wordings (7 of 9 failures). Options, for a later decision:
  - (a) a fixed verdict line in the answer format ("Verdict: trailed 60/40", "Verdict: declined"), scored exactly;
  - (b) score direction from the sign of the cited expected fact, and leave words out;
  - (c) a person labels every keyword failure.

  (a) changes the analyst's output, so it needs a P11 change and a new run.
- **A number quoted from a tool's source label** ("Step 2") still fails the check.
- **Run 1 re-scores exactly only at `b748c7c`**, the commit its stored hashes name. CI re-scores the latest run scored by the current code.
- **Next: Step 10, the front end**, including the evaluation page that publishes these results.
