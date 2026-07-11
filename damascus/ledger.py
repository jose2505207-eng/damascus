"""Damascus decision ledger — one JSON line per improver proposal.

The ledger lives at ``runs/ledger.jsonl``. Each line records one improver
proposal (accepted or rejected) with a fixed schema::

    {
      "version": int,            # v1 = the seed AGENTS.md; every proposal
                                 # (accepted or rejected) consumes the next int
      "run_id": str,
      "timestamp": str,          # ISO-8601, reused from the run's summary.json
      "accepted": bool,
      "reason": str,
      "prev_pass_rate": float,
      "new_pass_rate": float,
      "added": [str],            # content lines added by the AGENTS.md diff
      "removed": [str]           # content lines removed by the AGENTS.md diff
    }

``added``/``removed`` are the content lines of the unified diff with the
leading ``+``/``-`` stripped; ``---``/``+++``/``@@`` headers and blank content
lines are excluded.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

LEDGER_FILENAME = "ledger.jsonl"


# --------------------------------------------------------------------------- #
# Diff parsing
# --------------------------------------------------------------------------- #
def parse_diff(diff_text: str) -> tuple[list[str], list[str]]:
    """Return ``(added, removed)`` content lines from a unified diff.

    Strips the ``+``/``-`` prefix, skips ``---``/``+++`` file headers and
    ``@@`` hunk headers, and drops blank content lines.
    """
    added: list[str] = []
    removed: list[str] = []
    for line in (diff_text or "").splitlines():
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith("+"):
            content = line[1:]
            if content.strip():
                added.append(content)
        elif line.startswith("-"):
            content = line[1:]
            if content.strip():
                removed.append(content)
    return added, removed


# --------------------------------------------------------------------------- #
# Read / append
# --------------------------------------------------------------------------- #
def _ledger_path(runs_dir: str) -> Path:
    return Path(runs_dir, LEDGER_FILENAME)


def read_ledger(runs_dir: str) -> list[dict]:
    """Return all ledger entries (list of dicts). Missing file -> []."""
    path = _ledger_path(runs_dir)
    if not path.exists():
        return []
    entries: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    return entries


def _run_timestamp(runs_dir: str, run_id: str) -> str:
    """Reuse the run's summary.json timestamp; fall back to now (UTC)."""
    summary_path = Path(runs_dir, run_id, "summary.json")
    try:
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        ts = data.get("timestamp")
        if ts:
            return ts
    except (OSError, json.JSONDecodeError):
        pass
    return datetime.now(timezone.utc).isoformat()


def _append_line(runs_dir: str, entry: dict) -> None:
    path = _ledger_path(runs_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def append_decision(
    runs_dir: str,
    run_id: str,
    accepted: bool,
    reason: str,
    prev_rate: float,
    new_rate: float,
    diff_text: str,
) -> dict:
    """Append one decision line to runs/ledger.jsonl and return the entry.

    Version numbering: v1 is the seed AGENTS.md, so the next proposal's
    version is ``len(existing entries) + 2``.
    """
    existing = read_ledger(runs_dir)
    added, removed = parse_diff(diff_text)
    entry = {
        "version": len(existing) + 2,
        "run_id": run_id,
        "timestamp": _run_timestamp(runs_dir, run_id),
        "accepted": bool(accepted),
        "reason": reason,
        "prev_pass_rate": float(prev_rate),
        "new_pass_rate": float(new_rate),
        "added": added,
        "removed": removed,
    }
    _append_line(runs_dir, entry)
    return entry


# --------------------------------------------------------------------------- #
# Backfill from committed runs
# --------------------------------------------------------------------------- #
def derive_entries_from_runs(
    runs_dir: str, existing_run_ids: set[str] | None = None, start_version: int = 2
) -> list[dict]:
    """Derive ledger entries (in memory, no writes) from runs/*/summary.json.

    Only runs whose summary has an ``improver`` record produce entries; runs
    already present in ``existing_run_ids`` are skipped. Entries are sorted by
    the run's timestamp and numbered consecutively from ``start_version``.
    """
    existing_run_ids = existing_run_ids or set()
    candidates: list[tuple[str, dict]] = []
    for summary_path in sorted(Path(runs_dir).glob("*/summary.json")):
        try:
            data = json.loads(summary_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        improver = data.get("improver")
        if not improver or data.get("run_id") in existing_run_ids:
            continue
        candidates.append((data.get("timestamp", ""), data))

    candidates.sort(key=lambda pair: pair[0])

    entries: list[dict] = []
    version = start_version
    for timestamp, data in candidates:
        improver = data["improver"]
        diff_text = ""
        diff_rel = improver.get("diff")
        if diff_rel:
            diff_path = Path(runs_dir, data["run_id"], diff_rel)
            if diff_path.exists():
                diff_text = diff_path.read_text(encoding="utf-8")
        added, removed = parse_diff(diff_text)
        entries.append(
            {
                "version": version,
                "run_id": data["run_id"],
                "timestamp": timestamp,
                "accepted": bool(improver.get("accepted")),
                "reason": improver.get("reason", ""),
                "prev_pass_rate": float(improver.get("prev_pass_rate") or 0.0),
                "new_pass_rate": float(improver.get("new_pass_rate") or 0.0),
                "added": added,
                "removed": removed,
            }
        )
        version += 1
    return entries


def backfill_from_runs(runs_dir: str) -> list[dict]:
    """Append ledger entries derived from runs not already in the ledger.

    Returns the newly appended entries.
    """
    existing = read_ledger(runs_dir)
    existing_ids = {e["run_id"] for e in existing}
    new_entries = derive_entries_from_runs(
        runs_dir, existing_run_ids=existing_ids, start_version=len(existing) + 2
    )
    for entry in new_entries:
        _append_line(runs_dir, entry)
    return new_entries
