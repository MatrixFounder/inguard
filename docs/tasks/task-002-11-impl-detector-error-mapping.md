# Task 002-11: `detector_error` Mapping, Prefilter Coverage, and Override Vectors

## Use Case Connection

- UC-4: A custom detector fails
- RTM: R-05

<!-- contract:goal -->

## Task Goal

Make `detect` and `runGuard` emit `detector_error` for failures of detectors whose id is neither
`judge:*` nor `sidecar:*`, so that a custom detector failure carries its own overridable code in
both runtimes.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/detectors/judge.ts` and `python/inguard/detectors/judge.py`

- `detect`: classify the detector by kind (rule C-11 table).
  - `llmJudge` instance (any `id`) or `id` starting `judge:` → `judge_error` / `judge_timeout`.
  - `id` starting `sidecar:` → `sidecar_error` / `sidecar_timeout`.
  - Any other id → `detector_error` for a throw or a malformed result; `deadline_exceeded` for a
    timeout or abort.
  - `deadlineMs <= 0` → `deadline_exceeded` for every kind (unchanged).
- The `llmJudge` instance test uses an internal brand (TS `Symbol`, Python class check), not
  the `id` string.

#### File: `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`

- Prefilter coverage: a window without a finite score adds `sidecar_error` when the prefilter id
  starts with `sidecar:`, else `detector_error` (AC-5.4). Today the TS line is
  `addError(errors, pre.id, 'sidecar_error')`; the Python twin is in `run_guard`.

#### File: `ts/test/_run-guard-harness.mjs` and `python/tests/test_run_guard.py`

- Harness detector kinds for vectors: a custom detector `acme:rules` that throws; one that
  returns a malformed result (`findings` not a list); a custom prefilter `acme:pre` that scores
  3 of 4 windows.

#### File: `corpus/run_guard.json`

- New vectors (AC-5.6), each with golden `decision_sha256` and `audit_sha256`:
  - throwing custom detector, default policy → `hold`, error `detector_error`;
  - malformed result from a custom detector → `hold`, `detector_error`;
  - unscored custom prefilter → window flagged for the judge, error `detector_error` with source
    `acme:pre`;
  - `on_detector_error: pass` override → `pass` with the error row kept;
  - `channel_error_overrides.<channel>: audit` override → `audit`.
- Existing vectors keep their goldens.

#### File: `ts/test/parity.test.mjs`

- Pins: `compared`, `corpus-items`, and the `AC-1.6` audit-array count move by the new vectors.

#### File: `ts/test/detectors-judge.test.mjs` and `python/tests/test_detectors_judge.py`

- Unit tests of the classification table.

### Component Integration

`decide` already resolves `detector_error` as an A1 code (Task 002-01). Task 002-12 extends the
malformed-result definition.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-5.6):** the five new `corpus/run_guard.json` vectors in both runtimes and
   `run-parity`.
   - Expected Result: decision and audit goldens match in both runtimes; parity `diffs=0`.
   - Fails when the custom branch maps back to `sidecar_error`.

### Unit Tests

1. **TC-UNIT-01 (AC-5.3):** `detect` with ids `acme:rules`, `judge:x`, `sidecar:x`, and an
   `llmJudge` built with `id: "acme:judge"`; each throws.
   - Expected Result: `detector_error`, `judge_error`, `sidecar_error`, `judge_error`.
2. **TC-UNIT-02 (AC-5.3):** a custom detector that exceeds `deadlineMs` →
   `deadline_exceeded`.
3. **TC-UNIT-03 (AC-5.4):** `runGuard` with prefilter `sidecar:horizon` leaving one window
   unscored → `sidecar_error`; with `acme:pre` → `detector_error`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-5.3: TC-UNIT-01 and TC-UNIT-02 pass in both runtimes.
- [ ] AC-5.4: TC-UNIT-03 passes in both runtimes.
- [ ] AC-5.5: the two override vectors pass (`decide` test of Task 002-01 still passes).
- [ ] AC-5.6: TC-E2E-01 passes; parity pins match.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`.

**Why the class follows the instance.** A consumer can give an `llmJudge` any `id`. Judge codes
carry the judge failure semantics (rule C-11).
