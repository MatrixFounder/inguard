# Task 001-20: Core RunGuard Orchestration and A5 Retry Loop

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- RTM: R-01, R-02, R-03, R-04, R-05, R-06, R-13, R-14

<!-- contract:goal -->

## Task Goal

Implement `core.runGuard` in TS and Python wiring all UC-1 stages, bounded `critical` invalid-span
retries (A5), and complete text-free audit emission.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/run_guard.json` — golden UC-1 scenarios covering clean pass, empty units (A8), A3
  `policy_missing`/`policy_invalid` (including unlisted `doc.channel`, `2` audit rows),
  `adapter_missing`, and `flagged_windows` vs `all_windows` (`xe2379838`). Also covers A5 retry
  union/deduplication, A5 `'hold'` surviving A6 fail-open, A5 `'drop'` clean errors,
  `deadlineMs <= 0 -> judge_timeout`, and action precedence.
- `ts/test/run-guard.test.mjs` — unit and corpus tests covering AC-1.1 through AC-1.16.
- `python/tests/test_run_guard.py` — matching Python async unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`

- Replace stubs in `runGuard(doc, policyInput, adapters)` / `run_guard(...)` (porting drop/retry
  semantics from
  `whip-insight/skills/default/call-analysis/lib/protocol-check.js:149-217@416f7b39`):
  - Resolve `policyInput` (`PolicyResolution` or `{policyDoc, key}`) and verify `doc.channel` is in
    `policy.channels`; on any policy or channel failure return `hold`
    (`policy_missing`/`policy_invalid`) with `2` `AuditRecord` rows (`1` `decision` + `1` `error`).
  - Handle A8 (`doc.units.length === 0`): return `action: 'pass'`, `severity: null`, zero detector
    calls, and `1` summary `AuditRecord`.
  - Fail closed with `adapter_missing` when policy enables a prefilter, judge, or tokenizer omitted
    from `adapters`; validate `policy.l2.max_tokens <= adapters.prefilter.maxTokens`
    (`policy_invalid`); auto-load bundled `ru-core`/`en-core` when omitted from
    `adapters.rulePacks` (unknown pack name -> `policy_invalid`).
  - Run `normalize`, `scanRules`, and `windows` (catching typed `TokenizerError` into
    `Decision.errors`), mark L1-overlapping windows, run `httpDetector`, and select windows per
    `judge_coverage` (`all_windows` | `flagged_windows`). Then run `llmJudge`, `severityOf`, and
    `verifySpan` (judge L2 findings only; keep L1 and prefilter findings with `severity: null` in
    `Decision.findings`).
  - Run A5 per-window retries (`llmJudge.run([win], ...)`) up to `span.max_retries` when any
    `critical` finding fails `verifySpan` (`0` retries for non-`critical`). Accumulate verified
    findings deduplicated by `(window_idx, span, addressee, target, mode)`, preserve attempt-1
    non-`critical` drops, and log intermediate failed attempts (`attempt`). Fail closed to `hold`
    on `deadlineMs <= 0` (`judge_timeout`) or retry errors regardless of `'drop'`, and apply
    `on_invalid_critical_span: 'hold' | 'drop'` after retry exhaustion.
  - Call `decide(findings, policy, errors, {channel: doc.channel, dropped})` and assemble all
    text-free `AuditRecord[]` rows (`1` `decision` + `findings` + `dropped` + `errors` + retry
    attempt rows).
  - Read `adapters.now` (epoch ms; default system clock) at start and end: every row's `ts` comes
    from it, the `decision` row carries `latency_ms = end - start`, and window rows carry
    `WindowMeta.latencyMs` or `null` (audit clock contract, [ARCHITECTURE.md](../ARCHITECTURE.md)
    §5.1).

#### File: `ts/test/stub-core-runguard.test.mjs`

- Update `runGuard` E2E stub assertions to real `Decision` and `AuditRecord[]` outputs.

#### File: `python/tests/test_stub_core_runguard.py`

- Update Python `run_guard` E2E stub assertions to real `Decision` and `AuditRecord[]` outputs.

#### Notes from Task 001-19 (binding)

- `buildAuditRecord` throws `AuditError` (`audit_invalid`); `runGuard` catches it and fails
  closed to `hold`.
- For `decision`, `finding`, `dropped`, and `error` rows `runGuard` fills `channel`, `tenant`,
  `conversation_type`, `composite_of`, `policy` from `ResolvedPolicy`, passes `auditContext`,
  `ts` and `latency_ms` (audit clock contract), and passes raw `as_said`/`nonce` for hashing.
- Call `decide` once; append `critical_span_unverified` only under `on_invalid_critical_span:
  'hold'`. On A3 build `decision` + `error` rows with `error: {source: 'core:policy', code}`.
- Pass `key.channel = doc.channel` to `resolvePolicy`; it never throws.
- TS findings must carry all 10 keys (`window_idx`, `score`, `span`, `as_said` as `null` when
  absent) so that TS and Python `Decision` JSON match.
- `windows` throws typed `TokenizerError` (match by `.name`/`.code`); `httpDetector.run` and
  `detect` never throw and return closed codes in `errors`.

### Component Integration

`runGuard` is the primary UC-1 entrypoint invoked by consumers and by `eval-kit` (`Task 001-22`).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `runGuard` across all vectors in `corpus/run_guard.json` in TS and Python
   using deterministic `offlineTokenizer`, stub prefilter, and recorded `JudgeTransport`.
   - Input Data: All vectors in `corpus/run_guard.json`.
   - Expected Result: Identical `Decision`, `AuditRecord[]` cardinality/fields, and `quote_sha256`
     in TS and Python.

### Unit Tests

1. **TC-UNIT-01:** Verify A5 retry behavior across all four branches: retry-success union/dedup,
   `'hold'` surviving A6 fail-open, `'drop'` excluding `Decision.errors`, and `deadlineMs <= 0` /
   retry error forcing `hold` (AC-1.4).
   - Tested Function/Method: `runGuard` / `run_guard`.
   - Input Data: Multi-attempt stub `JudgeTransport` fixtures and expired `deadlineMs`.
   - Expected Result: Exact attempt counts, deduplicated findings, errors, and actions.
2. **TC-UNIT-02:** Verify `judge_coverage: all_windows` escalates `xe2379838` at score `0.0211`,
   `flagged_windows` skips clean windows, `TokenizerError` and `adapter_missing` fail closed,
   unlisted `doc.channel` returns `policy_missing` with `2` audit rows, and A8 emits `1` row
   (AC-1.8, AC-1.11, AC-1.14, AC-1.16).
   - Tested Function/Method: `runGuard` / `run_guard`.
   - Input Data: `xe2379838` doc, clean doc, throwing tokenizer stub, missing adapter, unlisted
     channel, and `units: []`.
   - Expected Result: Exact escalation counts, error codes, and audit row counts.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.3, AC-1.4, AC-1.7, AC-1.8, AC-1.11, AC-1.12, AC-1.14, and AC-1.16 pass in TS and Python.
- [x] Zero raw input text and zero raw nonces appear anywhere in serialized `AuditRecord[]`.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). Uses recorded deterministic `JudgeTransport` fixtures —
zero live LLM calls in tests.
