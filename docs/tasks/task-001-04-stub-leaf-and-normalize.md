# Task 001-04: Shared Types, Leaf Helpers, and Normalize Stubs

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-4: Inspect model output before delivery
- UC-6: Run library regression suite in CI
- RTM: R-13, R-14

<!-- contract:goal -->

## Task Goal

Create shared leaf domain types (`_types`) plus TypeScript and Python stubs and passing stub E2E
tests for `_canonical`, `_redos`, and `normalize`.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/_types.ts` — shared leaf domain types: `Doc`, `Unit`, `Window`, `Span`, `DropReason`,
  `Finding`, `DroppedFinding`, `Severity`, `Action`, `Channel`, `ErrorCode`, `AuditContext`,
  `PolicyDoc`, `ResolvedPolicy`, `PolicyResolution`, `Decision`, and `AuditRecord`.
- `python/inguard/_types.py` — matching Python dataclasses and `Literal` unions for all shared
  domain entities.
- `ts/src/_canonical.ts` — stub `canonicalJson(value)`, `sha256Canonical(value)`, and
  `sha256Utf8(text)` with full TypeScript types and docstrings.
- `python/inguard/_canonical.py` — stub `canonical_json(value)`, `sha256_canonical(value)`, and
  `sha256_utf8(text)` with type annotations and docstrings.
- `ts/src/_redos.ts` — stub `checkRegexSafety(pattern, opts?)` returning typed `{ok, reason?}`
  plus exported constants `MAX_REGEX_LENGTH = 512` and `REDOS_PROBE_MS = 50`.
- `python/inguard/_redos.py` — stub `check_regex_safety(pattern, opts=None)` returning typed
  `RegexSafetyResult` plus matching constants.
- `ts/src/normalize/index.ts` — stub `normalize(text, opts?)` (`{text, toSrc, removed}`),
  `mapNormSpanToRaw(toSrc, a, b)`, and `matchView(normalized)` with `NormalizeOptions` and
  `NormalizedText`.
- `python/inguard/normalize/__init__.py` — stub `normalize(text, opts=None)`,
  `map_norm_span_to_raw(to_src, a, b)`, and `match_view(normalized)` with dataclasses.
- `ts/test/stub-canonical-redos.test.mjs` — E2E stub tests for `_canonical` and `_redos`.
- `python/tests/test_stub_canonical_redos.py` — matching Python E2E stub tests.
- `ts/test/stub-normalize.test.mjs` — E2E stub tests for `normalize`, `mapNormSpanToRaw`, and
  `matchView`.
- `python/tests/test_stub_normalize.py` — matching Python E2E stub tests.

### Changes in Existing Files

None (root barrel re-exports are consolidated into Task `001-08`).

### Component Integration

All Stage 1 packages (`rules`, `span`, `output`, `tool_policy`, `detectors`, `core`) import shared
domain types from `_types` with zero circular imports.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Invoke stub `sha256Canonical`, `checkRegexSafety`, `normalize`,
   `mapNormSpanToRaw`, and `matchView` via ESM, CJS, and Python imports.
   - Input Data: Sample Cyrillic string and JSON object.
   - Expected Result: Hardcoded stub return shapes match declared TypeScript and Python interfaces.
   - Note: Stub stage asserts hardcoded stub responses.

### Unit Tests

1. **TC-UNIT-01:** Verify `inguard/normalize` subpath resolves in both ESM and CJS builds.
   - Tested Function/Method: `ts/src/normalize/index.ts` exports.
   - Input Data: Dynamic ESM `import('inguard/normalize')` and CJS `require('inguard/normalize')`.
   - Expected Result: Both expose `normalize`, `mapNormSpanToRaw`, and `matchView`.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `_types`, `_canonical`, `_redos`, and `normalize` stubs and typed interfaces exist in TS and
  Python.
- [x] Separate 1-to-1 stub test files exist for `canonical-redos` (Task `001-10`) and `normalize`
  (Task `001-11`).
- [x] All E2E stub tests and regression tests pass in TS and Python.
- [x] Zero infrastructure, budget, or hardening files are touched.

## Notes

`[STUB CREATION]` task. Real logic replaces these stubs in Tasks `001-10` and `001-11`.
