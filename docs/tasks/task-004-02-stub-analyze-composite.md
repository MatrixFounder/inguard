# Task 004-02: Composite Mode Stubs — `--composite`, `--folds`, Function Signatures

## Use Case Connection

- UC-2: Maintainer reproduces the composite numbers from stored scores.
- RTM: R-02.
- Acceptance criteria: AC-2.5 (stub part: print rule, standard library), AC-1.1 (order: this is
  the first composite code, after the AC-1.1 commit), AC-1.6 (the variant cap as a contract).

<!-- contract:goal -->

## Task Goal

Add the composite mode of `analyze.py` as stubs: its two flags, the full exit-2 rules of AD-18,
and the function signatures that Tasks 004-06 to 004-11b implement. A valid composite call exits
3 with `error=NotImplementedError`.

## Privacy and Safety Constraints

PLAN rule 8 applies in full:

- No agent opens a source (d) file, a runs directory, playground `runs/`, or any whip-insight
  file, and no agent runs a (d) step.
- Records are reached only through `analyze.py` (print rule, `script_main(main, always_d=True)`)
  and the spend sum of `run.py`.
- X reads no console or log output of the Horizon sidecar or of the local-only process.
- X writes the spike work directory only through the harness scripts and the commands of the
  task files. It opens no (d) file there.
- The OpenRouter key never enters the repository, a report, a JSON or an agent message.
- No test reads the spike work directory; tests use a temporary directory.
- No script accepts a non-loopback URL.
- The playground at `4f88868` stays unchanged unless the operator approves a change first.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/decision-spike/analyze.py`

- `_parser` gains `--folds FILE` and `--composite` (`store_true`), both optional at the parser.
- `main` enforces the rest of the AD-18 exit-2 rules (exit 2 by `p.error`):
  - `--folds` without `--composite`;
  - `--folds-out` with `--composite`, or with `--folds`;
  - `--composite` without `--folds`, `--runs-dir` or `--out`.
- `main` with `--composite` calls `composite_main(args)`, a stub.
- New constant `MAX_VARIANTS = 10` (AD-18 definitions, TASK AC-1.6).
- Stubs, each with a docstring that cites its AD-18 rule. Each body is
  `raise NotImplementedError`. The lists below hold the full signatures.

Fit and rates (AD-18 rules 1 to 4; Tasks 004-07a and 004-07b):

- `class FitItem(NamedTuple)`: `id: str`, `label: str`,
  `windows: tuple[tuple[float | None, float | None], ...]` (Horizon score and engine score per
  window, `None` when absent), `origin: str | None = None` (the (a) or (b) item of an (e) item).
  The language is the id part, as `a-ru-3` → `ru`.
- `flag(h: float, s: float, t_h: float, t_d: float, mode: str) -> bool`.
- `item_flagged(windows: Sequence[tuple[float, float]], t_h: float, t_d: float,
  mode: str) -> bool`.
- `fit(items: Sequence[FitItem], mode: str, t_h_and: float) -> dict`. It returns `t_h`, `t_d`,
  `tp`, `fp`, `n_pos`, `n_neg`, `pairs` and `unanswered`.
- `cross_fit(items: Sequence[FitItem], folds: Mapping[str, int], mode: str,
  t_h_and: float) -> dict`. It returns `folds` (the five fold fits by fold number), `final` and
  `unanswered`.
- `oof_rates(items: Sequence[FitItem], folds: Mapping[str, int], fits: Mapping,
  mode: str) -> dict`.
- `insample_rates(items: Sequence[FitItem], final: Mapping, mode: str) -> dict`.
- `origin_rates(e_items: Sequence[FitItem], ab_items: Sequence[FitItem],
  folds: Mapping[str, int], fits: Mapping, mode: str) -> dict`.
- `stage_shares(items: Sequence[FitItem], folds: Mapping[str, int], fits: Mapping) -> dict`.

Variants and bars (AD-18 definitions and rule 10; Task 004-08):

- `variants(engine_ids: Sequence[str]) -> list[tuple[str, str]]`: the pairs `(engine, mode)`,
  AND before OR per engine, in the order of `engine_ids`.
  - **Stop.** When the count exceeds `MAX_VARIANTS`, it raises `ValueError` and returns nothing.
    Task 004-11b maps the stop to exit 1.
- `bars(variant: Mapping) -> dict`.
- `screen(variants: Sequence[Mapping]) -> dict`.
- `verdict(variants: Sequence[Mapping]) -> dict`.

Records, latency and snapshots (AD-18 rules 5, 7, 8 and 9; Tasks 004-06 and 004-10):

- `read_partitions(runs_dirs: Sequence[Path], work_dir: Path, stats: dict) -> dict`.
- `read_timing(work_dir: Path, stats: dict) -> dict[str, float | None]`.
- `latency_series(window_ids: Sequence[str], h_ms: Mapping[str, float | None],
  d_ms: Mapping[str, float | None], h_score: Mapping[str, float], t_h_and: float) -> dict`.
  It returns the lists `and`, `or_seq` and `or_par`.
- `latency_summary(series: Sequence[float]) -> dict`.
- `share_and_cost(h_score: Mapping[str, float], t_h_and: float, mode: str,
  costs: Sequence[float]) -> dict`.
- `horizon_shares(scores_by_source: Mapping[str, Sequence[float]], t_h_and: float) -> dict`.
- `check_r06_datasets(t003_records: Sequence[Mapping],
  r06_records: Sequence[Mapping]) -> dict[str, bool]`.
- `snapshot_names(records: Sequence[Mapping]) -> dict[str, list[str]]`.
- `is_dated(name: str) -> bool`.
- `drift(t003: Mapping[str, float | None], r06: Mapping[str, float | None],
  t_d: float) -> dict`.

Composite mode (AD-18 rules 1 and 12; Tasks 004-11a and 004-11b):

- `check_folds(folds_path: Path, labels: Mapping) -> dict[str, int] | None`. It returns the
  id-to-fold map, or `None` on a difference.
- `check_anchors(parts: Mapping, t_h_and: float) -> list[dict]`.
- `build_composite(parts: Mapping, folds: Mapping[str, int], t_h_and: float,
  anchors: Sequence[Mapping], stats: dict) -> dict`.
- `composite_main(args: argparse.Namespace) -> int`.

The TASK 003 mode and the fold-table mode stay as Task 004-01 left them.

#### File: `eval/decision-spike/_spike.py`

- `COUNT_NAMES` gains `variants` (AD-18 rule 12).

#### File: `python/tests/test_decision_spike.py`

- `LINE_RE` accepts `variants=<n>` (PLAN rule 3, same commit).
- The stub tests below.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The composite flags, the exit-2 rules, `MAX_VARIANTS`, the stub list.

### Component Integration

- Task 004-06 implements the record reader.
- Tasks 004-07a and 004-07b implement the fit and the rates.
- Task 004-08 implements the variants and the bars; Task 004-10 latency and snapshots.
- Task 004-11a implements the fold check and the anchors; Task 004-11b `build_composite` and the
  rest of `composite_main`.

A signature may gain parameters in those tasks. Each such change updates the stub test in the
same commit.

Each green commit of those tasks drops from TC-STUB-03 the functions it implements. Task 004-11a
retires TC-STUB-02, and Task 004-11b retires the rest of TC-STUB-03 (PLAN rule 3). TC-STUB-01,
TC-STUB-04, TC-STUB-05 and TC-STUB-06 stay.

## Execution Sequence

1. One commit: flags, exit-2 rules, `MAX_VARIANTS`, stubs, `COUNT_NAMES`, `LINE_RE`, stub tests,
   `.AGENTS.md`. Commit message: `feat(task-004-02): composite mode stubs of analyze.py`.
2. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
3. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-STUB-01 (exit 2 matrix):** subprocess `_run` of `analyze.py` → exit 2 and the one line
   `error=UsageError` for each case:
   - `--folds F --work-dir W --runs-dir R --out O` (no `--composite`);
   - `--composite --folds-out F --work-dir W`;
   - `--folds-out F --folds G --work-dir W`;
   - `--composite --work-dir W --runs-dir R --out O` (no `--folds`);
   - `--composite --folds F --work-dir W --out O` (no `--runs-dir`);
   - `--composite --folds F --work-dir W --runs-dir R` (no `--out`);
   - `--composite --folds G --folds-out F --work-dir W --runs-dir R --out O` (a complete call
     plus `--folds-out`; added by code review round 1, MAJOR-1: only rule 2 rejects it).
   - Fails when one rule is dropped.
2. **TC-STUB-02 (valid call):** `--composite --folds F --work-dir W --runs-dir R --out O` on
   empty `tmp_path` directories → exit 3, the one line `error=NotImplementedError`, no `O`
   written.

### Unit Tests

1. **TC-STUB-03:** each stub function raises `NotImplementedError`; `variants` included.
2. **TC-STUB-04:** `analyze.py` imports only the standard library and `_spike` (`test_stub_01`
   passes unchanged).
3. **TC-STUB-05:** `_spike.COUNT_NAMES` holds `variants`; a `DPrint().count("variants", 10)`
   line matches `LINE_RE`.
4. **TC-STUB-06:** `an.MAX_VARIANTS == 10`; `FitItem` has the fields above, and `origin`
   defaults to `None`.

### Regression Tests

- The steps of PLAN rule 5.
- The TASK 003 mode and the fold-table tests of Task 004-01 pass unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] The AD-18 exit-2 rules hold: TC-STUB-01 passes.
- [x] A valid composite call exits 3 with `error=NotImplementedError` (TC-STUB-02).
- [x] AC-2.5, stub part: `analyze.py` keeps `script_main(main, always_d=True)` and the standard
  library only.
- [x] AC-1.6, contract part: the docstring of `variants` states its stop above `MAX_VARIANTS`.
- [x] AC-1.1 order: this task's first commit is a descendant of the AC-1.1 commit.
- [x] Full regression passes; both `.AGENTS.md` files describe the stubs.

## Hand-back Evidence

- The commit id, and `git merge-base --is-ancestor <AC-1.1 commit> HEAD` exit 0.
- The pytest summary line and the TC-STUB-01 case list.

## Notes

`[STUB CREATION]`. No logic, no infrastructure, no performance budget, no hardening. The stub
task adds no mutants; the logic tasks list them.
