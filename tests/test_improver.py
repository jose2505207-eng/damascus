"""Unit tests for the Damascus improver, eval gate, and results renderer.

These tests never touch the repo's real AGENTS.md — every write goes to a
tmp_path copy.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from damascus import improver, results
from damascus.improver import GuardError, cmd_gate, guarded_write
from damascus.schema import RunSummary, TaskResult


# --------------------------------------------------------------------------- #
# Path guard
# --------------------------------------------------------------------------- #
def test_guard_allows_configured_agents(tmp_path):
    agents = tmp_path / "AGENTS.md"
    agents.write_text("seed\n", encoding="utf-8")
    guarded_write(str(agents), "new rules\n", str(agents))
    assert agents.read_text(encoding="utf-8") == "new rules\n"


def test_guard_rejects_other_path(tmp_path):
    agents = tmp_path / "AGENTS.md"
    agents.write_text("seed\n", encoding="utf-8")
    sneaky = tmp_path / "runner.py"
    with pytest.raises(GuardError):
        guarded_write(str(sneaky), "evil\n", str(agents))
    assert not sneaky.exists()


# --------------------------------------------------------------------------- #
# Helpers to synthesize run dirs
# --------------------------------------------------------------------------- #
def _make_summary(run_id: str, cycle: int, mock: bool, passed: int, total: int) -> RunSummary:
    results_list = [
        TaskResult(
            task_id=f"{i:02d}_task",
            passed=(i < passed),
            tests_passed=5 if i < passed else 2,
            tests_total=5,
            duration_s=0.1,
            transcript=f"transcripts/{i:02d}_task.json",
        )
        for i in range(total)
    ]
    return RunSummary.build(
        run_id=run_id,
        timestamp=f"2026-07-11T10:{cycle:02d}:00+00:00",
        cycle=cycle,
        model="google/gemma-3-27b-it",
        mock=mock,
        results=results_list,
    )


def _write_run(base: Path, run_id: str, summary: RunSummary) -> Path:
    run_dir = base / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(summary.to_json(), encoding="utf-8")
    return run_dir


# --------------------------------------------------------------------------- #
# Eval gate
# --------------------------------------------------------------------------- #
class _GateArgs:
    def __init__(self, prev_rate, prev_agents, new_run, agents):
        self.prev_rate = prev_rate
        self.prev_agents = prev_agents
        self.new_run = new_run
        self.agents = agents


def _setup_gate(tmp_path, new_rate):
    runs = tmp_path / "runs"
    runs.mkdir()
    # candidate run with the given pass rate (rate = passed/total)
    total = 10
    passed = round(new_rate * total)
    summary = _make_summary("cand", 1, True, passed, total)
    new_run = _write_run(runs, "cand", summary)

    prev_agents = tmp_path / "prev_AGENTS.md"
    prev_agents.write_text("original rules\n", encoding="utf-8")
    agents = tmp_path / "AGENTS.md"
    agents.write_text("original rules\n- learned: modified\n", encoding="utf-8")
    return new_run, prev_agents, agents


def test_gate_rejects_and_reverts(tmp_path, capsys):
    new_run, prev_agents, agents = _setup_gate(tmp_path, new_rate=0.3)
    rc = cmd_gate(_GateArgs("0.4", str(prev_agents), str(new_run), str(agents)))
    assert rc == 0
    out = capsys.readouterr().out.strip().splitlines()[-1]
    assert out == "REJECT"

    # AGENTS.md reverted to the previous snapshot
    assert agents.read_text(encoding="utf-8") == "original rules\n"

    # summary.json records the rejection + diff artifact exists
    summary = RunSummary.from_json((new_run / "summary.json").read_text())
    assert summary.improver is not None
    assert summary.improver.applied is True
    assert summary.improver.accepted is False
    assert summary.improver.prev_pass_rate == 0.4
    assert summary.improver.new_pass_rate == pytest.approx(0.3)
    assert (new_run / "agents_diff.patch").exists()


def test_gate_accepts_and_keeps(tmp_path, capsys):
    new_run, prev_agents, agents = _setup_gate(tmp_path, new_rate=0.6)
    rc = cmd_gate(_GateArgs("0.4", str(prev_agents), str(new_run), str(agents)))
    assert rc == 0
    out = capsys.readouterr().out.strip().splitlines()[-1]
    assert out == "ACCEPT"

    # AGENTS.md kept (not reverted)
    assert "modified" in agents.read_text(encoding="utf-8")

    summary = RunSummary.from_json((new_run / "summary.json").read_text())
    assert summary.improver.accepted is True
    assert summary.improver.new_pass_rate == pytest.approx(0.6)


def test_gate_accepts_on_tie(tmp_path, capsys):
    new_run, prev_agents, agents = _setup_gate(tmp_path, new_rate=0.4)
    cmd_gate(_GateArgs("0.4", str(prev_agents), str(new_run), str(agents)))
    out = capsys.readouterr().out.strip().splitlines()[-1]
    assert out == "ACCEPT"  # new_rate >= prev_rate


# --------------------------------------------------------------------------- #
# Mock propose: appends learned rules, addresses ceil(n/2), idempotent
# --------------------------------------------------------------------------- #
def test_propose_mock_addresses_half_and_dedupes(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_MODEL", "1")

    # Two failing tasks, each with a fixture.
    tasks = tmp_path / "tasks"
    for tid, kw, gotcha in [
        ("01_a", "empty-input", "return 0 for empty"),
        ("02_b", "crlf-normalize", "normalize CRLF"),
    ]:
        d = tasks / tid / "mock"
        d.mkdir(parents=True)
        (d / "fixture.json").write_text(
            json.dumps({"hint_keyword": kw, "gotcha": gotcha}), encoding="utf-8"
        )

    runs = tmp_path / "runs"
    runs.mkdir()
    results_list = [
        TaskResult("01_a", False, 2, 5, 0.1),
        TaskResult("02_b", False, 1, 5, 0.1),
    ]
    summary = RunSummary.build("r0", "2026-07-11T10:00:00+00:00", 0,
                               "m", True, results_list)
    run_dir = _write_run(runs, "r0", summary)

    agents = tmp_path / "AGENTS.md"
    agents.write_text("# seed\n", encoding="utf-8")

    improver._propose_mock(str(run_dir), str(agents), str(tasks))
    text = agents.read_text(encoding="utf-8")
    # ceil(2/2) == 1 addressed this cycle: only the first sorted failure
    assert "empty-input" in text
    assert "crlf-normalize" not in text
    assert improver.LEARNED_HEADER in text

    # Next cycle reads a fresh run where 01_a now passes; only 02_b remains
    # failing. The remaining rule is added and empty-input is not duplicated.
    summary2 = RunSummary.build(
        "r1", "2026-07-11T10:01:00+00:00", 1, "m", True,
        [TaskResult("01_a", True, 5, 5, 0.1), TaskResult("02_b", False, 1, 5, 0.1)],
    )
    run_dir2 = _write_run(runs, "r1", summary2)
    improver._propose_mock(str(run_dir2), str(agents), str(tasks))
    text2 = agents.read_text(encoding="utf-8")
    assert text2.count("empty-input") == 1
    assert "crlf-normalize" in text2


# --------------------------------------------------------------------------- #
# results.py rendering
# --------------------------------------------------------------------------- #
def test_results_table_renders(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    _write_run(runs, "run0", _make_summary("run0", 0, True, 4, 10))   # 0.40 mock
    _write_run(runs, "run1", _make_summary("run1", 1, True, 6, 10))   # 0.60 mock
    _write_run(runs, "run2", _make_summary("run2", 2, False, 7, 10))  # 0.70 real

    summaries = results.load_summaries(str(runs))
    assert [s.run_id for s in summaries] == ["run0", "run1", "run2"]

    table = results.render_table(summaries)
    assert "| run0 | 0 | mock |" in table
    assert "| run2 | 2 | real |" in table
    assert "0.40" in table and "0.60" in table and "0.70" in table
    assert "4/10" in table and "7/10" in table


def test_results_write_readme_markers(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    _write_run(runs, "run0", _make_summary("run0", 0, True, 5, 10))

    readme = tmp_path / "README.md"
    readme.write_text(
        "# Title\n\n<!-- RESULTS:START -->\nold\n<!-- RESULTS:END -->\n\nfooter\n",
        encoding="utf-8",
    )
    summaries = results.load_summaries(str(runs))
    table = results.render_table(summaries)
    assert results.write_readme(str(readme), table) is True
    text = readme.read_text(encoding="utf-8")
    assert "old" not in text
    assert "| run0 | 0 | mock |" in text
    assert text.startswith("# Title")
    assert text.rstrip().endswith("footer")


def test_results_write_readme_no_markers(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# no markers here\n", encoding="utf-8")
    assert results.write_readme(str(readme), "table") is False
