"""Damascus benchmark runner.

One invocation = one full benchmark pass over ``tasks/``. For each task it:

    1. builds the prompt  = AGENTS.md + "\n\n" + task prompt.md
    2. calls the model    (real: OpenAI-compatible chat; mock: mock_fixtures)
    3. extracts code      (robust fenced-block extraction, Gemma-tolerant)
    4. sandboxes + runs   (tempdir + copied tests + solution.py + pytest)
    5. records            (TaskResult + transcript JSON)

and finally writes ``runs/<run_id>/{summary.json, AGENTS.md, transcripts/}``.

CLI contract (loop.sh depends on it):

    python -m damascus.runner --tasks tasks/ --out runs/ [--cycle N] \
        [--agents AGENTS.md] [--run-id ID]
        -> runs every task once, writes the run dir, and prints the run
           directory path as the FINAL line of stdout.

    python -m damascus.runner --check-tasks --tasks tasks/
        -> assert each task's stub FAILS and mock/golden.py PASSES; print a
           table; exit nonzero if any violate.

Everything runs offline with ``MOCK_MODEL=1`` -- deterministic, no network.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

# Package-relative import that also works when run as a plain script.
try:  # pragma: no cover - exercised via -m and via test import paths
    from damascus.schema import RunSummary, TaskResult, TRANSCRIPT_KEYS
    from damascus.mock_fixtures.builder import mock_completion
except ImportError:  # pragma: no cover
    _HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    from damascus.schema import RunSummary, TaskResult, TRANSCRIPT_KEYS
    from damascus.mock_fixtures.builder import mock_completion

import json

# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #

DEFAULT_BASE_URL = "http://localhost:8000/v1"
DEFAULT_MODEL = "google/gemma-3-27b-it"
DEFAULT_API_KEY = "EMPTY"

MODEL_TIMEOUT_S = 30.0
PYTEST_TIMEOUT_S = 30.0


@dataclass
class Config:
    base_url: str
    model: str
    api_key: str
    mock: bool

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            base_url=os.environ.get("BASE_URL", DEFAULT_BASE_URL),
            model=os.environ.get("MODEL", DEFAULT_MODEL),
            api_key=os.environ.get("API_KEY", DEFAULT_API_KEY),
            mock=os.environ.get("MOCK_MODEL", "") == "1",
        )


# --------------------------------------------------------------------------- #
# Redaction
# --------------------------------------------------------------------------- #


def redact(text: Optional[str], secret: Optional[str]) -> Optional[str]:
    """Replace every occurrence of ``secret`` in ``text`` with ``***``.

    A blank / trivial secret (like the default "EMPTY") is not redacted -- it
    is not sensitive and would clobber legitimate text. Any real key is.
    """
    if text is None:
        return None
    if not secret or secret in ("", "EMPTY"):
        return text
    return text.replace(secret, "***")


# --------------------------------------------------------------------------- #
# Code extraction  (the most failure-prone part -- keep it defensive)
# --------------------------------------------------------------------------- #

_FENCE_RE = re.compile(
    r"```[ \t]*([A-Za-z0-9_+\-]*)[ \t]*\r?\n(.*?)```",
    re.DOTALL,
)

_LANG_TAGS = {
    "python", "py", "python3", "py3", "text", "plaintext", "code",
    "json", "bash", "sh", "shell", "console",
}


def _strip_leading_language_tag(code: str) -> str:
    """Drop a lone leading language-tag line (e.g. a bare ``python``)."""
    lines = code.split("\n")
    if lines and lines[0].strip().lower() in _LANG_TAGS:
        lines = lines[1:]
    return "\n".join(lines)


def extract_code(response: str) -> str:
    """Extract the solution code from a raw model response.

    Rules (Gemma-tolerant):
      1. Prefer the LAST ```python ...``` fenced block.
      2. Else the LAST ``` ...``` fenced block of ANY language.
      3. Else treat the whole response as code.
    A leading bare language-tag line is stripped in every case.
    """
    if response is None:
        return ""

    matches = list(_FENCE_RE.finditer(response))
    if matches:
        python_matches = [
            m for m in matches if m.group(1).lower() in ("python", "py", "python3", "py3")
        ]
        chosen = python_matches[-1] if python_matches else matches[-1]
        code = chosen.group(2)
    else:
        # No fenced block at all -> whole response is the code.
        code = response

    code = _strip_leading_language_tag(code)
    return code.strip("\n")


# --------------------------------------------------------------------------- #
# Model call
# --------------------------------------------------------------------------- #


def _call_real_model(cfg: Config, prompt: str) -> str:
    """Call an OpenAI-compatible chat endpoint. One retry on error/timeout."""
    from openai import OpenAI

    client = OpenAI(base_url=cfg.base_url, api_key=cfg.api_key, timeout=MODEL_TIMEOUT_S)
    last_err: Optional[Exception] = None
    for _attempt in range(2):  # initial try + one retry
        try:
            resp = client.chat.completions.create(
                model=cfg.model,
                messages=[{"role": "user", "content": prompt}],
                timeout=MODEL_TIMEOUT_S,
            )
            return resp.choices[0].message.content or ""
        except Exception as exc:  # noqa: BLE001 - retry on any transport error
            last_err = exc
    raise RuntimeError(f"model call failed after retry: {last_err}")


def call_model(cfg: Config, prompt: str, task_dir: str, agents_md: str) -> str:
    """Return the raw model response for a task (mock or real)."""
    if cfg.mock:
        # Deterministic offline path -- no network, no retry needed.
        return mock_completion(task_dir, agents_md)
    return _call_real_model(cfg, prompt)


# --------------------------------------------------------------------------- #
# Sandbox + pytest
# --------------------------------------------------------------------------- #

_PASSED_RE = re.compile(r"(\d+) passed")
_FAILED_RE = re.compile(r"(\d+) failed")
_ERROR_RE = re.compile(r"(\d+) error")
_COLLECTED_RE = re.compile(r"collected (\d+) item")


@dataclass
class PytestOutcome:
    passed: bool
    tests_passed: int
    tests_total: int
    returncode: int
    stdout: str


def _parse_pytest(stdout: str, returncode: int) -> PytestOutcome:
    def _grab(rx: re.Pattern) -> int:
        m = rx.findall(stdout)
        return int(m[-1]) if m else 0

    passed = _grab(_PASSED_RE)
    failed = _grab(_FAILED_RE)
    error = _grab(_ERROR_RE)
    total = passed + failed + error
    if total == 0:
        # Fall back to the collected count (e.g. collection crashed early).
        total = _grab(_COLLECTED_RE)
    ok = returncode == 0 and failed == 0 and error == 0 and total > 0
    return PytestOutcome(
        passed=ok,
        tests_passed=passed,
        tests_total=total,
        returncode=returncode,
        stdout=stdout,
    )


def run_solution_in_sandbox(code: str, tests_dir: str) -> PytestOutcome:
    """Write ``code`` as solution.py alongside a copy of ``tests_dir``, run pytest.

    Runs pytest as a subprocess with ``cwd=tmpdir`` so ``from solution import
    ...`` resolves. The tmp dir is always cleaned up.
    """
    tmpdir = tempfile.mkdtemp(prefix="damascus_sbx_")
    try:
        # Copy the task's test files in.
        if os.path.isdir(tests_dir):
            for name in os.listdir(tests_dir):
                if name.endswith(".py"):
                    shutil.copy2(os.path.join(tests_dir, name), os.path.join(tmpdir, name))

        with open(os.path.join(tmpdir, "solution.py"), "w", encoding="utf-8") as fh:
            fh.write(code)

        cmd = [
            sys.executable, "-m", "pytest", "-q", "--tb=short",
            "-p", "no:cacheprovider", tmpdir,
        ]
        env = dict(os.environ)
        env["PYTHONPATH"] = tmpdir + os.pathsep + env.get("PYTHONPATH", "")
        try:
            proc = subprocess.run(
                cmd,
                cwd=tmpdir,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=PYTEST_TIMEOUT_S,
                text=True,
            )
            return _parse_pytest(proc.stdout, proc.returncode)
        except subprocess.TimeoutExpired as exc:
            partial = exc.output or ""
            if isinstance(partial, bytes):
                partial = partial.decode("utf-8", "replace")
            out = (partial + "\n") if partial else ""
            out += f"[damascus] pytest timed out after {PYTEST_TIMEOUT_S}s"
            return PytestOutcome(
                passed=False, tests_passed=0, tests_total=0, returncode=124, stdout=out
            )
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# --------------------------------------------------------------------------- #
# Task discovery
# --------------------------------------------------------------------------- #


def discover_tasks(tasks_root: str) -> list[str]:
    """Return sorted task_ids (dir names) that look like a task directory."""
    if not os.path.isdir(tasks_root):
        return []
    out = []
    for name in sorted(os.listdir(tasks_root)):
        d = os.path.join(tasks_root, name)
        if not os.path.isdir(d):
            continue
        if os.path.isfile(os.path.join(d, "prompt.md")) or os.path.isdir(
            os.path.join(d, "tests")
        ):
            out.append(name)
    return out


# --------------------------------------------------------------------------- #
# Run-dir allocation
# --------------------------------------------------------------------------- #


def allocate_run_dir(out_root: str, run_id: Optional[str]) -> tuple[str, str]:
    """Pick a unique run_id and create runs/<run_id>/. Returns (run_id, path)."""
    os.makedirs(out_root, exist_ok=True)
    base = run_id or time.strftime("%Y%m%d-%H%M%S")
    candidate = base
    n = 2
    while os.path.exists(os.path.join(out_root, candidate)):
        candidate = f"{base}-{n}"
        n += 1
    path = os.path.join(out_root, candidate)
    os.makedirs(os.path.join(path, "transcripts"), exist_ok=True)
    return candidate, path


# --------------------------------------------------------------------------- #
# One task
# --------------------------------------------------------------------------- #


def run_one_task(
    cfg: Config,
    tasks_root: str,
    task_id: str,
    agents_md: str,
    run_dir: str,
) -> TaskResult:
    """Execute a single task end-to-end and write its transcript."""
    task_dir = os.path.join(tasks_root, task_id)
    prompt_path = os.path.join(task_dir, "prompt.md")
    tests_dir = os.path.join(task_dir, "tests")

    task_prompt = ""
    if os.path.isfile(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as fh:
            task_prompt = fh.read()
    prompt = agents_md + "\n\n" + task_prompt

    start = time.time()
    error: Optional[str] = None
    raw_response = ""
    code = ""
    outcome = PytestOutcome(False, 0, 0, -1, "")

    try:
        raw_response = call_model(cfg, prompt, task_dir, agents_md)
        code = extract_code(raw_response)
        outcome = run_solution_in_sandbox(code, tests_dir)
    except Exception as exc:  # noqa: BLE001 - harness must survive one bad task
        error = redact(f"{type(exc).__name__}: {exc}", cfg.api_key)

    duration = round(time.time() - start, 3)

    # Redact the API key from anything persisted.
    raw_response_r = redact(raw_response, cfg.api_key) or ""
    code_r = redact(code, cfg.api_key) or ""
    stdout_r = redact(outcome.stdout, cfg.api_key) or ""
    prompt_r = redact(prompt, cfg.api_key) or ""
    agents_r = redact(agents_md, cfg.api_key) or ""

    transcript = {
        "task_id": task_id,
        "prompt": prompt_r,
        "agents_md": agents_r,
        "raw_response": raw_response_r,
        "extracted_code": code_r,
        "pytest_stdout": stdout_r,
        "pytest_returncode": outcome.returncode,
        "passed": outcome.passed,
        "tests_passed": outcome.tests_passed,
        "tests_total": outcome.tests_total,
    }
    # Guard: exactly the schema keys.
    transcript = {k: transcript[k] for k in TRANSCRIPT_KEYS}

    rel_transcript = os.path.join("transcripts", f"{task_id}.json")
    with open(os.path.join(run_dir, rel_transcript), "w", encoding="utf-8") as fh:
        json.dump(transcript, fh, indent=2)

    return TaskResult(
        task_id=task_id,
        passed=outcome.passed,
        tests_passed=outcome.tests_passed,
        tests_total=outcome.tests_total,
        duration_s=duration,
        error=error,
        transcript=rel_transcript,
    )


# --------------------------------------------------------------------------- #
# Full benchmark pass
# --------------------------------------------------------------------------- #


def run_benchmark(
    tasks_root: str,
    out_root: str,
    agents_path: str,
    cycle: int = 0,
    run_id: Optional[str] = None,
    cfg: Optional[Config] = None,
) -> str:
    """Run every task once and write the full run dir. Returns the run dir path."""
    cfg = cfg or Config.from_env()

    with open(agents_path, "r", encoding="utf-8") as fh:
        agents_md = fh.read()

    task_ids = discover_tasks(tasks_root)
    run_id, run_dir = allocate_run_dir(out_root, run_id)

    # Snapshot the AGENTS.md actually used (redacted, though it should not
    # contain a key -- belt and suspenders).
    with open(os.path.join(run_dir, "AGENTS.md"), "w", encoding="utf-8") as fh:
        fh.write(redact(agents_md, cfg.api_key) or "")

    results: list[TaskResult] = []
    for task_id in task_ids:
        results.append(run_one_task(cfg, tasks_root, task_id, agents_md, run_dir))

    timestamp = datetime.now().astimezone().isoformat()  # includes microseconds
    summary = RunSummary.build(
        run_id=run_id,
        timestamp=timestamp,
        cycle=cycle,
        model=cfg.model,
        mock=cfg.mock,
        results=results,
        agents_md_snapshot="AGENTS.md",
        improver=None,
    )
    with open(os.path.join(run_dir, "summary.json"), "w", encoding="utf-8") as fh:
        fh.write(summary.to_json())

    return run_dir


# --------------------------------------------------------------------------- #
# --check-tasks
# --------------------------------------------------------------------------- #


def check_tasks(tasks_root: str) -> int:
    """Assert each task's stub FAILS and mock/golden.py PASSES. Print a table.

    Returns a process exit code (0 = all good, nonzero = at least one violation).
    """
    task_ids = discover_tasks(tasks_root)
    rows = []
    violations = 0

    header = f"{'task_id':32} {'stub_fails':>11} {'golden_passes':>14} {'ok':>4}"
    print(header)
    print("-" * len(header))

    for task_id in task_ids:
        task_dir = os.path.join(tasks_root, task_id)
        tests_dir = os.path.join(task_dir, "tests")
        stub_path = os.path.join(task_dir, "stub", "solution.py")
        golden_path = os.path.join(task_dir, "mock", "golden.py")

        stub_fails = golden_passes = False

        if os.path.isfile(stub_path):
            with open(stub_path, "r", encoding="utf-8") as fh:
                stub_code = fh.read()
            stub_fails = not run_solution_in_sandbox(stub_code, tests_dir).passed
        if os.path.isfile(golden_path):
            with open(golden_path, "r", encoding="utf-8") as fh:
                golden_code = fh.read()
            golden_passes = run_solution_in_sandbox(golden_code, tests_dir).passed

        ok = stub_fails and golden_passes
        if not ok:
            violations += 1
        rows.append((task_id, stub_fails, golden_passes, ok))
        print(f"{task_id:32} {str(stub_fails):>11} {str(golden_passes):>14} {str(ok):>4}")

    if not task_ids:
        print("(no tasks found)")
        return 1
    return 1 if violations else 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="damascus.runner",
        description="Damascus benchmark runner (one full pass over tasks/).",
    )
    p.add_argument("--tasks", default="tasks/", help="tasks root directory")
    p.add_argument("--out", default="runs/", help="runs output root directory")
    p.add_argument("--cycle", type=int, default=0, help="loop cycle index")
    p.add_argument("--agents", default="AGENTS.md", help="AGENTS.md path (repo root)")
    p.add_argument("--run-id", default=None, help="explicit run id (else timestamp)")
    p.add_argument(
        "--check-tasks",
        action="store_true",
        help="validate that each task's stub fails and mock/golden passes",
    )
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    if args.check_tasks:
        return check_tasks(args.tasks)

    try:
        run_dir = run_benchmark(
            tasks_root=args.tasks,
            out_root=args.out,
            agents_path=args.agents,
            cycle=args.cycle,
            run_id=args.run_id,
        )
    except Exception as exc:  # noqa: BLE001 - only harness errors are fatal
        print(f"[damascus] harness error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    # The run directory path MUST be the final line of stdout (loop.sh reads it).
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
