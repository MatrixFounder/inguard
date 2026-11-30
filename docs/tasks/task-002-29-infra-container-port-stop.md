# Task 002-29: Container Port, `CMD`, and `docker stop` Exit Code

## Use Case Connection

- UC-1: Operator deploys the sidecar
- RTM: R-02, R-03

<!-- contract:goal -->

## Task Goal

Make the image take its port from `INGUARD_PORT` alone and exit `0` on `docker stop`, so that the
container smoke proves a moved port and a clean stop.

<!-- contract:changes -->

## Changes Description

### New Files

- `python/tests/test_sidecar_shutdown.py` — host-side shutdown test of the entrypoint.

### Changes in Existing Files

#### File: `docker/sidecar.Dockerfile`

- `CMD ["--model-dir", "/model", "--host", "0.0.0.0"]`: the port is no longer repeated.
- `ENV INGUARD_PORT=8080` stays and feeds the server (Task 002-09) and the `HEALTHCHECK`.
- `STOPSIGNAL SIGINT` stays.

#### File: `python/inguard/sidecar/__main__.py`

- Only if the shutdown test fails: `main` returns `0` after uvicorn's graceful drain, also when
  uvicorn re-raises the captured `SIGINT` as `KeyboardInterrupt` (ARCHITECTURE §5.2).

#### File: `docker/test-sidecar-container.sh`

- Second container run with `-e INGUARD_PORT=9090` and the token: the `HEALTHCHECK` reaches
  `healthy` and `/healthz` answers on port `9090` inside the container (AC-3.6).
- After the last assertion of each run: `docker stop`, then assert
  `docker inspect -f '{{.State.ExitCode}}'` is `0` and the stop took under 10 s (AC-2.7).

#### File: `ts/test/ci-workflow.test.mjs`

- Gate 8 test asserts the second run, the stop check, and the `CMD` without `--port`.

#### File: `docker/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the port source and the stop contract.

### Component Integration

Task 002-30 runs the same script on arm64. Task 002-27b scans the Dockerfile of this task.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** CI run of gate 8.
   - Expected Result: both container runs reach `healthy` (`8080`, then `9090`); both stops exit
     `0` in under 10 s.

### Unit Tests

1. **TC-UNIT-01 (AC-2.7, host-side):** `test_sidecar_shutdown.py` starts `python -m
   inguard.sidecar` on loopback with the synthetic fixture and a harness port, waits for
   `/healthz`, sends `SIGINT`.
   - Environment: `INGUARD_MODEL_DIR`, `INGUARD_MODEL_SHA256`, and `INGUARD_TOKENIZER_SHA256`
     carry the fixture values; the built-in tokenizer digest of Task 002-10 would otherwise fail
     startup.
   - Expected Result: return code `0` within 10 s. Fails when `main` propagates
     `KeyboardInterrupt`.
2. **TC-UNIT-02:** the Dockerfile `CMD` holds no `--port`; `HEALTHCHECK` reads `INGUARD_PORT`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 8.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-2.7: the container smoke asserts exit code `0` and a stop under 10 s; TC-UNIT-01 passes.
- [ ] AC-3.6 (container part): `CMD` drops the port; the `INGUARD_PORT=9090` run reaches healthy
  on that port.
- [ ] Gate 8 passes on the PR branch (run id in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[INFRASTRUCTURE]` task. Docker runs in CI only (host limits); TC-UNIT-01 covers the entrypoint
on the host.
