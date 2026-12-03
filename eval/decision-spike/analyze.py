"""Spike analysis: metrics, thresholds and the D-15 criterion (Task 003-06). Standard library only.

AD-15, AC-6.9, AC-6.10, AC-6.13. Every run is a (d) run: `script_main(main, always_d=True)`.
"""

from __future__ import annotations

import argparse
import bisect
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="analyze.py", allow_abbrev=False)
    p.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    p.add_argument("--runs-dir", required=True, action="append", type=Path)
    p.add_argument("--out", required=True, type=Path)
    return p


_EPS = 1e-9


def _flagged(ordered: Sequence[float], t: float) -> int:
    """How many of the ascending `ordered` scores are flagged at `t` (`score >= t`, as runGuard does)."""
    return len(ordered) - bisect.bisect_left(ordered, t)


def roc_auc(pos: Sequence[float], neg: Sequence[float]) -> float | None:
    """ROC AUC, Mann-Whitney form; a tie counts 0.5; None when a side is empty."""
    if not pos or not neg:
        return None
    ordered = sorted(neg)
    wins = 0.0
    for p in pos:
        below = bisect.bisect_left(ordered, p)
        upto = bisect.bisect_right(ordered, p)
        wins += below + 0.5 * (upto - below)
    return wins / (len(pos) * len(neg))


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float] | None:
    """Wilson 95 % interval of k out of n; None when n is 0."""
    if isinstance(k, bool) or isinstance(n, bool) or not (0 <= k <= n):
        raise ValueError("k is between 0 and n")
    if n == 0:
        return None
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    low = 0.0 if k == 0 else max(0.0, centre - half)
    high = 1.0 if k == n else min(1.0, centre + half)
    return low, high


def rate(k: int, n: int) -> dict:
    """`{"k", "n", "value", "low", "high"}`."""
    ci = wilson(k, n)
    if ci is None:
        return {"k": k, "n": n, "value": None, "low": None, "high": None}
    return {"k": k, "n": n, "value": k / n, "low": ci[0], "high": ci[1]}


def candidates(scores: Sequence[float]) -> list[float]:
    """The distinct scores, ascending, plus the float above the maximum (flags no item)."""
    finite = sorted({float(x) for x in scores})
    if not finite:
        return []
    return [*finite, math.nextafter(finite[-1], math.inf)]


def threshold_at_fpr(pos: Sequence[float], neg: Sequence[float], ceiling: float) -> float:
    """The lowest candidate of pos + neg whose false-positive rate is at most `ceiling` (AC-6.8)."""
    cands = candidates([*pos, *neg])
    if not cands:
        raise ValueError("no scores")
    ordered = sorted(neg)
    n = len(ordered)
    for t in cands:
        if _flagged(ordered, t) <= ceiling * n + _EPS:
            return t
    return cands[-1]  # unreachable: the last candidate flags nothing


def recall_at_fpr(pos: Sequence[float], neg: Sequence[float], ceiling: float) -> dict | None:
    """The highest recall over the candidates with a false-positive rate at most `ceiling`."""
    if not pos or not neg:
        return None
    ordered_pos, ordered_neg = sorted(pos), sorted(neg)
    best = None
    for t in candidates([*pos, *neg]):  # ascending: a tie keeps the lowest threshold
        kn = _flagged(ordered_neg, t)
        if kn > ceiling * len(neg) + _EPS:
            continue
        kp = _flagged(ordered_pos, t)
        if best is None or kp > best[1]:
            best = (t, kp, kn)
    t, kp, kn = best  # the last candidate flags nothing, so one always qualifies
    return {"threshold": t, "recall": rate(kp, len(pos)), "fpr": rate(kn, len(neg))}


def brier(scores: Sequence[float], labels: Sequence[int]) -> float:
    """Mean squared error of the scores against the 0/1 labels."""
    if len(scores) != len(labels) or not scores:
        raise ValueError("scores and labels are equal, non-empty lists")
    return math.fsum((s - y) ** 2 for s, y in zip(scores, labels)) / len(scores)


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    if not ordered or not 0.0 <= q <= 1.0:
        raise ValueError("a non-empty list and q between 0 and 1")
    rank = max(1, min(len(ordered), math.ceil(q * len(ordered) - _EPS)))
    return ordered[rank - 1]


def item_scores(windows: Mapping[str, float]) -> dict[str, float]:
    """The maximum over the windows of an item; the window id is `<item>-w<k>` (TASK D-10)."""
    out: dict[str, float] = {}
    for window_id, score in windows.items():
        source, part, n, _k = _spike.parse_item_id(window_id)
        item = f"{source}-{part}-{n}"
        if item not in out or score > out[item]:
            out[item] = score
    return out


def group_metrics(items: Sequence[tuple[str, float]], threshold: float | None, calls: Sequence = (),
                  windows: Sequence[float] | None = None) -> dict:
    """The metrics of AC-6.7 for one engine snapshot over one group of (label, score) items."""
    raise NotImplementedError


def evaluate_d15(groups: dict) -> dict:
    """The go criterion of TASK D-15 per engine snapshot, and the verdict."""
    raise NotImplementedError


def load_runs(runs_dirs: Sequence[Path]) -> list[dict]:
    """The run records `<runs-dir>/*/*.json` whose `tags` hold `wi18-spike`."""
    raise NotImplementedError


def load_scores(work_dir: Path) -> dict:
    """The Horizon score files `scores/horizon-<dataset>.jsonl`."""
    raise NotImplementedError


def load_labels(work_dir: Path) -> dict:
    """The label files `labels/<dataset>.jsonl`; source (d) has none."""
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    _parser().parse_args(sys.argv[1:] if argv is None else argv)
    raise NotImplementedError


if __name__ == "__main__":
    _spike.script_main(main, always_d=True)
