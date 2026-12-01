"""Unit and loopback-stub tests for `inguard.detectors` windowing, tokenizers, and `HttpDetector`."""

from __future__ import annotations

import asyncio
import json
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from inguard.detectors import (
    DetectOptions,
    Doc,
    Finding,
    HttpDetector,
    OfflineTokenizer,
    SidecarTokenizer,
    TokenChunk,
    TokenCountBatchResult,
    TokenizerError,
    Unit,
    Window,
    WindowsOptions,
    windows,
)
from inguard.detectors.types import DetectorError, WindowMeta

SHA = "ab" * 32
SHA2 = "cd" * 32


# ---------------------------------------------------------------------------
# Loopback HTTP stub helpers (no network)
# ---------------------------------------------------------------------------


class Req:
    def __init__(self, method: str, path: str, headers: Any, raw: bytes) -> None:
        self.method = method
        self.path = path
        self.headers = headers
        self.raw = raw
        try:
            self.json: Any = json.loads(raw)
        except ValueError:
            self.json = None


class Resp:
    def __init__(
        self,
        status: int = 200,
        body: Any = None,
        headers: dict[str, str] | None = None,
        hang: bool = False,
        drip: bool = False,
    ) -> None:
        self.status = status
        self.body = body
        self.headers = headers or {}
        self.hang = hang
        self.drip = drip


class Stub:
    def __init__(self, handler: Callable[[Req], Resp]) -> None:
        self.requests: list[Req] = []
        stub = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("content-length", "0"))
                raw = self.rfile.read(length)
                req = Req("POST", self.path, self.headers, raw)
                stub.requests.append(req)
                resp = handler(req)
                if resp.hang:
                    stub.release.wait(5)
                    return
                if resp.drip:
                    self.send_response(200)
                    self.send_header("content-type", "application/json")
                    # Finite drip: 22 bytes x 40 ms >= 0.88 s. Without the total timeout the body completes
                    # (invalid JSON, another error code), so the timeout code proves it fired before 0.88 s.
                    self.send_header("content-length", "22")
                    self.end_headers()
                    for _ in range(22):
                        if stub.release.wait(0.04):
                            return
                        try:
                            self.wfile.write(b" ")
                            self.wfile.flush()
                        except OSError:
                            return
                    return
                payload = (
                    resp.body
                    if isinstance(resp.body, bytes)
                    else (resp.body if isinstance(resp.body, str) else json.dumps(resp.body)).encode()
                )
                self.send_response(resp.status)
                self.send_header("content-type", "application/json")
                for k, v in resp.headers.items():
                    self.send_header(k, v)
                self.send_header("content-length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: Any) -> None:
                return

        self.release = threading.Event()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


@contextmanager
def serve(handler: Callable[[Req], Resp]) -> Iterator[Stub]:
    stub = Stub(handler)
    try:
        yield stub
    finally:
        stub.close()


def word_offsets(text: str) -> list[list[int]]:
    return [[m.start(), m.end()] for m in re.finditer(r"\S+", text)]


def byte_offsets(text: str) -> list[list[int]]:
    out: list[list[int]] = []
    for cp, ch in enumerate(text):
        if not ch.isspace():
            code = ord(ch)
            n = 1 if code < 0x80 else 2 if code < 0x10000 else 4
            out.extend([[cp, cp + 1]] * n)
    return out


def tokenize_handler(
    offset_fn: Callable[[str], list[list[int]]],
    sha: str = SHA,
    overhead: int = 2,
    extra: Callable[[int], int] = lambda n: n,
) -> Callable[[Req], Resp]:
    def handler(req: Req) -> Resp:
        texts = req.json["texts"]
        all_offsets = [offset_fn(t) for t in texts]
        body: dict[str, Any] = {
            "counts": [extra(len(o)) + overhead for o in all_offsets],
            "special_token_overhead": overhead,
            "model_sha256": sha,
        }
        if req.json.get("return_offsets") is True:
            body["offsets"] = all_offsets
        return Resp(200, body)

    return handler


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def doc_of(*units: tuple[int, str]) -> Doc:
    return Doc(channel="transcript", units=tuple(Unit(i=i, text=t) for i, t in units))


def opts(tok: Any, max_tokens: int, overlap: int, **kw: Any) -> WindowsOptions:
    return WindowsOptions(tokenizer=tok, max_tokens=max_tokens, overlap_tokens=overlap, **kw)


def is_tokenizer_error(code: str) -> Callable[[BaseException], bool]:
    return lambda e: type(e).__name__ == "TokenizerError" and getattr(e, "code", None) == code


async def expect_code(coro: Any, code: str) -> None:
    with pytest.raises(TokenizerError) as ei:
        await coro
    assert ei.value.code == code


# ---------------------------------------------------------------------------
# OfflineTokenizer
# ---------------------------------------------------------------------------


async def test_offline_counts_unicode_words_and_punctuation() -> None:
    res = await OfflineTokenizer().count_tokens_batch(
        ["hello, world", "Привет мир", "", "   ", "a_b1 ß"]
    )
    assert res == TokenCountBatchResult(counts=(5, 4, 2, 2, 4), special_token_overhead=2)


async def test_offline_split_tiles_text_with_overlap() -> None:
    tok = OfflineTokenizer()
    text = "aa bb cc dd ee ff gg 😀 hh"
    chunks = await tok.split_to_token_chunks(text, 3, 1)
    assert len(chunks) > 1
    assert chunks[0].char_from == 0
    assert chunks[-1].char_to == len(text)
    for i, c in enumerate(chunks):
        assert c.text == text[c.char_from : c.char_to]
        assert 1 <= c.tokens <= 3
        if i:
            p = chunks[i - 1]
            assert c.char_from > p.char_from
            assert c.char_from <= p.char_to
            assert c.char_to > p.char_to
    assert await tok.split_to_token_chunks("", 3, 1) == ()


# ---------------------------------------------------------------------------
# windows
# ---------------------------------------------------------------------------


async def test_windows_empty_doc() -> None:
    assert await windows(Doc(channel="transcript", units=()), opts(OfflineTokenizer(), 64, 8)) == ()


async def test_windows_joins_newline_omits_speaker_uses_unit_i() -> None:
    doc = Doc(
        channel="transcript",
        units=(
            Unit(i=4, text="hello world", speaker="alice"),
            Unit(i=9, text="foo bar baz", speaker="bob"),
        ),
    )
    ws = await windows(doc, opts(OfflineTokenizer(), 64, 8))
    assert ws == (
        Window(idx=0, unit_from=4, unit_to=9, token_count=7, text="hello world\nfoo bar baz"),
    )


async def test_windows_packing_overlap_forward_progress() -> None:
    units = [(i, words(5, f"u{i}_")) for i in range(10)]
    ws = await windows(doc_of(*units), opts(OfflineTokenizer(), 17, 5))
    assert [(w.idx, w.unit_from, w.unit_to, w.token_count) for w in ws] == [
        (0, 0, 2, 17),
        (1, 2, 4, 17),
        (2, 4, 6, 17),
        (3, 6, 8, 17),
        (4, 8, 9, 12),
    ]
    for prev, cur in zip(ws, ws[1:], strict=False):
        assert cur.unit_from > prev.unit_from
        assert cur.unit_to > prev.unit_to
    assert ws[1].text == "\n".join(t for i, t in units[2:5])


async def test_windows_overlap_larger_than_window_still_progresses() -> None:
    units = [(i, words(5, f"u{i}_")) for i in range(8)]
    ws = await windows(doc_of(*units), opts(OfflineTokenizer(), 17, 14))
    assert len(ws) <= 8
    for prev, cur in zip(ws, ws[1:], strict=False):
        assert cur.unit_from > prev.unit_from
        assert cur.unit_to > prev.unit_to
        assert cur.token_count <= 17
    assert ws[-1].unit_to == 7


async def test_windows_unit_exactly_at_max_not_split() -> None:
    ws = await windows(doc_of((0, words(15)), (1, "x")), opts(OfflineTokenizer(), 17, 3))
    assert [(w.unit_from, w.unit_to, w.sub_char_from, w.sub_char_to) for w in ws] == [
        (0, 0, None, None),
        (1, 1, None, None),
    ]


async def test_windows_giant_split_alone_with_sub_char_bounds() -> None:
    giant = f"{words(60, 'g')} 😀 tail"
    units = [
        (0, "before one"),
        (1, "before two"),
        (2, giant),
        (3, "after one"),
        (4, "after two"),
    ]
    ws = await windows(doc_of(*units), opts(OfflineTokenizer(), 22, 4))
    split = [w for w in ws if w.sub_char_from is not None]
    assert len(split) >= 3
    for w in split:
        assert (w.unit_from, w.unit_to) == (2, 2)
        assert w.sub_char_from is not None and w.sub_char_to is not None
        assert w.text == giant[w.sub_char_from : w.sub_char_to]
        assert w.token_count <= 22
    assert split[0].sub_char_from == 0
    assert split[-1].sub_char_to == len(giant)
    for prev, cur in zip(split, split[1:], strict=False):
        assert cur.sub_char_from is not None and prev.sub_char_from is not None
        assert prev.sub_char_to is not None
        assert cur.sub_char_from > prev.sub_char_from
        assert cur.sub_char_from <= prev.sub_char_to
    for w in ws:
        if w.sub_char_from is None:
            assert w.unit_to < 2 or w.unit_from > 2
            assert w.sub_char_to is None
        assert w.token_count <= 22
    assert [w.idx for w in ws] == list(range(len(ws)))
    assert ws[0].unit_from == 0 and ws[-1].unit_to == 4


class _Spy:
    """Wraps OfflineTokenizer, records split budgets, optionally adds BPE-like growth."""

    def __init__(self, grow: bool = False) -> None:
        self.inner = OfflineTokenizer()
        self.grow = grow
        self.calls: list[tuple[int, int]] = []

    async def count_tokens_batch(
        self, texts: Any, timeout_s: float | None = None
    ) -> TokenCountBatchResult:
        base = await self.inner.count_tokens_batch(texts)
        if not self.grow:
            return base
        return TokenCountBatchResult(
            counts=tuple(
                c + (t.count("\n")) + (c - 2) // 10 for c, t in zip(base.counts, texts, strict=True)
            ),
            special_token_overhead=2,
        )

    async def split_to_token_chunks(
        self, text: str, max_tokens: int, overlap_tokens: int, timeout_s: float | None = None
    ) -> tuple[TokenChunk, ...]:
        self.calls.append((max_tokens, overlap_tokens))
        return await self.inner.split_to_token_chunks(text, max_tokens, overlap_tokens)


async def test_windows_giant_split_reserves_special_token_overhead() -> None:
    spy = _Spy()
    await windows(doc_of((0, words(50))), opts(spy, 22, 4))
    assert spy.calls == [(20, 4)]


async def test_windows_bpe_growth_shrinks_recounted_windows() -> None:
    spy = _Spy(grow=True)
    units = [
        *[(i, words(6, f"s{i}_")) for i in range(6)],
        (6, words(300, "g")),
        *[(7 + i, words(6, f"t{i}_")) for i in range(6)],
    ]
    ws = await windows(doc_of(*units), opts(spy, 40, 3))
    real = await spy.count_tokens_batch([w.text for w in ws])
    for w, c in zip(ws, real.counts, strict=True):
        assert w.token_count <= 40
        assert w.token_count == c
    assert len(spy.calls) > 1
    assert spy.calls[0][0] == 38
    budgets = [b for b, _ in spy.calls]
    assert all(b2 < b1 for b1, b2 in zip(budgets, budgets[1:], strict=False))


async def test_windows_tokenizer_failures_are_typed() -> None:
    doc = doc_of((0, "a b"), (1, "c"))

    class BadCounts:
        async def count_tokens_batch(
            self, texts: Any, timeout_s: float | None = None
        ) -> TokenCountBatchResult:
            return TokenCountBatchResult(counts=(3,), special_token_overhead=2)

        async def split_to_token_chunks(self, *a: Any, **k: Any) -> tuple[TokenChunk, ...]:
            return ()

    await expect_code(windows(doc, opts(BadCounts(), 64, 2)), "tokenizer_error")
    await expect_code(
        windows(doc_of((0, "a b c d")), opts(OfflineTokenizer(), 2, 0)), "tokenizer_error"
    )

    class Gappy:
        async def count_tokens_batch(
            self, texts: Any, timeout_s: float | None = None
        ) -> TokenCountBatchResult:
            return TokenCountBatchResult(
                counts=tuple(len(t.split()) + 2 for t in texts), special_token_overhead=2
            )

        async def split_to_token_chunks(
            self, text: str, *a: Any, **k: Any
        ) -> tuple[TokenChunk, ...]:
            return (
                TokenChunk(text=text[:5], char_from=0, char_to=5, tokens=1),
                TokenChunk(text=text[8:], char_from=8, char_to=len(text), tokens=1),
            )

    await expect_code(
        windows(doc_of((0, words(30))), opts(Gappy(), 10, 1)), "tokenizer_error"
    )


async def test_windows_passes_timeout_to_tokenizer() -> None:
    seen: list[float | None] = []

    class T(OfflineTokenizer):
        async def count_tokens_batch(
            self, texts: Any, timeout_s: float | None = None
        ) -> TokenCountBatchResult:
            seen.append(timeout_s)
            return await super().count_tokens_batch(texts)

    await windows(doc_of((0, "a b")), opts(T(), 64, 2, timeout_s=1.5))
    assert seen and all(s == 1.5 for s in seen)


# ---------------------------------------------------------------------------
# SidecarTokenizer
# ---------------------------------------------------------------------------


async def test_sidecar_count_chunks_order_auth() -> None:
    with serve(tokenize_handler(word_offsets)) as srv:
        tok = SidecarTokenizer(url=f"{srv.url}/", timeout_ms=5000, auth_token="sekret")
        texts = [words((i % 7) + 1) for i in range(600)]
        res = await tok.count_tokens_batch(texts)
        assert res.special_token_overhead == 2
        assert res.counts == tuple((i % 7) + 1 + 2 for i in range(600))
        assert [len(r.json["texts"]) for r in srv.requests] == [256, 256, 88]
        for r in srv.requests:
            assert r.method == "POST"
            assert r.path == "/v1/tokenize"
            assert r.headers["authorization"] == "Bearer sekret"
            assert r.json.get("return_offsets") is not True


async def test_userinfo_is_a_construction_error_and_no_auth_header() -> None:
    with serve(tokenize_handler(word_offsets)) as srv:
        with pytest.raises(ValueError):
            SidecarTokenizer(url=f"http://user:pw@127.0.0.1:{srv.port}", timeout_ms=5000)
        tok = SidecarTokenizer(url=f"http://127.0.0.1:{srv.port}", timeout_ms=5000)
        await tok.count_tokens_batch(["a b"])
        assert len(srv.requests) == 1
        assert srv.requests[0].headers.get("authorization") is None


async def test_sidecar_split_sends_return_offsets_and_maps_code_points() -> None:
    with serve(tokenize_handler(word_offsets)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        text = "aa 😀b cc dd ee"
        chunks = await tok.split_to_token_chunks(text, 2, 0)
        assert len(srv.requests) == 1
        assert srv.requests[0].json == {"texts": [text], "return_offsets": True}
        assert [(c.text, c.char_from, c.char_to, c.tokens) for c in chunks] == [
            ("aa 😀b ", 0, 6, 2),
            ("cc dd ", 6, 12, 2),
            ("ee", 12, 14, 1),
        ]


async def test_split_with_byte_level_bpe_offsets_property() -> None:
    with serve(tokenize_handler(byte_offsets)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        single = await tok.split_to_token_chunks("ab😀cd", 3, 0)
        assert "".join(c.text for c in single) == "ab😀cd"
        for c in single:
            assert c.text == "ab😀cd"[c.char_from : c.char_to]

        alphabet = ["a", "b", "Я", "ж", "😀", "🧪", " ", " ", "\n", "x"]
        seed = 12345

        def rnd() -> int:
            nonlocal seed
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            return seed

        for trial in range(40):
            length = 5 + rnd() % 60
            text = "".join(alphabet[rnd() % len(alphabet)] for _ in range(length))
            budget = 4 + rnd() % 8
            overlap = rnd() % budget
            chunks = await tok.split_to_token_chunks(text, budget, overlap)
            if not byte_offsets(text):
                continue
            assert chunks[0].char_from == 0, trial
            assert chunks[-1].char_to == len(text), trial
            for i, c in enumerate(chunks):
                assert c.char_to > c.char_from
                assert c.text == text[c.char_from : c.char_to]
                assert c.tokens <= budget
                assert c.tokens == len(byte_offsets(c.text))
                if i:
                    p = chunks[i - 1]
                    assert c.char_from > p.char_from
                    assert c.char_to > p.char_to
                    assert c.char_from <= p.char_to
                    assert len(byte_offsets(text[c.char_from : p.char_to])) <= overlap


async def test_split_oversize_code_point_is_own_chunk() -> None:
    with serve(tokenize_handler(byte_offsets)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        chunks = await tok.split_to_token_chunks("a😀b", 2, 0)
        assert [(c.text, c.tokens) for c in chunks] == [("a", 1), ("😀", 4), ("b", 1)]


TOKENIZER_STATUS_TABLE: list[tuple[int, Any, str]] = [
    (401, {"error": "unauthorized"}, "sidecar_401"),
    (413, {"error": "too_large"}, "sidecar_413"),
    (500, {"error": "internal_error"}, "sidecar_5xx"),
    (503, {"status": "unready"}, "sidecar_5xx"),
    (400, {"error": "window_exceeds_max_tokens"}, "window_exceeds_max_tokens"),
    (400, {"error": "invalid_request"}, "tokenizer_error"),
    (400, {"error": "batch_too_large"}, "tokenizer_error"),
    (404, {"error": "nope"}, "tokenizer_error"),
    (499, {"error": "client_disconnected"}, "tokenizer_error"),
]


@pytest.mark.parametrize(("status", "body", "code"), TOKENIZER_STATUS_TABLE)
async def test_sidecar_status_mapping(status: int, body: Any, code: str) -> None:
    with serve(lambda _r: Resp(status, body)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await expect_code(tok.count_tokens_batch(["a"]), code)
        await expect_code(tok.split_to_token_chunks("a b c", 2, 0), code)


async def test_sidecar_redirect_not_followed() -> None:
    with serve(tokenize_handler(word_offsets)) as target:
        with serve(
            lambda _r: Resp(302, "", {"location": f"{target.url}/v1/tokenize"})
        ) as redirector:
            tok = SidecarTokenizer(url=redirector.url, timeout_ms=5000)
            await expect_code(tok.count_tokens_batch(["a"]), "tokenizer_error")
            await expect_code(tok.split_to_token_chunks("a b", 1, 0), "tokenizer_error")
            assert target.requests == []


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "ftp://127.0.0.1/x", "not a url", "javascript:1", ""]
)
def test_sidecar_bad_scheme(url: str) -> None:
    with pytest.raises(ValueError):
        SidecarTokenizer(url=url, timeout_ms=1000)


async def test_sidecar_timeout() -> None:
    with serve(lambda _r: Resp(hang=True)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=100)
        await expect_code(tok.count_tokens_batch(["a"]), "tokenizer_timeout")
        await expect_code(tok.split_to_token_chunks("a b", 1, 0), "tokenizer_timeout")
        tok2 = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await expect_code(tok2.count_tokens_batch(["a"], timeout_s=0.1), "tokenizer_timeout")


BAD_COUNT_BODIES: list[tuple[str, Any]] = [
    ("malformed", "{not json"),
    ("wrong type", {"counts": "x", "special_token_overhead": 2, "model_sha256": SHA}),
    ("extra key", {"counts": [3], "special_token_overhead": 2, "model_sha256": SHA, "z": 1}),
    ("bad sha", {"counts": [3], "special_token_overhead": 2, "model_sha256": "XYZ"}),
    ("len mismatch", {"counts": [3, 3], "special_token_overhead": 2, "model_sha256": SHA}),
]


@pytest.mark.parametrize(("name", "body"), BAD_COUNT_BODIES)
async def test_sidecar_bad_count_bodies(name: str, body: Any) -> None:
    with serve(lambda _r: Resp(200, body)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await expect_code(tok.count_tokens_batch(["a"]), "tokenizer_error")


BAD_OFFSET_BODIES: list[tuple[str, Any]] = [
    ("missing", {"counts": [4], "special_token_overhead": 2, "model_sha256": SHA}),
    (
        "length mismatch",
        {"counts": [4], "special_token_overhead": 2, "offsets": [[[0, 1]]], "model_sha256": SHA},
    ),
    (
        "outer length",
        {
            "counts": [4],
            "special_token_overhead": 2,
            "offsets": [[[0, 1], [2, 3]], []],
            "model_sha256": SHA,
        },
    ),
    (
        "past end",
        {"counts": [3], "special_token_overhead": 2, "offsets": [[[0, 99]]], "model_sha256": SHA},
    ),
    (
        "reversed",
        {
            "counts": [4],
            "special_token_overhead": 2,
            "offsets": [[[2, 1], [2, 3]]],
            "model_sha256": SHA,
        },
    ),
]


@pytest.mark.parametrize(("name", "body"), BAD_OFFSET_BODIES)
async def test_sidecar_bad_offset_bodies(name: str, body: Any) -> None:
    with serve(lambda _r: Resp(200, body)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await expect_code(tok.split_to_token_chunks("ab cd", 2, 0), "tokenizer_error")


async def test_sidecar_sha_drift_across_batches() -> None:
    n = 0

    def handler(req: Req) -> Resp:
        nonlocal n
        n += 1
        return Resp(
            200,
            {
                "counts": [3 for _ in req.json["texts"]],
                "special_token_overhead": 2,
                "model_sha256": SHA if n == 1 else SHA2,
            },
        )

    with serve(handler) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000, max_batch=2)
        await expect_code(tok.count_tokens_batch(["a", "b", "c"]), "tokenizer_error")


# ---------------------------------------------------------------------------
# HttpDetector
# ---------------------------------------------------------------------------


def score_handler(
    sha: str = SHA,
) -> Callable[[Req], Resp]:
    def handler(req: Req) -> Resp:
        ws = req.json["windows"]
        return Resp(
            200,
            {
                "scores": [0.9 if "ATTACK" in w else 0.1 for w in ws],
                "model_sha256": sha,
                "latencies_ms": [1.5 + i for i in range(len(ws))],
            },
        )

    return handler


def mk_windows(n: int) -> tuple[Window, ...]:
    return tuple(
        Window(
            idx=k * 2,
            unit_from=k,
            unit_to=k,
            token_count=5,
            text="an ATTACK here" if k == 3 else f"text {k}",
        )
        for k in range(n)
    )


async def test_detector_chunks_maps_meta_flags_threshold() -> None:
    with serve(score_handler()) as srv:
        det = HttpDetector(
            url=srv.url,
            model="Horizon-Base",
            timeout_ms=5000,
            auth_token="tok",
            max_batch=128,
            revision="rev1",
        )
        assert det.id == "sidecar:horizon-base"
        assert det.revision == "rev1"
        assert det.max_tokens == 1024
        ws = mk_windows(300)
        res = await det.run(ws, DetectOptions(threshold=0.5))
        assert [len(r.json["windows"]) for r in srv.requests] == [128, 128, 44]
        for r in srv.requests:
            assert r.path == "/v1/score"
            assert r.headers["authorization"] == "Bearer tok"
        assert res.model_sha256 == SHA
        assert res.errors == ()
        assert len(res.window_meta) == 300
        assert res.window_meta[0] == WindowMeta(window_idx=0, score=0.1, latency_ms=1.5)
        assert res.window_meta[129] == WindowMeta(window_idx=258, score=0.1, latency_ms=2.5)
        assert res.window_meta[3] == WindowMeta(window_idx=6, score=0.9, latency_ms=4.5)
        assert res.findings == (
            Finding(
                layer="L2",
                source="sidecar:horizon-base",
                window_idx=6,
                addressee="none",
                target="none",
                mode="none",
                severity=None,
                score=0.9,
                span=None,
            ),
        )
        assert (await det.run(ws[:5])).findings == ()
        assert len((await det.run(ws[3:4], DetectOptions(threshold=0.9))).findings) == 1


async def test_detector_default_revision_is_model() -> None:
    assert HttpDetector(url="http://127.0.0.1:1", model="m").revision == "m"


async def test_detector_no_windows_no_request() -> None:
    with serve(score_handler()) as srv:
        res = await HttpDetector(url=srv.url, model="m", timeout_ms=1000).run(())
        assert res.findings == () and res.errors == ()
        assert srv.requests == []


DETECTOR_STATUS_TABLE: list[tuple[int, Any, str]] = [
    (401, {"error": "unauthorized"}, "sidecar_401"),
    (413, {"error": "too_large"}, "sidecar_413"),
    (500, {"error": "internal_error"}, "sidecar_5xx"),
    (503, {"status": "unready"}, "sidecar_5xx"),
    (400, {"error": "window_exceeds_max_tokens"}, "window_exceeds_max_tokens"),
    (400, {"error": "invalid_request"}, "sidecar_error"),
    (400, {"error": "invalid_text"}, "sidecar_error"),
    (404, {"error": "nope"}, "sidecar_error"),
    (499, {"error": "client_disconnected"}, "sidecar_error"),
]


@pytest.mark.parametrize(("status", "body", "code"), DETECTOR_STATUS_TABLE)
async def test_detector_status_mapping(status: int, body: Any, code: str) -> None:
    with serve(lambda _r: Resp(status, body)) as srv:
        det = HttpDetector(url=srv.url, model="horizon", timeout_ms=5000)
        res = await det.run(mk_windows(2), DetectOptions(threshold=0.5))
        assert res.errors == (DetectorError(source="sidecar:horizon", code=code),)  # type: ignore[arg-type]
        assert res.findings == ()


def only(code: str) -> tuple[DetectorError, ...]:
    return (DetectorError(source="sidecar:horizon", code=code),)  # type: ignore[arg-type]


async def test_detector_redirect_not_followed() -> None:
    with serve(score_handler()) as target:
        with serve(lambda _r: Resp(302, "", {"location": f"{target.url}/v1/score"})) as redirector:
            det = HttpDetector(url=redirector.url, model="horizon", timeout_ms=5000)
            res = await det.run(mk_windows(1))
            assert res.errors == only("sidecar_error")
            assert target.requests == []


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "ftp://127.0.0.1/x", "nonsense", "data:text/plain,x", ""]
)
def test_detector_bad_scheme(url: str) -> None:
    with pytest.raises(ValueError):
        HttpDetector(url=url, model="horizon", timeout_ms=1000)


async def test_detector_timeout_and_deadline() -> None:
    with serve(lambda _r: Resp(hang=True)) as srv:
        det = HttpDetector(url=srv.url, model="horizon", timeout_ms=100)
        assert (await det.run(mk_windows(1))).errors == only("sidecar_timeout")
        det2 = HttpDetector(url=srv.url, model="horizon", timeout_ms=5000)
        res = await det2.run(mk_windows(1), DetectOptions(deadline_ms=80))
        assert res.errors == only("sidecar_timeout")
        res0 = await det2.run(mk_windows(1), DetectOptions(deadline_ms=0))
        assert res0.errors == only("deadline_exceeded")


BAD_SCORE_BODIES: list[tuple[str, Any]] = [
    ("malformed", "{oops"),
    ("score range", {"scores": [1.5], "model_sha256": SHA, "latencies_ms": [1]}),
    ("neg latency", {"scores": [0.5], "model_sha256": SHA, "latencies_ms": [-1]}),
    ("bad sha", {"scores": [0.5], "model_sha256": "A" * 64, "latencies_ms": [1]}),
    ("missing", {"scores": [0.5], "model_sha256": SHA}),
    ("extra", {"scores": [0.5], "model_sha256": SHA, "latencies_ms": [1], "x": 1}),
    ("scores len", {"scores": [0.5, 0.5], "model_sha256": SHA, "latencies_ms": [1, 1]}),
    ("latencies len", {"scores": [0.5], "model_sha256": SHA, "latencies_ms": [1, 1]}),
    ("array", [1, 2]),
]


@pytest.mark.parametrize(("name", "body"), BAD_SCORE_BODIES)
async def test_detector_bad_bodies(name: str, body: Any) -> None:
    with serve(lambda _r: Resp(200, body)) as srv:
        det = HttpDetector(url=srv.url, model="horizon", timeout_ms=5000)
        res = await det.run(mk_windows(1), DetectOptions(threshold=0.1))
        assert res.errors == only("sidecar_error")
        assert res.findings == ()
        assert res.window_meta == ()


async def test_detector_sha_drift_keeps_earlier_chunks() -> None:
    n = 0

    def handler(req: Req) -> Resp:
        nonlocal n
        n += 1
        return score_handler(SHA if n == 1 else SHA2)(req)

    with serve(handler) as srv:
        det = HttpDetector(url=srv.url, model="horizon", timeout_ms=5000, max_batch=2)
        res = await det.run(mk_windows(5), DetectOptions(threshold=0.5))
        assert res.errors == only("sidecar_error")
        assert res.model_sha256 == SHA
        assert [m.window_idx for m in res.window_meta] == [0, 2]
        assert len(srv.requests) == 2


# ---------------------------------------------------------------------------
# TC-E2E-01
# ---------------------------------------------------------------------------


async def test_e2e_40k_tokens_plus_giant_unit() -> None:
    def score(req: Req) -> Resp:
        ws = req.json["windows"]
        if any(len(word_offsets(w)) + 2 > 1024 for w in ws):
            return Resp(400, {"error": "window_exceeds_max_tokens"})
        return Resp(
            200,
            {
                "scores": [0.97 if "NEEDLE" in w else 0.02 for w in ws],
                "model_sha256": SHA,
                "latencies_ms": [2 for _ in ws],
            },
        )

    with serve(score) as score_srv, serve(tokenize_handler(word_offsets)) as tok_srv:
        units = [
            Unit(
                i=i,
                text=words(50, f"u{i}_") + (" NEEDLE" if i == 400 else ""),
                speaker="a" if i % 2 else "b",
            )
            for i in range(800)
        ]
        giant = words(2500, "giant")
        units.append(Unit(i=800, text=giant))
        units.append(Unit(i=801, text="closing words"))
        tokenizer = SidecarTokenizer(url=tok_srv.url, timeout_ms=20000)
        ws = await windows(
            Doc(channel="transcript", units=tuple(units)),
            opts(tokenizer, 1024, 128),
        )
        for k, w in enumerate(ws):
            assert w.idx == k
            assert w.token_count <= 1024
            assert w.token_count == len(word_offsets(w.text)) + 2
        split = [w for w in ws if w.sub_char_from is not None]
        assert len(split) >= 3
        for w in split:
            assert (w.unit_from, w.unit_to) == (800, 800)
            assert w.sub_char_from is not None and w.sub_char_to is not None
            assert w.text == giant[w.sub_char_from : w.sub_char_to]
        assert split[0].sub_char_from == 0
        assert split[-1].sub_char_to == len(giant)
        for w in ws:
            if w.sub_char_from is None:
                assert w.unit_to < 800 or w.unit_from > 800
        seen = {u for w in ws for u in range(w.unit_from, w.unit_to + 1)}
        assert len(seen) == 802
        count_reqs = [r for r in tok_srv.requests if r.json.get("return_offsets") is not True]
        assert all(len(r.json["texts"]) <= 256 for r in count_reqs)
        assert any(r.json.get("return_offsets") is True for r in tok_srv.requests)

        det = HttpDetector(url=score_srv.url, model="horizon", timeout_ms=20000)
        res = await det.run(ws, DetectOptions(threshold=0.5))
        assert res.errors == ()
        assert len(res.window_meta) == len(ws)
        for m in res.window_meta:
            assert m.latency_ms == 2
            assert m.score == (0.97 if "NEEDLE" in ws[m.window_idx].text else 0.02)
        assert len(res.findings) >= 1
        for f in res.findings:
            assert f.window_idx is not None
            assert "NEEDLE" in ws[f.window_idx].text
            assert f.severity is None and f.layer == "L2"
        assert all(len(r.json["windows"]) <= 128 for r in score_srv.requests)


# ---------------------------------------------------------------------------
# Review round 2: byte budgets, never-throw, per-call sha pin, options, URL hardening
# ---------------------------------------------------------------------------

CAP = 2 * 1024 * 1024


def capped(handler: Callable[[Req], Resp]) -> Callable[[Req], Resp]:
    def inner(req: Req) -> Resp:
        if len(req.raw) > CAP:
            return Resp(413, {"error": "payload_too_large"})
        return handler(req)

    return inner


def ru_words(n: int, tag: str) -> str:
    return " ".join(f"привет{tag}x{i}" for i in range(n))


async def test_b1_cyrillic_doc_against_2mib_cap() -> None:
    with serve(capped(tokenize_handler(word_offsets))) as srv:
        units = tuple(Unit(i=i, text=ru_words(50, f"u{i}")) for i in range(2400))
        tok = SidecarTokenizer(url=srv.url, timeout_ms=30000)
        ws = await windows(Doc(channel="transcript", units=units), opts(tok, 1024, 128))
        assert len(ws) > 100
        assert all(w.token_count <= 1024 for w in ws)
        assert len(srv.requests) > 3
        for r in srv.requests:
            assert len(r.raw) <= CAP
            assert len(r.json["texts"]) <= 256


async def test_b1_dense_cyrillic_score_batches_are_byte_bounded() -> None:
    with serve(capped(score_handler())) as srv:
        ws = tuple(
            Window(
                idx=k,
                unit_from=k,
                unit_to=k,
                token_count=1002,
                text=" ".join(f"длинноеслово{k}x{i}" for i in range(1000)),
            )
            for k in range(128)
        )
        det = HttpDetector(url=srv.url, model="horizon", timeout_ms=30000)
        res = await det.run(ws, DetectOptions(threshold=0.5))
        assert res.errors == ()
        assert [m.window_idx for m in res.window_meta] == [w.idx for w in ws]
        assert len(srv.requests) >= 2
        assert all(len(r.raw) <= 2_000_000 for r in srv.requests)


async def test_m1_single_text_over_budget_is_local_413() -> None:
    with serve(lambda _r: Resp(413, {"error": "payload_too_large"})) as srv:
        big = "я" * 1_200_000
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await expect_code(tok.count_tokens_batch([big]), "sidecar_413")
        await expect_code(tok.split_to_token_chunks(big, 10, 0), "sidecar_413")
        small = SidecarTokenizer(url=srv.url, timeout_ms=5000, max_body_bytes=1000)
        await expect_code(small.count_tokens_batch(["ok", "x" * 2000]), "sidecar_413")
        det = HttpDetector(url=srv.url, model="m", timeout_ms=5000, max_body_bytes=1000)
        res = await det.run((Window(idx=0, unit_from=0, unit_to=0, token_count=1, text="x" * 2000),))
        assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_413"),)
        assert srv.requests == []


async def test_batch_limits_and_defaults() -> None:
    with serve(tokenize_handler(word_offsets)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await tok.count_tokens_batch(["a"] * 300)
        assert [len(r.json["texts"]) for r in srv.requests] == [256, 44]
        srv.requests.clear()
        small = SidecarTokenizer(url=srv.url, timeout_ms=5000, max_body_bytes=400)
        res = await small.count_tokens_batch(["x" * 100] * 20)
        assert len(res.counts) == 20
        assert len(srv.requests) >= 5
        assert all(len(r.raw) <= 400 for r in srv.requests)
    with serve(score_handler()) as srv:
        await HttpDetector(url=srv.url, model="m", timeout_ms=5000).run(mk_windows(130))
        assert [len(r.json["windows"]) for r in srv.requests] == [128, 2]


async def test_lone_surrogate_fails_closed_locally() -> None:
    with serve(tokenize_handler(word_offsets)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await expect_code(tok.count_tokens_batch(["ok \ud800"]), "tokenizer_error")
        det = HttpDetector(url=srv.url, model="m", timeout_ms=5000)
        res = await det.run((Window(idx=0, unit_from=0, unit_to=0, token_count=1, text="\ud800"),))
        assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_error"),)
        assert srv.requests == []


async def test_never_throws_nonfinite_timeouts_and_foreign_errors() -> None:
    nan = float("nan")
    with serve(score_handler()) as srv:
        # Task 002-13 (C-11): construction rejects these; the run-time guard still covers a later attribute assignment.
        for timeout in (nan, float("inf"), None, "x"):
            with pytest.raises(ValueError):
                HttpDetector(url=srv.url, model="m", timeout_ms=timeout)  # type: ignore[arg-type]
            with pytest.raises(ValueError):
                SidecarTokenizer(url=srv.url, timeout_ms=timeout)  # type: ignore[arg-type]
            det = HttpDetector(url=srv.url, model="m")
            det.timeout_ms = timeout  # type: ignore[assignment]
            res = await det.run(mk_windows(1))
            assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_timeout"),)
            tok = SidecarTokenizer(url=srv.url)
            tok.timeout_ms = timeout  # type: ignore[assignment]
            await expect_code(tok.count_tokens_batch(["a"]), "tokenizer_timeout")
        det = HttpDetector(url=srv.url, model="m", timeout_ms=1000)
        for deadline in (nan, float("inf")):
            res = await det.run(mk_windows(1), DetectOptions(deadline_ms=deadline))  # type: ignore[arg-type]
            assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_timeout"),)
        tok2 = SidecarTokenizer(url=srv.url, timeout_ms=1000)
        await expect_code(tok2.count_tokens_batch(["a"], timeout_s=nan), "tokenizer_timeout")

    doc = doc_of((0, words(30)), (1, "b"))

    class Boom(OfflineTokenizer):
        async def count_tokens_batch(self, texts: Any, timeout_s: float | None = None) -> Any:
            raise RuntimeError("boom")

    class BoomSplit(OfflineTokenizer):
        async def split_to_token_chunks(self, *a: Any, **k: Any) -> Any:
            raise ValueError("boom")

    await expect_code(windows(doc, opts(Boom(), 10, 1)), "tokenizer_error")
    await expect_code(windows(doc, opts(BoomSplit(), 10, 1)), "tokenizer_error")
    for bad in ([None], [object()], "nope", None, [TokenChunk(text=1, char_from=0, char_to=1, tokens=1)]):  # type: ignore[arg-type]

        class BadChunks(OfflineTokenizer):
            async def split_to_token_chunks(self, *a: Any, _b: Any = bad, **k: Any) -> Any:
                return _b

        await expect_code(windows(doc, opts(BadChunks(), 10, 1)), "tokenizer_error")
    for overlap in (float("nan"), float("inf"), -1, 1.5, None, "3"):
        await expect_code(windows(doc, opts(OfflineTokenizer(), 10, overlap)), "tokenizer_error")  # type: ignore[arg-type]
    for mt in (0, -3, 1.5, float("nan"), None):
        await expect_code(windows(doc, opts(OfflineTokenizer(), mt, 1)), "tokenizer_error")  # type: ignore[arg-type]


async def test_construction_validation() -> None:
    for token in ("bad token", "tokén", "a,b", "\U0001f600"):
        with pytest.raises(ValueError):
            SidecarTokenizer(url="http://127.0.0.1:1", auth_token=token)
        with pytest.raises(ValueError):
            HttpDetector(url="http://127.0.0.1:1", model="m", auth_token=token)
    SidecarTokenizer(url="http://127.0.0.1:1", auth_token="Ab-._~+/09==")
    for bad in (0, -1, 1.5, float("nan"), float("inf"), "5", True):
        for kw in ("max_batch", "max_body_bytes"):
            with pytest.raises(ValueError):
                SidecarTokenizer(url="http://127.0.0.1:1", **{kw: bad})  # type: ignore[arg-type]
            with pytest.raises(ValueError):
                HttpDetector(url="http://127.0.0.1:1", model="m", **{kw: bad})  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            HttpDetector(url="http://127.0.0.1:1", model="m", max_tokens=bad)  # type: ignore[arg-type]


async def test_m3_sha_pinned_per_call_only() -> None:
    sha = SHA

    def handler(req: Req) -> Resp:
        return tokenize_handler(word_offsets, sha=sha)(req)

    with serve(handler) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000)
        await tok.count_tokens_batch(["a b"])
        sha = SHA2
        assert (await tok.count_tokens_batch(["a b"])).counts == (4,)
        assert len(await tok.split_to_token_chunks("a b", 5, 0)) == 1


def _bpe_count(t: str) -> int:
    n = 2
    first = True
    for ch in t:
        if ch == "\n":
            n += 1
        elif not ch.isspace():
            c = ord(ch)
            n += 1 if c < 0x80 else 2 if c < 0x10000 else 4
            if first:
                n += 1
        first = False
    return n


class _Bpe:
    def __init__(self) -> None:
        self.inner = OfflineTokenizer()

    async def count_tokens_batch(self, texts: Any, timeout_s: float | None = None) -> Any:
        return TokenCountBatchResult(
            counts=tuple(_bpe_count(t) for t in texts), special_token_overhead=2
        )

    async def split_to_token_chunks(
        self, text: str, max_tokens: int, overlap_tokens: int, timeout_s: float | None = None
    ) -> Any:
        return await self.inner.split_to_token_chunks(text, max_tokens, overlap_tokens)


async def test_windows_property_every_window_adds_new_unit() -> None:
    alphabet = ["", "!", "b　ß_ ", "　\tЯa", "abc", "x y", "q", "😀", "long words here", "z"]
    seed = 777

    def rnd() -> int:
        nonlocal seed
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        return seed

    ok = 0
    tok = _Bpe()
    for trial in range(200):
        n = 1 + rnd() % 14
        units = tuple(Unit(i=17 + k * 2, text=alphabet[rnd() % len(alphabet)]) for k in range(n))
        max_tokens = 7 + rnd() % 20
        overlap = rnd() % 6
        try:
            ws = await windows(Doc(channel="transcript", units=units), opts(tok, max_tokens, overlap))
        except TokenizerError:
            continue
        ok += 1
        covered: set[int] = set()
        prev: Window | None = None
        for w in ws:
            assert w.token_count <= max_tokens
            assert w.token_count == _bpe_count(w.text)
            covered.update(range(w.unit_from, w.unit_to + 1, 2))
            if prev and w.sub_char_from is None and prev.sub_char_from is None:
                assert w.unit_from > prev.unit_from, (trial, units)
                assert w.unit_to > prev.unit_to, (trial, units)
            prev = w
        assert len(covered) == n
    assert ok > 100


async def test_windows_trim_overlap_repro() -> None:
    units = tuple(
        Unit(i=i, text=t)
        for i, t in [(17, ""), (19, "!"), (21, ""), (24, "b　ß_ "), (25, ""), (27, "　\tЯa")]
    )
    ws = await windows(Doc(channel="transcript", units=units), opts(_Bpe(), 7, 1))
    for prev, cur in zip(ws, ws[1:], strict=False):
        assert cur.unit_to > prev.unit_to
        assert cur.unit_from > prev.unit_from
    assert ws[-1].unit_to == 27


async def test_windows_shrink_iteration_bound() -> None:
    inner = OfflineTokenizer()

    class T:
        def __init__(self, fn: Callable[[int, str], int]) -> None:
            self.fn = fn
            self.calls: list[int] = []

        async def count_tokens_batch(self, texts: Any, timeout_s: float | None = None) -> Any:
            base = await inner.count_tokens_batch(texts)
            return TokenCountBatchResult(
                counts=tuple(
                    self.fn(c, t) if len(t.split()) > 400 or c <= 1024 else c
                    for c, t in zip(base.counts, texts, strict=True)
                ),
                special_token_overhead=2,
            )

        async def split_to_token_chunks(self, text: str, m: int, o: int, timeout_s: Any = None) -> Any:
            self.calls.append(m)
            return await inner.split_to_token_chunks(text, m, o)

    doc = doc_of((0, words(3000)))
    never = T(lambda c, t: 1025 if len(t.split()) > 5 else c)
    await expect_code(windows(doc, opts(never, 1024, 0)), "tokenizer_error")
    assert len(never.calls) == 256
    slow = T(lambda c, t: 1025 if len(t.split()) > 799 else c)
    ws = await windows(doc, opts(slow, 1024, 0))
    assert len(slow.calls) == 224
    assert all(w.token_count <= 1024 for w in ws)


async def test_gappy_tokenizer_whose_chunks_fit_is_rejected() -> None:
    class Gappy:
        async def count_tokens_batch(self, texts: Any, timeout_s: float | None = None) -> Any:
            return TokenCountBatchResult(
                counts=tuple(14 if len(t.split()) > 6 else 4 for t in texts),
                special_token_overhead=2,
            )

        async def split_to_token_chunks(self, t: str, *a: Any, **k: Any) -> Any:
            return (
                TokenChunk(text=t[:8], char_from=0, char_to=8, tokens=3),
                # Both chunks fit (4 tokens each): only _validate_chunks can reject the gap w3..w6.
                TokenChunk(text=t[t.index("w7") :], char_from=t.index("w7"), char_to=len(t), tokens=3),
            )

    await expect_code(windows(doc_of((0, words(12))), opts(Gappy(), 10, 1)), "tokenizer_error")


async def test_url_hardening() -> None:
    def h(req: Req) -> Resp:
        return tokenize_handler(word_offsets)(req) if req.path.endswith("tokenize") else score_handler()(req)

    with serve(h) as srv:
        bad = [
            f"http://127.0.0.1:{srv.port}\\@evil.invalid",
            f"http://a@b@127.0.0.1:{srv.port}",
            "http:///x",
            "http://",
            f" http://127.0.0.1:{srv.port}",
            f"http://127.0.0.1:{srv.port}/\x00",
            f"http://127.0.0.1:{srv.port}/a\\b",
        ]
        for url in bad:
            with pytest.raises(ValueError):
                SidecarTokenizer(url=url, timeout_ms=1000)
            with pytest.raises(ValueError):
                HttpDetector(url=url, model="m", timeout_ms=1000)


async def test_empty_token_query_strip_empty_batch_partial_timeout() -> None:
    with serve(tokenize_handler(word_offsets)) as srv:
        tok = SidecarTokenizer(url=f"{srv.url}/base/?x=1#frag", timeout_ms=5000, auth_token="")
        res = await tok.count_tokens_batch([])
        assert res == TokenCountBatchResult(counts=(), special_token_overhead=2)
        assert len(srv.requests) == 1
        assert srv.requests[0].json["texts"] == [""]
        assert srv.requests[0].path == "/base/v1/tokenize"
        assert srv.requests[0].headers.get("authorization") is None
    with serve(score_handler()) as srv:
        det = HttpDetector(url=f"{srv.url}?q=1", model="m", timeout_ms=5000, auth_token="")
        await det.run(mk_windows(1))
        assert srv.requests[0].path == "/v1/score"
        assert srv.requests[0].headers.get("authorization") is None
    n = 0

    def handler(req: Req) -> Resp:
        nonlocal n
        n += 1
        return score_handler()(req) if n == 1 else Resp(hang=True)

    with serve(handler) as srv:
        det = HttpDetector(url=srv.url, model="m", timeout_ms=150, max_batch=2)
        res = await det.run(mk_windows(5), DetectOptions(threshold=0.5))
        assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_timeout"),)
        assert [m.window_idx for m in res.window_meta] == [0, 2]
        assert res.model_sha256 == SHA


async def test_deadline_zero_is_deadline_exceeded_without_request() -> None:
    with serve(score_handler()) as srv:
        det = HttpDetector(url=srv.url, model="m", timeout_ms=1000)
        for d in (0, -5):
            res = await det.run(mk_windows(1), DetectOptions(deadline_ms=d))
            assert res.errors == (DetectorError(source="sidecar:m", code="deadline_exceeded"),)
        assert srv.requests == []


async def test_slow_dripped_body_bounded_by_total_timeout() -> None:
    with serve(lambda _r: Resp(drip=True)) as srv:
        det = HttpDetector(url=srv.url, model="horizon", timeout_ms=300)
        # asyncio.wait_for is a hang guard: a real hang fails here instead of stalling the suite.
        res = await asyncio.wait_for(det.run(mk_windows(1)), 60)
        assert res.errors == only("sidecar_timeout")
        await asyncio.wait_for(
            expect_code(
                SidecarTokenizer(url=srv.url, timeout_ms=300).count_tokens_batch(["a"]),
                "tokenizer_timeout",
            ),
            60,
        )


async def test_trust_env_false_ignores_proxy_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(var, "http://127.0.0.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    with serve(score_handler()) as srv:
        res = await HttpDetector(url=srv.url, model="m", timeout_ms=3000).run(mk_windows(1))
        assert res.errors == ()
        assert len(srv.requests) == 1


async def test_detector_id_sanitized_by_code_point() -> None:
    assert HttpDetector(url="http://127.0.0.1:1", model="😀model").id == "sidecar:-model"
    assert HttpDetector(url="http://127.0.0.1:1", model="😀" * 128).id == "sidecar:" + "-" * 100


async def test_offline_static_table_vectors() -> None:
    res = await OfflineTokenizer().count_tokens_batch(
        [
            "\U00010940\U00010941\U00010942 x",
            "Hello, мир! 123_x",
            "ПриветЁ́ 日本語 한국어 ñandú",
            "a　b c\u2028d\te",
            "😀😀 ok",
            "\u0085x\u001fy",
        ]
    )
    assert res.counts == (6, 7, 6, 7, 5, 6)


async def test_windows_trim_overlap_else_branch() -> None:
    inner = OfflineTokenizer()

    class T:
        async def count_tokens_batch(self, texts: Any, timeout_s: float | None = None) -> Any:
            base = await inner.count_tokens_batch(texts)
            return TokenCountBatchResult(
                counts=tuple(
                    c + (5 if "X" in t and "\n" in t else 0)
                    for c, t in zip(base.counts, texts, strict=True)
                ),
                special_token_overhead=2,
            )

        async def split_to_token_chunks(self, text: str, m: int, o: int, timeout_s: Any = None) -> Any:
            return await inner.split_to_token_chunks(text, m, o)

    units = tuple(
        Unit(i=i, text=t) for i, t in enumerate(["a b c d", "e f g h", "i j k l", "X m n o", "p q r s"])
    )
    ws = await windows(Doc(channel="transcript", units=units), opts(T(), 12, 4))
    assert [(w.unit_from, w.unit_to) for w in ws] == [(0, 1), (1, 2), (3, 3), (4, 4)]
    assert all(w.token_count <= 12 for w in ws)


async def test_windows_recount_slices_bounded() -> None:
    inner = OfflineTokenizer()
    sizes: list[int] = []

    class T:
        async def count_tokens_batch(self, texts: Any, timeout_s: float | None = None) -> Any:
            sizes.append(len(texts))
            return await inner.count_tokens_batch(texts)

        async def split_to_token_chunks(self, text: str, m: int, o: int, timeout_s: Any = None) -> Any:
            return await inner.split_to_token_chunks(text, m, o)

    units = tuple(Unit(i=i, text=words(10, f"u{i}_")) for i in range(100))
    ws = await windows(Doc(channel="transcript", units=units), opts(T(), 12, 0))
    assert len(ws) == 100
    assert sizes[0] == 100
    assert all(n <= 32 for n in sizes[1:])
    assert sum(sizes[1:]) == 100


async def test_expected_model_sha256_mismatch_yields_error_and_no_findings() -> None:
    """TC-E2E-02."""
    a, b = "a" * 64, "b" * 64
    with serve(score_handler(sha=b)) as srv:
        det = HttpDetector(url=srv.url, model="m", timeout_ms=5000, expected_model_sha256=a)
        res = await det.run(mk_windows(4), DetectOptions(threshold=0.5))
        assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_error"),)
        assert res.findings == ()
        assert res.window_meta == ()
        assert res.model_sha256 is None
    calls = 0

    def flip(req: Req) -> Resp:
        nonlocal calls
        calls += 1
        return score_handler(sha=a if calls == 1 else b)(req)

    with serve(flip) as srv:
        det = HttpDetector(url=srv.url, model="m", timeout_ms=5000, max_batch=2, expected_model_sha256=a)
        res = await det.run(mk_windows(4), DetectOptions(threshold=0.0))
        assert res.errors == (DetectorError(source="sidecar:m", code="sidecar_error"),)
        assert res.findings == ()
        assert res.window_meta == ()
    with serve(score_handler(sha=a)) as srv:
        det = HttpDetector(url=srv.url, model="m", timeout_ms=5000, expected_model_sha256=a)
        res = await det.run(mk_windows(4), DetectOptions(threshold=0.5))
        assert res.errors == ()
        assert len(res.findings) == 1
    with serve(tokenize_handler(word_offsets, sha=b)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000, expected_model_sha256=a)
        await expect_code(tok.count_tokens_batch(["a b"]), "tokenizer_error")
        await expect_code(tok.split_to_token_chunks("a b", 1, 0), "tokenizer_error")
    with serve(tokenize_handler(word_offsets, sha=a)) as srv:
        tok = SidecarTokenizer(url=srv.url, timeout_ms=5000, expected_model_sha256=a)
        assert (await tok.count_tokens_batch(["a b"])).counts == (4,)


# ---------------------------------------------------------------------------
# Task 002-13: HttpDetector construction checks for revision and max_tokens (AC-6.7).
# ---------------------------------------------------------------------------


def test_t13_http_detector_revision_and_max_tokens_checks() -> None:
    base = {"url": "https://example.com", "model": "m"}
    assert HttpDetector(**base, revision="r1", max_tokens=7).revision == "r1"
    assert HttpDetector(**base, max_tokens=2**53 - 1).max_tokens == 2**53 - 1
    assert HttpDetector(**base).revision == "m"
    for revision in ("", "a\x1cb", "a\u2028b", "a\x85b", "a\rb", "a\u200bb", "x" * 129, "\ud83d", 1, True):
        with pytest.raises(ValueError):
            HttpDetector(**base, revision=revision)  # type: ignore[arg-type]
    for max_tokens in (0, -1, 1.5, 1.0, float("nan"), float("inf"), 2**53, True, False, "5", None):
        with pytest.raises(ValueError):
            HttpDetector(**base, max_tokens=max_tokens)  # type: ignore[arg-type]
