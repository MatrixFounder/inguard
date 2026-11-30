# Task 001-23: Sidecar Bearer Auth, Streaming 413 Cap, and Live Client Integration

## Use Case Connection

- UC-7: Score windows in the classifier sidecar
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Add streaming ASGI `413` body-size enforcement and optional constant-time `401` bearer-auth
middleware to `inguard.sidecar`, and verify live TS/Python client integration over loopback.

<!-- contract:changes -->

## Changes Description

### New Files

- `python/inguard/sidecar/middleware.py` — two pure ASGI middlewares:
  - `MaxBodySizeMiddleware` — enforces `INGUARD_MAX_BODY_BYTES` (default `2097152`) on both
    `Content-Length` header AND incrementally across `http.request` body chunks (returning HTTP
    `413` on chunked transfer overflow without buffering unbounded memory).
  - `BearerAuthMiddleware` — when `INGUARD_AUTH_TOKEN` is non-empty, requires matching
    `Authorization: Bearer <token>` on `/v1/tokenize` and `/v1/score` via `hmac.compare_digest`
    (returning HTTP `401` on missing/wrong token while keeping `/healthz` unauthenticated).
- `python/tests/test_sidecar_hardening.py` — live loopback Uvicorn tests verifying fixed-length and
  chunked `413`, `401`/`200` bearer auth, and Python `SidecarTokenizer` + `HttpDetector` +
  `windows` giant-unit splitting (`2,500` tokens -> `/v1/score`-valid windows).
- `ts/test/sidecar-integration.test.mjs` — spawns `python -m inguard.sidecar` on synthetic ONNX
  fixture over loopback and tests TS `sidecarTokenizer`, `httpDetector`, `windows` (giant unit),
  `401`, `413`, and `200`.

### Changes in Existing Files

#### File: `python/inguard/sidecar/app.py`

- Register `MaxBodySizeMiddleware` and `BearerAuthMiddleware` in `create_app(config)` wrapping the
  existing routes from Task `001-21`.

#### File: `schemas/sidecar-score.schema.json`

- Add the `401` and `413` error codes to `$defs/error_response` (`unauthorized`,
  `payload_too_large`) to match the middleware bodies.

#### Notes from the 001-21 review

- Handlers return `499 client_disconnected` when `request.is_disconnected()` is true after the
  semaphore is acquired. `MaxBodySizeMiddleware` must not make a fully read request look
  disconnected (do not answer the post-body `receive()` with `http.disconnect`); live tests must
  include a `200` through both middlewares on both routes.
- A `2 MiB` `/v1/tokenize` request with offsets peaks at about `770 MB` RSS; record it for the
  001-25 container memory limit.

### Component Integration

Separates sidecar HTTP hardening into its own security-reviewed task without overlapping `model.py`
or `endpoints.py` logic.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run TS `windows` + `sidecarTokenizer` + `httpDetector` and Python equivalents
   against a live loopback `inguard.sidecar` process with `INGUARD_AUTH_TOKEN` enabled.
   - Input Data: Synthetic ONNX model dir, 2,500-token single unit, matching and wrong bearer
     tokens.
   - Expected Result: Matching token splits the giant unit into `<= 1024`-token windows accepted
     with HTTP `200` by `/v1/score`; wrong or missing token returns HTTP `401` mapped to
     `TokenizerError('sidecar_401')` and `DetectResult.errors` `sidecar_401`.

### Unit Tests

1. **TC-UNIT-01:** Send both fixed-length (`Content-Length`) and chunked (no `Content-Length`)
   payloads exceeding `INGUARD_MAX_BODY_BYTES` to `/v1/score` and `/v1/tokenize` (AC-7.4).
   - Tested Function/Method: `MaxBodySizeMiddleware`.
   - Input Data: Streamed chunked request of `max_bytes + 1` bytes and fixed-length oversized body.
   - Expected Result: Both return HTTP `413`; `httpDetector` maps `413` to `sidecar_413`.
2. **TC-UNIT-02:** Verify constant-time bearer auth rejects missing, malformed, and mismatched
   headers on `/v1/tokenize` and `/v1/score` while permitting `/healthz` (AC-7.7).
   - Tested Function/Method: `BearerAuthMiddleware`.
   - Input Data: Missing header, wrong scheme, wrong token, valid token.
   - Expected Result: HTTP `401` on invalid auth, HTTP `200` on valid token and `/healthz`.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-7.4, AC-7.6 (live TS/Python split-unit round-trip), and AC-7.7 pass.
- [x] Chunked `413` aborts incrementally without reading full oversized payloads into RAM.
- [x] `tdd-strict` followed; all unit, live loopback, and regression tests pass.

## Notes

`[HARDENING]` (`tdd-strict`). **Why `/healthz` skips bearer auth.** Container orchestrator liveness
probes call `/healthz` without application credentials ⇒ keeping `/healthz` unauthenticated lets
probes check readiness without leaking `INGUARD_AUTH_TOKEN`. Mapping `sidecar_401` to `hold` is
verified in Tasks `001-19` and `001-20`.
