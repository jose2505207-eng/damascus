# Damascus — 5-minute demo

Everything below runs with `MOCK_MODEL=1` (no GPU; after the one-time
`make setup`, which needs network for pip, the loop itself runs offline). The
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
(The same change appears in the dashboard's **kernel ledger** in the next step.)

---

## 3. The forge dashboard (~1.5 min)

```bash
make dashboard        # builds dashboard/index.html from runs/
```

Open `dashboard/index.html` in a browser (straight from disk — run data is
inlined; fonts/Chart.js come from CDN, so the chart needs network; for
remote/hosted options see "Viewing the dashboard" in [README.md](README.md)):

- **Pass-rate chart** — an upward line across run 1 → run 2 → run 3. Call out
  **run 3's numbers**: the same 15 frozen tasks, more of them green, purely
  because the rules got better.
- **Per-task grid** — red cells turning green run-over-run. Every cell is real
  data from `runs/*/summary.json`.
- **Kernel ledger** — each `AGENTS.md` revision with the rule diff, the reason,
  and the pass rate before → after. **Rejected proposals are displayed as
  prominently as accepted ones.**

---

## 3b. Drive it from Claude over MCP (~1 min, the wow beat)

With the server registered (`claude mcp add damascus -- .venv/bin/python -m damascus_mcp`),
ask Claude:

> "Run one Damascus improvement cycle in mock mode, then tell me what rule the
> improver added and whether the eval gate accepted it."

Claude calls `damascus_improve(cycles=1, mock=True)`, reads the returned ledger
entry, and explains the accepted/rejected decision. Then:

```bash
make dashboard   # refresh — the new run and ledger entry appear in the forge
```

**"I just asked Claude to improve Damascus, and the forge shows what it
learned."** The agent factory is itself a tool other agents can wield.

---

## 4. The honesty beat (~1 min)

This is the part judges should remember:

- **Pytest is the only judge.** No LLM ever grades output — grading is a pytest
  exit code. There is no self-scoring anywhere in the loop.
- **The eval gate is real.** The committed `runs/` include a **real rejection**
  from the MI300X run: the cycle-2 rules proposal dropped the pass rate from
  1.00 to 0.93, so the loop **reverted `AGENTS.md` and logged the rejection** —
  see the red `v3 — Rejected · Reverted` entry in the dashboard's kernel
  ledger, or:

```bash
grep '"accepted": false' runs/ledger.jsonl     # the rejected v3 proposal
```

Close on the tagline: *Damascus steel gets stronger every time it's forged. So
does this agent* — and it only counts the strength pytest can measure.

---

### Real mode (optional, if a vLLM endpoint is handy)

```bash
export BASE_URL=http://localhost:8000/v1
export MODEL=google/gemma-3-27b-it   # committed runs used the weight-equivalent unsloth/gemma-3-27b-it mirror (google repo is HF-gated)
make loop N=3
```

Same loop, same benchmark, same judge — the builder is now **Gemma 3 27B served
by vLLM on an AMD Instinct MI300X**.
