"""Readiness rule for a live loopback sidecar spawned by a test (Task 002-23, AC-11.11).

`/healthz` counts only when (1) the status is 200, (2) the body is a JSON object of at most
`MAX_BODY` bytes (headers at most `MAX_HEADERS`) whose `model_sha256` equals the fixture model
digest exactly, and (3) when a log is given, the child's own log holds
`Uvicorn running on http://127.0.0.1:<port>`: a second sidecar on the same deterministic fixture
(another worktree that won the port race) answers with the right digest but is not our child.
Every attempt is bounded in total (not per operation) from connect to the last body byte, so a
foreign server that drips the status line, the headers or the body cannot hold the wait past
`timeout_s` plus one attempt.
"""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
import re
import socket
import time
from urllib.parse import urlsplit

MAX_BODY = 4096
MAX_HEADERS = 8192
_HEX64 = re.compile(r"[0-9a-f]{64}")


def healthz_ok(url: str, model_sha256: str, *, attempt_s: float = 2.0) -> bool:
    """One `/healthz` probe bounded in total by `attempt_s`: 200, small JSON object, exact digest.

    A raw loopback socket whose `settimeout` is the time left before every `recv`, so a foreign
    server that drips the status line, the headers or the body cannot hold the probe past the
    deadline. Status line, headers and body together are capped (`MAX_HEADERS` + `MAX_BODY`).
    """
    parts = urlsplit(url)
    if parts.hostname is None or parts.port is None:
        return False
    deadline = time.monotonic() + attempt_s
    request = (
        f"GET /healthz HTTP/1.0\r\nHost: {parts.hostname}:{parts.port}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")
    raw = b""
    try:
        with socket.create_connection(
            (parts.hostname, parts.port), timeout=max(0.01, attempt_s)
        ) as sock:
            sock.sendall(request)
            while len(raw) <= MAX_HEADERS + MAX_BODY:
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                sock.settimeout(left)
                chunk = sock.recv(4096)
                if not chunk:
                    break
                raw += chunk
            else:
                return False
    except OSError:  # includes timeouts
        return False
    head, sep, body = raw.partition(b"\r\n\r\n")
    if not sep or len(head) > MAX_HEADERS or len(body) > MAX_BODY:
        return False
    status_line = head.split(b"\r\n", 1)[0].split()
    if len(status_line) < 2 or status_line[1] != b"200":
        return False
    try:
        data = json.loads(body)
    except ValueError:
        return False
    return isinstance(data, dict) and data.get("model_sha256") == model_sha256


def log_has_listen_line(log_path: Path, port: int) -> bool:
    text = log_path.read_text(encoding="utf-8", errors="replace")
    return f"Uvicorn running on http://127.0.0.1:{port}" in text


def wait_ready(
    url: str,
    model_sha256: str,
    *,
    timeout_s: float,
    alive: Callable[[], bool] = lambda: True,
    log_path: Path | None = None,
) -> bool:
    """True once the rule above holds with `alive()`; False after `timeout_s` or when it turns false."""
    if not isinstance(model_sha256, str) or not _HEX64.fullmatch(model_sha256):
        raise ValueError("expected model digest must be 64 lowercase hex characters")
    port = urlsplit(url).port
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline and alive():
        own = log_path is None or (port is not None and log_has_listen_line(log_path, port))
        if own and healthz_ok(url, model_sha256) and alive():
            return True
        time.sleep(0.1)
    return False
