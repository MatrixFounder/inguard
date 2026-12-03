# Task 002-20: Parity Runner Residuals of Q-8

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-10

<!-- contract:goal -->

## Task Goal

Close the four `fix` sub-items of Q-8 in `scripts/run-parity.mjs` and the runtime test suites, so
that the parity gate detects nonce leaks, checks interpreter versions, and leaves no process
behind.

<!-- contract:changes -->

## Changes Description

### New Files

- `scripts/parity-env.mjs` — `checkRuntimeVersions({ node, python })`, both strings, returns
  `string | null`: a readable message when Node is below 22 or Python is below 3.12, else
  `null`.

### Changes in Existing Files

#### File: `scripts/run-parity.mjs`

- Leak scan (AC-10.1): the fixed probe nonces that the runners pass to `fence` join the needles
  of the AuditRecord leak scan, also for `generated:*` entries.
- Versions (AC-10.3): before any child run, read `process.versions.node` and the Python version
  (`<python> -c "import sys; print('%d.%d' % sys.version_info[:2])"`); a message from
  `checkRuntimeVersions` exits `2` (AD-10).
- Process groups (AC-10.5): spawn each runner with `detached: true`; on timeout send `SIGKILL`
  to the process group (`process.kill(-child.pid, 'SIGKILL')`). POSIX only (AD-10).

#### File: `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`

- The doc-shape check that rejects `Unit.i < 0` is reachable from a test: an internal export
  (TS module path under `dist/esm/core/`, Python function `_check_doc_shape`). No behaviour
  change.

#### File: `ts/test/parity.test.mjs`

- Tests below. Existing pins stay.

#### File: `ts/test/run-guard.test.mjs` and `python/tests/test_run_guard.py`

- The `Unit.i` unit test below (AC-10.2).

#### File: `scripts/.AGENTS.md`

- Describe the version check, the process-group kill, and the nonce needles.

### Component Integration

AC-10.4 and AC-10.6 are won't-fix; Task 002-38 writes their reasons into the Q-8 record.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `node scripts/run-parity.mjs` on the current tree.
   - Expected Result: exit `0`, pins unchanged.

### Unit Tests

1. **TC-UNIT-01 (AC-10.1):** a Python runner wrapper (`runWithPythonSed`) inserts one fixed probe
   nonce into an audit row of a `generated:*` entry.
   - Expected Result: `run-parity` exits `1` and names the leak. Fails when nonces leave the
     needle list.
2. **TC-UNIT-02 (AC-10.2):** the doc-shape check on `units: [{i: -1, text: "x"}]` returns the
   rejection in each runtime. Fails when the `< 0` branch is removed, although a later stage
   still rejects.
3. **TC-UNIT-03 (AC-10.3):** `checkRuntimeVersions({node: '20.11.0', python: '3.14'})` and
   `({node: '24.0.0', python: '3.11'})` return messages; `({node: '22.0.0', python: '3.12'})`
   returns `null`. A Python wrapper that reports `3.11` makes `run-parity` exit `2` with the
   message.
4. **TC-UNIT-04 (AC-10.5):** a Python wrapper starts `sleep 300` as a grandchild, writes its pid to
   a temp file, and sleeps; `INGUARD_PARITY_TIMEOUT_MS=2000`.
   - Expected Result: after `run-parity` exits, `process.kill(pid, 0)` throws `ESRCH`. Fails
     when only the direct child is killed.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-10.1: TC-UNIT-01 passes.
- [ ] AC-10.2: TC-UNIT-02 passes in both runtimes.
- [ ] AC-10.3: TC-UNIT-03 passes.
- [ ] AC-10.5: TC-UNIT-04 passes.
- [ ] AC-10.11: pins unchanged and still fail when a runner skips a vector.
- [ ] Full regression passes; `scripts/.AGENTS.md` updated.

## Notes

`[TESTING]` task.
