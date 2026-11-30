# Task 001-08: Core, Eval-Kit, and Root Barrel Stubs

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-3: Redact secrets on ingress
- UC-4: Inspect model output before delivery
- UC-5: Gate copilot tool calls
- UC-6: Run library regression suite in CI
- RTM: R-01, R-02, R-03, R-04, R-05, R-06, R-11, R-13

<!-- contract:goal -->

## Task Goal

Create TypeScript and Python interfaces, stubs, 1-to-1 E2E stub tests for `core` and `eval-kit`,
and wire all root package re-exports.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/core/types.ts` — defines `Adapters` (using `Detector` and `Tokenizer` from
  `../detectors/types`, `RulePack` from `../rules`, and `AuditContext` from `../_types`) and
  re-exports shared domain types from `../_types`.
- `ts/src/core/policy.ts` — stub `loadPolicy(raw)` and `resolvePolicy(policyDoc, key)`.
- `ts/src/core/severity.ts` — stub `severityOf(finding)`.
- `ts/src/core/decide.ts` — stub `decide(findings, policy, errors, opts?)`.
- `ts/src/core/audit.ts` — stub `buildAuditRecord(params)`.
- `ts/src/core/runGuard.ts` — stub `runGuard(doc, policyInput, adapters)`.
- `ts/src/core/index.ts` — re-exports all six `core` functions and types.
- `python/inguard/core/types.py` — defines `Adapters` and re-exports shared domain types from
  `inguard._types`.
- `python/inguard/core/policy.py` — stub `load_policy` and `resolve_policy`.
- `python/inguard/core/severity.py` — stub `severity_of`.
- `python/inguard/core/decide.py` — stub `decide`.
- `python/inguard/core/audit.py` — stub `build_audit_record`.
- `python/inguard/core/run_guard.py` — stub `run_guard`.
- `python/inguard/core/__init__.py` — re-exports all six `core` functions and types.
- `ts/src/eval-kit/index.ts` — stub `wilsonInterval`, `gradeCase`, `evaluateCorpus`, and
  `promptfooProvider`.
- `python/inguard/eval_kit/__init__.py` — stub `wilson_interval`, `grade_case`, and
  `evaluate_corpus`.
- `ts/test/stub-core-policy-audit.test.mjs` and `python/tests/test_stub_core_policy_audit.py` —
  E2E stub tests for `loadPolicy`, `resolvePolicy`, `severityOf`, `decide`, and `buildAuditRecord`.
- `ts/test/stub-core-runguard.test.mjs` and `python/tests/test_stub_core_runguard.py` — E2E stub
  tests for `runGuard`.
- `ts/test/stub-eval-kit.test.mjs` and `python/tests/test_stub_eval_kit.py` — E2E stub tests for
  `eval-kit` / `eval_kit`.

### Changes in Existing Files

#### File: `ts/src/index.ts`

- Re-export all ten public packages (`core`, `normalize`, `rules`, `secrets`, `fence`, `detectors`,
  `span`, `output`, `tool_policy`, `eval-kit`).

#### File: `python/inguard/__init__.py`

- Expose all ten public Python submodules (`core`, `normalize`, `rules`, `secrets`, `fence`,
  `detectors`, `span`, `output`, `tool_policy`, `eval_kit`).

### Component Integration

Partitioning `core` into `policy`, `severity`, `decide`, `audit`, and `runGuard` plus 1-to-1 stub
test files gives Tasks `001-19`, `001-20`, and `001-22` disjoint file ownership.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run stub `loadPolicy`, `resolvePolicy`, `severityOf`, `decide`,
   `buildAuditRecord`, `runGuard`, and `evaluateCorpus` in TS and Python.
   - Input Data: Default v1 policy YAML, two-unit `Doc`, stub adapters, and one golden case.
   - Expected Result: Hardcoded stub `Decision`, `AuditRecord[]`, and evaluation report match types.
   - Note: Stub stage asserts hardcoded stub responses.

### Unit Tests

1. **TC-UNIT-01:** Root `inguard` and all ten subpath exports resolve in ESM, CJS, and Python.
   - Tested Function/Method: Export surface check.
   - Input Data: Root and subpath imports across all ten packages.
   - Expected Result: All symbols from [ARCHITECTURE.md](../ARCHITECTURE.md) §5.1 are present.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] All `core` and `eval-kit`/`eval_kit` stub files and root re-exports exist in TS and Python.
- [x] `core` files are partitioned into separate modules (`policy`, `severity`, `decide`, `audit`,
  `runGuard`) with 1-to-1 stub test files (`001-19`, `001-20`, `001-22`).
- [x] All E2E stub tests and regression tests pass in TS and Python.
- [x] Zero infrastructure, budget, or hardening files are touched.

## Notes

`[STUB CREATION]` task. Consolidating root barrel updates here avoids parallel edits across Tasks
`001-04`..`001-07`. Real logic lands in Tasks `001-19`, `001-20`, and `001-22`.
