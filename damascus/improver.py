"""Damascus improver — reads benchmark failures and rewrites AGENTS.md.

The improver is the *only* component allowed to change the rules injected into
the builder's prompt, and it may change *only* ``AGENTS.md``. That invariant is
enforced in code by :func:`guarded_write` — every write of rules goes through
it, and a write aimed at any path other than the configured AGENTS.md raises.

Two subcommands (argparse)::

    python -m damascus.improver propose --run <run_dir> --agents AGENTS.md
    python -m damascus.improver gate --prev-rate R --prev-agents <path> \
        --new-run <new_run_dir> --agents AGENTS.md

Everything is deterministic and offline under ``MOCK_MODEL=1``; real mode swaps
in the OpenAI-compatible endpoint and nothing else changes.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import sys
from pathlib import Path
from typing import Optional

from damascus import ledger
from damascus.schema import ImproverInfo, RunSummary

LEARNED_HEADER = "## Task-specific rules (learned)"


# --------------------------------------------------------------------------- #
# Path guard — the code-level enforcement of "the improver may only edit
# AGENTS.md". Nothing writes rules except through this function.
# --------------------------------------------------------------------------- #
class GuardError(PermissionError):
    """Raised when a rules write targets anything but the configured AGENTS.md."""


def guarded_write(path: str, text: str, agents_path: str) -> None:
    """Write ``text`` to ``path`` iff ``path`` is the configured AGENTS.md.

    ``agents_path`` is the single file the improver is permitted to edit. Any
    other target raises :class:`GuardError`. This is the enforcement point for
    Damascus non-negotiable #2.
    """
    if os.path.abspath(path) != os.path.abspath(agents_path):
        raise GuardError(
            f"improver may only write the configured AGENTS.md "
            f"({os.path.abspath(agents_path)!r}); refusing to write "
            f"{os.path.abspath(path)!r}"
        )
    Path(path).write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _load_summary(run_dir: str) -> RunSummary:
    text = Path(run_dir, "summary.json").read_text(encoding="utf-8")
    return RunSummary.from_json(text)


def _failing_task_ids(summary: RunSummary) -> list[str]:
    return sorted(r.task_id for r in summary.results if not r.passed)


def _mock_enabled() -> bool:
    return os.environ.get("MOCK_MODEL", "") == "1"


# --------------------------------------------------------------------------- #
# propose — mock branch
# --------------------------------------------------------------------------- #
def _append_learned_rules(current: str, rules: list[tuple[str, str]]) -> str:
    """Return AGENTS.md text with new ``- <keyword>: <gotcha>`` bullets appended.

    A keyword already present anywhere in the text is skipped (idempotent across
    cycles). The learned section header is created on first use.
    """
    text = current.rstrip("\n")
    lines: list[str] = []

    have_header = LEARNED_HEADER in text
    for keyword, gotcha in rules:
        if keyword and keyword in text:
            continue  # already addressed in a previous cycle
        lines.append(f"- {keyword}: {gotcha}")

    if not lines:
        return current  # nothing new to add; leave file untouched

    parts = [text, ""]
    if not have_header:
        parts += [LEARNED_HEADER, ""]
    parts += lines
    return "\n".join(parts) + "\n"


def _read_fixture(tasks_dir: str, task_id: str) -> tuple[str, str]:
    """Return ``(hint_keyword, gotcha)`` from tasks/<task_id>/mock/fixture.json."""
    fx_path = Path(tasks_dir, task_id, "mock", "fixture.json")
    data = json.loads(fx_path.read_text(encoding="utf-8"))
    return data.get("hint_keyword", ""), data.get("gotcha", "")


def _propose_mock(run_dir: str, agents_path: str, tasks_dir: str) -> None:
    summary = _load_summary(run_dir)
    failing = _failing_task_ids(summary)
    if not failing:
        return  # nothing to fix

    # Address only the first ceil(n/2) failures THIS cycle so the pass-rate
    # curve climbs gradually over multiple cycles instead of 0 -> 100 in one.
    n_addr = math.ceil(len(failing) / 2)
    addressed = failing[:n_addr]

    rules: list[tuple[str, str]] = []
    for task_id in addressed:
        try:
            keyword, gotcha = _read_fixture(tasks_dir, task_id)
        except FileNotFoundError:
            continue
        rules.append((keyword, gotcha))

    current = Path(agents_path).read_text(encoding="utf-8")
    new_text = _append_learned_rules(current, rules)
    guarded_write(agents_path, new_text, agents_path)


# --------------------------------------------------------------------------- #
# propose — real branch
# --------------------------------------------------------------------------- #
def _failure_digest(run_dir: str, summary: RunSummary, max_tasks: int = 8) -> str:
    """Build a compact digest of failing tasks: prompt + pytest output."""
    chunks: list[str] = []
    failing = [r for r in summary.results if not r.passed][:max_tasks]
    for r in failing:
        prompt = ""
        pytest_out = ""
        tpath = Path(run_dir, r.transcript) if r.transcript else None
        if tpath and tpath.exists():
            try:
                t = json.loads(tpath.read_text(encoding="utf-8"))
                prompt = (t.get("prompt") or "").strip()
                pytest_out = (t.get("pytest_stdout") or "").strip()
            except (json.JSONDecodeError, OSError):
                pass
        chunks.append(
            f"### Task: {r.task_id} "
            f"(tests {r.tests_passed}/{r.tests_total})\n"
            f"PROMPT:\n{prompt[:1500]}\n\n"
            f"PYTEST OUTPUT:\n{pytest_out[:1500]}\n"
        )
    return "\n".join(chunks)


def _call_model(system_prompt: str, user_prompt: str) -> str:
    from openai import OpenAI

    base_url = os.environ.get("BASE_URL", "http://localhost:8000/v1")
    model = os.environ.get("MODEL", "google/gemma-3-27b-it")
    api_key = os.environ.get("API_KEY", "EMPTY")

    client = OpenAI(base_url=base_url, api_key=api_key)
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )
    return resp.choices[0].message.content or ""


def _strip_code_fences(text: str) -> str:
    """If the response is wrapped in a ``` fence, return the inner content."""
    s = text.strip()
    if not s.startswith("```"):
        return s
    lines = s.splitlines()
    # drop first fence line (``` or ```markdown)
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    # drop trailing fence line
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip() + "\n"


def _propose_real(run_dir: str, agents_path: str) -> None:
    summary = _load_summary(run_dir)
    current = Path(agents_path).read_text(encoding="utf-8")
    digest = _failure_digest(run_dir, summary)

    system_prompt = (
        "You maintain AGENTS.md — a short rules file injected into a coding "
        "agent's prompt before every task. You are given the current AGENTS.md "
        "and a digest of tasks the agent FAILED (each with the task prompt and "
        "the pytest output). Return a REVISED, COMPLETE AGENTS.md in Markdown "
        "that keeps the existing rules and ADDS concrete, general rules that "
        "would fix these failures. Do not reference task ids or hardcode "
        "answers. Output ONLY the Markdown for the file, no commentary."
    )
    user_prompt = (
        f"CURRENT AGENTS.md:\n-----\n{current}\n-----\n\n"
        f"FAILING TASKS DIGEST:\n{digest}\n"
    )
    raw = _call_model(system_prompt, user_prompt)
    new_text = _strip_code_fences(raw)
    if not new_text.strip():
        new_text = current  # never blank the file on an empty response
    guarded_write(agents_path, new_text, agents_path)


def cmd_propose(args: argparse.Namespace) -> int:
    run_dir = args.run
    agents_path = args.agents
    summary = _load_summary(run_dir)

    if _mock_enabled():
        _propose_mock(run_dir, agents_path, args.tasks)
    else:
        _propose_real(run_dir, agents_path)

    # Print the previous pass_rate so the loop can carry it into the gate.
    print(summary.pass_rate)
    return 0


# --------------------------------------------------------------------------- #
# gate — eval gate: keep or revert, and record the outcome
# --------------------------------------------------------------------------- #
def cmd_gate(args: argparse.Namespace) -> int:
    prev_rate = float(args.prev_rate)
    prev_agents = args.prev_agents
    new_run = args.new_run
    agents_path = args.agents

    summary = _load_summary(new_run)
    new_rate = float(summary.pass_rate)
    accepted = new_rate >= prev_rate

    # Unified diff of the AGENTS.md change (prev snapshot vs current file).
    prev_text = Path(prev_agents).read_text(encoding="utf-8").splitlines(keepends=True)
    new_text = Path(agents_path).read_text(encoding="utf-8").splitlines(keepends=True)
    diff = "".join(
        difflib.unified_diff(
            prev_text, new_text, fromfile="a/AGENTS.md", tofile="b/AGENTS.md"
        )
    )
    diff_path = Path(new_run, "agents_diff.patch")
    diff_path.write_text(diff, encoding="utf-8")

    verdict = "accepted" if accepted else "rejected, reverted"
    reason = f"pass_rate {prev_rate:.2f} -> {new_rate:.2f} ({verdict})"

    summary.improver = ImproverInfo(
        applied=True,
        accepted=accepted,
        reason=reason,
        prev_pass_rate=prev_rate,
        new_pass_rate=new_rate,
        diff="agents_diff.patch",
    )
    Path(new_run, "summary.json").write_text(summary.to_json(), encoding="utf-8")

    # Record the decision in the runs/ ledger (one JSONL line per proposal).
    ledger.append_decision(
        str(Path(new_run).parent), summary.run_id, accepted, reason,
        prev_rate, new_rate, diff,
    )

    if not accepted:
        # Revert AGENTS.md to the previous snapshot (through the guard).
        restore_text = Path(prev_agents).read_text(encoding="utf-8")
        guarded_write(agents_path, restore_text, agents_path)

    print("ACCEPT" if accepted else "REJECT")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="damascus.improver")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prop = sub.add_parser("propose", help="rewrite AGENTS.md from run failures")
    p_prop.add_argument("--run", required=True, help="run dir to read failures from")
    p_prop.add_argument("--agents", required=True, help="path to AGENTS.md to edit")
    p_prop.add_argument("--tasks", default="tasks", help="tasks dir (mock fixtures)")
    p_prop.set_defaults(func=cmd_propose)

    p_gate = sub.add_parser("gate", help="eval gate: keep or revert AGENTS.md")
    p_gate.add_argument("--prev-rate", required=True, help="baseline pass_rate")
    p_gate.add_argument("--prev-agents", required=True, help="previous AGENTS.md snapshot")
    p_gate.add_argument("--new-run", required=True, help="candidate run dir")
    p_gate.add_argument("--agents", required=True, help="path to AGENTS.md to edit")
    p_gate.set_defaults(func=cmd_gate)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
