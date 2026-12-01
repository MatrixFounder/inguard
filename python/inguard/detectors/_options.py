"""Option validators of the detector clients and `LlmJudge` (rules C-10 and C-11).

Internal module. STUB (Task 002-03): every function returns without raising. Task 002-08
implements `check_expected_model_sha256`; Task 002-13 implements `check_revision` and
`check_max_tokens`.
"""

from __future__ import annotations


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

    Raises:
        ValueError: For a bad value (once implemented). STUB: never raises.
    """
    del value
