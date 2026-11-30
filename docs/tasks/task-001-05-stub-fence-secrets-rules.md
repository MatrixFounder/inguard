# Task 001-05: Fence, Secrets, and Rules Stubs

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-2: Fence external text inside a prompt
- UC-3: Redact secrets on ingress
- UC-6: Run library regression suite in CI
- RTM: R-07, R-08, R-11, R-14

<!-- contract:goal -->

## Task Goal

Create TypeScript and Python interfaces, stubs, and passing 1-to-1 E2E stub tests for `fence`,
`secrets`, and `rules`.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/fence/index.ts` — interfaces `FenceOptions`, `FenceResult`, typed `FenceError`, and stub
  `fence(text, opts)` and `verifyAssetPins(assetsDir?)`.
- `python/inguard/fence/__init__.py` — dataclasses `FenceOptions`, `FenceResult`, `FenceError`, and
  stub `fence(text, opts)` and `verify_asset_pins(assets_dir=None)`.
- `ts/src/secrets/index.ts` — 19-member `SecretKind` type, `SecretOptions`, `SecretCut`,
  `RedactResult`, and stub `redactSecrets(text, opts?)` and `encodeVariants(knownSecret)`.
- `python/inguard/secrets/__init__.py` — matching `SecretKind` literal type, dataclasses, and stub
  `redact_secrets(text, opts=None)` and `encode_variants(known_secret)`.
- `ts/src/rules/index.ts` — `RulePack`, `LintResult`, and stub `loadRulePack(source)`,
  `scanRules(doc, pack)`, and `lintRulePack(pack, opts?)` importing `Doc` and `Finding` from
  `../_types`.
- `python/inguard/rules/__init__.py` — matching dataclasses and stub `load_rule_pack(source)`,
  `scan_rules(doc, pack)`, and `lint_rule_pack(pack, opts=None)` importing `Doc` and `Finding` from
  `inguard._types`.
- `ts/test/stub-fence.test.mjs` and `python/tests/test_stub_fence.py` — E2E stub tests for `fence`.
- `ts/test/stub-secrets.test.mjs` and `python/tests/test_stub_secrets.py` — E2E stub tests for
  `secrets`.
- `ts/test/stub-rules.test.mjs` and `python/tests/test_stub_rules.py` — E2E stub tests for `rules`.

### Changes in Existing Files

None (root barrel re-exports are consolidated into Task `001-08`).

### Component Integration

`detectors` depends on `fence`; `output` depends on `secrets`; `core` depends on `rules`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Call stub `fence`, `verifyAssetPins`, `redactSecrets`, `encodeVariants`,
   `loadRulePack`, `scanRules`, and `lintRulePack` in TS and Python.
   - Input Data: Sample text, default options, and bundled `assets/rules/ru-core.yaml`.
   - Expected Result: All functions return hardcoded stub objects matching declared interfaces.
   - Note: Stub stage asserts hardcoded stub responses.

### Unit Tests

1. **TC-UNIT-01:** Subpath exports `inguard/fence`, `inguard/secrets`, and `inguard/rules` resolve
   in both ESM and CJS.
   - Tested Function/Method: Package subpath resolution.
   - Input Data: ESM `import` and CJS `require` for all three subpaths.
   - Expected Result: Every documented function from [ARCHITECTURE.md](../ARCHITECTURE.md) §5.1 is
     exported.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `fence`, `secrets`, and `rules` stubs and interfaces exist in TS and Python.
- [x] Separate 1-to-1 stub test files exist for `fence` (`001-12`), `secrets` (`001-13`), and
  `rules` (`001-14`).
- [x] All E2E stub tests and regression tests pass in TS and Python.
- [x] Zero infrastructure, budget, or hardening files are touched.

## Notes

`[STUB CREATION]` task. Real logic replaces these stubs in Tasks `001-12`, `001-13`, and `001-14`.
