"""Damascus MCP server — a thin adapter over the Damascus internals.

Tools shell out to the exact CLIs ``loop.sh`` uses (``python -m
damascus.runner`` / ``python -m damascus.improver``) or read the committed
``runs/`` artifacts directly. Nothing here duplicates runner/improver logic,
and no tool can write to ``tasks/`` or ``tests/`` (the only mutations are
``runs/`` artifacts and AGENTS.md updates via the existing guarded improver).
"""

from __future__ import annotations

import difflib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Annotated, Any, Optional

from pydantic import Field

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

# --------------------------------------------------------------------------- #
# Paths + config
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent  # /app/damascus
RUNS_DIR = REPO_ROOT / "runs"
AGENTS_PATH = REPO_ROOT / "AGENTS.md"
LEDGER_PATH = RUNS_DIR / "ledger.jsonl"

DEFAULT_BASE_URL = "http://localhost:8000/v1"

MOCK_TIMEOUT_S = 120
REAL_TIMEOUT_S = 900
ENDPOINT_PROBE_TIMEOUT_S = 5

mcp = FastMCP("damascus")

# --------------------------------------------------------------------------- #
# Helpers (read-only over runs/ artifacts)
# --------------------------------------------------------------------------- #


def _redact(text: str) -> str:
    """Strip the API key from anything surfaced to the client."""
    key = os.environ.get("API_KEY", "")
    if key and key != "EMPTY":
        text = text.replace(key, "***")
    return text


def _load_summary_path(path: Path) -> Optional[dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _all_summaries() -> list[dict[str, Any]]:
    """All runs/<id>/summary.json dicts, sorted newest-first by timestamp."""
    out: list[dict[str, Any]] = []
    if RUNS_DIR.is_dir():
        for d in RUNS_DIR.iterdir():
            if not d.is_dir():
                continue
            s = _load_summary_path(d / "summary.json")
            if s is not None:
                out.append(s)
    out.sort(key=lambda s: (s.get("timestamp", ""), s.get("run_id", "")), reverse=True)
    return out


def _recent_run_ids(n: int = 5) -> list[str]:
    return [s["run_id"] for s in _all_summaries()[:n]]


def _require_run(run_id: str) -> tuple[Path, dict[str, Any]]:
    """Return (run_dir, summary) or raise an actionable tool error."""
    run_dir = RUNS_DIR / run_id
    summary = _load_summary_path(run_dir / "summary.json")
    if summary is None:
        recent = ", ".join(_recent_run_ids()) or "(no runs yet)"
        raise ToolError(
            f"Unknown run_id {run_id!r}. The 5 most recent valid run ids are: {recent}. "
            f"Use damascus_list_runs to browse all runs."
        )
    return run_dir, summary


def _load_transcript(run_dir: Path, task_id: str) -> Optional[dict[str, Any]]:
    return _load_summary_path(run_dir / "transcripts" / f"{task_id}.json")


def _tail_lines(text: str, n: int = 5) -> str:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return "\n".join(lines[-n:])


def _truncate_field(text: str, budget: int) -> str:
    """Keep the head and tail of a long field, with an explicit marker."""
    text = text or ""
    if len(text) <= budget:
        return text
    dropped = len(text) - budget
    head = int(budget * 0.6)
    tail = budget - head
    return f"{text[:head]}\n[... truncated {dropped} chars ...]\n{text[-tail:]}"


# --------------------------------------------------------------------------- #
# Ledger (contract: runs/ledger.jsonl; fallback derives from summaries)
# --------------------------------------------------------------------------- #


def _parse_patch(patch_path: Path) -> tuple[list[str], list[str]]:
    """Return (added, removed) rule lines from a unified diff patch."""
    added: list[str] = []
    removed: list[str] = []
    try:
        lines = patch_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return added, removed
    for ln in lines:
        if ln.startswith("+++") or ln.startswith("---"):
            continue
        if ln.startswith("+") and ln[1:].strip():
            added.append(ln[1:].strip())
        elif ln.startswith("-") and ln[1:].strip():
            removed.append(ln[1:].strip())
    return added, removed


def _derive_ledger() -> list[dict[str, Any]]:
    """Derive ledger entries from committed runs/*/summary.json improver fields.

    Version 1 is the seed AGENTS.md; each improver proposal consumes the next
    version number in timestamp order (2, 3, ...). This is real committed data,
    not fabrication.
    """
    proposals = [s for s in _all_summaries() if s.get("improver")]
    proposals.sort(key=lambda s: (s.get("timestamp", ""), s.get("run_id", "")))
    entries: list[dict[str, Any]] = []
    version = 2
    for s in proposals:
        imp = s["improver"]
        added, removed = _parse_patch(RUNS_DIR / s["run_id"] / "agents_diff.patch")
        entries.append(
            {
                "version": version,
                "run_id": s["run_id"],
                "timestamp": s["timestamp"],
                "accepted": bool(imp.get("accepted")),
                "reason": imp.get("reason", ""),
                "prev_pass_rate": imp.get("prev_pass_rate"),
                "new_pass_rate": imp.get("new_pass_rate"),
                "added": added,
                "removed": removed,
            }
        )
        version += 1
    return entries


def _ledger_entries() -> list[dict[str, Any]]:
    """Entries oldest-first, from runs/ledger.jsonl or the derivation fallback."""
    if LEDGER_PATH.is_file():
        entries = []
        for line in LEDGER_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if entries:
            return entries
    return _derive_ledger()


# --------------------------------------------------------------------------- #
# Subprocess plumbing (the ONLY mutation path: the existing guarded CLIs)
# --------------------------------------------------------------------------- #


def _check_endpoint() -> None:
    """Fast pre-check that the model endpoint answers before a real-mode run."""
    base_url = os.environ.get("BASE_URL", DEFAULT_BASE_URL)
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, method="GET")
    api_key = os.environ.get("API_KEY", "")
    if api_key:
        req.add_header("Authorization", "Bearer " + api_key)
    try:
        with urllib.request.urlopen(req, timeout=ENDPOINT_PROBE_TIMEOUT_S):
            return
    except urllib.error.HTTPError:
        return  # the server answered (even 4xx) -> reachable
    except Exception:
        raise ToolError(
            f"Model endpoint {base_url} is unreachable. Start vLLM "
            f"(vllm serve <model> --port 8000) or call with mock=True for the "
            f"offline deterministic mode."
        )


def _invoke(args: list[str], mock: bool) -> str:
    """Run a damascus CLI in the repo root, passing env through. Returns stdout."""
    env = dict(os.environ)
    if mock:
        env["MOCK_MODEL"] = "1"
    else:
        env.pop("MOCK_MODEL", None)
    timeout = MOCK_TIMEOUT_S if mock else REAL_TIMEOUT_S
    cmd = [sys.executable, "-m"] + args
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ToolError(f"`{' '.join(args)}` timed out after {timeout}s.")
    if proc.returncode != 0:
        detail = _redact((proc.stderr or proc.stdout or "").strip()[-1000:])
        raise ToolError(f"`{' '.join(args)}` failed (exit {proc.returncode}): {detail}")
    return proc.stdout


def _final_line(stdout: str) -> str:
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        raise ToolError("runner produced no output; cannot locate the run directory.")
    return lines[-1]


def _run_benchmark_pass(cycle: int, mock: bool) -> tuple[str, dict[str, Any]]:
    """One `python -m damascus.runner` pass. Returns (run_dir_rel, summary)."""
    stdout = _invoke(
        ["damascus.runner", "--tasks", "tasks/", "--out", "runs/", "--cycle", str(cycle)],
        mock,
    )
    run_dir_rel = _final_line(stdout)  # e.g. "runs/20260711-113436"
    summary = _load_summary_path(REPO_ROOT / run_dir_rel / "summary.json")
    if summary is None:
        raise ToolError(f"runner reported {run_dir_rel} but no summary.json was found there.")
    return run_dir_rel, summary


def _benchmark_result(summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": summary["run_id"],
        "pass_rate": summary["pass_rate"],
        "num_passed": summary["num_passed"],
        "num_tasks": summary["num_tasks"],
        "results": [
            {"task_id": r["task_id"], "passed": r["passed"]} for r in summary.get("results", [])
        ],
    }


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
    )
)
def damascus_run_benchmark(
    mock: Annotated[
        bool,
        Field(
            description=(
                "True = offline deterministic mock model, finishes in seconds, no "
                "network/GPU needed. False = call the real model endpoint (BASE_URL), "
                "takes ~1-2 minutes per pass. Example: true"
            )
        ),
    ] = False,
) -> dict[str, Any]:
    """Run one full benchmark pass with the current AGENTS.md rules.

    mock=True finishes in seconds and runs fully offline (deterministic mock
    model); mock=False calls the configured model endpoint and takes about
    1-2 minutes. Writes a new runs/<run_id>/ directory; never modifies
    AGENTS.md, tasks/ or tests/. Returns run_id, pass_rate, num_passed,
    num_tasks and per-task pass/fail results.
    """
    if not mock:
        _check_endpoint()
    _, summary = _run_benchmark_pass(cycle=0, mock=mock)
    return _benchmark_result(summary)


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
    )
)
def damascus_improve(
    cycles: Annotated[
        int,
        Field(
            ge=1,
            le=3,
            description="Number of improvement cycles to run (1-3). Example: 1",
        ),
    ] = 1,
    mock: Annotated[
        bool,
        Field(
            description=(
                "True = offline deterministic mock (whole cycle finishes in seconds). "
                "False = real model endpoint, ~3-5 minutes PER cycle. Example: true"
            )
        ),
    ] = False,
) -> dict[str, Any]:
    """Run full self-improvement cycle(s): benchmark -> propose -> re-benchmark -> gate.

    Replicates loop.sh: a baseline benchmark pass with the current AGENTS.md,
    then for each cycle the improver proposes a new AGENTS.md from the best
    run's failures, the benchmark re-runs, and the eval gate keeps the change
    only if the pass rate did not drop (otherwise AGENTS.md is reverted).
    Duration: seconds per cycle with mock=True; roughly 3-5 minutes per cycle
    with mock=False. AGENTS.md is only ever written via the path-guarded
    improver. Returns the ledger entries produced, the final pass_rate and the
    best run_id.
    """
    if not mock:
        _check_endpoint()

    known_versions = [e.get("version", 1) for e in _ledger_entries()]
    next_version = max(known_versions, default=1) + 1

    best_run_rel, best_summary = _run_benchmark_pass(cycle=0, mock=mock)
    best_rate = float(best_summary["pass_rate"])
    produced: list[dict[str, Any]] = []

    for i in range(1, cycles + 1):
        _invoke(
            ["damascus.improver", "propose", "--run", best_run_rel, "--agents", "AGENTS.md"],
            mock,
        )
        new_run_rel, new_summary = _run_benchmark_pass(cycle=i, mock=mock)
        gate_out = _invoke(
            [
                "damascus.improver", "gate",
                "--prev-rate", str(best_rate),
                "--prev-agents", f"{best_run_rel}/AGENTS.md",
                "--new-run", new_run_rel,
                "--agents", "AGENTS.md",
            ],
            mock,
        )
        decision = _final_line(gate_out)  # ACCEPT / REJECT
        new_summary = _load_summary_path(REPO_ROOT / new_run_rel / "summary.json") or new_summary
        new_rate = float(new_summary["pass_rate"])

        # Prefer the entry the ledger writer recorded for this run; otherwise
        # build the contract-shaped entry from the run's own artifacts.
        entry = next(
            (e for e in _ledger_entries() if e.get("run_id") == new_summary["run_id"]),
            None,
        )
        if entry is None:
            imp = new_summary.get("improver") or {}
            added, removed = _parse_patch(
                REPO_ROOT / new_run_rel / "agents_diff.patch"
            )
            entry = {
                "version": next_version,
                "run_id": new_summary["run_id"],
                "timestamp": new_summary["timestamp"],
                "accepted": decision == "ACCEPT",
                "reason": imp.get("reason", f"pass_rate {best_rate:.2f} -> {new_rate:.2f}"),
                "prev_pass_rate": imp.get("prev_pass_rate", best_rate),
                "new_pass_rate": imp.get("new_pass_rate", new_rate),
                "added": added,
                "removed": removed,
            }
        produced.append(entry)
        next_version = max(next_version, int(entry.get("version", next_version))) + 1

        if decision == "ACCEPT":
            best_run_rel, best_rate = new_run_rel, new_rate

    return {
        "ledger_entries": produced,
        "final_pass_rate": best_rate,
        "best_run_id": Path(best_run_rel).name,
    }


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def damascus_list_runs(
    limit: Annotated[
        int,
        Field(ge=1, le=100, description="Max runs to return per page (1-100). Example: 10"),
    ] = 10,
    cursor: Annotated[
        Optional[str],
        Field(
            description=(
                "Opaque pagination cursor: pass the next_cursor from the previous "
                "page (it is the last run_id of that page). Omit for the first page. "
                "Example: \"20260711-113607\""
            )
        ),
    ] = None,
) -> dict[str, Any]:
    """List benchmark runs, newest first, with pagination.

    Each item has run_id, timestamp, cycle, mock, pass_rate, num_passed,
    num_tasks and agents_version (the AGENTS.md rules version from the ledger;
    1 = seed rules for baseline runs, null if unknown). next_cursor is null on
    the last page.
    """
    summaries = _all_summaries()
    if cursor is not None:
        ids = [s["run_id"] for s in summaries]
        if cursor not in ids:
            recent = ", ".join(_recent_run_ids()) or "(no runs yet)"
            raise ToolError(
                f"Unknown cursor {cursor!r} (cursors are run ids). "
                f"The 5 most recent valid run ids are: {recent}."
            )
        summaries = summaries[ids.index(cursor) + 1 :]

    version_by_run = {e["run_id"]: e.get("version") for e in _ledger_entries()}
    page = summaries[:limit]
    runs = []
    for s in page:
        version = version_by_run.get(s["run_id"])
        if version is None and not s.get("improver"):
            version = 1  # baseline run with the seed / current accepted rules
        runs.append(
            {
                "run_id": s["run_id"],
                "timestamp": s["timestamp"],
                "cycle": s["cycle"],
                "mock": s["mock"],
                "pass_rate": s["pass_rate"],
                "num_passed": s["num_passed"],
                "num_tasks": s["num_tasks"],
                "agents_version": version,
            }
        )
    next_cursor = page[-1]["run_id"] if page and len(summaries) > limit else None
    return {"runs": runs, "next_cursor": next_cursor}


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def damascus_get_run(
    run_id: Annotated[
        str,
        Field(
            description=(
                "Run id, i.e. the runs/ directory name. Example: \"20260711-113436\". "
                "Use damascus_list_runs to discover run ids."
            )
        ),
    ],
) -> dict[str, Any]:
    """Get the full summary of one benchmark run.

    Returns the complete summary.json contents (per-task results, improver
    gate outcome, model, pass rate). Every FAILED task additionally carries a
    short failure_summary (the recorded error, or the last few lines of its
    pytest output).
    """
    run_dir, summary = _require_run(run_id)
    for r in summary.get("results", []):
        if r.get("passed"):
            continue
        if r.get("error"):
            r["failure_summary"] = r["error"]
            continue
        t = _load_transcript(run_dir, r["task_id"])
        r["failure_summary"] = (
            _tail_lines(t.get("pytest_stdout", ""), 5) if t else "(no transcript found)"
        )
    return summary


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def damascus_get_task_transcript(
    run_id: Annotated[
        str,
        Field(description="Run id (runs/ directory name). Example: \"20260711-113436\""),
    ],
    task: Annotated[
        str,
        Field(
            description=(
                "Task id, i.e. the task directory name. "
                "Example: \"09_refactor_title_case\""
            )
        ),
    ],
) -> dict[str, Any]:
    """Get the full transcript of one task in one run.

    Returns the prompt sent to the builder, the raw model response, the
    extracted code and the pytest output. Long fields are truncated head+tail
    (total payload capped around 8000 characters) with an explicit
    "[... truncated N chars ...]" marker.
    """
    run_dir, summary = _require_run(run_id)
    transcript = _load_transcript(run_dir, task)
    if transcript is None:
        valid = ", ".join(r["task_id"] for r in summary.get("results", []))
        raise ToolError(
            f"Unknown task {task!r} in run {run_id}. Valid task ids: {valid}."
        )
    fields = ("prompt", "raw_response", "extracted_code", "pytest_stdout")
    budget_per_field = 8000 // len(fields)
    out: dict[str, Any] = {
        "run_id": run_id,
        "task_id": task,
        "passed": transcript.get("passed"),
        "tests_passed": transcript.get("tests_passed"),
        "tests_total": transcript.get("tests_total"),
    }
    for f in fields:
        out[f] = _truncate_field(transcript.get(f, "") or "", budget_per_field)
    return out


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def damascus_get_rules(
    run_id: Annotated[
        Optional[str],
        Field(
            description=(
                "Optional run id: return the AGENTS.md snapshot used for that run. "
                "Omit (null) for the CURRENT working AGENTS.md. "
                "Example: \"20260711-113607\""
            )
        ),
    ] = None,
) -> dict[str, Any]:
    """Get the AGENTS.md rules (current, or the snapshot of a specific run).

    AGENTS.md is the rules file injected into the builder's prompt and the
    only file the improver may edit.
    """
    if run_id is None:
        path = AGENTS_PATH
        source = "current"
    else:
        run_dir, _ = _require_run(run_id)
        path = run_dir / "AGENTS.md"
        source = f"snapshot of run {run_id}"
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        raise ToolError(f"AGENTS.md not found at {path}.")
    return {"run_id": run_id, "source": source, "content": _redact(content)}


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def damascus_diff_rules(
    run_id_a: Annotated[
        str,
        Field(description="Older/base run id. Example: \"20260711-113436\""),
    ],
    run_id_b: Annotated[
        str,
        Field(description="Newer run id to compare against. Example: \"20260711-113607\""),
    ],
) -> dict[str, Any]:
    """Unified diff between the AGENTS.md snapshots of two runs.

    Shows exactly how the rules changed between run A (the `a/` side) and
    run B (the `b/` side). An empty diff means identical rules.
    """
    dir_a, _ = _require_run(run_id_a)
    dir_b, _ = _require_run(run_id_b)
    text_a = (dir_a / "AGENTS.md").read_text(encoding="utf-8").splitlines(keepends=True)
    text_b = (dir_b / "AGENTS.md").read_text(encoding="utf-8").splitlines(keepends=True)
    diff = "".join(
        difflib.unified_diff(
            text_a,
            text_b,
            fromfile=f"a/{run_id_a}/AGENTS.md",
            tofile=f"b/{run_id_b}/AGENTS.md",
        )
    )
    return {
        "run_id_a": run_id_a,
        "run_id_b": run_id_b,
        "identical": diff == "",
        "diff": _redact(diff),
    }


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def damascus_get_ledger(
    limit: Annotated[
        int,
        Field(ge=1, le=100, description="Max ledger entries to return (1-100). Example: 20"),
    ] = 20,
) -> dict[str, Any]:
    """Get the AGENTS.md version ledger: every improver proposal and its verdict.

    Entries come from runs/ledger.jsonl when present; otherwise they are
    derived from the committed runs/*/summary.json improver records plus each
    run's agents_diff.patch (version 1 = seed rules; each proposal consumes
    the next version). Newest first. Each entry: version, run_id, timestamp,
    accepted, reason, prev_pass_rate, new_pass_rate, added, removed.
    """
    entries = list(reversed(_ledger_entries()))[:limit]
    return {
        "entries": entries,
        "source": "ledger.jsonl" if LEDGER_PATH.is_file() else "derived from runs/*/summary.json",
    }
