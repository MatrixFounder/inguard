"""Starlette HTTP route handlers for `inguard.sidecar`.

Schema-validated Rust tokenization, threadpool ONNX inference gated by a semaphore,
`/healthz` 503 readiness, and structured JSON logs that never contain request text.
Handlers read `request.app.state` (`config`, `model`, `semaphore`) set up by `app.py`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import anyio.to_thread
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse

from inguard._schemas import validate_schema
from inguard.sidecar.model import LoadedModel, SidecarError

logger = logging.getLogger("inguard.sidecar")


def log_event(event: str, level: int = logging.INFO, **fields: int | float | str | bool) -> None:
    """Emit one JSON log line. Callers must only pass counts/codes/timings, never text."""
    logger.log(level, json.dumps({"event": event, **fields}, sort_keys=True, ensure_ascii=True))


def _bad_request(route: str, code: str) -> JSONResponse:
    """Log and answer a rejected request: `499` for a client that went away, else `400`."""
    status = 499 if code == "client_disconnected" else 400
    log_event(route, status=status, reason=code)
    return _error(status, code)


def _error(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


def _ready_model(request: Request) -> LoadedModel | None:
    model = getattr(request.app.state, "model", None)
    return model if isinstance(model, LoadedModel) else None


def _parse_request(raw: bytes, key: str, def_name: str, limit: int) -> tuple[Any, str | None]:
    """Parse, batch-limit, schema-validate (runs in a worker thread).

    The list length is checked right after `json.loads`, before the (slow, pure-Python)
    schema validation, so a huge batch is rejected cheaply. Returns `(payload, None)` or
    `(None, error_code)`.
    """
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):  # JSONDecodeError/UnicodeDecodeError are ValueErrors
        return None, "invalid_json"
    if isinstance(payload, dict):
        items = payload.get(key)
        if isinstance(items, list) and len(items) > limit:
            return None, "batch_too_large"
    try:
        result = validate_schema("sidecar-score", payload, def_name)
    except RecursionError:
        return None, "invalid_json"
    if not result.ok:
        return None, "invalid_request"
    try:
        # Lone surrogates (JSON \\ud800 escapes) are not encodable text; reject up front.
        for item in payload[key]:
            item.encode("utf-8")
    except UnicodeError:
        return None, "invalid_text"
    return payload, None


async def _read_payload(
    request: Request, key: str, def_name: str, limit: int
) -> tuple[Any, str | None]:
    try:
        raw = await request.body()
    except ClientDisconnect:
        return None, "client_disconnected"
    return await anyio.to_thread.run_sync(_parse_request, raw, key, def_name, limit)


def _semaphore(request: Request) -> asyncio.Semaphore:
    state = request.app.state
    if getattr(state, "semaphore", None) is None:  # normally created in lifespan
        state.semaphore = asyncio.Semaphore(max(1, state.config.max_concurrency))
    return state.semaphore  # type: ignore[no-any-return]


_UNREADY = {"status": "unready"}


async def healthz(request: Request) -> JSONResponse:
    """Handle `GET /healthz`: `200 {status, model_sha256}` when loaded, else `503`."""
    model = _ready_model(request)
    if model is None:
        return JSONResponse(_UNREADY, status_code=503)
    return JSONResponse({"status": "ok", "model_sha256": model.model_sha256})


async def tokenize(request: Request) -> JSONResponse:
    """Handle `POST /v1/tokenize` with exact Rust token counts and optional code-point offsets."""
    model = _ready_model(request)
    if model is None:
        return JSONResponse(_UNREADY, status_code=503)
    payload, code = await _read_payload(
        request, "texts", "tokenize_request", request.app.state.config.max_tokenize_texts
    )
    if code is not None:
        return _bad_request("tokenize", code)
    texts: list[str] = payload["texts"]
    want_offsets = payload.get("return_offsets") is True
    start = time.perf_counter()
    try:
        async with _semaphore(request):
            if await request.is_disconnected():
                log_event("tokenize", status=499, reason="client_disconnected")
                return _error(499, "client_disconnected")
            counts, offsets = await anyio.to_thread.run_sync(
                model.tokenize_batch, texts, want_offsets
            )
    except UnicodeError:
        log_event("tokenize", status=400, texts=len(texts), reason="invalid_text")
        return _error(400, "invalid_text")
    except Exception as exc:
        log_event("tokenize", status=500, error=type(exc).__name__)
        return _error(500, "internal_error")
    body: dict[str, Any] = {
        "counts": counts,
        "special_token_overhead": model.special_token_overhead,
        "model_sha256": model.model_sha256,
    }
    if offsets is not None:
        body["offsets"] = offsets
    log_event(
        "tokenize",
        status=200,
        texts=len(texts),
        tokens=sum(counts),
        ms=round((time.perf_counter() - start) * 1000.0, 3),
    )
    return JSONResponse(body)


def _score_sync(model: LoadedModel, windows: list[str]) -> tuple[list[float], list[float]]:
    """Return `(scores, latencies_ms)`.

    Each per-window latency is that window's inference time plus the *average* batch
    tokenization time (one `encode_batch` call for all windows, divided by `len(windows)`).
    """
    # Tokenize everything first (one GIL-releasing encode_batch) so an oversized window fails
    # the whole batch before any inference.
    t0 = time.perf_counter()
    encoded = model.encode_windows(windows)
    tok_ms = (time.perf_counter() - t0) * 1000.0 / len(windows)
    scores: list[float] = []
    latencies: list[float] = []
    for enc in encoded:
        t0 = time.perf_counter()
        scores.append(model.score_encoding(enc))
        latencies.append(tok_ms + (time.perf_counter() - t0) * 1000.0)
    return scores, latencies


async def score(request: Request) -> JSONResponse:
    """Handle `POST /v1/score`: finite scores in `[0, 1]` plus per-window latencies."""
    model = _ready_model(request)
    if model is None:
        return JSONResponse(_UNREADY, status_code=503)
    payload, code = await _read_payload(
        request, "windows", "score_request", request.app.state.config.max_windows
    )
    if code is not None:
        return _bad_request("score", code)
    windows: list[str] = payload["windows"]
    try:
        async with _semaphore(request):
            if await request.is_disconnected():
                log_event("score", status=499, reason="client_disconnected")
                return _error(499, "client_disconnected")
            scores, latencies = await anyio.to_thread.run_sync(_score_sync, model, windows)
    except SidecarError as exc:
        if exc.code == "window_exceeds_max_tokens":
            log_event("score", status=400, windows=len(windows), reason=exc.code)
            return _error(400, "window_exceeds_max_tokens")
        log_event("score", status=500, error=type(exc).__name__)
        return _error(500, "internal_error")
    except UnicodeError:
        log_event("score", status=400, windows=len(windows), reason="invalid_text")
        return _error(400, "invalid_text")
    except Exception as exc:
        log_event("score", status=500, error=type(exc).__name__)
        return _error(500, "internal_error")
    log_event(
        "score",
        status=200,
        windows=len(windows),
        total_ms=round(sum(latencies), 3),
    )
    return JSONResponse(
        {"scores": scores, "model_sha256": model.model_sha256, "latencies_ms": latencies}
    )


__all__ = [
    "healthz",
    "log_event",
    "score",
    "tokenize",
]
