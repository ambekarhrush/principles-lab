# Step 22: The dashboard on the public site

*2026-12-29 · [the page](https://ambekarhrush.github.io/principles-lab/dashboard/)*

## Goal

Let someone who only has the website see what the live dashboard does and how well it works.

## Status: published 2026-12-29

## What changed

- **A page about the dashboard.** It shows a dated picture of a real answer, explains the two systems, lists every scored run and quotes one real mistake.
- **A menu entry**, and a card on the home page.

## Decisions

| Decision | Alternatives | Why |
| --- | --- | --- |
| Describe the dashboard | Put it online with a server | It has no login or limit on use, and every question costs money |
| A picture with its date | A copy that replays saved steps | A copy that looks live would mislead (P17) |
| List all five runs | Show the best one | The later runs did not improve, and a reader should see that |
| Quote a mistake that code let through | Describe the weakness in general | It shows what the number check cannot catch |

## What went wrong

- **GitHub's tests failed on the first push of the dashboard.** The same tests had passed in a clean copy on this computer, but they were started as `python -m pytest`, which also searches the project folder for shared code. GitHub starts them as `pytest`, which does not. A setting now makes both behave the same, and clean copies are tested with GitHub's own command.
- **The export refused the new page at first.** The ends of a range were called `low` and `high`, which are also names of price columns. The fields were renamed, and the check was left as strict as it was.

- **The first text claimed too much.** It said the agent gives "a source for every number", and did not say that its tests use invented headlines or that no question was new in the last run. A separate reviewer found these. Each run now says what came before it.

## How it was verified

Every figure on the page is compared with the committed run it comes from. The reviewer made eight deliberate breaks and three went unnoticed. The tests were tightened, and those three are now caught. Browser tests cover the page at desktop and phone size, in light and dark mode, and confirm that it has no control that looks live.

## Limitations

The picture is fixed. It shows the page as it was on 29 December 2026 and will not follow later changes.
