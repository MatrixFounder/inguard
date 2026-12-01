"""CLI entrypoint (`python -m inguard.sidecar`).

Forces `HF_HUB_OFFLINE=1` and `ORT_DISABLE_TELEMETRY=1` before any runtime library import, verifies model artifacts, then
binds Uvicorn on loopback by default. A non-loopback `--host` needs `INGUARD_AUTH_TOKEN` (>= 32 characters)
or the explicit opt-in `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` (rule C-9).
"""

from __future__ import annotations

import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

import argparse  # noqa: E402
from collections.abc import Mapping, Sequence  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
from typing import Any  # noqa: E402

from inguard._loopback import is_loopback_bind_host  # noqa: E402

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
        type=str,
        default=None,
        help=f"Bind TCP port, 1..65535 (overrides INGUARD_PORT; default: {DEFAULT_PORT}).",
    )
    return parser


_PORT_RE = re.compile(r"[1-9][0-9]{0,4}")


def _checked_port(raw: str, source: str) -> int:
    if _PORT_RE.fullmatch(raw) is None or int(raw) > 65535:
        raise ValueError(f"{source} must be a decimal port in 1..65535")
    return int(raw)


def resolve_port(cli_port: str | None, environ: Mapping[str, str]) -> int:
    """Resolve the bind port (rule C-9): `--port`, then `INGUARD_PORT`, then `8080`.

    Each value that is present is validated (`^[1-9][0-9]{0,4}$`, at most `65535`), also an
    `INGUARD_PORT` that `--port` overrides.

    Raises:
        ValueError: A present value is not a canonical port (maps to `invalid_configuration`).
    """
    env_raw = environ.get("INGUARD_PORT")
    env_port = _checked_port(env_raw, "INGUARD_PORT") if env_raw is not None else None
    if cli_port is not None:
        return _checked_port(cli_port, "--port")
    return env_port if env_port is not None else DEFAULT_PORT


def parse_opt_in(raw: str | None) -> bool:
    """Parse `INGUARD_ALLOW_UNAUTHENTICATED_BIND`: unset or empty is `False`, `"1"` is `True`.

    Raises:
        ValueError: Any other value, `0` and `false` included (maps to `invalid_configuration`).
    """
    if raw is None or raw == "":
        return False
    if raw == "1":
        return True
    raise ValueError("INGUARD_ALLOW_UNAUTHENTICATED_BIND must be unset, empty or 1")


def check_bind_guard(host: str, token: str, opt_in: bool) -> str | None:
    """Rule C-9 bind guard (CLI only).

    Args:
        host: `--host` value.
        token: Validated `INGUARD_AUTH_TOKEN` (empty = none).
        opt_in: Parsed value of `parse_opt_in`.

    Returns:
        `"auth_token_required"` for a non-loopback host with no token and the opt-in off, else `None`.
    """
    if not is_loopback_bind_host(host) and token == "" and not opt_in:
        return "auth_token_required"
    return None


def _serve(app: Any, host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")


def _fail(code: str, detail: str | None = None) -> int:
    """Print one `startup_failed` JSON line. `detail` is an exception *type name* only.

    Raises:
        ValueError: `code` is outside `STARTUP_FAILURE_CODES` (a programming error).
    """
    from inguard.sidecar.model import STARTUP_FAILURE_CODES

    if code not in STARTUP_FAILURE_CODES:  # explicit `if`, not `assert`: `python -O` strips asserts
        raise ValueError(f"unknown startup failure code: {code!r}")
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
    from inguard.sidecar.endpoints import log_event
    from inguard.sidecar.middleware import auth_token_from_env, max_body_bytes_from_env
    from inguard.sidecar.model import (
        SidecarError,
        WindowExceedsMaxTokens,
        config_from_env,
        load_model,
    )

    try:
        config = config_from_env(model_dir=args.model_dir)
    except SidecarError as exc:
        return _fail(exc.code)
    except ValueError:
        return _fail("invalid_configuration")
    try:  # validate hardening env before the (slow) model load
        max_body_bytes_from_env()
        token = auth_token_from_env()
        opt_in = parse_opt_in(os.environ.get("INGUARD_ALLOW_UNAUTHENTICATED_BIND"))
        port = resolve_port(args.port, os.environ)
    except ValueError:
        return _fail("invalid_configuration")
    guard_code = check_bind_guard(args.host, token, opt_in)  # nothing bound, no model loaded yet
    if guard_code is not None:
        return _fail(guard_code)
    waived = opt_in and check_bind_guard(args.host, token, False) is not None
    try:
        model = load_model(config)  # verifies sha256 / containment before anything binds
    except WindowExceedsMaxTokens as exc:  # warm-up overflow is a load error (rule C-9 step 5)
        return _fail("model_load_failed", type(exc).__name__)
    except SidecarError as exc:
        return _fail(exc.code)
    except Exception as exc:  # unparseable tokenizer/ONNX, input-mismatched model (warm-up), ...
        return _fail("model_load_failed", type(exc).__name__)
    if waived:  # rule C-9 step 6: the opt-in waived the guard
        log_event("unauthenticated_bind_allowed", level=logging.WARNING)
    try:
        app = create_app(config, model)  # reads INGUARD_MAX_BODY_BYTES / INGUARD_AUTH_TOKEN
    except ValueError:
        return _fail("invalid_configuration")
    _serve(app, args.host, port)
    return 0


__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "build_arg_parser",
    "check_bind_guard",
    "main",
    "parse_opt_in",
    "resolve_port",
]


if __name__ == "__main__":
    raise SystemExit(main())
