# Task 002-34: Parallel ReDoS Probe Test (WI-10, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-12 has no use case of its own)
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Run the catastrophic fixtures of `ts/test/rules.test.mjs` TC-UNIT-02 concurrently, so that the
test takes about one probe timeout instead of the sum of all probes, with every fixture still
rejected.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/test/rules.test.mjs`

- TC-UNIT-02 starts one child process per catastrophic fixture at once (`spawn` of `node` with
  `--input-type=module -e`, importing the built `lintRulePack`).
- Each child prints its start and end timestamps (`performance.timeOrigin + performance.now()`)
  and its lint result as one JSON line.
- The test awaits all children, then asserts:
  - every fixture is rejected by the ReDoS probe, as today;
  - the latest start precedes the earliest end (all probes start before the first finishes).
- Target ceiling: 6 s for the test (one 2 s probe timeout plus process start-up). The ceiling is
  a target and is not asserted (AC-12.6).

#### File: `ts/test/.AGENTS.md`

- Describe the concurrent form.

### Component Integration

`lintRulePack` and its probe are unchanged. Python `test_rules.py` is out of scope (WI-10 names
the TS test).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `node --test ts/test/rules.test.mjs`.
   - Expected Result: passes; the hand-back records the wall time of TC-UNIT-02 before (about
     15 s) and after.

### Unit Tests

1. **TC-UNIT-01 (AC-12.6):** the concurrency assertion above.
   - Fails when the children run one after another.
2. **TC-UNIT-02 (AC-12.6):** every catastrophic fixture is rejected.
   - Fails when the probe is disabled.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-12.6: TC-UNIT-01 and TC-UNIT-02 pass; the before and after times are in the hand-back.
- [ ] Full regression passes; `ts/test/.AGENTS.md` updated.

## Notes

`[TESTING]` task, cuttable with R-12.
