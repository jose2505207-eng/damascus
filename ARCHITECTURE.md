# Damascus — architecture

**Damascus is a self-improving agent factory.** A builder agent attempts a
frozen benchmark of coding tasks; an improver agent reads the failures and may
edit exactly one file — `AGENTS.md`, the rules injected into the builder's
prompt. The loop re-runs the benchmark. Improvement is *falsifiable* (same
tasks, same tests, only the rules change) and *eval-gated* (a change that
lowers the pass rate is reverted and the rejection is logged).

> Damascus steel gets stronger every time it's forged. So does this agent.

## Non-negotiables

1. **Pytest is the only judge.** No LLM ever grades output. No self-grading.
2. **The improver may only write `AGENTS.md`.** Enforced in code by a path
   guard (`damascus/improver.py`), not merely by prompt.
3. **Results are generated, never typed.** The README table is produced by
   `damascus/results.py` from `runs/` artifacts.
4. **The loop runs offline** via `MOCK_MODEL=1` — deterministic, no network
   (after one-time dependency install), no GPU. Real mode swaps in the
   vLLM/Gemma endpoint; nothing else changes.

## File layout

```
AGENTS.md                 # the ONLY file the improver edits (seed rules here)
ARCHITECTURE.md           # this file
loop.sh                   # orchestrates N cycles + the eval gate       [IMPROVER]
Makefile                  # setup / mock-loop / loop / dashboard / results
requirements.txt          # runtime deps                                 [PACK]
Dockerfile                # runs the loop                                [PACK]
README.md  DEMO.md  LICENSE  .gitignore                                  [PACK]

damascus/
    schema.py             # TaskResult / RunSummary / summary.json shape [contracts]
    runner.py             # build + extract + sandbox + pytest -> results[RUNNER]
    mock_fixtures/        # MOCK_MODEL builder + improver fixtures        [RUNNER]
    improver.py           # reads failures, rewrites AGENTS.md (guarded)  [IMPROVER]
    results.py            # runs/ -> README results table                 [IMPROVER]

tasks/
    TASK_FORMAT.md        # task directory contract
    <nn>_<slug>/          # 15 tasks                                      [BENCH]

dashboard/
    app.py                # Streamlit: pass-rate chart, matrix, diff view [DASH]

tests/                    # unit tests for runner/improver/gate/schema
runs/                     # generated artifacts (one dir per benchmark pass)
```

Ownership tags in brackets show which Phase-1 subagent writes each path; the
sets are disjoint so the subagents never touch the same file.

## The loop (`loop.sh N`)

```
run 0  : benchmark with the seed AGENTS.md                 -> runs/<t0>/
best = run 0
for i in 1 .. N-1:
    improver reads runs/<latest>/ failures, writes candidate AGENTS.md
    run i : benchmark with the candidate                   -> runs/<ti>/
    if pass_rate(i) >= pass_rate(best):  keep;  best = i
    else:                                revert AGENTS.md to best's snapshot,
                                         record improver.accepted = false
```

Each benchmark pass is one `python -m damascus.runner` invocation that writes a
complete `runs/<run_id>/` directory (see `schema.py` for the exact shape). The
eval gate and revert live in `loop.sh`; the path-guarded write lives in
`improver.py`.

## Data flow

```
AGENTS.md ─┐
           ├─> runner: prompt = AGENTS.md + task prompt ─> model ─> code block
tasks/  ───┘        ─> extract ```python``` ─> sandbox tmp ─> pytest ─> TaskResult
                    ─> runs/<id>/{summary.json, AGENTS.md, transcripts/}
                                     │
              improver <────────────┘  (reads summary + failing transcripts)
                    └─> new AGENTS.md (path-guarded)
                                     │
              results.py / dashboard <┘ (read runs/ only)
```

## Model interface

OpenAI-compatible chat completions. Config via env:

| var        | default                    | meaning                        |
|------------|----------------------------|--------------------------------|
| `BASE_URL` | `http://localhost:8000/v1` | vLLM OpenAI endpoint           |
| `MODEL`    | `google/gemma-3-27b-it`    | model id (confirm via /models; committed runs used the weight-equivalent `unsloth/gemma-3-27b-it` mirror) |
| `API_KEY`  | `EMPTY`                    | bearer token (redacted in logs)|
| `MOCK_MODEL` | unset                    | `1` = deterministic offline    |

Served in the target deployment by **vLLM on an AMD Instinct MI300X**.
