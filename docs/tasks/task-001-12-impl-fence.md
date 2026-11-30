# Task 001-12: Fence Nonce Framing and Asset Pin Verification

## Use Case Connection

- UC-2: Fence external text inside a prompt
- RTM: R-07, R-14

<!-- contract:goal -->

## Task Goal

Implement cryptographic nonce framing, single-line header-forgery blocking, and `sha256` asset pin
verification in `fence` across TypeScript and Python.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/fence.json` — golden test cases covering RU/EN `standard` and `judge` modes, forged
  closing delimiters, all refused line-break characters (`CR`, `LF`, `VT`, `FF`, `U+001C..U+001E`, `U+2028`, `U+2029`,
  `U+0085`),
  invalid labels, malformed nonces, and nonce collisions.
- `ts/test/fence.test.mjs` — unit and corpus tests covering AC-2.1 through AC-2.5.
- `python/tests/test_fence.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/fence/index.ts`

- Replace stubs in `fence(text, opts)` and `verifyAssetPins(assetsDir?)`:
  - Validate `label` against closed set `{'transcript', 'title', 'context', 'tool_result'}`; throw
    `FenceError('invalid_fence_label')` otherwise.
  - When `mode` is `'standard'` (default) and `label` is `'title'` or `'context'`, reject `CR`,
    `LF`, `VT`, `FF`, `U+001C..U+001E`, `U+2028`, `U+2029`, or `U+0085` with `FenceError('line_break_in_single_line_field')`.
  - Generate 16-byte (128-bit, 32-hex) CSPRNG nonce via `crypto.randomBytes(16)` with injectable
    RNG hook for tests; retry up to 16 times if `text.includes(nonce)`, else throw
    `FenceError('nonce_collision')`.
  - Validate caller-supplied `nonce` against `/^[0-9a-fA-F]{32,}$/` (`invalid_nonce` if malformed;
    immediate `nonce_collision` without retry if present in `text`).
  - Load pinned RU/EN templates via `_pkgRoot`, bind the same nonce into `system` and `user`
    (`text` aliases `user`), and return `{system, user, text, nonce, templateId, templateSha256}`.
  - Implement `verifyAssetPins(assetsDir?)` (defaulting to bundled `assets/`) checking every file
    in `templates/templates.sha256` and `rubrics/rubrics.sha256` (ported pattern from
    `whip-insight/skills/default/call-analysis/test/protocol-assets.test.js:239-341@416f7b39`);
    throw `FenceError('asset_pin_mismatch')` on mismatch or missing file.

#### File: `python/inguard/fence/__init__.py`

- Replace stubs in `fence(text, opts)` and `verify_asset_pins(assets_dir=None)` using
  `secrets.token_hex(16)` and `_resources`, matching TypeScript output and error codes identically.

#### File: `ts/test/stub-fence.test.mjs`

- Update `fence` E2E stub assertions to real nonce framing and asset-pin verification.

#### File: `python/tests/test_stub_fence.py`

- Update Python `fence` E2E stub assertions to real nonce framing and asset-pin verification.

### Component Integration

`detectors.llmJudge` (Task `001-18a`) calls `fence(window.text, {lang, label: 'transcript', mode:
'judge'})` per attempt; CI (Task `001-26`) invokes `verifyAssetPins`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `fence` across all vectors in `corpus/fence.json` and `verifyAssetPins` on
   bundled assets in TS and Python.
   - Input Data: `corpus/fence.json` plus bundled `assets/templates/` and `assets/rubrics/`.
   - Expected Result: Identical `system`/`user` structure with fixed test nonce, matching error
     codes, and passing pin check.

### Unit Tests

1. **TC-UNIT-01:** Generate 10,000 nonces and assert 32-hex format and zero duplicates (AC-2.1).
   - Tested Function/Method: `fence` in TS and Python.
   - Input Data: 10,000 sequential calls on sample text.
   - Expected Result: 10,000 distinct 32-hex nonces.
2. **TC-UNIT-02:** Test RNG collision stub (16 retries -> `nonce_collision`), caller `invalid_nonce`
   and immediate `nonce_collision`, all five line-break characters on `title`/`context`, and
   tampered template pin copy -> `asset_pin_mismatch` (AC-2.2–AC-2.5).
   - Tested Function/Method: `fence`, `verifyAssetPins`.
   - Input Data: Collision RNG stub, malformed nonce `"abc"`, all 5 break chars, mutated temp asset.
   - Expected Result: Exact typed error codes in both TS and Python.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-2.1 through AC-2.5 pass in both TS and Python.
- [x] `standard` and `judge` modes bind the same nonce into `system` and `user` (`text === user`).
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). `fence` never returns or logs nonces into `AuditRecord`;
callers hash nonces as `nonce_sha256`.
