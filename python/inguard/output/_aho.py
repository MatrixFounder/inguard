"""Multi-pattern scan seam of `check_output` (rule C-14, Task 002-07). Internal module.

`linear_scan` is the retained reference implementation (the encode-variant scan of `check_output`,
moved here unchanged). STUB: `build_matcher` delegates to it; Task 002-33 builds the automaton and
proves it equal to `linear_scan`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Match:
    """One pattern occurrence: the pattern and the index of its first occurrence in the text.

    In Python the index is a code-point offset; the TS twin reports a UTF-16 code-unit offset.
    """

    pattern: str
    index: int


def linear_scan(text: str, patterns: Sequence[str]) -> list[Match]:
    """Reference scan: every pattern that occurs in `text`, in pattern order (first occurrence)."""
    out: list[Match] = []
    for pattern in patterns:
        index = text.find(pattern)
        if index >= 0:
            out.append(Match(pattern=pattern, index=index))
    return out


class _Matcher:
    """Reusable matcher for a fixed pattern list. STUB: delegates to `linear_scan`."""

    def __init__(self, patterns: Sequence[str]) -> None:
        self._patterns = tuple(patterns)

    def scan(self, text: str) -> list[Match]:
        return linear_scan(text, self._patterns)


def build_matcher(patterns: Sequence[str]) -> _Matcher:
    """Build a matcher whose `scan(text)` equals `linear_scan(text, patterns)`."""
    return _Matcher(patterns)
