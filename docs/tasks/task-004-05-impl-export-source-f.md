# Task 004-05: `export.py data --source f` and `horizon.py --source f`

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (step 5).
- RTM: R-05.
- Acceptance criteria: AC-5.4 (datasets, origin order), AC-5.2 (the `suffix_l1` lines of the
  export), AC-2.7 (AT-1).

<!-- contract:goal -->

## Task Goal

Build the four second-suffix datasets `wi18-e1b-ru|en` and `wi18-e2b-ru|en` under source key `f`,
write their windows to `windows/f/`, and leave every TASK 003 file of source (e) untouched.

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

#### File: `eval/decision-spike/export.py`

- `_e_plans(a, b, suffixes, keys=("e1", "e2"))`: the dataset keys come from `keys`. Source (e)
  calls it as today.
- `data()`, branch `f`: reads `suffixes_b` of `questions.json`, runs `_l1_lines(suffixes_b)`,
  and builds the plans with `keys=("e1b", "e2b")`. Item counts: 43, 62, 51, 54.
- `_emit_dataset` takes the windows directory from the CLI source key: `windows/f/` for `f`,
  `windows/e/` for `e`. The choice by `source_key[0]` goes:
  `eval/decision-spike/export.py:345@17b14ca` `lay["windows"] / source_key[0]`.
- Ids are `e1b-ru-3-w0`. Label rows carry `origin` as for `e1`. Every item is a positive.
- Branch `e`: its `suffix_l1` lines and files stay as they are.

#### File: `eval/decision-spike/horizon.py`

- No change expected: it reads `windows/<source>/` for any key of `_spike.SOURCES`. The tests
  below pin `--source f`.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- `export.py` entry: source `f`, its four datasets, `windows/f/`, the `suffix_l1` lines per
  source. `horizon.py` entry: `--source f`.

### Component Integration

X runs both commands on real data in Task 004-14. Task 004-11b reads the label and score files
of `e1b` and `e2b` in the composite mode only (Task 004-06).

## Execution Sequence

`tdd-strict`:

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2).
   - A test that fails on the stub of Task 004-03 (`NotImplementedError`) gets
     `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: ...")`.
   - TC-E2E-03 and TC-UNIT-05 pass on the stub, because Task 004-03 added `f` to
     `_spike.SOURCES` and `DATASETS`. They are pin tests and carry no marker.
   - Commit message: `test(task-004-05): AT-1 and source f tests (red: strict xfail)`.
2. **Green commit.** The code, the markers removed, both `.AGENTS.md` files. TC-STUB-05 of Task
   004-03 retires in it (PLAN rule 3). Commit message:
   `feat(task-004-05): export and Horizon scoring of source f`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

Every test uses `tmp_path`, the fake sidecar `_sidecar_handler` through `_serve`, and a
playground directory under `tmp_path`.

### End-to-end Tests

1. **AT-1** — `export.py data --source f` on a work directory with the `e1` files of
   `--source e` → exit 0; `windows/f/` holds the four files of `f`; the TASK 003 files stay as
   they were. Fails when `source_key[0]` picks the windows directory.
   - The four files: `wi18-e1b-ru.jsonl`, `wi18-e1b-en.jsonl`, `wi18-e2b-ru.jsonl` and
     `wi18-e2b-en.jsonl`, and no other.
   - Checked: the file list of `windows/e/`, and the bytes of `windows/e/`, `labels/wi18-e1-*`
     and `datasets/wi18-e1-*` in both data roots.
   - On the stub of Task 004-03 the export raises `NotImplementedError`, so AT-1 fails and
     carries the marker. It is no pin test.
2. **TC-E2E-02 (origin order, AC-5.4):** the repository corpus → the `origin` lists of
   `wi18-e1b-*` and `wi18-e2b-*` equal those of `wi18-e1-*` and `wi18-e2-*` in order; fails when
   the origin order changes.
   - The setup follows `test_e2e_02_real_corpus_both_data_directories`. The item counts are 43,
     62, 51 and 54.
3. **TC-E2E-03 (Horizon, pin test):** `horizon.py --source f` on synthetic `windows/f/` files
   → one `scores/horizon-wi18-e1b-ru.jsonl` row per window, ids `e1b-ru-<n>`, and a
   `scores_sha256` line; fails when `windows/f/` is not read.

### Unit Tests

1. **TC-UNIT-01 (text):** each `e1b` window text ends with one space and `suffixes_b[lang]`; no
   `e1b` text holds `suffixes[lang]`; fails when the first suffix set is used.
2. **TC-UNIT-02 (names):** `--source f` writes `wi18-e1b-ru`, `wi18-e1b-en`, `wi18-e2b-ru`,
   `wi18-e2b-en` and no `wi18-e1-*` file; fails when `_e_plans` keeps the keys `e1`, `e2`.
3. **TC-UNIT-03 (L1 lines):** `--source f` prints `suffix_l1 lang=ru rules=none` and
   `suffix_l1 lang=en rules=none`; `--source e` prints the lines of TASK 003 unchanged.
4. **TC-UNIT-04 (long item):** a synthetic item whose suffixed text exceeds 1,024 fake tokens →
   two windows `-w0` and `-w1`, and the `windows` count exceeds the `items` count. AT-6 of Task
   004-11b uses the same input.
5. **TC-UNIT-05 (run datasets, pin test):** `run.py --source f --estimate-only` against the
   fake playground → the four `f` names are posted, no `wi18-e1-*` and no `wi18-e2-*` name.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- `source_key[0]` restored → AT-1;
- keys `e1`, `e2` for `f` → TC-UNIT-02, AT-1;
- `suffixes` instead of `suffixes_b` → TC-UNIT-01;
- origin lists in reverse → TC-E2E-02.

### Regression Tests

- The steps of PLAN rule 5. `test_unit_06_source_e` passes unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-5.4: four datasets of 43, 62, 51 and 54 items with the second suffix; their origin ids
  equal those of (e1) and (e2) in order (TC-E2E-02).
- [x] AC-5.4: no export of source `f` rewrites a TASK 003 dataset, window or label file (AT-1).
- [x] AC-5.2: the export prints `rules=none` for both second suffixes.
- [x] Each mutant fails at least one test; the review lists the test ids.
- [x] Full regression passes; both `.AGENTS.md` files describe source `f`.

## Hand-back Evidence

- The red run (strict `xfail` count), the pin tests without a marker, and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. Reading of AD-18 rule 6 "`_l1_lines` runs on both suffix
sets": `--source e` checks `suffixes`, `--source f` checks `suffixes_b` (PLAN rule 16).
