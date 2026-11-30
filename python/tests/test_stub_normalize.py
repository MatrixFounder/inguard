"""E2E module-contract tests for `inguard.normalize`."""

from __future__ import annotations

from inguard.normalize import (
    NormalizedText,
    NormalizeOptions,
    map_norm_span_to_raw,
    match_view,
    normalize,
)


def test_e2e_stub_normalize_shapes() -> None:
    """TC-E2E-01: normalize, map_norm_span_to_raw, and match_view accept positional & kwargs."""
    expected = NormalizedText(
        text="Система оценки",
        to_src=tuple(range(15)),
        removed=0,
    )
    assert normalize("Система оценки") == expected
    assert normalize("Система оценки", NormalizeOptions(format_chars=True, nfkc=True)) == expected
    assert normalize(text="Система оценки", opts=NormalizeOptions(format_chars=False)) == expected
    assert map_norm_span_to_raw((0, 1), 0, 1) == (0, 1)
    assert map_norm_span_to_raw(to_src=(0, 1), a=0, b=1) == (0, 1)
    assert match_view("Система оценки") == "система оценки"
    assert match_view(normalized="Система оценки") == "система оценки"
