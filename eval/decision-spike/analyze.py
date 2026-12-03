"""Spike analysis (Task 003-02 stub; Task 003-09 implements it). Standard library only. AD-15, AC-6.9."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="analyze.py", allow_abbrev=False)
    p.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    p.add_argument("--runs-dir", required=True, action="append", type=Path)
    p.add_argument("--out", required=True, type=Path)
    return p


def main(argv: list[str] | None = None) -> int:
    _parser().parse_args(sys.argv[1:] if argv is None else argv)
    raise NotImplementedError


if __name__ == "__main__":
    sys.exit(_spike.guarded_main(main, sys.argv[1:], always_d=True))
