# Task 002-21: Full-Set Unicode Sweeps of WI-9

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- UC-5: Attacker evades L1 with Unicode separators or marks
- RTM: R-10

<!-- contract:goal -->

## Task Goal

Add the `White_Space ∪ Cf` trim set and the `\s` class as columns of the divergence sweep, so
that the first differing code point fails the check.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/test/unicode-divergence.test.mjs` — the planted-difference tests below.

### Changes in Existing Files

#### File: `ts/scripts/unicode-divergence.mjs`

- Column `trim`: membership in `White_Space ∪ Cf`.
  - Node: the class used by `TRIM_RE` of `ts/src/tool_policy/index.ts` and `BLANK_RE` of
    `ts/src/core/audit.ts` (`[\p{White_Space}\p{Cf}]`).
  - Python: the library's own table (`_trim_unicode` of `python/inguard/tool_policy/__init__.py`
    and the audit blank check).
- Column `ws`: membership in the JS `\s` class of the portable regex dialect.
  - Node: `/\s/u` and `WHITESPACE_EXACT_INTERVALS` of `ts/src/_redos.ts`.
  - Python: `_WHITESPACE_*` intervals of `python/inguard/_redos.py`.
- The Python half runs with the standard library only (the unicode CI job installs nothing).
  It loads the library tables from their source files by path. If a table lives in a module with
  third-party imports, move the table into a stdlib-only leaf module
  `python/inguard/_unicode_sets.py` and import it from both places.
- `--check` compares the new columns over every code point and reports the first difference.
  Known divergences come from `assets/unicode/divergent-codepoints.json` only (AC-10.7, AD-10).

#### File: `assets/unicode/divergent-codepoints.json`

- Extended only by `--write` output when a column shows a real runtime divergence.

#### File: `ts/scripts/.AGENTS.md`

- Name the two new columns.

### Component Integration

Task 002-17 added the Latin-fold column to the same script. One engine and one list serve all
columns (AD-10).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `node ts/scripts/unicode-divergence.mjs --check` with Node 24 and Python 3.14.
   - Expected Result: exit `0`.

### Unit Tests

1. **TC-UNIT-01 (AC-10.7):** planted divergence in the `trim` column.
   - Injection: the script honours the `PYTHON` environment variable. The test writes a POSIX
     wrapper into a temp directory. The wrapper runs the real `.venv/bin/python` with its
     arguments and pipes stdout through `sed`, flipping the `trim` flag of `U+180E` in the table
     line format the sweep prints. The test then runs `--check` with `PYTHON=<wrapper>`.
   - Expected Result: `--check` exits `1` and names `U+180E` and the column. Fails when the
     `trim` column is not compared.
   - The parity tests of `ts/test/parity.test.mjs` use the same wrapper technique
     (`runWithPythonSed`).
2. **TC-UNIT-02 (AC-10.7):** the same for the `ws` column with `U+0085` flipped.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 3 unicode, three entries (Node 22 / Python 3.12 combinations exist only in CI).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-10.7: both columns sweep all code points in both runtimes; the planted-difference tests
  pass; known divergences come from the one list.
- [x] The three Unicode CI entries pass (run ids in the hand-back).
- [x] Full regression passes; `.AGENTS.md` updated.

## Notes

`[TESTING]` task.
