"""Damascus results — render the runs/ artifacts into a Markdown table.

Results are *generated, never typed* (non-negotiable #3): this module reads
every ``runs/*/summary.json`` and renders the canonical results table, and can
splice it into README.md between marker comments.

    python -m damascus.results --runs runs/ [--write-readme]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from damascus.schema import RunSummary

START_MARKER = "<!-- RESULTS:START -->"
END_MARKER = "<!-- RESULTS:END -->"


def load_summaries(runs_dir: str) -> list[RunSummary]:
    """Load every summary.json under ``runs_dir``, sorted by timestamp."""
    root = Path(runs_dir)
    summaries: list[RunSummary] = []
    if not root.exists():
        return summaries
    for summary_path in root.glob("*/summary.json"):
        try:
            summaries.append(RunSummary.from_json(summary_path.read_text(encoding="utf-8")))
        except (ValueError, KeyError, OSError):
            continue
    summaries.sort(key=lambda s: (s.timestamp, s.cycle))
    return summaries


def _improver_cell(summary: RunSummary) -> str:
    imp = summary.improver
    if imp is None:
        return "—"
    verdict = "accepted" if imp.accepted else "rejected"
    prev = imp.prev_pass_rate
    new = imp.new_pass_rate
    if prev is not None and new is not None:
        return f"{verdict} ({prev:.2f}→{new:.2f})"
    return verdict


def render_table(summaries: list[RunSummary]) -> str:
    """Render the Markdown results table plus a compact per-task line."""
    header = (
        "| Run | Cycle | Mode | Model | Pass rate | Passed/Total | Improver |\n"
        "|-----|-------|------|-------|-----------|--------------|----------|"
    )
    rows = [header]
    for s in summaries:
        mode = "mock" if s.mock else "real"
        rows.append(
            f"| {s.run_id} | {s.cycle} | {mode} | {s.model} | "
            f"{s.pass_rate:.2f} | {s.num_passed}/{s.num_tasks} | "
            f"{_improver_cell(s)} |"
        )
    table = "\n".join(rows)

    # Compact per-task pass/fail line for the most recent run.
    if summaries:
        last = summaries[-1]
        marks = " ".join(
            f"{'✅' if r.passed else '❌'}{r.task_id}" for r in last.results
        )
        if marks:
            table += f"\n\n_Latest run `{last.run_id}`:_ {marks}"
    return table


def write_readme(readme_path: str, table: str) -> bool:
    """Splice ``table`` between the RESULTS markers in README.md.

    Returns True if the markers were found and the file rewritten, else False.
    """
    path = Path(readme_path)
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    if START_MARKER not in text or END_MARKER not in text:
        return False
    pre, rest = text.split(START_MARKER, 1)
    _, post = rest.split(END_MARKER, 1)
    new_text = f"{pre}{START_MARKER}\n{table}\n{END_MARKER}{post}"
    path.write_text(new_text, encoding="utf-8")
    return True


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="damascus.results")
    parser.add_argument("--runs", default="runs", help="runs/ directory")
    parser.add_argument("--write-readme", action="store_true", help="splice into README.md")
    parser.add_argument("--readme", default="README.md", help="README path")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    summaries = load_summaries(args.runs)
    table = render_table(summaries)

    if args.write_readme:
        ok = write_readme(args.readme, table)
        if not ok:
            print(table)
            print(
                f"\nWARNING: RESULTS markers not found in {args.readme}; "
                "printed table instead.",
                file=sys.stderr,
            )
        else:
            print(f"Wrote results table to {args.readme} ({len(summaries)} runs).")
    else:
        print(table)
    return 0


if __name__ == "__main__":
    sys.exit(main())
