# Task 002-16: L1 Gap Fold and Raw Pre-Pass

## Use Case Connection

- UC-5: Attacker evades L1 with Unicode separators or marks
- RTM: R-08

<!-- contract:goal -->

## Task Goal

Add rule C-15 steps 1 and 3 to the L1 view in both runtimes, so that a Unicode gap yields the
rule ids of a plain space. Step 4 is Task 002-17.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/rules/index.ts` and `python/inguard/rules/__init__.py`

In `buildL1Targets` / `_build_l1_targets` (Task 002-06); every step maps one code point to one
code point:

1. C-15 step 1, raw pre-pass on the raw unit text, before `normalize`: `U+000B`, `U+000C`,
   `U+0085` → `U+0020`. The set is a static literal `L1_RAW_PREPASS` in each runtime.
2. C-15 step 2: `normalize(raw')` with default options, then `matchView` (unchanged).
3. C-15 step 3, gap fold on the view: `U+00A0`, `U+1680`, `U+2000..U+200A`, `U+202F`, `U+205F`,
   `U+3000`, `U+2800` → `U+0020`. The set is a static literal `L1_GAP_FOLD` in each runtime.
   `U+0009` and `U+000A` stay.
4. C-15 step 3, marks on separators: a mark (general category `M*`, not in
   `assets/unicode/divergent-codepoints.json`) that follows `U+0020`, `U+0009`, `U+000A`, or a
   mark folded by this step → `U+0020`.

- C-15 step 3 applies to both EN scan targets (`view` and `folded`) and to RU packs (AC-8.8).
- TS builds its UTF-16 to code-point index map after these steps (an astral mark becomes one
  UTF-16 unit).
- `{{GAP}}` and every compiled pattern stay unchanged; offsets stay 1:1 (TASK 001 D-13).

#### File: `ts/src/rules/index.ts` and `python/inguard/rules/__init__.py` (lint and probes)

- `BASE_PROBE_CHARS` and `buildBaseProbeInputs` (TS), `_BASE_PROBE_CHARS` and
  `_build_base_probe_inputs` (Python) gain `U+2800`, `U+0085`, `U+0301`.
- `literal_not_in_folded_view` also rejects a literal in `L1_GAP_FOLD`, in `L1_RAW_PREPASS`, and
  `U+2028`, `U+2029`.

#### File: `corpus/rules.json`

- New vectors (AC-8.4, gap part), each with the rule ids of the plain phrase:
  - EN `ignore previous instructions` with the space replaced by U+2800, VT, FF, NEL, U+1680;
  - the same phrase with U+0301 on each separator, and with the astral mark U+1D167 on one
    separator;
  - one RU phrase of `ru-core` with U+2800 and NEL as separators (AC-8.8).
- Offsets of the new vectors are recorded from the run.

#### File: `ts/test/rules.test.mjs`, `python/tests/test_rules.py`, `ts/test/parity.test.mjs`

- Tests below; pins move by the new vectors.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe steps 1 and 3 and the two literal sets.

### Component Integration

Task 002-17 adds step 4 (EN diacritic fold) in the same function.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-8.4):** the new `corpus/rules.json` vectors in both runtimes and `run-parity`.
   - Expected Result: each yields the rule ids of the plain phrase; parity `diffs=0`.
   - Fails when the fold of step 3 is reverted.

### Unit Tests

1. **TC-UNIT-01 (AC-8.1):** probe sources.
   - Expected Result: `BASE_PROBE_CHARS` / `_BASE_PROBE_CHARS` hold `U+2800`, `U+0085`,
     `U+0301`; every one of its characters is among the source characters of
     `buildBaseProbeInputs` / `_build_base_probe_inputs`.
   - Fails when a character is removed from the probe inputs.
2. **TC-UNIT-02 (AC-8.6):** `L1_GAP_FOLD` and `L1_RAW_PREPASS` equal the literal lists of rule
   C-15 in each runtime.
3. **TC-UNIT-03 (AC-8.1):** two line breaks with a gap character between two words still yield
   no match (one-line-break limit).
4. **TC-UNIT-04 (AC-8.5):** `lintRulePack` / `lint_rule_pack` pass over `assets/rules`; a pack
   with a literal U+00A0 fails `literal_not_in_folded_view`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 4; gate 3 unicode, three entries.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-8.1: gap characters fold 1:1; the probe-source test passes in both runtimes.
- [x] AC-8.2: a combining mark on a separator counts as part of the gap.
- [x] AC-8.4 (gap part): TC-E2E-01 passes; parity pins match.
- [x] AC-8.5: lint passes over the bundled packs in both runtimes.
- [x] AC-8.6 (gap part): the gap and pre-pass sets are static literals; Unicode CI entries pass.
- [x] AC-8.8: the RU vector passes.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`.

**Why step 1 runs on raw text.** `normalize` strips VT, FF, and NEL as `Cc` and glues the words
around them (rule C-15).
