"""Public `inguard.detectors` package barrel.

Re-exports windowing, tokenizers, HTTP classifier, LLM judge, `detect`, and
all detector interfaces without importing `inguard.core`.
"""

from __future__ import annotations

from inguard.detectors.http import (
    HttpDetector,
    OfflineTokenizer,
    SidecarTokenizer,
    WindowsOptions,
    windows,
)
from inguard.detectors.judge import LlmJudge, detect
from inguard.detectors.types import (
    Detector,
    DetectorError,
    DetectOptions,
    DetectResult,
    DetectRetryContext,
    Doc,
    DropReason,
    ErrorCode,
    Finding,
    JudgeRequest,
    JudgeResponse,
    JudgeTransport,
    Lang,
    TokenChunk,
    TokenCountBatchResult,
    Tokenizer,
    TokenizerError,
    TokenizerErrorCode,
    Unit,
    Window,
    WindowMeta,
)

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
    "HttpDetector",
    "JudgeRequest",
    "JudgeResponse",
    "JudgeTransport",
    "Lang",
    "LlmJudge",
    "OfflineTokenizer",
    "SidecarTokenizer",
    "TokenChunk",
    "TokenCountBatchResult",
    "Tokenizer",
    "TokenizerError",
    "TokenizerErrorCode",
    "Unit",
    "Window",
    "WindowMeta",
    "WindowsOptions",
    "detect",
    "windows",
]
