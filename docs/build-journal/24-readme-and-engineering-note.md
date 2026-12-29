# Step 24: The README and the engineering note, brought up to date

*2026-12-29 · [README](../../README.md) · [engineering note](../principles-lab-agent-harness.pdf)*

## Goal

The repository's first page and its engineering note were written before the live dashboard. Make both cover the two tools, and make the README tell the same story as the [project summary](23-project-summary.md).

## Status: built, reviewed and tested

## What changed

- **README.** It follows the summary: one diagram of both tools, each skill beside its result, then the two tools, every scored run of the dashboard's agent, the limits, and how it was built. Its diagrams are images saved from the summary's own page by `make pdf`.
- **Engineering note.** Four pages instead of three. The new page covers the dashboard: its two systems, its rules, all five scored runs, and one answer that passed the checks in code and was still wrong.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Text and tables, with images only for diagrams | Four pictures of the PDF's pages | Text can be searched, copied and read by a screen reader |
| A test compares the README's figures with the export | Check them by eye | The README is typed by hand, so it can go out of date unnoticed |
| No count of daily briefs in the README | "7 of 7" | It would be wrong the next morning; the README links to the log |

## What went wrong

- **The summary published a wrong label.** It said that the free filter kept 26% of the *important* headlines. That is the share of headlines that could move a market. For important ones the estimate is 8%, and it rests on one dropped example. The figure had been exported without a name that said which it was. Both are now exported and stated.
- **The methodology was out of date.** It said that combined search had not beaten both single searches, after a rebuild in which it had, by one question.
- **The reviewer found wording that was true of only one part.** Examples: "none can call one", true of the headline reader but not of the agent, which also sees headlines; a cost comparison between runs of 90 and 105 answers; research-agent results in a table that covers both agents.
- **A table ran past the margin** and the first version of its new test missed it. The test now measures the margin too.

## How it was verified

A separate reviewer, read-only, compared the sentences with the code, the results and this journal. Its findings were corrected. Export, unit and browser tests cover the figures, the page limits and the diagrams' labels. The README was rendered with GitHub's own formatter and looked at, as was every changed page.

## Limitations

The README's test covers its main figures, not every sentence. The build counts in the engineering note still cover steps 1 to 12 only, and say so.
