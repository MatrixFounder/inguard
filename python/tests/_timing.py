"""Load-robust timing helpers for tests that bound CPU cost (Q-13).

Wall-clock durations inflate when the host is loaded (parallel runs, mutant runs). These helpers
measure CPU time of the process (``time.process_time``), take minima over repeated runs and, for
scaling checks, interleave the small and big runs so both see the same load. Hang guards stay
separate (an absolute wall-clock ceiling in the test itself).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

CUMULATIVE_FACTOR = 3.0


def cpu_ms(fn: Callable[[], Any]) -> float:
    """CPU milliseconds consumed by one call of ``fn`` (all threads of this process)."""
    t0 = time.process_time()
    fn()
    return (time.process_time() - t0) * 1000.0


def min_cpu_ms_within(fn: Callable[[], Any], budget_ms: float, attempts: int = 4) -> float:
    """Minimum CPU ms over up to ``attempts`` runs; stops at the first run under ``budget_ms``.

    Also stops once the cumulative CPU exceeds ``CUMULATIVE_FACTOR * budget_ms`` so that a real regression
    fails fast instead of paying every retry.
    """
    best = float("inf")
    total = 0.0
    for _ in range(attempts):
        t = cpu_ms(fn)
        total += t
        best = min(best, t)
        if best < budget_ms or total > CUMULATIVE_FACTOR * budget_ms:
            break
    return best


def scaling_cpu_ms(
    small: Callable[[], Any],
    big: Callable[[], Any],
    *,
    ratio: float,
    floor_ms: float,
    rounds: int = 4,
) -> tuple[float, float]:
    """Interleaved small/big CPU minima; stops as soon as ``big < ratio * max(small, floor_ms)``."""
    t_small = t_big = float("inf")
    for _ in range(rounds):
        t_small = min(t_small, cpu_ms(small))
        t_big = min(t_big, cpu_ms(big))
        if t_big < ratio * max(t_small, floor_ms):
            break
    return t_small, t_big
