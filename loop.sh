#!/usr/bin/env bash
# Damascus self-improvement loop.
#
#   ./loop.sh [N]      (default N=3)
#
# cycle 0 : run the benchmark with the seed AGENTS.md -> baseline.
# cycle i : improver rewrites AGENTS.md from the best run's failures, the
#           benchmark re-runs, and an eval gate keeps the change only if the
#           pass rate did not drop (otherwise AGENTS.md is reverted).
#
# Everything is deterministic and offline under MOCK_MODEL=1 (passed through).
set -euo pipefail

# Prefer the project virtualenv if present so `make setup && make mock-loop`
# (and a bare `./loop.sh`) work without `source .venv/bin/activate`.
if [[ -x ".venv/bin/python3" ]]; then
  PATH="$PWD/.venv/bin:$PATH"
fi

N="${1:-3}"
AGENTS="AGENTS.md"
TASKS="tasks/"
OUT="runs/"

# Resolve the Python interpreter. Prefer the project virtualenv created by
# `make setup` (it has pytest/openai); honor an explicit $PYTHON override (the
# Makefile passes one); fall back to system python3 for global installs.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -z "${PYTHON:-}" ]]; then
  if [[ -x "$SCRIPT_DIR/.venv/bin/python" ]]; then
    PYTHON="$SCRIPT_DIR/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

read_rate() {  # read_rate <run_dir> -> prints pass_rate float
  "$PYTHON" -c 'import sys,json; print(json.load(open(sys.argv[1]+"/summary.json"))["pass_rate"])' "$1"
}

# --- cycle 0: baseline -----------------------------------------------------
echo "[cycle 0] baseline run with seed ${AGENTS}"
best_run="$("$PYTHON" -m damascus.runner --tasks "$TASKS" --out "$OUT" --cycle 0 | tail -1)"
best_rate="$(read_rate "$best_run")"
declare -a RATES=("$best_rate")
echo "[cycle 0] run=${best_run} pass_rate=${best_rate}"

# --- cycles 1..N-1: propose / run / gate ----------------------------------
for ((i = 1; i < N; i++)); do
  echo "[cycle ${i}] proposing AGENTS.md from best run ${best_run}"
  "$PYTHON" -m damascus.improver propose --run "$best_run" --agents "$AGENTS" >/dev/null

  new_run="$("$PYTHON" -m damascus.runner --tasks "$TASKS" --out "$OUT" --cycle "$i" | tail -1)"

  decision="$("$PYTHON" -m damascus.improver gate \
    --prev-rate "$best_rate" \
    --prev-agents "$best_run/$AGENTS" \
    --new-run "$new_run" \
    --agents "$AGENTS" | tail -1)"

  new_rate="$(read_rate "$new_run")"
  RATES+=("$new_rate")

  if [[ "$decision" == "ACCEPT" ]]; then
    best_run="$new_run"
    best_rate="$new_rate"
    echo "[cycle ${i}] ACCEPT run=${new_run} pass_rate=${new_rate} (new best)"
  else
    echo "[cycle ${i}] REJECT run=${new_run} pass_rate=${new_rate} (reverted; best stays ${best_rate})"
  fi
done

# --- summary ---------------------------------------------------------------
echo
echo "=== pass_rate per cycle ==="
for ((c = 0; c < ${#RATES[@]}; c++)); do
  echo "cycle ${c}: ${RATES[$c]}"
done
echo "best run: ${best_run} (pass_rate=${best_rate})"
