"""Horizon baseline scoring (Task 003-07). AD-15, AC-6.9.

Scores the stored windows (`windows/<source>/<dataset>.jsonl`, written by `export.py data`) with a local
`inguard.sidecar` through `HttpDetector`, and writes `scores/horizon-<dataset>.jsonl`: `id` (the item id
without `-w<k>`), `window` (`<k>`) and `score`, nothing else. It prints counts, error codes and the
score-file sha256 (`_spike.DPrint`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="horizon.py", allow_abbrev=False)
    p.add_argument("--source", required=True, choices=_spike.SOURCES)
    p.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    p.add_argument("--sidecar-url", required=True)
    return p


MODEL = "horizon-678a931"


async def _score(texts: list[str], url: str) -> tuple[dict[int, float], list[str]]:
    from inguard.detectors import HttpDetector, Window

    detector = HttpDetector(url, MODEL, timeout_ms=120000, expected_model_sha256=_spike.HORIZON_MODEL_SHA256)
    wins = [Window(idx=i, unit_from=0, unit_to=0, token_count=0, text=t) for i, t in enumerate(texts)]
    result = await detector.run(wins)
    scores = {m.window_idx: m.score for m in result.window_meta if m.score is not None}
    return scores, [e.code for e in result.errors]


def main(argv: list[str] | None = None) -> int:
    p = _parser()
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if not _spike.is_loopback_http_url(args.sidecar_url):
        p.error("--sidecar-url is a loopback http URL")
    d = args.source == "d"
    lay = _spike.layout(args.work_dir)
    printer = _spike.DPrint()
    files = sorted(p for p in (lay["windows"] / args.source).iterdir() if p.suffix == ".jsonl" and p.is_file())
    if not files:
        printer.count("files", 0)
        return 1
    total, failed = 0, False
    lay["scores"].mkdir(parents=True, exist_ok=True)
    for path in files:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        scores, errors = asyncio.run(_score([r["text"] for r in rows], args.sidecar_url))
        out = lay["scores"] / f"horizon-{path.stem}.jsonl"
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            for i, row in enumerate(rows):
                if i not in scores:
                    continue
                source, part, n, k = _spike.parse_item_id(row["id"])
                fh.write(json.dumps({"id": f"{source}-{part}-{n}", "window": k, "score": scores[i]}) + "\n")
        total += len(rows)
        if not d:
            print(f"dataset={path.stem}", flush=True)
        printer.count("scored", len(scores))
        printer.sha256("scores_sha256", _spike.sha256_file(out))
        for code in sorted(set(errors)):
            printer.error_code(code)
            failed = True
    printer.count("files", len(files))
    printer.count("windows", total)
    return 1 if failed else 0


if __name__ == "__main__":
    _spike.script_main(main)
