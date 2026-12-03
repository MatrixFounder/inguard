"""Public `inguard.sidecar` package barrel."""

from __future__ import annotations

from inguard.sidecar.app import create_app
from inguard.sidecar.middleware import BearerAuthMiddleware, MaxBodySizeMiddleware
from inguard.sidecar.model import (
    DEFAULT_HORIZON_MODEL_SHA256,
    DEFAULT_HORIZON_TOKENIZER_SHA256,
    DEFAULT_MODEL_FILE,
    STARTUP_FAILURE_CODES,
    TOKENIZER_SHA256_UNPINNED,
    LoadedModel,
    SidecarConfig,
    SidecarError,
    SidecarErrorCode,
    load_model,
    verify_model_artifacts,
)

__all__ = [
    "BearerAuthMiddleware",
    "DEFAULT_HORIZON_MODEL_SHA256",
    "DEFAULT_HORIZON_TOKENIZER_SHA256",
    "DEFAULT_MODEL_FILE",
    "STARTUP_FAILURE_CODES",
    "TOKENIZER_SHA256_UNPINNED",
    "LoadedModel",
    "MaxBodySizeMiddleware",
    "SidecarConfig",
    "SidecarError",
    "SidecarErrorCode",
    "create_app",
    "load_model",
    "verify_model_artifacts",
]
