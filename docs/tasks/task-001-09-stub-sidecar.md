# Task 001-09: Python Sidecar Stubs and Synthetic ONNX Fixture

## Use Case Connection

- UC-7: Score windows in the classifier sidecar
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Create the `inguard.sidecar` module structure, stub HTTP endpoints, synthetic ONNX test fixture
generator, and passing Starlette `TestClient` stub tests.

<!-- contract:changes -->

## Changes Description

### New Files

- `python/inguard/sidecar/__init__.py` — exports `create_app` and `SidecarConfig`.
- `python/inguard/sidecar/model.py` — `SidecarConfig`, `LoadedModel` dataclass, and stub
  `verify_model_artifacts` and `load_model`.
- `python/inguard/sidecar/endpoints.py` — stub route handlers for `GET /healthz`,
  `POST /v1/tokenize`, and `POST /v1/score`.
- `python/inguard/sidecar/app.py` — `create_app(config)` wiring Starlette routes.
- `python/inguard/sidecar/__main__.py` — CLI argument parser (`--model-dir`, `--host` default
  `127.0.0.1`, `--port` default `8080`) stub entrypoint.
- `python/tests/fixtures/make_synthetic_onnx.py` — generates a tiny deterministic CPU ONNX model
  (`input_ids`, `attention_mask` -> 2-class logits) and WordPiece/BPE `tokenizer.json` plus their
  `sha256` digests in a temp directory without downloading external weights.
- `python/tests/test_stub_sidecar.py` — Starlette `TestClient` E2E stub tests for all three routes
  and synthetic fixture creation.

### Changes in Existing Files

None.

### Component Integration

Task `001-21` fills in real ONNX/tokenizer logic inside `model.py`, `endpoints.py`, and
`__main__.py`; Task `001-23` adds separate security middleware in `middleware.py`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Call `GET /healthz`, `POST /v1/tokenize`, and `POST /v1/score` via `TestClient`.
   - Input Data: Synthetic model directory, `{"texts": ["hello"]}`, and `{"windows": ["hello"]}`.
   - Expected Result: All three endpoints return HTTP `200` with hardcoded schema-valid stub JSON.
   - Note: Stub stage asserts hardcoded stub responses.

### Unit Tests

1. **TC-UNIT-01:** `make_synthetic_onnx.py` creates a loadable ONNX model and `tokenizer.json` with
   valid 64-hex SHA-256 digests.
   - Tested Function/Method: `build_synthetic_model_dir(tmp_path)`.
   - Input Data: Temporary directory path.
   - Expected Result: Files exist, `onnxruntime.InferenceSession` opens model, and
     `tokenizers.Tokenizer` loads `tokenizer.json`.

### Regression Tests

- Run `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `inguard.sidecar` module files (`model.py`, `endpoints.py`, `app.py`, `__main__.py`) exist
  with typed interfaces and docstrings (`--host 127.0.0.1`, `--port 8080`).
- [x] Synthetic ONNX + `tokenizer.json` fixture builds offline without external network access.
- [x] All Starlette `TestClient` E2E stub tests pass.
- [x] Zero Dockerfiles, auth middlewares, `413` caps, or resource limits are touched.

## Notes

`[STUB CREATION]` task. Real ONNX/tokenizer logic lands in Task `001-21`; streaming `413` and bearer
auth hardening land in Task `001-23`; Dockerfile lands in Task `001-25`.
