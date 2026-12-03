"""Starlette application factory for `inguard.sidecar`.

Wires `GET /healthz`, `POST /v1/tokenize`, and `POST /v1/score`. The model is loaded in the
ASGI lifespan (or injected pre-verified by the CLI); until then the app is unready and
`/healthz` returns `503`. `MaxBodySizeMiddleware` (`413`) and, when `INGUARD_AUTH_TOKEN` is non-empty,
`BearerAuthMiddleware` (`401`) wrap the routes; auth is the outer layer so unauthenticated
clients never trigger body reads.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

import anyio.to_thread
from starlette.applications import Starlette
from starlette.routing import Route

from inguard.sidecar.endpoints import healthz, log_event, score, tokenize
from inguard.sidecar.middleware import (
    BearerAuthMiddleware,
    MaxBodySizeMiddleware,
    auth_token_from_env,
    max_body_bytes_from_env,
)
from inguard.sidecar.model import LoadedModel, SidecarConfig, is_tokenizer_unpinned, load_model


def create_app(config: SidecarConfig, model: LoadedModel | None = None) -> Starlette:
    """Create a Starlette ASGI app exposing the three sidecar HTTP routes.

    Args:
        config: Sidecar model configuration attached to `app.state.config`.
        model: Optional already verified/loaded model (CLI path). When omitted, the model is
            verified and loaded during ASGI lifespan startup; failure aborts startup.

    Returns:
        Configured `Starlette` ASGI application.

    Raises:
        ValueError: `INGUARD_MAX_BODY_BYTES` is not a positive integer.
    """

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        app.state.semaphore = asyncio.Semaphore(max(1, config.max_concurrency))
        if is_tokenizer_unpinned(config.expected_tokenizer_sha256):
            log_event("tokenizer_pin_disabled", level=logging.WARNING)
        if app.state.model is None:
            app.state.model = await anyio.to_thread.run_sync(load_model, config)
            log_event("model_loaded", model_sha256=app.state.model.model_sha256)
        yield

    routes = [
        Route("/healthz", healthz, methods=["GET"]),
        Route("/v1/tokenize", tokenize, methods=["POST"]),
        Route("/v1/score", score, methods=["POST"]),
    ]
    app = Starlette(routes=routes, lifespan=lifespan)
    # Starlette wraps in reverse order: the last added is outermost (auth runs first).
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=max_body_bytes_from_env())
    app.add_middleware(BearerAuthMiddleware, token=auth_token_from_env())
    app.state.config = config
    app.state.model = model
    app.state.semaphore = None  # created in lifespan (bound to the serving loop)
    return app


__all__ = ["create_app"]
