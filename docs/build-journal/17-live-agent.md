# Step 17 (D5): The agent that answers about the portfolio on screen

*2026-12-28 · answers by DeepSeek `deepseek-flash` · prices as of 2026-12-24*

## Goal

Let Hrush ask about the portfolio on screen and get an answer where every number can be traced to the tool that produced it (P11, P17).

## Status: built, tested and run live, on the branch `triage`; not merged

How often the agent is right has **not** been measured. That is Step D6. The published score of 101 out of 105 belongs to the earlier 12-fund agent, not to this one.

## From a question to an answer

1. **Hold the screen still.** The question is answered about one fixed copy of the portfolio and its news, even if a holding is edited meanwhile.
2. **Ask the model.** It chooses from nine read-only tools. It cannot change the portfolio.
3. **Run the tools.** Ordinary code works out the figures. Each result gets a label: T1, T2 and so on.
4. **Check the draft.** Code compares each number, sign and quote with the tool result it cites.
5. **Correct once.** If something does not match, the model gets one chance to fix it. If it still does not match, the answer is flagged on screen.

Every step appears in the Mechanism panel as it happens, with what was sent and what came back. An answer about an earlier version of the portfolio is marked "Out of date".

The same nine tools are available to other AI programs through MCP (`make mcp-live`, with the dashboard running).

## Results

**One question, start to finish.** Raise the S&P 500 put from 0.27% to 1.50%, then ask "What did my last change do?" The edit took 35 ms and no AI calls. The answer took 3.83 s, 3 AI calls and $0.0015. Its first draft had one number that did not match; after the correction, 11 of 11 numbers and quotes matched.

**Eight trial questions.** Each took 3 to 10 seconds and cost $0.001 to $0.005 at list price. In the last run all eight passed the check, four of them after the correction. The prompt was changed while looking at these questions, so this is a trial and not a score.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| The agent explains a change only when asked | Write a note after every edit | An edit stays at zero AI calls |
| Code checks the answer | Ask a second model to check it | A comparison with the source gives the same result every time |
| One correction, then a visible flag | Retry until it passes | The reader sees when the agent struggled |
| New files for this agent | Extend the published agent | The published evaluation names the exact files it tested |
| Mechanism panel under the table, agent at full height | Panel across the whole page | A long answer and its steps can be read side by side |

## What went wrong

- **Every question after a document search failed.** The search index was not carried over to the next question. The tests had not tried that order.
- **The check passed over numbers it should have caught.** Digits in a headline could hide a wrong figure elsewhere, and figures it could not read were skipped. Unreadable figures now fail.
- **The check could accept the wrong direction.** A loss described as a gain could pass. The holding named in the sentence now decides the sign.
- **Numbers from the question looked verified.** They are now listed as "Repeated from your question, not checked".
- **The first real answers read badly.** Examples were "cost −$1.79m" and calling T-bills invented. The prompt and the tool wording were changed twice (change log 0.29).

## How it was verified

A separate reviewer made 36 deliberate breaks. The tests caught 26 and missed 10. After the fixes, 13 breaks were tried again and all were caught.

All Python tests pass (97% coverage), as do 84 unit tests of the page's code and 227 browser tests, which use made-up data; 13 browser tests are skipped. The MCP tools were listed and called through a real client.

## Limitations and next

- **The check compares figures, not meaning.** An answer can cite the right number and draw the wrong conclusion. One trial answer did: it called the second-ranked headline's net effect larger than the first's.
- Quotes in italics, and quotes under four words with no number, are not checked.
- Closing the page does not cancel a question. Until it finishes, a new one is refused.
- After the server restarts, version numbers begin again, so a page left open may not mark an old answer as out of date.

Next, D6: measure both models. A separate Claude agent labels about 200 fresh headlines to score the reader, and a new set of questions scores this agent.
