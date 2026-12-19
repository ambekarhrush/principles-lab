# Harness log

How Principles Lab is being built with an AI coding agent. This is the raw material for the final "how it was built" visual and PDF.

## The harness

| Piece | File | Role |
| --- | --- | --- |
| Working agreement | `CLAUDE.md` | Standing rules: principles before code, tests before code, numbers from code, point-in-time data, public data only, honesty |
| Plan a step | `.claude/commands/step.md` | Plans each step from the spec and waits for approval |
| Document a step | `.claude/commands/journal.md` | Writes the journal entry and this log |
| Check everything | `.claude/commands/check.md` | Lint, tests, coverage, evals, summary |
| Independent reviewer | `.claude/agents/principles-reviewer.md` | A sceptical second-line review against the principles; does not edit |
| Test writer | `.claude/agents/test-writer.md` | Writes tests from hand-checked examples before the code exists |
| Guardrail hook | `.claude/settings.json` | Runs lint and tests after every edit; blocks reading `.env` |
| CI | `.github/workflows/ci.yml` | Same checks on every push |

The design mirrors the platform itself: write the principles, test them, automate, and keep a separate checker from the builder.

## Log

| Date | Step | Tools used | What the agent got wrong or Hrush corrected | Fix |
| --- | --- | --- | --- | --- |
| 2026-12-19 | 0 | Planning in Claude chat; repo, principles, config, tests and CI generated; harness files added | Spec's mockup quoted a 2000–2026 back-test, but several ETFs only launched in 2007 | Back-test start set to 2008 in `PRINCIPLES.md` and `plab/config.py` |
