"""Spike export (Task 003-02 stub; Tasks 003-06 and 003-07 implement it). AD-15, AC-6.9."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="export.py", allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    reg = sub.add_parser("registry", allow_abbrev=False)
    reg.add_argument("--playground-dir", required=True, type=Path)
    reg.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    hz = sub.add_parser("horizon-files", allow_abbrev=False)
    hz.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    data = sub.add_parser("data", allow_abbrev=False)
    data.add_argument("--source", required=True, choices=_spike.SOURCES)
    data.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    data.add_argument("--sidecar-url", required=True)
    data.add_argument("--playground-dir", type=Path)
    data.add_argument("--transcripts", action="append", type=Path)
    return p


def main(argv: list[str] | None = None) -> int:
    p = _parser()
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "data":
        if args.transcripts is not None and args.source != "d":
            p.error("--transcripts is valid with --source d only")
        if args.source == "d" and args.playground_dir is not None:
            p.error("--playground-dir is refused with --source d")
    raise NotImplementedError


if __name__ == "__main__":
    sys.exit(_spike.guarded_main(main, sys.argv[1:]))
