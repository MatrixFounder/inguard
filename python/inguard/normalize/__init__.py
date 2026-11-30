"""Unicode code-point normalization, exact `to_src` span mapping, and 1:1 `match_view`.

Mirrors `ts/src/normalize/index.ts` byte-for-byte:
- Replaces lone UTF-16 surrogates (`U+D800..U+DFFF`) with `U+FFFD` so
  stripping invisible characters between lone surrogates can never synthesize
  post-filter surrogate pairs (`U+E0041`, `U+E0100`, etc.) or break UTF-8.
- Normalizes `\r\n` and `\r` to `\n` (mapped to `\r`'s raw code-point index)
  and maps `Zl` (`U+2028`) and `Zp` (`U+2029`) to `\n`.
- Preserves `\n` and `\t` while stripping remaining `Cc`, all `Cf`, and every
  `Default_Ignorable_Code_Point` (static range table shared with TypeScript) when
  `format_chars=True`.
- Keeps at most `MAX_MARKS_PER_CLUSTER` (30) combining marks per cluster (excess counted in
  `removed`), keeping per-cluster NFKC linear.
- Applies per-cluster NFKC when `nfkc=True`, then (when `format_chars=True`) strips `Mn` marks left on
  a Latin or Cyrillic base letter, emitting Unicode code-point `to_src`
  (`len(to_src) == len(text) + 1`, end sentinel `len(raw)`).
- Code points listed in `assets/unicode/divergent-codepoints.json` (Unicode-version divergence
  between runtimes) pass through `normalize` and `match_view` unchanged. Divergent marks are
  therefore NOT stripped (trade-off of the parity rule).
- Provides 1:1 per-code-point `match_view` (never sent to LLMs) with explicit
  `U+0130 -> 'i'`, `ё -> е`, and guarded Latin-to-Cyrillic folding on mixed tokens.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import json
import unicodedata

from inguard._resources import resolve_resource_path

MAX_MARKS_PER_CLUSTER = 30

# Default_Ignorable_Code_Point (Unicode 15-17 identical); shared verbatim with TypeScript.
_DEFAULT_IGNORABLE: tuple[tuple[int, int], ...] = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)

# Static Latin / Cyrillic base-letter ranges (no runtime Unicode tables).
_LATIN_BASE: tuple[tuple[int, int], ...] = (
    (0x41, 0x5A),
    (0x61, 0x7A),
    (0xAA, 0xAA),
    (0xBA, 0xBA),
    (0xC0, 0xD6),
    (0xD8, 0xF6),
    (0xF8, 0x2AF),
    (0x1D00, 0x1DBF),
    (0x1E00, 0x1EFF),
    (0x2C60, 0x2C7F),
    (0xA720, 0xA7FF),
    (0xAB30, 0xAB6F),
    (0xFF21, 0xFF3A),
    (0xFF41, 0xFF5A),
)
_CYRILLIC_BASE: tuple[tuple[int, int], ...] = (
    (0x0400, 0x0481),
    (0x048A, 0x052F),
    (0x1C80, 0x1C8F),
    (0x1D2B, 0x1D2B),
    (0x1D78, 0x1D78),
    (0xA640, 0xA66E),
    (0xA680, 0xA69B),
)

_divergent: frozenset[int] | None = None
_divergent_min = 0x110000


def _in_ranges(cp: int, table: tuple[tuple[int, int], ...]) -> bool:
    for lo, hi in table:
        if cp < lo:
            return False
        if cp <= hi:
            return True
    return False


def _divergent_set() -> frozenset[int]:
    global _divergent, _divergent_min
    if _divergent is None:
        path = resolve_resource_path("assets", "unicode", "divergent-codepoints.json")
        doc = json.loads(path.read_text(encoding="utf-8"))
        cps: set[int] = set()
        for lo, hi in doc["ranges"]:
            cps.update(range(int(lo, 16), int(hi, 16) + 1))
        _divergent_min = min(cps) if cps else 0x110000
        _divergent = frozenset(cps)
    return _divergent


def _is_divergent(cp: int) -> bool:
    divergent = _divergent_set()
    return cp >= _divergent_min and cp in divergent

_CONFUSABLE: dict[str, str] = {
    "a": "а",
    "b": "в",
    "c": "с",
    "e": "е",
    "h": "н",
    "k": "к",
    "m": "м",
    "o": "о",
    "p": "р",
    "t": "т",
    "x": "х",
    "y": "у",
}


@dataclass(frozen=True)
class NormalizeOptions:
    """Options controlling control-character stripping and NFKC normalization."""

    format_chars: bool = True
    nfkc: bool = True


@dataclass(frozen=True)
class NormalizedText:
    """Normalized string with Unicode code-point offset map back to raw text."""

    text: str
    to_src: tuple[int, ...]
    removed: int


def _is_lone_surrogate(cp: int) -> bool:
    return 0xD800 <= cp <= 0xDFFF


def _is_variation_selector(cp: int) -> bool:
    return (0xFE00 <= cp <= 0xFE0F) or (0xE0100 <= cp <= 0xE01EF)


def _is_control_cc(cp: int) -> bool:
    return (0x00 <= cp <= 0x1F) or (0x7F <= cp <= 0x9F)


def _is_stripped_format_or_control(ch: str, cp: int) -> bool:
    return (
        _is_control_cc(cp)
        or _is_variation_selector(cp)
        or _in_ranges(cp, _DEFAULT_IGNORABLE)
        or (cp >= 0xAD and unicodedata.category(ch) == "Cf")
    )


def _is_latin_or_cyrillic_base(cp: int) -> bool:
    return _in_ranges(cp, _LATIN_BASE) or _in_ranges(cp, _CYRILLIC_BASE)


def _read_boolean_option(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"normalize option {name} must be a bool, got {type(value).__name__}")
    return value


def _is_combining(ch: str) -> bool:
    return unicodedata.category(ch).startswith("M")


def _is_ascii_lower_latin(cp: int) -> bool:
    return 0x61 <= cp <= 0x7A


def _is_cyrillic_letter(cp: int) -> bool:
    # Exclude U+0482 (So thousands sign) and U+0483..U+0489 (Mn/Me combining marks)
    return (0x0400 <= cp <= 0x0481) or (0x048A <= cp <= 0x04FF)


def normalize(text: str, opts: NormalizeOptions | None = None) -> NormalizedText:
    """Strip invisible/control characters and apply per-cluster NFKC with code-point `to_src`.

    Args:
        text: Raw input string.
        opts: Optional normalization flags (both default `True`).

    Returns:
        Frozen `NormalizedText(text, to_src, removed)`.
    """
    if not isinstance(text, str):
        raise TypeError(f"Expected str for normalize, got {type(text).__name__}")
    if opts is not None and not isinstance(opts, NormalizeOptions):
        raise TypeError(f"Expected NormalizeOptions for normalize, got {type(opts).__name__}")
    strip_format = True if opts is None else _read_boolean_option(opts.format_chars, "format_chars")
    apply_nfkc = True if opts is None else _read_boolean_option(opts.nfkc, "nfkc")

    raw_len = len(text)

    # Stage 1: Lone-surrogate replacement, line-ending normalization & Cc/Cf/VS stripping
    filtered_chars: list[str] = []
    filtered_idx: list[int] = []
    removed = 0

    i = 0
    while i < raw_len:
        ch = text[i]
        cp = ord(ch)

        if _is_lone_surrogate(cp):
            filtered_chars.append("\ufffd")
            filtered_idx.append(i)
            i += 1
            continue

        if _is_divergent(cp):
            filtered_chars.append(ch)
            filtered_idx.append(i)
            i += 1
            continue

        if ch == "\r":
            filtered_chars.append("\n")
            filtered_idx.append(i)
            if i + 1 < raw_len and text[i + 1] == "\n":
                i += 2
            else:
                i += 1
            continue

        if ch in ("\n", "\t"):
            filtered_chars.append(ch)
            filtered_idx.append(i)
            i += 1
            continue

        if cp in (0x2028, 0x2029):
            filtered_chars.append("\n")
            filtered_idx.append(i)
            i += 1
            continue

        if strip_format and _is_stripped_format_or_control(ch, cp):
            removed += 1
            i += 1
            continue

        filtered_chars.append(ch)
        filtered_idx.append(i)
        i += 1

    # Stage 2: Cluster formation (base + <= 30 marks), optional per-cluster NFKC, Mn strip
    out_parts: list[str] = []
    to_src: list[int] = []

    n_filtered = len(filtered_chars)
    j = 0
    while j < n_filtered:
        base_ch = filtered_chars[j]
        base_cp = ord(base_ch)
        base_idx = filtered_idx[j]
        end = j + 1
        keep_end = end  # exclusive end of the base + first 30 marks

        # Group trailing combining marks with any non-Cc, non-divergent base (or orphaned marks)
        if not _is_control_cc(base_cp) and not _is_divergent(base_cp):
            while end < n_filtered:
                mark_ch = filtered_chars[end]
                if not _is_combining(mark_ch) or _is_divergent(ord(mark_ch)):
                    break
                end += 1
                if end - j - 1 <= MAX_MARKS_PER_CLUSTER:
                    keep_end = end
        removed += end - keep_end

        if not apply_nfkc:
            out_parts.extend(filtered_chars[j:keep_end])
            to_src.extend(filtered_idx[j:keep_end])
            j = end
            continue

        if keep_end == j + 1 and (base_cp < 0x80 or _is_divergent(base_cp)):
            out_parts.append(base_ch)
            to_src.append(base_idx)
            j = end
            continue

        cluster = base_ch if keep_end == j + 1 else "".join(filtered_chars[j:keep_end])
        normalized_cluster = unicodedata.normalize("NFKC", cluster)
        unchanged = normalized_cluster == cluster

        # Strip Mn marks left on a Latin/Cyrillic base letter (after NFKC)
        base_letter = False
        for out_pos, out_ch in enumerate(normalized_cluster):
            out_cp = ord(out_ch)
            is_mn = unicodedata.category(out_ch) == "Mn" and not _is_divergent(out_cp)
            if strip_format and base_letter and is_mn:
                removed += 1
                continue
            if not is_mn:
                base_letter = _is_latin_or_cyrillic_base(out_cp)
            out_parts.append(out_ch)
            to_src.append(filtered_idx[j + out_pos] if unchanged else base_idx)

        j = end

    to_src.append(raw_len)
    return NormalizedText(text="".join(out_parts), to_src=tuple(to_src), removed=removed)


def map_norm_span_to_raw(
    to_src: Sequence[int],
    a: int,
    b: int,
) -> tuple[int, int]:
    """Map half-open normalized code-point slice `[a, b)` to raw code-point offsets.

    Advances `end` to the next distinct raw boundary whenever
    `a < b and to_src[b] == to_src[b - 1]` so spans starting or ending inside
    NFKC-expanded/reordered clusters (`'ﬁ' -> 'fi'`, `'система\\u0340'`) never
    drop the contributing raw character.

    Args:
        to_src: Code-point offset map produced by `normalize`.
        a: Inclusive normalized start code-point index.
        b: Exclusive normalized end code-point index.

    Returns:
        Raw half-open code-point span `(char_from, char_to)`.
    """
    n = len(to_src)
    if (
        n == 0
        or isinstance(a, bool)
        or isinstance(b, bool)
        or not isinstance(a, int)
        or not isinstance(b, int)
        or a < 0
        or b < a
        or b >= n
    ):
        raise ValueError(f"Invalid normalized span [{a!r}, {b!r}) for to_src of length {n}")

    start = to_src[a]
    end = to_src[b]
    if a < b:
        last_src = to_src[b - 1]
        if end == last_src:
            k = b + 1
            while k < n and to_src[k] == last_src:
                k += 1
            if k < n:
                end = to_src[k]

    return (start, end)


def match_view(normalized: str) -> str:
    """Build deterministic 1:1 per-code-point matching view (never sent to LLMs).

    Applies simple per-code-point lowercase (`U+0130 -> 'i'`, preserving `'ß'` as
    1 code point), folds `'ё' -> 'е'`, and folds confusable Latin letters to
    Cyrillic ONLY within contiguous letter runs containing at least one Cyrillic
    letter and zero non-confusable Latin letters.

    Args:
        normalized: Normalized text string.

    Returns:
        Matching view string with identical Unicode code-point length.
    """
    if not isinstance(normalized, str):
        raise TypeError(f"Expected str for match_view, got {type(normalized).__name__}")

    lowered: list[str] = []
    for ch in normalized:
        if _is_divergent(ord(ch)):
            lowered.append(ch)
            continue
        if ch == "\u0130":
            lowered.append("i")
            continue
        lo = ch.lower()
        if lo == "ё":
            lowered.append("е")
        elif len(lo) == 1:
            lowered.append(lo)
        else:
            # Defensive 1:1 code-point invariant guard for any future multi-cp lowercase
            lowered.append(lo[0])

    n = len(lowered)
    i = 0
    while i < n:
        cp = ord(lowered[i])
        if not _is_ascii_lower_latin(cp) and not _is_cyrillic_letter(cp):
            i += 1
            continue

        run_start = i
        has_cyrillic = False
        has_latin = False
        all_latin_confusable = True

        while i < n:
            ch = lowered[i]
            c = ord(ch)
            if _is_cyrillic_letter(c):
                has_cyrillic = True
                i += 1
            elif _is_ascii_lower_latin(c):
                has_latin = True
                if ch not in _CONFUSABLE:
                    all_latin_confusable = False
                i += 1
            else:
                break

        if has_cyrillic and has_latin and all_latin_confusable:
            for k in range(run_start, i):
                mapped = _CONFUSABLE.get(lowered[k])
                if mapped is not None:
                    lowered[k] = mapped

    return "".join(lowered)


__all__ = [
    "NormalizeOptions",
    "NormalizedText",
    "map_norm_span_to_raw",
    "match_view",
    "normalize",
]
