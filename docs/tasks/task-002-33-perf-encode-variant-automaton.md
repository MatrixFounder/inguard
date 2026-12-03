# Task 002-33: Encode-Variant Automaton with Differential Test (WI-3, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-12 has no use case of its own)
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Replace the per-variant scan of `checkOutput` with one Aho-Corasick automaton over all encode
variants, so that the output text is scanned once and findings and offsets stay identical.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/output/_aho.ts` and `python/inguard/output/_aho.py`

- `buildMatcher(patterns)`: an Aho-Corasick automaton over all variants of all fragments
  (`>= 8` characters each). Build cost is linear in the total variant length.
- `scan(text)` returns the same `Match[]` as `linearScan(text, patterns)` (Task 002-07): same
  patterns, same code-point offsets, same order.
- Offsets are code points in both runtimes (TS converts from UTF-16 indexes as `checkOutput`
  does today).
- `linearScan` / `linear_scan` stays as the reference implementation.

#### File: `ts/test/output.test.mjs` and `python/tests/test_output.py`

- Differential test below.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the automaton and the retained reference.

#### Carried from the Task 002-07 code review

- m-2: since Task 002-07, `checkOutput` / `check_output` build one pattern list from every
  candidate's `encodeVariants` and scan once. The match path therefore lost its short-circuit:
  up to about 4.3x in TS on a matching 1 MB output, bounded by the old no-match cost. Record the
  before and after timings of both paths in the AC-12.5 notes.
- m-6: `corpus/output.json` never exercises the sliding n-gram encoded-variant candidates (a
  mutant that uses only the first candidate survives). The seeded generator of this task embeds
  variants of n-gram candidates, not only of whole fragments.

### Component Integration

`checkOutput` already calls `buildMatcher` (Task 002-07); its public signature is unchanged.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `corpus/output.json` in both runtimes and `run-parity`.
   - Expected Result: findings and offsets unchanged; parity `diffs=0`.

### Unit Tests

1. **TC-UNIT-01 (AC-12.4):** differential test.
   - Input Data: every text and fragment set of `corpus/output.json`.
   - Generated input: 500 cases from a fixed seed. The generator is a linear congruential
     generator written identically in both runtimes. Texts mix ASCII, Cyrillic, and astral
     characters; half embed a variant.
   - Expected Result: `buildMatcher(p).scan(t)` equals `linearScan(t, p)` for every case. The
     test reports the first differing case and fails on it.
2. **TC-UNIT-02 (AC-12.3):** overlapping patterns (`abcdefgh`, `cdefghij`) and a pattern that is a
   suffix of another → every match is reported, as the reference does.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-12.3: one automaton scan per `checkOutput` call; both runtimes return the same findings
  and offsets.
- [ ] AC-12.4: TC-UNIT-01 passes in both runtimes.
- [ ] AC-12.5 (WI-3 part): the hand-back records before and after timings of `checkOutput` on a
  large output with many protected fragments.
- [ ] AC-12.7 input: the hand-back records `check_output` / `checkOutput` throughput in s/MB in
  both runtimes, measured as the P-2 record does (it states 2.5–6.6 s/MB Python and 0.4–1.7 s/MB
  TS). Task 002-38 compares them with the record.
- [ ] `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py`: TC-UNIT-03 of Task
  002-07 still passes unchanged.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`, cuttable with R-12.
