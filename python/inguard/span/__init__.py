"""Multi-unit L2 judge quote span verifier package.

Mirrors `ts/src/span/index.ts` rule-for-rule:
- Returns `VerifySpanDropped(reason="no_quote")` when `finding.as_said` is missing,
  `None`, empty, or yields zero folded tokens.
- Tokenizes `match_view(normalize(text, normalize_opts).text)` into whole Unicode
  word/number tokens (`[L|N]+(?:-[L|N]+)*`) with contiguous numeric joiners
  (`'.'`, `','`, `':'`) so `"25"` never matches `"25,5"`.
- Two-pass KMP search (`O(H + N)`):
  1. Pass 1 inside `window` (`[unit_from, unit_to]` + `[sub_char_from, sub_char_to]`
     if split) -> `VerifySpanOk(span=...)` mapped via `map_norm_span_to_raw`.
  2. Pass 2 across all `doc.units` -> `VerifySpanDropped(reason="outside_window")`
     if found outside `window`, else `VerifySpanDropped(reason="not_found")`.
"""

from __future__ import annotations

# Not used here: imported so `typing.get_type_hints` resolves the string annotations of the public
# classes re-exported from `_prepared` (their `__module__` is this package).
from typing import Literal  # noqa: F401

from inguard._types import Doc, DropReason, Finding, Span, Window  # noqa: F401
from inguard.normalize import NormalizeOptions  # noqa: F401
from inguard.span._prepared import (
    SpanInputError,
    SpanInputErrorCode,
    VerifySpanDropped,
    VerifySpanOk,
    VerifySpanOptions,
    VerifySpanResult,
    _reset_span_stats,
    _span_stats,
    _verify_span_on_doc,
)

# The public classes live in the internal engine module; keep their public home name.
for _cls in (SpanInputError, VerifySpanDropped, VerifySpanOk, VerifySpanOptions):
    _cls.__module__ = __name__
del _cls


def verify_span(
    finding: Finding,
    doc: Doc,
    opts: VerifySpanOptions,
) -> VerifySpanResult:
    """Verify that an L2 judge quote occurs inside its window across up to `max_units`.

    Prepares `doc` once and searches it (`run_guard` prepares its document once per call
    internally).

    Args:
        finding: Candidate L2 finding carrying `as_said`.
        doc: Original raw input document.
        opts: Window bounds, `max_units`, and optional normalization flags.

    Returns:
        Frozen `VerifySpanOk(span=...)` or `VerifySpanDropped(reason=...)`.
    """
    return _verify_span_on_doc(finding, doc, opts)


__all__ = [
    "SpanInputError",
    "VerifySpanDropped",
    "VerifySpanOk",
    "VerifySpanOptions",
    "VerifySpanResult",
    "verify_span",
]
