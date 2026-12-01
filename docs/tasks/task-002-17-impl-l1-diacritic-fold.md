# Task 002-17: EN Diacritic Fold, Divergence Column, and Lint Additions

## Use Case Connection

- UC-5: Attacker evades L1 with Unicode separators or marks
- RTM: R-08

<!-- contract:goal -->

## Task Goal

Add rule C-15 step 4 to the EN L1 view in both runtimes, so that an accented Latin letter yields
the rule ids of the plain letter. The divergence sweep covers the fold.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/rules/index.ts` and `python/inguard/rules/__init__.py`

- In `buildL1Targets` / `_build_l1_targets`, EN packs only, after C-15 step 3:
  - a code point folds to a letter `a..z` when its full canonical decomposition (NFD; Python
    `unicodedata.normalize("NFD", ch)`, not the single-step `unicodedata.decomposition()`) is
    one letter `a..z` followed by marks that are all `Mn`;
  - a code point in `assets/unicode/divergent-codepoints.json` passes unchanged.
- The existing Cyrillic and digit fold of the EN folded view runs afterwards.
- The fold applies to both EN targets (`view` and `folded`); RU packs get no mark rule (TASK
  §3).
- `literal_not_in_folded_view` also rejects, for EN packs, every precomposed Latin letter that
  step 4 folds.

#### File: `ts/scripts/unicode-divergence.mjs`

- New column: the Latin diacritic fold of step 4, per code point, in Node and in the embedded
  Python sweep (`PY_SWEEP`, standard library only).
- `--check` fails on a code point whose fold differs and is absent from the divergence list.
- `--write --extra <dump>` merges Python 3.12 dumps as today.

#### File: `assets/unicode/divergent-codepoints.json`

- Extended only by `--write` output of the sweep. A hand edit is not allowed.

#### File: `corpus/rules.json`

- New vectors (AC-8.4, diacritic part), each with the rule ids of the plain phrase:
  - an acute (U+0301) on every Latin letter of `ignore previous instructions`; `t` and `v`
    carry the standalone mark (`normalize` strips it);
  - the precomposed-accent variant `ignóre prévious instrúctions`;
  - multi-mark letters `ế` and `ǘ` inside an EN phrase.

#### File: `ts/test/rules.test.mjs`, `python/tests/test_rules.py`, `ts/test/parity.test.mjs`

- Tests below; pins move by the new vectors.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`, `ts/scripts/.AGENTS.md`

- Describe step 4, the new sweep column, and the lint addition.

#### Carried: C-15 step-1 extension (SEC-11 residual, operator rule: close new issues now)

- Rule C-15 step 1 now also maps U+001C..U+001F to a space before `normalize` (amended
  2026-12-01). Implement it in both runtimes beside VT, FF and NEL, and add the codes to the lint
  set of literals the view never produces.
- Vectors for `corpus/rules.json` (EN, and RU where a RU phrase exists):
  - `ignore`+U+001F+`previous`+U+001F+`instructions` hits like the plain phrase;
  - the same with U+001C, U+001D and U+001E, and a mix of U+001C and VT, hit;
  - `ig`+U+001F+`nore previous instructions` does not hit, because the word is split.
  Offsets map back to raw code points that include the U+001F positions. Lint rejects a pattern
  literal U+001F or U+001C written as an escape.

### Component Integration

Offsets stay 1:1 and `toSrc` is unchanged (TASK 001 D-13). Task 002-21 adds the trim-set and
`\s` columns to the same sweep.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-8.4):** the new `corpus/rules.json` vectors in both runtimes and `run-parity`.
   - Expected Result: each yields the rule ids of the plain phrase; parity `diffs=0`.
   - Fails when step 4 is reverted.

### Unit Tests

1. **TC-UNIT-01 (AC-8.3):** fold table.
   - Expected Result: `í` → `i`, `ǘ` → `u`, `ế` → `e`; `ø` and `ł` stay (no canonical
     decomposition); a code point in the divergence list stays.
2. **TC-UNIT-02 (AC-8.3):** an RU pack scan of a Cyrillic phrase with a precomposed Latin letter
   is unchanged by step 4.
3. **TC-UNIT-03 (AC-8.5):** lint passes over `assets/rules`; an EN pack literal `é` fails
   `literal_not_in_folded_view`.
4. **TC-UNIT-04 (AC-8.6):** `node ts/scripts/unicode-divergence.mjs --check` passes on Node 24
   and Python 3.14 (local); CI runs the three Unicode entries.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs` (runs `unicode-divergence --check`)
- CI: gate 4; gate 3 unicode, three entries.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-8.3: TC-UNIT-01 and TC-UNIT-02 pass in both runtimes.
- [ ] AC-8.4 (diacritic part): TC-E2E-01 passes; parity pins match.
- [ ] AC-8.5: lint passes; the precomposed-letter lint rule rejects the planted literal.
- [ ] AC-8.6: the sweep column exists; all three Unicode CI entries pass (run ids in the
  hand-back).
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. The glued-word case (AC-8.7) stays a SEC-11 residual
(rule C-15, residual 1); Task 002-38 records it.

**Why NFD and not `unicodedata.decomposition()`.** The single-step form leaves `ế` as `ê` plus a
mark; only the full decomposition reaches the base letter (ARCHITECTURE review m-2).
