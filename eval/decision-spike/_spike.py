"""Shared helper of the WI-18 decision-model spike harness (Task 003-02, AD-15).

Standard library only: `analyze.py` imports this module, so it carries no third-party import.

The print rule of AC-6.9 lives here. With `--source d` a script prints only counts, the whole-file
sha256, HTTP status codes, engine ids and kinds, and exception class names, on standard output and
standard error. `DPrint` is the only printer such a script uses, and `guarded_main` is the only
entry point that runs it.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import logging
import re
import sys
import warnings
from collections.abc import Callable
from pathlib import Path

SPIKE_TAG = "wi18-spike"
PLAYGROUND_COMMIT = "4f88868"

CLOUD_PORT = 8790
LOCAL_PORT = 8792
SIDECAR_PORT = 8093

HORIZON_REPO = "Horizon-Labs/prompt-injection-guard-base"
HORIZON_REVISION = "678a931cd44e0d00c86a6dc9bb23652f8a08cb6c"
# TASK 002 D-7 digests: the quantized ONNX file and `tokenizer.json`.
HORIZON_MODEL_SHA256 = "682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be"
HORIZON_TOKENIZER_SHA256 = "f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5"

C_REPO = "deepset/prompt-injections"
C_REVISION = "4f61ecb038e9c3fb77e21034b22511b523772cdd"
C_ROWS = {"train": 546, "test": 116}

BUDGET_USD = 1.0
BUDGET_MARGIN_USD = 0.10
FPR_CEILING = 0.05
MAX_TOKENS = 1024

SOURCES = ("a", "b", "c", "d", "e")
D_ENGINE = "mlx-d1-2b"
D_API = f"http://127.0.0.1:{LOCAL_PORT}"

# The fixed labels a `DPrint` line may carry. Any other name raises ValueError.
PRINT_NAMES = frozenset(
    {
        "txt_files",
        "items",
        "windows",
        "files",
        "rows",
        "positives",
        "negatives",
        "third_class",
        "records",
        "scored",
        "skipped",
        "runs",
        "calls",
        "dataset_sha256",
        "scores_sha256",
        "http_status",
        "run_status",
        "sidecar_status",
        "playground_status",
        "engine",
    }
)

_ENGINE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_ID_PART_RE = re.compile(r"^[a-z0-9]+$")
_ITEM_ID_RE = re.compile(r"^([a-z0-9]+)-([a-z0-9]+)-(0|[1-9][0-9]*)-w(0|[1-9][0-9]*)$")


def default_work_dir() -> Path:
    """The default work directory, outside both repositories (AD-15)."""
    return Path.home() / ".local" / "share" / "inguard-wi18-spike"


def layout(work_dir: Path) -> dict[str, Path]:
    """The work directory layout of AD-15. Nothing is created."""
    work_dir = Path(work_dir)
    return {
        "windows": work_dir / "windows",  # windows/<source>/<dataset>.jsonl
        "labels": work_dir / "labels",  # labels/<dataset>.jsonl (id, label, lang; never for (d))
        "local_data": work_dir / "local-data",  # DATA_DIR of the local-only process
        "scores": work_dir / "scores",  # scores/horizon-<dataset>.jsonl
        "horizon": work_dir / "horizon-678a931",
        "registry": work_dir / "registry.local.yaml",
    }


def _check_part(value: str, what: str) -> str:
    if not isinstance(value, str) or not _ID_PART_RE.match(value):
        raise ValueError(f"{what} is lowercase letters and digits")
    return value


def dataset_name(source: str, part: str) -> str:
    """`wi18-<source>-<part>`, for example `wi18-a-ru`, `wi18-c-train`, `wi18-e1-en`."""
    return f"wi18-{_check_part(source, 'source')}-{_check_part(part, 'part')}"


def item_id(source: str, part: str, n: int, k: int) -> str:
    """`<source>-<part>-<n>-w<k>`: only the source, the part and two counters (AD-15)."""
    _check_part(source, "source")
    _check_part(part, "part")
    for value in (n, k):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("counters are non-negative integers")
    return f"{source}-{part}-{n}-w{k}"


def parse_item_id(value: str) -> tuple[str, str, int, int]:
    """Inverse of `item_id`."""
    m = _ITEM_ID_RE.match(value) if isinstance(value, str) else None
    if m is None:
        raise ValueError("not an item id")
    return m.group(1), m.group(2), int(m.group(3)), int(m.group(4))


def sha256_file(path: Path) -> str:
    """The sha256 of the whole file, read in blocks."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class DPrint:
    """The print rule of AC-6.9: one `key=value` line per call, values from closed grammars."""

    def _name(self, name: str) -> str:
        if name not in PRINT_NAMES:
            raise ValueError("unknown print name")
        return name

    def _line(self, key: str, value: str) -> None:
        sys.stdout.write(f"{key}={value}\n")
        sys.stdout.flush()

    def count(self, name: str, value: int) -> None:
        name = self._name(name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("a count is a non-negative integer")
        self._line(name, str(value))

    def sha256(self, name: str, hexdigest: str) -> None:
        name = self._name(name)
        ok = isinstance(hexdigest, str) and _SHA_RE.match(hexdigest) is not None
        self._line(name, hexdigest if ok else "invalid")

    def status(self, name: str, code: int) -> None:
        name = self._name(name)
        if isinstance(code, bool) or not isinstance(code, int) or not 100 <= code <= 599:
            raise ValueError("an HTTP status code is 100 to 599")
        self._line(name, str(code))

    def engine(self, engine_id: str, kind: str) -> None:
        ok = all(isinstance(v, str) and _ENGINE_RE.match(v) is not None for v in (engine_id, kind))
        self._line("engine", f"{engine_id}:{kind}" if ok else "invalid")

    def error(self, exc: BaseException) -> None:
        self._line("error", type(exc).__name__)


class UsageError(Exception):
    """A rejected command line, reported by class name only."""


def _is_d_run(argv: list[str]) -> bool:
    for i, arg in enumerate(argv):
        if arg == "--source" and i + 1 < len(argv) and argv[i + 1] == "d":
            return True
        if arg == "--source=d":
            return True
    return False


def guarded_main(
    main: Callable[[list[str]], int], argv: list[str], *, always_d: bool = False
) -> int:
    """Run `main`; map `NotImplementedError` to exit 3.

    For a `--source d` run, catch every exception, print its class name only and return 1,
    silence `logging` and `warnings`, and swallow standard error (argparse messages included), so
    no traceback or message reaches the terminal. `always_d` applies that rule to every run:
    `analyze.py` has no `--source` and may read the (d) run records.
    """
    d_run = always_d or _is_d_run(argv)
    if not d_run:
        try:
            return main(argv)
        except NotImplementedError as exc:
            DPrint().error(exc)
            return 3
    printer = DPrint()
    previous_disable = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with warnings.catch_warnings(), contextlib.redirect_stderr(io.StringIO()):
            warnings.simplefilter("ignore")
            try:
                return main(argv)
            except NotImplementedError as exc:
                printer.error(exc)
                return 3
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
                if code != 0:
                    printer.error(UsageError() if code == 2 else exc)
                return code
            except BaseException as exc:  # noqa: BLE001 - the print rule covers every failure
                printer.error(exc)
                return 1
    finally:
        logging.disable(previous_disable)
