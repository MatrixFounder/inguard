# Task 002-23: Deny-Proxy and Live-Harness Residuals of Q-2 and Q-3

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-11

<!-- contract:goal -->

## Task Goal

Fix the deny-proxy flush at stop and the live-sidecar readiness check, and pin the won't-fix
behaviours with tests, so that every Q-2 and Q-3 sub-item has a tested disposition.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/deny-proxy.mjs`

- At stop, every open connection that holds a partial request (no complete header block) is
  logged as one `INVALID` attempt before the socket closes (AC-11.9).

#### File: `ts/test/deny-proxy.test.mjs`

- Tests below for AC-11.8, AC-11.9, AC-11.10.

#### File: `ts/test/sidecar-integration.test.mjs`

- The readiness wait accepts `/healthz` only when the status is `200` and the body
  `model_sha256` equals the fixture model digest (AC-11.11).
- The port comes from the harness (bind port 0, then the number is passed), never from a fixed
  number (AC-11.14).

#### File: `python/tests/test_sidecar_hardening.py`

- `_live_sidecar` applies the same readiness rule and port rule.

#### File: `eval/.AGENTS.md`, `ts/test/.AGENTS.md`, `python/tests/.AGENTS.md`

- Describe the flush and the readiness rule.

### Component Integration

The container smoke keeps the fixed `INGUARD_PORT=9090` run of Task 002-29 (AC-11.14 covers
host-side harnesses only).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** the live TS and Python sidecar tests pass with the stricter readiness rule.

### Unit Tests

1. **TC-UNIT-01 (AC-11.9):** open a socket to the deny proxy, send `GET http://x` without the
   line end, stop the proxy.
   - Expected Result: the log holds exactly one `INVALID` attempt. Fails when the flush is
     removed.
2. **TC-UNIT-02 (AC-11.8):** a connection reset with no bytes sent is counted as one `INVALID`
   attempt (strict counting, won't-fix).
3. **TC-UNIT-03 (AC-11.10):** `CONNECT [::1]:443` is logged with the valid target `[::1]:443`
   and denied; `CONNECT ::1:443` is logged as `invalid` and counted.
4. **TC-UNIT-04 (AC-11.11):** a foreign HTTP server on the harness port answers `200 {}` to
   `/healthz`.
   - Expected Result: the TS and the Python harness readiness waits fail within their timeout.
     Fails when the body check is removed.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 7 (deny proxy in the offline eval).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-11.8: TC-UNIT-02 passes.
- [ ] AC-11.9: TC-UNIT-01 passes.
- [ ] AC-11.10: TC-UNIT-03 passes.
- [ ] AC-11.11: TC-UNIT-04 passes for both harnesses.
- [ ] AC-11.14: no host-side live harness uses a fixed port.
- [ ] Gate 7 passes on the PR branch (run id in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[TESTING]` task. AC-11.12 (README note on `Connection: close`) is Task 002-37; AC-11.13 (record
notes) is Task 002-38.
