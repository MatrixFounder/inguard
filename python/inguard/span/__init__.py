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

from dataclasses import dataclass
from typing import Literal
import unicodedata

from inguard._types import CHANNELS, Doc, DropReason, Finding, Span, Unit, Window
from inguard.normalize import (
    NormalizedText,
    NormalizeOptions,
    map_norm_span_to_raw,
    match_view,
    normalize,
)


# Test-only counter (rule C-14, Task 002-07): each normalization of a document unit inside this
# module, i.e. each miss of the per-unit cache in `verify_span`. Not counted: the quote, the
# per-unit `normalize` of `run_guard`, the view built by `scan_rules`.
_UNIT_PREPARATIONS = 0


def _span_stats() -> dict[str, int]:
    """Test-only: reads the unit-preparation counter as `{"unit_preparations": n}`."""
    return {"unit_preparations": _UNIT_PREPARATIONS}


def _reset_span_stats() -> None:
    """Test-only: clears the unit-preparation counter."""
    global _UNIT_PREPARATIONS
    _UNIT_PREPARATIONS = 0


@dataclass(frozen=True)
class VerifySpanOptions:
    """Configuration for `verify_span` window bounds and normalization."""

    max_units: int
    window: Window
    normalize_opts: NormalizeOptions | None = None


@dataclass(frozen=True)
class VerifySpanOk:
    """Verified quote span mapped to raw document code-point offsets."""

    span: Span
    ok: Literal[True] = True


@dataclass(frozen=True)
class VerifySpanDropped:
    """Unverified quote dropped with a closed `DropReason`."""

    reason: DropReason
    ok: Literal[False] = False


VerifySpanResult = VerifySpanOk | VerifySpanDropped


@dataclass(frozen=True)
class _FoldedToken:
    text: str
    start_cp: int
    end_cp: int
    all_digits: bool


@dataclass(frozen=True)
class _PositionedToken:
    text: str
    start_cp: int
    end_cp: int
    unit_array_idx: int
    unit_id: int


@dataclass(frozen=True)
class _PreparedUnit:
    array_idx: int
    unit: Unit
    norm: NormalizedText
    tokens: tuple[_FoldedToken, ...]


_CHANNEL_SET = frozenset(CHANNELS)
_DIGIT_JOINERS = frozenset({".", ",", ":"})


def _is_non_neg_int(val: object) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= 0


SpanInputErrorCode = Literal["unit_index_not_increasing", "split_window_multi_unit"]


class SpanInputError(ValueError):
    """Typed `ValueError` for violated trusted-input invariants (`Unit.i` order, split windows)."""

    def __init__(self, code: SpanInputErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: SpanInputErrorCode = code


def _is_ignorable(ch: str) -> bool:
    """Marks (`M*`) continue a word and carry no token text."""
    return unicodedata.category(ch)[0] == "M"


def _is_hyphen_joiner(ch: str) -> bool:
    return ch in ("-", "\u2010", "\u2011")


def _hyphen_followed_by_word(view: str, start: int) -> bool:
    j = start
    n = len(view)
    while j < n and _is_ignorable(view[j]):
        j += 1
    return j < n and _is_word_char(view[j])


def _is_word_char(ch: str) -> bool:
    cat0 = unicodedata.category(ch)[0]
    return cat0 == "L" or cat0 == "N"


def _is_number_char(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "N"


def _tokenize_folded(view: str) -> tuple[_FoldedToken, ...]:
    """Tokenize a `match_view` string into folded whole tokens with code-point offsets."""
    if not view:
        return ()
    n = len(view)
    raw_tokens: list[_FoldedToken] = []

    i = 0
    while i < n:
        ch = view[i]
        if not _is_word_char(ch):
            i += 1
            continue
        start_cp = i
        all_digits = _is_number_char(ch)
        parts: list[str] = [ch]
        i += 1

        while i < n:
            cur = view[i]
            if _is_word_char(cur):
                if all_digits and not _is_number_char(cur):
                    all_digits = False
                parts.append(cur)
                i += 1
            elif _is_ignorable(cur):
                i += 1
            elif _is_hyphen_joiner(cur) and _hyphen_followed_by_word(view, i + 1):
                all_digits = False
                parts.append("-")
                i += 1
            else:
                break

        raw_tokens.append(
            _FoldedToken(
                text="".join(parts),
                start_cp=start_cp,
                end_cp=i,
                all_digits=all_digits,
            )
        )

    merged: list[_FoldedToken] = []
    for tok in raw_tokens:
        if (
            merged
            and merged[-1].all_digits
            and tok.all_digits
            and tok.start_cp == merged[-1].end_cp + 1
            and view[merged[-1].end_cp] in _DIGIT_JOINERS
        ):
            prev = merged[-1]
            sep = view[prev.end_cp]
            merged[-1] = _FoldedToken(
                text=f"{prev.text}{sep}{tok.text}",
                start_cp=prev.start_cp,
                end_cp=tok.end_cp,
                all_digits=True,
            )
        else:
            merged.append(tok)

    return tuple(merged)


def _build_kmp_prefix(needle: list[str]) -> list[int]:
    m = len(needle)
    pi = [0] * m
    k = 0
    for i in range(1, m):
        while k > 0 and needle[k] != needle[i]:
            k = pi[k - 1]
        if needle[k] == needle[i]:
            k += 1
        pi[i] = k
    return pi


def _find_first_matching_run(
    hay: list[_PositionedToken],
    needle: list[str],
    prefix: list[int],
    max_units: int,
) -> tuple[_PositionedToken, _PositionedToken] | None:
    n = len(hay)
    m = len(needle)
    if m == 0 or m > n:
        return None

    j = 0
    for i in range(n):
        tok_text = hay[i].text
        while j > 0 and needle[j] != tok_text:
            j = prefix[j - 1]
        if needle[j] == tok_text:
            j += 1
            if j == m:
                start_idx = i - m + 1
                first = hay[start_idx]
                last = hay[i]
                if last.unit_array_idx - first.unit_array_idx + 1 <= max_units:
                    return (first, last)
                j = prefix[j - 1]
    return None


def verify_span(
    finding: Finding,
    doc: Doc,
    opts: VerifySpanOptions,
) -> VerifySpanResult:
    """Verify that an L2 judge quote occurs inside its window across up to `max_units`.

    Args:
        finding: Candidate L2 finding carrying `as_said`.
        doc: Original raw input document.
        opts: Window bounds, `max_units`, and optional normalization flags.

    Returns:
        Frozen `VerifySpanOk(span=...)` or `VerifySpanDropped(reason=...)`.
    """
    if not isinstance(finding, Finding):
        raise TypeError(f"Expected Finding for finding, got {type(finding).__name__}")
    if finding.as_said is not None and not isinstance(finding.as_said, str):
        raise TypeError(
            f"Expected str or None for finding.as_said, got {type(finding.as_said).__name__}"
        )
    if not isinstance(doc, Doc):
        raise TypeError(f"Expected Doc for doc, got {type(doc).__name__}")
    if doc.channel not in _CHANNEL_SET:
        raise ValueError(f"Invalid doc channel: {doc.channel!r}")
    if not isinstance(doc.units, (tuple, list)):
        raise TypeError("Expected doc.units to be a tuple or list")
    for idx, unit in enumerate(doc.units):
        if not isinstance(unit, Unit) or not _is_non_neg_int(unit.i) or not isinstance(unit.text, str):
            raise TypeError(f"Invalid Unit at index {idx}")
        if idx > 0 and unit.i <= doc.units[idx - 1].i:
            raise SpanInputError(
                "unit_index_not_increasing",
                f"doc.units[].i must be strictly increasing (index {idx}: {unit.i} after {doc.units[idx - 1].i})",
            )

    if not isinstance(opts, VerifySpanOptions):
        raise TypeError(f"Expected VerifySpanOptions for opts, got {type(opts).__name__}")
    if not _is_non_neg_int(opts.max_units) or opts.max_units < 1:
        raise ValueError(f"Expected positive int for max_units, got {opts.max_units!r}")
    if not isinstance(opts.window, Window):
        raise TypeError(f"Expected Window for opts.window, got {type(opts.window).__name__}")

    win = opts.window
    if (
        not _is_non_neg_int(win.unit_from)
        or not _is_non_neg_int(win.unit_to)
        or win.unit_from > win.unit_to
    ):
        raise ValueError(f"Invalid window unit bounds [{win.unit_from!r}, {win.unit_to!r}]")

    has_sub_from = win.sub_char_from is not None
    has_sub_to = win.sub_char_to is not None
    if has_sub_from != has_sub_to:
        raise ValueError(
            "Window sub_char_from and sub_char_to must either both be set or both be None"
        )
    sub_from: int | None = None
    sub_to: int | None = None
    if has_sub_from and has_sub_to:
        if not _is_non_neg_int(win.sub_char_from) or not _is_non_neg_int(win.sub_char_to):
            raise ValueError("Window sub_char_from and sub_char_to must be non-negative ints")
        assert win.sub_char_from is not None and win.sub_char_to is not None
        if win.sub_char_from > win.sub_char_to:
            raise ValueError(
                f"Invalid window sub_char bounds [{win.sub_char_from}, {win.sub_char_to})"
            )
        if win.unit_from != win.unit_to:
            raise SpanInputError(
                "split_window_multi_unit",
                "Split sub_char bounds require window.unit_from == window.unit_to",
            )
        sub_from = win.sub_char_from
        sub_to = win.sub_char_to

    norm_opts = opts.normalize_opts

    raw_quote = finding.as_said
    if not raw_quote:
        return VerifySpanDropped(reason="no_quote")
    quote_norm = normalize(raw_quote, norm_opts)
    quote_tokens = _tokenize_folded(match_view(quote_norm.text))
    if not quote_tokens:
        return VerifySpanDropped(reason="no_quote")

    needle = [t.text for t in quote_tokens]
    kmp_prefix = _build_kmp_prefix(needle)

    prepared_by_idx: dict[int, _PreparedUnit] = {}

    def get_prepared(array_idx: int) -> _PreparedUnit:
        cached = prepared_by_idx.get(array_idx)
        if cached is not None:
            return cached
        global _UNIT_PREPARATIONS
        _UNIT_PREPARATIONS += 1
        unit = doc.units[array_idx]
        norm = normalize(unit.text, norm_opts)
        tokens = _tokenize_folded(match_view(norm.text))
        entry = _PreparedUnit(array_idx=array_idx, unit=unit, norm=norm, tokens=tokens)
        prepared_by_idx[array_idx] = entry
        return entry

    # Pass 1: search contiguous in-window segments (`[unit_from, unit_to]` + optional `sub_char`)
    hit1: tuple[_PositionedToken, _PositionedToken] | None = None
    segment_tokens: list[_PositionedToken] = []

    def flush_segment() -> None:
        nonlocal hit1, segment_tokens
        if hit1 is None and segment_tokens:
            hit1 = _find_first_matching_run(segment_tokens, needle, kmp_prefix, opts.max_units)
        segment_tokens = []

    for idx, u in enumerate(doc.units):
        if u.i < win.unit_from or u.i > win.unit_to:
            flush_segment()
            if hit1 is not None:
                break
            continue
        prep = get_prepared(idx)
        for tok in prep.tokens:
            if sub_from is not None and sub_to is not None:
                if tok.start_cp < sub_from or tok.end_cp > sub_to:
                    continue
            segment_tokens.append(
                _PositionedToken(
                    text=tok.text,
                    start_cp=tok.start_cp,
                    end_cp=tok.end_cp,
                    unit_array_idx=idx,
                    unit_id=u.i,
                )
            )
    flush_segment()
    if hit1 is not None:
        first, last = hit1
        start_prep = get_prepared(first.unit_array_idx)
        end_prep = get_prepared(last.unit_array_idx)
        if first.unit_array_idx == last.unit_array_idx:
            char_from, char_to = map_norm_span_to_raw(
                start_prep.norm.to_src, first.start_cp, last.end_cp
            )
        else:
            char_from, _ = map_norm_span_to_raw(
                start_prep.norm.to_src, first.start_cp, first.end_cp
            )
            _, char_to = map_norm_span_to_raw(
                end_prep.norm.to_src, last.start_cp, last.end_cp
            )
        return VerifySpanOk(
            span=Span(
                unit_from=first.unit_id,
                unit_to=last.unit_id,
                char_from=char_from,
                char_to=char_to,
            )
        )

    # Pass 2: search across all `doc.units` (unrestricted) -> `outside_window` if found, else `not_found`
    pass2_tokens: list[_PositionedToken] = []
    for idx in range(len(doc.units)):
        prep = get_prepared(idx)
        for tok in prep.tokens:
            pass2_tokens.append(
                _PositionedToken(
                    text=tok.text,
                    start_cp=tok.start_cp,
                    end_cp=tok.end_cp,
                    unit_array_idx=idx,
                    unit_id=prep.unit.i,
                )
            )

    hit2 = _find_first_matching_run(pass2_tokens, needle, kmp_prefix, opts.max_units)
    if hit2 is not None:
        return VerifySpanDropped(reason="outside_window")
    return VerifySpanDropped(reason="not_found")


__all__ = [
    "SpanInputError",
    "VerifySpanDropped",
    "VerifySpanOk",
    "VerifySpanOptions",
    "VerifySpanResult",
    "verify_span",
]
