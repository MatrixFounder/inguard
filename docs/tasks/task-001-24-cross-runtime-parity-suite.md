# Task 001-24: Cross-Runtime Golden Corpus Parity and Audit Suite

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-6: Run library regression suite in CI
- RTM: R-04, R-11, R-13, R-14

<!-- contract:goal -->

## Task Goal

Build the cross-runtime parity harness proving TypeScript and Python emit identical decisions,
code-point spans, audit records, cuts, verdicts, and RFC 8785 digests across every corpus vector.

<!-- contract:changes -->

## Changes Description

### New Files

- `scripts/run-parity.mjs` — invokes TS (`Node >= 22`) and Python (`Python >= 3.12`) corpus
  runners over all nine JSON golden files in `corpus/` plus `corpus/smoke_dataset.jsonl` and
  performs a deep JSON diff. Verifies zero raw seeded tokens (`>= 8` chars) and zero active nonces
  in serialized `AuditRecord` JSON. Runs dual-runtime `lintRulePack` and prints telemetry JSON
  (detector-free library latency and synthetic sidecar per-window latency per D-10).
- `ts/test/parity-runner.mjs` — TS runner dumping canonical JSON results for all nine corpus files.
  Both runners inject the same fixed counter clock (`Adapters.now`) and deterministic detector
  stubs, so `ts` and `latency_ms` compare as values.
- `python/tests/parity_runner.py` — Python runner dumping matching canonical JSON results for all
  nine corpus files.
- `ts/test/audit-leakage.test.mjs` — dedicated AC-1.6 leakage fuzz test asserting zero `>= 8`-char
  seeded tokens and zero raw nonces appear in serialized `AuditRecord` JSON across all stages.
- `python/tests/test_audit_leakage.py` — matching Python AC-1.6 leakage test.

### Changes in Existing Files

None.

### Component Integration

Verifies full TS/Python parity across all ten packages and feeds Gate 5 and latency reporting in
`.github/workflows/ci.yml` (Task `001-26`).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `node scripts/run-parity.mjs` across all nine `corpus/*.json` files and
   `corpus/smoke_dataset.jsonl`.
   - Input Data: All committed golden corpus files including `U+E0041`, emoji, `'ß'`, `'İ'`, `'ﬁ'`,
     `xe2379838`, and `xec0ef2c7`.
   - Expected Result: Exit `0`, zero JSON diffs between TS and Python outputs, dual-runtime
     `lintRulePack` passes on `assets/rules/`, and telemetry JSON prints non-negative timings.

### Unit Tests

1. **TC-UNIT-01:** Seed `Doc`, `secrets`, `output`, and `tool_policy` inputs with unique `>= 8`-char
   marker tokens and fixed raw nonces, then serialize every emitted `AuditRecord` (AC-1.6).
   - Tested Function/Method: `audit-leakage` test suites in TS and Python.
   - Input Data: Seeded canary tokens across all four `AuditRecord` stages.
   - Expected Result: Zero occurrences of any seeded token or raw nonce in serialized JSON.
2. **TC-UNIT-02:** Confirm every owner-ported module from [ARCHITECTURE.md](../ARCHITECTURE.md) §2.1
   Owner Asset Porting Map has passing adapted tests (R-14).
   - Tested Function/Method: Full `node --test` and `pytest` suites.
   - Input Data: All test files under `ts/test/` and `python/tests/`.
   - Expected Result: 100% pass across all 12 ported capabilities.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs`, `pytest python/tests/`, and
  `node scripts/run-parity.mjs`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.1, AC-1.6, AC-3.4 (`stage: 'secrets'`), and AC-4.4 (`stage: 'output'`) pass with zero
  TS/Python diff across all nine golden corpus files.
- [x] Dual-runtime `lintRulePack` passes on `assets/rules/ru-core.yaml` and `en-core.yaml`.
- [x] All 12 owner-ported capabilities in R-14 have adapted passing tests.
- [x] Latency telemetry prints valid JSON without imposing a hard v1 latency gate (D-10).

## Notes

`[TESTING]` task. Directly verifies the cross-runtime parity and text-free audit release gates
from [task-001](task-001-inguard-v1.md) §6.
