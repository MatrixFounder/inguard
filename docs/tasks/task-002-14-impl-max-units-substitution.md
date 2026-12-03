# Task 002-14: `{{MAX_UNITS}}` Substitution and `runGuard` `max_units`

## Use Case Connection

- UC-6: Policy sets `span.max_units` other than 2
- RTM: R-07

<!-- contract:goal -->

## Task Goal

Substitute `{{MAX_UNITS}}` in the judge rubric per call and pass `policy.span.max_units` from
`runGuard` on every judge call, so that the quote limit the judge reads equals the limit
`verifySpan` enforces.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/detectors/judge.ts` and `python/inguard/detectors/judge.py`

Rule C-12 procedure:

1. At construction: derive `id` and `revision` from the unsubstituted rubric (`judge:wi63-v2`;
   a literal rubric gets `judge:custom` and the first 12 hex digits of `sha256(text)`).
2. First `run`: load the rubric text (bundled id after `verifyAssetPins`), normalize CRLF, trim
   the end; cache the unsubstituted text.
3. Per `run` call: absent `maxUnits` → `2`. Present and not a positive safe integer (TS
   `Number.isSafeInteger`; Python `int`, not `bool`, at most `2**53 - 1`) → add `judge_error`
   and send no transport call.
4. Per call: replace every `{{MAX_UNITS}}` with the decimal digits.
5. Per call: append the substituted text to the fence `system` block; the retry note is
   unchanged. A rubric without the token is unchanged.

- `detect` forwards `maxUnits` / `max_units` to `run` unchanged and does not validate it.

#### File: `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`

- Pass `maxUnits: policy.span.max_units` / `max_units=` on the first judge call and on every
  retry call. No read of `detectors.<id>.rubric` (AD-6).

#### File: `ts/test/_run-guard-harness.mjs` and `python/tests/test_run_guard.py`

- The recorded judge transport keeps the `system` text of each call; a vector expectation
  `judge_system_states` names the number the quote-length line must state.
- A vector field `adapters.judge.rubric` and `adapters.judge.lang` select the judge rubric and
  language. The harness default stays `wi63-v1` / `ru` (`ts/test/_run-guard-harness.mjs:105@78e11e8`
  `rubric: 'wi63-v1'`, `python/tests/test_run_guard.py:182@78e11e8` `rubric="wi63-v1"`); Task 002-15
  moves the default.

#### File: `corpus/run_guard.json`

- New vectors (AC-7.6): judge built on `wi63-v2`, `span.max_units` 1, 2, and 3, each in `ru` and
  `en` (six vectors), with goldens. One of them runs a retry and asserts the number on both
  calls.

#### File: `ts/test/parity.test.mjs`

- Pins move by the six vectors.

#### File: `ts/test/stub-max-units.test.mjs` and `python/tests/test_stub_max_units.py`

- The Task 002-05 assertion on the literal token changes to the digits.

### Component Integration

Task 002-15 switches the shipped defaults to `wi63-v2`. A judge on `wi63-v1` keeps the fixed "2"
(UC-6 A1).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-7.6):** the six vectors in both runtimes and `run-parity`.
   - Expected Result: the quote-length line of every recorded `system` text states the policy
     value; goldens match; parity `diffs=0`.
   - Fails when `runGuard` stops passing `max_units`.

### Unit Tests

1. **TC-UNIT-01 (AC-7.4):** direct `detect` on a `wi63-v2` judge without `maxUnits` → the text
   states `2`.
2. **TC-UNIT-02 (AC-7.4):** `maxUnits` `0`, `-1`, `1.5`, `"3"`, `True` (Python), `2**53` →
   `judge_error`, zero transport calls.
3. **TC-UNIT-03 (AC-7.4):** a literal rubric with two `{{MAX_UNITS}}` tokens and `maxUnits: 4`
   → both replaced; a literal rubric without the token → unchanged text.
4. **TC-UNIT-04 (AC-7.7):** `Finding.source` of a `wi63-v2` judge is `judge:wi63-v2`; a literal
   rubric's default revision equals the hash prefix of the unsubstituted text.
5. **TC-UNIT-05 (AC-7.3):** a non-judge detector receives `maxUnits` and ignores it.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-7.3: `runGuard` passes `span.max_units` on the first and every retry call; `detect`
  forwards it.
- [x] AC-7.4: TC-UNIT-01 to TC-UNIT-03 pass in both runtimes.
- [x] AC-7.6: TC-E2E-01 passes in both languages; parity pins match.
- [x] AC-7.7 (source id): TC-UNIT-04 passes.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`.

**Why substitution per call.** One `wi63-v2` sha256 covers every `max_units`; measurement
identity is the pair (rubric sha256, `span.max_units`) (AD-6).
