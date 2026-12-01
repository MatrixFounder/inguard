"""Token-bounded windowing, offline/sidecar tokenizers, and the HTTP classifier client.

`windows` packs `"\\n"`-joined units up to `max_tokens` with strict forward progress, splits giant
units through `Tokenizer.split_to_token_chunks` (reserving `special_token_overhead`, cutting only
at code-point boundaries) and recounts every assembled window. The HTTP clients allow only
`http:`/`https:`, reject URLs with userinfo at construction (rule C-10 S3), never follow redirects (`follow_redirects=False`), and
treat every non-`200` (including `3xx`) as an error. Imports nothing from `inguard.core`.
"""

from __future__ import annotations

import asyncio
import bisect
import json
import math
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, TypeVar
from urllib.parse import urlsplit

import httpx

from inguard._loopback import URL_BAD_CHARS, classify_detector_url
from inguard._schemas import validate_schema
from inguard.detectors._options import (
    check_expected_model_sha256,
    check_max_batch,
    check_max_body_bytes,
    check_max_tokens,
    check_model,
    check_revision,
    check_timeout_ms,
    exact_str,
)
from inguard.detectors.types import (
    DetectOptions,
    DetectorError,
    DetectResult,
    Doc,
    ErrorCode,
    Finding,
    TokenChunk,
    TokenCountBatchResult,
    Tokenizer,
    TokenizerError,
    Window,
    WindowMeta,
)

_DEFAULT_TOKENIZE_BATCH = 256
_DEFAULT_SCORE_BATCH = 128
_DEFAULT_MAX_TOKENS = 1024
_OFFLINE_OVERHEAD = 2
_MAX_SHRINK_ITERATIONS = 256
_DEFAULT_MAX_BODY_BYTES = 2_000_000
_BODY_SLACK = 64
_RECOUNT_SLICE = 32

_Offset = tuple[int, int]


@dataclass(frozen=True)
class WindowsOptions:
    """Configuration for token-bounded `windows` slicing."""

    tokenizer: Tokenizer
    max_tokens: int
    overlap_tokens: int
    timeout_s: float | None = None


# ---------------------------------------------------------------------------
# Token chunking from content-token offsets
# ---------------------------------------------------------------------------


def _is_nonneg_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _chunk_by_offsets(
    text: str,
    offsets: Sequence[_Offset],
    max_tokens: int,
    overlap_tokens: int,
) -> tuple[TokenChunk, ...]:
    """Split `text` into chunks of at most `max_tokens` content tokens with overlap.

    Tokens with overlapping code-point offsets (byte-level BPE: one emoji -> several tokens with
    the same `[cp, cp + 1]`) merge into indivisible atoms, so cuts land only on code-point
    boundaries. Chunks tile the text (gap characters belong to the preceding chunk), never drop
    characters, duplicate only through the intended overlap, and start/end strictly after the
    previous chunk. An atom larger than `max_tokens` forms its own oversized chunk.
    """
    length = len(text)
    if length == 0:
        return ()
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise TokenizerError("tokenizer_error", "max_tokens must be a positive integer")
    if isinstance(overlap_tokens, bool) or not isinstance(overlap_tokens, int) or overlap_tokens < 0:
        raise TokenizerError("tokenizer_error", "overlap_tokens must be a non-negative integer")
    budget = max_tokens
    overlap = min(overlap_tokens, budget - 1)

    starts: list[int] = []
    ends: list[int] = []
    counts: list[int] = []
    pending = 0
    for f, t in offsets:
        if starts and (f < ends[-1] or t <= f):
            starts[-1] = min(starts[-1], f)
            ends[-1] = max(ends[-1], t)
            counts[-1] += 1
        elif t <= f:
            pending += 1
        else:
            starts.append(f)
            ends.append(t)
            counts.append(1 + pending)
            pending = 0
    atoms = len(starts)
    if atoms == 0:
        return (TokenChunk(text=text, char_from=0, char_to=length, tokens=len(offsets)),)
    prefix = [0]
    for c in counts:
        prefix.append(prefix[-1] + c)

    def total(a: int, b: int) -> int:
        return prefix[b + 1] - prefix[a]

    chunks: list[TokenChunk] = []
    p = 0
    while True:
        q = p
        while q + 1 < atoms and total(p, q + 1) <= budget:
            q += 1
        char_from = 0 if not chunks else starts[p]
        char_to = length if q == atoms - 1 else starts[q + 1]
        chunks.append(
            TokenChunk(
                text=text[char_from:char_to],
                char_from=char_from,
                char_to=char_to,
                tokens=total(p, q),
            )
        )
        if q == atoms - 1:
            return tuple(chunks)
        nxt = q + 1
        for c in range(p + 1, q + 1):
            if total(c, q) <= overlap and total(c, q + 1) <= budget:
                nxt = c
                break
        p = nxt


# ---------------------------------------------------------------------------
# Offline tokenizer
# ---------------------------------------------------------------------------


# Static code-point range tables shared verbatim with the TS implementation (no Unicode
# property lookups, so classes are identical across Unicode versions).
_WORD_RANGES: tuple[tuple[int, int], ...] = (
    (0x30, 0x39), (0x41, 0x5A), (0x5F, 0x5F), (0x61, 0x7A), (0xAA, 0xAA), (0xB5, 0xB5),
    (0xBA, 0xBA), (0xC0, 0xD6), (0xD8, 0xF6), (0xF8, 0x2C1), (0x300, 0x36F), (0x370, 0x3FF),
    (0x400, 0x52F), (0x531, 0x556), (0x561, 0x587), (0x5D0, 0x5EA), (0x620, 0x64A),
    (0x64B, 0x669), (0x671, 0x6D3), (0x900, 0x97F), (0xE01, 0xE3A), (0xE40, 0xE4E),
    (0x1E00, 0x1FFF), (0x3041, 0x3096), (0x30A1, 0x30FA), (0x3400, 0x4DBF), (0x4E00, 0x9FFF),
    (0xAC00, 0xD7A3), (0xFF10, 0xFF19), (0xFF21, 0xFF3A), (0xFF41, 0xFF5A),
)  # fmt: skip
_SPACE_RANGES: tuple[tuple[int, int], ...] = (
    (0x09, 0x0D), (0x20, 0x20), (0xA0, 0xA0), (0x1680, 0x1680), (0x2000, 0x200A),
    (0x2028, 0x2029), (0x202F, 0x202F), (0x205F, 0x205F), (0x3000, 0x3000),
)  # fmt: skip
_WORD_STARTS = [lo for lo, _ in _WORD_RANGES]
_SPACE_STARTS = [lo for lo, _ in _SPACE_RANGES]


def _in_ranges(cp: int, starts: list[int], ranges: tuple[tuple[int, int], ...]) -> bool:
    k = bisect.bisect_right(starts, cp) - 1
    return k >= 0 and cp <= ranges[k][1]


def _is_word_char(ch: str) -> bool:
    return _in_ranges(ord(ch), _WORD_STARTS, _WORD_RANGES)


def _is_space_char(ch: str) -> bool:
    return _in_ranges(ord(ch), _SPACE_STARTS, _SPACE_RANGES)


def _offline_offsets(text: str) -> list[_Offset]:
    out: list[_Offset] = []
    start = -1
    for cp, ch in enumerate(text):
        if _is_word_char(ch):
            if start < 0:
                start = cp
            continue
        if start >= 0:
            out.append((start, cp))
            start = -1
        if not _is_space_char(ch):
            out.append((cp, cp + 1))
    if start >= 0:
        out.append((start, len(text)))
    return out


class OfflineTokenizer:
    """Deterministic Unicode-word tokenizer (`special_token_overhead = 2`).

    Tokens are maximal runs of word characters plus one token per other non-space code point;
    word and space classes come from a static range table identical to the TS implementation.
    """

    async def count_tokens_batch(
        self,
        texts: Sequence[str],
        timeout_s: float | None = None,
    ) -> TokenCountBatchResult:
        """Count tokens (content tokens + 2 special tokens) for each text."""
        del timeout_s
        return TokenCountBatchResult(
            counts=tuple(len(_offline_offsets(t)) + _OFFLINE_OVERHEAD for t in texts),
            special_token_overhead=_OFFLINE_OVERHEAD,
        )

    async def split_to_token_chunks(
        self,
        text: str,
        max_tokens: int,
        overlap_tokens: int,
        timeout_s: float | None = None,
    ) -> tuple[TokenChunk, ...]:
        """Split `text` into chunks of at most `max_tokens` content tokens."""
        del timeout_s
        return _chunk_by_offsets(text, _offline_offsets(text), max_tokens, overlap_tokens)


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------


_URL_RE = re.compile(r"^(https?)://(?:[^/?#\\@]*@)?([^/?#\\@]+)(?:[/?#].*)?\Z", re.I | re.S)
_B64TOKEN_RE = re.compile(r"[A-Za-z0-9\-._~+/]+=*")  # matched with `fullmatch`: a trailing line feed is rejected


def _resolve_endpoint(base: str, path: str) -> str | None:
    """Endpoint URL with userinfo/query/fragment stripped, or `None` for unsafe/invalid URLs.

    Rejects non-`http(s)`, backslashes, whitespace/control characters, an empty host, and a
    leftover `@` in the authority.
    """
    if not isinstance(base, str) or URL_BAD_CHARS.search(base) or "\\" in base or not _URL_RE.match(base):
        return None
    try:
        parts = urlsplit(base)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    if ":" in host:
        host = f"[{host}]"
    netloc = host if port is None else f"{host}:{port}"
    return f"{parts.scheme}://{netloc}{parts.path.rstrip('/')}{path}"


def _exact_url(url: object) -> str:
    if not issubclass(type(url), str):
        raise ValueError("url is not an allowed detector URL (rule C-10)")
    return exact_str(url)  # type: ignore[arg-type]


def _check_client_url(url: str, allow_insecure_http: object, path: str) -> str:
    """Construction-time URL rule (C-10): a defect raises `ValueError`; returns the endpoint."""
    if classify_detector_url(url, allow_insecure_http=allow_insecure_http) == "rejected":
        raise ValueError("url is not an allowed detector URL (rule C-10)")
    endpoint = _resolve_endpoint(url, path)
    if endpoint is None:
        raise ValueError("url is not an allowed detector URL (rule C-10)")
    return endpoint


def _check_auth_token(token: object) -> str | None:
    """`None` or `""` mean absent; otherwise an RFC 6750 `b64token`, stored as an exact `str` copy."""
    if token is None:
        return None
    if not issubclass(type(token), str):
        raise ValueError("auth_token must match RFC 6750 b64token")
    plain = exact_str(token)  # type: ignore[arg-type]
    if plain == "":
        return None
    if not _B64TOKEN_RE.fullmatch(plain):
        raise ValueError("auth_token must match RFC 6750 b64token")
    return plain


def _seconds(timeout_ms: object) -> float:
    try:
        return float(timeout_ms) / 1000.0  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return math.nan


@dataclass(frozen=True)
class _Failure:
    kind: Literal["timeout", "network", "body", "status"]
    status: int = 0
    error: str | None = None


@dataclass(frozen=True)
class _Ok:
    body: Any


def _item_size(text: str) -> int:
    return len(json.dumps(text, ensure_ascii=False).encode("utf-8")) + 1


def _plan_batches(
    items: Sequence[str], max_batch: int, max_body_bytes: int
) -> list[tuple[int, int]] | Literal["oversize", "encode"]:
    """Index ranges bounded by count and serialized UTF-8 body size."""
    ranges: list[tuple[int, int]] = []
    start = 0
    size = _BODY_SLACK
    for i, item in enumerate(items):
        try:
            sz = _item_size(item)
        except (UnicodeEncodeError, TypeError):
            return "encode"
        if _BODY_SLACK + sz > max_body_bytes:
            return "oversize"
        if i > start and (i - start >= max_batch or size + sz > max_body_bytes):
            ranges.append((start, i))
            start = i
            size = _BODY_SLACK
        size += sz
    if items:
        ranges.append((start, len(items)))
    return ranges


async def _post_json(
    href: str,
    payload: Any,
    timeout_s: float,
    auth_token: str | None,
) -> _Ok | _Failure:
    if not math.isfinite(timeout_s):
        return _Failure("timeout")
    headers = {"content-type": "application/json"}
    if auth_token:
        headers["authorization"] = f"Bearer {auth_token}"
    timeout_s = max(timeout_s, 0.001)
    try:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    except (UnicodeEncodeError, TypeError, ValueError):
        return _Failure("network")
    try:
        async with asyncio.timeout(timeout_s):
            async with httpx.AsyncClient(
                follow_redirects=False, timeout=timeout_s, trust_env=False
            ) as client:
                resp = await client.post(href, content=content, headers=headers)
        if resp.status_code != 200:
            error: str | None = None
            if resp.status_code == 400:
                try:
                    parsed = json.loads(resp.content)
                    if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                        error = parsed["error"]
                except (ValueError, RecursionError):
                    pass
            return _Failure("status", resp.status_code, error)
        try:
            return _Ok(json.loads(resp.content))
        except (ValueError, RecursionError):
            return _Failure("body")
    except (TimeoutError, httpx.TimeoutException):
        return _Failure("timeout")
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError):
        return _Failure("network")


_C = TypeVar("_C", bound=str)


def _map_status(status: int, error: str | None, other: _C) -> _C | str:
    if status == 401:
        return "sidecar_401"
    if status == 413:
        return "sidecar_413"
    if status >= 500:
        return "sidecar_5xx"
    if status == 400 and error == "window_exceeds_max_tokens":
        return "window_exceeds_max_tokens"
    return other


def _effective_timeout(timeout_ms: object, timeout_s: float | None) -> float:
    base = _seconds(timeout_ms)
    if timeout_s is None:
        return base
    try:
        extra = float(timeout_s)
    except (TypeError, ValueError, OverflowError):
        return math.nan
    return min(base, extra) if math.isfinite(base) and math.isfinite(extra) else math.nan


# ---------------------------------------------------------------------------
# Sidecar tokenizer
# ---------------------------------------------------------------------------


class SidecarTokenizer:
    """HTTP tokenizer calling `POST /v1/tokenize` on `inguard.sidecar`.

    Failures raise `TokenizerError` (`tokenizer_error`, `tokenizer_timeout`, `sidecar_401`,
    `sidecar_413`, `sidecar_5xx`, `window_exceeds_max_tokens`). A static URL defect, or a remote
    `http:` URL without `allow_insecure_http=True`, raises `ValueError` at construction (rule
    C-10); a response whose `model_sha256` differs from `expected_model_sha256` raises
    `tokenizer_error`. Batches are bounded by `max_batch` texts and
    `max_body_bytes` of serialized UTF-8; a single text over the byte budget raises
    `sidecar_413` without a request.

    Keyword-only `allow_insecure_http` (rule C-10 opt-in for a remote `http:` URL; only `True`
    waives, any non-boolean value other than `None` is a `ValueError`) and `expected_model_sha256` (64
    lowercase hex) are validated at construction and stored read-only.

    Raises:
        ValueError: At construction, for a URL rejected by rule C-10 (static defect, or remote
            `http:` without `allow_insecure_http=True`), a non-boolean `allow_insecure_http`, an
            `expected_model_sha256` that is not 64 lowercase hex, an `auth_token` that is not an
            RFC 6750 `b64token` (a trailing line feed is rejected), a `timeout_ms` that is not a positive
            integer of at most `2**31 - 1` (default 5000; `None` is rejected), or a `max_batch` /
            `max_body_bytes` that is not a positive safe integer (an `int` from 1 to `2**53 - 1`; `None` is
            rejected). A non-`str` `url` is rejected; `url` is stored as an exact `str` copy.
    """

    def __init__(
        self,
        url: str,
        timeout_ms: int = 5000,
        auth_token: str | None = None,
        max_batch: int = _DEFAULT_TOKENIZE_BATCH,
        max_body_bytes: int = _DEFAULT_MAX_BODY_BYTES,
        *,
        allow_insecure_http: bool | None = False,
        expected_model_sha256: str | None = None,
    ) -> None:
        url = _exact_url(url)  # exact `str` copy: a `str` subclass cannot lie about `len` or `find` (rule C-11)
        self.url = url
        self.timeout_ms = check_timeout_ms(timeout_ms)  # exact `int` copy (rule C-11)
        # Stored privately (no post-construction bypass), validated below (rule C-10).
        self._allow_insecure_http = allow_insecure_http
        self._expected_model_sha256 = expected_model_sha256
        check_expected_model_sha256(expected_model_sha256)
        self.auth_token = _check_auth_token(auth_token)
        self.max_batch = check_max_batch(max_batch)
        self.max_body_bytes = check_max_body_bytes(max_body_bytes)
        self._endpoint: str | None = _check_client_url(url, allow_insecure_http, "/v1/tokenize")

    @property
    def allow_insecure_http(self) -> bool | None:
        """Opt-in for a remote `http:` URL (rule C-10); read-only."""
        return self._allow_insecure_http

    @property
    def expected_model_sha256(self) -> str | None:
        """Expected 64-lowercase-hex model digest (rule C-10); read-only."""
        return self._expected_model_sha256

    def _plan(self, texts: Sequence[str]) -> list[tuple[int, int]]:
        plan = _plan_batches(texts, self.max_batch, self.max_body_bytes)
        if plan == "oversize":
            raise TokenizerError("sidecar_413", "text exceeds max_body_bytes")
        if plan == "encode":
            raise TokenizerError("tokenizer_error", "text is not encodable as UTF-8")
        return plan

    async def _call(
        self,
        texts: Sequence[str],
        want_offsets: bool,
        timeout_s: float | None,
        pin: list[str],
    ) -> tuple[list[int], int, list[list[list[int]]] | None]:
        if self._endpoint is None:
            raise TokenizerError("tokenizer_error", "sidecar url must be a valid http(s) URL")
        payload: dict[str, Any] = {"texts": list(texts)}
        if want_offsets:
            payload["return_offsets"] = True
        r = await _post_json(
            self._endpoint,
            payload,
            _effective_timeout(self.timeout_ms, timeout_s),
            self.auth_token,
        )
        if isinstance(r, _Failure):
            if r.kind == "timeout":
                raise TokenizerError("tokenizer_timeout")
            if r.kind == "status":
                code = _map_status(r.status, r.error, "tokenizer_error")
                raise TokenizerError(code)  # type: ignore[arg-type]
            raise TokenizerError("tokenizer_error", f"sidecar {r.kind} failure")

        def bad(why: str) -> TokenizerError:
            return TokenizerError("tokenizer_error", f"invalid tokenize response: {why}")

        if not validate_schema("sidecar-score", r.body, "tokenize_response").ok:
            raise bad("schema")
        body = r.body
        counts: list[int] = body["counts"]
        overhead: int = body["special_token_overhead"]
        if len(counts) != len(texts):
            raise bad("counts length")
        if self._expected_model_sha256 is not None and self._expected_model_sha256 != body["model_sha256"]:
            raise bad("model_sha256 differs from expected_model_sha256")
        if pin and pin[0] != body["model_sha256"]:
            raise bad("model_sha256 changed")
        pin[:] = [body["model_sha256"]]
        if not want_offsets:
            return counts, overhead, None
        offsets = body.get("offsets")
        if offsets is None or len(offsets) != len(texts):
            raise bad("offsets length")
        for text, per, count in zip(texts, offsets, counts, strict=True):
            if len(per) != count - overhead:
                raise bad("offsets/count mismatch")
            for f, t in per:
                if f > t or t > len(text):
                    raise bad("offset out of range")
        return counts, overhead, offsets

    async def count_tokens_batch(
        self,
        texts: Sequence[str],
        timeout_s: float | None = None,
    ) -> TokenCountBatchResult:
        """Count tokens (with special tokens) via `/v1/tokenize`, batched by count and bytes."""
        plan = self._plan(texts) or [(0, 0)]
        counts: list[int] = []
        overhead: int | None = None
        pin: list[str] = []
        for lo, hi in plan:
            batch = list(texts[lo:hi]) if texts else [""]
            got, oh, _ = await self._call(batch, False, timeout_s, pin)
            if overhead is not None and overhead != oh:
                raise TokenizerError("tokenizer_error", "special_token_overhead changed")
            overhead = oh
            if texts:
                counts.extend(got)
        return TokenCountBatchResult(counts=tuple(counts), special_token_overhead=overhead or 0)

    async def split_to_token_chunks(
        self,
        text: str,
        max_tokens: int,
        overlap_tokens: int,
        timeout_s: float | None = None,
    ) -> tuple[TokenChunk, ...]:
        """Split `text` using `/v1/tokenize` with `return_offsets: true` (code-point offsets)."""
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise TokenizerError("tokenizer_error", "max_tokens must be >= 1")
        self._plan([text])
        _, _, offsets = await self._call([text], True, timeout_s, [])
        assert offsets is not None
        pairs = [(int(f), int(t)) for f, t in offsets[0]]
        return _chunk_by_offsets(text, pairs, max_tokens, overlap_tokens)


# ---------------------------------------------------------------------------
# windows()
# ---------------------------------------------------------------------------


async def _count_checked(
    tokenizer: Tokenizer, texts: Sequence[str], timeout_s: float | None
) -> tuple[tuple[int, ...], int]:
    try:
        res = await tokenizer.count_tokens_batch(texts, timeout_s)
        counts = tuple(res.counts)
        overhead = res.special_token_overhead
    except TokenizerError:
        raise
    except Exception as exc:
        raise TokenizerError("tokenizer_error", f"tokenizer failed: {type(exc).__name__}") from exc
    if (
        len(counts) != len(texts)
        or not all(_is_nonneg_int(c) for c in counts)
        or not _is_nonneg_int(overhead)
    ):
        raise TokenizerError("tokenizer_error", "tokenizer returned invalid counts")
    return counts, overhead


def _validate_chunks(text: str, chunks: object) -> None:
    def bad(why: str) -> TokenizerError:
        return TokenizerError("tokenizer_error", f"invalid token chunks: {why}")

    if not isinstance(chunks, (tuple, list)) or not chunks:
        raise bad("empty")
    prev: TokenChunk | None = None
    for c in chunks:
        if (
            not isinstance(c, TokenChunk)
            or not isinstance(c.text, str)
            or not _is_nonneg_int(c.char_from)
            or not _is_nonneg_int(c.char_to)
            or c.char_from >= c.char_to
            or c.char_to > len(text)
        ):
            raise bad("range")
        if c.text != text[c.char_from : c.char_to]:
            raise bad("text does not match offsets")
        if prev is None:
            if c.char_from != 0:
                raise bad("first chunk must start at 0")
        elif (
            c.char_from <= prev.char_from
            or c.char_from > prev.char_to
            or c.char_to <= prev.char_to
        ):
            raise bad("chunks must advance without gaps")
        prev = c
    assert prev is not None
    if prev.char_to != len(text):
        raise bad("last chunk must end at text end")


async def windows(doc: Doc, opts: WindowsOptions) -> tuple[Window, ...]:
    """Slice a normalized `Doc` into token-bounded `Window` entries.

    Units are joined with `"\\n"` (speaker omitted). Whole units are packed up to `max_tokens`
    (counts include special tokens) with strict forward progress; overlap is whole units
    totalling at most `overlap_tokens`, and every window adds at least one unit not covered by
    the previous one. A unit above `max_tokens` is split alone via `split_to_token_chunks`
    (budget `max_tokens - special_token_overhead`) and never packed with other units
    (`unit_from == unit_to`, `sub_char_from`/`sub_char_to` set). Every assembled window is
    recounted (in bounded slices) with special tokens; on growth beyond `max_tokens` the window
    shrinks by one unit (giant chunks: by the observed excess, at least one token, bounded at
    256 iterations) and is recounted.

    Args:
        doc: Normalized input document.
        opts: Tokenizer, `max_tokens`, `overlap_tokens`, and optional `timeout_s` per call.

    Returns:
        Windows ordered by `idx`, each with `token_count <= max_tokens`.

    Raises:
        TokenizerError: On tokenizer failure, foreign tokenizer errors (wrapped as
            `tokenizer_error`), invalid tokenizer output or invalid options. Nothing else.
    """
    try:
        return await _windows(doc, opts)
    except TokenizerError:
        raise
    except Exception as exc:
        raise TokenizerError("tokenizer_error", f"windows failed: {type(exc).__name__}") from exc


async def _windows(doc: Doc, opts: WindowsOptions) -> tuple[Window, ...]:
    tokenizer = opts.tokenizer
    timeout_s = opts.timeout_s
    max_tokens = opts.max_tokens
    overlap = opts.overlap_tokens
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise TokenizerError("tokenizer_error", "max_tokens must be a positive integer")
    if isinstance(overlap, bool) or not isinstance(overlap, int) or overlap < 0:
        raise TokenizerError("tokenizer_error", "overlap_tokens must be a non-negative integer")
    units = doc.units
    n = len(units)
    if n == 0:
        return ()

    unit_counts, overhead = await _count_checked(tokenizer, [u.text for u in units], timeout_s)
    giant = [c > max_tokens for c in unit_counts]
    prefix = [0]
    for c in unit_counts:
        prefix.append(prefix[-1] + max(0, c - overhead))
    sep_cost = 0  # calibrated extra tokens per "\n" separator (BPE tokenizers)

    def content_sum(a: int, b: int) -> int:
        return prefix[b + 1] - prefix[a]

    def estimate(a: int, b: int) -> int:
        return overhead + content_sum(a, b) + (b - a) * sep_cost

    out: list[Window] = []

    def push(
        unit_from: int,
        unit_to: int,
        token_count: int,
        text: str,
        sub: tuple[int, int] | None = None,
    ) -> None:
        out.append(
            Window(
                idx=len(out),
                unit_from=unit_from,
                unit_to=unit_to,
                token_count=token_count,
                text=text,
                sub_char_from=None if sub is None else sub[0],
                sub_char_to=None if sub is None else sub[1],
            )
        )

    def greedy_end(s: int, cap: int | None) -> int:
        limit = n - 1 if cap is None else min(cap, n - 1)
        e = s
        while e + 1 <= limit and not giant[e + 1] and estimate(s, e + 1) <= max_tokens:
            e += 1
        return e

    def next_start(a: int, b: int) -> int:
        if b + 1 >= n or giant[b + 1]:
            return b + 1
        for c in range(a + 1, b + 1):
            if (
                content_sum(c, b) + (b - c) * sep_cost <= overlap
                and estimate(c, b + 1) <= max_tokens
            ):
                return c
        return b + 1

    async def split_giant(i: int) -> None:
        unit = units[i]
        budget = max_tokens - overhead
        for _ in range(_MAX_SHRINK_ITERATIONS):
            if budget < 1:
                raise TokenizerError(
                    "tokenizer_error", "max_tokens leaves no room for content tokens"
                )
            try:
                chunks = await tokenizer.split_to_token_chunks(
                    unit.text, budget, min(overlap, budget - 1), timeout_s
                )
            except TokenizerError:
                raise
            except Exception as exc:
                raise TokenizerError(
                    "tokenizer_error", f"tokenizer failed: {type(exc).__name__}"
                ) from exc
            _validate_chunks(unit.text, chunks)
            counts, _ = await _count_checked(tokenizer, [c.text for c in chunks], timeout_s)
            worst = max(counts)
            if worst <= max_tokens:
                for c, count in zip(chunks, counts, strict=True):
                    push(unit.i, unit.i, count, c.text, (c.char_from, c.char_to))
                return
            budget -= max(1, worst - max_tokens)
        raise TokenizerError("tokenizer_error", "giant unit split did not converge")

    pos = 0
    last_end = -1
    forced_end: int | None = None
    rounds = 0
    max_rounds = n * n + 8 * n + 64
    while pos < n:
        rounds += 1
        if rounds > max_rounds:
            raise TokenizerError("tokenizer_error", "window packing did not converge")
        if giant[pos]:
            await split_giant(pos)
            last_end = pos
            pos += 1
            continue
        plan: list[tuple[int, int, int]] = []  # (first unit, last unit, next start)
        s = pos
        cap = forced_end
        forced_end = None
        prev_end = last_end
        while True:
            e = greedy_end(s, cap)
            while e <= prev_end and s <= prev_end:  # must add a new unit: trim overlap
                s += 1
                e = greedy_end(s, cap)
            cap = None
            if e >= n - 1 or giant[e + 1]:
                plan.append((s, e, e + 1))
                break
            nxt = next_start(s, e)
            plan.append((s, e, nxt))
            prev_end = e
            s = nxt
            if len(plan) >= _RECOUNT_SLICE:
                break
        texts = ["\n".join(u.text for u in units[a : b + 1]) for a, b, _ in plan]
        counts, _ = await _count_checked(tokenizer, texts, timeout_s)
        for k, (a, b, nxt) in enumerate(plan):
            count = counts[k]
            if count <= max_tokens:
                push(units[a].i, units[b].i, count, texts[k])
                last_end = b
                pos = nxt
                continue
            if b == a:
                raise TokenizerError("tokenizer_error", "single unit recount exceeds max_tokens")
            extra = count - (overhead + content_sum(a, b))
            sep_cost = max(sep_cost, -(-extra // (b - a)))
            if b - 1 > last_end:
                pos = a
                forced_end = b - 1
            else:
                pos = a + 1  # back-shrink would leave no new unit: trim the overlap instead
                forced_end = b
            break
    return tuple(out)


# ---------------------------------------------------------------------------
# HTTP classifier detector
# ---------------------------------------------------------------------------


def _sanitize_id(model: str) -> str:
    cleaned = re.sub(r"[^a-z0-9:._/@-]", "-", model.lower())
    return f"sidecar:{cleaned[:100] or 'model'}"


class HttpDetector:
    """HTTP classifier calling `POST /v1/score` on `inguard.sidecar`.

    `run` never raises for transport problems: it returns closed `ErrorCode` values in `errors`
    (`sidecar_error`, `sidecar_timeout`, `sidecar_401`, `sidecar_413`, `sidecar_5xx`,
    `window_exceeds_max_tokens`, `deadline_exceeded`). Results of chunks scored before a failure
    are kept; scoring stops at the first failing chunk. Batches are bounded by `max_batch`
    windows and `max_body_bytes` of serialized UTF-8; a single window over the byte budget
    yields `sidecar_413` without a request.

    Keyword-only `allow_insecure_http` and `expected_model_sha256` follow `SidecarTokenizer`. A
    response whose `model_sha256` differs from `expected_model_sha256` yields `sidecar_error` and
    no findings.

    Raises:
        ValueError: At construction, for a URL rejected by rule C-10, a non-boolean
            `allow_insecure_http`, an `expected_model_sha256` that is not 64 lowercase hex, an
            `auth_token` that is not an RFC 6750 `b64token`, a `revision` that is not a single-line
            identifier of 1..128 code points, a `max_tokens` that is not a positive safe integer, a
            `timeout_ms` that is not a positive integer of at most `2**31 - 1` (default 5000), a `model`
            that is not a single-line identifier of 1..128 code points (the default `revision`, part of the
            id), a `max_batch` / `max_body_bytes` that is not a positive safe integer, or a non-`str`
            `url` (stored as an exact `str` copy; a trailing line feed in `auth_token` is rejected).
            `None` means absent for `auth_token`, `revision`,
            `allow_insecure_http` and `expected_model_sha256`; `None` `max_tokens`, `timeout_ms`,
            `max_batch` and `max_body_bytes` are rejected (rule C-11).
    """

    def __init__(
        self,
        url: str,
        model: str,
        timeout_ms: int = 5000,
        auth_token: str | None = None,
        max_batch: int = _DEFAULT_SCORE_BATCH,
        revision: str | None = None,
        max_tokens: int = _DEFAULT_MAX_TOKENS,
        max_body_bytes: int = _DEFAULT_MAX_BODY_BYTES,
        *,
        allow_insecure_http: bool | None = False,
        expected_model_sha256: str | None = None,
    ) -> None:
        url = _exact_url(url)  # exact `str` copy: a `str` subclass cannot lie about `len` or `find` (rule C-11)
        self.url = url
        model = check_model(model)  # exact `str` copy (rule C-11)
        self.model = model
        self.timeout_ms = check_timeout_ms(timeout_ms)  # exact `int` copy (rule C-11)
        # Stored privately (no post-construction bypass), validated below (rule C-10).
        self._allow_insecure_http = allow_insecure_http
        self._expected_model_sha256 = expected_model_sha256
        check_expected_model_sha256(expected_model_sha256)
        self.auth_token = _check_auth_token(auth_token)
        self.max_batch = check_max_batch(max_batch)
        self.max_body_bytes = check_max_body_bytes(max_body_bytes)
        self._id = _sanitize_id(model)
        if revision is not None:
            revision = check_revision(revision)  # exact `str` copy, stored below
        self._revision = revision if revision is not None else model
        self._max_tokens = check_max_tokens(max_tokens)  # exact `int` copy
        self._endpoint: str | None = _check_client_url(url, allow_insecure_http, "/v1/score")

    @property
    def allow_insecure_http(self) -> bool | None:
        """Opt-in for a remote `http:` URL (rule C-10); read-only."""
        return self._allow_insecure_http

    @property
    def expected_model_sha256(self) -> str | None:
        """Expected 64-lowercase-hex model digest (rule C-10); read-only."""
        return self._expected_model_sha256

    @property
    def id(self) -> str:
        """Detector identifier (`sidecar:<model>`)."""
        return self._id

    @property
    def revision(self) -> str:
        """Detector revision identifier."""
        return self._revision

    @property
    def max_tokens(self) -> int:
        """Maximum supported window token count."""
        return self._max_tokens

    async def run(
        self,
        ws: Sequence[Window],
        opts: DetectOptions | None = None,
    ) -> DetectResult:
        """Score windows via `/v1/score` in count- and byte-bounded batches.

        Args:
            ws: Windows to score.
            opts: Optional `threshold` (windows with `score >= threshold` yield `L2` findings
                with `severity=None`) and `deadline_ms` (bounds total time; `<= 0` gives
                `deadline_exceeded`, non-finite gives `sidecar_timeout`).

        Returns:
            `DetectResult` with findings, `model_sha256`, per-window `window_meta`, and `errors`.
        """
        findings: list[Finding] = []
        meta: list[WindowMeta] = []
        sha: str | None = None

        def result(code: ErrorCode | None = None) -> DetectResult:
            errors = () if code is None else (DetectorError(source=self._id, code=code),)
            return DetectResult(
                findings=tuple(findings),
                model_sha256=sha,
                window_meta=tuple(meta),
                errors=errors,
            )

        if not ws:
            return result()
        if self._endpoint is None:
            return result("sidecar_error")
        deadline_ms = None if opts is None else opts.deadline_ms
        threshold = None if opts is None else opts.threshold
        if deadline_ms is not None:
            try:
                deadline_s = float(deadline_ms) / 1000.0
            except (TypeError, ValueError, OverflowError):
                deadline_s = math.nan
            if deadline_s <= 0:
                return result("deadline_exceeded")
            if not math.isfinite(deadline_s):
                return result("sidecar_timeout")
        else:
            deadline_s = math.inf
        try:
            plan = _plan_batches([w.text for w in ws], self.max_batch, self.max_body_bytes)
            if plan == "oversize":
                return result("sidecar_413")
            if plan == "encode":
                return result("sidecar_error")
            started = time.monotonic()
            for lo, hi in plan:
                timeout_s = _seconds(self.timeout_ms)
                if deadline_ms is not None:
                    remaining = deadline_s - (time.monotonic() - started)
                    if remaining <= 0:
                        return result("deadline_exceeded")
                    timeout_s = min(timeout_s, remaining) if math.isfinite(timeout_s) else timeout_s
                batch = ws[lo:hi]
                r = await _post_json(
                    self._endpoint,
                    {"windows": [w.text for w in batch]},
                    timeout_s,
                    self.auth_token,
                )
                if isinstance(r, _Failure):
                    if r.kind == "timeout":
                        return result("sidecar_timeout")
                    if r.kind == "status":
                        return result(_map_status(r.status, r.error, "sidecar_error"))  # type: ignore[arg-type]
                    return result("sidecar_error")
                if not validate_schema("sidecar-score", r.body, "score_response").ok:
                    return result("sidecar_error")
                body = r.body
                if (
                    self._expected_model_sha256 is not None
                    and self._expected_model_sha256 != body["model_sha256"]
                ):
                    findings.clear()
                    meta.clear()
                    return result("sidecar_error")
                if (
                    len(body["scores"]) != len(batch)
                    or len(body["latencies_ms"]) != len(batch)
                    or (sha is not None and sha != body["model_sha256"])
                ):
                    return result("sidecar_error")
                sha = body["model_sha256"]
                for w, score, latency in zip(
                    batch, body["scores"], body["latencies_ms"], strict=True
                ):
                    meta.append(
                        WindowMeta(window_idx=w.idx, score=float(score), latency_ms=float(latency))
                    )
                    if threshold is not None and score >= threshold:
                        findings.append(
                            Finding(
                                layer="L2",
                                source=self._id,
                                window_idx=w.idx,
                                addressee="none",
                                target="none",
                                mode="none",
                                severity=None,
                                score=float(score),
                                span=None,
                            )
                        )
        except Exception:
            return result("sidecar_error")
        return result()


__all__ = [
    "HttpDetector",
    "OfflineTokenizer",
    "SidecarTokenizer",
    "WindowsOptions",
    "windows",
]
