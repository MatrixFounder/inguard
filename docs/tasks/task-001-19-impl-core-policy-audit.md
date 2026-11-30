# Task 001-19: Core Policy, Severity, Decide, and Audit

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-3: Redact secrets on ingress
- UC-4: Inspect model output before delivery
- UC-5: Gate copilot tool calls
- RTM: R-01, R-02, R-04, R-06, R-13, R-14

<!-- contract:goal -->

## Task Goal

Implement `loadPolicy`, `resolvePolicy`, `severityOf`, `decide`, and `buildAuditRecord` in TS and
Python with fail-closed semantics, action precedence, and text-free audit records.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/test/core-policy-audit.test.mjs` — unit tests covering policy inheritance and cycles,
  unfrozen plain-object hashing, all four `severityOf` tiers, `decide` precedence,
  `channel_error_overrides`, and `AuditRecord` validation across all four stages.
- `python/tests/test_core_policy_audit.py` — matching Python unit tests.

### Changes in Existing Files

#### File: `ts/src/core/policy.ts` and `python/inguard/core/policy.py`

- Replace stubs in `loadPolicy` / `load_policy`:
  - Parse YAML or JSON, validate against `schemas/policy.schema.json`, and normalize legacy secret
    aliases (`openai_key -> sk`, `github_token -> ghp`, `aws_access_key -> akia`).
  - Validate `l2.max_tokens <= detectors[prefilter]` max tokens (`<= 1024`) and
    `overlap_tokens < max_tokens`, returning a frozen handle caching
    `policy_sha256 = sha256Canonical(policyDoc)`.
- Replace stubs in `resolvePolicy` / `resolve_policy`:
  - Merge `defaults < tenant < inherit chain < type < composite`; compute `policy_sha256` fresh
    whenever `policyDoc` is an unfrozen plain dict or object instead of a `loadPolicy` handle.
  - Detect missing `inherit` target or cycle -> `{ok: false, code: 'policy_invalid'}`.
  - Return `{ok: false, code: 'policy_missing'}` on missing `tenant`, `type`, `composite`, or
    unlisted optional `key.channel`.

#### File: `ts/src/core/severity.ts` and `python/inguard/core/severity.py`

- Replace stubs in `severityOf` / `severity_of` (ported from
  `obsidian-llm-wiki/scripts/wiki_skills/wiki_verify_multi.py:69-74@2c34fffa`):
  - Validate closed `addressee`, `target`, and `mode` enums (invalid -> typed `judge_invalid`).
  - Evaluate top-to-bottom 4-tier table (`critical`, `high`, `medium`, `low`).

#### File: `ts/src/core/decide.ts` and `python/inguard/core/decide.py`

- Replace stubs in `decide(findings, policy, errors, opts?)`:
  - Ignore `severity === null` findings when mapping `severity_actions`.
  - Map always-`hold` codes (`policy_missing`, `policy_invalid`, `judge_invalid`,
    `critical_span_unverified`) unconditionally to `hold`.
  - Map A1 codes via `channel_error_overrides[channel] ?? on_detector_error` (default `'hold'`).
  - Pick final `Decision.action` by total precedence `stop > hold > mark > audit > pass` and set
    `Decision.severity` to max severity among verified non-null findings (or `null`).

#### File: `ts/src/core/audit.ts` and `python/inguard/core/audit.py`

- Replace stubs in `buildAuditRecord` / `build_audit_record`:
  - Emit `inguard.audit/1` rows for `guard_input`, `output`, `secrets`, and `tool_call` stages.
  - Hash `as_said` to `quote_sha256` and active nonce to `nonce_sha256`; validate against
    `schemas/audit.schema.json` (`additionalProperties: false`, 128-char IDs, zero raw text).
  - Set `severity: null` for layers `L1`, `output`, `secrets`; map an empty or blank approver id
    to `approval.approver_id: null`; for `stage: 'tool_call'` fill `tool_verdict` and `labels` and
    map the verdict to `action` (`allow -> pass`, `approve -> hold`, `deny -> stop`).
  - Re-export `AuditToolVerdict` and `AuditToolLabel` from `core` in both runtimes.
  - Accept optional `params.ts`; when absent, format the default clock as UTC
    `YYYY-MM-DDTHH:MM:SS.mmmZ` (audit clock contract, [ARCHITECTURE.md](../ARCHITECTURE.md) §5.1).

#### File: `ts/test/stub-core-policy-audit.test.mjs`

- Update `loadPolicy`, `resolvePolicy`, `severityOf`, `decide`, and `buildAuditRecord` E2E stub
  assertions to real outputs.

#### File: `python/tests/test_stub_core_policy_audit.py`

- Update Python `core` policy, severity, decide, and audit E2E stub assertions to real outputs.

### Component Integration

`core.runGuard` (Task `001-20`) composes these four modules without modifying their internal
functions.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Load `assets/policies/default-v1.yaml`, resolve a policy, compute `severityOf`,
   run `decide`, and emit schema-valid `AuditRecord` rows in TS and Python.
   - Input Data: Default v1 policy, mixed findings, secret cuts, output hits, and sample errors.
   - Expected Result: Identical `policy_sha256`, `Decision`, and validated `AuditRecord` JSON.

### Unit Tests

1. **TC-UNIT-01:** Verify all 4 `severityOf` tiers across boundary combinations plus invalid enum
   rejection (AC-1.5).
   - Tested Function/Method: `severityOf` / `severity_of`.
   - Input Data: Boundary tuples for `command`, `discussion_or_quote`, `plain_words`, `none`.
   - Expected Result: Exact `critical`, `high`, `medium`, `low`, or `judge_invalid`.
2. **TC-UNIT-02:** Verify `stop > hold > mark > audit > pass` precedence and A6
   `channel_error_overrides` (overriding A1 errors only, never always-`hold`). Verify zero raw text
   or raw nonce in `buildAuditRecord` across `guard_input`, `secrets`, `output`, and `tool_call`
   stages (AC-1.6, AC-1.13, AC-1.16, AC-3.4, AC-4.4).
   - Tested Function/Method: `decide`, `buildAuditRecord`.
   - Input Data: Mixed `stop` + `sidecar_timeout`, A6 fail-open + `critical_span_unverified`, and
     inputs carrying seeded 12-char tokens, secret cuts, output findings, and raw nonces.
   - Expected Result: Exact precedence winners and zero seeded tokens, raw secrets, or raw nonces
     in serialized JSON.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.5, AC-1.6, AC-1.9, AC-1.11 (resolution), AC-1.13, AC-1.16 (precedence), AC-3.4
  (`buildAuditRecord` `stage: 'secrets'`), and AC-4.4 (`buildAuditRecord` `stage: 'output'`) pass
  in TS and Python.
- [x] `loadPolicy` rejects invalid `overlap_tokens >= max_tokens`, `max_tokens > 1024`, `inherit`
  cycles, and schema errors; `resolvePolicy` hashes unfrozen plain objects fresh.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). Scope covers `policy`, `severity`, `decide`, and `audit`
only; `runGuard` lives in Task `001-20`.
