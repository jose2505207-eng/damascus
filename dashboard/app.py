"""Damascus dashboard — a read-only Streamlit view over ``runs/``.

    streamlit run dashboard/app.py

This app *never* calls a model and *never* runs a task. It only reads the
artifacts produced by the loop: ``runs/<run_id>/summary.json`` (parsed with
``damascus.schema.RunSummary``) and the ``AGENTS.md`` snapshot beside it.

The data-loading, matrix-building and diff functions below are pure (no
``st.*`` calls) so they can be unit-tested without a running Streamlit server.
All the ``st.*`` layout lives in :func:`render`, invoked from ``main``.
"""

from __future__ import annotations

import difflib
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# --- make ``from damascus.schema import RunSummary`` work when launched via
#     ``streamlit run dashboard/app.py`` from the repo root ------------------
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pandas as pd  # noqa: E402

from damascus.schema import RunSummary  # noqa: E402

TAGLINE = "Damascus steel gets stronger every time it's forged. So does this agent."
RUNS_DIR = _REPO_ROOT / "runs"


# ---------------------------------------------------------------------------
# Pure helpers (no Streamlit) — safe to import and unit-test.
# ---------------------------------------------------------------------------


@dataclass
class LoadedRun:
    """A parsed :class:`RunSummary` plus the directory it came from."""

    summary: RunSummary
    run_dir: Path

    @property
    def run_id(self) -> str:
        return self.summary.run_id


def load_runs(runs_dir: Path | str) -> list[LoadedRun]:
    """Load every ``runs/<id>/summary.json`` sorted by timestamp (ascending).

    Missing or empty ``runs/`` yields an empty list. Unparseable directories
    are skipped rather than raising, so one bad artifact can't blank the app.
    """

    runs_dir = Path(runs_dir)
    loaded: list[LoadedRun] = []
    if not runs_dir.is_dir():
        return loaded
    for child in sorted(runs_dir.iterdir()):
        summary_path = child / "summary.json"
        if not summary_path.is_file():
            continue
        try:
            summary = RunSummary.from_json(summary_path.read_text(encoding="utf-8"))
        except (ValueError, KeyError, OSError):
            continue
        loaded.append(LoadedRun(summary=summary, run_dir=child))
    loaded.sort(key=lambda lr: lr.summary.timestamp)
    return loaded


def _run_label(run: LoadedRun) -> str:
    """Short human label for a run, e.g. ``c0 · 20260711-101500``."""

    return f"c{run.summary.cycle} · {run.run_id}"


def pass_rate_frame(runs: list[LoadedRun]) -> pd.DataFrame:
    """One row per run with cycle, pass_rate (as %), mode and label.

    Indexed by cycle so ``st.line_chart`` plots pass rate over the loop.
    """

    rows = []
    for run in runs:
        s = run.summary
        rows.append(
            {
                "cycle": s.cycle,
                "run_id": s.run_id,
                "pass_rate": round(s.pass_rate * 100.0, 1),
                "mode": "mock" if s.mock else "real",
                "num_passed": s.num_passed,
                "num_tasks": s.num_tasks,
                "label": _run_label(run),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.set_index("cycle")
    return df


def pass_fail_matrix(runs: list[LoadedRun]) -> pd.DataFrame:
    """Per-task pass/fail matrix: rows = task_id, columns = run labels.

    Cells are ``True`` (passed), ``False`` (failed) or ``pd.NA`` (task absent
    from that run). Task order follows the union of task ids, first-seen first.
    """

    task_order: list[str] = []
    seen: set[str] = set()
    for run in runs:
        for result in run.summary.results:
            if result.task_id not in seen:
                seen.add(result.task_id)
                task_order.append(result.task_id)

    data: dict[str, dict[str, object]] = {}
    for run in runs:
        col = _run_label(run)
        by_task = {r.task_id: r.passed for r in run.summary.results}
        data[col] = {task: by_task.get(task, pd.NA) for task in task_order}

    df = pd.DataFrame(data, index=pd.Index(task_order, name="task_id"))
    return df


def matrix_to_symbols(matrix: pd.DataFrame) -> pd.DataFrame:
    """Render a boolean pass/fail matrix as ✅ / ❌ / — for display."""

    def symbol(value: object) -> str:
        if value is True:
            return "✅"
        if value is False:
            return "❌"
        return "—"

    if matrix.empty:
        return matrix
    return matrix.map(symbol)


def read_agents_md(run: LoadedRun) -> str:
    """Return the AGENTS.md snapshot text for a run (empty if missing)."""

    snapshot = run.summary.agents_md_snapshot or "AGENTS.md"
    path = run.run_dir / snapshot
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def read_agents_diff_patch(run: LoadedRun) -> Optional[str]:
    """Return the improver's stored ``agents_diff.patch`` text, if present."""

    improver = run.summary.improver
    if improver is None or not improver.diff:
        return None
    path = run.run_dir / improver.diff
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def diff_agents_md(older: LoadedRun, newer: LoadedRun) -> str:
    """Unified diff between two runs' AGENTS.md snapshots (diff-syntax text)."""

    older_text = read_agents_md(older).splitlines(keepends=True)
    newer_text = read_agents_md(newer).splitlines(keepends=True)
    diff = difflib.unified_diff(
        older_text,
        newer_text,
        fromfile=f"{_run_label(older)}/AGENTS.md",
        tofile=f"{_run_label(newer)}/AGENTS.md",
        lineterm="",
    )
    lines = list(diff)
    if not lines:
        return "(no differences between the two AGENTS.md snapshots)"
    return "\n".join(lines)


def baseline_and_latest(runs: list[LoadedRun]) -> tuple[Optional[float], Optional[float]]:
    """(baseline pass_rate, latest pass_rate) as fractions, or (None, None)."""

    if not runs:
        return None, None
    return runs[0].summary.pass_rate, runs[-1].summary.pass_rate


# ---------------------------------------------------------------------------
# Streamlit layout — everything below touches ``st`` and needs a server.
# ---------------------------------------------------------------------------


def render(runs_dir: Path | str = RUNS_DIR) -> None:
    """Draw the whole dashboard. Imports Streamlit lazily so the pure helpers
    above stay importable in environments without Streamlit installed."""

    import streamlit as st

    st.set_page_config(page_title="Damascus", page_icon="🗡️", layout="wide")

    runs = load_runs(runs_dir)

    # -- 1. Header + headline metric ---------------------------------------
    st.title("🗡️ Damascus")
    st.caption(TAGLINE)

    if not runs:
        st.info(
            "No runs found yet. Generate some with `make mock-loop` (or "
            "`make loop`), then reload this page. The dashboard reads "
            f"`{Path(runs_dir)}` and never runs a model itself."
        )
        return

    baseline, latest = baseline_and_latest(runs)
    assert baseline is not None and latest is not None  # runs is non-empty
    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Baseline pass rate", f"{baseline * 100:.0f}%")
    col_b.metric(
        "Latest pass rate",
        f"{latest * 100:.0f}%",
        delta=f"{(latest - baseline) * 100:+.0f} pts",
    )
    col_c.metric("Cycles", str(len(runs)))

    modes = {("mock" if r.summary.mock else "real") for r in runs}
    st.caption(f"Runs mode: {', '.join(sorted(modes))} · model: {runs[-1].summary.model}")

    # -- 2. Pass-rate-per-run line chart -----------------------------------
    st.subheader("Pass rate per cycle")
    rate_df = pass_rate_frame(runs)
    st.line_chart(rate_df["pass_rate"], y_label="pass rate (%)", x_label="cycle")
    if len(modes) > 1:
        st.caption("Note: this chart mixes mock and real runs — see the mode column below.")
    st.dataframe(
        rate_df[["run_id", "mode", "num_passed", "num_tasks", "pass_rate"]],
        use_container_width=True,
    )

    # -- 3. Per-task pass/fail matrix --------------------------------------
    st.subheader("Per-task pass/fail matrix")
    matrix = pass_fail_matrix(runs)
    if matrix.empty:
        st.write("No task results recorded.")
    else:
        symbols = matrix_to_symbols(matrix)

        def _color(cell: str) -> str:
            if cell == "✅":
                return "background-color: #1b5e20; color: white"
            if cell == "❌":
                return "background-color: #7f1d1d; color: white"
            return "color: #888"

        st.dataframe(symbols.style.map(_color), use_container_width=True)

    # -- 4. AGENTS.md diff viewer ------------------------------------------
    st.subheader("AGENTS.md diff viewer")
    labels = [_run_label(r) for r in runs]
    by_label = {_run_label(r): r for r in runs}
    dc1, dc2 = st.columns(2)
    older_label = dc1.selectbox("From (older)", labels, index=0)
    newer_label = dc2.selectbox("To (newer)", labels, index=len(labels) - 1)
    older_run = by_label[older_label]
    newer_run = by_label[newer_label]
    st.code(diff_agents_md(older_run, newer_run), language="diff")

    stored = read_agents_diff_patch(newer_run)
    if stored is not None:
        with st.expander(f"Stored improver patch for {newer_label} (agents_diff.patch)"):
            st.code(stored, language="diff")

    # -- 5. Per-run detail expanders ---------------------------------------
    st.subheader("Run details")
    for run in reversed(runs):  # newest first
        s = run.summary
        header = f"{_run_label(run)} — {s.num_passed}/{s.num_tasks} passed ({s.pass_rate * 100:.0f}%)"
        with st.expander(header):
            st.write(f"**Model:** {s.model}")
            st.write(f"**Mode:** {'mock' if s.mock else 'real'}")
            st.write(f"**Timestamp:** {s.timestamp}")
            imp = s.improver
            if imp is None:
                st.write("**Improver:** — (baseline run)")
            else:
                verdict = "accepted ✅" if imp.accepted else "rejected ❌"
                applied = "applied" if imp.applied else "not applied"
                st.write(f"**Improver:** {applied}, {verdict}")
                st.write(f"**Reason:** {imp.reason}")
                if imp.prev_pass_rate is not None and imp.new_pass_rate is not None:
                    st.write(
                        f"**Pass rate:** {imp.prev_pass_rate * 100:.0f}% → "
                        f"{imp.new_pass_rate * 100:.0f}%"
                    )


def main() -> None:
    render()


if __name__ == "__main__":
    main()
