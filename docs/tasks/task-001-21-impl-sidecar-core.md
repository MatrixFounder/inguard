# Task 001-21: Python ONNX Sidecar Core and HTTP Handlers

## Use Case Connection

- UC-7: Score windows in the classifier sidecar
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Implement `inguard.sidecar` startup `sha256` verification, internal `HF_HUB_OFFLINE=1`, exact
Rust tokenization (`POST /v1/tokenize`), and ONNX inference (`POST /v1/score`).

<!-- contract:changes -->

## Changes Description

### New Files

- `python/tests/test_sidecar_core.py` — unit and Starlette `TestClient` tests on the synthetic ONNX
  fixture covering AC-7.1, AC-7.2, AC-7.3, AC-7.5, AC-7.6, and `/healthz` `503` unready behavior.
- `python/tests/test_sidecar_real_mirror.py` — opt-in pytest test skipped unless
  `INGUARD_REAL_MIRROR_DIR` is set, including the optional real-mirror latency benchmark
  (`W in {512, 1024}`, 1 thread per [ARCHITECTURE.md](../ARCHITECTURE.md) §8.3) (AC-7.5).

### Changes in Existing Files

#### File: `python/inguard/sidecar/model.py`

- Replace stubs in `verify_model_artifacts` and `load_model`:
  - Apply defaults from [ARCHITECTURE.md](../ARCHITECTURE.md) §10.3: `INGUARD_MODEL_FILE` defaults
    to `onnx/model_quantized.onnx`; `INGUARD_MODEL_SHA256` defaults to Horizon base digest
    `682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be` (fail closed if explicitly
    set blank).
  - Enforce `Path.resolve().is_relative_to(model_dir.resolve())` on `INGUARD_MODEL_FILE`.
  - Reject blank or non-64-hex `INGUARD_MODEL_SHA256`, missing files (`model_file_missing`), or
    model/tokenizer digest mismatches (`model_sha256_mismatch`) with non-zero exit.
  - Load `onnxruntime.InferenceSession` (`CPUExecutionProvider`, `intra_op_num_threads`) and Rust
    `tokenizers.Tokenizer.from_file(...)` with `pickle` and `trust_remote_code` forbidden.
  - Expose `tokenize_batch(texts, return_offsets)` (returning content-token Unicode code-point
    `[cp_from, cp_to]` pairs — the Python binding reports code-point offsets — excluding special
    tokens via `special_tokens_mask`, computing `special_token_overhead`) and `score_window(text)` (`truncation=False`,
    `add_special_tokens=True`, raising `WindowExceedsMaxTokens` when `> 1024` tokens).

#### File: `python/inguard/sidecar/endpoints.py`

- Replace stubs for `GET /healthz`, `POST /v1/tokenize`, and `POST /v1/score`:
  - `GET /healthz` returns `200 {status: "ok", model_sha256}` when model state is loaded, and
    HTTP `503` when unready.
  - Validate request payloads via `_schemas` (`sidecar-score.schema.json`), enforcing
    `INGUARD_MAX_TOKENIZE_TEXTS` (`256`) and `INGUARD_MAX_WINDOWS` (`128`) -> HTTP `400`.
  - Run sequential ONNX inference in `anyio.to_thread.run_sync` gated by
    `asyncio.Semaphore(INGUARD_MAX_CONCURRENCY)` (default `1`).
  - Return finite `scores` in `[0, 1]`, non-negative `latencies_ms`, and `model_sha256`; return
    HTTP `400` with `{"error": "window_exceeds_max_tokens"}` when any `/v1/score` window exceeds
    `1024` tokens; emit structured text-free JSON logs.

#### File: `python/inguard/sidecar/__main__.py` and `python/inguard/sidecar/app.py`

- Set `os.environ["HF_HUB_OFFLINE"] = "1"` before importing runtime libraries; apply CLI
  `--model-dir` override over `INGUARD_MODEL_DIR`, `--host` default `127.0.0.1`, `--port` default
  `8080`; run `verify_model_artifacts` before binding Uvicorn.

#### File: `python/tests/test_stub_sidecar.py`

- Update E2E stub assertions to real synthetic ONNX scores and Rust tokenizer counts/offsets.

### Component Integration

Task `001-23` attaches streaming `413` and optional `401` bearer-auth middleware to `app.py` without
altering `model.py` or `endpoints.py`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Boot `create_app` on synthetic ONNX model directory and exercise `/healthz`,
   `/v1/tokenize` (with `return_offsets: true` and consecutive spaces), and `/v1/score`.
   - Input Data: Synthetic model dir, text with `"a   b"` and Cyrillic/emoji, and 2,500-token unit.
   - Expected Result: `/healthz` `200` (and `503` before model ready), `/v1/tokenize` matches Rust
     `tokenizer.json` counts and code-point offsets, `/v1/score` returns finite scores in `[0, 1]`
     and `400 window_exceeds_max_tokens` for `> 1024` tokens.

### Unit Tests

1. **TC-UNIT-01:** Verify tampered ONNX file, tampered `tokenizer.json`, blank
   `INGUARD_MODEL_SHA256`, path traversal (`../outside.onnx`), and missing file fail startup
   non-zero with exact error code (AC-7.1).
   - Tested Function/Method: `verify_model_artifacts`.
   - Input Data: Mutated model/tokenizer copies, blank digest, traversal path.
   - Expected Result: Non-zero exit and `model_sha256_mismatch` or `model_file_missing`.
2. **TC-UNIT-02:** Verify invalid JSON, schema errors, and batch overflow (`> 128` windows or
   `> 256` texts) return HTTP `400`, and `test_sidecar_real_mirror.py` reports `SKIPPED` when
   `INGUARD_REAL_MIRROR_DIR` is unset (AC-7.5, AC-7.6).
   - Tested Function/Method: `endpoints.py`, opt-in mirror test.
   - Input Data: Malformed JSON, 129-window batch, 257-text batch, unset env var.
   - Expected Result: HTTP `400` on invalid requests; pytest `SKIPPED` on opt-in mirror test.

### Regression Tests

- Run `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-7.1, AC-7.2 (internal `HF_HUB_OFFLINE=1`), AC-7.3, AC-7.5, and AC-7.6 pass on synthetic
  ONNX fixture, including `/healthz` `503` unready check and Horizon/CLI defaults.
- [x] Structured logs contain zero request window text.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). Streaming `413` body cap and optional `401` bearer auth
land separately in Task `001-23`.
