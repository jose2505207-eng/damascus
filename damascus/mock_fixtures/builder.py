"""Offline mock 'model' for MOCK_MODEL=1.

The mock builder never calls a network model. For each task it returns the
text of either ``mock/golden.py`` or ``mock/naive.py``, wrapped in a
``python`` fenced code block so the runner's extraction path is exercised
exactly as it would be in real mode.

Selection rule (see tasks/TASK_FORMAT.md):
    - if any of fixture.json's ``regresses_on`` keywords appears in AGENTS.md
        -> return naive.py   (an over-general rule made the model regress here)
    - else if fixture.json's ``hint_keyword`` appears in the current AGENTS.md
        -> return golden.py  (a correct solution)
    - otherwise
        -> return naive.py   (a plausible-but-wrong solution)

The ``regresses_on`` branch is what lets mock mode exercise the eval gate's
*reject/revert* path offline: a rule the improver adds to fix one task can
push these tasks back to their naive (failing) solution, lowering the overall
pass rate so the gate reverts it. See tasks/TASK_FORMAT.md.
"""

from __future__ import annotations

import json
import os
from typing import Optional


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def select_mock_source(task_dir: str, agents_md: str) -> str:
    """Return the raw source text (golden or naive) the mock model 'emits'.

    ``task_dir`` is the path to tasks/<task_id>/. ``agents_md`` is the current
    AGENTS.md text used for this run.
    """
    fixture_path = os.path.join(task_dir, "mock", "fixture.json")
    hint_keyword: Optional[str] = None
    regresses_on: list = []
    if os.path.isfile(fixture_path):
        try:
            fixture = json.loads(_read(fixture_path))
            hint_keyword = fixture.get("hint_keyword")
            regresses_on = fixture.get("regresses_on", []) or []
        except (ValueError, OSError):
            hint_keyword = None
            regresses_on = []

    text = agents_md or ""
    # An over-general rule the improver added regresses this task -> naive.
    regressed = any(bool(kw) and kw in text for kw in regresses_on)
    use_golden = (not regressed) and bool(hint_keyword) and hint_keyword in text
    fname = "golden.py" if use_golden else "naive.py"
    return _read(os.path.join(task_dir, "mock", fname))


def mock_completion(task_dir: str, agents_md: str) -> str:
    """Return the mock 'raw response': the selected source in a python fence.

    This mirrors what a real model would return, so the runner's code
    extraction, sandbox, pytest, transcript and summary paths are IDENTICAL
    between mock and real mode -- only the text source differs.
    """
    source = select_mock_source(task_dir, agents_md)
    return "```python\n" + source + "\n```"
