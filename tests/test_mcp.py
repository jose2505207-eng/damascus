"""Tests for the Damascus MCP server (damascus_mcp).

Uses the MCP SDK's in-memory client (no transport) against the FastMCP server
object, exercising the real committed runs/ artifacts:

    20260711-113436  cycle 0  baseline   pass_rate 0.9333  (09_refactor_title_case failed)
    20260711-113607  cycle 1  ACCEPTED   pass_rate 1.0
    20260711-113740  cycle 2  REJECTED   pass_rate 0.9333  (13_refactor_dedupe failed)

The mock-benchmark round-trip test cleans up the run dir it creates and
verifies AGENTS.md is left untouched, so the committed runs/ stay pristine.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from mcp.shared.memory import create_connected_server_and_client_session as connect

from damascus_mcp.server import mcp

RUNS_DIR = REPO_ROOT / "runs"
AGENTS_PATH = REPO_ROOT / "AGENTS.md"

BASELINE = "20260711-113436"
ACCEPTED = "20260711-113607"
REJECTED = "20260711-113740"

EXPECTED_TOOLS = {
    "damascus_run_benchmark",
    "damascus_improve",
    "damascus_list_runs",
    "damascus_get_run",
    "damascus_get_task_transcript",
    "damascus_get_rules",
    "damascus_diff_rules",
    "damascus_get_ledger",
}


def _list_tools():
    async def go():
        async with connect(mcp._mcp_server) as client:
            return await client.list_tools()

    return asyncio.run(go())


def _call(tool: str, args: dict | None = None):
    async def go():
        async with connect(mcp._mcp_server) as client:
            return await client.call_tool(tool, args or {})

    return asyncio.run(go())


def _text(result) -> str:
    return "\n".join(c.text for c in result.content if getattr(c, "text", None))


# --------------------------------------------------------------------------- #
# Tool registration
# --------------------------------------------------------------------------- #


def test_list_tools_all_eight_registered():
    tools = _list_tools().tools
    names = {t.name for t in tools}
    assert EXPECTED_TOOLS <= names, f"missing: {EXPECTED_TOOLS - names}"
    assert all(n.startswith("damascus_") for n in names)
    ann = {t.name: t.annotations for t in tools}
    # Read-only tools are marked as such; the run tools are not.
    assert ann["damascus_list_runs"].readOnlyHint is True
    assert ann["damascus_get_ledger"].readOnlyHint is True
    assert ann["damascus_run_benchmark"].readOnlyHint is False
    assert ann["damascus_run_benchmark"].openWorldHint is True
    assert ann["damascus_improve"].readOnlyHint is False


# --------------------------------------------------------------------------- #
# Read-only tools against the committed runs/
# --------------------------------------------------------------------------- #


def test_list_runs_returns_committed_runs_newest_first():
    result = _call("damascus_list_runs", {"limit": 100})
    assert not result.isError, _text(result)
    data = result.structuredContent
    ids = [r["run_id"] for r in data["runs"]]
    for rid in (BASELINE, ACCEPTED, REJECTED):
        assert rid in ids
    # Newest-first ordering among the committed runs.
    assert ids.index(REJECTED) < ids.index(ACCEPTED) < ids.index(BASELINE)
    by_id = {r["run_id"]: r for r in data["runs"]}
    assert by_id[BASELINE]["pass_rate"] == pytest.approx(14 / 15)
    assert by_id[ACCEPTED]["pass_rate"] == pytest.approx(1.0)
    assert by_id[BASELINE]["num_tasks"] == 15
    # agents_version: baseline=1 (seed), accepted proposal=2, rejected=3.
    assert by_id[BASELINE]["agents_version"] == 1
    assert by_id[ACCEPTED]["agents_version"] == 2
    assert by_id[REJECTED]["agents_version"] == 3


def test_list_runs_cursor_pagination():
    first = _call("damascus_list_runs", {"limit": 1})
    data = first.structuredContent
    assert len(data["runs"]) == 1
    assert data["next_cursor"] == data["runs"][0]["run_id"]
    second = _call("damascus_list_runs", {"limit": 100, "cursor": data["next_cursor"]})
    ids_second = [r["run_id"] for r in second.structuredContent["runs"]]
    assert data["runs"][0]["run_id"] not in ids_second
    assert len(ids_second) >= 2


def test_get_run_includes_failure_summary():
    result = _call("damascus_get_run", {"run_id": BASELINE})
    assert not result.isError, _text(result)
    data = result.structuredContent
    assert data["run_id"] == BASELINE
    assert data["num_tasks"] == 15 and data["num_passed"] == 14
    failed = [r for r in data["results"] if not r["passed"]]
    assert [r["task_id"] for r in failed] == ["09_refactor_title_case"]
    assert "failure_summary" in failed[0]
    assert failed[0]["failure_summary"].strip()  # last pytest lines present


def test_get_task_transcript_fields_and_truncation_shape():
    result = _call(
        "damascus_get_task_transcript",
        {"run_id": BASELINE, "task": "09_refactor_title_case"},
    )
    assert not result.isError, _text(result)
    data = result.structuredContent
    for f in ("prompt", "raw_response", "extracted_code", "pytest_stdout"):
        assert f in data and isinstance(data[f], str)
    combined = sum(
        len(data[f]) for f in ("prompt", "raw_response", "extracted_code", "pytest_stdout")
    )
    assert combined <= 8500  # ~8000-char budget plus truncation markers
    assert data["passed"] is False


def test_get_task_transcript_unknown_task_lists_valid_ids():
    result = _call(
        "damascus_get_task_transcript", {"run_id": BASELINE, "task": "99_nope"}
    )
    assert result.isError
    msg = _text(result)
    assert "09_refactor_title_case" in msg and "01_reverse_words" in msg


def test_get_rules_current_and_snapshot():
    current = _call("damascus_get_rules")
    assert not current.isError, _text(current)
    assert "AGENTS.md" in current.structuredContent["content"]
    assert current.structuredContent["content"] == AGENTS_PATH.read_text(encoding="utf-8")

    snap = _call("damascus_get_rules", {"run_id": BASELINE})
    assert not snap.isError, _text(snap)
    expected = (RUNS_DIR / BASELINE / "AGENTS.md").read_text(encoding="utf-8")
    assert snap.structuredContent["content"] == expected


def test_diff_rules_between_real_snapshots():
    result = _call(
        "damascus_diff_rules", {"run_id_a": BASELINE, "run_id_b": ACCEPTED}
    )
    assert not result.isError, _text(result)
    data = result.structuredContent
    assert data["identical"] is False
    diff = data["diff"]
    assert diff.startswith("---")
    # The accepted cycle-1 proposal added these rules (real committed data).
    assert "+- Ensure the code is valid Python syntax." in diff
    # Same snapshot diffed against itself is empty.
    same = _call("damascus_diff_rules", {"run_id_a": BASELINE, "run_id_b": BASELINE})
    assert same.structuredContent["identical"] is True


def test_get_ledger_fallback_derivation():
    result = _call("damascus_get_ledger")
    assert not result.isError, _text(result)
    data = result.structuredContent
    by_run = {e["run_id"]: e for e in data["entries"]}
    # The two committed proposals: v2 accepted, v3 rejected.
    assert ACCEPTED in by_run and REJECTED in by_run
    v2, v3 = by_run[ACCEPTED], by_run[REJECTED]
    assert v2["version"] == 2 and v2["accepted"] is True
    assert v3["version"] == 3 and v3["accepted"] is False
    assert v2["prev_pass_rate"] == pytest.approx(14 / 15)
    assert v2["new_pass_rate"] == pytest.approx(1.0)
    assert v3["prev_pass_rate"] == pytest.approx(1.0)
    assert v3["new_pass_rate"] == pytest.approx(14 / 15)
    assert "rejected" in v3["reason"]
    # added/removed derived from agents_diff.patch.
    assert isinstance(v2["added"], list) and v2["added"]
    assert isinstance(v2["removed"], list)
    # Newest first.
    versions = [e["version"] for e in data["entries"]]
    assert versions == sorted(versions, reverse=True)
    if not (RUNS_DIR / "ledger.jsonl").is_file():
        assert len(data["entries"]) == 2
        assert data["source"] == "derived from runs/*/summary.json"


def test_unknown_run_id_error_lists_recent_ids():
    result = _call("damascus_get_run", {"run_id": "not-a-run"})
    assert result.isError
    msg = _text(result)
    assert "not-a-run" in msg
    # The error must list up to 5 of the MOST RECENT valid run ids. Locally
    # generated runs (make mock-loop) can displace the committed ones, so
    # assert against whatever runs/ currently holds, not pinned ids.
    all_runs = sorted(
        (p.name for p in RUNS_DIR.iterdir() if (p / "summary.json").is_file()),
        reverse=True,
    )
    for rid in all_runs[:5]:
        assert rid in msg


# --------------------------------------------------------------------------- #
# End-to-end: mock benchmark round-trip (cleans up after itself)
# --------------------------------------------------------------------------- #


def test_run_benchmark_mock_end_to_end():
    # The tool's mock flag must set MOCK_MODEL for the subprocess itself.
    assert os.environ.get("MOCK_MODEL") != "1", "test requires MOCK_MODEL unset"
    agents_before = AGENTS_PATH.read_text(encoding="utf-8")
    runs_before = {p.name for p in RUNS_DIR.iterdir() if p.is_dir()}

    result = _call("damascus_run_benchmark", {"mock": True})
    new_dirs = {p.name for p in RUNS_DIR.iterdir() if p.is_dir()} - runs_before
    try:
        assert not result.isError, _text(result)
        data = result.structuredContent
        assert set(data) == {"run_id", "pass_rate", "num_passed", "num_tasks", "results"}
        assert data["run_id"] in new_dirs
        assert data["num_tasks"] == 15
        assert 0.0 <= data["pass_rate"] <= 1.0
        assert data["num_passed"] == sum(1 for r in data["results"] if r["passed"])
        assert len(data["results"]) == 15
        assert all({"task_id", "passed"} <= set(r) for r in data["results"])
        summary = json.loads(
            (RUNS_DIR / data["run_id"] / "summary.json").read_text(encoding="utf-8")
        )
        assert summary["mock"] is True
        assert summary["pass_rate"] == pytest.approx(data["pass_rate"])
    finally:
        # Keep the committed runs/ pristine.
        for name in new_dirs:
            shutil.rmtree(RUNS_DIR / name, ignore_errors=True)
    assert AGENTS_PATH.read_text(encoding="utf-8") == agents_before
