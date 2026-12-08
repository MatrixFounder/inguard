# Task 004-06: Record Partition by Tag and Dataset Pattern by Mode

## Use Case Connection

- UC-2: Maintainer reproduces the composite numbers from stored scores (alternatives A1, A2).
- RTM: R-02, R-09.
- Acceptance criteria: AC-6.8 (R-06 records never replace a TASK 003 record), AC-9.2 (`analyze.py`
  reads both tags), AC-2.7 (AT-2, AT-3, AT-8).

<!-- contract:goal -->

## Task Goal

Let `analyze.py` read each runs directory once per tag, keep the two partitions apart, and accept
the datasets `e1b` and `e2b` in the composite mode only. The TASK 003 mode writes the same JSON
with or without the new files.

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

- `_read_runs(runs_dirs, tag=_spike.SPIKE_TAG) -> tuple[list[dict], int]`:
  - keeps a record whose `tags` hold `tag` and not the other tag of this harness;
  - skips a record with both tags and counts it in `skipped`, for either tag;
  - `load_runs([runs])` and every TASK 003 caller keep working through the default.
- `_DATASET_RE` stays `wi18-(a|b|c|d|e1|e2)-([a-z0-9]+)` for the TASK 003 mode. A new
  `_COMPOSITE_DATASET_RE` adds `e1b` and `e2b` and rejects any other key.
- `_split_dataset`, `_read_scores`, `_read_labels` and `_collect` take the pattern as a parameter
  with the TASK 003 default.
- New reader for the composite mode, `read_partitions(runs_dirs, work_dir, stats) -> dict`:
  - partition `wi18-spike`: datasets of (a) to (e), TASK 003 pattern;
  - partition `wi18-composite`: datasets `wi18-a-*`, `wi18-b-*`, `wi18-e1b-*`, `wi18-e2b-*`; a
    record of another dataset is skipped and counted;
  - inside a partition, the latest record per (dataset, engine) counts, ordered by `created_at`
    and `id` as `_collect` does;
  - scores and labels through the composite pattern.
- No record of one partition replaces a record of the other.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first. `load_runs([runs])` in `test_unit_10_loaders` stays unchanged
  (PLAN rule 3).

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The partition rule, the two patterns, the skipped counts.

### Component Integration

Task 004-10 reads the R-06 partition for latency and drift. Tasks 004-11a and 004-11b build the
anchors and the JSON from both partitions.

## Execution Sequence

`tdd-strict`:

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2).
   - A test that fails gets
     `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: ...")`.
   - AT-8 passes on the base code, because the TASK 003 pattern already rejects `e1b`. It is a
     pin test and carries no marker.
   - Commit message: `test(task-004-06): AT-2, AT-3, AT-8 and partition tests (red: strict xfail)`.
2. **Green commit.** The code, the markers removed, both `.AGENTS.md` files. TC-STUB-03 of Task
   004-02 drops `read_partitions` (PLAN rule 3). Commit message:
   `feat(task-004-06): run-record partition by tag, dataset pattern by mode`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

Records come from the `_record` helper with explicit tags; score and label files are synthetic,
in `tmp_path`.

### End-to-end Tests

1. **AT-8 (pin test)** — the TASK 003 mode with and without the `e1b` and `e2b` score and label
   files → equal output; fails when the TASK 003 mode uses the extended pattern.
   - Compared: `metrics`, `thresholds`, `d15` and the printed counts.
2. **AT-3** — one test function; fails when the tag filter is dropped:
   - a record with tag `wi18-composite` for dataset `wi18-a-ru` and engine `or-clef` → the TASK
     003 mode and the `wi18-spike` partition of `read_partitions` ignore it;
   - a record with both tags → skipped and counted in both partitions and in the TASK 003 mode.
   - On the stub of `read_partitions` and the base `_read_runs` the test fails, so it carries
     the marker.

### Unit Tests

1. **AT-2** — the composite pattern accepts `wi18-e1b-ru` and rejects `wi18-e1c-ru`; the TASK
   003 pattern rejects `wi18-e1b-ru`; fails when one pattern serves both modes.
2. **TC-UNIT-02 (latest record):** two `wi18-composite` records of `wi18-a-ru` and `or-clef`, the
   later one worse → the later one counts; a `wi18-spike` record of the same pair stays in its
   own partition (AC-6.8); fails when the partitions merge.
3. **TC-UNIT-03 (composite datasets):** a `wi18-composite` record of `wi18-c-test` → skipped and
   counted; fails when the dataset filter is dropped.
4. **TC-UNIT-04 (loader):** a runs directory with one `wi18-spike` record, one
   `wi18-composite` record and one record with both tags → `load_runs([runs])` returns the
   `wi18-spike` record only; fails when a record with both tags is kept. The base code keeps
   it, so the test fails before the change.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- tag filter dropped → AT-3;
- a record with both tags accepted → AT-3, TC-UNIT-04;
- the TASK 003 mode on the composite pattern → AT-8, AT-2;
- composite dataset filter dropped → TC-UNIT-03;
- latest record chosen across partitions → TC-UNIT-02.

### Regression Tests

- The steps of PLAN rule 5. Every TASK 003 `analyze.py` test passes unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.8: R-06 records never replace a TASK 003 record (TC-UNIT-02).
- [x] AC-9.2: `analyze.py` reads `wi18-spike` for R-02 to R-04 and `wi18-composite` for R-05 to
  R-07.
- [x] AC-2.7: AT-2, AT-3 and AT-8 pass and fail under their mutants.
- [x] Each mutant fails at least one test; the review lists the test ids.
- [x] Full regression passes; both `.AGENTS.md` files describe the partitions.

## Hand-back Evidence

- The red run (strict `xfail` count), the pin tests without a marker, and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict` for `_read_runs` and the readers.
