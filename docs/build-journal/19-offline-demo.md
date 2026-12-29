# Step 19 (D7a): The dashboard without a connection

*2026-12-29 · prices of 2026-12-24, real headlines saved 2026-12-28 · answers by DeepSeek `deepseek-flash`*

## Goal

Show the dashboard in a room with slow or no internet, without staging anything (P17).

## Status: built and tried with the internet blocked, on the branch `triage`; not merged

The rest of D7 (speed, polish, rehearsal) is still to do.

## What needs a connection

With the network blocked, the portfolio opened, an edit repriced it and the news was ranked again, all as usual. Only new prices, new headlines and the agent need a connection. The first two already gave a reason and left the screen alone. The agent gave no answer.

## How it works

1. **`make demo-pack`** saves the prices, the headlines, the built page and the agent's answers to three questions. Two of them are asked both before and after the demo's edit, so there are five recordings.
2. **`make demo`** checks every file against its hash, repeats the edit and confirms that each answer still fits its screen. Then it starts.
3. **If the model gives no answer,** the page says so and offers the recorded one. The answer and its steps carry the date they were recorded.
4. **If anything on screen is different,** nothing is offered.

## Results

The demo was run twice in a browser with a reset between, and its servers cut off from the internet. All ten recorded answers appeared, each within 0.2 seconds of the question. A question that was not recorded got no answer, as intended. The page asked for nothing outside the computer.

The five recordings cost $0.008. Four passed the number check. **One is flagged, and it is kept:** its first draft called the second story "32% older" than the first, when it is newer. The check caught the number, and the correction did not arrive within the time limit.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Keep the first answer, even if flagged | Ask until one passes | Choosing the best answer would misstate how good the agent is |
| Compare the whole screen before offering an answer | Compare the question only | An answer about another portfolio would be wrong |
| Offer it with a button | Show it at once | The reader first learns that there is no live answer |
| Give up after 20 seconds | Keep 180 | The slowest of 312 answers in the evaluation took 8.5 |

## What went wrong

- **A failed rebuild could have deleted a good pack.** The new one is now checked first, and the old one is deleted last.
- **Reset used the recordings up.** After a rehearsal the last change was the reset itself, so no answer fitted. In the demo, Reset now returns to the screen as it opened.
- **The recording date was hidden on a laptop screen.** The browser test found it in the page's text, though nobody could see it. The test now checks that it is visible at four widths.
- **The search model was kept in a temporary folder** that macOS can clear. It now has its own.

## How it was verified

A separate reviewer broke the code in a copy and found many changes that no test noticed. After new tests, 17 breaks were tried again and all were caught, one of them only after its test was tightened.

## Limitations

- Any other question needs a connection.
- New prices or headlines need a new pack, which asks the questions again.
- The recordings are tied to the screen, not to the agent's code. After a change to the agent, make a new pack.
