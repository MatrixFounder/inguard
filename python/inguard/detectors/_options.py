"""Option validators of the detector clients and `LlmJudge` (rules C-10 and C-11).

Internal module. `check_expected_model_sha256` (Task 002-08), `check_revision` and
`check_max_tokens` (Task 002-13) are implemented.
"""

from __future__ import annotations

import re

_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_MAX_SAFE_INTEGER = 2**53 - 1
_MAX_TIMEOUT_MS = 2**31 - 1  # the largest delay a Node timer honours; TS applies the same bound
# Single-line identifier pattern of ARCHITECTURE section 4.1.
_IDENT_FORBIDDEN_RE = re.compile(
    r"[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff\ud800-\udfff]"
)


def check_revision(value: object) -> str:
    """`revision` must be a string of 1..128 code points from the identifier pattern.

    No line terminator (`\\n`, `\\u2028`, `\\x1c`, ...) and no invisible or format character (C-11).
    The value is read once and checked on an exact-`str` copy, which is returned: a `str` subclass
    (or an object faking `__class__`) cannot change the verdict or be stored.

    Returns:
        The exact-`str` copy of `value`.

    Raises:
        ValueError: For a bad value.
    """
    return _identifier("revision", value)


def check_model(value: object) -> str:
    """`model` of `HttpDetector` follows the `revision` rule (it is the default `revision` and part of the id).

    Returns:
        The exact-`str` copy of `value`.

    Raises:
        ValueError: For a bad value.
    """
    return _identifier("model", value)


def _identifier(name: str, value: object) -> str:
    if not issubclass(type(value), str):
        raise ValueError(f"{name} must be a single-line identifier of 1..128 code points")
    plain = str.encode(value, "utf-8", "surrogatepass").decode("utf-8", "surrogatepass")  # type: ignore[call-overload]
    if not 1 <= len(plain) <= 128 or _IDENT_FORBIDDEN_RE.search(plain) is not None:
        raise ValueError(f"{name} must be a single-line identifier of 1..128 code points")
    return plain


def exact_str(value: str) -> str:
    """Exact-`str` copy of a `str` (or subclass) that has already passed its pattern check."""
    return str.encode(value, "utf-8", "surrogatepass").decode("utf-8", "surrogatepass")


def check_max_tokens(value: object) -> int:
    """`max_tokens` must be a positive safe integer: an `int` from 1 to 2**53-1 (not a `bool`, `str`, or `float`, even `1.0`).

    Returns:
        The exact-`int` copy of `value`.

    Raises:
        ValueError: For a bad value.
    """
    return _positive_safe_int("max_tokens", value)


def check_max_batch(value: object) -> int:
    """`max_batch` must be a positive safe integer (rule C-11); `None` is rejected."""
    return _positive_safe_int("max_batch", value)


def check_max_body_bytes(value: object) -> int:
    """`max_body_bytes` must be a positive safe integer (rule C-11); `None` is rejected."""
    return _positive_safe_int("max_body_bytes", value)


def check_timeout_ms(value: object) -> int:
    """`timeout_ms` of the sidecar clients must be a positive integer of at most 2**31-1 (rule C-11); `None` is rejected.

    Returns:
        The exact-`int` copy of `value`.

    Raises:
        ValueError: For a bad value.
    """
    return _positive_safe_int("timeout_ms", value, _MAX_TIMEOUT_MS)


def _positive_safe_int(name: str, value: object, upper: int = _MAX_SAFE_INTEGER) -> int:
    t = type(value)
    if issubclass(t, bool) or not issubclass(t, int):
        raise ValueError(f"{name} must be a positive safe integer")
    plain = int.__add__(value, 0)  # type: ignore[arg-type]  # exact int: a subclass cannot override the comparison
    if not 1 <= plain <= upper:
        raise ValueError(f"{name} must be a positive safe integer" + (f" of at most {upper}" if upper != _MAX_SAFE_INTEGER else ""))
    return plain


def check_expected_model_sha256(value: object) -> None:
    """`expected_model_sha256` must be a `str` of exactly 64 lowercase hex characters (C-10).

    `None` means the option is absent. `fullmatch` never accepts a trailing line feed.

    Raises:
        ValueError: For a value that is not a 64-lowercase-hex `str`.
    """
    if value is None:
        return
    if not isinstance(value, str) or _SHA256_RE.fullmatch(value) is None:
        raise ValueError("expected_model_sha256 must be 64 lowercase hex characters")
