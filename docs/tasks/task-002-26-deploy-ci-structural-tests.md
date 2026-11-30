# Task 002-26: Gate 7 Script Move and CI Structural Tests

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-11

<!-- contract:goal -->

## Task Goal

Move the gate 7 script into a file and extend the structural tests, so that each Q-9 mutant
fails the suite.

<!-- contract:changes -->

## Changes Description

### New Files

- `eval/pf-sandbox.sh` — the body of today's `PF_SCRIPT` environment value, unchanged in effect.
  Mounted into the container and run with `bash /work/eval/pf-sandbox.sh` (path per the existing
  mount).

### Changes in Existing Files

#### File: `.github/workflows/ci.yml`

- Gate 7: the `PF_SCRIPT` env and `bash -c 'eval "$PF_SCRIPT"'` give way to a run of
  `eval/pf-sandbox.sh` inside the same `docker run --network=none` call.
- No workflow `run:` step contains `eval` after the move.
- Gate 4: each lint step counts the `*.yaml` packs of `assets/rules` and exits non-zero when the
  count is `0` (AC-11.2).

#### File: `ts/test/ci-workflow.test.mjs`

- Structural tests that inspected `PF_SCRIPT` now read `eval/pf-sandbox.sh`.
- New rule: no `run:` step of any job contains the word `eval` as a shell command.
- Five mutant tests (AC-11.1); each applies one mutant to an in-memory copy and expects the
  structural test to fail:
  1. the sidecar-latency assertion of gate 5 prefixed with `false &&`;
  2. `exit 0` before the unicode `--check`;
  3. `unset NODE_USE_ENV_PROXY` inside `eval/pf-sandbox.sh`;
  4. a partial neuter of the empty-fixture stats check;
  5. a `github.event.*` value passed through step `env:` into `eval`.
- Gate 4 test (AC-11.3): without `CI` and without `dist/` or `.venv`, it skips with a stated
  reason; with `CI` set, it fails.
- Gate 4 test (AC-11.2): a temp copy of `assets/rules` with no `*.yaml` makes both lint steps
  exit non-zero.
- C-1 test (AC-11.4): a smoke script that builds with `"$PY" -m build --no-isolation` fails the
  test.

#### File: `eval/.AGENTS.md`, `ts/test/.AGENTS.md`

- Name `eval/pf-sandbox.sh` and the new rules.

### Component Integration

Tasks 002-27b, 002-28, and 002-30 add jobs; the no-`eval` rule applies to them too.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** CI run of gates 4 and 7 on the PR branch.
   - Expected Result: both pass; gate 7 runs `eval/pf-sandbox.sh` with zero deny-proxy requests.

### Unit Tests

1. **TC-UNIT-01 (AC-11.1):** each of the five mutants fails the structural test.
2. **TC-UNIT-02 (AC-11.1):** inserting `eval "$X"` into any `run:` step fails the no-`eval`
   rule.
3. **TC-UNIT-03 (AC-11.2, AC-11.3):** the gate 4 cases above.
4. **TC-UNIT-04 (AC-11.4):** the C-1 case above.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gates 4 and 7.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-11.1: the script lives in `eval/pf-sandbox.sh`; five mutant tests and the no-`eval`
  rule pass.
- [ ] AC-11.2: gate 4 steps fail on an empty pack directory.
- [ ] AC-11.3: the gate 4 test skips without `CI` and fails with `CI`.
- [ ] AC-11.4: the C-1 test fails on the `"$PY"` form.
- [ ] Gates 4 and 7 pass on the PR branch (run ids in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[DEPLOYMENT]` task. AC-11.5 (free-port race) is won't-fix; Task 002-38 records the reason.
