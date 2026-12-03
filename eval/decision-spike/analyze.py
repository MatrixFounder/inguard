"""Spike analysis: metrics, thresholds and the D-15 criterion (Task 003-06). Standard library only.

AD-15, AC-6.9, AC-6.10, AC-6.13. Every run is a (d) run: `script_main(main, always_d=True)`.
"""

from __future__ import annotations

import argparse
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


def roc_auc(pos: Sequence[float], neg: Sequence[float]) -> float | None:
    """ROC AUC, Mann-Whitney form; a tie counts 0.5; None when a side is empty."""
    raise NotImplementedError


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float] | None:
    """Wilson 95 % interval of k out of n; None when n is 0."""
    raise NotImplementedError


def rate(k: int, n: int) -> dict:
    """`{"k", "n", "value", "low", "high"}`."""
    raise NotImplementedError


def candidates(scores: Sequence[float]) -> list[float]:
    """The distinct scores, ascending, plus the float above the maximum (flags no item)."""
    raise NotImplementedError


def threshold_at_fpr(pos: Sequence[float], neg: Sequence[float], ceiling: float) -> float:
    """The lowest candidate of pos + neg whose false-positive rate is at most `ceiling` (AC-6.8)."""
    raise NotImplementedError


def recall_at_fpr(pos: Sequence[float], neg: Sequence[float], ceiling: float) -> dict | None:
    """The highest recall over the candidates with a false-positive rate at most `ceiling`."""
    raise NotImplementedError


def brier(scores: Sequence[float], labels: Sequence[int]) -> float:
    """Mean squared error of the scores against the 0/1 labels."""
    raise NotImplementedError


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile."""
    raise NotImplementedError


def item_scores(windows: Mapping[str, float]) -> dict[str, float]:
    """The maximum over the windows of an item; the window id is `<item>-w<k>` (TASK D-10)."""
    raise NotImplementedError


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
