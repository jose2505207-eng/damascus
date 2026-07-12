# Task format

Every benchmark task is a self-contained directory:

```
tasks/<nn>_<slug>/
    prompt.md              # the task, given verbatim to the builder model
    stub/solution.py       # the empty stub the builder must complete
    tests/test_*.py        # pytest suite — the ONLY judge of correctness
    mock/
        golden.py          # a correct solution (passes every test)
        naive.py           # a plausible-but-wrong solution (fails >= 1 test)
        fixture.json        # mock metadata (see below)
```

- `<nn>` is a zero-padded two-digit index (`01`..`15`), `<slug>` is snake_case.
- The **task_id** is the directory name, e.g. `01_word_count`.

## The candidate contract (hard rules — every task obeys these)

1. The builder's code is written to a sandbox as **`solution.py`**.
2. Tests import from that module by name: `from solution import <thing>`.
   Never `import tasks...`, never a task-specific module name.
3. `prompt.md` states the **exact** public API (function/class/CLI names and
   signatures) so the model has an unambiguous target. Copy those names into
   the tests exactly.
4. Tests are **deterministic and hermetic**: no network, no wall-clock
   dependence, no reading outside `tmp_path`. Use pytest's `tmp_path` fixture
   for any file I/O.
5. Each suite has **>= 5 test cases including edge cases** (empty input,
   unicode, off-by-one, mixed line endings, boundary values, error handling).
6. `pytest tasks/<nn>_<slug>/tests -q` must **fail on the empty stub** and
   **pass on `mock/golden.py`**. This is checked by `make check-tasks`.

## The empty stub

`stub/solution.py` defines the public API with bodies that raise
`NotImplementedError` (or return an obviously-wrong constant). Running the
tests against the stub MUST fail — that proves the task measures something.

## Mock fixtures (used only when `MOCK_MODEL=1`)

The mock builder does not call any model. For each task it returns either
`mock/golden.py` or `mock/naive.py`, wrapped in a ```` ```python ```` fence so
the runner's code-extraction path is still exercised offline.

`fixture.json` shape:

```json
{
  "hint_keyword": "empty-input",
  "gotcha": "must return 0 for an empty string, not raise",
  "regresses_on": ["over-general-rule-keyword"]
}
```

Selection rule (implemented in `damascus/mock_fixtures/`):

- if any `regresses_on` keyword appears in `AGENTS.md`       → return `naive.py`
- else if `hint_keyword` appears in the current `AGENTS.md`  → return `golden.py`
- otherwise                                                  → return `naive.py`

The mock improver (in `damascus/improver.py`, mock branch) reads the
`hint_keyword` of each **failing** task and appends it as a rule to
`AGENTS.md`. So each mock cycle turns naive solutions into golden ones for the
tasks it addressed, and the pass rate climbs deterministically with no network
or GPU. In real mode none of `mock/` is consulted — the real model and the
real improver do the work.

`hint_keyword` values must be **unique across tasks** and must be short kebab
tokens unlikely to appear by accident (e.g. `empty-input`, `crlf-normalize`,
`unicode-width`).

### `regresses_on` — exercising the eval gate's reject path offline

`regresses_on` (optional) is a list of `hint_keyword`s that, when present in
`AGENTS.md`, push **this** task back to its naive (failing) solution — modelling
an over-general rule with harmful side effects. It lets mock mode reproduce a
**rejected & reverted** cycle, not just a monotonic climb.

In this benchmark, `08_chunk_list`'s rule is the deliberately over-general
`coerce-all-inputs`, and `01/03/04/05` declare `regresses_on: ["coerce-all-inputs"]`.
Running `make mock-loop` (3 cycles) therefore shows one **accept** (0.33→0.67)
followed by one **reject/revert** (0.67→0.60, reverted) — the eval gate catching
a bad rule, offline. (With more cycles the naive improver keeps re-proposing the
same over-general rule and the gate keeps reverting it; that is expected — the
mock improver has no memory of past rejections.)
