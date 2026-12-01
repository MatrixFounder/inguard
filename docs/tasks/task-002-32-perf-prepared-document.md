# Task 002-32: Prepared Document for `verifySpan` (WI-2, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-12 has no use case of its own)
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Normalize the document once per `runGuard` call and verify every judge finding against that
prepared document, so that results stay identical while `normalize` runs once per call.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/span/_prepared.ts` and `python/inguard/span/_prepared.py`

- `prepareDocument(doc, normalizeOpts)`: normalize every unit once and keep the `matchView`
  tokens and `toSrc` maps that `verifySpan` computes per call today.
- `verifySpanPrepared(finding, prepared, opts)`: the two-pass search of rule C-5 on the prepared
  data. Results equal `verifySpan(finding, doc, opts)` for every input.
- No entry in the package `exports` map, no new name in `__all__` (AD-9).

#### File: `ts/src/span/index.ts` and `python/inguard/span/__init__.py`

- `verifySpan` keeps its public signature and calls `prepareDocument` plus `verifySpanPrepared`
  for its one document.

#### File: `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`

- One `prepareDocument` call per `runGuard` call (Task 002-07 wiring); every attempt and every
  retry use it.

#### File: span and `runGuard` tests

- Files: `ts/test/span.test.mjs`, `python/tests/test_span.py`, `ts/test/run-guard.test.mjs`,
  `python/tests/test_run_guard.py`.
- Tests below.

#### File: `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py`

- TC-UNIT-02 of Task 002-07 changes from `3` and `12` to `1` and `4`.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the internal module.

#### Carried from the Task 002-07 code review

- N-4: nothing tests that `runGuard` / `run_guard` pass the policy's normalize options into span
  verification. Since Task 002-07, `prepareDocument(doc, normOpts)` is the only channel for them.
  Add a `corpus/run_guard.json` vector with `normalize.format_chars: false` and a ZWSP inside the
  unit, whose outcome differs from the default options; the mutant `prepareDocument(doc)` must
  fail it in both runtimes.

### Component Integration

`corpus/span.json` and `corpus/run_guard.json` outcomes and goldens stay identical.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `corpus/span.json` and `corpus/run_guard.json` in both runtimes and
   `run-parity`.
   - Expected Result: every outcome and golden unchanged; parity `diffs=0`.

### Unit Tests

1. **TC-UNIT-01 (AC-12.2):** one `runGuard` call with three unverifiable judge findings.
   - Setup: as TC-UNIT-02 of Task 002-07: non-critical findings and `span.max_retries: 0`, so no
     retry runs.
   - Counter: the unit-preparation counter of the span module (Task 002-07 scope). It does not
     count quote normalization, the per-unit `normalize` of `runGuard`, or `scanRules`.
   - Expected Result: one-unit document → `1`; four-unit document → `4`.
   - Fails when `runGuard` calls the public `verifySpan` per finding.
2. **TC-UNIT-02:** for every `corpus/span.json` vector, `verifySpanPrepared` on a prepared
   document equals `verifySpan` on the raw document.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-12.2: TC-UNIT-01 passes in both runtimes.
- [ ] AC-12.5 (WI-2 part): the hand-back records before and after timings of `runGuard` on a
  document with many unverifiable findings.
- [ ] Every corpus outcome is unchanged.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`, cuttable with R-12. Depends on Task 002-15 so that the
`runGuard` edits of R-05 and R-07 land first.
