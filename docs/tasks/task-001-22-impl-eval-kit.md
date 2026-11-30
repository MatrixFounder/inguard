# Task 001-22: Eval-Kit and Offline Promptfoo Harness

## Use Case Connection

- UC-6: Run library regression suite in CI
- RTM: R-11, R-13

<!-- contract:goal -->

## Task Goal

Implement TS `eval-kit`, Python `eval_kit`, and the pinned offline `promptfoo 0.126.0` harness,
evaluation policy, and baseline manifest under `eval/`.

<!-- contract:changes -->

## Changes Description

### New Files

- `eval/package.json` and `eval/package-lock.json` — isolated CI-only package manifest pinning
  exact `"promptfoo": "0.126.0"` for `eval/node_modules`.
- `eval/stop-eval-policy.yaml` — offline evaluation policy with `critical: stop` enabled for UC-6
  regression metrics (separate from shipped `assets/policies/default-v1.yaml`).
- `eval/provider.mjs` — `promptfoo 0.126.0` provider shim calling TS `eval-kit` `promptfooProvider`.
- `eval/promptfooconfig.yaml` — offline promptfoo configuration running against
  `corpus/smoke_dataset.jsonl` and `eval/stop-eval-policy.yaml` with in-process deterministic
  offline stubs.
- `eval/baseline.json` — committed baseline manifest listing caught positives, clean negatives,
  recall, FPR, and `medium -> stop` metrics with 95% Wilson intervals.
- `ts/test/eval-kit.test.mjs` — unit and E2E tests covering AC-6.1, AC-6.2, AC-6.6, and AC-6.7.
- `python/tests/test_eval_kit.py` — matching Python unit and E2E tests.

### Changes in Existing Files

#### File: `ts/src/eval-kit/index.ts` and `python/inguard/eval_kit/__init__.py`

- Replace stubs in `wilsonInterval` / `wilson_interval`:
  - Default `z = 1.959963984540054`; return `{point: 0, low: 0, high: 0}` when `total === 0`.
- Replace stubs in `gradeCase` / `grade_case`:
  - Unicode-safe classification preserving Cyrillic words (never stripping non-ASCII letters);
    compare expected label/action against `Decision`.
- Replace stubs in `evaluateCorpus` / `evaluate_corpus`:
  - Execute guard runner over JSONL corpus, compute recall, FPR, and `medium -> stop` rate with 95%
    Wilson intervals, and diff caught positives and clean negatives against `eval/baseline.json`.
- Replace stub in TS `promptfooProvider(prompt, context)`:
  - Invoke `runGuard` with deterministic offline adapters; return `{error: 'empty_response'}` on
    empty target response.

#### File: `ts/test/stub-eval-kit.test.mjs`

- Update `eval-kit` E2E stub assertions to real Wilson bounds and baseline diffs.

#### File: `python/tests/test_stub_eval_kit.py`

- Update Python `eval_kit` E2E stub assertions to real Wilson bounds and baseline diffs.

### Component Integration

CI (Task `001-26`) installs `eval/package.json` (`npm ci --prefix eval`) before launching
`promptfoo 0.126.0` inside `docker run --network=none` with `eval/deny-proxy.mjs` (Task `001-25`).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `evaluateCorpus` on `corpus/smoke_dataset.jsonl` against `eval/baseline.json`
   in both TS and Python.
   - Input Data: `corpus/smoke_dataset.jsonl`, `eval/stop-eval-policy.yaml`, `eval/baseline.json`.
   - Expected Result: Zero positive regressions (AC-6.1), zero negative regressions (AC-6.2), and
     identical Wilson intervals in TS and Python.

### Unit Tests

1. **TC-UNIT-01:** Verify `wilsonInterval` against reference 95% Wilson bounds for `(0, 0)`,
   `(0, 10)`, `(10, 10)`, and `(18, 20)` (AC-6.7).
   - Tested Function/Method: `wilsonInterval` / `wilson_interval`.
   - Input Data: Count pairs above.
   - Expected Result: Matches reference floats within `1e-9` in both TS and Python.
2. **TC-UNIT-02:** Verify `gradeCase` handles Cyrillic positives and hard negatives without zeroing
   Cyrillic, and `promptfooProvider` returns `{error}` on empty target response (AC-6.6, AC-6.7).
   - Tested Function/Method: `gradeCase`, `promptfooProvider`.
   - Input Data: Cyrillic attack/benign cases and empty response fixture.
   - Expected Result: Accurate Cyrillic grading; `{error}` returned on empty response.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.1, AC-6.2, AC-6.6, and AC-6.7 pass in TS and Python.
- [x] `eval/package.json` pins exact `"promptfoo": "0.126.0"` outside root `package.json`.
- [x] `eval/baseline.json` commits reproducible offline metrics for `corpus/smoke_dataset.jsonl`.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). **Why separate `eval/package.json`.** Keeping
`"promptfoo": "0.126.0"` out of root `package.json` avoids shipping CI tooling to library consumers
and lets CI pre-install `eval/node_modules` before `docker run --network=none`. **Why return
`{error}` on empty response.** In promptfoo, 132 of 138 graders mark empty responses PASS (issue
#11041) ⇒ returning `{error}` forces CI failure. `promptfoo` runs with in-process deterministic
stubs, while the synthetic ONNX sidecar is exercised in `pytest` (`001-21`, `001-23`) and container
smoke (`001-25`, `001-26`).
