"""Detector, tokenizer, and `JudgeTransport` contracts for `inguard.detectors`.

Imports leaf domain types strictly from `inguard._types` (zero `core` imports)
to preserve an acyclic `core -> detectors` module graph.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from inguard._types import (
    DetectorError,
    Doc,
    DropReason,
    ErrorCode,
    Finding,
    Lang,
    Unit,
    Window,
)


TokenizerErrorCode = Literal[
    "tokenizer_error",
    "tokenizer_timeout",
    "sidecar_401",
    "sidecar_413",
    "sidecar_5xx",
    "window_exceeds_max_tokens",
]


class TokenizerError(RuntimeError):
    """Typed error raised by `Tokenizer` implementations carrying a closed `ErrorCode`.

    `code` is one of `tokenizer_error`, `tokenizer_timeout`, `sidecar_401`, `sidecar_413`,
    `sidecar_5xx`, `window_exceeds_max_tokens` (a subset of `ErrorCode`).
    """

    def __init__(self, code: TokenizerErrorCode, message: str | None = None) -> None:
        super().__init__(code if message is None else message)
        self.code: TokenizerErrorCode = code

    def __reduce__(self) -> tuple[type, tuple[str, str], dict[str, object] | None]:
        # Pickle / copy: `args` holds only the message, but `__init__` takes the code first. The
        # instance state (`code`, `__notes__`, extra attributes) travels as BaseException's default does.
        return (type(self), (self.code, str(self)), self.__dict__ or None)


@dataclass(frozen=True)
class TokenCountBatchResult:
    """Batch token counts with special-token overhead returned by `Tokenizer`."""

    counts: tuple[int, ...]
    special_token_overhead: int


@dataclass(frozen=True)
class TokenChunk:
    """Sub-window text chunk mapped to normalized Unicode code-point offsets."""

    text: str
    char_from: int
    char_to: int
    tokens: int


class Tokenizer(Protocol):
    """Async tokenizer protocol supporting batch counts and giant-unit splitting."""

    async def count_tokens_batch(
        self,
        texts: Sequence[str],
        timeout_s: float | None = None,
    ) -> TokenCountBatchResult:
        """Count tokens for each string in `texts` with special tokens included."""
        ...

    async def split_to_token_chunks(
        self,
        text: str,
        max_tokens: int,
        overlap_tokens: int,
        timeout_s: float | None = None,
    ) -> tuple[TokenChunk, ...]:
        """Split a giant normalized unit into chunks bounded by `max_tokens`."""
        ...


@dataclass(frozen=True)
class WindowMeta:
    """Per-window scoring or judge telemetry returned in `DetectResult`."""

    window_idx: int
    score: float | None = None
    latency_ms: float | None = None
    call_id: str | None = None
    nonce_sha256: str | None = None


@dataclass(frozen=True)
class DetectRetryContext:
    """A5 retry metadata passed to a judge detector on `attempt > 1`."""

    attempt: int
    reasons: tuple[DropReason, ...] = ()


@dataclass(frozen=True)
class DetectOptions:
    """Runtime execution options for `Detector.run` and `detect`."""

    threshold: float | None = None
    deadline_ms: int | None = None
    retry: DetectRetryContext | None = None
    max_units: int | None = None
    """Max consecutive units a judge quote may span (`{{MAX_UNITS}}` of `wi63-v2`); wired by Task 002-14."""


@dataclass(frozen=True)
class DetectResult:
    """Detection findings, model digest, window telemetry, and closed errors."""

    findings: tuple[Finding, ...] = ()
    model_sha256: str | None = None
    window_meta: tuple[WindowMeta, ...] = ()
    errors: tuple[DetectorError, ...] = ()


class Detector(Protocol):
    """Async detector protocol implemented by `HttpDetector` and `LlmJudge`."""

    @property
    def id(self) -> str:
        """Stable detector identifier (e.g. `'sidecar:horizon'`, `'judge:wi63-v2'`)."""
        ...

    @property
    def revision(self) -> str:
        """Pinned model or rubric revision identifier."""
        ...

    @property
    def max_tokens(self) -> int:
        """Maximum accepted window token length (including special tokens)."""
        ...

    async def run(
        self,
        ws: Sequence[Window],
        opts: DetectOptions | None = None,
    ) -> DetectResult:
        """Evaluate normalized windows and return findings plus closed error codes."""
        ...


@dataclass(frozen=True)
class JudgeRequest:
    """Outbound structured-output request passed to consumer `JudgeTransport`."""

    purpose: Literal["guard"]
    system: str
    user: str
    json_schema: Mapping[str, Any]
    deadline_ms: int
    attempt: int


@dataclass(frozen=True)
class JudgeResponse:
    """Inbound structured-output reply returned by consumer `JudgeTransport`."""

    json: Any
    call_id: str | None = None


JudgeTransport = Callable[[JudgeRequest], Awaitable[JudgeResponse]]


__all__ = [
    "DetectOptions",
    "DetectResult",
    "DetectRetryContext",
    "Detector",
    "DetectorError",
    "Doc",
    "DropReason",
    "ErrorCode",
    "Finding",
    "JudgeRequest",
    "JudgeResponse",
    "JudgeTransport",
    "Lang",
    "TokenChunk",
    "TokenCountBatchResult",
    "Tokenizer",
    "TokenizerError",
    "TokenizerErrorCode",
    "Unit",
    "Window",
    "WindowMeta",
]
