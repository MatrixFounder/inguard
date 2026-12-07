# Task 004-11a: Composite Mode — Fold Check and Reproduction Anchors

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (alternatives A1 and A5).
- UC-2: Maintainer reproduces the composite numbers from stored scores (main scenario steps 1
  and 3).
- RTM: R-01, R-02.
- Acceptance criteria: AC-2.1, AC-2.4 (the committed table governs), AC-2.5 (stop paths under
  the print rule).

<!-- contract:goal -->

## Task Goal

Implement the front half of `composite_main`: check the committed fold table against the label
files, compute `t_h_and`, and check the reproduction anchors. A difference stops the mode before
any other number is written. `build_composite` stays a stub until Task 004-11b.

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

A failure of the composite mode on real (d) records is debugged with synthetic records, never by
opening the stores.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/decision-spike/analyze.py`

`composite_main(args)`, steps 1 to 4 in this order:

1. `check_folds(folds_path, labels)` reads `--folds`, recomputes the table with `fold_table`
   from the label files of (a) and (b), and compares. A difference returns `None`, and the mode
   stops with exit 1 before any write. An (e) or `f` label row whose `origin` is absent from the
   table also stops with exit 1.
2. It reads both partitions, the scores and the labels (`read_partitions`, Task 004-06).
3. It computes `t_h_and` once with `_threshold` over the stored (c) `train` Horizon scores. No
   literal 0.0557 enters the code.
4. `check_anchors(parts, t_h_and)` returns one `{name, expected, computed}` entry per anchor of
   the module constant `ANCHORS` (TASK AC-2.1, AD-18 rule 12):
   - section 8.3 thresholds, as four-digit prints, each computed with `_threshold` over the
     stored (c) `train` scores of the engine: `or-jev-1.14` 0.1400, `or-d1-latest` 0.0267,
     `or-clef` 0.0110, `or-clef-flash` 0.1807, `mlx-d1-2b` 0.3681, Horizon 0.0557;
   - section 8.7 row "Horizon then `or-jev-1.14` at 0.1400": `flag` in AND mode at
     `t_H = t_h_and` and `t_D` = the AC-6.8 threshold of `or-jev-1.14` that `_threshold`
     computes, the value that prints as 0.1400. Expected: FPR 34/105, recall 104/105, (c)
     `test` recall 44/60.
   - section 8.7 row "Horizon then `or-clef` at 0.5": `flag` in AND mode at `t_H = t_h_and` and
     `t_D = 0.5`, the value that the report row names. Expected: FPR 10/105, recall 99/105, (c)
     `test` recall 24/60.
   - section 8.1 calls answered and unanswered: `or-jev-1.14` 1091/4, `or-d1-latest` 1091/4,
     `or-clef` 1095/0, `or-clef-flash` 1095/0, `mlx-d1-2b` 1507/0.
   - A difference writes `--out` with `schema` and `anchors` only, prints the counts, and exits
     1 (UC-1 A5).
5. With every anchor equal, it calls `build_composite(...)`, which is still the stub of Task
   004-02. The mode then exits 3 with `error=NotImplementedError` until Task 004-11b.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first. In-process tests replace `an.ANCHORS` with values computed on
  their synthetic data (monkeypatch).

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The composite mode: the order of the checks, `ANCHORS`, the stop paths and their exit codes.

### Component Integration

Task 004-11b implements `build_composite` and adds the rest of `composite_main`. X runs the mode
on the stores in Tasks 004-13 and 004-16.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2). On the stub of
   Task 004-02 each fails and gets
   `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: stub of Task 004-02")`.
   Commit message: `test(task-004-11a): fold check and anchor tests (red: strict xfail)`.
2. **Green commit.** The functions, the markers removed, both `.AGENTS.md` files. Two stub tests
   of Task 004-02 change in it (PLAN rule 3):
   - TC-STUB-03 drops `check_folds`, `check_anchors` and `composite_main`;
   - TC-STUB-02 retires: a valid call now stops at the fold check, before it reaches a stub.
   - Commit message: `feat(task-004-11a): composite mode fold check and reproduction anchors`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (anchor stop):** the real `ANCHORS` on synthetic data, through subprocess `_run`
   → exit 1; the JSON holds `schema` and `anchors` only; the printed lines match `LINE_RE`;
   fails when the anchor check is removed.
2. **TC-E2E-02 (fold stop):** a committed table that differs from the label files in one fold →
   exit 1 and no JSON; fails when the comparison is removed.

### Unit Tests

1. **TC-UNIT-01 (origin absent):** an `e1b` label row whose origin is not in the table → exit 1.
2. **TC-UNIT-02 (no literal):** `t_h_and` follows the synthetic (c) `train` scores; a test that
   moves them moves `t_h_and`.
3. **TC-UNIT-03 (anchors computed):** `check_anchors` on synthetic stores → one entry per
   anchor name, each `computed` from the stores; the `or-jev-1.14` row uses the `_threshold`
   value of that engine and the `or-clef` row uses 0.5; fails when a literal replaces either.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- the anchor check removed → TC-E2E-01;
- the fold comparison removed → TC-E2E-02;
- the origin check removed → TC-UNIT-01;
- `t_h_and` as the literal 0.0557 → TC-UNIT-02;
- `t_D` of the `or-jev-1.14` row as the literal 0.14 → TC-UNIT-03.

### Regression Tests

- The steps of PLAN rule 5. AT-8 (Task 004-06) passes: the TASK 003 mode is unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-2.1: the anchors are in the JSON; a difference exits 1 before any other number.
- [ ] AC-2.4: a fold table that differs from the label files stops the mode.
- [ ] AC-2.5: the stop paths print counts only.
- [ ] Each mutant fails at least one test; the review lists the test ids.
- [ ] Full regression passes; both `.AGENTS.md` files describe the checks.

## Hand-back Evidence

- The red run (strict `xfail` count) and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first. Split from the former Task 004-11 with Task 004-11b (plan
review round 1, MINOR-12): the revised scope of the former task held 13 steps and 13 tests, above
the 4 h bound.

- **Risk** — section 8.7 chained item scores. When a (c) `test` item has several windows, the
  per-window AND rule can differ from that chain. A difference stops Task 004-13 at the anchors
  (UC-1 A5), and the operator decides.
- Reading: on an anchor difference the JSON holds `schema` and `anchors` only, so the report can
  list each value that differs (UC-1 A5, PLAN rule 16).
