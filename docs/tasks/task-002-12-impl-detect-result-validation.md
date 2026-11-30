# Task 002-12: Detect-Result Validation

## Use Case Connection

- UC-4: A custom detector fails
- RTM: R-06

<!-- contract:goal -->

## Task Goal

Validate every `Detector.run` result in `detect` against the rule C-11 definition of a malformed
result, so that both runtimes reject the same results with the same code.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/detectors/judge.ts`

- `detect`: a result is malformed when any of these holds (rule C-11):
  - `findings` is not an array;
  - a finding does not validate against `inguard.finding/1` (`ajv`, the compiled `finding`
    validator of `ts/src/_schemas.ts`); plain objects only;
  - an `errors[].code` is outside the closed set;
  - an `errors[].source` is outside `^[a-z0-9:._/@-]{1,128}$`;
  - `windowMeta`, when present, is not an array of plain objects. An absent `windowMeta` is
    valid.
- A malformed result maps per kind (Task 002-11 table).

#### File: `python/inguard/detectors/judge.py`

- `_is_valid_detect_result`: the same checks. Each finding is a `Finding` instance whose fields
  validate against `inguard.finding/1` through `dataclasses.asdict` and the `finding` validator
  of `python/inguard/_schemas.py`. A `dict` finding is malformed (AC-6.4).

#### File: `ts/test/_run-guard-harness.mjs` and `python/tests/test_run_guard.py`

- Harness detector kinds: a custom detector returning one finding with `addressee: "bogus"` and
  `score: 2`; one returning `errors: [{source: "Bad Source", code: "judge_error"}]`.

#### File: `corpus/run_guard.json`

- New vectors (AC-6.1, AC-6.3): the bogus finding and the bad error source, both from
  `acme:rules`, each → `hold` with `detector_error`. Goldens computed in both runtimes.

#### File: `ts/test/parity.test.mjs`

- Pins move by the new vectors.

#### File: `ts/test/detectors-judge.test.mjs` and `python/tests/test_detectors_judge.py`

- Unit tests below.

### Component Integration

Results of the bundled detectors are unchanged: `httpDetector` and `llmJudge` already produce
schema-valid findings. The corpus confirms it.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-6.3):** the shared vector `addressee: "bogus"`, `score: 2` through `runGuard`
   in both runtimes and `run-parity`.
   - Expected Result: `hold`, error `detector_error` from `acme:rules`, identical goldens.
   - Fails when Python skips the field validation.

### Unit Tests

1. **TC-UNIT-01 (AC-6.1):** `detect` on a custom detector returning
   `errors: [{source: "Bad Source", code: "judge_error"}]` → `detector_error`.
   - The same error with source `acme:rules` passes through as `judge_error`.
   - A source of 129 characters → `detector_error`.
2. **TC-UNIT-02 (AC-6.2):** TS plain-object finding missing `mode` → malformed; a valid plain
   object → accepted.
3. **TC-UNIT-03 (AC-6.4):** Python `dict` finding → malformed; valid `Finding` → accepted.
4. **TC-UNIT-04:** `windowMeta: "x"` → malformed; absent `windowMeta` → valid.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-6.1: TC-UNIT-01 passes in both runtimes; the vector passes in both.
- [ ] AC-6.2: TC-UNIT-02 passes.
- [ ] AC-6.3: TC-E2E-01 passes; parity pins match.
- [ ] AC-6.4 (code part): TC-UNIT-03 passes.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. The README note on the typed Python API is Task 002-37.
