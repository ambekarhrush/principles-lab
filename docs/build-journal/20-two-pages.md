# Step 20 (D7b): Two pages, and the mechanism in one row

*2026-12-29 · prices of 2026-12-24, real headlines saved 2026-12-28*

## Goal

Make it clear within 30 seconds what the dashboard does, and let its mechanism be explained in the words an AI engineer would use.

## Status: built and tried with real data, on the branch `triage`; not merged

The rehearsal and one repeat evaluation of D7 are still to do.

## What changed

1. **Two pages, one portfolio.** Ask the portfolio opens first, with the chat as its centre. News ranker is one click away, and its button says how many headlines the last change moved. The holdings stay on the left of both.
2. **Changing a weight.** Click it, then use the slider, the − and + buttons or the box. The cash left is shown, and Undo takes changes back one at a time.
3. **The mechanism in one row.** Each page names its own stages, from the question to the cited answer, or from the news files to the ranking. Pointing at a stage explains it and gives its technical name. Clicking it opens the full record of the last run.
4. **What the AI cost.** The figure at the top right opens a list of every action, with its model, tokens and cost. Tokens are split into read from the cache, new, thinking and answer.
5. **Links.** Each headline opens its article, and "Ask why" puts the question to the agent.

## One page is an agent, the other is not

| | Ask the portfolio | News ranker |
| --- | --- | --- |
| Who chooses the steps | The model: it calls tools until it can answer | The code: the steps are fixed |
| What the model does | Plans, reads results, writes the answer | Reads one headline at a time into a fixed format |
| What checks it | Code compares every number with its source, and allows one correction | Code refuses a reply that breaks the format or misquotes the headline |
| An edit costs | Nothing until a question is asked | Nothing: the ranking is arithmetic |

There are no subagents, so the page shows none.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Take every time and count from a recorded step | Animate the stages after an edit | An edit takes a few milliseconds. A slower show would be staged (P17) |
| Keep explanations behind the pointer | Print them on the page | The first design gave the mechanism most of the screen and hid the chat |
| Keep both pages loaded | Load each when it is opened | A running question, the scroll position and half-typed text survive the switch |
| Leave the evaluation results out for now | A results panel | Hrush's choice, to keep the page simple. The results are in [step 18](18-live-evaluation.md) |

## What went wrong

- **The first design was rejected.** It opened with a slogan, the mechanism was too large and the chat had gone. The design was then agreed as a mock-up before any of the real page was changed.
- **Closing the weight editor blanked the page.** Newer versions of Chrome return a value from a scrolling call, and React tried to run it. It was found by using the page.
- **Weights were cut off at laptop width.** The browser test had passed, because its invented holdings had short names. It now uses names and amounts as long as the real ones, at five widths.
- **The chat showed through a holding's card.** This too was found by looking, and now has a test.
- **Undo could put back the wrong weight, then stop working.** Three quick presses of − made it remember 50% twice, and the second Undo was refused for ever. The browser test had passed, because its server gave the same reply to every edit. The tests now use a server that keeps the weights it is given.
- **The page claimed things that had not happened.** With the model unreachable, the guardrail showed "0 of 3 replies accepted", though no reply had come. A question still being answered was listed at $0. A price check that found nothing new was shown as a repricing. All three now say what is known, and no more.

## How it was verified

A separate reviewer broke the code in a copy: 16 of its 24 breaks went unnoticed by the tests. New tests were written for these, and 27 breaks were then tried: 22 were caught at once, and four of the other five after more tests. The last one removes a check that the code makes twice. Every page was also looked at with real prices and headlines, at laptop, projector and phone size.

## Limitations

- The explanations need a pointer or a keyboard. On a phone, a tap opens the record instead.
- Undo works by weight. It cannot bring back a contract that was worth less than nothing when it was removed, and it is cleared when the page is loaded again.
- The five recorded answers were made before tokens were split. They are not counted, because they were paid for earlier.
