"""RFC 8785 (JCS) canonical JSON serialization and SHA-256 helpers.

Matches `ts/src/_canonical.ts` byte-for-byte: emits raw UTF-8 for non-ASCII
characters while escaping `\"`, `\\`, and `U+0000..U+001F`, formats numbers per
ECMA-262 `Number::toString` (`1.0 -> 1`, `-0.0 -> 0`, `1e20 -> 100000000000000000000`),
sorts object keys by UTF-16 code units (`key.encode("utf-16-be")`), and rejects
`NaN`, `Infinity`, `-Infinity`, and integers overflowing float64 with
`CanonicalError("non_canonical_number")`.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import math
from typing import Any, Literal

CanonicalErrorCode = Literal["non_canonical_number"]

_MAX_DEPTH = 256

_CONTROL_ESCAPES: dict[int, str] = {
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
    0x22: '\\"',
    0x5C: "\\\\",
}


class CanonicalError(ValueError):
    """Typed error raised when a value cannot be serialized per RFC 8785."""

    def __init__(self, code: CanonicalErrorCode, message: str | None = None) -> None:
        super().__init__(code if message is None else message)
        self.code: CanonicalErrorCode = code

    def __reduce__(self) -> tuple[type, tuple[str, str], dict[str, object] | None]:
        # Pickle / copy: `args` holds only the message, but `__init__` takes the code first. The
        # instance state (`code`, `__notes__`, extra attributes) travels as BaseException's default does.
        return (type(self), (self.code, str(self)), self.__dict__ or None)


def _serialize_string(text: str) -> str:
    parts: list[str] = ['"']
    for ch in text:
        code = ord(ch)
        escaped = _CONTROL_ESCAPES.get(code)
        if escaped is not None:
            parts.append(escaped)
        elif code < 0x20:
            parts.append(f"\\u00{code:02x}")
        elif 0xD800 <= code <= 0xDFFF:
            raise TypeError("Lone UTF-16 surrogate cannot be encoded as UTF-8")
        else:
            parts.append(ch)
    parts.append('"')
    return "".join(parts)


def _format_jcs_float(num: float) -> str:
    """Format a finite IEEE 754 float per ECMA-262 §6.1.6.1.20 / RFC 8785 §3.2.2.3."""
    if not math.isfinite(num):
        raise CanonicalError("non_canonical_number", f"Non-finite number: {float.__repr__(num)}")
    if num == 0.0:
        return "0"

    sign = "-" if num < 0.0 else ""
    abs_num = -num if num < 0.0 else num
    raw = float.__repr__(abs_num)

    if "e" in raw or "E" in raw:
        mantissa, exp_str = raw.lower().split("e", 1)
        exp = int(exp_str)
    else:
        mantissa = raw
        exp = 0

    if "." in mantissa:
        int_part, frac_part = mantissa.split(".", 1)
        digits = int_part + frac_part
        exp -= len(frac_part)
    else:
        digits = mantissa

    digits = digits.lstrip("0")
    stripped = digits.rstrip("0")
    exp += len(digits) - len(stripped)
    s = stripped
    k = len(s)
    n = exp + k  # |num| = 0.(s) * 10^n

    if k <= n <= 21:
        body = s + ("0" * (n - k))
    elif 0 < n <= 21:
        body = f"{s[:n]}.{s[n:]}"
    elif -6 < n <= 0:
        body = "0." + ("0" * (-n)) + s
    else:
        sci_exp = n - 1
        exp_sign = "+" if sci_exp > 0 else "-"
        if k == 1:
            body = f"{s}e{exp_sign}{abs(sci_exp)}"
        else:
            body = f"{s[0]}.{s[1:]}e{exp_sign}{abs(sci_exp)}"

    return f"{sign}{body}"


def _serialize_int(num: int) -> str:
    """Serialize an int through its IEEE-754 double value (JCS / `JSON.parse` parity)."""
    base = int.__int__(num)  # exact-int copy; ignores subclass overrides
    try:
        as_float = float(base)
    except OverflowError as exc:
        raise CanonicalError("non_canonical_number", "Integer overflows IEEE 754 float64") from exc
    return _format_jcs_float(as_float)


def _utf16_sort_key(key: str) -> bytes:
    try:
        return key.encode("utf-16-be")
    except UnicodeEncodeError as exc:
        raise TypeError("Object key contains lone UTF-16 surrogate") from exc


def _serialize_value(value: Any, seen: set[int], depth: int) -> str:
    if depth > _MAX_DEPTH:
        raise TypeError(f"Maximum canonical JSON nesting depth ({_MAX_DEPTH}) exceeded")

    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return _serialize_int(value)
    if isinstance(value, float):
        return _format_jcs_float(float.__float__(value))
    if isinstance(value, str):
        return _serialize_string(value)

    if isinstance(value, (list, tuple)):
        obj_id = id(value)
        if obj_id in seen:
            raise TypeError("Cyclic structure cannot be serialized as canonical JSON")
        seen.add(obj_id)
        try:
            items = [_serialize_value(item, seen, depth + 1) for item in value]
            return f"[{','.join(items)}]"
        finally:
            seen.discard(obj_id)

    if isinstance(value, Mapping):
        obj_id = id(value)
        if obj_id in seen:
            raise TypeError("Cyclic structure cannot be serialized as canonical JSON")
        seen.add(obj_id)
        try:
            keys: list[str] = []
            for k in value.keys():
                if not isinstance(k, str):
                    raise TypeError(f"JSON object keys must be strings, got {type(k).__name__}")
                keys.append(k)
            keys.sort(key=_utf16_sort_key)
            entries = [
                f"{_serialize_string(k)}:{_serialize_value(value[k], seen, depth + 1)}"
                for k in keys
            ]
            return f"{{{','.join(entries)}}}"
        finally:
            seen.discard(obj_id)

    raise TypeError(f"Unsupported non-JSON value of type {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """Serialize `value` into RFC 8785 (JCS) canonical UTF-8 JSON.

    Args:
        value: JSON-compatible Python value.

    Returns:
        Canonical UTF-8 JSON string.
    """
    return _serialize_value(value, set(), 0)


def sha256_utf8(text: str) -> str:
    """Compute lowercase 64-hex SHA-256 over UTF-8 bytes of `text`.

    Args:
        text: Input string to digest.

    Returns:
        Lowercase 64-character hex SHA-256 digest.
    """
    if not isinstance(text, str):
        raise TypeError(f"Expected str for sha256_utf8, got {type(text).__name__}")
    try:
        encoded = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise TypeError("Lone UTF-16 surrogate cannot be encoded as UTF-8") from exc
    return hashlib.sha256(encoded).hexdigest()


def sha256_canonical(value: Any) -> str:
    """Compute lowercase 64-hex SHA-256 over RFC 8785 canonical JSON of `value`.

    Args:
        value: JSON-compatible Python value.

    Returns:
        Lowercase 64-character hex SHA-256 digest.
    """
    return sha256_utf8(canonical_json(value))


__all__ = [
    "CanonicalError",
    "CanonicalErrorCode",
    "canonical_json",
    "sha256_canonical",
    "sha256_utf8",
]
