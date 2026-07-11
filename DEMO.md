# Damascus — 5-minute demo

Everything below runs **offline** with `MOCK_MODEL=1` (no GPU, no network). The
point of the demo is to *see the pass rate climb across runs* and to prove that
**pytest is the only judge**.

---

## 0. One-time setup (~30s)

```bash
make setup
```

Creates `.venv` and installs `requirements.txt`. If you are in a hurry, this is
the only prerequisite.

---

## 1. Run the self-improvement loop (~1 min)

```bash
make mock-loop        # == MOCK_MODEL=1 ./loop.sh 3
```

Watch the console: **run 1 starts from the seed `AGENTS.md` and has the lowest
pass rate** — many tasks come back with the plausible-but-wrong "naive"
solution. That low first number is the baseline the rest of the demo improves on.

---

## 2. Show what the improver learned (~1 min)

After the loop, open the newest run's diff to see the *rule the improver added*
in response to the failures it read:

```bash
ls -t runs/*/agents_diff.patch | head -1 | xargs cat
```

Point out that the diff touches **only `AGENTS.md`** — a new task-specific rule
appended below the seed rules. This is the entire "learning" surface: the
improver changes the *instructions*, never the code and never the tests.
(The same diff is viewable in the dashboard's diff viewer in the next step.)

---

## 3. Show the rising pass-rate chart (~1.5 min)

```bash
make dashboard        # streamlit run dashboard/app.py
```

In the browser:

- **Pass-rate chart** — an upward line across run 1 → run 2 → run 3. Call out
  **run 3's numbers**: the same 15 frozen tasks, more of them green, purely
  because the rules got better.
- **Task matrix** — red cells turning green run-over-run.
- **Diff viewer** — the `AGENTS.md` change from step 2, in context.

---

## 4. The honesty beat (~1 min)

This is the part judges should remember:

- **Pytest is the only judge.** No LLM ever grades output — grading is a pytest
  exit code. There is no self-scoring anywhere in the loop.
- **The eval gate is real.** If any run has a `runs/*/summary.json` with the
  improver marked `accepted: false`, open it (or the dashboard's run detail):
  that candidate **lowered** the pass rate, so the loop **reverted `AGENTS.md`
  to the previous snapshot and logged the rejection**. Improvement is only kept
  when the numbers agree.

```bash
grep -l '"accepted": false' runs/*/summary.json | head -1   # a rejected candidate, if any
```

Close on the tagline: *Damascus steel gets stronger every time it's forged. So
does this agent* — and it only counts the strength pytest can measure.

---

### Real mode (optional, if a vLLM endpoint is handy)

```bash
export BASE_URL=http://localhost:8000/v1
export MODEL=google/gemma-3-27b-it
make loop N=3
```

Same loop, same benchmark, same judge — the builder is now **Gemma 3 27B served
by vLLM on an AMD Instinct MI300X**.
