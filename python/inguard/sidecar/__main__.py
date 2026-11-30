"""CLI entrypoint (`python -m inguard.sidecar`).

Forces `HF_HUB_OFFLINE=1` and `ORT_DISABLE_TELEMETRY=1` before any runtime library import, verifies model artifacts, then
binds Uvicorn on loopback by default.
"""

from __future__ import annotations

import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

import argparse  # noqa: E402
from collections.abc import Sequence  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import sys  # noqa: E402
from typing import Any  # noqa: E402

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for `python -m inguard.sidecar`."""
    parser = argparse.ArgumentParser(
        prog="python -m inguard.sidecar",
        description="Run the isolated inguard ONNX classifier sidecar.",
    )
    parser.add_argument(
        "--model-dir",
        type=str,
        default=None,
        help="Path to local read-only model mirror directory (overrides INGUARD_MODEL_DIR).",
    )
    parser.add_argument(
        "--host",
        type=str,
        default=DEFAULT_HOST,
        help=f"Bind host interface (default: {DEFAULT_HOST}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Bind TCP port (default: {DEFAULT_PORT}).",
    )
    return parser


def _serve(app: Any, host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")


def _fail(code: str, detail: str | None = None) -> int:
    """Print one `startup_failed` JSON line. `detail` is an exception *type name* only."""
    line: dict[str, str] = {"event": "startup_failed", "error": code}
    if detail is not None:
        line["detail"] = detail
    print(json.dumps(line), file=sys.stderr, flush=True)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Verify artifacts, then serve. Returns non-zero (without binding) on startup failure."""
    args = build_arg_parser().parse_args(list(argv) if argv is not None else None)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)

    from inguard.sidecar.app import create_app
    from inguard.sidecar.middleware import auth_token_from_env, max_body_bytes_from_env
    from inguard.sidecar.model import SidecarError, config_from_env, load_model

    try:
        config = config_from_env(model_dir=args.model_dir)
    except SidecarError as exc:
        return _fail(exc.code)
    except ValueError:
        return _fail("invalid_configuration")
    try:  # validate hardening env before the (slow) model load
        max_body_bytes_from_env()
        auth_token_from_env()
    except ValueError:
        return _fail("invalid_configuration")
    try:
        model = load_model(config)  # verifies sha256 / containment before anything binds
    except SidecarError as exc:
        return _fail(exc.code)
    except Exception as exc:  # unparseable tokenizer/ONNX, input-mismatched model (warm-up), ...
        return _fail("model_load_failed", type(exc).__name__)
    try:
        app = create_app(config, model)  # reads INGUARD_MAX_BODY_BYTES / INGUARD_AUTH_TOKEN
    except ValueError:
        return _fail("invalid_configuration")
    _serve(app, args.host, args.port)
    return 0


__all__ = ["DEFAULT_HOST", "DEFAULT_PORT", "build_arg_parser", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
