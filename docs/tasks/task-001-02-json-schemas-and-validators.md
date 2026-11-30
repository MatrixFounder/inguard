# Task 001-02: Seven JSON Schemas and Dual-Runtime Loaders

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-5: Gate copilot tool calls
- UC-6: Run library regression suite in CI
- UC-7: Score windows in the classifier sidecar
- RTM: R-01, R-02, R-04, R-10, R-12, R-13

<!-- contract:goal -->

## Task Goal

Author all seven Draft 2020-12 JSON Schemas in `schemas/` and compiled schema loaders in TS and
Python so every contract validates identically.

<!-- contract:changes -->

## Changes Description

### New Files

- `schemas/policy.schema.json` — `inguard.policy/1` requiring `version`, closed actions, and 19
  canonical `SecretKind`s plus legacy aliases (`openai_key`, `github_token`, `aws_access_key`).
  Defines `defaults` (`l0`, `normalize`, `secrets`, `l1?`, `l2?`, `severity_actions`,
  `on_detector_error`, `span`, `output`, `audit`), `detectors`, `tenants`, and optional `copilot`.
- `schemas/finding.schema.json` — `inguard.finding/1`: closed `layer`, `addressee`, `target`,
  `mode`, `severity` (`null` allowed), regex `source`, `window_idx`, `score` in `[0, 1]`, `span`.
- `schemas/decision.schema.json` — `inguard.decision/1`: closed `action`, `dropped[].reason`, and
  16-member closed `ErrorCode` enum from [ARCHITECTURE.md](../ARCHITECTURE.md) §4.1.
- `schemas/audit.schema.json` — `inguard.audit/1`: `additionalProperties: false`, `record_kind`,
  `stage`, `span`, `correlation_id`, `model_sha256`, `quote_sha256`, `nonce_sha256`, `window`,
  `span_check`, `attempt`, `approval`, 128-char single-line regex on metadata IDs, zero raw text.
- `schemas/tool-policy.schema.json` — `inguard.tool_policy/1`: `on_policy_missing: "deny"`,
  `rule_of_two`, recursive `deny_fields`, declarative `deny_if` (`args_schema_not`, strict
  dot-path `{path, op, value, when_missing?}`), `args_schema`.
- `schemas/judge-response.schema.json` — `inguard.judge_response/1`: root `{findings: [{addressee,
  target, mode, as_said?}]}` with `additionalProperties: false` and `as_said: string | null`.
- `schemas/sidecar-score.schema.json` — `inguard.sidecar_score/1`: `$defs/score_request`,
  `$defs/score_response`, `$defs/tokenize_request`, `$defs/tokenize_response`.
- `ts/src/_schemas.ts` — compiles all seven schemas once using `ajv/dist/2020` with CJS/ESM default
  export unwrap; exposes `validateSchema(name, payload)`.
- `python/inguard/_schemas.py` — compiles all seven schemas once using `jsonschema` Draft 2020-12
  via `_resources`; exposes `validate_schema(name, payload)`.
- `ts/test/schemas.test.mjs` — valid and invalid fixture tests across all seven schemas.
- `python/tests/test_schemas.py` — matching valid and invalid fixture tests across all seven
  schemas.

### Changes in Existing Files

None.

### Component Integration

`core`, `rules`, `detectors`, `tool_policy`, and `sidecar` import `_schemas` to enforce wire-format
parity without duplicating schema compilation.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Validate positive and negative sample payloads against every schema in both TS
   and Python.
   - Input Data: One valid and two invalid fixtures per schema (including unknown `ErrorCode`, raw
     free-text field in `AuditRecord`, `as_said: null` in `judge-response`, and `129`-char IDs).
   - Expected Result: TS and Python produce identical pass/fail verdicts for every fixture.

### Unit Tests

1. **TC-UNIT-01:** `audit.schema.json` rejects unknown properties and multi-line or `> 128`-char
   metadata IDs.
   - Tested Function/Method: `validateSchema('audit', payload)` and
     `validate_schema('audit', payload)`.
   - Input Data: Audit records with extra key `raw_text`, `tenant: "a\nb"`, and `129`-char `tool`.
   - Expected Result: All three fail validation.
2. **TC-UNIT-02:** `judge-response.schema.json` accepts omitted, `null`, and empty `as_said` while
   rejecting unknown `addressee`/`target`/`mode` and extra keys.
   - Tested Function/Method: `validateSchema('judge-response', payload)`.
   - Input Data: Findings with omitted `as_said`, `as_said: null`, `as_said: ""`, and unknown enum.
   - Expected Result: First three pass; unknown enum and extra `severity` fail.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] All seven schema files exist in `schemas/` and validate as Draft 2020-12 meta-schemas.
- [x] Closed `ErrorCode`, `SecretKind`, `addressee`, `target`, `mode`, and `record_kind` enums match
  [ARCHITECTURE.md](../ARCHITECTURE.md) §4.1–§4.2 verbatim.
- [x] `ts/src/_schemas.ts` works under both ESM and CJS builds (`ajv/dist/2020` unwrap tested).
- [x] All TS and Python schema tests pass.

## Notes

`schemas/policy.schema.json` allows legacy secret aliases (`openai_key`, `github_token`,
`aws_access_key`) for load-time normalization in `loadPolicy` (Task `001-19`).
