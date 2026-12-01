"""Option validators of the detector clients and `LlmJudge` (rules C-10 and C-11).

Internal module. `check_expected_model_sha256` is implemented (Task 002-08). STUB (Task 002-03):
`check_revision` and `check_max_tokens` return without raising; Task 002-13 implements them.
"""

from __future__ import annotations

import re

_SHA256_RE = re.compile(r"[0-9a-f]{64}")


def check_revision(value: object) -> None:
    """`revision` must be a string of 1..128 code points from the identifier pattern.

    No line terminator (`\\n`, `\\u2028`, `\\x1c`, ...) and no invisible or format character (C-11).

    Raises:
        ValueError: For a bad value (once implemented). STUB: never raises.
    """
    del value


def check_max_tokens(value: object) -> None:
    """`max_tokens` must be a positive safe integer: an `int` from 1 to 2**53-1 (not a `bool`, `str`, or `float`, even `1.0`).

    Raises:
        ValueError: For a bad value (once implemented). STUB: never raises.
    """
    del value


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
