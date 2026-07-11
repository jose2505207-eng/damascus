"""Tests for the static dashboard builder (damascus/dashboard_build.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from damascus import dashboard_build

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_RUNS = str(REPO_ROOT / "runs")
TEMPLATE = str(REPO_ROOT / "dashboard" / "template.html")

# The three canonical committed runs these tests assert against. Pinned by id
# so locally generated runs (e.g. a judge running `make mock-loop`) can never
# change what the tests see.
CANONICAL_RUN_IDS = ("20260711-113436", "20260711-113607", "20260711-113740")


def _copy_canonical_runs(tmp_path) -> str:
    """Copy only the canonical committed runs (no ledger) into a tmp runs dir."""
    import shutil

    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    for run_id in CANONICAL_RUN_IDS:
        src = Path(REAL_RUNS) / run_id
        dest = runs_dir / run_id
        dest.mkdir()
        shutil.copy(src / "summary.json", dest / "summary.json")
        patch = src / "agents_diff.patch"
        if patch.exists():
            shutil.copy(patch, dest / "agents_diff.patch")
    return str(runs_dir)


@pytest.fixture()
def built(tmp_path):
    runs_dir = _copy_canonical_runs(tmp_path)
    out = tmp_path / "index.html"
    data = dashboard_build.build(runs_dir, TEMPLATE, str(out))
    return data, out.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Injection
# --------------------------------------------------------------------------- #
def test_marker_replaced(built):
    _, html = built
    assert dashboard_build.MARKER not in html
    assert "const DATA = {" in html
    assert 'id="passRateChart"' in html


def test_script_escaping(built):
    data, html = built
    payload = json.dumps(data)
    data_line = next(l for l in html.splitlines() if l.startswith("const DATA = "))
    # No raw '</' may survive inside the injected JSON (would end the script tag).
    assert "</" not in data_line
    if "</" in payload:
        assert "<\\/" in data_line


def test_no_sample_data_left(built):
    _, html = built
    assert "slugify" not in html
    assert "graph_topo" not in html


# --------------------------------------------------------------------------- #
# DATA contents from the real committed runs
# --------------------------------------------------------------------------- #
def test_runs_block(built):
    data, _ = built
    assert [r["rate"] for r in data["runs"]] == [93, 100, 93]
    assert [r["status"] for r in data["runs"]] == ["pass", "pass", "reject"]
    assert [r["id"] for r in data["runs"]] == [1, 2, 3]
    assert data["runs"][0]["run_id"] == "20260711-113436"


def test_tasks_and_grid(built):
    data, _ = built
    assert len(data["tasks"]) == 15
    assert data["tasks"][0] == "reverse_words"  # numeric prefix stripped
    grid = data["grid"]
    assert len(grid) == 15
    assert all(len(row) == 3 for row in grid)
    # Real-result spot checks:
    assert grid[data["tasks"].index("refactor_title_case")] == [False, True, True]
    assert grid[data["tasks"].index("refactor_dedupe")] == [True, True, False]


def test_ledger_block(built):
    data, _ = built
    ledger = data["ledger"]
    assert len(ledger) == 2
    assert ledger[0]["version"] == "v3"  # newest first
    assert ledger[0]["status"] == "rejected"
    assert ledger[0]["run"] == 3
    assert ledger[0]["rateBefore"] == 100 and ledger[0]["rateAfter"] == 93
    assert ledger[1]["version"] == "v2"
    assert ledger[1]["status"] == "accepted"
    assert ledger[1]["rateBefore"] == 93 and ledger[1]["rateAfter"] == 100
    assert all(d["t"] in ("add", "remove") for e in ledger for d in e["diffs"])


def test_meta_block(built):
    data, _ = built
    meta = data["meta"]
    assert meta["kernelVersion"] == "v2"
    assert meta["currentRate"] == 93
    assert meta["baselineRate"] == 93
    assert meta["tasksPassing"] == "14 / 15"
    assert meta["revisions"] == "1 / 2"
    assert meta["model"] == "unsloth/gemma-3-27b-it"


# --------------------------------------------------------------------------- #
# Edge cases
# --------------------------------------------------------------------------- #
def test_single_run_no_ledger(tmp_path):
    runs_dir = tmp_path / "runs"
    run = runs_dir / "20260711-000001"
    run.mkdir(parents=True)
    (run / "summary.json").write_text(
        json.dumps(
            {
                "run_id": "20260711-000001",
                "timestamp": "2026-07-11T00:00:01+00:00",
                "cycle": 0,
                "model": "test-model",
                "mock": True,
                "num_tasks": 2,
                "num_passed": 1,
                "pass_rate": 0.5,
                "results": [
                    {"task_id": "01_a", "passed": True, "tests_passed": 1,
                     "tests_total": 1, "duration_s": 0.1},
                    {"task_id": "02_b", "passed": False, "tests_passed": 0,
                     "tests_total": 1, "duration_s": 0.1},
                ],
                "improver": None,
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "index.html"
    data = dashboard_build.build(str(runs_dir), TEMPLATE, str(out))
    assert len(data["runs"]) == 1
    assert data["ledger"] == []
    assert data["meta"]["kernelVersion"] == "v1"
    assert data["meta"]["currentRate"] == 50
    assert data["grid"] == [[True], [False]]
    # No ledger file was written without --write-ledger.
    assert not (runs_dir / "ledger.jsonl").exists()
    assert out.exists()


def test_empty_runs_dir_errors(tmp_path):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    with pytest.raises(SystemExit):
        dashboard_build.build(str(runs_dir), TEMPLATE, str(tmp_path / "index.html"))


def test_write_ledger_flag(tmp_path):
    runs_dir = _copy_canonical_runs(tmp_path)

    out = tmp_path / "index.html"
    data = dashboard_build.build(runs_dir, TEMPLATE, str(out), write_ledger=True)
    ledger_path = Path(runs_dir) / "ledger.jsonl"
    assert ledger_path.exists()
    lines = ledger_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert len(data["ledger"]) == 2
