# Task 001-11: Normalize and MatchView Logic

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-4: Inspect model output before delivery
- RTM: R-13, R-14

<!-- contract:goal -->

## Task Goal

Implement Unicode code-point `normalize` with exact `toSrc` mapping and 1:1 per-code-point
`matchView` in TS and Python, porting owner logic with full cross-runtime parity.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/normalize.json` — golden vectors covering `\r\n`, `\r`, `\t`, `Zl` (`U+2028`), `Zp`
  (`U+2029`), `Cc`, `Cf` (`U+200B`, `U+202E`, `U+E0041`), `Mn` variation selectors
  (`U+FE00..U+FE0F`, `U+E0100..U+E01EF`), emoji, `'ß'`, `'İ'`, `'ﬁ'`, and `xec0ef2c7`.
- `ts/test/normalize.test.mjs` — unit and corpus tests covering AC-1.15 and NFKC span boundaries.
- `python/tests/test_normalize.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/normalize/index.ts`

- Replace stubs in `normalize(text, opts?)`, `mapNormSpanToRaw(toSrc, a, b)`, and
  `matchView(normalized)` (ported from
  `whip-insight/skills/default/call-analysis/lib/normalize.js:59-156@416f7b39` and
  `agentic-development/.agent/skills/security-audit/scripts/audit/helpers.py:63-89@134f7ea6`):
  - Preserve `\n`, `\r`, `\t` (`\r\n` and `\r` -> `\n` mapped to `\r` raw code-point index).
  - Replace `Zl` (`U+2028`) and `Zp` (`U+2029`) with `\n`.
  - Strip remaining `Cc`, all `Cf`, and `Mn` variation selectors (`U+FE00..U+FE0F`,
    `U+E0100..U+E01EF`) when `formatChars !== false`.
  - Apply per-cluster NFKC when `nfkc !== false` and emit code-point `toSrc` (`length =
    codePointLen(text) + 1`, end sentinel `codePointLen(raw)`).
  - Implement `mapNormSpanToRaw(toSrc, a, b)` advancing `end` to the next distinct raw boundary
    whenever `a < b && toSrc[b - 1] === toSrc[b]` (see ARCHITECTURE §2.1).
  - Implement `matchView(normalized)` with deterministic 1:1 per-code-point simple lowercase
    (mapping `U+0130` `'İ' -> 'i'` and never calling `casefold()`). Apply `ё -> е` and guarded
    Latin-to-Cyrillic folding on mixed Cyrillic+Latin tokens only.

#### File: `python/inguard/normalize/__init__.py`

- Replace stubs in `normalize(text, opts=None)`, `map_norm_span_to_raw(to_src, a, b)`, and
  `match_view(normalized)` matching TypeScript output, `U+0130 -> 'i'` 1:1 lowercase rule, and
  `to_src` arrays identically.

#### File: `ts/test/stub-normalize.test.mjs`

- Update `normalize`, `mapNormSpanToRaw`, and `matchView` E2E stub assertions to real outputs.

#### File: `python/tests/test_stub_normalize.py`

- Update Python `normalize` E2E stub assertions to real normalized text and code-point maps.

### Component Integration

`rules`, `span`, `output`, and `core.runGuard` consume `normalize`, `mapNormSpanToRaw`, and
`matchView`; `matchView` output is never sent to LLMs.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `normalize` and `matchView` on every vector in `corpus/normalize.json` in TS
   and Python.
   - Input Data: All vectors in `corpus/normalize.json`.
   - Expected Result: Byte-identical `text`, `toSrc`, `removed`, and `matchView` outputs in TS and
     Python.

### Unit Tests

1. **TC-UNIT-01:** Verify NFKC expansion (`'ﬁ' -> 'fi'`) produces non-zero raw span `[0, 1)` for
   half-open normalized slice `[0, 1)`.
   - Tested Function/Method: `mapNormSpanToRaw` / `map_norm_span_to_raw`.
   - Input Data: Raw `"ﬁle"`, normalized `"file"`, slice `[0, 1)`.
   - Expected Result: Raw code-point span `[0, 1)` in both TS and Python.
2. **TC-UNIT-02:** Verify `'ß'` stays 1 code point (`'ß'`), `'İ'` maps to 1 code point (`'i'`), and
   `xec0ef2c7` mixed Cyrillic+Latin homoglyphs fold in `matchView` only.
   - Tested Function/Method: `matchView` / `match_view`.
   - Input Data: `"straße"`, `"İstanbul"`, `xec0ef2c7` homoglyph string.
   - Expected Result: `codePointLen(matchView(s)) == codePointLen(s)` and identical TS/Python
     output.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.15 passes in both TS and Python (`U+200B`, `U+202E`, `U+E0041`, variation selectors,
  `\n`/`\t`, `Zl`/`Zp -> \n`, `xec0ef2c7`).
- [x] `toSrc` uses Unicode code points and `mapNormSpanToRaw` maps `'ﬁ'` slices to `[0, 1)`.
- [x] `matchView` preserves 1:1 code-point length across `'ß'`, `'İ'`, emoji, and Cyrillic.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). **Why `mapNormSpanToRaw` advances `end`.** NFKC expands
`'ﬁ'` to two characters sharing raw index `0` ⇒ advancing `end` avoids zero-length spans.
**Why explicit `U+0130 -> 'i'`.** Both Python `'\u0130'.lower()` and JS `'\u0130'.toLowerCase()`
emit 2 code points (`'i\u0307'`) ⇒ explicit 1:1 simple lowercase preserves code-point alignment.
