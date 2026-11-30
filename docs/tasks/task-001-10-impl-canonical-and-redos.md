# Task 001-10: RFC 8785 Canonical Hashing and Static ReDoS Guard

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-5: Gate copilot tool calls
- UC-6: Run library regression suite in CI
- RTM: R-11, R-13, R-14

<!-- contract:goal -->

## Task Goal

Implement TS and Python RFC 8785 (JCS) canonical SHA-256 hashing in `_canonical` and synchronous
memoized static regex safety validation in `_redos`.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/canonical_hash.json` — golden parity vectors covering floats (`1.0`, `-0.0`, `1e20`),
  control escapes (`\"`, `\\`, `U+0000..U+001F`), Cyrillic, astral-plane object keys, and
  `NaN`/`Infinity` rejection.
- `ts/test/canonical-redos.test.mjs` — unit and corpus tests for `_canonical` and `_redos`.
- `python/tests/test_canonical_redos.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/_canonical.ts`

- Replace stubs in `canonicalJson(value)`, `sha256Canonical(value)`, and `sha256Utf8(text)`:
  - Emit raw UTF-8 for non-ASCII characters while escaping `\"`, `\\`, and `U+0000..U+001F`.
  - Reject `NaN` and `Infinity` with typed error `non_canonical_number`.
  - Format numbers per RFC 8785 (`1.0 -> 1`, `-0.0 -> 0`) and sort object keys by UTF-16 code
    units.

#### File: `python/inguard/_canonical.py`

- Replace stubs in `canonical_json(value)`, `sha256_canonical(value)`, and `sha256_utf8(text)`
  matching TypeScript byte-for-byte (reject `math.isnan`/`math.isinf`, UTF-16 code-unit sort key
  `key.encode("utf-16-be")`, raw UTF-8 without `ensure_ascii`).

#### File: `ts/src/_redos.ts`

- Replace stub in `checkRegexSafety(pattern, opts?)` (ported from
  `whip-insight/skills/default/call-analysis/lib/redos.js:10-60@416f7b39`):
  - Enforce `pattern.length <= MAX_REGEX_LENGTH` (`512`).
  - Reject `\b`/`\B` when `lang === 'ru'`, `\p{...}`, `\P{...}`, bare `\w`, `\W`, `\d`, `\D`,
    inline flags (`(?i)`), backreferences (`\1`), variable-width lookbehinds, and nested
    quantifiers (`(a+)+`, `(a|aa)+`).
  - Memoize results in a bounded LRU map (`maxEntries = 1024`) with zero subprocess spawning.

#### File: `python/inguard/_redos.py`

- Replace stub in `check_regex_safety(pattern, opts=None)` matching TypeScript rules and bounded
  memoization cache (`functools.lru_cache(maxsize=1024)`).

#### File: `ts/test/stub-canonical-redos.test.mjs`

- Update `_canonical` and `_redos` E2E stub assertions to real SHA-256 digests and safety verdicts.

#### File: `python/tests/test_stub_canonical_redos.py`

- Update Python `_canonical` and `_redos` E2E stub assertions to real digests and safety verdicts.

### Component Integration

`core` and `tool_policy` call `_canonical` for `policy_sha256` and `args_sha256`; `rules`,
`secrets`, and `tool_policy` call `_redos.checkRegexSafety` synchronously.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Hash every vector in `corpus/canonical_hash.json` in TS and Python.
   - Input Data: All vectors in `corpus/canonical_hash.json`.
   - Expected Result: Both runtimes produce identical UTF-8 JCS strings and 64-hex SHA-256 digests;
     `NaN` and `Infinity` throw in both runtimes.

### Unit Tests

1. **TC-UNIT-01:** Verify astral-plane key ordering (`U+E000` vs `U+10000`) matches UTF-16 code
   units in TS and Python.
   - Tested Function/Method: `canonicalJson` / `canonical_json`.
   - Input Data: Object with keys `"\uE000"` and `"\u{10000}"`.
   - Expected Result: `"\u{10000}"` (`0xD800`) precedes `"\uE000"` (`0xE000`) in both runtimes.
2. **TC-UNIT-02:** `checkRegexSafety` rejects every forbidden construct from AC-6.4 and nested
   quantifiers.
   - Tested Function/Method: `checkRegexSafety` / `check_regex_safety`.
   - Input Data: Patterns containing `\b` (RU), `\P{L}`, `\W`, `\D`, `(?i)a`, `(a)\1`, `(?<=a+)b`,
     `(a+)+`, and a `513`-char pattern.
   - Expected Result: Every pattern returns `{ok: false}` with a specific reason code.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `_canonical` passes `corpus/canonical_hash.json` identically in TS and Python (AC-1.1).
- [x] `_redos.checkRegexSafety` enforces every portable-dialect rule in AC-6.4 synchronously with
  memoized caching.
- [x] `tdd-strict` followed: failing tests written before replacing stubs.
- [x] All unit, E2E, and regression tests pass in TS and Python.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). Subprocess ReDoS probing belongs to `rules.lintRulePack`
in Task `001-14`; `_redos` remains synchronous and side-effect-free.
