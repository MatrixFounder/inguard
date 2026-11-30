"""Async E2E stub tests for `inguard.detectors` windowing, tokenizers, and `HttpDetector`."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import pathlib
import threading

import pytest

from inguard.detectors import (
    DetectOptions,
    DetectResult,
    Doc,
    HttpDetector,
    OfflineTokenizer,
    SidecarTokenizer,
    TokenChunk,
    TokenCountBatchResult,
    TokenizerError,
    Unit,
    Window,
    WindowMeta,
    WindowsOptions,
    windows,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SHA64 = "ab" * 32


async def test_e2e_stub_detectors_http_and_windows() -> None:
    """TC-E2E-01 & TC-UNIT-01 (smoke): windows, tokenizers, HttpDetector satisfy async contracts."""
    detectors_dir = REPO_ROOT / "python/inguard/detectors"
    py_files = sorted(detectors_dir.rglob("*.py"))
    assert len(py_files) >= 4
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "inguard.core" and not alias.name.startswith(
                        "inguard.core."
                    ), f"{py_file.name} must not import core"
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "inguard.core" or mod.startswith("inguard.core."):
                    raise AssertionError(f"{py_file.name} must not import {mod}")
                if node.level >= 1 and (mod == "core" or mod.startswith("core.")):
                    raise AssertionError(f"{py_file.name} must not relative-import {mod}")
                if mod in ("", "inguard"):
                    for alias in node.names:
                        assert alias.name != "core", f"{py_file.name} must not import core"

    err = TokenizerError("tokenizer_timeout")
    assert isinstance(err, RuntimeError)
    assert err.code == "tokenizer_timeout"
    assert str(err) == "tokenizer_timeout"
    assert str(TokenizerError("tokenizer_error", "")) == ""

    offline = OfflineTokenizer()
    assert await offline.count_tokens_batch(["hello"]) == TokenCountBatchResult(
        counts=(3,), special_token_overhead=2
    )
    assert await offline.count_tokens_batch(texts=["hello"], timeout_s=1.0) == (
        TokenCountBatchResult(counts=(3,), special_token_overhead=2)
    )
    expected_chunks = (TokenChunk(text="hello", char_from=0, char_to=5, tokens=1),)
    assert await offline.split_to_token_chunks("hello", 1024, 128) == expected_chunks
    assert (
        await offline.split_to_token_chunks(
            text="hello", max_tokens=1024, overlap_tokens=128, timeout_s=1.0
        )
        == expected_chunks
    )

    sidecar = SidecarTokenizer(url="http://127.0.0.1:1", timeout_ms=1000)
    with pytest.raises(TokenizerError) as exc_info:
        await sidecar.count_tokens_batch(["hello"])
    assert exc_info.value.code == "tokenizer_error"

    doc = Doc(channel="transcript", units=(Unit(i=0, text="hello"), Unit(i=1, text="world")))
    win_opts = WindowsOptions(tokenizer=offline, max_tokens=1024, overlap_tokens=128)
    expected_ws = (
        Window(idx=0, unit_from=0, unit_to=1, token_count=4, text="hello\nworld"),
    )
    assert await windows(doc, win_opts) == expected_ws
    assert await windows(doc=doc, opts=win_opts) == expected_ws

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            payload = json.dumps(
                {
                    "scores": [0.25 for _ in body["windows"]],
                    "model_sha256": SHA64,
                    "latencies_ms": [3 for _ in body["windows"]],
                }
            ).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        detector = HttpDetector(
            url=f"http://127.0.0.1:{server.server_address[1]}",
            model="horizon-base",
            timeout_ms=1000,
        )
        assert detector.id == "sidecar:horizon-base"
        assert detector.revision == "horizon-base"
        assert detector.max_tokens == 1024
        expected_res = DetectResult(
            findings=(),
            model_sha256=SHA64,
            window_meta=(WindowMeta(window_idx=0, score=0.25, latency_ms=3.0),),
            errors=(),
        )
        assert await detector.run(expected_ws) == expected_res
        assert (
            await detector.run(ws=expected_ws, opts=DetectOptions(threshold=0.5)) == expected_res
        )
    finally:
        server.shutdown()
        server.server_close()

    with pytest.raises(FrozenInstanceError):
        win_opts.max_tokens = 512  # type: ignore[misc]
