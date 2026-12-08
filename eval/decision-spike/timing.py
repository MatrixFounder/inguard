"""Latency timing of the Horizon sidecar (Task 004-09, AD-18 rule 8).

Reads `windows/<source>/wi18-<source>-*.jsonl` (`id`, `text`) in file name order. One warm-up call
(the first window of the first file that has one) writes no row. Then one window per call in
sequence, no retry.
Writes `timing/horizon-<dataset>.jsonl`: rows `{id, ms}` in window order; `ms` is the client round
trip of a call that returned a score with no error, else null. The sidecar URL is a loopback http
URL, checked before `inguard` is imported; the sources are `a` and `b`. Prints go through `DPrint`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402

MODEL = "horizon-678a931"


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="timing.py", allow_abbrev=False)
    p.add_argument("--source", required=True, choices=("a", "b"))
    p.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    p.add_argument("--sidecar-url", required=True)
    return p


async def _measure(url: str, datasets: list[list[tuple[str, str]]]):
    """Warm up, then time every window.

    Returns (warm-up error codes, per dataset (rows, error codes)).
    """
    from inguard.detectors import HttpDetector, Window

    detector = HttpDetector(url, MODEL, timeout_ms=120000, expected_model_sha256=_spike.HORIZON_MODEL_SHA256)

    async def call(text: str) -> tuple[float | None, list[str]]:
        t0 = time.perf_counter()
        result = await detector.run([Window(idx=0, unit_from=0, unit_to=0, token_count=0, text=text)])
        elapsed = (time.perf_counter() - t0) * 1000
        scored = any(m.score is not None for m in result.window_meta)
        return (elapsed if scored and not result.errors else None), [e.code for e in result.errors]

    first = next(text for rows in datasets for _wid, text in rows[:1])
    _ms, warm_errors = await call(first)
    if warm_errors or _ms is None:
        return warm_errors, []
    out = []
    for rows in datasets:
        timed, errors = [], []
        for wid, text in rows:
            ms, codes = await call(text)
            timed.append({"id": wid, "ms": ms})
            errors.extend(codes)
        out.append((timed, errors))
    return [], out


def main(argv: list[str] | None = None) -> int:
    p = _parser()
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if not _spike.is_loopback_http_url(args.sidecar_url):
        p.error("--sidecar-url is a loopback http URL")
    lay = _spike.layout(args.work_dir)
    printer = _spike.DPrint()
    src = lay["windows"] / args.source
    files = sorted(f for f in src.glob(f"wi18-{args.source}-*.jsonl") if f.is_file()) if src.is_dir() else []
    if not files:
        printer.count("files", 0)
        return 1
    datasets = []
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        datasets.append([(r["id"], r["text"]) for r in map(json.loads, filter(str.strip, lines))])
    total = sum(len(rows) for rows in datasets)
    if total == 0:  # nothing to time: no warm-up call, no file
        printer.count("files", len(files))
        printer.count("windows", 0)
        return 1
    warm_errors, results = asyncio.run(_measure(args.sidecar_url, datasets))
    if warm_errors or not results:
        for code in sorted(set(warm_errors)):
            printer.error_code(code)
        return 1
    lay["timing"].mkdir(parents=True, exist_ok=True)
    failed = False
    for path, (rows, errors) in zip(files, results):
        out = lay["timing"] / f"horizon-{path.stem}.jsonl"
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
        printer.count("timed", sum(1 for r in rows if r["ms"] is not None))
        printer.sha256("timing_sha256", _spike.sha256_file(out))
        for code in sorted(set(errors)):
            printer.error_code(code)
        failed = failed or any(r["ms"] is None for r in rows)
    printer.count("files", len(files))
    printer.count("windows", total)
    return 1 if failed else 0


if __name__ == "__main__":
    _spike.script_main(main)
