# Task 004-04: Spend Controls — Limit 0.60, Tag `wi18-composite`, Sum Over Every Runs Directory

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (alternative A3).
- UC-3: Operator measures latency and cost per window on the local host (alternative A4).
- RTM: R-09.
- Acceptance criteria: AC-9.2, AC-2.7 (T-12), AC-10.1 (the `eval/.AGENTS.md` lines that state
  the budget 1.0 and the tag `wi18-spike`).

<!-- contract:goal -->

## Task Goal

Set the spend limit of this task to 0.60 USD over the records of its own tag, summed over every
runs directory the command names. Both AD-15 controls read the sum.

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

#### File: `eval/decision-spike/_spike.py`

- `BUDGET_USD = 0.60`. `BUDGET_MARGIN_USD` stays 0.10.

#### File: `eval/decision-spike/run.py`

- The estimate and run bodies carry `"tags": [_spike.COMPOSITE_TAG]` (AD-18 rule 11). No `--tag`
  flag exists.
- `recorded_spend(runs_dirs)` sums `cost_usd` over `<dir>/*/*.json` of every directory, for
  records whose `tags` hold `COMPOSITE_TAG`.
  - It fails closed per file, as today: an unreadable file or a tagged record without a usable
    `cost_usd` raises `SpendUnknown`.
  - A directory named twice is summed twice (AD-18 rule 11 trace: the sum stops earlier).
  - A record with both tags holds `COMPOSITE_TAG` and is summed.
- The gate of `_run_source` and `--print-budget` call it with every `--runs-dir`.
- `--print-budget` prints `0.60 − spend − 0.10` with two decimals; exit 1 when the value is at
  most 0. The stop line names the limit from `BUDGET_USD`.

#### File: `python/tests/test_decision_spike.py`

- New tests below, red first.
- Pin edits of PLAN rule 3, in the green commit:
  - `test_unit_08_first_control`, `test_unit_08_second_control_and_budget`,
    `test_unit_08_estimate_only`, `test_unit_08_unusable_tagged_record_stops`: the tag of the
    records and of the request body becomes `wi18-composite`; the spends and the printed budgets
    are recomputed for 0.60;
  - `test_m1_negative_estimate_stops`, `test_m2_first_control_boundary`, `test_m3_*`: the tag
    becomes `wi18-composite`; the boundary of `test_m2_*` moves to spend plus estimate equal to
    0.60.
- The `_record` helper of the `analyze.py` tests keeps `wi18-spike`: it feeds the TASK 003 mode.

#### File: `eval/.AGENTS.md`

- The `_spike.py` entry: budget 0.60 USD, `COMPOSITE_TAG`.
- The `run.py` entry: `0.60 - spend - 0.10`, the tag `wi18-composite` in the body and in the sum,
  `--runs-dir` repeated, the sum over every directory.
- The source (d) constraints line: cloud runs under the 0.60 USD cap of this task.

#### File: `python/tests/.AGENTS.md`

- The new tests and the changed pins.

### Component Integration

Tasks 004-14 and 004-15 run `run.py` with `"${RUNS_ARGS[@]}"` (PLAN rule 11). `analyze.py` reads
both tags (Task 004-06); this task changes no reader of `analyze.py`.

## Execution Sequence

`tdd-strict`:

1. **Red commit.** D runs the new tests once without markers (PLAN rule 2). On the stub of Task
   004-03 each fails, with `NotImplementedError` (two directories) or on the 1.0 limit and the
   old tag. Each gets `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: ...")`; a
   test that passes is a pin test without a marker. Commit message:
   `test(task-004-04): T-12 and spend tag tests (red: strict xfail)`.
2. **Green commit.** The code, the pin edits, the markers removed, both `.AGENTS.md` files.
   TC-STUB-03 and TC-STUB-04 of Task 004-03 retire in it (PLAN rule 3). Commit message:
   `feat(task-004-04): spend limit 0.60 over every runs directory, tag wi18-composite`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **T-12** — two runs directories with `wi18-composite` records of 0.30 and 0.25 USD, limit
   0.60, estimate 0.10 → the gate stops; fails when only the first directory is summed.
   - The fake playground sees no `/run` call. Exit 1.
2. **TC-E2E-02 (print budget):** records of 0.10 USD and 0.05 USD in two directories →
   `--print-budget` prints `0.35`, exit 0; fails when one directory is left out.

### Unit Tests

1. **TC-UNIT-01 (TASK 003 tag, AC-9.2):** one record tagged `wi18-spike` with 0.297572 USD →
   `--print-budget` prints `0.50`; fails when the sum reads `SPIKE_TAG`.
2. **TC-UNIT-02 (body tag):** the estimate and run bodies equal
   `{"engines": [...], "tags": ["wi18-composite"]}`; fails when `SPIKE_TAG` is sent.
3. **TC-UNIT-03 (limit):** `_spike.BUDGET_USD == 0.60`; `--print-budget` with one empty runs
   directory prints `0.50`.
4. **TC-UNIT-04 (boundary):** spend plus estimate equal to 0.60 → stop; 0.01 below → the run
   starts; fails when `<` becomes `<=`.
5. **TC-UNIT-05 (fail closed):** an unreadable file in the second directory → exit 1 and no run;
   fails when the sum skips the file.
6. **TC-UNIT-06 (both tags):** a record with both tags of 0.20 USD → `--print-budget` prints
   `0.30`.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- sum the first directory only → T-12, TC-E2E-02;
- sum `SPIKE_TAG` → TC-UNIT-01;
- body tag `SPIKE_TAG` → TC-UNIT-02;
- `BUDGET_USD = 1.0` → T-12, TC-UNIT-03;
- `<` becomes `<=` in the gate → TC-UNIT-04;
- an unreadable file skipped → TC-UNIT-05.

No mutant of this task touches a loopback or URL check, so AC-9.5 does not apply here.

### Regression Tests

- The steps of PLAN rule 5.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-9.2: `BUDGET_USD` is 0.60; the gate and `--print-budget` sum `wi18-composite` over every
  `--runs-dir`; the TASK 003 spend does not count; the first start value is 0.50.
- [ ] AC-2.7: T-12 passes and fails under its mutant.
- [ ] AC-9.2: the tests that pinned 1.0 or the old tag changed in the green commit.
- [ ] AC-10.1: the `eval/.AGENTS.md` lines that stated 1.0 and `wi18-spike` for `run.py` state
  0.60 and `wi18-composite`.
- [ ] Each mutant fails at least one test; the review lists the test ids.
- [ ] Full regression passes.

## Hand-back Evidence

- The red run (strict `xfail` count), the pin tests without a marker, and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. Reading: a record with both tags is summed, because it
holds `wi18-composite` (PLAN rule 16). `analyze.py` skips such a record in both partitions
(Task 004-06).
