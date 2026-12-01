"""L1-hit to window overlap (internal module, not a public export).

Split from `run_guard.py` so a test can drive it with a counting `to_src` and a line-event trace
(Task 002-12, Q-11). Mirrors `ts/src/core/_overlap.ts`.
"""

from __future__ import annotations

import bisect
import math
from typing import Any

from inguard.core.types import Finding
from inguard.normalize import map_norm_span_to_raw


def overlapping_windows(wins: Any, l1: list[Finding], norms: dict[int, Any]) -> set[int]:
    """Mark windows overlapping an L1 hit via precomputed raw bounds and one bisect per window."""
    out: set[int] = set()
    hits = sorted(
        (((f.span.unit_from, f.span.char_from), (f.span.unit_to, f.span.char_to)) for f in l1 if f.span is not None),
        key=lambda h: h[0],
    )
    if not hits:
        return out
    max_end: list[tuple[int, int]] = []
    for h in hits:
        max_end.append(h[1] if not max_end or max_end[-1] < h[1] else max_end[-1])
    starts = [h[0] for h in hits]
    for w in wins:
        start = (w.unit_from, 0)
        end: tuple[int | float, int | float] = (w.unit_to, math.inf)
        if w.sub_char_from is not None and w.sub_char_to is not None:
            nu = norms.get(w.unit_from)
            if nu is None:
                out.add(w.idx)
                continue
            rf, rt = map_norm_span_to_raw(nu.to_src, w.sub_char_from, w.sub_char_to)
            start = (w.unit_from, rf)
            end = (w.unit_to, rt)
        lo = bisect.bisect_left(starts, end)
        if lo > 0 and start < max_end[lo - 1]:
            out.add(w.idx)
    return out
