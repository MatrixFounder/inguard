# Task 001-17: Tool Policy Engine and Approval Verifier

## Use Case Connection

- UC-5: Gate copilot tool calls
- RTM: R-10, R-13

<!-- contract:goal -->

## Task Goal

Implement deny-by-default `toolPolicy.check` and `toolPolicy.verifyApproval` in TS and Python with
universal `deny_if`, recursive `deny_fields`, strict JSON Schema checks, and Rule of Two.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/tool_policy.json` — golden vectors for missing or invalid policy, unlisted tools,
  `NaN`/`Infinity` `invalid_args`, and multi-rule precedence (`deny > approve > allow` + first-rule
  tie-break). Also covers Q10(г)-adapted policy (`admin.llm_configs.**`, `when_missing: 'ignore'`,
  nested `deny_fields`), `args_schema_not`, strict bool/int `args_schema`, Rule of Two `A`/`B`/`C`,
  and `verifyApproval` reasons.
- `ts/test/tool-policy.test.mjs` — unit and corpus tests covering AC-5.1 through AC-5.6.
- `python/tests/test_tool_policy.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/tool_policy/index.ts`

- Replace stubs in `check(call, policy, sessionLabels)` and `verifyApproval(call, approval)`
  (fail-closed deviation from upstream `Progent/secagent/tool.py:575-577@5be7b63`):
  - Missing/empty policy -> `{verdict: 'deny', ruleId: 'policy_missing', argsSha256}`. Invalid
    policy schema or unsafe `matches` regex (`_redos.checkRegexSafety`) -> `ruleId:
    'policy_invalid'`.
  - Compute canonical `argsSha256 = sha256Canonical({tool, args})`; non-JCS `NaN`/`Infinity` args
    return `{verdict: 'deny', ruleId: 'invalid_args', argsSha256: null}`.
  - Match escaped anchored globs (`*` = `[^.]+`, `**` = `.+`) across all rules; no match ->
    `ruleId: 'unlisted_tool'`.
  - Evaluate recursive `deny_fields`, declarative `deny_if`, and strict `args_schema` (Draft
    2020-12 via `ajv` without type coercion). `deny_if` supports `args_schema_not` and strict
    own-property dot-paths (`Object.hasOwn`, banning `__proto__`/`constructor`/`prototype`) with
    `missing_item` (`Array.isArray`, `when_missing`), type-exact `equals`, and `matches`.
  - Resolve all matching rules under `deny > approve > allow`, tie-broken by first rule in policy
    order; apply Rule of Two (`'A'` in `sessionLabels.labels` downgrades `allow` on label `'C'` or
    omitted-label non-`deny` rules to `rule_of_two.downgrade_action`).
  - Implement `verifyApproval` checking non-empty `approverId` (`empty_approver_id`),
    `approverId !== agentActorId` with non-empty `agentActorId` (`self_approval_forbidden`), and
    canonical `argsSha256` match (`args_sha256_mismatch`).

#### File: `python/inguard/tool_policy/__init__.py`

- Replace stubs in `check` and `verify_approval` matching TypeScript semantics, including explicit
  strict bool/int checks (`isinstance(v, bool)` never treated as `int` in `equals` or
  `args_schema`).

#### File: `ts/test/stub-tool-policy.test.mjs`

- Update `tool_policy` E2E stub assertions to real verdicts and canonical `args_sha256`.

#### File: `python/tests/test_stub_tool_policy.py`

- Update Python `tool_policy` E2E stub assertions to real verdicts and canonical `args_sha256`.

### Component Integration

Consumers call `toolPolicy.check`, `toolPolicy.verifyApproval`, and `core.buildAuditRecord`
(`stage: 'tool_call'`) inside copilot execution harnesses.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `check` and `verifyApproval` across all vectors in `corpus/tool_policy.json`
   in TS and Python.
   - Input Data: All vectors in `corpus/tool_policy.json`.
   - Expected Result: Identical `verdict`, `ruleId`, `argsSha256`, and approval `reason`.

### Unit Tests

1. **TC-UNIT-01:** Verify Q10(г)-adapted policy denies `admin.llm_configs.patch`,
   `admin.llm_configs.keys.rotate`, `admin.tokens.mint`, `admin.system_settings.patch`, nested
   `generation_prompt_override`/`review_prompt`, and non-array or missing `'guard_input'` `steps`,
   while allowing benign patches omitting `steps` (AC-5.4).
   - Tested Function/Method: `toolPolicy.check` / `check`.
   - Input Data: Concrete tool calls against the Q10(г)-adapted policy.
   - Expected Result: Exact `deny` or `approve`/`allow` verdicts per AC-5.4.
2. **TC-UNIT-02:** Verify prototype-pollution paths (`$.__proto__.polluted`), Python `True == 1`
   rejection in `equals` and `args_schema`, `additionalProperties: false`, and all three
   `verifyApproval` denial reasons (AC-5.3, AC-5.6).
   - Tested Function/Method: `check`, `verifyApproval`.
   - Input Data: Malicious paths, bool-vs-int args, extra keys, and mismatched approvals.
   - Expected Result: Fail-closed `deny` with exact `rule_id` and `reason` in both runtimes.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-5.1 through AC-5.6 pass identically in TS and Python.
- [x] `args_sha256` matches RFC 8785 digest of `{tool, args}` (`null` on `invalid_args`).
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). `tool_policy` keeps label `'B'` in policy/session metadata
for audit records and future v2 rules.
