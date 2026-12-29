# Step 18 (D6): How often the live portfolio's two models are right

*2026-12-28 · both models are DeepSeek `deepseek-flash` · labels and judging by separate Claude agents*

## Goal

Measure the headline reader and the agent apart, publish the failures, and fix what the measurement shows (P12).

## Status: measured, on the branch `triage`; not merged

## Results

**The agent.** An answer counts only if it passes the checks in code *and* a judge finds its meaning sound. Each question was asked three times, about one fixed portfolio with invented headlines.

| Run | Passed by code | Judged sound | Both (95% range) |
| --- | --- | --- | --- |
| First run, 40 questions | 108 of 120 | 90 of 120 | **80 of 120: 66.7%** (57.5 to 75.0) |
| After the fix, same 40 | 114 of 120 | 105 of 120 | **100 of 120: 83.3%** (76.7 to 89.2) |
| After the fix, 24 new questions | 65 of 72 | 66 of 72 | **59 of 72: 81.9%** (70.8 to 91.7) |

The new questions are the fairer figure, because the fix was written after reading the first 40. They were written before the retest, by a separate agent that had seen no answers, scores or prompt. The median answer took 3 to 4 seconds and cost about $0.002.

**The headline reader.** Its settings were chosen on one half of the labelled headlines. The other half was scored once.

| Held-out half, 200 headlines | Reader | Keyword baseline |
| --- | --- | --- |
| Important headlines listed | 93% (63 to 100) | 48% (22 to 88) |
| Listed headlines that belong | 91% (74 to 98) | 59% (39 to 81) |
| Headlines that belong, listed | 71% (52 to 89) | 48% (31 to 69) |
| Right market and direction | 91% (73 to 98) | 64% (41 to 85) |
| Same severity | 57% (39 to 74) | 29% (17 to 46) |

On F1, which combines the second and third rows, it scored 80% against 53%: 26.4 points better (12.4 to 40.6).

## What still fails

- **The agent draws wrong comparisons.** All expected figures were right in value and sign. The errors are in the words around them, such as calling an effect the biggest when it was not.
- **It sometimes explains instead of declining.** On the new questions it declined 4 of 6 out-of-scope requests properly.
- **It sometimes leaves out the verdict line, or gives the wrong one.** One new question failed all three times: once with no line, and twice with "yes" where "answered" was due. *(Corrected in [step 21](21-missing-verdict.md), which also repairs the missing line.)*
- **The free filter before the reader is weak.** It kept an estimated 26% of the headlines that belong (4 to 86). The range is wide because only 5 were found among the 120 dropped headlines that were labelled. The reader cannot find what the filter has thrown away.

## What was fixed

| Problem | Fix |
| --- | --- |
| The agent gave right numbers the wrong meaning | Each tool result says what its totals cover, and the agent may compare or give a cause only if a result shows it (0.34) |
| A dividend looked like a loss | It is put back into the holding on the day the price drops (0.35) |
| Rates published late never reached the day change | The last close is valued on the levels in use at the time, so daily changes add up (0.35) |
| The page hung while headlines were being read | It shows the last finished screen without waiting (0.35) |

The last three came from a code review, not from the evaluation. None changes a figure on the prices of 2026-12-24, and the agent was not scored again after them. One note it reads, on what the day change covers, was corrected with them.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Judge every answer | Judge one of each three | 24 wrong answers written by a reviewer had passed by code alone |
| Turn thinking on for the reader | Keep it off, about four times cheaper | Better on the development half, by 12.1 points of F1 (2.2 to 23.5) |
| Write new questions for the retest | Ask only the old ones | A fix can fit the questions it was written from |

## What went wrong

- **Code checks alone overstated the agent.** They passed 90% on the first run; with the judge it was 67%.
- **The gain from thinking was not confirmed.** On the held-out half it was 2.5 points, within the noise. The setting stays, because it was chosen before that half was read.
- **A new test failed on good code,** which made a set of deliberate breaks look caught when they were not. It was rewritten and the breaks run again.

## Limitations and next

- Labels and judgements come from a model, not a person. Nine of the first run's 30 objections were checked against the raw results, and all nine held.
- The held-out half is now used. Any later change to the reader needs new headlines.
- Few headlines are important: 16 of the 200. That is why the ranges are wide.
- The live server has no login or request limit. It must not be put online as it is.

Next, D7: speed, polish, an offline fallback and a rehearsal.

Full reports: [first run](../../evals/live/results/desk-20261228-165147-456cb0f/report.md) · [same questions again](../../evals/live/results/desk-20261228-172252-c2492d9/report.md) · [new questions](../../evals/live/results/desk-fresh-20261228-172151-c2492d9/report.md) · [reader, development](../../evals/live/results/reader-development-20261228-164428-c19b285/report.md) · [reader, held-out](../../evals/live/results/reader-held_out-20261228-170701-6933bce/report.md)
