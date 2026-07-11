-----
-----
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
- Ensure the code is valid Python syntax.  A common error is forgetting to define a module when the prompt asks for one.
- When a file is provided as context (e.g., `solution.py` contains an INCORRECT function), replace the *entire* file content, do not attempt to modify it in place.
- If the prompt asks for a command-line interface (CLI), use `argparse` to handle arguments.
- If the prompt specifies input/output formats (e.g., JSON, CSV), strictly adhere to those formats. Use the `json` or `csv` modules as appropriate.
- Pay close attention to edge cases and error handling.  Consider what might happen with invalid or unexpected input.
- If the prompt asks for a class, ensure all methods have `self` as the first argument.
- When a prompt asks to implement a function, ensure the function returns a value, even if it's `None`.
- If the prompt provides example input and output, use these examples to guide your implementation and to test your solution.
- Do not include any comments or docstrings unless explicitly requested by the prompt.

<!-- The improver appends task-specific rules below this line. -->

-----
-----
