"""Pure ASGI hardening middlewares for `inguard.sidecar` (Task 001-23).

`BearerAuthMiddleware` (optional constant-time bearer auth on the scoring routes) must be the
*outer* layer so unauthenticated clients never make the server read a request body;
`MaxBodySizeMiddleware` (streaming `413` cap) sits inside it. Neither logs request text.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, MutableMapping
import hashlib
import hmac
import json
import logging
import os
import re
from typing import Any

from inguard.sidecar.endpoints import log_event

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

DEFAULT_MAX_BODY_BYTES = 2097152
OPEN_PATH = "/healthz"
MIN_AUTH_TOKEN_LENGTH = 32  # shortest accepted non-empty INGUARD_AUTH_TOKEN (rule C-9)
_B64TOKEN = re.compile(r"[A-Za-z0-9\-._~+/]+=*")  # RFC 6750 b64token


def _json_response_messages(
    status: int, code: str, extra_headers: tuple[tuple[bytes, bytes], ...] = ()
) -> tuple[Message, Message]:
    body = json.dumps({"error": code}).encode("ascii")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
        *extra_headers,
    ]
    return (
        {"type": "http.response.start", "status": status, "headers": headers},
        {"type": "http.response.body", "body": body},
    )


async def _respond(
    send: Send, status: int, code: str, extra_headers: tuple[tuple[bytes, bytes], ...] = ()
) -> None:
    start, body = _json_response_messages(status, code, extra_headers)
    await send(start)
    await send(body)


def max_body_bytes_from_env() -> int:
    """Return `INGUARD_MAX_BODY_BYTES` (default `2097152`); `ValueError` if not an int >= 1."""
    raw = os.environ.get("INGUARD_MAX_BODY_BYTES")
    value = DEFAULT_MAX_BODY_BYTES if raw is None else int(raw)
    if value < 1:
        raise ValueError("INGUARD_MAX_BODY_BYTES must be >= 1")
    return value


def auth_token_from_env() -> str:
    """Return `INGUARD_AUTH_TOKEN` (empty string = auth disabled).

    Raises:
        ValueError: A non-empty value is not an RFC 6750 `b64token` (e.g. whitespace, newline,
            non-ASCII), which no `Authorization` header could ever match, or is shorter than
            `MIN_AUTH_TOKEN_LENGTH` (32) characters.
    """
    return _validated_token(os.environ.get("INGUARD_AUTH_TOKEN", ""))


def _validated_token(token: str) -> str:
    if token != "" and _B64TOKEN.fullmatch(token) is None:
        raise ValueError("INGUARD_AUTH_TOKEN must match RFC 6750 b64token")
    if token != "" and len(token) < MIN_AUTH_TOKEN_LENGTH:
        raise ValueError(f"INGUARD_AUTH_TOKEN must have at least {MIN_AUTH_TOKEN_LENGTH} characters")
    return token


def _route_path(scope: Scope) -> str:
    """Path relative to `root_path` (same rule as Starlette's `get_route_path`)."""
    path: str = scope.get("path", "")
    root_path: str = scope.get("root_path", "")
    if not root_path or not path.startswith(root_path):
        return path
    if path == root_path:
        return ""
    if path[len(root_path)] == "/":
        return path[len(root_path) :]
    return path


class _BodyTooLarge(Exception):
    """Raised from the wrapped `receive` once the body exceeds the cap."""


class MaxBodySizeMiddleware:
    """Reject request bodies larger than `INGUARD_MAX_BODY_BYTES` with `413 payload_too_large`.

    A `Content-Length` over the cap is rejected before any body is read; otherwise bytes are
    counted per `http.request` chunk and the request is aborted as soon as the total exceeds the
    cap (so a chunked upload is never buffered beyond `max_bytes`). Messages after the final
    body chunk are delegated untouched, so a fully read request is never seen as disconnected.
    """

    def __init__(self, app: ASGIApp, max_bytes: int | None = None) -> None:
        if max_bytes is None:
            max_bytes = max_body_bytes_from_env()
        if max_bytes < 1:
            raise ValueError("INGUARD_MAX_BODY_BYTES must be >= 1")
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", ()):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    break  # malformed: the byte counter below still enforces the cap
                if declared > self.max_bytes:
                    await self._reject(send)
                    return
                break

        received = 0

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge
            return message

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except _BodyTooLarge:
            if response_started:
                raise
            await self._reject(send)

    async def _reject(self, send: Send) -> None:
        log_event("body_too_large", level=logging.WARNING, status=413, limit=self.max_bytes)
        # No `Connection: close`: uvicorn discards the unread rest, so the client still gets the 413
        # (closing with unread data would RST the socket and lose the response).
        await _respond(send, 413, "payload_too_large")


class BearerAuthMiddleware:
    """Require `Authorization: Bearer <token>` on every route except exactly `/healthz`.

    Active only when the token (`INGUARD_AUTH_TOKEN` by default) is non-empty; the token must be
    an RFC 6750 `b64token` of at least `MIN_AUTH_TOKEN_LENGTH` (32) characters (`ValueError`
    otherwise). Deny by default: the route path is the ASGI
    `path` minus `root_path` (so `Mount`/`--root-path` deployments cannot bypass auth), and only
    `/healthz` stays open. The scheme match is case-insensitive and requires exactly one space
    before the token; more than one `Authorization` header is rejected. Comparison is
    `hmac.compare_digest` over SHA-256 digests of both sides, so timing is independent of the
    candidate's length. A `401` carries `WWW-Authenticate: Bearer` and never `Connection: close`.
    """

    def __init__(self, app: ASGIApp, token: str | None = None) -> None:
        token = auth_token_from_env() if token is None else _validated_token(token)
        self.app = app
        self.enabled = token != ""
        self._digest = hashlib.sha256(token.encode("ascii")).digest()

    def _check(self, header: bytes | None) -> bool:
        """Return True when `header` is `Bearer <token>` with the configured token."""
        candidate = b""
        scheme_ok = False
        if header is not None:
            scheme, sep, rest = header.partition(b" ")
            scheme_ok = sep == b" " and scheme.lower() == b"bearer"
            candidate = rest if scheme_ok else b""
        digest_ok = hmac.compare_digest(hashlib.sha256(candidate).digest(), self._digest)
        return scheme_ok and digest_ok

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self.enabled or scope["type"] != "http" or _route_path(scope) == OPEN_PATH:
            await self.app(scope, receive, send)
            return
        values = [bytes(v) for k, v in scope.get("headers", ()) if k == b"authorization"]
        header = values[0] if len(values) == 1 else None
        if not self._check(header):
            log_event("unauthorized", level=logging.WARNING, status=401)
            await _respond(send, 401, "unauthorized", ((b"www-authenticate", b"Bearer"),))
            return
        await self.app(scope, receive, send)


__all__ = [
    "DEFAULT_MAX_BODY_BYTES",
    "BearerAuthMiddleware",
    "MaxBodySizeMiddleware",
    "auth_token_from_env",
    "max_body_bytes_from_env",
]
