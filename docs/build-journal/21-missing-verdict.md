# Step 21 (D7c): The missing verdict line, and a second retest

*2026-12-29 · DeepSeek `deepseek-flash` · judged by ten Claude Opus agents*

## Goal

Every answer should end with its verdict line. Repair the answers that leave it out, then ask all 64 questions again to see what changed.

## Status: built and measured, on the branch `triage`; not merged

**The fault is fixed and the score did not improve.** No answer lacked its verdict line, against 5 of 192 before. The share of good answers stayed within its range of error.

## Results

An answer counts only if it passes the checks in code *and* a judge finds its meaning sound.

| Questions | Run | Passed by code | Judged sound | Both (95% range) |
| --- | --- | --- | --- | --- |
| First 40 | Before | 114 of 120 | 105 of 120 | 100 of 120: 83.3% (76.7 to 89.2) |
| First 40 | [Now](../../evals/live/results/desk-20261229-122505-65619e6/report.md) | 113 of 120 | 105 of 120 | **99 of 120: 82.5%** (74.2 to 90.0) |
| Later 24 | Before | 65 of 72 | 66 of 72 | 59 of 72: 81.9% (70.8 to 91.7) |
| Later 24 | [Now](../../evals/live/results/desk-fresh-20261229-122501-65619e6/report.md) | 65 of 72 | 61 of 72 | **56 of 72: 77.8%** (65.3 to 87.5) |

Neither set of questions is new any more. "Before" is the retest in [step 18](18-live-evaluation.md).

**Most of the drop in missing lines was luck.** Only one of the 192 answers came without its line and had to be asked for it. That answer then passed. The model gave the other 191 unprompted.

The median answer took 4.5 and 5.4 seconds, against 3.0 and 3.7 before, with a similar number of tokens. The cause is not known. The run cost $0.40.

## What changed

If the answer has no verdict line, the agent asks the model once more, for that line alone. The reply is used only if it is a single valid line. The request may take 5 seconds at most, and if it fails the answer is shown as it was. The system prompt, the tools and the scoring did not change.

## What still fails

- **"Yes" instead of "answered".** Asked which holdings do something, the agent sometimes gives a yes-or-no verdict. This is a wrong verdict, not a missing one, so the repair leaves it alone.
- **The industrial company's value is explained wrongly.** Three answers treat the $2.01m holding as the 0.4% stake. The stake is worth $1.57m, and the portfolio holds 1.28 units of it.
- **Some sentences are true but not shown by a result.** The instructions tell the agent that invented terms are "valued from real market levels". The tool results it cites do not always say so, and the judge sees only the results. It objected to the phrase in four answers and accepted it in most of the others. The scores stand as judged.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Ask for the line alone | Ask for the whole answer again | The answer has already been checked; a second one might differ |
| Leave a wrong verdict as it is | Ask again until it fits | It would hide a real mistake |
| Count the repairs in the report | Report only the score | A repaired answer is not one that was complete |

## What went wrong

- **The judges shared a folder.** Several wrote a helper script with the same name, so some saw answers from another judge's file. None saw a verdict. Each reported it and read its own file again. Afterwards, code confirmed that every file covers exactly its own answers and that every quoted sentence is in the answer it is quoted from. Next time each judge gets its own folder.
- **Step 18 gave a wrong reason for one failure.** It said that one question failed three times for a missing line. The line was missing once; the other two times it said "yes" instead of "answered". It has been corrected.

## Limitations

The judge is a model, and a second reading of the same answers could differ. With 24 questions, three answers more or fewer is well inside the range.
