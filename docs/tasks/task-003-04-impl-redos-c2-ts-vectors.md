# Task 003-04: Rule C-2 in TS, 69 Shared Vectors, Parity Pins

## Use Case Connection

- UC-1: Policy author adds a custom pattern
- UC-2: Maintainer merges a change under CI
- RTM: R-01, R-02, R-03, R-04
- Acceptance criteria, TS side and shared corpus: AC-1.1 to AC-1.4, AC-2.1 to AC-2.3, AC-3.1 to
  AC-3.5, AC-4.1 (the TS duplicate), AC-4.2, AC-4.3 (vectors, red run in TS, pins), AC-4.7.

<!-- contract:goal -->

## Task Goal

Port rules 1 to 10 of rule C-2 to `ts/src/_redos.ts` and add the 69 vectors of AC-4.3 to
`corpus/redos.json` so that both runtimes give the same verdict on 177 shared vectors.

<!-- contract:changes -->

## Changes Description

Normative source: rule C-2, rules 1 to 10. Reference implementation: `python/inguard/_redos.py`
after Task 003-03. Where the Python code and the C-2 text differ, the text governs. The difference
stops the task (PLAN rule 11).

### Changes in Existing Files

#### File: `ts/src/_redos.ts`

- Port every change of Task 003-03, step for step:
  - `inlineGroups(pattern: string): string` (rule 7), applied to the second pass only;
  - the chain entry fields `set`, `whole`, `req`, `o`, `p`, `oo`, `grp`, `blk`;
  - rules 1 to 6, 8 and 9, in the order of rule 2;
  - rule 10: `CHAIN_CAP = 32`, `PATH_CAP = 64`, `ABSORBED_CAP = 32`, `WALK_CAP = 16`, and the
    three per-check tables;
  - the fixes of the Task 003-03 code review:
    - the nested-quantifier, overlapping-alternation and nullable-body checks and condition 3 of
      AD-13 belong to the first pass only (B1);
    - absorbed-list membership is a set of structure ids (M1);
    - the prefix walk is computed once per element and prefix; the paths and lookahead bodies of
      one element share it (round 2, MAJOR-2).
- Every reject of rules 1 to 10 returns `polynomial_backtracking`. The public surface of
  `checkRegexSafety` does not change.

#### File: `corpus/redos.json`

- Append the 69 vectors of the two blocks of Task 003-03, with the same ids and patterns.
  `expected_safe` is the `safe` column. The file then holds 177 vectors.
- No new vector repeats the pattern of an existing vector.

#### File: `ts/test/canonical-redos.test.mjs`

- `T3_CASES`, `C2_EXAMPLES` and `WRAP_ELEMENTS`: the same content as the Python lists of Task
  003-03. Each test runs against the ESM and the CJS build.
- Tests: the TS twins of `test_unit_t3_cases`, `test_unit_t3_class_counts`,
  `test_unit_c2_examples`, `test_unit_group_wrap_invariance` and
  `test_unit_delimiter_cases_distinct`.
- AC-4.1: remove the second `^[a-z]+(?:-[a-z]+)*$` entry of `DELIMITER_CASES`,
  `ts/test/canonical-redos.test.mjs:444` `['^[a-z]+(?:-[a-z]+)*$', null],`. The list then holds
  81 entries.
- A test asserts that every `T3_CASES` id is in `corpus/redos.json` with the same pattern, and
  that `expected_safe` equals `reason === null`.

#### File: `python/tests/test_canonical_redos.py`

- `test_unit_t3_cases_match_corpus`: the Python twin of the corpus check above.

#### File: `ts/test/stub-perf.test.mjs`, `python/tests/test_stub_perf.py`

- `REDOS_EXPECTED` gains the 69 entries. It is written from the two blocks of Task 003-03, not
  read from the corpus. It then holds 177 entries.

#### File: `ts/test/parity.test.mjs`

- The pins read `compared=1658` and `corpus-items=1645`. The comment above them names 1645
  corpus items.

#### File: `ts/src/.AGENTS.md`, `ts/test/.AGENTS.md`, `python/tests/.AGENTS.md`

- Describe the TS rules 1 to 10, the 177 vectors, the new test lists, the removed duplicate and
  the pins.

### Component Integration

`checkRegexSafety` serves custom patterns (rules C-7, C-8) and `lintRulePack` (gate 4). The
parity runner evaluates `corpus/redos.json` in both runtimes (`{safe}` per vector).

## Execution Sequence

`tdd-strict`:

1. **Commit 1, tests and vectors.** All edits of the test files, `corpus/redos.json`, both
   `REDOS_EXPECTED` maps and the pins. Each new TS test carries `EXPECTED_FAIL_REASON`.
2. **Red run** with `ts/src/_redos.ts` as at `0efbcf9`:
   - `npm run build && CI=true npm test` fails on the 37 red rows of Task 003-03 in both builds,
     and on the changed `C2_EXAMPLES` and invariance cases;
   - `node scripts/run-parity.mjs` reports diffs on the 37 red ids;
   - `.venv/bin/python -m pytest python/tests` passes.
   - A red row that passes stops the task for analysis.
3. **Commits 2 to n, TS port.** Each commit keeps the existing TS tests passing.
4. **Green run:** all three regression commands pass. Parity reports 1658 compared and 0 diffs.
5. **Mutants (AC-4.7):** M-R01, M-R02 and M-R03 of Task 003-03, ported to TS. Each is a local
   patch, run, recorded and reverted.
6. Update the three `.AGENTS.md` files.

**Stop conditions:** those of Task 003-03, read for the TS runtime. A TS verdict that differs from
Python on a shared vector also stops the task when the C-2 text does not settle it.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-4.3):** `node scripts/run-parity.mjs` → `files=15 compared=1658 diffs=0` and
   `corpus-items=1645`; fails on one runtime diff or a pin mismatch.
2. **TC-E2E-02 (AC-1.1 to AC-3.5):** the TS `T3_CASES` test in ESM and CJS → 69 of 69 pass.
3. **TC-E2E-03 (AC-1.3):** the dual `lintRulePack` of `run-parity` accepts the 23
   bundled rules.

### Unit Tests

1. **TC-UNIT-01:** TS `C2_EXAMPLES` and invariance tests pass in both builds. The split count
   equals the Python count of Task 003-03.
2. **TC-UNIT-02 (AC-4.1):** `DELIMITER_CASES` holds 81 entries and 81 distinct patterns in TS.
3. **TC-UNIT-03 (AC-4.2):** the 108 vectors at `0efbcf9` keep `expected_safe` in both runtimes.
4. **TC-UNIT-04:** `T3_CASES` equals the corpus in both runtimes; fails on one changed pattern.
5. **TC-UNIT-05 (AC-4.7):** each TS mutant fails at least one `T3_CASES` row.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: covered by the 003-11 run (gate 4, TS and Python lint; gate 5, parity)

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-1.1 to AC-3.5: both runtimes give the verdicts of the two blocks of Task 003-03.
- [ ] AC-4.1: the TS duplicate is removed; each runtime lists 81 delimiter cases.
- [ ] AC-4.2: the 108 vectors keep their verdicts.
- [ ] AC-4.3: `corpus/redos.json` holds 177 vectors; the red run shows the 37 red rows in TS; the
  pins read 1658 and 1645; parity reports 0 diffs.
- [ ] AC-4.7, TS part: each mutant fails at least one row.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Hand-back Evidence

- The commit id of commit 1, its `npm test` failures and its parity diffs, by vector id.
- The green run of the three commands, with the parity totals line.
- Per mutant: the patch summary and the failing ids.
- CI: covered by the 003-11 run.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. The Python red run is in Task 003-03 and the TS red run
is commit 1 here. Both run against library code equal to `0efbcf9` (PLAN rule 2).
