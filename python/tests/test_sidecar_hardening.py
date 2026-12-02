"""Sidecar hardening tests (Task 001-23): streaming 413 cap, bearer auth, live client round-trip.

Covers AC-7.4 (`413`), AC-7.6 (live split-unit round-trip), AC-7.7 (constant-time bearer auth).
"""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Any

from _sidecar_ready import wait_ready
from synthetic.make_synthetic_onnx import SyntheticModelArtifacts, build_synthetic_model_dir
import httpx
import pytest
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.testclient import TestClient

from inguard._schemas import validate_schema
from inguard.detectors.http import HttpDetector, SidecarTokenizer, WindowsOptions, windows
from inguard.detectors.types import Doc, TokenizerError, Unit
from inguard.sidecar import SidecarConfig, create_app, load_model
from inguard.sidecar import __main__ as sidecar_main
from inguard.sidecar.middleware import (
    BearerAuthMiddleware,
    MaxBodySizeMiddleware,
    auth_token_from_env,
)

PY_DIR = Path(__file__).resolve().parents[1]
TOKEN = "s3cret-token-value-0123456789abcdef"
LIMIT = 65536


# ------------------------------------------------------------------ in-process ASGI helpers


async def _run_asgi(app: Any, scope_extra: dict[str, Any], messages: list[dict[str, Any]]):
    """Drive an ASGI app with scripted `http.request` messages; return (sent, pulled_count)."""
    scope = {"type": "http", "method": "POST", "path": "/v1/score", "headers": [], **scope_extra}
    sent: list[dict[str, Any]] = []
    pulled = 0
    queue = list(messages)

    async def receive() -> dict[str, Any]:
        nonlocal pulled
        pulled += 1
        if queue:
            return queue.pop(0)
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app(scope, receive, send)
    return sent, pulled


def _status(sent: list[dict[str, Any]]) -> int:
    return next(m["status"] for m in sent if m["type"] == "http.response.start")


def _body(sent: list[dict[str, Any]]) -> bytes:
    return b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")


async def _drain_app(scope: Any, receive: Any, send: Any) -> None:
    total = 0
    while True:
        msg = await receive()
        total += len(msg.get("body", b""))
        if not msg.get("more_body", False):
            break
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": str(total).encode()})


# ------------------------------------------------------------------ MaxBodySizeMiddleware


def test_unit_default_limit_is_2_mib(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INGUARD_MAX_BODY_BYTES", raising=False)
    assert MaxBodySizeMiddleware(_drain_app).max_bytes == 2097152


def test_unit_env_limit_and_invalid_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGUARD_MAX_BODY_BYTES", "123")
    assert MaxBodySizeMiddleware(_drain_app).max_bytes == 123
    monkeypatch.setenv("INGUARD_MAX_BODY_BYTES", "0")
    with pytest.raises(ValueError):
        MaxBodySizeMiddleware(_drain_app)


async def test_unit_content_length_over_limit_rejected_before_reading() -> None:
    mw = MaxBodySizeMiddleware(_drain_app, max_bytes=10)
    sent, pulled = await _run_asgi(
        mw, {"headers": [(b"content-length", b"11")]}, [{"type": "http.request", "body": b"x"}]
    )
    assert _status(sent) == 413
    assert json.loads(_body(sent)) == {"error": "payload_too_large"}
    assert pulled == 0


async def test_unit_chunked_overflow_stops_reading_at_limit_plus_one() -> None:
    mw = MaxBodySizeMiddleware(_drain_app, max_bytes=10)
    chunks = [{"type": "http.request", "body": b"abcd", "more_body": True} for _ in range(1000)]
    sent, pulled = await _run_asgi(mw, {}, chunks)
    assert _status(sent) == 413
    assert json.loads(_body(sent)) == {"error": "payload_too_large"}
    assert pulled == 3  # 4 + 4 + 4 > 10: aborted on the third chunk, 997 never pulled


async def test_unit_exact_limit_passes_and_not_marked_disconnected() -> None:
    mw = MaxBodySizeMiddleware(_drain_app, max_bytes=8)
    sent, _ = await _run_asgi(
        mw,
        {},
        [
            {"type": "http.request", "body": b"abcd", "more_body": True},
            {"type": "http.request", "body": b"efgh", "more_body": False},
        ],
    )
    assert _status(sent) == 200 and _body(sent) == b"8"


async def test_unit_post_body_receive_is_passed_through_not_disconnect() -> None:
    seen: list[str] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        await receive()  # full body
        seen.append((await receive())["type"])  # underlying server answer, untouched
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    mw = MaxBodySizeMiddleware(app, max_bytes=8)
    sent, _ = await _run_asgi(
        mw, {}, [{"type": "http.request", "body": b"ab"}, {"type": "x.sentinel"}]
    )
    assert _status(sent) == 200
    assert seen == ["x.sentinel"]


async def test_unit_non_http_scope_passthrough() -> None:
    called: list[str] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        called.append(scope["type"])

    await MaxBodySizeMiddleware(app, max_bytes=1)({"type": "lifespan"}, None, None)  # type: ignore[arg-type]
    assert called == ["lifespan"]


# ------------------------------------------------------------------ BearerAuthMiddleware


def _auth_headers(value: bytes | None) -> list[tuple[bytes, bytes]]:
    return [] if value is None else [(b"authorization", value)]


@pytest.mark.parametrize(
    "header",
    [
        None,
        b"",
        b"Basic " + TOKEN.encode(),
        b"Bearer",
        b"Bearer ",
        b"Bearer wrong",
        b"Bearer " + TOKEN.encode() + b"x",
        b"Bearer " + TOKEN.encode()[:-1],
        TOKEN.encode(),
        b"Bearer  " + TOKEN.encode(),
    ],
)
@pytest.mark.parametrize("path", ["/v1/tokenize", "/v1/score"])
async def test_unit_bearer_rejects_missing_malformed_wrong(path: str, header: bytes | None) -> None:
    reached: list[int] = []

    async def inner(scope: Any, receive: Any, send: Any) -> None:
        reached.append(1)

    mw = BearerAuthMiddleware(inner, token=TOKEN)
    sent, pulled = await _run_asgi(mw, {"path": path, "headers": _auth_headers(header)}, [])
    assert _status(sent) == 401
    assert json.loads(_body(sent)) == {"error": "unauthorized"}
    assert reached == [] and pulled == 0  # body never read for unauthenticated clients


@pytest.mark.parametrize("path", ["/v1/tokenize", "/v1/score"])
async def test_unit_bearer_accepts_valid(path: str) -> None:
    mw = BearerAuthMiddleware(_drain_app, token=TOKEN)
    sent, _ = await _run_asgi(
        mw,
        {"path": path, "headers": _auth_headers(b"Bearer " + TOKEN.encode())},
        [{"type": "http.request", "body": b"ab"}],
    )
    assert _status(sent) == 200


async def test_unit_bearer_healthz_open_and_empty_token_disables() -> None:
    mw = BearerAuthMiddleware(_drain_app, token=TOKEN)
    sent, _ = await _run_asgi(
        mw, {"method": "GET", "path": "/healthz"}, [{"type": "http.request", "body": b""}]
    )
    assert _status(sent) == 200
    open_mw = BearerAuthMiddleware(_drain_app, token="")
    sent, _ = await _run_asgi(
        open_mw, {"path": "/v1/score"}, [{"type": "http.request", "body": b""}]
    )
    assert _status(sent) == 200


def test_unit_bearer_uses_digest_compare(monkeypatch: pytest.MonkeyPatch) -> None:
    """Different-length candidates are compared via fixed-size digests (no length leak)."""
    import inguard.sidecar.middleware as mod

    calls: list[tuple[int, int]] = []
    real = mod.hmac.compare_digest

    def spy(a: bytes, b: bytes) -> bool:
        calls.append((len(a), len(b)))
        return real(a, b)

    monkeypatch.setattr(mod.hmac, "compare_digest", spy)
    mw = BearerAuthMiddleware(_drain_app, token=TOKEN)
    assert mw._check(b"Bearer short") is False
    assert mw._check(b"Bearer " + b"z" * 500) is False
    assert calls and all(la == lb == hashlib.sha256().digest_size for la, lb in calls)


def test_unit_schema_lists_new_error_codes() -> None:
    for code in ("unauthorized", "payload_too_large"):
        assert validate_schema("sidecar-score", {"error": code}, "error_response").ok


# ------------------------------------------------------------------ in-process full app (200s)


@pytest.fixture()
def art(tmp_path: Path) -> SyntheticModelArtifacts:
    return build_synthetic_model_dir(tmp_path)


def _cfg(art: SyntheticModelArtifacts) -> SidecarConfig:
    return SidecarConfig(
        model_dir=art.model_dir,
        model_file=art.model_rel_path,
        expected_model_sha256=art.model_sha256,
        expected_tokenizer_sha256=art.tokenizer_sha256,
    )


def test_unit_app_200_through_both_middlewares_on_both_routes(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("INGUARD_MAX_BODY_BYTES", str(LIMIT))
    good = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(create_app(_cfg(art))) as c:
        assert c.get("/healthz").status_code == 200
        r = c.post("/v1/tokenize", json={"texts": ["hello world"]}, headers=good)
        assert r.status_code == 200 and len(r.json()["counts"]) == 1
        r = c.post("/v1/score", json={"windows": ["hello world"]}, headers=good)
        assert r.status_code == 200 and len(r.json()["scores"]) == 1
        assert c.post("/v1/score", json={"windows": ["a"]}).status_code == 401
        big = c.post("/v1/score", content=b"x" * (LIMIT + 1), headers=good)
        assert big.status_code == 413 and big.json() == {"error": "payload_too_large"}


def test_unit_app_no_token_means_open(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("INGUARD_AUTH_TOKEN", raising=False)
    with TestClient(create_app(_cfg(art))) as c:
        assert c.post("/v1/tokenize", json={"texts": ["hello"]}).status_code == 200


def test_unit_auth_runs_before_body_limit(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("INGUARD_MAX_BODY_BYTES", "10")
    with TestClient(create_app(_cfg(art))) as c:
        r = c.post("/v1/score", content=b"x" * 100, headers={"Content-Length": "100"})
        assert r.status_code == 401


# ------------------------------------------------------------------ live loopback sidecar


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _spawn_ready(
    art: SyntheticModelArtifacts, tmp_path: Path, env: dict[str, str]
) -> tuple[subprocess.Popen[bytes], str, Any]:
    """Start the sidecar on a free port; retry on a lost port race (child exits early)."""
    last = ""
    for attempt in range(5):
        port = _free_port()
        full_env = {
            **os.environ,
            "INGUARD_MODEL_DIR": str(art.model_dir),
            "INGUARD_MODEL_FILE": art.model_rel_path,
            "INGUARD_MODEL_SHA256": art.model_sha256,
            "INGUARD_TOKENIZER_SHA256": art.tokenizer_sha256,
            "PYTHONPATH": str(PY_DIR),
            **env,
        }
        log_path = tmp_path / f"sidecar-{attempt}.log"
        log = log_path.open("wb")
        proc = subprocess.Popen(
            [sys.executable, "-m", "inguard.sidecar", "--port", str(port)],
            env=full_env,
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
        )
        url = f"http://127.0.0.1:{port}"
        ready = wait_ready(
            url,
            art.model_sha256,
            timeout_s=60,
            alive=lambda: proc.poll() is None,
            log_path=log_path,
        )
        if ready:
            return proc, url, log
        last = log_path.read_text(errors="replace")
        _stop(proc, log)
    raise RuntimeError(f"sidecar did not start: {last}")


def _stop(proc: subprocess.Popen[bytes], log: Any) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    log.close()


@contextlib.contextmanager
def _live_sidecar(art: SyntheticModelArtifacts, tmp_path: Path, **env: str) -> Iterator[str]:
    proc, url, log = _spawn_ready(art, tmp_path, env)
    try:
        yield url
    finally:
        _stop(proc, log)


@pytest.fixture()
def live(art: SyntheticModelArtifacts, tmp_path: Path) -> Iterator[str]:
    with _live_sidecar(
        art, tmp_path, INGUARD_AUTH_TOKEN=TOKEN, INGUARD_MAX_BODY_BYTES=str(LIMIT)
    ) as url:
        yield url


def _giant_doc() -> Doc:
    return Doc(channel="transcript", units=(Unit(i=0, text="hello world " * 1250),))


async def test_e2e_live_giant_unit_split_scored_with_token(live: str) -> None:
    """TC-E2E-01 (match): 2,500-token unit -> windows <= 1024 tokens, all scored with 200."""
    tok = SidecarTokenizer(live, timeout_ms=30000, auth_token=TOKEN)
    ws = await windows(
        _giant_doc(), WindowsOptions(tokenizer=tok, max_tokens=1024, overlap_tokens=8)
    )
    assert len(ws) >= 3 and all(w.token_count <= 1024 for w in ws)
    det = HttpDetector(live, "synthetic", timeout_ms=30000, auth_token=TOKEN, max_batch=2)
    res = await det.run(ws)
    assert res.errors == ()
    assert len(res.window_meta) == len(ws)
    assert res.model_sha256 is not None


async def test_e2e_live_wrong_or_missing_token_maps_to_sidecar_401(live: str) -> None:
    for bad in ("wrong", None):
        tok = SidecarTokenizer(live, timeout_ms=30000, auth_token=bad)
        with pytest.raises(TokenizerError) as exc:
            await tok.count_tokens_batch(["hello world"])
        assert exc.value.code == "sidecar_401"
        det = HttpDetector(live, "synthetic", timeout_ms=30000, auth_token=bad)
        ws = await windows(
            Doc(channel="transcript", units=(Unit(i=0, text="hello"),)),
            WindowsOptions(
                tokenizer=SidecarTokenizer(live, timeout_ms=30000, auth_token=TOKEN),
                max_tokens=1024,
                overlap_tokens=8,
            ),
        )
        res = await det.run(ws)
        assert [e.code for e in res.errors] == ["sidecar_401"]


def test_e2e_live_http_matrix_401_200_413(live: str) -> None:
    good = {"Authorization": f"Bearer {TOKEN}"}
    with httpx.Client(timeout=30, trust_env=False) as c:
        assert c.get(f"{live}/healthz").status_code == 200
        for path, body in (
            ("/v1/tokenize", {"texts": ["hello world"]}),
            ("/v1/score", {"windows": ["hello world"]}),
        ):
            assert c.post(live + path, json=body, headers=good).status_code == 200
            assert c.post(live + path, json=body).status_code == 401
            assert (
                c.post(live + path, json=body, headers={"Authorization": f"Basic {TOKEN}"}).status_code
                == 401
            )
            assert (
                c.post(live + path, json=body, headers={"Authorization": "Bearer nope"}).status_code
                == 401
            )
            r = c.post(live + path, json=body)
            assert r.json() == {"error": "unauthorized"}


def _raw_chunked_post(url: str, path: str, total: int, chunk: int = 4096) -> tuple[int, bytes]:
    """POST `total` bytes with `Transfer-Encoding: chunked` over a raw socket (no Content-Length)."""
    host, port = url.removeprefix("http://").split(":")
    head = (
        f"POST {path} HTTP/1.1\r\nHost: {host}\r\nAuthorization: Bearer {TOKEN}\r\n"
        "Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n"
    ).encode()
    with socket.create_connection((host, int(port)), timeout=30) as s:
        s.sendall(head)
        sent = 0
        try:
            while sent < total:
                n = min(chunk, total - sent)
                s.sendall(f"{n:x}\r\n".encode() + b"a" * n + b"\r\n")
                sent += n
            s.sendall(b"0\r\n\r\n")
        except OSError:
            pass  # server answered 413 and closed early; the response is still readable
        data = b""
        try:
            while b"\r\n\r\n" not in data:
                part = s.recv(65536)
                if not part:
                    break
                data += part
            head_raw, _, body = data.partition(b"\r\n\r\n")
            length = 0
            for line in head_raw.split(b"\r\n")[1:]:
                name, _, value = line.partition(b":")
                if name.strip().lower() == b"content-length":
                    length = int(value)
            while len(body) < length:
                part = s.recv(65536)
                if not part:
                    break
                body += part
        except OSError:
            body = b""
    return int(data.split(b" ", 2)[1]), body[:length] if data else b""


def test_e2e_live_413_fixed_length_and_chunked_on_both_routes(live: str) -> None:
    good = {"Authorization": f"Bearer {TOKEN}"}
    with httpx.Client(timeout=30, trust_env=False) as c:
        for path in ("/v1/tokenize", "/v1/score"):
            r = c.post(live + path, content=b"a" * (LIMIT + 1), headers=good)
            assert r.status_code == 413 and r.json() == {"error": "payload_too_large"}
            status, body = _raw_chunked_post(live, path, LIMIT + 1)
            assert status == 413 and json.loads(body) == {"error": "payload_too_large"}
        # chunked body exactly at the limit is not 413 (it is read fully, then fails JSON parsing)
        status, _ = _raw_chunked_post(live, "/v1/score", LIMIT)
        assert status == 400
        # server still healthy and serving afterwards
        assert c.get(f"{live}/healthz").status_code == 200
        ok = c.post(live + "/v1/score", json={"windows": ["hello"]}, headers=good)
        assert ok.status_code == 200


async def test_e2e_live_413_maps_to_sidecar_413(live: str) -> None:
    huge = "hello " * (LIMIT // 4)
    tok = SidecarTokenizer(live, timeout_ms=30000, auth_token=TOKEN)
    with pytest.raises(TokenizerError) as exc:
        await tok.count_tokens_batch([huge])
    assert exc.value.code == "sidecar_413"
    from inguard.detectors.types import Window

    w = Window(idx=0, unit_from=0, unit_to=0, token_count=1, text=huge)
    res = await HttpDetector(live, "synthetic", timeout_ms=30000, auth_token=TOKEN).run([w])
    assert [e.code for e in res.errors] == ["sidecar_413"]


def test_e2e_live_no_token_configured_is_open(art: SyntheticModelArtifacts, tmp_path: Path) -> None:
    with _live_sidecar(art, tmp_path, INGUARD_AUTH_TOKEN="") as url:
        r = httpx.post(
            f"{url}/v1/score", json={"windows": ["hello"]}, timeout=30, trust_env=False
        )
        assert r.status_code == 200


# ------------------------------------------------------------------ review round 1 additions


def test_e2e_live_multi_mib_413_through_real_clients_no_reset(live: str) -> None:
    """B1: bodies several MiB over the cap must still yield a readable 413 (no RST)."""
    import asyncio

    huge = "hello " * (5 * 1024 * 1024 // 6)  # ~5 MiB >> 64 KiB cap

    async def go() -> None:
        tok = SidecarTokenizer(live, timeout_ms=60000, auth_token=TOKEN)
        for _ in range(3):
            with pytest.raises(TokenizerError) as exc:
                await tok.count_tokens_batch([huge])
            assert exc.value.code == "sidecar_413"
        from inguard.detectors.types import Window

        w = Window(idx=0, unit_from=0, unit_to=0, token_count=1, text=huge)
        for _ in range(3):
            res = await HttpDetector(live, "synthetic", timeout_ms=60000, auth_token=TOKEN).run([w])
            assert [e.code for e in res.errors] == ["sidecar_413"]

    asyncio.run(go())
    status, body = _raw_chunked_post(live, "/v1/score", 5 * 1024 * 1024, chunk=65536)
    assert status == 413 and json.loads(body) == {"error": "payload_too_large"}


async def test_unit_413_has_no_connection_close_and_401_neither() -> None:
    sent, _ = await _run_asgi(
        MaxBodySizeMiddleware(_drain_app, max_bytes=5), {"headers": [(b"content-length", b"6")]}, []
    )
    assert b"connection" not in {k.lower() for k, _ in next(iter(sent))["headers"]}
    sent, _ = await _run_asgi(BearerAuthMiddleware(_drain_app, token=TOKEN), {"path": "/v1/score"}, [])
    hdrs = {k.lower(): v for k, v in sent[0]["headers"]}
    assert b"connection" not in hdrs and hdrs[b"www-authenticate"] == b"Bearer"


async def test_unit_fixed_length_exactly_at_cap_passes() -> None:
    mw = MaxBodySizeMiddleware(_drain_app, max_bytes=4)
    sent, _ = await _run_asgi(
        mw,
        {"headers": [(b"content-length", b"4")]},
        [{"type": "http.request", "body": b"abcd"}],
    )
    assert _status(sent) == 200 and _body(sent) == b"4"


def test_e2e_live_fixed_length_exactly_at_cap_not_413(live: str) -> None:
    r = httpx.post(
        live + "/v1/score",
        content=b"a" * LIMIT,
        headers={"Authorization": f"Bearer {TOKEN}"},
        timeout=30,
        trust_env=False,
    )
    assert r.status_code == 400  # read fully, then invalid JSON


@pytest.mark.parametrize("header", [b"bearer " + TOKEN.encode(), b"BEARER " + TOKEN.encode()])
async def test_unit_bearer_scheme_is_case_insensitive(header: bytes) -> None:
    mw = BearerAuthMiddleware(_drain_app, token=TOKEN)
    sent, _ = await _run_asgi(
        mw,
        {"path": "/v1/score", "headers": _auth_headers(header)},
        [{"type": "http.request", "body": b""}],
    )
    assert _status(sent) == 200


async def test_unit_bearer_multiple_authorization_headers_rejected() -> None:
    good = (b"authorization", b"Bearer " + TOKEN.encode())
    bad = (b"authorization", b"Bearer nope")
    mw = BearerAuthMiddleware(_drain_app, token=TOKEN)
    for headers in ([good, bad], [bad, good], [good, good]):
        sent, pulled = await _run_asgi(mw, {"path": "/v1/score", "headers": headers}, [])
        assert _status(sent) == 401 and pulled == 0


# --- B2: deny by default, route path = path minus root_path


@pytest.mark.parametrize(
    ("path", "root_path", "expected"),
    [
        ("/healthz", "", 200),
        ("/api/healthz", "/api", 200),
        ("/api/v1/score", "/api", 401),
        ("/api/v1/tokenize", "/api", 401),
        ("/v1/score", "/api", 401),
        ("/api/healthz", "", 401),
        ("/healthz/", "", 401),
        ("/healthz/x", "", 401),
        ("/v1/other", "", 401),
        ("/", "", 401),
        ("/sidecar/healthz", "/sidecar", 200),
        ("/sidecar/v1/score", "/sidecar", 401),
        ("//v1/score", "", 401),
    ],
)
async def test_unit_bearer_deny_by_default_with_root_path(
    path: str, root_path: str, expected: int
) -> None:
    mw = BearerAuthMiddleware(_drain_app, token=TOKEN)
    sent, _ = await _run_asgi(
        mw,
        {"path": path, "root_path": root_path, "method": "GET"},
        [{"type": "http.request", "body": b""}],
    )
    assert _status(sent) == expected


def test_unit_mount_and_root_path_cannot_bypass_auth(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", TOKEN)
    cfg = _cfg(art)
    inner = create_app(cfg, load_model(cfg))
    outer = Starlette(routes=[Mount("/sidecar", app=inner)])
    good = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(outer) as c:
        assert c.get("/sidecar/healthz").status_code == 200
        assert c.post("/sidecar/v1/score", json={"windows": ["hello"]}).status_code == 401
        assert c.post("/sidecar/v1/tokenize", json={"texts": ["hello"]}).status_code == 401
        assert c.post("/sidecar/v1/score", json={"windows": ["hello"]}, headers=good).status_code == 200
    with TestClient(inner, root_path="/api") as c2:
        assert c2.post("/v1/score", json={"windows": ["hello"]}).status_code == 401
        assert c2.post("/v1/score", json={"windows": ["hello"]}, headers=good).status_code == 200


# --- M2: token validation


@pytest.mark.parametrize("bad", [" ", "  \t", "abc\n", "a b", "tök", "=abc", "a=b", "\n"])
def test_unit_auth_token_rejects_non_b64token(bad: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", bad)
    with pytest.raises(ValueError):
        auth_token_from_env()
    with pytest.raises(ValueError):
        BearerAuthMiddleware(_drain_app, token=bad)


@pytest.mark.parametrize("good", ["abc" * 11, "A-b._~+/9" * 4, "d" * 27 + "abc==", "x" * 300, "y" * 32])
def test_unit_auth_token_accepts_b64token(good: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", good)
    assert auth_token_from_env() == good


@pytest.mark.parametrize("short", ["a", "abc", "x" * 31])
def test_unit_auth_token_under_32_chars_rejected_everywhere(
    short: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-3.2: the minimum lives in the shared validator (env path and ASGI path)."""
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", short)
    with pytest.raises(ValueError):
        auth_token_from_env()
    with pytest.raises(ValueError):
        BearerAuthMiddleware(_drain_app, token=short)


def test_unit_auth_token_empty_or_unset_disables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", "")
    assert auth_token_from_env() == ""
    monkeypatch.delenv("INGUARD_AUTH_TOKEN")
    assert auth_token_from_env() == ""
    assert BearerAuthMiddleware(_drain_app, token="").enabled is False


# --- minor 8: __main__ validates before load_model


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("INGUARD_AUTH_TOKEN", "bad token"),
        ("INGUARD_MAX_BODY_BYTES", "0"),
        ("INGUARD_MAX_BODY_BYTES", "abc"),
    ],
)
def test_unit_main_invalid_hardening_env_fails_before_model_load(
    name: str,
    value: str,
    art: SyntheticModelArtifacts,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import inguard.sidecar.model as model_mod

    def boom(*a: Any, **k: Any) -> None:
        raise AssertionError("load_model must not run before env validation")

    monkeypatch.setattr(model_mod, "load_model", boom)
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: None)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv(name, value)
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    line = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert line == {"event": "startup_failed", "error": "invalid_configuration"}


# --- minor 7 / 9


def test_unit_schema_lists_client_disconnected() -> None:
    assert validate_schema("sidecar-score", {"error": "client_disconnected"}, "error_response").ok


@pytest.mark.parametrize("route", ["/v1/tokenize", "/v1/score"])
async def test_unit_client_disconnect_during_body_is_logged_without_traceback(
    route: str,
    art: SyntheticModelArtifacts,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv("INGUARD_AUTH_TOKEN", raising=False)
    cfg = _cfg(art)
    app = create_app(cfg, load_model(cfg))
    caplog.set_level("INFO", logger="inguard.sidecar")
    sent, _ = await _run_asgi(app, {"path": route, "headers": [], "query_string": b""}, [])
    assert all(r.exc_info is None for r in caplog.records)
    events = [json.loads(r.getMessage()) for r in caplog.records if r.getMessage().startswith("{")]
    assert any(e.get("reason") == "client_disconnected" for e in events)
    starts = [m for m in sent if m["type"] == "http.response.start"]
    assert [m["status"] for m in starts] == [499]


# ------------------------------------------------------------------ readiness rule (AC-11.11)


@contextlib.contextmanager
def _foreign_server(
    payload: bytes, *, status: int = 200, drip_s: float = 0.0, drip: str = "body"
) -> Iterator[str]:
    """A loopback HTTP server on a free port answering every GET with `payload`.

    `drip_s > 0` streams one byte at a time with that pause (a slow foreign server): the body, or
    with `drip="headers"` the status line and headers (the body then follows at once).
    """
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            head = (
                f"HTTP/1.0 {status} X\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(payload)}\r\nX-Pad: {'x' * 200}\r\n\r\n"
            ).encode()
            try:
                if drip_s > 0 and drip == "headers":
                    for i in range(len(head)):
                        self.wfile.write(head[i : i + 1])
                        self.wfile.flush()
                        time.sleep(drip_s)
                    self.wfile.write(payload)
                elif drip_s > 0:
                    self.wfile.write(head)
                    for i in range(len(payload)):
                        self.wfile.write(payload[i : i + 1])
                        self.wfile.flush()
                        time.sleep(drip_s)
                else:
                    self.wfile.write(head + payload)
            except OSError:
                pass

        def log_message(self, *a: object) -> None:
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()


def test_unit_foreign_healthz_is_not_ready(art: SyntheticModelArtifacts) -> None:
    """TC-UNIT-04 (AC-11.11): status 200 AND exact digest; every other answer is not ready."""
    good = art.model_sha256
    flipped = good[:-1] + ("0" if good[-1] != "0" else "1")
    cases: list[tuple[str, bytes, int]] = [
        ("empty object", b"{}", 200),
        ("wrong digest", json.dumps({"model_sha256": "b" * 64}).encode(), 200),
        ("not json", b"not json", 200),
        ("array", b"[]", 200),
        ("null", b"null", 200),
        ("503 with the right digest", json.dumps({"model_sha256": good}).encode(), 503),
        ("last hex char changed", json.dumps({"model_sha256": flipped}).encode(), 200),
        ("uppercase digest", json.dumps({"model_sha256": good.upper()}).encode(), 200),
        ("8-char prefix only", json.dumps({"model_sha256": good[:8]}).encode(), 200),
        ("oversized body", json.dumps({"model_sha256": good, "pad": "x" * 8192}).encode(), 200),
    ]
    for name, payload, status in cases:
        with _foreign_server(payload, status=status) as url:
            assert wait_ready(url, good, timeout_s=0.6) is False, name
    with _foreign_server(json.dumps({"status": "ok", "model_sha256": good}).encode()) as url:
        assert wait_ready(url, good, timeout_s=30) is True


def test_unit_ready_requires_a_valid_expected_digest() -> None:
    """A missing or malformed expected digest must raise, never accept `{}`."""
    with _foreign_server(b"{}") as url:
        for bad in (None, "", "ab", "A" * 64, "g" * 64):
            with pytest.raises(ValueError):
                wait_ready(url, bad, timeout_s=0.3)  # type: ignore[arg-type]


@pytest.mark.parametrize("phase", ["headers", "body"])
def test_unit_ready_wait_is_bounded_against_a_dripping_server(
    art: SyntheticModelArtifacts, phase: str
) -> None:
    """A foreign status line/headers (or body) dripped one byte per 0.3 s must not hold the wait
    past its timeout: the whole exchange is bounded, not each read."""
    import threading

    payload = json.dumps({"model_sha256": art.model_sha256, "pad": "x" * 200}).encode()
    out: list[bool] = []
    with _foreign_server(payload, drip_s=0.3, drip=phase) as url:
        t = threading.Thread(
            target=lambda: out.append(wait_ready(url, art.model_sha256, timeout_s=1.0)),
            daemon=True,
        )
        t.start()
        t.join(timeout=15)  # hang guard: the bound itself is timeout_s plus one attempt (~3 s)
        assert not t.is_alive(), f"wait_ready hung on a foreign server dripping its {phase}"
    assert out == [False]


def test_unit_twin_with_right_digest_but_foreign_log_is_not_ready(
    art: SyntheticModelArtifacts, tmp_path: Path
) -> None:
    """MINOR-5: a second sidecar on the same fixture answers the right digest on our port; our
    child's own log must also hold its `Uvicorn running on <url>` line."""
    payload = json.dumps({"status": "ok", "model_sha256": art.model_sha256}).encode()
    log = tmp_path / "child.log"
    log.write_text("INFO: Waiting for application startup.\n")
    with _foreign_server(payload) as url:
        assert wait_ready(url, art.model_sha256, timeout_s=0.6, log_path=log) is False
        port = int(url.rsplit(":", 1)[1])
        log.write_text(f"INFO: Uvicorn running on http://127.0.0.1:{port + 1} (Press CTRL+C)\n")
        assert wait_ready(url, art.model_sha256, timeout_s=0.6, log_path=log) is False
        log.write_text(f"INFO: Uvicorn running on http://127.0.0.1:{port} (Press CTRL+C)\n")
        assert wait_ready(url, art.model_sha256, timeout_s=30, log_path=log) is True


def test_unit_spawn_ready_does_not_accept_a_twin_on_its_port(
    art: SyntheticModelArtifacts, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MINOR-B: `_spawn_ready` passes the child's log to the readiness rule. A twin answers the
    right digest on the picked port while the stand-in child (alive, never binds) never logs
    `Uvicorn running on`, so the start must fail."""
    payload = json.dumps({"status": "ok", "model_sha256": art.model_sha256}).encode()
    real_popen = subprocess.Popen
    started: list[subprocess.Popen[bytes]] = []

    def stand_in(cmd: list[str], **kw: Any) -> subprocess.Popen[bytes]:
        proc = real_popen([sys.executable, "-c", "import time; time.sleep(2)"], **kw)
        started.append(proc)
        return proc

    with _foreign_server(payload) as url:
        port = int(url.rsplit(":", 1)[1])
        monkeypatch.setattr(sys.modules[__name__], "_free_port", lambda: port)
        monkeypatch.setattr(subprocess, "Popen", stand_in)
        with pytest.raises(RuntimeError, match="sidecar did not start"):
            _spawn_ready(art, tmp_path, {})
    assert started and all(p.poll() is not None for p in started)
