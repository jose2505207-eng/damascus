"""Damascus static dashboard builder.

Reads the real ``runs/*/summary.json`` files plus the decision ledger and
injects one JSON data object into the frozen dashboard template, producing a
fully self-contained ``dashboard/index.html`` (works from ``file://``,
no fetch, no server).

CLI::

    python -m damascus.dashboard_build [--runs runs] \
        [--template dashboard/template.html] [--out dashboard/index.html] \
        [--write-ledger]

If ``runs/ledger.jsonl`` is missing, ledger entries are derived in memory from
the run summaries (``--write-ledger`` additionally persists them).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from damascus import ledger as ledger_mod

MARKER = "/*__DAMASCUS_DATA__*/"


def _pct(rate: float) -> int:
    return int(round(float(rate) * 100))


def _task_name(task_id: str) -> str:
    """``09_refactor_title_case`` -> ``refactor_title_case``."""
    prefix, _, rest = task_id.partition("_")
    if prefix.isdigit() and rest:
        return rest
    return task_id


def _load_summaries(runs_dir: str) -> list[dict]:
    summaries = []
    for path in sorted(Path(runs_dir).glob("*/summary.json")):
        try:
            summaries.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"warning: skipping unreadable {path}: {exc}", file=sys.stderr)
    summaries.sort(key=lambda s: s.get("timestamp", ""))
    return summaries


def build_data(runs_dir: str, write_ledger: bool = False) -> dict:
    """Assemble the dashboard DATA object from real runs + ledger."""
    summaries = _load_summaries(runs_dir)
    if not summaries:
        raise SystemExit(
            f"error: no runs found under {runs_dir!r} — run ./loop.sh first; "
            "the dashboard renders real data only."
        )

    ledger_entries = ledger_mod.read_ledger(runs_dir)
    if not ledger_entries:
        if write_ledger:
            ledger_entries = ledger_mod.backfill_from_runs(runs_dir)
        else:
            ledger_entries = ledger_mod.derive_entries_from_runs(runs_dir)
    elif write_ledger:
        ledger_entries += ledger_mod.backfill_from_runs(runs_dir)

    # ---- runs ----------------------------------------------------------- #
    runs = []
    for i, s in enumerate(summaries, start=1):
        improver = s.get("improver")
        rejected = bool(improver) and not improver.get("accepted")
        runs.append(
            {
                "id": i,
                "run_id": s["run_id"],
                "rate": _pct(s["pass_rate"]),
                "status": "reject" if rejected else "pass",
            }
        )
    run_index = {r["run_id"]: r["id"] for r in runs}

    # ---- tasks + grid ---------------------------------------------------- #
    task_ids = sorted(r["task_id"] for r in summaries[0].get("results", []))
    tasks = [_task_name(t) for t in task_ids]
    passed_by_run = [
        {r["task_id"]: bool(r["passed"]) for r in s.get("results", [])}
        for s in summaries
    ]
    grid = [
        [passed_by_run[ri].get(task_id, False) for ri in range(len(summaries))]
        for task_id in task_ids
    ]

    # ---- ledger (newest first) ------------------------------------------- #
    ledger_out = []
    for e in sorted(ledger_entries, key=lambda e: e["version"], reverse=True):
        diffs = [{"t": "add", "text": t} for t in e.get("added", [])]
        diffs += [{"t": "remove", "text": t} for t in e.get("removed", [])]
        ledger_out.append(
            {
                "version": f"v{e['version']}",
                "run": run_index.get(e["run_id"], 0),
                "status": "accepted" if e["accepted"] else "rejected",
                "reason": e.get("reason", ""),
                "diffs": diffs,
                "rateBefore": _pct(e.get("prev_pass_rate") or 0.0),
                "rateAfter": _pct(e.get("new_pass_rate") or 0.0),
            }
        )

    # ---- meta ------------------------------------------------------------ #
    accepted_versions = [e["version"] for e in ledger_entries if e["accepted"]]
    kernel_version = max(accepted_versions) if accepted_versions else 1
    latest = summaries[-1]
    n_accepted = len(accepted_versions)
    n_total = len(ledger_entries)
    meta = {
        "kernelVersion": f"v{kernel_version}",
        "model": latest.get("model", "unknown"),
        "currentRate": _pct(latest["pass_rate"]),
        "tasksPassing": f"{latest['num_passed']} / {latest['num_tasks']}",
        "revisions": f"{n_accepted} / {n_total}",
        "baselineRate": _pct(summaries[0]["pass_rate"]),
    }

    return {"runs": runs, "tasks": tasks, "grid": grid, "ledger": ledger_out, "meta": meta}


def build(
    runs_dir: str,
    template_path: str,
    out_path: str,
    write_ledger: bool = False,
) -> dict:
    """Build dashboard HTML at ``out_path``; return the injected DATA object."""
    data = build_data(runs_dir, write_ledger=write_ledger)
    template = Path(template_path).read_text(encoding="utf-8")
    if MARKER not in template:
        raise SystemExit(f"error: marker {MARKER} not found in {template_path}")
    # Escape '</' so the JSON can never terminate the surrounding <script> tag.
    payload = json.dumps(data).replace("</", "<\\/")
    html = template.replace(MARKER, f"const DATA = {payload};")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return data


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="damascus.dashboard_build")
    parser.add_argument("--runs", default="runs", help="runs directory")
    parser.add_argument(
        "--template", default="dashboard/template.html", help="frozen template"
    )
    parser.add_argument("--out", default="dashboard/index.html", help="output HTML")
    parser.add_argument(
        "--write-ledger",
        action="store_true",
        help="persist backfilled ledger entries to runs/ledger.jsonl",
    )
    args = parser.parse_args(argv)
    data = build(args.runs, args.template, args.out, write_ledger=args.write_ledger)
    print(
        f"wrote {args.out}: {len(data['runs'])} runs, "
        f"{len(data['ledger'])} ledger entries, "
        f"current pass rate {data['meta']['currentRate']}%"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
