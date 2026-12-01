# Task 002-35: ReDoS Delimiter-Guarded Repeats (WI-8, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-13 has no use case of its own)
- RTM: R-13

<!-- contract:goal -->

## Task Goal

Accept delimiter-guarded repeated groups in `checkRegexSafety`, so that the AC-13.1 patterns
pass and every catastrophic fixture stays rejected.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/_redos.ts` and `python/inguard/_redos.py`

Rule C-2, delimiter-guarded repeats (AD-13). A quantified group with an upper bound above `1`
passes the nested-quantifier check when:

1. its body starts or ends with a required single-character atom `D`; `D` is required when it
   sits outside every optional quantifier and every alternation branch of the body;
2. the character set of `D` is disjoint from the union of the sets of every other element of the
   body.

- The neighbour overlap rule still applies to the group as a whole. The group's leading set is
  the set of `D` when `D` starts the body; its trailing set is the set of `D` when `D` ends the
  body.
- `MAX_REGEX_LENGTH` and the subprocess probe of `lintRulePack` are unchanged (AC-13.4).

#### File: `ts/test/canonical-redos.test.mjs` and `python/tests/test_canonical_redos.py`

- Assert `expected_safe` for every vector of `corpus/redos.json`.
- Every existing catastrophic fixture stays rejected.

#### File: `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py`

- TC-E2E-02 of Task 002-07 (all seven vectors `safe: false`) changes to assert `expected_safe`,
  or moves into the two files above.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the accepted shape.

#### Carried from the Task 002-07 code review

- N-5: rule C-2 does not say that `D` is an unquantified atom. Implement it as one: a body such
  as `(a+)+` or `(a{1,5})+` has no `D`, so it stays rejected. The existing catastrophic fixtures
  cover these shapes.

### Component Integration

Custom `extraPatterns`, `excludePatterns`, `deny_if` `matches`, and placeholder matchers pass
through the same check (rule C-7, C-8); they gain the same accepted shape.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-13.3):** `corpus/redos.json` in both runtimes and `run-parity`.
   - Expected Result: `(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$` and `(a?b)+` are
     safe; `(?:[0-9]+\.?)+`, `(?:[a-z.]+\.)+`, `(?:[a-z]+\s?)*` are unsafe through this rule, and
     `(?:\w+\s?)*` stays unsafe through `shorthand_char_class`; parity `diffs=0` (amended
     2026-12-01, Task 002-07 review M-2/M-3).
   - Fails when the disjointness condition is dropped (`(?:[a-z.]+\.)+` then passes).

### Unit Tests

1. **TC-UNIT-01 (AC-13.2):** every catastrophic fixture of the `canonical-redos` tests is still
   rejected in both runtimes.
2. **TC-UNIT-02 (AC-13.1):** the leading and trailing set rule: `^[a-z]+(?:-[a-z]+)*$` passes the
   neighbour overlap check between `[a-z]+` and the group.
   - Fails when the group's leading set is the union of its body sets.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 4 (`lintRulePack` uses the changed static check).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-13.1: both patterns pass in both runtimes.
- [ ] AC-13.2: TC-UNIT-01 passes.
- [ ] AC-13.3: TC-E2E-01 passes; the vectors are counted by the parity runner.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`, cuttable with R-13. The SEC-1 record text (AC-13.4) is
Task 002-38.
