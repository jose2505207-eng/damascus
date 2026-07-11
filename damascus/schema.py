"""Damascus data contracts.

This module is the single source of truth for the JSON written to
``runs/<run_id>/summary.json`` and per-task transcripts. Every other module
(runner, improver, results, dashboard) reads/writes these shapes and MUST NOT
invent alternative fields.

Run directory layout (one directory per benchmark pass / cycle)::

    runs/<run_id>/
        summary.json                 # RunSummary, see below
        AGENTS.md                    # snapshot of the rules used for this run
        transcripts/<task_id>.json   # Transcript, one per task
        agents_diff.patch            # unified diff of the AGENTS.md change
                                     # (present only when the improver applied one)

``summary.json`` shape::

    {
      "run_id": "20260711-101500",
      "timestamp": "2026-07-11T10:15:00+00:00",
      "cycle": 0,
      "model": "google/gemma-3-27b-it",
      "mock": true,
      "agents_md_snapshot": "AGENTS.md",
      "num_tasks": 15,
      "num_passed": 6,
      "pass_rate": 0.4,
      "results": [
        {
          "task_id": "01_word_count",
          "passed": false,
          "tests_passed": 3,
          "tests_total": 6,
          "duration_s": 1.23,
          "error": null,
          "transcript": "transcripts/01_word_count.json"
        }
      ],
      "improver": {
        "applied": true,
        "accepted": true,
        "reason": "pass_rate 0.40 -> 0.60",
        "prev_pass_rate": 0.4,
        "new_pass_rate": 0.6,
        "diff": "agents_diff.patch"
      }
    }

For the baseline run (cycle 0) ``improver`` is ``null``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

SCHEMA_VERSION = 1


@dataclass
class TaskResult:
    """Outcome of one task in one benchmark pass."""

    task_id: str
    passed: bool
    tests_passed: int
    tests_total: int
    duration_s: float
    error: Optional[str] = None          # extraction/exec error (redacted), else None
    transcript: str = ""                 # path relative to the run dir

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TaskResult":
        return cls(
            task_id=d["task_id"],
            passed=bool(d["passed"]),
            tests_passed=int(d["tests_passed"]),
            tests_total=int(d["tests_total"]),
            duration_s=float(d["duration_s"]),
            error=d.get("error"),
            transcript=d.get("transcript", ""),
        )


@dataclass
class ImproverInfo:
    """Record of an improver attempt attached to the run it produced."""

    applied: bool                        # did the improver write a new AGENTS.md?
    accepted: bool                       # did the eval gate keep it?
    reason: str
    prev_pass_rate: Optional[float] = None
    new_pass_rate: Optional[float] = None
    diff: Optional[str] = None           # path (relative to run dir) to the unified diff

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ImproverInfo":
        return cls(
            applied=bool(d["applied"]),
            accepted=bool(d["accepted"]),
            reason=d.get("reason", ""),
            prev_pass_rate=d.get("prev_pass_rate"),
            new_pass_rate=d.get("new_pass_rate"),
            diff=d.get("diff"),
        )


@dataclass
class RunSummary:
    """Everything about a single benchmark pass. Serialized to summary.json."""

    run_id: str
    timestamp: str                       # ISO-8601
    cycle: int
    model: str
    mock: bool
    agents_md_snapshot: str              # filename within the run dir ("AGENTS.md")
    num_tasks: int
    num_passed: int
    pass_rate: float
    results: list[TaskResult] = field(default_factory=list)
    improver: Optional[ImproverInfo] = None
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def build(
        cls,
        run_id: str,
        timestamp: str,
        cycle: int,
        model: str,
        mock: bool,
        results: list[TaskResult],
        agents_md_snapshot: str = "AGENTS.md",
        improver: Optional[ImproverInfo] = None,
    ) -> "RunSummary":
        num_tasks = len(results)
        num_passed = sum(1 for r in results if r.passed)
        pass_rate = (num_passed / num_tasks) if num_tasks else 0.0
        return cls(
            run_id=run_id,
            timestamp=timestamp,
            cycle=cycle,
            model=model,
            mock=mock,
            agents_md_snapshot=agents_md_snapshot,
            num_tasks=num_tasks,
            num_passed=num_passed,
            pass_rate=pass_rate,
            results=results,
            improver=improver,
        )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RunSummary":
        return cls(
            run_id=d["run_id"],
            timestamp=d["timestamp"],
            cycle=int(d["cycle"]),
            model=d["model"],
            mock=bool(d["mock"]),
            agents_md_snapshot=d.get("agents_md_snapshot", "AGENTS.md"),
            num_tasks=int(d["num_tasks"]),
            num_passed=int(d["num_passed"]),
            pass_rate=float(d["pass_rate"]),
            results=[TaskResult.from_dict(r) for r in d.get("results", [])],
            improver=ImproverInfo.from_dict(d["improver"]) if d.get("improver") else None,
            schema_version=int(d.get("schema_version", SCHEMA_VERSION)),
        )

    @classmethod
    def from_json(cls, text: str) -> "RunSummary":
        return cls.from_dict(json.loads(text))


# ---- Transcript ---------------------------------------------------------------
# Written to runs/<run_id>/transcripts/<task_id>.json. Kept as a plain dict shape
# (not a dataclass) because it is a debug artifact, not a stable API. Keys:
#   task_id, prompt, agents_md, raw_response, extracted_code,
#   pytest_stdout, pytest_returncode, passed, tests_passed, tests_total
TRANSCRIPT_KEYS = (
    "task_id",
    "prompt",
    "agents_md",
    "raw_response",
    "extracted_code",
    "pytest_stdout",
    "pytest_returncode",
    "passed",
    "tests_passed",
    "tests_total",
)
