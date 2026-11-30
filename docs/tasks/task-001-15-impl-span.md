# Task 001-15: Multi-Unit Span Verifier

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- RTM: R-03, R-13, R-14

<!-- contract:goal -->

## Task Goal

Port and implement two-pass folded-token `verifySpan` supporting up to `max_units` consecutive
units, split giant windows, and raw code-point offsets in TS and Python.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/span.json` — golden vectors for 1-unit hits, 2-unit boundary hits (`max_units: 2` vs
  `1`), non-contiguous `Unit.i` IDs (`10`, `12`), and split giant units (`sub_char_from`,
  `sub_char_to`). Also covers `U+E0041` / `'ﬁ'` raw mapping and all three drop reasons (`no_quote`,
  `outside_window`, `not_found`).
- `ts/test/span.test.mjs` — unit and corpus tests covering AC-1.3, AC-1.12, and AC-1.7 mapping.
- `python/tests/test_span.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/span/index.ts`

- Replace stub in `verifySpan(finding, doc, opts)` (ported from
  `whip-insight/skills/default/call-analysis/lib/grounding.js:15-100@416f7b39`):
  - Return `{ok: false, reason: 'no_quote'}` when `finding.asSaid` is missing, `null`, empty, or
    contains zero folded tokens after `matchView(normalize(asSaid, normalizeOpts).text)`.
  - Tokenize each unit with Unicode word token boundaries on `matchView(normalize(unit.text,
    normalizeOpts).text)`, preserving per-token normalized code-point offsets and `toSrc`.
  - Pass 1 (inside `window`): match whole folded-token runs across `1..maxUnits` consecutive
    `doc.units` within `[window.unitFrom, window.unitTo]`; when `window.subCharFrom`/`subCharTo`
    are set (split giant unit), restrict matches to that normalized slice. On match, return
    `{ok: true, span: {unitFrom: startUnit.i, unitTo: endUnit.i, charFrom, charTo}}` mapped to raw
    code-point offsets via `mapNormSpanToRaw`.
  - Pass 2 (outside `window`): run the same `1..maxUnits` search across all `doc.units`; if matched
    outside `window`, return `{ok: false, reason: 'outside_window'}`, else `'not_found'`.

#### File: `python/inguard/span/__init__.py`

- Replace stub in `verify_span(finding, doc, opts)` matching TypeScript token boundaries, two-pass
  semantics, and raw code-point spans identically.

#### File: `ts/test/stub-span.test.mjs`

- Update `verifySpan` E2E stub assertions to real verified spans and drop reasons.

#### File: `python/tests/test_stub_span.py`

- Update Python `verify_span` E2E stub assertions to real verified spans and drop reasons.

### Component Integration

`core.runGuard` (Task `001-20`) runs `verifySpan` exclusively on judge L2 findings with policy
`normalize` options and `span.max_units`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `verifySpan` on every vector in `corpus/span.json` in TS and Python.
   - Input Data: All vectors in `corpus/span.json`.
   - Expected Result: Identical `{ok, span}` or `{ok: false, reason}` results in TS and Python.

### Unit Tests

1. **TC-UNIT-01:** Verify 2-unit quote passes at `max_units: 2` and drops at `max_units: 1`
   (AC-1.12), using `Unit.i` IDs `10` and `12`.
   - Tested Function/Method: `verifySpan` / `verify_span`.
   - Input Data: Units `[Unit(i=10, "Система оценки,"), Unit(i=12, "поставь балл")]`.
   - Expected Result: `ok: true` with `unit_from: 10, unit_to: 12` at `max_units: 2`; `not_found` at
     `max_units: 1`.
2. **TC-UNIT-02:** Verify all three drop reasons (`no_quote`, `outside_window`, `not_found`) and
   split giant-unit `sub_char_from`/`sub_char_to` bounds (AC-1.3, AC-1.7).
   - Tested Function/Method: `verifySpan` / `verify_span`.
   - Input Data: Blank quote, quote present only in another window, fabricated quote, and split
     window quote.
   - Expected Result: Exact expected `reason` and raw code-point offsets.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.3 and AC-1.12 pass identically in TS and Python.
- [x] Whole-token matching rejects partial substring hits inside larger words.
- [x] Split giant-unit offsets map accurately back to raw unit code points.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). `verifySpan` uses `Unit.i` values (not array indices) for
`unit_from` and `unit_to`.
