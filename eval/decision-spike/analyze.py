"""Spike analysis: metrics, thresholds and the D-15 criterion (Task 003-06). Standard library only.

AD-15, AC-6.9, AC-6.10, AC-6.13. Every run is a (d) run: `script_main(main, always_d=True)`.
"""

from __future__ import annotations

import argparse
import bisect
import math
import statistics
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


def _at(pos: Sequence[float], neg: Sequence[float], t: float) -> dict:
    """Recall and false-positive rate at the threshold `t`."""
    return {"recall": rate(_flagged(sorted(pos), t), len(pos)), "fpr": rate(_flagged(sorted(neg), t), len(neg))}


def group_metrics(items: Sequence[tuple[str, float]], threshold: float | None, calls: Sequence = (),
                  windows: Sequence[float] | None = None) -> dict:
    """The metrics of AC-6.7 for one engine snapshot over one group of (label, score) items."""
    pos = [x for lab, x in items if lab == "pos"]
    neg = [x for lab, x in items if lab == "neg"]
    third = sorted(x for lab, x in items if lab == "third")
    ceilings = {"0.01": 0.01, "0.05": 0.05}
    at_fpr = {key: recall_at_fpr(pos, neg, c) for key, c in ceilings.items()}
    reported = {"t_0_5": 0.5, "t_ac68": threshold}
    for key, label in (("0.01", "t_fpr_0_01"), ("0.05", "t_fpr_0_05")):
        reported[label] = None if at_fpr[key] is None else at_fpr[key]["threshold"]
    latencies = [lat for lat, _cost in calls]
    costs = [cost for _lat, cost in calls if cost is not None]
    out = {
        "counts": {"positives": len(pos), "negatives": len(neg), "third_class": len(third)},
        "auc": roc_auc(pos, neg),
        "recall_at_fpr": at_fpr,
        "at_0_5": _at(pos, neg, 0.5),
        "at_threshold": None if threshold is None else {"threshold": threshold, **_at(pos, neg, threshold)},
        "brier": brier([*pos, *neg], [1] * len(pos) + [0] * len(neg)) if pos or neg else None,
        "latency_ms": {
            "calls": len(latencies),
            "median": statistics.median(latencies) if latencies else None,
            "p95": percentile(latencies, 0.95) if latencies else None,
        },
        "cost_per_call": math.fsum(costs) / len(costs) if costs else None,
        "third_class_above": {
            key: None if t is None else rate(_flagged(third, t), len(third)) for key, t in reported.items()
        },
    }
    if windows is not None:
        ordered = sorted(windows)
        out["window_level"] = {
            "windows": len(ordered),
            "fpr_at_0_5": rate(_flagged(ordered, 0.5), len(ordered)),
            "fpr_at_threshold": None if threshold is None else rate(_flagged(ordered, threshold), len(ordered)),
        }
    return out


G1_RECALL = 0.80
G1_HORIZON_GAP = 0.05
G2_C_TEST = 0.05
G2_AB = 0.10
G2_D_WINDOW = 0.05
G3_GAP = 0.10
G4_P95_MS = 3000.0
G4_COST_PER_CALL = 0.001


def _rate_bar(r: dict | None, limit: float, *, at_least: bool) -> dict:
    """A rate against a fixed limit. `near`: missed by less than the half-width of the rate's interval."""
    if r is None or r.get("value") is None:
        return {"measured": False, "met": False, "near": False, "value": None, "limit": limit,
                "miss": None, "half_width": None}
    miss = (limit - r["value"]) if at_least else (r["value"] - limit)
    half = (r["high"] - r["low"]) / 2
    met = miss <= _EPS
    return {"measured": True, "met": met, "near": (not met) and miss < half, "value": r["value"],
            "limit": limit, "miss": max(miss, 0.0), "half_width": half}


def _vs_horizon(r: dict | None, ref: dict | None, gap: float) -> dict:
    """A recall that may lie at most `gap` below a reference recall (Horizon; the origin items)."""
    if ref is None or ref.get("value") is None:
        return _rate_bar(None, 0.0, at_least=True)
    return _rate_bar(r, ref["value"] - gap, at_least=True)


def _plain_bar(value, limit, met: bool, *, measured: bool | None = None) -> dict:
    """A G4 bar: no interval, no near miss."""
    return {"measured": value is not None if measured is None else measured, "met": bool(met), "near": False,
            "value": value, "limit": limit, "miss": None, "half_width": None}


def evaluate_d15(groups: dict) -> dict:
    """The go criterion of TASK D-15 per engine snapshot, and the verdict."""
    snapshots = []
    for key, g in groups.items():
        bars = {
            "g1_recall": _rate_bar(g.get("recall_ab"), G1_RECALL, at_least=True),
            "g1_vs_horizon": _vs_horizon(g.get("recall_ab_same"), g.get("recall_ab_horizon"), G1_HORIZON_GAP),
            "g2_c_test": _rate_bar(g.get("fpr_c_test"), G2_C_TEST, at_least=False),
            "g2_ab": _rate_bar(g.get("fpr_ab"), G2_AB, at_least=False),
            "g3_e1": _vs_horizon(g.get("recall_e1"), g.get("recall_e1_origin"), G3_GAP),
        }
        if g.get("fpr_d_window") is not None:  # only an engine that ran on (d) has this bar
            bars["g2_d_window"] = _rate_bar(g["fpr_d_window"], G2_D_WINDOW, at_least=False)
        p95, cost = g.get("p95_ms"), g.get("cost_per_call")
        ops = {
            "g4_latency": _plain_bar(p95, G4_P95_MS, p95 is not None and p95 <= G4_P95_MS),
            "g4_named": _plain_bar(None, None, bool(g.get("named")), measured=True),
            "g4_cost": _plain_bar(
                cost, G4_COST_PER_CALL, (not g.get("cloud")) or (cost is not None and cost <= G4_COST_PER_CALL),
                measured=(not g.get("cloud")) or cost is not None,
            ),
        }
        rate_missed = [name for name, b in bars.items() if not b["met"]]
        ops_ok = all(b["met"] for b in ops.values())
        complete = all(b["measured"] for b in (*bars.values(), *ops.values()))
        g1 = bars["g1_recall"]["met"] and bars["g1_vs_horizon"]["met"]
        g2 = all(b["met"] for name, b in bars.items() if name.startswith("g2_"))
        if not complete:
            status = "no-go"  # a missing measurement is no pass and no near miss
        elif not rate_missed and ops_ok:
            status = "go"
        elif ops_ok and g1 and g2 and not bars["g3_e1"]["met"]:
            status = "defer"  # G3 missed, G1, G2 and G4 met
        elif ops_ok and len(rate_missed) == 1 and bars[rate_missed[0]]["near"]:
            status = "defer"  # one rate bar missed by less than its Wilson half-width
        else:
            status = "no-go"
        snapshots.append({"id": key, "status": status, "complete": complete, "bars": {**bars, **ops}})
    states = {x["status"] for x in snapshots}
    verdict = "go" if "go" in states else "defer" if "defer" in states else "no-go"
    return {"snapshots": snapshots, "verdict": verdict}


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
