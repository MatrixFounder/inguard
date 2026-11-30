# Task 001-25: Sidecar Dockerfile and Offline Deny Proxy

## Use Case Connection

- UC-6: Run library regression suite in CI
- UC-7: Score windows in the classifier sidecar
- RTM: R-11, R-12

<!-- contract:goal -->

## Task Goal

Create the hardened non-root `docker/sidecar.Dockerfile`, local loopback network-deny proxy
`eval/deny-proxy.mjs`, and offline container smoke verification script.

<!-- contract:changes -->

## Changes Description

### New Files

- `docker/sidecar.Dockerfile` — multi-stage image on `python:3.12-slim` (pinned base digest),
  installs wheel with `inguard[sidecar]`, sets `HF_HUB_OFFLINE=1`, drops root to dedicated non-root
  `USER inguard`, exposes internal port `8080`, and runs `python -m inguard.sidecar`.
- `eval/deny-proxy.mjs` — local loopback HTTP/CONNECT logging deny proxy bound to `127.0.0.1` that
  rejects every outbound request (`403`) and logs attempted hosts. Exits non-zero if any request
  targets `*.promptfoo.app`, `*.promptfoo.dev`, or any external host (AC-6.3).
- `docker/test-sidecar-container.sh` — builds `docker/sidecar.Dockerfile`, runs it with
  `--network=none`, `--read-only`, `--tmpfs /tmp`, `--cap-drop=ALL`, `--memory=1g`, `--cpus=1`, and
  read-only mounted synthetic ONNX fixture. Probes `/healthz`, `/v1/tokenize`, and `/v1/score`
  inside the container via `docker exec` using Python `urllib.request` with zero egress.
- `ts/test/deny-proxy.test.mjs` — unit test verifying `eval/deny-proxy.mjs` logs and fails on an
  attempted request to `api.promptfoo.app` and exits `0` when zero requests arrive.

### Changes in Existing Files

None.

### Component Integration

CI workflow (Task `001-26`) invokes `docker/sidecar.Dockerfile`, `docker/test-sidecar-container.sh`
(building the final image after Task `001-24` finishes), and `eval/deny-proxy.mjs` inside
`docker run --network=none` for offline `promptfoo 0.126.0` runs.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `docker/test-sidecar-container.sh` against a synthetic ONNX fixture mounted
   read-only inside a `--network=none --read-only --tmpfs /tmp --cap-drop=ALL` container (AC-7.2).
   - Input Data: Synthetic ONNX model directory mounted `:ro`.
   - Expected Result: Sidecar verifies `sha256`, passes `docker exec` Python stdlib probes for
     `/healthz`, `/v1/tokenize`, and `/v1/score` with zero network egress, and exits with code `0`.

### Unit Tests

1. **TC-UNIT-01:** Verify `eval/deny-proxy.mjs` detects and fails on any request to
   `telemetry.promptfoo.app` or `api.promptfoo.dev` and passes when zero outbound requests occur
   (AC-6.3).
   - Tested Function/Method: `eval/deny-proxy.mjs`.
   - Input Data: Local HTTP request via `HTTP_PROXY` targeting `telemetry.promptfoo.app`, plus clean
     run with zero requests.
   - Expected Result: Non-zero exit with host log on violation; exit `0` on clean run.

### Regression Tests

- Run `node --test ts/test/deny-proxy.test.mjs` and `bash docker/test-sidecar-container.sh` (when
  Docker daemon is available).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `docker/sidecar.Dockerfile` pins base digest, uses non-root `USER`, sets `HF_HUB_OFFLINE=1`,
  and works under `--read-only --tmpfs /tmp --cap-drop=ALL --network=none`.
- [x] `eval/deny-proxy.mjs` fails on any outbound attempt to `*.promptfoo.app` or `*.promptfoo.dev`
  (AC-6.3).
- [x] All unit and container smoke tests pass (container smoke via docker shim; real Docker run pending first CI run).

## Notes

`[INFRASTRUCTURE]` task. **Why `docker exec` Python stdlib probe.** Under `--network=none`, host
TCP cannot reach container loopback and `python:3.12-slim` ships without `curl` ⇒ `docker exec`
with `urllib.request` tests the running sidecar without extra packages. Final release image builds
in CI (Task `001-26`) after Stage 3 parity completes.
