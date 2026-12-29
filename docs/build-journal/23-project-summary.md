# Step 23: A project summary to attach to a résumé

*2026-12-29 · [the PDF](../principles-lab-summary.pdf)*

## Goal

Show both tools, and the skills behind them, to a reader who will skim. Four pages, led by diagrams.

## Status: published 2026-12-29; one label corrected in [step 24](24-readme-and-engineering-note.md)

## What changed

- **A four-page PDF** in the style of the other two notes, printed from a page of the site by `make pdf`.
- **One colour code in every diagram:** black for an AI model, white for code, amber for a guardrail, green for what the user gets.
- The boxes and arrows moved to `web/components/diagram.tsx`, so the notes share them.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Each skill beside a measured result | A list of skills | A claim without a result is easy to doubt |
| Show the runs that did not improve, and the limits | Best scores only | An interviewer can find them in the repository |
| Quote one dated news run from the journal | The saved demo's figures | The demo's headlines are not in the repository, so nobody could check them |
| Search results as "15 of 16" | 93.8% | With 16 questions, a decimal suggests more precision than there is |

## What went wrong

A separate reviewer tried to prove the first version wrong and found 13 points. The main ones:

- The build picture suggested that every step used parallel subagents. Only later steps did, and the page now says so.
- MCP and LangChain were drawn as if they passed on checked answers. They pass on the tools.
- It said every scored run was published. One early run, made before review, was set aside, and the page now says so.
- It did not say that the number check confirms figures, not meaning. That now opens the limits.

## How it was verified

Every figure comes from the exported files, and tests compare the main ones. Browser tests check that no sheet overflows and no label leaves its box. Each page was looked at as an image.

## Limitations

The news run is from 28 December 2026 and cannot be recomputed from the repository.
