"""Unit + tiny end-to-end tests for damascus.runner.

These tests do NOT depend on BENCH's specific tasks. When tasks/ is empty they
synthesize a throwaway task under tmp_path and exercise the full runner path
(extraction -> sandbox -> pytest -> transcript -> summary) in mock mode.
"""

from __future__ import annotations

import json
import os

import pytest

from damascus.runner import (
    Config,
    extract_code,
    redact,
    run_benchmark,
    run_solution_in_sandbox,
    check_tasks,
)
from damascus.mock_fixtures.builder import mock_completion, select_mock_source
from damascus.schema import RunSummary, TRANSCRIPT_KEYS


# --------------------------------------------------------------------------- #
# Code extraction
# --------------------------------------------------------------------------- #


def test_extract_plain_python_fence():
    resp = "```python\ndef f():\n    return 1\n```"
    assert extract_code(resp) == "def f():\n    return 1"


def test_extract_fence_with_language_tag_py():
    resp = "Here you go:\n\n```py\nx = 42\n```\n"
    assert extract_code(resp) == "x = 42"


def test_extract_multiple_blocks_last_python_wins():
    resp = (
        "First idea:\n```python\nold = 1\n```\n"
        "Actually, better:\n```python\nnew = 2\n```"
    )
    assert extract_code(resp) == "new = 2"


def test_extract_prefers_python_over_other_language():
    resp = (
        "```json\n{\"a\": 1}\n```\n"
        "and the code:\n```python\nanswer = 7\n```\n"
        "```bash\necho hi\n```"
    )
    # python block wins even though a bash block comes last.
    assert extract_code(resp) == "answer = 7"


def test_extract_last_any_language_when_no_python():
    resp = "```\nfirst = 1\n```\nthen\n```\nsecond = 2\n```"
    assert extract_code(resp) == "second = 2"


def test_extract_no_fence_fallback_whole_response():
    resp = "def solo():\n    return 99"
    assert extract_code(resp) == "def solo():\n    return 99"


def test_extract_no_fence_strips_leading_language_tag():
    resp = "python\ndef solo():\n    return 5"
    assert extract_code(resp) == "def solo():\n    return 5"


def test_extract_prose_around_block():
    resp = (
        "Sure! Here's my solution to the problem.\n\n"
        "```python\ndef add(a, b):\n    return a + b\n```\n\n"
        "Let me know if you need anything else."
    )
    assert extract_code(resp) == "def add(a, b):\n    return a + b"


def test_extract_empty_response():
    assert extract_code("") == ""
    assert extract_code(None) == ""


# --------------------------------------------------------------------------- #
# Redaction
# --------------------------------------------------------------------------- #


def test_redact_replaces_secret():
    assert redact("token sk-abc123 here", "sk-abc123") == "token *** here"


def test_redact_ignores_trivial_secret():
    # Default/blank keys are not sensitive and must not be redacted.
    assert redact("EMPTY appears here", "EMPTY") == "EMPTY appears here"
    assert redact("hello", "") == "hello"
    assert redact(None, "sk-abc") is None


# --------------------------------------------------------------------------- #
# Sandbox + pytest parsing
# --------------------------------------------------------------------------- #

_TEST_FILE = (
    "from solution import add\n"
    "def test_add():\n"
    "    assert add(2, 3) == 5\n"
    "def test_add_neg():\n"
    "    assert add(-1, 1) == 0\n"
)


def test_sandbox_passing_solution(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_add.py").write_text(_TEST_FILE)
    out = run_solution_in_sandbox("def add(a, b):\n    return a + b\n", str(tests_dir))
    assert out.passed is True
    assert out.tests_passed == 2
    assert out.tests_total == 2


def test_sandbox_failing_solution(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_add.py").write_text(_TEST_FILE)
    out = run_solution_in_sandbox("def add(a, b):\n    return 0\n", str(tests_dir))
    assert out.passed is False
    assert out.tests_total == 2


def test_sandbox_broken_import_counts_as_error(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_add.py").write_text(_TEST_FILE)
    # Missing `add` -> collection error, not passed.
    out = run_solution_in_sandbox("nonsense = ", str(tests_dir))
    assert out.passed is False


# --------------------------------------------------------------------------- #
# Throwaway task synthesis + end-to-end mock run
# --------------------------------------------------------------------------- #


def _make_task(root, task_id, hint_keyword="empty-input", regresses_on=None):
    """Create a minimal but valid task directory under ``root``."""
    tdir = os.path.join(root, task_id)
    for sub in ("stub", "tests", "mock"):
        os.makedirs(os.path.join(tdir, sub), exist_ok=True)

    with open(os.path.join(tdir, "prompt.md"), "w") as fh:
        fh.write("Implement `add(a, b)` returning the sum.\n")

    # tests
    with open(os.path.join(tdir, "tests", "test_add.py"), "w") as fh:
        fh.write(_TEST_FILE)

    # stub must FAIL
    with open(os.path.join(tdir, "stub", "solution.py"), "w") as fh:
        fh.write("def add(a, b):\n    raise NotImplementedError\n")

    # golden PASSES
    with open(os.path.join(tdir, "mock", "golden.py"), "w") as fh:
        fh.write("def add(a, b):\n    return a + b\n")

    # naive FAILS (>=1 test)
    with open(os.path.join(tdir, "mock", "naive.py"), "w") as fh:
        fh.write("def add(a, b):\n    return a - b\n")

    fixture = {"hint_keyword": hint_keyword, "gotcha": "sum not diff"}
    if regresses_on:
        fixture["regresses_on"] = regresses_on
    with open(os.path.join(tdir, "mock", "fixture.json"), "w") as fh:
        json.dump(fixture, fh)

    return tdir


def test_mock_selection_golden_vs_naive(tmp_path):
    root = str(tmp_path / "tasks")
    os.makedirs(root)
    tdir = _make_task(root, "01_add", hint_keyword="use-plus")

    # hint absent -> naive
    naive = select_mock_source(tdir, "some agents rules")
    assert "a - b" in naive
    # hint present -> golden
    golden = select_mock_source(tdir, "rules... use-plus ...more")
    assert "a + b" in golden

    # completion wraps in a python fence
    wrapped = mock_completion(tdir, "use-plus")
    assert wrapped.startswith("```python")
    assert extract_code(wrapped) == "def add(a, b):\n    return a + b"


def test_mock_selection_regresses_on_forces_naive(tmp_path):
    # A task whose own hint is present would normally return golden, but if an
    # over-general rule it `regresses_on` is ALSO present, it drops to naive.
    root = str(tmp_path / "tasks")
    os.makedirs(root)
    tdir = _make_task(
        root, "01_add", hint_keyword="use-plus", regresses_on=["coerce-all-inputs"]
    )

    # hint present, poison absent -> golden
    assert "a + b" in select_mock_source(tdir, "rules... use-plus ...")
    # hint present AND poison present -> regressed back to naive
    assert "a - b" in select_mock_source(tdir, "use-plus and coerce-all-inputs")
    # poison present even without the hint -> naive
    assert "a - b" in select_mock_source(tdir, "coerce-all-inputs only")


def _run(tmp_path, agents_text):
    tasks_root = str(tmp_path / "tasks")
    os.makedirs(tasks_root, exist_ok=True)
    _make_task(tasks_root, "01_add", hint_keyword="use-plus")
    _make_task(tasks_root, "02_add", hint_keyword="another-hint")

    agents_path = tmp_path / "AGENTS.md"
    agents_path.write_text(agents_text)
    out_root = str(tmp_path / "runs")

    cfg = Config(base_url="x", model="mock-model", api_key="EMPTY", mock=True)
    run_dir = run_benchmark(
        tasks_root=tasks_root,
        out_root=out_root,
        agents_path=str(agents_path),
        cycle=0,
        cfg=cfg,
    )
    summary = RunSummary.from_json(
        open(os.path.join(run_dir, "summary.json")).read()
    )
    return run_dir, summary


def test_end_to_end_mock_naive_all_fail(tmp_path):
    # No hints in AGENTS.md -> both tasks use naive -> all fail.
    run_dir, summary = _run(tmp_path, "generic rules with no hints")
    assert summary.num_tasks == 2
    assert summary.num_passed == 0
    assert summary.pass_rate == 0.0
    assert os.path.isfile(os.path.join(run_dir, "AGENTS.md"))
    assert os.path.isfile(os.path.join(run_dir, "summary.json"))


def test_end_to_end_mock_one_hint_partial_pass(tmp_path):
    # Only one task's hint present -> that one passes (golden), the other fails.
    run_dir, summary = _run(tmp_path, "rules... use-plus ...")
    assert summary.num_tasks == 2
    assert summary.num_passed == 1
    assert summary.pass_rate == 0.5


def test_transcript_keys_and_redaction(tmp_path):
    # Use a real-looking secret and make sure it never leaks into transcripts.
    tasks_root = str(tmp_path / "tasks")
    os.makedirs(tasks_root, exist_ok=True)
    _make_task(tasks_root, "01_add", hint_keyword="use-plus")

    agents_path = tmp_path / "AGENTS.md"
    # Put the secret into the agents text so redaction has something to catch.
    secret = "sk-supersecret-123"
    agents_path.write_text(f"rules use-plus and key {secret}")
    out_root = str(tmp_path / "runs")

    cfg = Config(base_url="x", model="m", api_key=secret, mock=True)
    run_dir = run_benchmark(
        tasks_root=tasks_root,
        out_root=out_root,
        agents_path=str(agents_path),
        cfg=cfg,
    )

    tpath = os.path.join(run_dir, "transcripts", "01_add.json")
    transcript = json.loads(open(tpath).read())
    assert tuple(transcript.keys()) == TRANSCRIPT_KEYS
    # Secret must be redacted everywhere in the transcript.
    assert secret not in json.dumps(transcript)
    assert "***" in transcript["agents_md"]
    # And in the snapshot AGENTS.md too.
    snap = open(os.path.join(run_dir, "AGENTS.md")).read()
    assert secret not in snap


def test_run_id_collision_suffix(tmp_path):
    _, s1 = _run(tmp_path, "use-plus")
    # Second run with same explicit id-less flow -> unique dirs regardless.
    tasks_root = str(tmp_path / "tasks")
    agents_path = tmp_path / "AGENTS.md"
    agents_path.write_text("use-plus")
    out_root = str(tmp_path / "runs")
    cfg = Config(base_url="x", model="m", api_key="EMPTY", mock=True)
    d1 = run_benchmark(tasks_root, out_root, str(agents_path), run_id="fixed", cfg=cfg)
    d2 = run_benchmark(tasks_root, out_root, str(agents_path), run_id="fixed", cfg=cfg)
    assert d1 != d2
    assert os.path.basename(d2).startswith("fixed-")


def test_check_tasks_on_synth(tmp_path, capsys):
    root = str(tmp_path / "tasks")
    os.makedirs(root)
    _make_task(root, "01_add")
    rc = check_tasks(root)
    captured = capsys.readouterr().out
    assert "01_add" in captured
    assert rc == 0  # stub fails, golden passes


def test_check_tasks_empty_is_error(tmp_path):
    root = str(tmp_path / "empty_tasks")
    os.makedirs(root)
    assert check_tasks(root) == 1
