"""Spike runs against the playground API (Task 003-02 stub; Task 003-07 implements it). AD-15, AC-6.9."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402

LOCAL_API = _spike.D_API


def recorded_spend(runs_dir: Path) -> float:
    """The sum of `cost_usd` over the run records under `runs_dir/*/*.json` tagged `wi18-spike`."""
    raise NotImplementedError


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", allow_abbrev=False)
    p.add_argument("--print-budget", action="store_true")
    p.add_argument("--runs-dir", required=True, type=Path)
    p.add_argument("--unrecorded-usd", type=float, default=0.0)
    p.add_argument("--source", choices=_spike.SOURCES)
    p.add_argument("--engine", action="append")
    p.add_argument("--api")
    p.add_argument("--estimate-only", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    p = _parser()
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if not math.isfinite(args.unrecorded_usd) or args.unrecorded_usd < 0:
        p.error("--unrecorded-usd is a finite non-negative number")
    if args.print_budget:
        if args.source or args.engine or args.api or args.estimate_only:
            p.error("--print-budget takes no run options")
        raise NotImplementedError
    if not args.source or not args.engine or not args.api:
        p.error("--source, --engine and --api are required")
    if args.source == "d":
        if any(e != _spike.D_ENGINE for e in args.engine) or args.api != LOCAL_API:
            p.error("source d runs the local engine on the local API only")
    raise NotImplementedError


if __name__ == "__main__":
    _spike.script_main(main)
