"""Horizon baseline scoring (Task 003-02 stub; Task 003-07 implements it). AD-15, AC-6.9."""

from __future__ import annotations

import argparse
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


def main(argv: list[str] | None = None) -> int:
    _parser().parse_args(sys.argv[1:] if argv is None else argv)
    raise NotImplementedError


if __name__ == "__main__":
    sys.exit(_spike.guarded_main(main, sys.argv[1:]))
