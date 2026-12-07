"""Latency timing of the Horizon sidecar (Task 004-03 stub, AD-18 rule 8).

Stub: the interface only. The implementation (Task 004-09) warms the sidecar up, sends one window per
call, writes rows `{id, ms}` under `timing/`, accepts a loopback sidecar URL only and takes the sources
`a` and `b` only. `main` raises `NotImplementedError` before any connection.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _spike  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="timing.py", allow_abbrev=False)
    p.add_argument("--source", required=True, choices=("a", "b"))
    p.add_argument("--work-dir", type=Path, default=_spike.default_work_dir())
    p.add_argument("--sidecar-url", required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    _parser().parse_args(sys.argv[1:] if argv is None else argv)
    raise NotImplementedError("timing.py (Task 004-09)")


if __name__ == "__main__":
    _spike.script_main(main)
