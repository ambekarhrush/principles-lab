---
description: Write the build-journal entry and harness log for a finished step
argument-hint: <step number>
---

Step $ARGUMENTS is built and `make check` passes. Document it.

1. Create `docs/build-journal/<two-digit step>-<short-name>.md` following the five-part format in `docs/build-journal/README.md`: Goal · Decisions (table with alternatives and why) · What was built · How it was verified · The AI engineer's view · Limitations and next.
2. Use real numbers from the tests and outputs; never invent results.
3. Append one row to `docs/build-journal/HARNESS.md`: date, step, commands and subagents used, what the agent got wrong or Hrush corrected, and the fix.
4. Update the status table in `docs/build-journal/README.md`, the status fields in `PRINCIPLES.md`, and the relevant section of `METHODOLOGY.md`.
5. Show Hrush the entry for review.
