"""Unit tests for the Damascus decision ledger (damascus/ledger.py)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from damascus import ledger

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_RUNS = REPO_ROOT / "runs"

SAMPLE_DIFF = """\
--- a/AGENTS.md
+++ b/AGENTS.md
@@ -1,3 +1,4 @@
 # AGENTS.md
+- new rule one
+- new rule two
+
-- old rule
 unchanged line
"""


# --------------------------------------------------------------------------- #
# Diff parsing
# --------------------------------------------------------------------------- #
def test_parse_diff_strips_prefixes_and_headers():
    added, removed = ledger.parse_diff(SAMPLE_DIFF)
    assert added == ["- new rule one", "- new rule two"]
    assert removed == ["- old rule"]


def test_parse_diff_empty():
    assert ledger.parse_diff("") == ([], [])


# --------------------------------------------------------------------------- #
# append_decision: version numbering + roundtrip
# --------------------------------------------------------------------------- #
def test_append_decision_version_numbering(tmp_path):
    runs_dir = str(tmp_path)

    e1 = ledger.append_decision(
        runs_dir, "run-a", True, "pass_rate 0.40 -> 0.60 (accepted)",
        0.4, 0.6, SAMPLE_DIFF,
    )
    assert e1["version"] == 2  # v1 is the seed AGENTS.md
    assert e1["added"] == ["- new rule one", "- new rule two"]
    assert e1["removed"] == ["- old rule"]

    e2 = ledger.append_decision(
        runs_dir, "run-b", False, "pass_rate 0.60 -> 0.53 (rejected, reverted)",
        0.6, 0.53, "",
    )
    assert e2["version"] == 3
    assert e2["accepted"] is False
    assert e2["added"] == [] and e2["removed"] == []


def test_append_read_roundtrip(tmp_path):
    runs_dir = str(tmp_path)
    entry = ledger.append_decision(
        runs_dir, "run-x", True, "reason", 0.5, 0.7, SAMPLE_DIFF
    )
    loaded = ledger.read_ledger(runs_dir)
    assert loaded == [entry]

    # Every line in the file is one standalone JSON object.
    lines = (tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == entry

    # Schema contract: fixed key set.
    assert set(entry) == {
        "version", "run_id", "timestamp", "accepted", "reason",
        "prev_pass_rate", "new_pass_rate", "added", "removed",
    }


def test_append_decision_reuses_run_summary_timestamp(tmp_path):
    run_dir = tmp_path / "run-t"
    run_dir.mkdir()
    (run_dir / "summary.json").write_text(
        json.dumps({"timestamp": "2026-07-11T00:00:00+00:00"}), encoding="utf-8"
    )
    entry = ledger.append_decision(str(tmp_path), "run-t", True, "r", 0.1, 0.2, "")
    assert entry["timestamp"] == "2026-07-11T00:00:00+00:00"


def test_read_ledger_missing_file(tmp_path):
    assert ledger.read_ledger(str(tmp_path)) == []


# --------------------------------------------------------------------------- #
# Backfill from the real committed runs/
# --------------------------------------------------------------------------- #
# Pinned by id so locally generated runs (e.g. a judge running
# `make mock-loop`) can never change what these tests see.
CANONICAL_RUN_IDS = ("20260711-113436", "20260711-113607", "20260711-113740")


def _copy_real_runs(tmp_path) -> str:
    """Copy the canonical committed run artifacts (no ledger) into a tmp runs dir."""
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    for run_id in CANONICAL_RUN_IDS:
        run = REAL_RUNS / run_id
        dest = runs_dir / run_id
        dest.mkdir()
        shutil.copy(run / "summary.json", dest / "summary.json")
        patch = run / "agents_diff.patch"
        if patch.exists():
            shutil.copy(patch, dest / "agents_diff.patch")
    return str(runs_dir)


def test_backfill_from_real_runs(tmp_path):
    runs_dir = _copy_real_runs(tmp_path)
    entries = ledger.backfill_from_runs(runs_dir)

    # Baseline run has no improver record -> exactly 2 entries.
    assert len(entries) == 2

    v2, v3 = entries
    assert v2["version"] == 2
    assert v2["run_id"] == "20260711-113607"
    assert v2["accepted"] is True
    assert abs(v2["prev_pass_rate"] - 0.9333333333333333) < 1e-9
    assert v2["new_pass_rate"] == 1.0
    assert v2["removed"] == []
    assert (
        "- Ensure the code is valid Python syntax.  A common error is "
        "forgetting to define a module when the prompt asks for one."
    ) in v2["added"]
    assert any("replace the *entire* file content" in line for line in v2["added"])

    assert v3["version"] == 3
    assert v3["run_id"] == "20260711-113740"
    assert v3["accepted"] is False
    assert v3["prev_pass_rate"] == 1.0
    assert abs(v3["new_pass_rate"] - 0.9333333333333333) < 1e-9
    assert any("argparse" in line for line in v3["added"])

    # Timestamps come from the run summaries.
    assert v2["timestamp"] == "2026-07-11T11:37:29.921046+00:00"
    assert v3["timestamp"] == "2026-07-11T11:38:34.571043+00:00"

    # Backfill persisted the entries and is idempotent.
    assert ledger.read_ledger(runs_dir) == entries
    assert ledger.backfill_from_runs(runs_dir) == []
    assert len(ledger.read_ledger(runs_dir)) == 2


def test_backfill_continues_version_numbering(tmp_path):
    runs_dir = _copy_real_runs(tmp_path)
    ledger.append_decision(str(runs_dir), "manual-run", True, "r", 0.1, 0.2, "")
    entries = ledger.backfill_from_runs(runs_dir)
    assert [e["version"] for e in entries] == [3, 4]
