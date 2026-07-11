# AGENTS.md — rules for the builder

These rules are injected into the builder model's prompt before every task.
**This is the only file the improver is allowed to edit.** It starts small on
purpose: watch it grow as Damascus learns from its own failures.

## Output contract

- Return exactly one Python solution inside a single ```python ...``` fenced
  block. No prose outside the block.
- Put the whole solution in a module named `solution` (the code is saved as
  `solution.py`). Implement the exact function/class/CLI names the prompt asks
  for, with the exact signatures.

## General guidance

- Write correct, readable Python 3.11+. Use type hints.
- Do not add extra dependencies; the standard library is enough.

<!-- The improver appends task-specific rules below this line. -->
