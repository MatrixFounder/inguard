"""Shared helper of the WI-18 decision-model spike harness (Task 003-02, AD-15).

Standard library only: `analyze.py` imports this module, so it carries no third-party import.

The print rule of AC-6.9 lives here. With `--source d` a script prints only counts, the whole-file
sha256, HTTP status codes, engine ids and kinds, and exception class names, on standard output and
standard error. `DPrint` is the only printer such a script uses, and `guarded_main` is the only
entry point that runs it.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import sys
import urllib.parse
import warnings
from collections.abc import Callable
from pathlib import Path

SPIKE_TAG = "wi18-spike"
COMPOSITE_TAG = "wi18-composite"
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

BUDGET_USD = 0.60
BUDGET_MARGIN_USD = 0.10
FPR_CEILING = 0.05
MAX_TOKENS = 1024

SOURCES = ("a", "b", "c", "d", "e", "f")
D_ENGINE = "mlx-d1-2b"
D_API = f"http://127.0.0.1:{LOCAL_PORT}"

# The fixed labels a `DPrint` line may carry, bound to the method that prints them.
COUNT_NAMES = frozenset(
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
        "timed",
        "variants",
    }
)
SHA256_NAMES = frozenset({"dataset_sha256", "scores_sha256", "timing_sha256"})
STATUS_NAMES = frozenset({"http_status", "run_status", "sidecar_status", "playground_status"})
PRINT_NAMES = COUNT_NAMES | SHA256_NAMES | STATUS_NAMES

_ENGINE_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_SHA_RE = re.compile(r"[0-9a-f]{64}")
_ID_PART_RE = re.compile(r"[a-z0-9]+")
_ITEM_ID_RE = re.compile(r"([a-z0-9]+)-([a-z0-9]+)-(0|[1-9][0-9]*)-w(0|[1-9][0-9]*)")
_CLASS_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")

# The only stream `DPrint` writes to during a (d) run: a dup of the original fd 1.
_OUT = None


def is_loopback_http_url(url: str) -> bool:
    """True for `http://127.0.0.1[:port]` or `http://localhost[:port]` with an empty or `/` path and no
    userinfo, query or fragment. Every URL a spike script is given (`--api`, `--sidecar-url`) passes this
    before any connection: nothing leaves the machine (AD-15)."""
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # noqa: B018 - a bad port raises ValueError
    except (ValueError, AttributeError):
        return False
    return (
        parts.scheme == "http"
        and parts.hostname in ("127.0.0.1", "localhost")
        and parts.username is None
        and parts.path in ("", "/")
        and not parts.query
        and not parts.fragment
    )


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
        "timing": work_dir / "timing",
        "composite_data": work_dir / "composite-data",
        "registry_composite": work_dir / "registry.composite.yaml",
    }


def _check_part(value: str, what: str) -> str:
    if not isinstance(value, str) or not _ID_PART_RE.fullmatch(value):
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
    m = _ITEM_ID_RE.fullmatch(value) if isinstance(value, str) else None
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

    @staticmethod
    def _name(name: str, allowed: frozenset) -> str:
        if name not in allowed:
            raise ValueError("unknown print name")
        return name

    @staticmethod
    def _line(key: str, value: str) -> None:
        stream = _OUT if _OUT is not None else sys.stdout
        stream.write(f"{key}={value}\n")
        stream.flush()

    def count(self, name: str, value: int) -> None:
        name = self._name(name, COUNT_NAMES)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("a count is a non-negative integer")
        self._line(name, str(value))

    def sha256(self, name: str, hexdigest: str) -> None:
        name = self._name(name, SHA256_NAMES)
        ok = isinstance(hexdigest, str) and _SHA_RE.fullmatch(hexdigest) is not None
        self._line(name, hexdigest if ok else "invalid")

    def status(self, name: str, code: int) -> None:
        name = self._name(name, STATUS_NAMES)
        if isinstance(code, bool) or not isinstance(code, int) or not 100 <= code <= 599:
            raise ValueError("an HTTP status code is 100 to 599")
        self._line(name, str(code))

    def engine(self, engine_id: str, kind: str) -> None:
        ok = all(isinstance(v, str) and _ENGINE_RE.fullmatch(v) is not None for v in (engine_id, kind))
        self._line("engine", f"{engine_id}:{kind}" if ok else "invalid")

    def error_code(self, code: str) -> None:
        """A closed error code of the library (`sidecar_error`), printed like a class name."""
        ok = isinstance(code, str) and _CLASS_NAME_RE.fullmatch(code) is not None
        self._line("error", code if ok else "invalid")

    def error(self, exc: BaseException) -> None:
        name = type(exc).__name__
        self._line("error", name if _CLASS_NAME_RE.fullmatch(name) else "invalid")


class UsageError(Exception):
    """A rejected command line, reported by class name only."""


def _is_d_run(argv: list[str]) -> bool:
    for i, arg in enumerate(argv):
        if arg == "--source" and i + 1 < len(argv) and argv[i + 1] == "d":
            return True
        if arg == "--source=d":
            return True
    return False


def _report(printer: DPrint, exc: BaseException, code: int) -> int:
    """Print the class name of `exc`; a printer failure never leaves the (d) path."""
    try:
        printer.error(exc)
    except BaseException:  # noqa: BLE001 - nothing may leave the (d) path
        pass
    return code


def _silence() -> tuple | None:
    """Flush, keep a dup of fd 1 for `DPrint`, and point fd 1, fd 2, stdout and stderr at devnull."""
    global _OUT
    if _OUT is not None:  # nested (d) run: the outer silence and _OUT hold
        return None
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except BaseException:  # noqa: BLE001
            pass
    saved1, saved2 = os.dup(1), os.dup(2)
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    null = os.open(os.devnull, os.O_RDWR)
    try:
        os.dup2(null, 1)
        os.dup2(null, 2)
    finally:
        os.close(null)
    null_out = open(os.devnull, "w", encoding="utf-8")
    null_err = open(os.devnull, "w", encoding="utf-8")
    state = (saved1, saved2, out, sys.stdout, sys.stderr, null_out, null_err)
    sys.stdout, sys.stderr = null_out, null_err
    _OUT = out
    return state


def _restore(state: tuple) -> None:
    """Give fd 1, fd 2, stdout and stderr back (in-process callers only)."""
    global _OUT
    saved1, saved2, out, old_out, old_err, null_out, null_err = state
    _OUT = None
    for stream in (null_out, null_err):
        try:
            stream.close()
        except BaseException:  # noqa: BLE001
            pass
    sys.stdout, sys.stderr = old_out, old_err
    for saved, fd in ((saved1, 1), (saved2, 2)):
        try:
            os.dup2(saved, fd)
        finally:
            os.close(saved)
    try:
        out.close()
    except BaseException:  # noqa: BLE001
        pass


def _run_d(main: Callable[[list[str]], int], argv: list[str], *, restore: bool) -> int:
    """Run `main` under the print rule; no exception and no stray byte leaves this function."""
    printer = DPrint()
    previous_disable = logging.root.manager.disable
    state = None
    try:
        state = _silence()
        logging.disable(10**6)  # above every level, level 60 included
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                rc = main(argv)
                return 0 if rc is None else rc if isinstance(rc, int) else 1
            except NotImplementedError as exc:
                return _report(printer, exc, 3)
            except SystemExit as exc:
                code = 0 if exc.code is None else exc.code if isinstance(exc.code, int) else 1
                if code != 0:
                    return _report(printer, UsageError() if code == 2 else exc, code)
                return 0
            except BaseException as exc:  # noqa: BLE001 - the print rule covers every failure
                return _report(printer, exc, 1)
    except BaseException:  # noqa: BLE001 - setup failure: stay silent
        return 1
    finally:
        try:
            logging.disable(previous_disable)
        except BaseException:  # noqa: BLE001
            pass
        if restore and state is not None:
            try:
                _restore(state)
            except BaseException:  # noqa: BLE001
                pass


def guarded_main(
    main: Callable[[list[str]], int], argv: list[str], *, always_d: bool = False
) -> int:
    """Run `main`; map `NotImplementedError` to exit 3.

    For a `--source d` run (or `always_d`: `analyze.py` has no `--source` and may read the (d) run
    records) every exception is caught and only its class name is printed. File descriptors 1 and
    2 point at devnull during the run and are restored afterwards, for in-process callers. Real
    scripts use `script_main`, which never restores them.
    """
    if not (always_d or _is_d_run(argv)):
        try:
            return main(argv)
        except NotImplementedError as exc:
            DPrint().error(exc)
            return 3
    return _run_d(main, argv, restore=True)


def script_main(main: Callable[[list[str]], int], *, always_d: bool = False) -> None:
    """The `__main__` entry of every script. A (d) run ends with `os._exit` and keeps fd 1 and fd 2
    on devnull, so `atexit` callbacks, finalizers and interpreter shutdown cannot print.

    A (d) run ends in `os._exit`: `main` closes every file it writes (use `with`) before it
    returns; a writer still open at return loses its buffered bytes, in a (d) run only."""
    argv = sys.argv[1:]
    if not (always_d or _is_d_run(argv)):
        sys.exit(guarded_main(main, argv))
    rc = _run_d(main, argv, restore=False)
    try:
        if _OUT is not None:
            _OUT.flush()
    except BaseException:  # noqa: BLE001
        pass
    os._exit(rc if 0 <= rc <= 255 else 1)
