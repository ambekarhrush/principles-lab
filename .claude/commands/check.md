---
description: Run every check and summarise the state of the project
---

1. Run `make check` (ruff and pytest with coverage).
2. If Step 9 exists, run `make eval`.
3. Summarise for Hrush in under 10 lines: pass or fail, coverage for `plab`, any invariant or evaluation failures, and what changed since the last commit (`git diff --stat`).
4. If anything fails, propose the fix but do not apply it without approval.
