# Task 001-06: Span, Output, and Tool Policy Stubs

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-4: Inspect model output before delivery
- UC-5: Gate copilot tool calls
- RTM: R-03, R-09, R-10, R-14

<!-- contract:goal -->

## Task Goal

Create TypeScript and Python interfaces, stubs, and passing 1-to-1 E2E stub tests for `span`,
`output`, and `tool_policy`.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/span/index.ts` — types `VerifySpanOptions`, `VerifySpanResult`, and stub
  `verifySpan(finding, doc, opts)` importing `Doc`, `Window`, `Finding`, `Span`, and `DropReason`
  from `../_types`.
- `python/inguard/span/__init__.py` — matching dataclasses and stub `verify_span(finding, doc,
  opts)` importing shared types from `inguard._types`.
- `ts/src/output/index.ts` — types `ProtectedFragment`, `UrlPolicy`, `CheckOutputOptions`, and stub
  `checkOutput(out, opts)`, `decideOutput(findings, policy)`, and `sanitizeMarkdownText(text)`
  importing `Finding` and `ResolvedPolicy` from `../_types`.
- `python/inguard/output/__init__.py` — matching dataclasses and stub `check_output(out, opts)`,
  `decide_output(findings, policy)`, and `sanitize_markdown_text(text)`.
- `ts/src/tool_policy/index.ts` — types `ToolPolicy`, `SessionLabels`, `ToolCall`, `ToolVerdict`,
  `Approval`, `ApprovalResult`, and stub `toolPolicy = {check, verifyApproval}`.
- `python/inguard/tool_policy/__init__.py` — matching dataclasses and stub `check(call, policy,
  session_labels)` and `verify_approval(call, approval)`.
- `ts/test/stub-span.test.mjs` and `python/tests/test_stub_span.py` — E2E stub tests for `span`.
- `ts/test/stub-output.test.mjs` and `python/tests/test_stub_output.py` — E2E stub tests for
  `output`.
- `ts/test/stub-tool-policy.test.mjs` and `python/tests/test_stub_tool_policy.py` — E2E stub tests
  for `tool_policy`.

### Changes in Existing Files

None (root barrel re-exports are consolidated into Task `001-08`).

### Component Integration

`core` integrates `span.verifySpan`; `eval-kit` integrates `output` and `tool_policy`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Call stub `verifySpan`, `checkOutput`, `decideOutput`, `sanitizeMarkdownText`,
   `toolPolicy.check`, and `toolPolicy.verifyApproval` in TS and Python.
   - Input Data: Sample finding, doc, output string, and tool call.
   - Expected Result: Hardcoded stub results match declared types and fail-closed defaults.
   - Note: Stub stage asserts hardcoded stub responses.

### Unit Tests

1. **TC-UNIT-01:** Subpath exports `inguard/span`, `inguard/output`, and `inguard/tool_policy`
   resolve in both ESM and CJS.
   - Tested Function/Method: Package subpath resolution.
   - Input Data: ESM `import` and CJS `require` for all three subpaths.
   - Expected Result: All documented functions from [ARCHITECTURE.md](../ARCHITECTURE.md) §5.1 are
     exported.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `span`, `output`, and `tool_policy` stubs and interfaces exist in TS and Python.
- [x] Separate 1-to-1 stub test files exist for `span` (`001-15`), `output` (`001-16`), and
  `tool_policy` (`001-17`).
- [x] All E2E stub tests and regression tests pass in TS and Python.
- [x] Zero infrastructure, budget, or hardening files are touched.

## Notes

`[STUB CREATION]` task. Real logic replaces these stubs in Tasks `001-15`, `001-16`, and `001-17`.
