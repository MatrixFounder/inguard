"""Stdlib-only Unicode character sets shared by the library and the Unicode divergence sweep.

Task `002-21`: `ts/scripts/unicode-divergence.mjs` loads this file by path (no `inguard` import, no
third-party packages: the unicode CI job installs nothing) and sweeps every code point through
`is_trimmable` (the `trim` column) and `WHITESPACE_EXACT_INTERVALS` (the `ws` column). The library
imports the same objects, so the sweep checks what the library really uses.
"""

from __future__ import annotations

import unicodedata

# Unicode White_Space property (stdlib `re` has no `\p{White_Space}`); `Cf` comes from unicodedata.
UNICODE_WHITE_SPACE: frozenset[str] = frozenset(
    "\t\n\x0b\x0c\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008"
    "\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
)

# Exact JS `\s` set (JS `RegExp(..., 'u')`; Python compiles through the portable helper with JS
# semantics); used by the polynomial rule so `\s+\S+` does not self-overlap.
WHITESPACE_EXACT_INTERVALS: tuple[tuple[int, int], ...] = (
    (0x09, 0x0D),
    (0x20, 0x20),
    (0xA0, 0xA0),
    (0x1680, 0x1680),
    (0x2000, 0x200A),
    (0x2028, 0x2029),
    (0x202F, 0x202F),
    (0x205F, 0x205F),
    (0x3000, 0x3000),
    (0xFEFF, 0xFEFF),
)


def is_trimmable(ch: str) -> bool:
    """True for a Unicode `White_Space` or `Cf` character (the `verify_approval` trim set)."""
    return ch in UNICODE_WHITE_SPACE or unicodedata.category(ch) == "Cf"


WHITESPACE_EXACT_SET: frozenset[int] = frozenset(
    cp for lo, hi in WHITESPACE_EXACT_INTERVALS for cp in range(lo, hi + 1)
)


def class_body(intervals: tuple[tuple[int, int], ...]) -> str:
    """`re` character-class body (no brackets) for code-point intervals, escapes only."""
    return "".join(
        f"\\U{lo:08x}" if lo == hi else f"\\U{lo:08x}-\\U{hi:08x}" for lo, hi in intervals
    )
