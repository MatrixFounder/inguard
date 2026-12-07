# Task 004-03: Stubs of `timing.py`, Source Key `f` and the Spend Sum Over a List

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (step 5, R-05 datasets).
- UC-3: Operator measures latency and cost per window on the local host.
- RTM: R-05, R-06, R-09.
- Acceptance criteria: AC-6.2 (the script is committed), AC-9.2 (interface part: repeatable
  `--runs-dir`, the tag constant), AC-9.5 (no URL check is changed here).

<!-- contract:goal -->

## Task Goal

Add the new interfaces of AD-18 rules 6, 8, 11 and 12 as stubs. They are `timing.py`, the source
key `f`, the tag constant `COMPOSITE_TAG`, the new layout keys and print names, and a repeatable
`run.py --runs-dir` whose spend sum takes a list.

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

### New Files

#### File: `eval/decision-spike/timing.py`

- Module docstring: AD-18 rule 8 (warm-up, one window per call, rows `{id, ms}`, loopback only,
  sources `a` and `b` only).
- `_parser()`: `--source` required, `choices=("a", "b")`; `--work-dir` with the default of
  `_spike.default_work_dir()`; `--sidecar-url` required.
- `main(argv) -> int`: parses, then `raise NotImplementedError`. No connection.
- `if __name__ == "__main__": _spike.script_main(main)`.

### Changes in Existing Files

#### File: `eval/decision-spike/_spike.py`

- `SOURCES` gains `"f"`.
- `COMPOSITE_TAG = "wi18-composite"`. `SPIKE_TAG` stays `wi18-spike`. `BUDGET_USD` stays 1.0
  here; Task 004-04 sets 0.60.
- `layout()` gains `timing` (`work_dir / "timing"`), `composite_data`
  (`work_dir / "composite-data"`) and `registry_composite`
  (`work_dir / "registry.composite.yaml"`).
- `COUNT_NAMES` gains `timed`. `SHA256_NAMES` gains `timing_sha256`.

#### File: `eval/decision-spike/run.py`

- `DATASETS["f"] = ("wi18-e1b-ru", "wi18-e1b-en", "wi18-e2b-ru", "wi18-e2b-en")`.
  `DATASETS["e"]` stays as it is:
  `eval/decision-spike/run.py:38` `"e": ("wi18-e1-ru", "wi18-e1-en"`.
- `--runs-dir`: `required=True`, `action="append"`, `type=Path`. `main` checks each value is a
  directory (exit 2 otherwise).
- `recorded_spend(runs_dirs: Sequence[Path]) -> float`. One directory: the sum of today. Two or
  more: `raise NotImplementedError`. Every caller passes the list.

#### File: `eval/decision-spike/export.py`

- `data()`: the `else` branch becomes `elif source == "e"`. A new branch for `f` raises
  `NotImplementedError` before any connection. `--source f` keeps the `--playground-dir`
  requirement of every source other than (d).

#### File: `python/tests/test_decision_spike.py`

Pin edits of PLAN rule 3, in this commit:

- `SCRIPTS` gains `"timing"`. `test_stub_01` and
  `test_r2_every_script_enters_through_script_main` then cover it.
- `test_stub_05_layout`: the key set gains `timing`, `composite_data`, `registry_composite`.
- `test_stub_04_dprint`: the `SHA256_NAMES` pin gains `timing_sha256`.
- `LINE_RE` accepts `timed=<n>` and `timing_sha256=<64 hex | invalid>`.
- `test_m3_unreadable_record_is_a_stop` and `test_m3_negative_cost_is_a_stop` call
  `rn.recorded_spend([runs])`.
- `test_stub_02_cli_validation_exit_2` gains the `timing.py` cases below.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- A `timing.py` entry (stub), the new layout keys, `COMPOSITE_TAG`, source `f`, the repeatable
  `--runs-dir`.

### Component Integration

Task 004-04 implements the spend sum, 004-05 the export of `f`, 004-09 `timing.py`. `horizon.py`
takes its choices from `_spike.SOURCES` and needs no change for `f`.

Each of those green commits retires the stub tests of what it implements (PLAN rule 3):
TC-STUB-03 and TC-STUB-04 at Task 004-04, TC-STUB-05 at Task 004-05, TC-STUB-02 at Task 004-09.
TC-STUB-01, TC-STUB-06 and TC-STUB-07 stay.

## Execution Sequence

1. One commit: the files above with the stub tests. Commit message:
   `feat(task-004-03): stubs of timing.py, source f and the spend sum over a list`.
2. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
3. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-STUB-01 (exit 2):** subprocess `_run` → exit 2 for each case:
   - `timing.py --source z --work-dir W --sidecar-url http://127.0.0.1:8093`;
   - `timing.py --source d --work-dir W --sidecar-url http://127.0.0.1:8093` (prints
     `error=UsageError`);
   - `timing.py --source a --work-dir W` (no `--sidecar-url`);
   - `run.py --print-budget --runs-dir R --runs-dir M`, where `M` does not exist.
2. **TC-STUB-02 (valid call):** `timing.py --source a --work-dir W --sidecar-url
   http://127.0.0.1:8093` → exit 3, `error=NotImplementedError`, no `timing/` directory.

### Unit Tests

1. **TC-STUB-03:** `rn.recorded_spend([d1, d2])` raises `NotImplementedError`;
   `rn.recorded_spend([d1])` returns the sum of the one directory.
2. **TC-STUB-04:** `run.py --print-budget --runs-dir R1 --runs-dir R2` (both exist) through
   `guarded_main` → 3.
3. **TC-STUB-05:** `ex.main(["data", "--source", "f", ...])` under `net_guard` raises
   `NotImplementedError`; `net_guard` records no call.
4. **TC-STUB-06:** `rn.DATASETS["f"]` equals the four names above; `rn.DATASETS["e"]` equals the
   four TASK 003 names; `_spike.COMPOSITE_TAG == "wi18-composite"`;
   `_spike.SPIKE_TAG == "wi18-spike"`.
5. **TC-STUB-07:** `DPrint().count("timed", 223)` and
   `DPrint().sha256("timing_sha256", "0" * 64)` lines match `LINE_RE`.

### Regression Tests

- The steps of PLAN rule 5. Every `run.py` test with one `--runs-dir` passes unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.2, file part: `timing.py` is committed and enters through `script_main(main)`.
- [x] AC-9.2, interface part: `run.py --runs-dir` is repeatable; `COMPOSITE_TAG` exists.
- [x] The pin edits of PLAN rule 3 for this task land in this commit; the suite passes.
- [x] TC-STUB-01 to TC-STUB-07 pass.
- [x] Full regression passes; both `.AGENTS.md` files describe the stubs.

## Hand-back Evidence

- The commit id and the pytest summary line.

## Notes

`[STUB CREATION]`. No logic, no infrastructure, no performance budget, no hardening.

- The `timing.py` stub has no URL check yet. It raises before any connection. Task 004-09 adds
  the loopback check with its tests and mutants (AC-9.5).
- Reading: the list form of `recorded_spend` is the new interface. Two or more directories raise
  `NotImplementedError` until Task 004-04 (PLAN rule 16).
