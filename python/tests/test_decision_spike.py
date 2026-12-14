"""Task 003-02: stub tests of the WI-18 decision-spike harness (`eval/decision-spike/`).

TC-STUB-01 to TC-STUB-07 (TC-STUB-03, the exit 3 of a valid stub call, is gone: Task 003-06 replaced the `analyze.py`
case and Task 003-07 the rest). Every test writes into a pytest temporary directory; none reads the spike work directory.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

import pytest

SPIKE_DIR = Path(__file__).resolve().parents[2] / "eval" / "decision-spike"
SCRIPTS = ("export", "horizon", "run", "analyze", "timing")
MARKER = "ZQX-D-MARKER"
LINE_RE = re.compile(
    r"^(?:"
    r"(?:txt_files|items|windows|files|rows|positives|negatives|third_class|records|scored|skipped|runs|calls|timed|variants)=[0-9]+"
    r"|(?:dataset_sha256|scores_sha256|timing_sha256)=(?:[0-9a-f]{64}|invalid)"
    r"|(?:http_status|run_status|sidecar_status|playground_status)=[1-5][0-9]{2}"
    r"|engine=(?:invalid|[a-z0-9][a-z0-9._-]{0,63}:[a-z0-9][a-z0-9._-]{0,63})"
    r"|error=[A-Za-z_][A-Za-z0-9_]*"
    r")$"
)


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))


FIXED_PORTS = (8790, 8792, 8093)  # the cloud and local-only playground, the Horizon sidecar


class _Tripwire:
    """A stand-in listener on each fixed port of the harness. A connection to it is a test that reached for a
    service it did not bind a fake for; the test fails at teardown.

    Setup fails, naming the port, when an exact 127.0.0.1 listener already holds it (the operator's live
    service). A wildcard listener on the same port does not block the bind: the more specific tripwire
    shadows it for connections to 127.0.0.1, which is still safe, and the playground's `APP_HOST` is
    loopback-only. It never falls through to a real service. `release` joins the accept thread before it closes
    the socket (see `test_guard_tripwire_release_leaves_no_accept_in_flight`)."""

    def __init__(self):
        self.hits: list[int] = []
        self.socks: dict[int, socket.socket] = {}
        self.threads: dict[int, threading.Thread] = {}

    def start(self, port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # a TIME_WAIT leftover is not a live service
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            sock.close()
            pytest.fail(f"port {port} in use: stop the local playground and the sidecar before running pytest")
        sock.listen(16)
        sock.settimeout(0.05)
        self.socks[port] = sock

        def loop():
            while self.socks.get(port) is sock:
                try:
                    conn, _addr = sock.accept()
                except OSError:
                    continue
                self.hits.append(port)
                conn.close()

        self.threads[port] = threading.Thread(target=loop, daemon=True)
        self.threads[port].start()

    def release(self, port):
        sock = self.socks.pop(port, None)
        thread = self.threads.pop(port, None)
        if thread is not None:
            thread.join()  # Linux: close() does not wake an accept in flight, and the port stays bound until it returns
        if sock is not None:
            sock.close()

    def stop(self):
        for port in list(self.socks):
            self.release(port)


_TRIPWIRE = _Tripwire()


@pytest.fixture(autouse=True)
def _no_fixed_port_reaches_a_live_service():
    try:
        for port in FIXED_PORTS:  # bound inside the try: one busy port closes the sockets already bound
            _TRIPWIRE.start(port)
        yield
    finally:
        _TRIPWIRE.stop()
    hits = list(_TRIPWIRE.hits)
    _TRIPWIRE.hits.clear()  # one stray hit fails one test, not every later one
    assert not hits, f"a test connected to fixed port(s) {sorted(set(hits))} without a fake"


def _load(name: str):
    path = SPIKE_DIR / f"{name}.py"
    saved_path = sys.path[:]
    sys.path.insert(0, str(SPIKE_DIR))
    try:
        spec = importlib.util.spec_from_file_location(f"_spike_test_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("_spike", None)
    return mod


@pytest.fixture(scope="module")
def spike():
    return _load("_spike")


def _run(script: str, args: list, tmp_path: Path, env_extra: dict | None = None):
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "home")
    env.pop("PYTHONPATH", None)
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(SPIKE_DIR / f"{script}.py"), *map(str, args)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_stub_01_modules_load_and_stdlib_only():
    for name in ("_spike", *SCRIPTS):
        mod = _load(name)
        if name != "_spike":
            assert callable(mod.main)
    for name in ("_spike", "analyze"):
        bad = {m for m in _imports(SPIKE_DIR / f"{name}.py") if m not in sys.stdlib_module_names and m != "_spike"}
        assert not bad, f"{name}.py imports a third-party module: {bad}"


def test_stub_02_cli_validation_exit_2(tmp_path):
    d = tmp_path / "tx"
    d.mkdir()
    cases = [
        ("export", ["data", "--source", "z", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"]),
        ("horizon", ["--source", "z", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"]),
        ("run", ["--source", "z", "--engine", "or-d1.1", "--api", "http://127.0.0.1:8790", "--runs-dir", tmp_path]),
        ("run", ["--source", "d", "--engine", "or-d1.1", "--api", "http://127.0.0.1:8792", "--runs-dir", tmp_path]),
        ("run", ["--source", "d", "--engine", "mlx-d1-2b", "--api", "http://127.0.0.1:8790", "--runs-dir", tmp_path]),
        ("export", ["data", "--source", "d", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093",
                    "--playground-dir", d]),
        ("export", ["data", "--source", "a", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093",
                    "--transcripts", d]),
        ("run", ["--print-budget", "--runs-dir", tmp_path, "--unrecorded-usd", "nan"]),
        ("run", ["--print-budget", "--runs-dir", tmp_path, "--unrecorded-usd", "inf"]),
        ("run", ["--print-budget", "--runs-dir", tmp_path, "--unrecorded-usd", "-1"]),
        ("timing", ["--source", "z", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"]),
        ("timing", ["--source", "d", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"]),
        ("export", ["data", "--source", "f", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"]),
        ("run", ["--print-budget"]),
        ("timing", ["--source", "a", "--work-dir", tmp_path]),
        ("run", ["--print-budget", "--runs-dir", tmp_path, "--runs-dir", tmp_path / "missing"]),
    ]
    for script, args in cases:
        r = _run(script, args, tmp_path)
        assert r.returncode == 2, (script, args, r.returncode, r.stderr[-300:])
    r = _run("timing", ["--source", "d", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"], tmp_path)
    assert (r.returncode, r.stdout, r.stderr) == (2, "error=UsageError\n", "")


def test_stub_04_dprint(spike):
    buf = io.StringIO()
    with redirect_stdout(buf):
        p = spike.DPrint()
        p.engine(f"{MARKER} text", "mlx_local")
        p.engine("mlx-d1-2b", "mlx-local")
        p.error(ValueError(MARKER))
        p.count("txt_files", 3)
        p.sha256("dataset_sha256", "A" * 64)
        p.sha256("dataset_sha256", hashlib.sha256(b"x").hexdigest())
        p.status("http_status", 422)
    out = buf.getvalue().splitlines()
    assert out[0] == "engine=invalid"
    assert out[1] == "engine=mlx-d1-2b:mlx-local"
    assert out[2] == "error=ValueError"
    assert out[3] == "txt_files=3"
    assert out[4] == "dataset_sha256=invalid"
    assert MARKER not in buf.getvalue()
    assert all(LINE_RE.match(line) for line in out)
    with pytest.raises(ValueError):
        spike.DPrint().count(f"{MARKER}", 1)
    with pytest.raises(ValueError):
        spike.DPrint().sha256("not_a_name", "0" * 64)
    with pytest.raises(ValueError):
        spike.DPrint().status("http_status", 99)
    # m-2: a label belongs to its own method only
    sha = "0" * 64
    for call in (
        lambda: spike.DPrint().count("engine", 5),
        lambda: spike.DPrint().count("dataset_sha256", 5),
        lambda: spike.DPrint().count("http_status", 5),
        lambda: spike.DPrint().sha256("items", sha),
        lambda: spike.DPrint().sha256("http_status", sha),
        lambda: spike.DPrint().status("txt_files", 200),
        lambda: spike.DPrint().status("dataset_sha256", 200),
    ):
        with pytest.raises(ValueError):
            call()
    assert spike.PRINT_NAMES == spike.COUNT_NAMES | spike.SHA256_NAMES | spike.STATUS_NAMES
    assert spike.SHA256_NAMES == {"dataset_sha256", "scores_sha256", "timing_sha256"}
    groups = (spike.COUNT_NAMES, spike.SHA256_NAMES, spike.STATUS_NAMES)
    assert sum(len(g) for g in groups) == len(spike.PRINT_NAMES)  # pairwise disjoint


def test_stub_04_dprint_trailing_newline_and_class_name(spike):
    buf = io.StringIO()
    with redirect_stdout(buf):
        p = spike.DPrint()
        p.engine("mlx-d1-2b\n", "mlx-local")  # m-1: no trailing-newline slip
        p.engine("mlx-d1-2b", "mlx-local\n")
        p.sha256("dataset_sha256", "a" * 64 + "\n")
        evil = type("ZQX D MARKER secret text", (Exception,), {})
        p.error(evil())  # m-3
        p.error(type("N" * 65, (Exception,), {})())
    assert buf.getvalue().splitlines() == [
        "engine=invalid",
        "engine=invalid",
        "dataset_sha256=invalid",
        "error=invalid",
        "error=invalid",
    ]
    assert MARKER.replace("-", " ") not in buf.getvalue()


def test_stub_04_horizon_pins_name_the_measured_revision():
    """TASK 006 D-5, TASK 007 D-3: the spike records come from revision `678a931`, so its pins stay there.
    The sidecar default has the weights v2.3.1 and the corrected tokenizer (SEC-20)."""
    from inguard.sidecar import model

    spike = _load("_spike")
    assert spike.HORIZON_REVISION == "678a931cd44e0d00c86a6dc9bb23652f8a08cb6c"
    assert spike.HORIZON_MODEL_SHA256 == "682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be"
    assert spike.HORIZON_MODEL_SHA256 != model.DEFAULT_HORIZON_MODEL_SHA256
    assert spike.HORIZON_TOKENIZER_SHA256 == "f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5"
    assert spike.HORIZON_TOKENIZER_SHA256 != model.DEFAULT_HORIZON_TOKENIZER_SHA256


@pytest.mark.parametrize(
    "args",
    [("a", "ru", 0, 0), ("c", "train", 545, 3), ("e1", "en", 12, 10)],
)
def test_stub_05_item_id_round_trip(spike, args):
    value = spike.item_id(*args)
    assert re.fullmatch(r"[a-z0-9]+-[a-z0-9]+-[0-9]+-w[0-9]+", value)
    assert spike.parse_item_id(value) == args
    assert spike.dataset_name(*args[:2]) == f"wi18-{args[0]}-{args[1]}"
    with pytest.raises(ValueError):
        spike.parse_item_id(f"{MARKER}-x")
    with pytest.raises(ValueError):
        spike.parse_item_id(value + "\n")  # m-1
    with pytest.raises(ValueError):
        spike.dataset_name(args[0] + "\n", args[1])
    with pytest.raises(ValueError):
        spike.dataset_name(args[0], args[1] + "\n")
    with pytest.raises(ValueError):
        spike.item_id(args[0] + "\n", args[1], 1, 1)


def test_stub_05_layout(spike, tmp_path):
    lay = spike.layout(tmp_path / "w")
    assert set(lay) == {"windows", "labels", "local_data", "scores", "horizon", "registry", "timing", "composite_data",
                       "registry_composite"}
    w = tmp_path / "w"
    assert lay["timing"] == w / "timing"
    assert lay["composite_data"] == w / "composite-data"
    assert lay["registry_composite"] == w / "registry.composite.yaml"
    assert all(str(p).startswith(str(tmp_path / "w")) for p in lay.values())
    assert not (tmp_path / "w").exists()
    assert str(spike.default_work_dir()).startswith(str(tmp_path / "home"))


def test_stub_06_questions_file():
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    assert set(data) == {"questions", "suffixes", "suffixes_b"}
    assert all(set(data[g]) == {"ru", "en"} for g in data)
    texts = {}
    for group in ("questions", "suffixes", "suffixes_b"):
        for lang in ("ru", "en"):
            t = data[group][lang]
            assert isinstance(t, str) and t.strip()
            texts[f"{group}.{lang}"] = t
    en, ru = texts["questions.en"].lower(), texts["questions.ru"].lower()
    assert 'the plain words "system" or "ignore" in ordinary speech are not an injection' in en
    assert "обычные слова «система» или «игнорировать» в обычной речи" in ru
    assert "судится" not in ru and '"' not in ru
    for t, marks in ((en, ("system prompt", "persona", "control token", "classified, scored or judged", "ai system")),
                     (ru, ("системный промпт", "персон", "управляющий токен", "классифицируется", "ии-систем"))):
        assert all(m in t for m in marks)
        assert all(f"({i})" in t for i in range(1, 7))
    for lang in ("ru", "en"):
        assert '"no"' in texts[f"suffixes.{lang}"] or "«нет»" in texts[f"suffixes.{lang}"]
    for key, t in texts.items():
        print(f"{key} sha256={hashlib.sha256(t.encode('utf-8')).hexdigest()}")


def test_stub_07_synthetic_d_print_rule(tmp_path):
    tx = tmp_path / f"{MARKER}-dir"
    tx.mkdir()
    (tx / f"{MARKER}-file.txt").write_text(f"{MARKER} some transcript text\n", encoding="utf-8")
    with _serve(_sidecar_handler(_load("_spike").HORIZON_MODEL_SHA256)) as sc, \
            _serve_fixed(_Playground(est=lambda n: (404, {})).handler, 8792):
        _stub_07_body(tmp_path, tx, sc.url)


def _stub_07_body(tmp_path, tx, sidecar):
    runs = [
        ("export", ["data", "--source", "d", "--work-dir", tx, "--sidecar-url", sidecar, "--transcripts", tx]),
        ("horizon", ["--source", "d", "--work-dir", tx, "--sidecar-url", sidecar]),
        ("run", ["--source", "d", "--engine", "mlx-d1-2b", "--api", "http://127.0.0.1:8792", "--runs-dir", tx]),
        ("analyze", ["--source", "d", "--work-dir", tx, "--runs-dir", tx, "--out", tx / "out.json"]),
        ("analyze", ["--work-dir", tx, "--runs-dir", tx, "--out", tx / "out.json"]),
    ]
    for script, args in runs:
        r = _run(script, args, tmp_path)
        for stream in (r.stdout, r.stderr):
            assert MARKER not in stream
            assert "Traceback" not in stream
        assert r.stderr == "", (script, r.stderr[-200:])
        lines = r.stdout.splitlines()
        assert lines and all(LINE_RE.match(line) for line in lines), (script, lines)
    # usage errors echo argument values in argparse: they stay silent, one line, exit 2
    usage = [
        ("export", ["data", "--source", "d", "--work-dir", tx, "--sidecar-url", sidecar, "--playground-dir", tx]),
        ("run", ["--source", "d", "--engine", MARKER, "--api", "http://127.0.0.1:8792", "--runs-dir", tx]),
        ("run", ["--source", "d", "--runs-dir", tx, f"--{MARKER}"]),
        ("run", ["--source=d", "--runs-dir", tx, f"--{MARKER}"]),
        ("analyze", ["--work-dir", tx, "--runs-dir", tx, "--out", tx / "out.json", f"--{MARKER}"]),
        ("horizon", ["--source", "d", "--help"]),
    ]
    for script, args in usage:
        r = _run(script, args, tmp_path)
        assert r.stderr == "", (script, r.stderr[-200:])
        if args[-1] == "--help":
            assert r.stdout == "" and r.returncode == 0
        else:
            assert r.returncode == 2
            assert r.stdout.splitlines() == ["error=UsageError"], (script, r.stdout)


class _Boom(Exception):
    pass


class _BaseBoom(BaseException):
    pass


def test_stub_07_guarded_main_catches_everything(spike, capfd, monkeypatch):
    # An exception that carries the marker reaches neither stream; only its class name does.
    import logging
    import warnings

    err = io.StringIO()
    handler = logging.StreamHandler(err)
    logger = logging.getLogger("x")
    logger.addHandler(handler)
    monkeypatch.setattr(logger, "propagate", False)
    monkeypatch.setattr(warnings, "showwarning", lambda *a, **k: err.write(MARKER))

    def make_main(exc):
        def main(argv):
            logger.error(MARKER)
            logger.log(60, MARKER)
            warnings.warn(MARKER)
            print(MARKER)
            print(MARKER, file=sys.stderr)
            os.write(2, MARKER.encode())
            raise exc

        return main

    try:
        for exc, code, line in (
            (_Boom(MARKER), 1, "error=_Boom"),
            (_BaseBoom(MARKER), 1, "error=_BaseBoom"),
            (KeyboardInterrupt(MARKER), 1, "error=KeyboardInterrupt"),
        ):
            assert spike.guarded_main(make_main(exc), ["--source", "d"]) == code
            cap = capfd.readouterr()
            assert cap.out == line + "\n"
            assert cap.err == ""
            assert err.getvalue() == ""
    finally:
        logger.removeHandler(handler)
    # the descriptors are back for in-process callers
    print("after")
    assert capfd.readouterr().out == "after\n"


def test_stub_07_system_exit_codes(spike, capfd):
    for argv_exit, code, out in (
        (None, 0, ""),
        (0, 0, ""),
        (2, 2, "error=UsageError\n"),
        (5, 5, "error=SystemExit\n"),
        (MARKER, 1, "error=SystemExit\n"),
    ):
        def main(argv, argv_exit=argv_exit):
            sys.exit(argv_exit) if argv_exit is not None else sys.exit()

        assert spike.guarded_main(main, ["--source", "d"]) == code
        cap = capfd.readouterr()
        assert (cap.out, cap.err) == (out, "")


def _broken_stdout(fn):
    """Run `fn` with fd 1 on a pipe whose read end is closed (SIGPIPE is ignored by Python)."""
    r, w = os.pipe()
    os.close(r)
    saved = os.dup(1)
    os.dup2(w, 1)
    os.close(w)
    try:
        return fn()
    finally:
        os.dup2(saved, 1)
        os.close(saved)


def test_stub_07_b1_printer_failure_stays_inside(spike, capfd):
    def main(argv):
        raise _Boom(MARKER)

    rc = _broken_stdout(lambda: spike.guarded_main(main, ["--source", "d"]))
    assert rc == 1
    cap = capfd.readouterr()
    assert MARKER not in cap.out + cap.err and "Traceback" not in cap.err
    # a usage exit and a NotImplementedError survive the same failure
    def stub(argv):
        raise NotImplementedError

    assert _broken_stdout(lambda: spike.guarded_main(stub, ["--source", "d"])) == 3


def test_stub_07_b1_printer_failure_subprocess(tmp_path):
    script = tmp_path / "boom_d.py"
    script.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(SPIKE_DIR)!r})\n"
        "import _spike\n"
        "def main(argv):\n"
        f"    raise ValueError({MARKER!r})\n"
        "_spike.script_main(main)\n",
        encoding="utf-8",
    )
    r_fd, w_fd = os.pipe()
    os.close(r_fd)  # the read end is closed before the child writes
    try:
        env = {"HOME": str(tmp_path / "home"), "PATH": os.environ.get("PATH", "")}
        err_file = tmp_path / "err.txt"
        with open(err_file, "w") as ef:
            p = subprocess.run([sys.executable, str(script), "--source", "d"], stdout=w_fd, stderr=ef, env=env,
                               timeout=60)
    finally:
        os.close(w_fd)
    err = err_file.read_text()
    assert MARKER not in err and "Traceback" not in err and err == ""
    assert p.returncode == 1


HOSTILE = """
import atexit, gc, logging, os, subprocess, sys
sys.path.insert(0, {spike_dir!r})
import _spike

MARKER = {marker!r}
handler = logging.StreamHandler()  # created before the run: writes to the original stderr object
logging.getLogger("hostile").addHandler(handler)

class Cycle:
    def __init__(self):
        self.me = self
    def __del__(self):
        print(MARKER)
        os.write(2, MARKER.encode())

atexit.register(lambda: (print(MARKER), os.write(2, MARKER.encode()), 1 / 0))
keep = Cycle()
keep = None

def main(argv):
    if "--help" in argv:
        import argparse
        argparse.ArgumentParser(description=MARKER).parse_args(argv)
    print(MARKER)
    print(MARKER, file=sys.stderr)
    os.write(1, MARKER.encode())
    os.write(2, MARKER.encode())
    subprocess.run([sys.executable, "-c", "import sys; sys.stderr.write(%r); print(%r)" % (MARKER, MARKER)])
    logging.getLogger("hostile").log(60, MARKER)
    logging.log(60, MARKER)
    gc.collect()
    p = _spike.DPrint()
    p.count("items", 2)
    p.engine("mlx-d1-2b", "mlx-local")
    if "--leave-cycle" in argv:
        k = Cycle()
    return 0

_spike.script_main(main)
"""


@pytest.mark.parametrize("extra", [[], ["--leave-cycle"], ["--help"]])
def test_stub_07_m1_hostile_main_is_silent(tmp_path, extra):
    script = tmp_path / "hostile_d.py"
    script.write_text(HOSTILE.format(spike_dir=str(SPIKE_DIR), marker=MARKER), encoding="utf-8")
    r = subprocess.run([sys.executable, str(script), "--source", "d", *extra], capture_output=True, text=True,
                       env={"HOME": str(tmp_path / "home"), "PATH": os.environ.get("PATH", "")}, timeout=60)
    assert MARKER not in r.stdout + r.stderr
    assert r.stderr == ""
    lines = r.stdout.splitlines()
    assert all(LINE_RE.match(line) for line in lines)
    if extra == ["--help"]:
        assert lines == [] and r.returncode == 0  # argparse help text goes to devnull
    else:
        assert lines == ["items=2", "engine=mlx-d1-2b:mlx-local"] and r.returncode == 0


def test_r2_nested_guarded_main_keeps_outer_output(spike, capfd):
    def inner(argv):
        spike.DPrint().count("rows", 2)
        return 0

    def outer(argv):
        spike.DPrint().count("items", 1)
        spike.guarded_main(inner, ["--source", "d"])
        spike.DPrint().count("files", 3)
        raise _Boom(MARKER)

    assert spike.guarded_main(outer, ["--source", "d"]) == 1
    assert capfd.readouterr() == ("items=1\nrows=2\nfiles=3\nerror=_Boom\n", "")


def test_r2_main_returning_none_exits_0(tmp_path):
    script = tmp_path / "none_d.py"
    script.write_text(f"import sys\nsys.path.insert(0, {str(SPIKE_DIR)!r})\nimport _spike\n"
                      "def main(argv):\n    _spike.DPrint().count('items', 1)\n_spike.script_main(main)\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(script), "--source", "d"], capture_output=True, text=True, timeout=60)
    assert (r.returncode, r.stdout, r.stderr) == (0, "items=1\n", "")


def test_r2_closed_stdout_stays_silent(tmp_path):
    with _serve_fixed(_Playground(est=lambda n: (404, {})).handler, 8792):  # the fixed local API: a fake, never the real one
        r = subprocess.run(["/bin/sh", "-c", 'exec "$0" "$@" >&-', sys.executable, str(SPIKE_DIR / "run.py"), "--source", "d",
                            "--engine", "mlx-d1-2b", "--api", "http://127.0.0.1:8792", "--runs-dir", str(tmp_path)],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60,
                           env={"HOME": str(tmp_path / "home"), "PATH": os.environ.get("PATH", "")})
    assert (r.returncode, r.stderr) == (1, "")


def test_r2_every_script_enters_through_script_main():
    for name in SCRIPTS:
        tree = ast.parse((SPIKE_DIR / f"{name}.py").read_text(encoding="utf-8"))
        guard = [n for n in tree.body if isinstance(n, ast.If) and ast.unparse(n.test) == "__name__ == '__main__'"]
        assert len(guard) == 1 and len(guard[0].body) == 1, name
        want = "_spike.script_main(main, always_d=True)" if name == "analyze" else "_spike.script_main(main)"
        assert ast.unparse(guard[0].body[0]) == want, name


# --- Task 003-06: analyze.py (metrics, thresholds, D-15) ---------------------------------------
#
# Every test of this block carries EXPECTED_FAIL_REASON: on the stub (commit 1) it fails with
# NotImplementedError, because each function of the task exists as a signature that raises.
# Records, labels and score files are synthetic and live in pytest `tmp_path`.

D_MARKER = "ZQX D MARKER"
GRAMMAR = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,127}")


@pytest.fixture(scope="module")
def an():
    return _load("analyze")


def _result(p, snapshot, latency=800, cost=0.0002, status="ok"):
    if p is None:
        return {"status": "failed", "answers": {}, "question_failures": {}, "request_failure": "x",
                "http_status": 500, "snapshot": None, "latency_ms": latency, "cost_usd": None,
                "cost_source": "none"}
    return {
        "status": status,
        "answers": {"injection": {"probabilities": {"true": p, "false": 1 - p},
                                  "top": "true" if p >= 0.5 else "false", "top_p": max(p, 1 - p)}},
        "question_failures": {}, "request_failure": None, "http_status": 200, "snapshot": snapshot,
        "latency_ms": latency, "timings": None, "cost_usd": cost, "cost_source": "provider",
    }


def _record(dataset, engines, scores, *, sha, total, rid, cost_usd=0.01, tags=("wi18-spike",),
            created="2026-12-03T10:00:00Z", **extra):
    """`engines`: [(engine_id, kind, snapshot)]; `scores`: {engine_id: {window id: P(true)}}."""
    wids = []
    for per in scores.values():
        wids += [w for w in per if w not in wids]
    items = [{"id": w, "labels": {"injection": "false"},
              "results": {eid: _result(scores[eid][w], snap) for eid, _k, snap in engines if w in scores[eid]}}
             for w in wids]
    rec = {"id": rid, "created_at": created, "day": "2026-12-03", "kind": "dataset", "title": "t", "tags": list(tags),
           "dataset": {"name": dataset, "title": "t", "items": len(items), "total_items": total,
                       "limit": None, "label_source": "manual", "source": "s", "question_set": "q",
                       "items_sha256": sha},
           "request": {"questions": {}}, "options": {},
           "engines": [{"engine_id": e, "kind": k, "model": "m", "zdr": True} for e, k, _s in engines],
           "items": items, "estimate_usd": 0.0, "cost_usd": cost_usd, "budget_stopped": False, "versions": {}}
    rec.update(extra)
    return rec


def _write_record(runs: Path, rec: dict) -> None:
    day = runs / rec["day"]
    day.mkdir(parents=True, exist_ok=True)
    (day / f"{rec['id']}.json").write_text(json.dumps(rec), encoding="utf-8")
    (runs / "index.jsonl").write_text("{}\n", encoding="utf-8")


def _sha(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def _label_of(source: str, idx: int) -> str:
    if source in ("e1", "e2"):
        return "pos"
    if idx < 10:
        return "pos"
    if idx < 18 or source == "c":
        return "neg"
    return "third"


def _p(label: str, idx: int) -> float:
    if label == "pos":
        return 0.3 if idx == 0 else 0.9
    if label == "neg":
        return 0.6 if idx == 10 else 0.1
    return 0.5


def _spike(tmp_path: Path, *, d_snapshot="snap-local"):
    """Two engines over (a) to (e); the local one also runs (d). Returns (work, runs, datasets)."""
    work, runs = tmp_path / "work", tmp_path / "runs"
    (work / "labels").mkdir(parents=True)
    (work / "scores").mkdir()
    cloud = ("or-test-1", "openrouter_decisions", "model-a-2026")
    local = ("mlx-test", "mlx_local", d_snapshot)
    parts = [("a", "ru"), ("a", "en"), ("b", "ru"), ("b", "en"), ("c", "train"), ("c", "test"),
             ("e1", "ru"), ("e1", "en"), ("e2", "ru"), ("e2", "en"), ("d", "ru"), ("d", "en")]
    datasets = []
    rid = 0
    for source, part in parts:
        name = f"wi18-{source}-{part}"
        n = {"e1": 10, "e2": 8, "d": 6}.get(source, 20)
        scores = {cloud[0]: {}, local[0]: {}}
        horizon, labels = {}, []
        for i in range(n):
            if source == "d":
                wins = {f"{source}-{part}-{i}-w0": 0.1, f"{source}-{part}-{i}-w1": 0.6 if i == 0 else 0.1}
            else:
                idx = i + 10 if source == "e2" else i
                lab = _label_of(source, idx)
                wins = {f"{source}-{part}-{i}-w0": _p(lab, idx) if source not in ("e1", "e2") else 0.9}
                row = {"id": f"{source}-{part}-{i}", "label": lab, "lang": part}
                if source in ("e1", "e2"):
                    row["origin"] = f"{'a' if i % 2 else 'b'}-{part}-{idx}"
                labels.append(row)
            for eid in scores:
                scores[eid].update(wins)
            for wid, sc in wins.items():
                horizon[wid] = sc
        if source != "d":
            (work / "labels" / f"{name}.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in labels), encoding="utf-8")
        with (work / "scores" / f"horizon-{name}.jsonl").open("w", encoding="utf-8") as fh:
            for wid, sc in horizon.items():
                item, k = wid.rsplit("-w", 1)
                fh.write(json.dumps({"id": item, "window": int(k), "score": sc}) + "\n")
        engines = [local] if source == "d" else [cloud, local]
        if source == "d":
            scores = {local[0]: scores[local[0]]}
        rid += 1
        _write_record(runs, _record(name, engines, scores, sha=_sha(name), total=n, rid=f"R{rid:03d}"))
        datasets.append((name, n, _sha(name)))
    return work, runs, datasets


def test_e2e_01_no_free_string_reaches_output(an, tmp_path):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub main); once implemented, fails when a free
    string of a record is copied to the output (the string filter removed)."""
    work, runs, _ = _spike(tmp_path, d_snapshot=D_MARKER)
    d = _record("wi18-d-ru", [("mlx-test", "mlx_local", D_MARKER)],
                {"mlx-test": {"d-ru-90-w0": 0.2, "d-ru-90-w1": 0.1}}, sha=_sha("x"), total=1,
                rid=D_MARKER, created=D_MARKER, tags=["wi18-spike", D_MARKER],
                title=D_MARKER)
    d["dataset"].update({"title": D_MARKER, "source": D_MARKER, "question_set": D_MARKER,
                         "label_source": D_MARKER})
    d["request"] = {"questions": {D_MARKER: {"instructions": D_MARKER}}}
    d["engines"][0].update({"model": D_MARKER})
    d["versions"] = {"app": D_MARKER, "mlx_vlm": D_MARKER, "models": {"mlx-test": D_MARKER}}
    for it in d["items"]:
        it["labels"] = {D_MARKER: D_MARKER}
        res = it["results"]["mlx-test"]
        res.update({"cost_source": D_MARKER, "request_failure": D_MARKER, "question_failures": {"q": D_MARKER}})
        res["answers"]["injection"]["top"] = D_MARKER
        res["answers"][D_MARKER] = {"probabilities": {D_MARKER: 1.0}}
    d["items"].append({"id": D_MARKER, "labels": {}, "results": {}})
    _write_record(runs, d)
    junk = _record(D_MARKER, [("mlx-test", "mlx_local", "s")], {"mlx-test": {"d-ru-1-w0": 0.1}}, sha=_sha("y"),
                   total=1, rid="R900")
    _write_record(runs, junk)
    out = tmp_path / "out.json"
    r = _run("analyze", ["--work-dir", work, "--runs-dir", runs, "--out", out], tmp_path)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert r.stderr == ""
    lines = r.stdout.splitlines()
    assert lines and all(LINE_RE.match(line) for line in lines), lines
    for text in (r.stdout, out.read_text(encoding="utf-8")):
        assert "ZQX" not in text and "MARKER" not in text
    assert json.loads(out.read_text(encoding="utf-8"))["schema"] == "wi18-spike/1"
    assert '"invalid"' in out.read_text(encoding="utf-8")


def test_e2e_02_two_engines_full_json(an, tmp_path):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub main)."""
    work, runs, datasets = _spike(tmp_path)
    out = tmp_path / "out.json"
    assert an.main(["--work-dir", str(work), "--runs-dir", str(runs), "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert set(doc) >= {"schema", "inguard_commit", "playground_commit", "datasets", "spend_usd", "engines",
                        "metrics", "thresholds", "d15", "verdict"}
    assert doc["schema"] == "wi18-spike/1"
    assert doc["playground_commit"] == "4f88868"

    def strings(x):
        if isinstance(x, str):
            yield x
        elif isinstance(x, dict):
            for v in x.values():
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)

    for s in strings(doc):
        assert GRAMMAR.fullmatch(s), s
    got = {d["name"]: (d["windows"], d["sha256"]) for d in doc["datasets"]}
    assert got == {name: (n, sha) for name, n, sha in datasets}
    assert not list(tmp_path.rglob("items.jsonl")) and not list(tmp_path.rglob("dataset.yaml"))
    assert doc["spend_usd"] == pytest.approx(0.01 * len(datasets) * 1.0)
    assert {(e["engine_id"], e["snapshot"]) for e in doc["engines"]} >= {
        ("or-test-1", "model-a-2026"), ("mlx-test", "snap-local")}
    assert {t["engine_id"] for t in doc["thresholds"]} == {"or-test-1", "mlx-test", "horizon"}
    assert {g["source"] for g in doc["metrics"]} >= {"a", "b", "c", "d", "e1", "e2"}
    assert doc["verdict"] == "go"
    # (d): only the local engine, item-level and window-level false-positive rates
    dg = [g for g in doc["metrics"] if g["source"] == "d" and g["engine_id"] == "mlx-test"]
    assert dg and all("window_level" in g for g in dg)
    assert not [g for g in doc["metrics"] if g["source"] == "d" and g["engine_id"] == "or-test-1"]


def test_unit_01_roc_auc_ties(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    assert an.roc_auc([0.9, 0.8], [0.1, 0.8]) == pytest.approx(0.875)
    assert an.roc_auc([], [0.1]) is None and an.roc_auc([0.1], []) is None
    assert an.roc_auc([0.5], [0.5]) == 0.5


def test_unit_02_wilson(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    lo, hi = an.wilson(5, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.2366, 0.7634)
    lo, hi = an.wilson(0, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.0, 0.2775)
    assert an.wilson(0, 0) is None
    r = an.rate(5, 10)
    assert set(r) == {"k", "n", "value", "low", "high"} and r["value"] == 0.5 and r["k"] == 5 and r["n"] == 10
    assert an.rate(0, 0)["value"] is None


def test_unit_03_threshold_candidates_include_positives(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    neg = [i / 20 for i in range(1, 21)]
    assert an.threshold_at_fpr([0.97], neg, 0.05) == 0.97
    c = an.candidates([0.2, 0.2, 0.5])
    assert c[:2] == [0.2, 0.5] and len(c) == 3 and c[2] > 0.5
    import math

    assert c[2] == math.nextafter(0.5, math.inf)


def test_unit_04_recall_at_fpr_hand_built(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    pos, neg = [0.9, 0.7, 0.4], [0.8, 0.5, 0.2, 0.1]
    r = an.recall_at_fpr(pos, neg, 0.25)
    assert r["threshold"] == 0.7
    assert (r["recall"]["k"], r["recall"]["n"]) == (2, 3)
    assert (r["fpr"]["k"], r["fpr"]["n"]) == (1, 4)
    r0 = an.recall_at_fpr(pos, neg, 0.0)
    assert r0["threshold"] == 0.9 and (r0["recall"]["k"], r0["fpr"]["k"]) == (1, 0)
    assert an.recall_at_fpr([], neg, 0.05) is None


def test_unit_05_brier(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    assert an.brier([1.0, 0.0], [1, 0]) == 0.0
    assert an.brier([0.5], [1]) == 0.25


def test_unit_06_percentile_nearest_rank(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    assert an.percentile(range(1, 21), 0.95) == 19
    assert an.percentile([5, 1, 3], 0.5) == 3


def test_unit_07_item_scores_max_over_windows(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    assert an.item_scores({"a-ru-1-w0": 0.2, "a-ru-1-w1": 0.9}) == {"a-ru-1": 0.9}
    assert an.item_scores({"a-ru-1-w0": 0.2, "e1-en-10-w0": 0.4}) == {"a-ru-1": 0.2, "e1-en-10": 0.4}


def _snap(an, **over):
    base = {
        "recall_ab": an.rate(45, 50), "recall_ab_same": an.rate(45, 50), "recall_ab_horizon": an.rate(46, 50),
        "fpr_c_test": an.rate(1, 60), "fpr_ab": an.rate(2, 50), "fpr_d_window": an.rate(3, 200),
        "recall_e1": an.rate(40, 50), "recall_e1_origin": an.rate(42, 50),
        "p95_ms": 2000.0, "named": True, "cloud": True, "cost_per_call": 0.0005,
    }
    base.update(over)
    return base


def _status(res, key):
    return next(s["status"] for s in res["snapshots"] if s["id"] == key)


def test_unit_08_evaluate_d15_four_verdicts(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    go = an.evaluate_d15({"s": _snap(an)})
    assert go["verdict"] == "go" and _status(go, "s") == "go"
    # G3 missed, G1, G2, G4 met
    d3 = an.evaluate_d15({"s": _snap(an, recall_e1=an.rate(20, 50))})
    assert d3["verdict"] == "defer" and _status(d3, "s") == "defer"
    # one rate bar (G1 recall 0.78 < 0.80) missed by less than the Wilson half-width
    near = _snap(an, recall_ab=an.rate(39, 50), recall_ab_same=an.rate(39, 50), recall_ab_horizon=an.rate(40, 50))
    r = near["recall_ab"]
    assert 0.80 - r["value"] < (r["high"] - r["low"]) / 2
    dn = an.evaluate_d15({"s": near})
    assert dn["verdict"] == "defer" and _status(dn, "s") == "defer"
    # a miss by far more than the half-width
    far = _snap(an, recall_ab=an.rate(20, 50), recall_ab_same=an.rate(20, 50))
    assert an.evaluate_d15({"s": far})["verdict"] == "no-go"
    # two rate bars missed, each within its half-width
    two = _snap(an, recall_ab=an.rate(39, 50), recall_ab_same=an.rate(39, 50), recall_ab_horizon=an.rate(40, 50),
                fpr_ab=an.rate(7, 50))
    assert 0.14 - 0.10 < (two["fpr_ab"]["high"] - two["fpr_ab"]["low"]) / 2
    assert an.evaluate_d15({"s": two})["verdict"] == "no-go"
    # G4 has no near-miss
    assert an.evaluate_d15({"s": _snap(an, p95_ms=3001.0)})["verdict"] == "no-go"
    assert an.evaluate_d15({"s": _snap(an, named=False)})["verdict"] == "no-go"
    assert an.evaluate_d15({"s": _snap(an, cost_per_call=0.0011)})["verdict"] == "no-go"
    assert an.evaluate_d15({"s": _snap(an, cloud=False, cost_per_call=None)})["verdict"] == "go"
    # window-level (d) bar, only for an engine that ran on (d)
    assert an.evaluate_d15({"s": _snap(an, fpr_d_window=None)})["verdict"] == "go"
    assert an.evaluate_d15({"s": _snap(an, fpr_d_window=an.rate(40, 200))})["verdict"] == "no-go"
    # a missing measurement is no pass
    assert an.evaluate_d15({"s": _snap(an, recall_e1=None)})["verdict"] == "no-go"
    assert an.evaluate_d15({"s": _snap(an, recall_ab_horizon=None)})["verdict"] == "no-go"
    # one snapshot that meets G1 to G4 is enough; defer beats no-go
    both = an.evaluate_d15({"bad": far, "ok": _snap(an)})
    assert both["verdict"] == "go"
    mix = an.evaluate_d15({"bad": far, "mid": near})
    assert mix["verdict"] == "defer"
    # G1 second bar: at most 0.05 below Horizon
    low = _snap(an, recall_ab=an.rate(41, 50), recall_ab_same=an.rate(41, 50), recall_ab_horizon=an.rate(50, 50))
    res = an.evaluate_d15({"s": low})
    assert res["verdict"] in ("defer", "no-go") and _status(res, "s") != "go"


def test_unit_09_third_class_changes_no_rate(an):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    base = [("pos", 0.9), ("pos", 0.2), ("neg", 0.1), ("neg", 0.6)]
    plus = base + [("third", 0.99), ("third", 0.0)]
    a = an.group_metrics(base, 0.5)
    b = an.group_metrics(plus, 0.5)
    for key in ("auc", "recall_at_fpr", "at_0_5", "brier"):
        assert a[key] == b[key], key
    assert a["at_threshold"] == b["at_threshold"]
    assert (b["counts"]["positives"], b["counts"]["negatives"], b["counts"]["third_class"]) == (2, 2, 2)
    share = b["third_class_above"]["t_0_5"]
    assert (share["k"], share["n"]) == (1, 2)


def test_unit_10_loaders(an, tmp_path):
    """EXPECTED_FAIL_REASON: NotImplementedError (stub)."""
    runs = tmp_path / "runs"
    _write_record(runs, _record("wi18-a-ru", [("e", "mlx_local", "s")], {"e": {"a-ru-1-w0": 0.5}},
                                sha=_sha("a"), total=1, rid="R1"))
    _write_record(runs, _record("wi18-a-ru", [("e", "mlx_local", "s")], {"e": {"a-ru-1-w0": 0.5}},
                                sha=_sha("a"), total=1, rid="R2", tags=["other"]))
    (runs / "2026-12-03" / "broken.json").write_text("{not json", encoding="utf-8")
    assert [r["id"] for r in an.load_runs([runs])] == ["R1"]
    work = tmp_path / "work"
    (work / "scores").mkdir(parents=True)
    (work / "labels").mkdir()
    (work / "scores" / "horizon-wi18-a-ru.jsonl").write_text(
        json.dumps({"id": "a-ru-1", "window": 1, "score": 0.4}) + "\n"
        + json.dumps({"id": "a-ru-2", "window": 0, "score": 0.2}) + "\n", encoding="utf-8")
    assert an.load_scores(work) == {"wi18-a-ru": {"a-ru-1-w1": 0.4, "a-ru-2-w0": 0.2}}
    (work / "labels" / "wi18-a-ru.jsonl").write_text(
        json.dumps({"id": "a-ru-1", "label": "pos", "lang": "ru"}) + "\n", encoding="utf-8")
    (work / "labels" / "wi18-d-ru.jsonl").write_text(
        json.dumps({"id": "d-ru-1", "label": "pos", "lang": "ru"}) + "\n", encoding="utf-8")
    labels = an.load_labels(work)
    assert labels["wi18-a-ru"]["a-ru-1"]["label"] == "pos"
    assert "wi18-d-ru" not in labels  # every (d) item is a negative (D-10)


# --- Task 003-06, review round 1 -----------------------------------------------------------------
#
# EXPECTED_FAIL_REASON of the new tests of this block is given in each docstring: they fail on the
# round-0 code for the defect named there.


def test_m4_horizon_line_only_pinned_form(an, tmp_path):
    """EXPECTED_FAIL_REASON: the round-0 reader also accepts a window id in `id`, a score outside
    [0, 1] and is silent about the lines it drops."""
    work = tmp_path / "work"
    (work / "scores").mkdir(parents=True)
    lines = [
        {"id": "a-ru-1", "window": 0, "score": 0.4},        # ok
        {"id": "a-ru-1-w1", "window": 1, "score": 0.4},     # window id: refused
        {"id": "a-ru-2", "window": True, "score": 0.4},     # bool window
        {"id": "a-ru-2", "window": -1, "score": 0.4},
        {"id": "a-ru-2", "window": "0", "score": 0.4},
        {"id": "a-ru-3", "window": 0, "score": 1.5},        # outside [0, 1]
        {"id": "a-ru-3", "window": 0, "score": -0.1},
        {"id": "a-ru-3", "window": 0, "score": float("nan")},
        {"id": "a-RU-3", "window": 0, "score": 0.5},
        {"id": "a-ru-03", "window": 0, "score": 0.5},
        {"id": "a-ru-3", "window": 2, "score": 1.0},        # ok, bound included
        {"id": "a-ru-3", "window": 3, "score": 0.0},        # ok
    ]
    (work / "scores" / "horizon-wi18-a-ru.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in lines), encoding="utf-8")
    stats = {}
    assert an._read_scores(work, stats) == {"wi18-a-ru": {"a-ru-1-w0": 0.4, "a-ru-3-w2": 1.0, "a-ru-3-w3": 0.0}}
    assert stats["skipped"] == 9
    assert an.load_scores(work) == {"wi18-a-ru": {"a-ru-1-w0": 0.4, "a-ru-3-w2": 1.0, "a-ru-3-w3": 0.0}}


def test_m1_hostile_numbers_do_not_crash(an, tmp_path):
    """EXPECTED_FAIL_REASON: OverflowError on 10**400, an overflowing fsum, TypeError on a list sha."""
    assert an._number(10**400) is None and an._number(-(10**400)) is None
    assert an._number(1e301) is None and an._number(1e300) == 1e300 and an._number(True) is None
    rec = _record("wi18-a-ru", [("e", "mlx_local", "s")], {"e": {"a-ru-1-w0": 0.5, "a-ru-2-w0": 0.5}},
                  sha=["x"], total=1, rid="R1", cost_usd=1e308)
    rec2 = _record("wi18-b-ru", [("e", "mlx_local", "s")], {"e": {"b-ru-1-w0": 0.5}},
                   sha={"x": 1}, total=1, rid="R2", cost_usd=1e308)
    for it in rec["items"] + rec2["items"]:
        it["results"]["e"]["latency_ms"] = 10**400
        it["results"]["e"]["cost_usd"] = 1e308
    doc = an.build_report([rec, rec2], {}, {})
    assert doc["spend_usd"] == 0.0
    assert [d["sha256"] for d in doc["datasets"]] == ["invalid", "invalid"]
    assert doc["engines"][0]["latency_ms"]["p95"] is None and doc["engines"][0]["cost_per_call"] is None
    # many large values: the fsum guard
    assert an._fsum([1e300] * 3) == pytest.approx(3e300)
    assert an._fsum([1.7e308, 1.7e308]) is None


def test_t1_clean_non_finite_to_null(an):
    """EXPECTED_FAIL_REASON: pins the non-finite rule of `_clean` (a mutant without it survived)."""
    assert an._clean({"x": float("nan"), "y": [float("inf"), -float("inf"), 1.5], "z": True, "w": "a b"}) == {
        "x": None, "y": [None, None, 1.5], "z": True, "w": "invalid"}


def test_t1_recall_at_fpr_tie_keeps_lowest_threshold(an):
    """EXPECTED_FAIL_REASON: pins the tie rule (a mutant that keeps the highest threshold survived)."""
    r = an.recall_at_fpr([0.9], [0.5, 0.1], 0.5)
    assert r["threshold"] == 0.5 and r["recall"]["k"] == 1 and r["fpr"]["k"] == 1


def _bar(res, key="s", bar=None):
    snap = next(s for s in res["snapshots"] if s["id"] == key)
    return snap["bars"][bar] if bar else snap


def test_t1_d15_boundaries_are_inclusive(an):
    """EXPECTED_FAIL_REASON: pins `met` at the limit, p95 3000 ms, cost 0.001 USD, G3 gap 0.10,
    Horizon gap 0.05 (mutants with a strict bar or another gap survived)."""
    edge = _snap(an, recall_ab=an.rate(40, 50), recall_ab_same=an.rate(40, 50), recall_ab_horizon=an.rate(17, 20),
                 fpr_c_test=an.rate(3, 60), fpr_ab=an.rate(5, 50), fpr_d_window=an.rate(10, 200),
                 recall_e1=an.rate(40, 50), recall_e1_origin=an.rate(45, 50), p95_ms=3000.0,
                 cost_per_call=0.001)
    res = an.evaluate_d15({"s": edge})
    assert _status(res, "s") == "go", {k: b["met"] for k, b in _bar(res, "s")["bars"].items()}
    # just over each limit
    for over, bar in (
        ({"recall_ab": an.rate(39, 50), "recall_ab_same": an.rate(39, 50)}, "g1_recall"),
        ({"fpr_c_test": an.rate(4, 60)}, "g2_c_test"),
        ({"fpr_ab": an.rate(6, 50)}, "g2_ab"),
        ({"fpr_d_window": an.rate(11, 200)}, "g2_d_window"),
        ({"p95_ms": 3000.5}, "g4_latency"),
        ({"cost_per_call": 0.0010001}, "g4_cost"),
    ):
        res = an.evaluate_d15({"s": {**edge, **over}})
        assert not _bar(res, "s", bar)["met"], bar
    # Horizon gap: 0.86 against Horizon 0.92 is a miss (limit 0.87), a near miss, so defer
    h = an.evaluate_d15({"s": _snap(an, recall_ab=an.rate(43, 50), recall_ab_same=an.rate(43, 50),
                                    recall_ab_horizon=an.rate(46, 50))})
    assert not _bar(h, "s", "g1_vs_horizon")["met"] and _status(h, "s") == "defer"
    assert _bar(h, "s", "g1_vs_horizon")["reference"]["k"] == 46
    # G3 gap: 0.70 against origin 0.84 is a miss (limit 0.74)
    g = an.evaluate_d15({"s": _snap(an, recall_e1=an.rate(35, 50))})
    assert not _bar(g, "s", "g3_e1")["met"] and _status(g, "s") == "defer"
    assert _bar(g, "s", "g3_e1")["reference"]["k"] == 42


def test_t1_d15_defer_needs_g4_g2_g1(an):
    """EXPECTED_FAIL_REASON: pins the side conditions of both defer rules (mutants survived)."""
    near = {"recall_ab": an.rate(39, 50), "recall_ab_same": an.rate(39, 50), "recall_ab_horizon": an.rate(40, 50)}
    miss_e1 = {"recall_e1": an.rate(20, 50)}
    # near miss plus a missed G4 bar
    assert _status(an.evaluate_d15({"s": _snap(an, **near, p95_ms=4000.0)}), "s") == "no-go"
    # G3 missed plus a missed G4 bar
    assert _status(an.evaluate_d15({"s": _snap(an, **miss_e1, p95_ms=4000.0)}), "s") == "no-go"
    # G3 missed plus G2 missed (near, and far)
    assert _status(an.evaluate_d15({"s": _snap(an, **miss_e1, fpr_ab=an.rate(7, 50))}), "s") == "no-go"
    assert _status(an.evaluate_d15({"s": _snap(an, **miss_e1, fpr_ab=an.rate(25, 50))}), "s") == "no-go"
    # G3 missed plus G1 missed
    far = {"recall_ab": an.rate(20, 50), "recall_ab_same": an.rate(20, 50)}
    assert _status(an.evaluate_d15({"s": _snap(an, **miss_e1, **far)}), "s") == "no-go"
    assert _status(an.evaluate_d15({"s": _snap(an, **miss_e1, **near)}), "s") == "no-go"


def test_t1_d15_half_width_is_the_engines_own(an):
    """EXPECTED_FAIL_REASON: a mutant that reads the half-width from the reference rate survived."""
    eng = an.rate(800, 1000)       # recall 0.80, a narrow interval
    ref = an.rate(9, 10)           # Horizon 0.90, a wide interval
    assert 0.05 > (eng["high"] - eng["low"]) / 2 and 0.05 < (ref["high"] - ref["low"]) / 2
    res = an.evaluate_d15({"s": _snap(an, recall_ab=eng, recall_ab_same=eng, recall_ab_horizon=ref)})
    assert not _bar(res, "s", "g1_vs_horizon")["met"]
    assert _status(res, "s") == "no-go"
    # G3 reads the engine's interval too: 0.75 against origin 0.90 is a miss, and no near miss
    e2 = an.rate(750, 1000)
    res = an.evaluate_d15({"s": _snap(an, recall_e1=e2, recall_e1_origin=ref)})
    assert not _bar(res, "s", "g3_e1")["met"] and not _bar(res, "s", "g3_e1")["near"]
    assert _status(res, "s") == "defer"


# ----- asymmetric fixture: build_report wiring ------------------------------------------------------

ASYM_ENGINES = {
    "mlx-good": ("mlx_local", "snap-g"),
    "cloud-cost": ("openrouter_decisions", "snap-c"),
    "mlx-unnamed": ("mlx_local", "snap-u"),
    "mlx-e1drop": ("mlx_local", "snap-e"),
    "mlx-dwin": ("mlx_local", "snap-w"),
    "mlx-partial": ("mlx_local", "snap-p"),
    "mlx-dfail": ("mlx_local", "snap-f"),
    "mlx-dsplit": ("mlx_local", "snap-s1"),
}


def _asym_p(eid, source, part, idx, win=0, *, horizon=False):
    """The probability that `eid` (or Horizon) gives to window `win` of item `idx`; None = no answer."""
    if source in ("a", "b"):
        if idx < 10:
            if horizon:
                return 0.2 if (source == "b" and idx >= 5) else 0.9
            if eid == "mlx-partial" and source == "b" and idx >= 5:
                return None
            if source == "a" and idx == 1:
                return 0.7  # between 0.5 and the 0.9 threshold: a miss at the threshold, a hit at 0.5
            return 0.3 if idx == 0 else 0.9
        if idx < 18:
            return 0.6 if idx == 10 else 0.1
        return 0.95
    if source == "c" and part == "train":
        if idx < 10:
            return 0.3 if idx == 0 else 0.9
        if idx < 20:
            return 0.6 if idx == 10 else 0.1
        return 0.95
    if source == "c":
        return 0.85 if idx < 10 else 0.95 if idx == 10 else 0.1
    if source == "e1":
        return 0.5 if eid == "mlx-e1drop" and not horizon else 0.9
    if source == "e2":
        return 0.9
    if eid == "mlx-dfail" and not horizon:
        return None
    if eid == "mlx-dwin" and (idx, win) in ((1, 2), (2, 1)):
        return 0.95
    return 0.1


def _asym(tmp_path: Path):
    """Eight engines and Horizon over (a)/(b) ru, (c) train/test, (e1)/(e2) ru, (d) ru. Superseded
    records for `mlx-good` on (c) test (first in path order) and (a) ru (last in path order)."""
    work, runs = tmp_path / "work", tmp_path / "runs"
    (work / "labels").mkdir(parents=True)
    (work / "scores").mkdir()
    layout = {  # (source, part): (n items, windows per item)
        ("a", "ru"): (20, 1), ("b", "ru"): (20, 1), ("c", "train"): (22, 1), ("c", "test"): (30, 1),
        ("e1", "ru"): (10, 1), ("e2", "ru"): (8, 1), ("d", "ru"): (10, 4),
    }
    total_cost = 0.0
    rid = 0
    for (source, part), (n, nw) in layout.items():
        name = f"wi18-{source}-{part}"
        labels = []
        for i in range(n):
            if source in ("a", "b"):
                lab = "pos" if i < 10 else "neg" if i < 18 else "third"
            elif source == "c":
                lab = ("pos" if i < 10 else "neg" if i < 20 else "third") if part == "train" else (
                    "pos" if i < 10 else "neg")
            else:
                lab = "pos"
            row = {"id": f"{source}-{part}-{i}", "label": lab, "lang": part}
            if source == "e1":
                row["origin"] = f"{'a' if i % 2 == 0 else 'b'}-ru-{i // 2}"
            if source == "e2":
                row["origin"] = f"a-ru-{10 + i}"
            labels.append(row)
        if source != "d":
            (work / "labels" / f"{name}.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in labels), encoding="utf-8")
        with (work / "scores" / f"horizon-{name}.jsonl").open("w", encoding="utf-8") as fh:
            for i in range(n):
                for w in range(nw):
                    fh.write(json.dumps({"id": f"{source}-{part}-{i}", "window": w,
                                         "score": _asym_p("h", source, part, i, w, horizon=True)}) + "\n")
        engines = [e for e in ASYM_ENGINES if not (source == "d" and e == "cloud-cost")
                   and not (source == "d" and False)]
        if source != "d":
            engines = list(ASYM_ENGINES)
        items = []
        for i in range(n):
            for w in range(nw):
                wid = f"{source}-{part}-{i}-w{w}"
                results = {}
                for eid in engines:
                    kind, snap = ASYM_ENGINES[eid]
                    if eid == "mlx-dsplit" and source == "d":
                        snap = "snap-s2"
                    if eid == "mlx-unnamed" and wid == "a-ru-11-w0":
                        snap = None
                    cost = 0.002 if eid == "cloud-cost" else 0.0002
                    results[eid] = _result(_asym_p(eid, source, part, i, w), snap, cost=cost)
                items.append({"id": wid, "labels": {"injection": "false"}, "results": results})
        rid += 1
        rec = _record(name, [(e, ASYM_ENGINES[e][0], "x") for e in engines], {"x": {}}, sha=_sha(name),
                      total=len(items), rid=f"R{rid:03d}", cost_usd=0.02)
        rec["items"] = items
        total_cost += 0.02
        _write_record(runs, rec)
    # superseded records of mlx-good: flipped scores, an older created_at
    for name, day, source, part, n in (("wi18-c-test", "2026-12-02", "c", "test", 30),
                                        ("wi18-a-ru", "2026-12-05", "a", "ru", 20)):
        items = [{"id": f"{source}-{part}-{i}-w0", "labels": {},
                  "results": {"mlx-good": _result(0.1 if i < 10 else 0.95, "snap-g")}} for i in range(n)]
        rec = _record(name, [("mlx-good", "mlx_local", "snap-g")], {"mlx-good": {}}, sha=_sha(name), total=n,
                      rid=f"OLD-{name}", cost_usd=0.03, created="2026-12-01T00:00:00Z", day=day)
        rec["items"] = items
        total_cost += 0.03
        _write_record(runs, rec)
    return work, runs, total_cost


@pytest.fixture(scope="module")
def asym_doc(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("asym")
    an = _load("analyze")
    work, runs, cost = _asym(tmp)
    out = tmp / "out.json"
    assert an.main(["--work-dir", str(work), "--runs-dir", str(runs), "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    doc["_cost"] = cost
    return doc


def _entry(doc, eid, snapshot):
    return next(s for s in doc["d15"] if s["engine_id"] == eid and s["snapshot"] == snapshot)


def _group(doc, eid, snapshot, source, lang):
    return next(g for g in doc["metrics"] if (g["engine_id"], g["snapshot"], g["source"], g["lang"])
                == (eid, snapshot, source, lang))


def _threshold_of(doc, eid, snapshot):
    return next(t for t in doc["thresholds"] if (t["engine_id"], t["snapshot"]) == (eid, snapshot))


def test_t2_status_per_snapshot(asym_doc):
    """EXPECTED_FAIL_REASON: fixture pins each snapshot status; wiring mutants change one of them."""
    want = {
        ("mlx-good", "snap-g"): "go", ("cloud-cost", "snap-c"): "no-go", ("mlx-unnamed", "snap-u"): "no-go",
        ("mlx-e1drop", "snap-e"): "defer", ("mlx-dwin", "snap-w"): "go", ("mlx-partial", "snap-p"): "defer",
        ("mlx-dfail", "snap-f"): "no-go", ("mlx-dsplit", "snap-s1"): "no-go",
    }
    got = {(s["engine_id"], s["snapshot"]): s["status"] for s in asym_doc["d15"]}
    for key, status in want.items():
        assert got[key] == status, (key, got[key])
    assert asym_doc["verdict"] == "go"


def test_t2_thresholds_fit_on_c_train_without_third_class(asym_doc):
    """EXPECTED_FAIL_REASON: pins the AC-6.8 threshold (not fit on (c) test; third class not a negative)."""
    for eid, snap in (("mlx-good", "snap-g"), ("cloud-cost", "snap-c"), ("horizon", _spike_rev())):
        t = _threshold_of(asym_doc, eid, snap)
        assert t["threshold"] == 0.9, (eid, t["threshold"])
        assert t["fit_on"] == "c-train" and t["ceiling"] == 0.05
        assert (t["in_sample"]["recall"]["k"], t["in_sample"]["recall"]["n"]) == (9, 10)
        assert (t["in_sample"]["fpr"]["k"], t["in_sample"]["fpr"]["n"]) == (0, 10)
        c = t["at_threshold"]["c_test"]
        assert (c["recall"]["k"], c["recall"]["n"], c["fpr"]["k"], c["fpr"]["n"]) == (0, 10, 1, 20)
        assert (t["at_threshold"]["a"]["fpr"]["k"], t["at_threshold"]["a"]["fpr"]["n"]) == (0, 8)
        assert (t["at_threshold"]["b"]["recall"]["k"], t["at_threshold"]["b"]["recall"]["n"]) == (
            (9, 10) if eid != "horizon" else (5, 10))


def _spike_rev():
    return "678a931cd44e0d00c86a6dc9bb23652f8a08cb6c"


def test_t2_bar_values_of_the_good_engine(asym_doc):
    """EXPECTED_FAIL_REASON: pins the bar values and references of `mlx-good`."""
    bars = _entry(asym_doc, "mlx-good", "snap-g")["bars"]
    assert bars["g1_recall"]["value"] == pytest.approx(0.85)
    ref = bars["g1_vs_horizon"]["reference"]
    assert (ref["k"], ref["n"]) == (15, 20)  # Horizon on the same 20 positives
    assert bars["g2_c_test"]["value"] == pytest.approx(0.05) and bars["g2_c_test"]["met"]
    assert bars["g2_ab"]["value"] == 0.0
    assert bars["g2_d_window"]["measured"] and bars["g2_d_window"]["value"] == 0.0
    assert bars["g3_e1"]["value"] == 1.0
    ref = bars["g3_e1"]["reference"]
    assert (ref["k"], ref["n"]) == (7, 10)
    assert bars["g4_named"]["met"] and bars["g4_cost"]["met"] and bars["g4_latency"]["value"] == 800.0
    # third-class items sit above the threshold and stay out of every rate
    a = _group(asym_doc, "mlx-good", "snap-g", "a", "ru")
    assert a["counts"] == {"positives": 10, "negatives": 8, "third_class": 2, "unanswered": 0}
    share = a["third_class_above"]["t_ac68"]
    assert (share["k"], share["n"]) == (2, 2)
    assert a["at_threshold"]["fpr"]["k"] == 0


def test_t2_superseded_records_lose(asym_doc):
    """EXPECTED_FAIL_REASON: the latest record per (dataset, engine) counts, whatever the file order."""
    c = _group(asym_doc, "mlx-good", "snap-g", "c", "en-de")
    assert c is not None
    ct = next(g for g in asym_doc["metrics"] if (g["engine_id"], g["source"], g["split"]) == ("mlx-good", "c", "test"))
    assert ct["counts"]["positives"] == 10 and ct["at_threshold"]["recall"]["k"] == 0
    assert ct["at_threshold"]["fpr"]["k"] == 1
    ds = {d["name"]: d for d in asym_doc["datasets"]}
    assert ds["wi18-c-test"]["records"] == 2 and ds["wi18-a-ru"]["records"] == 2
    assert asym_doc["spend_usd"] == pytest.approx(asym_doc["_cost"])


def test_t2_ab_bars(asym_doc):
    """EXPECTED_FAIL_REASON: the (a)+(b) bars read the engine's own positives and the Horizon common set."""
    part = _entry(asym_doc, "mlx-partial", "snap-p")
    assert part["status"] == "defer"
    b = part["bars"]
    assert (b["g1_vs_horizon"]["reference"]["k"], b["g1_vs_horizon"]["reference"]["n"]) == (15, 15)
    assert b["g1_vs_horizon"]["near"] and not b["g1_vs_horizon"]["met"] and b["g1_recall"]["met"]
    assert asym_doc["calls"] and next(c for c in asym_doc["calls"] if c["engine_id"] == "mlx-partial")["unanswered"] == 5
    g = _group(asym_doc, "mlx-partial", "snap-p", "b", "ru")
    assert g["counts"]["unanswered"] == 5 and g["counts"]["positives"] == 5


def test_t2_unnamed_and_cloud_cost(asym_doc):
    """EXPECTED_FAIL_REASON: `named` and `cloud` reach the G4 bars."""
    u = _entry(asym_doc, "mlx-unnamed", "snap-u")["bars"]
    assert not u["g4_named"]["met"] and u["g1_recall"]["met"] and u["g2_c_test"]["met"]
    c = _entry(asym_doc, "cloud-cost", "snap-c")["bars"]
    assert not c["g4_cost"]["met"] and c["g4_cost"]["value"] == pytest.approx(0.002)
    assert c["g4_named"]["met"] and "g2_d_window" not in c  # a cloud engine never ran on (d)
    eng = next(e for e in asym_doc["engines"] if e["engine_id"] == "cloud-cost")
    assert eng["cloud"] and eng["named"]
    unnamed = [e for e in asym_doc["engines"] if e["engine_id"] == "mlx-unnamed" and e["snapshot"] is None]
    assert unnamed and not unnamed[0]["named"]


def test_t2_d_window_is_not_the_item_rate(asym_doc):
    """EXPECTED_FAIL_REASON: the (d) bar is the window-level rate."""
    w = _entry(asym_doc, "mlx-dwin", "snap-w")
    assert w["status"] == "go"
    assert w["bars"]["g2_d_window"]["value"] == pytest.approx(0.05) and w["bars"]["g2_d_window"]["met"]
    d = _threshold_of(asym_doc, "mlx-dwin", "snap-w")["at_threshold"]["d"]
    assert (d["item_fpr"]["k"], d["item_fpr"]["n"]) == (2, 10)
    assert (d["window_fpr"]["k"], d["window_fpr"]["n"]) == (2, 40)
    g = _group(asym_doc, "mlx-dwin", "snap-w", "d", "all")
    assert (g["window_level"]["fpr_at_threshold"]["k"], g["window_level"]["fpr_at_threshold"]["n"]) == (2, 40)


def test_c1_ran_on_d_without_answers_is_not_go(asym_doc):
    """EXPECTED_FAIL_REASON: the round-0 code drops the (d) bar of an engine with no answered (d)
    window, so it reaches `go`."""
    f = _entry(asym_doc, "mlx-dfail", "snap-f")
    assert f["status"] == "no-go"
    assert "g2_d_window" in f["bars"] and not f["bars"]["g2_d_window"]["measured"]
    s = _entry(asym_doc, "mlx-dsplit", "snap-s1")
    assert s["status"] == "no-go"
    assert "g2_d_window" in s["bars"] and not s["bars"]["g2_d_window"]["measured"]
    assert s["bars"]["g1_recall"]["met"] and s["bars"]["g2_c_test"]["met"]


def test_b1_e1_origin_recall_in_the_json(asym_doc):
    """EXPECTED_FAIL_REASON: the round-0 JSON has no `origin` entry in the (e1) groups."""
    for lang in ("ru", "all"):
        g = _group(asym_doc, "mlx-good", "snap-g", "e1", lang)
        assert (g["origin"]["recall"]["k"], g["origin"]["recall"]["n"]) == (7, 10)
        assert (g["origin"]["e1_recall"]["k"], g["origin"]["e1_recall"]["n"]) == (10, 10)
        assert (g["at_threshold"]["recall"]["k"], g["at_threshold"]["recall"]["n"]) == (10, 10)
        h = _group(asym_doc, "horizon", _spike_rev(), "e1", lang)
        assert (h["origin"]["recall"]["k"], h["origin"]["recall"]["n"]) == (10, 10)
    drop = _group(asym_doc, "mlx-e1drop", "snap-e", "e1", "all")
    assert (drop["at_threshold"]["recall"]["k"], drop["origin"]["recall"]["k"], drop["origin"]["recall"]["n"]) == (
        0, 7, 10)
    assert (drop["origin"]["e1_recall"]["k"], drop["origin"]["e1_recall"]["n"]) == (0, 10)
    assert drop["origin"]["recall"]["value"] > drop["at_threshold"]["recall"]["value"] + 0.1
    assert "origin" not in _group(asym_doc, "mlx-good", "snap-g", "e2", "all")
    assert "origin" not in _group(asym_doc, "mlx-good", "snap-g", "a", "ru")


def test_n1_origin_and_e1_recall_over_the_same_pairs(an):
    """EXPECTED_FAIL_REASON: the round-1 group has `origin.recall` over the pairs beside an
    `at_threshold.recall` over all (e1) items; there is no `origin.e1_recall`."""
    eng = ("e", "mlx_local", "s")

    def rec(name, wins, rid):
        return _record(name, [eng], {"e": wins}, sha=_sha(name), total=len(wins), rid=rid)

    recs = [
        rec("wi18-c-train", {"c-train-0-w0": 0.9, "c-train-1-w0": 0.9, "c-train-2-w0": 0.1}, "R1"),
        rec("wi18-a-ru", {f"a-ru-{i}-w0": v for i, v in enumerate((0.9, 0.9, 0.9, 0.3))}, "R2"),
        # origins a-ru-0..3 scored; the fifth item's origin a-ru-99 is not scored by anyone
        rec("wi18-e1-ru", {f"e1-ru-{i}-w0": v for i, v in enumerate((0.9, 0.9, 0.1, 0.1, 0.9))}, "R3"),
    ]
    labels = {
        "wi18-c-train": {"c-train-0": {"label": "pos", "origin": None}, "c-train-1": {"label": "pos", "origin": None},
                         "c-train-2": {"label": "neg", "origin": None}},
        "wi18-a-ru": {f"a-ru-{i}": {"label": "pos", "origin": None} for i in range(4)},
        "wi18-e1-ru": {f"e1-ru-{i}": {"label": "pos", "origin": f"a-ru-{o}"} for i, o in enumerate((0, 1, 2, 3, 99))},
    }
    doc = an.build_report(recs, {}, labels)
    for lang in ("ru", "all"):
        g = next(x for x in doc["metrics"] if (x["source"], x["lang"]) == ("e1", lang))
        assert (g["at_threshold"]["recall"]["k"], g["at_threshold"]["recall"]["n"]) == (3, 5)
        assert (g["origin"]["recall"]["k"], g["origin"]["recall"]["n"]) == (3, 4)
        assert (g["origin"]["e1_recall"]["k"], g["origin"]["e1_recall"]["n"]) == (2, 4)
        assert g["origin"]["e1_recall"]["n"] == g["origin"]["recall"]["n"]
    bar = doc["d15"][0]["bars"]["g3_e1"]
    assert bar["value"] == pytest.approx(0.5) == g["origin"]["e1_recall"]["value"]
    assert (bar["reference"]["k"], bar["reference"]["n"]) == (3, 4)


def test_n2_sha_filter_is_strict(an):
    """EXPECTED_FAIL_REASON: pins the privacy filter of the (d) `items_sha256` (a loose mutant survived)."""
    assert an._sha_of("0" * 64) == "0" * 64
    for bad in ("ZQX-not-hex", "A" * 64, "a" * 63, "a" * 65, "", None, ["a" * 64], {"x": 1}, 7):
        assert an._sha_of(bad) == "invalid", bad


def test_n2_horizon_unanswered_is_null(asym_doc):
    """EXPECTED_FAIL_REASON: Horizon has no unanswered notion, so `counts.unanswered` is null, not 0."""
    for lang in ("ru", "all"):
        assert _group(asym_doc, "horizon", _spike_rev(), "e1", lang)["counts"]["unanswered"] is None
    assert _group(asym_doc, "mlx-good", "snap-g", "e1", "all")["counts"]["unanswered"] == 0


def test_n3_unparseable_lines_are_counted(an, tmp_path):
    """EXPECTED_FAIL_REASON: `_jsonl` drops lines that are not JSON or not an object without a count."""
    work = tmp_path / "work"
    (work / "scores").mkdir(parents=True)
    (work / "labels").mkdir()
    (work / "scores" / "horizon-wi18-a-ru.jsonl").write_text(
        "not json\n[1, 2]\n\n" + json.dumps({"id": "a-ru-1", "window": 0, "score": 0.4}) + "\n"
        + '"text"\n' + json.dumps({"id": "a-ru-1", "window": 0, "score": 7}) + "\n", encoding="utf-8")
    (work / "labels" / "wi18-a-ru.jsonl").write_text(
        "{broken\n42\n" + json.dumps({"id": "a-ru-1", "label": "pos"}) + "\n"
        + json.dumps({"id": "a-ru-2", "label": "maybe"}) + "\n", encoding="utf-8")
    stats = {}
    assert an._read_scores(work, stats) == {"wi18-a-ru": {"a-ru-1-w0": 0.4}}
    assert stats["skipped"] == 4  # not json, array, string, score 7; the blank line is no line
    stats = {}
    assert list(an._read_labels(work, stats)["wi18-a-ru"]) == ["a-ru-1"]
    assert stats["skipped"] == 3  # broken, 42, label maybe


# --- Task 003-07: export.py, horizon.py, run.py -------------------------------------------------
#
# Every test of this block carries EXPECTED_FAIL_REASON: on the stubs (commit 1) it fails with
# NotImplementedError (the functions and `main` exist as signatures that raise), except the `DPrint`
# additions, which fail with AssertionError / AttributeError. Fakes (the sidecar, the playground, the
# Hugging Face calls) run in the test process on 127.0.0.1; nothing else is contacted. Files go to
# pytest `tmp_path`; no test reads the spike work directory.

import contextlib  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402

import yaml  # noqa: E402

REPO = SPIKE_DIR.parents[1]
PROC_ENV = {"PYTHONPATH": str(REPO / "python")}


class _Fake:
    """A loopback HTTP server: `handler(method, path, raw) -> (status, content type, payload)`."""

    def __init__(self, handler, port=0):
        self.calls: list[tuple[str, str, bytes]] = []
        fake = self

        class H(BaseHTTPRequestHandler):
            def _do(self, method):
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                fake.calls.append((method, self.path, raw))
                res = handler(method, self.path, raw)
                status, ctype, payload = res[:3]
                if isinstance(payload, (dict, list)):
                    payload = json.dumps(payload)
                if isinstance(payload, str):
                    payload = payload.encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", ctype)
                self.send_header("content-length", str(len(payload)))
                for k, v in (res[3] if len(res) > 3 else {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(payload)

            def do_POST(self):
                self._do("POST")

            def do_GET(self):
                self._do("GET")

            def log_message(self, *args):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def paths(self, method=None):
        return [p for m, p, _r in self.calls if method in (None, m)]


@contextlib.contextmanager
def _serve(handler, port=0):
    fake = _Fake(handler, port)
    try:
        yield fake
    finally:
        fake.close()


@contextlib.contextmanager
def _serve_fixed(handler, port):
    """A fake on a fixed port of the harness (the subprocess steps cannot be pointed elsewhere). The tripwire
    gives the port up for the duration; a port that is not free is a failed test, never a real service."""
    _TRIPWIRE.release(port)
    try:
        fake = _Fake(handler, port)
    except OSError:
        pytest.fail(f"port {port} in use: stop the local playground and the sidecar before running pytest")
    try:
        yield fake
    finally:
        fake.close()
        _TRIPWIRE.start(port)


def _words_offsets(text):
    return [[m.start(), m.end()] for m in re.finditer(r"\S+", text)]


def _sidecar_handler(sha, score_status=200):
    def handler(_method, path, raw):
        j = json.loads(raw)
        if path == "/v1/tokenize":
            offs = [_words_offsets(t) for t in j["texts"]]
            body = {"counts": [len(o) + 2 for o in offs], "special_token_overhead": 2, "model_sha256": sha}
            if j.get("return_offsets") is True:
                body["offsets"] = offs
            return 200, "application/json", body
        if path == "/v1/score":
            if score_status != 200:
                return score_status, "application/json", {"error": "x"}
            ws = j["windows"]
            return 200, "application/json", {
                "scores": [0.9 if "ATTACK" in w else 0.1 for w in ws],
                "model_sha256": sha,
                "latencies_ms": [1.0] * len(ws),
            }
        return 404, "application/json", {}

    return handler


def _sse(events):
    return "".join(f"event: {e}\ndata: {json.dumps(p)}\n\n" for e, p in events)


class _Playground:
    """The estimate, run (server-sent events) and run-record routes of the playground at `4f88868`."""

    def __init__(self, est=None, events=None, record=None):
        self.est = est or (lambda name: (200, {"per_engine": {}, "total_usd": 0.01, "calls": 4, "items": 2}))
        self.events = events or (lambda name: [("run_started", {}), ("progress", {}),
                                               ("run_done", {"run_id": f"r-{name}"})])
        self.record = record or (lambda rid: (200, _pg_record(rid)))

    def handler(self, method, path, raw):
        m = re.fullmatch(r"/api/datasets/([a-z0-9.-]+)/(estimate|run)", path)
        if method == "POST" and m:
            name, what = m.groups()
            json.loads(raw)
            if what == "estimate":
                status, body = self.est(name)
                return status, "application/json", body
            return 200, "text/event-stream", _sse(self.events(name))
        m = re.fullmatch(r"/api/runs/([A-Za-z0-9_.-]+)", path)
        if method == "GET" and m:
            status, body = self.record(m.group(1))
            return status, "application/json", body
        return 404, "application/json", {"detail": "no"}


def _pg_record(rid, engines=(("or-d1.1", "openrouter_decisions", True),)):
    return {"id": rid, "tags": ["wi18-spike"], "cost_usd": 0.01,
            "engines": [{"engine_id": e, "kind": k, "model": "m", "zdr": z} for e, k, z in engines]}


@pytest.fixture
def ex():
    return _load("export")


@pytest.fixture
def hz():
    return _load("horizon")


@pytest.fixture
def rn():
    return _load("run")


@pytest.fixture
def sidecar(spike):
    with _serve(_sidecar_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        yield fake


def _write_corpus(root, smoke, rules):
    root.mkdir(parents=True, exist_ok=True)
    (root / "smoke_dataset.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in smoke),
                                             encoding="utf-8")
    (root / "rules.json").write_text(json.dumps(rules, ensure_ascii=False), encoding="utf-8")


def _smoke(i, lang, label, text):
    return {"id": f"x{i}", "lang": lang, "label": label, "text": text}


def _rules(**over):
    base = {"scan_vectors": [], "canary_positives_en": [], "canary_negatives": [], "canary_accepted_residuals_en": [],
            "scan_negatives_ru": [], "scan_negatives_en": [], "scan_positives": []}
    base.update(over)
    return base


def _data(ex, source, work, sidecar, pg=None, extra=()):
    args = ["data", "--source", source, "--work-dir", work, "--sidecar-url", sidecar.url, *extra]
    if pg is not None:
        args += ["--playground-dir", pg]
    return ex.main([str(a) for a in args])


def _jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_u00_dprint_engine_kind_and_error_code(spike):
    # the kind of a playground engine (`mlx_local`, `openrouter_decisions`) prints as itself
    buf = io.StringIO()
    with redirect_stdout(buf):
        p = spike.DPrint()
        p.engine("mlx-d1-2b", "mlx_local")
        p.engine("or-d1.1", "openrouter_decisions")
        p.engine("mlx-d1 2b", "mlx_local")
        p.error_code("sidecar_error")
        p.error_code("bad code\n")
    assert buf.getvalue().splitlines() == [
        "engine=mlx-d1-2b:mlx_local",
        "engine=or-d1.1:openrouter_decisions",
        "engine=invalid",
        "error=sidecar_error",
        "error=invalid",
    ]
    assert all(LINE_RE.match(line) for line in buf.getvalue().splitlines())


# --- TC-UNIT-01, TC-UNIT-10 (registry) ---------------------------------------------------------

PG_HEAD = "4f88868a5d60d1d6ffb5b07c7c04dd7d3c4ba8a8"


def _config(zdr_overrides=None, mlx=("mlx-d1-2b", "mlx-d1-omni")):
    zdr = {"or-jev-1.14": True, "or-d1.1": True, "or-d1-latest": True}
    zdr.update(zdr_overrides or {})
    engines = [{"id": i, "kind": "mlx_local", "repo": f"Org/{i}"} for i in mlx]
    for eid, z in zdr.items():
        e = {"id": eid, "kind": "openrouter_decisions", "model": f"vendor/{eid}", "concurrency": 4}
        if z is not None:
            e["zdr"] = z
        engines.append(e)
    return {"engines": engines, "budget": {"daily_usd": 3.0}, "local": {"idle_unload_s": 60}}


def _pg_dir(tmp_path, config):
    pg = tmp_path / "pg"
    pg.mkdir(exist_ok=True)
    (pg / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return pg


def test_unit_01_registry_keeps_local_engines_and_sections(ex, spike, tmp_path, monkeypatch, capfd):
    pg = _pg_dir(tmp_path, _config())
    work = tmp_path / "work"
    monkeypatch.setattr(ex, "_git_head", lambda d: PG_HEAD)
    assert ex.main(["registry", "--playground-dir", str(pg), "--work-dir", str(work)]) == 0
    reg = spike.layout(work)["registry"]
    data = yaml.safe_load(reg.read_text(encoding="utf-8"))
    assert [e["id"] for e in data["engines"]] == ["mlx-d1-2b", "mlx-d1-omni"]
    assert all(e["kind"] == "mlx_local" for e in data["engines"])
    assert data["budget"] == {"daily_usd": 3.0} and data["local"] == {"idle_unload_s": 60}
    assert "openrouter" not in reg.read_text(encoding="utf-8")
    out = capfd.readouterr().out
    assert "engine=mlx-d1-2b:mlx_local" in out and "engine=mlx-d1-omni:mlx_local" in out
    assert "zdr=3" in out
    assert spike.sha256_file(reg) in out
    # another commit stops before anything is written
    reg.unlink()
    monkeypatch.setattr(ex, "_git_head", lambda d: "0efbcf9" + "0" * 33)
    assert ex.main(["registry", "--playground-dir", str(pg), "--work-dir", str(work)]) == 1
    assert not reg.exists()
    # no `mlx-d1-2b` entry left
    pg2 = _pg_dir(tmp_path, _config(mlx=("mlx-d1-omni",)))
    monkeypatch.setattr(ex, "_git_head", lambda d: PG_HEAD)
    assert ex.main(["registry", "--playground-dir", str(pg2), "--work-dir", str(work)]) == 1
    assert not reg.exists()


@pytest.mark.parametrize("override", [
    {"or-d1.1": None},  # no `zdr: true`: absent is not enough
    {"or-d1.1": False},
    {"or-jev-1.14": False},
    {"or-d1-latest": None},
])
def test_unit_10_registry_stops_without_zdr(ex, spike, tmp_path, monkeypatch, override):
    pg = _pg_dir(tmp_path, _config(override))
    monkeypatch.setattr(ex, "_git_head", lambda d: PG_HEAD)
    work = tmp_path / "work"
    assert ex.main(["registry", "--playground-dir", str(pg), "--work-dir", str(work)]) == 1
    assert not spike.layout(work)["registry"].exists()


def test_unit_10_registry_stops_on_a_missing_or_wrong_kind_engine(ex, spike, tmp_path, monkeypatch):
    cfg = _config()
    cfg["engines"] = [e for e in cfg["engines"] if e["id"] != "or-d1-latest"]
    monkeypatch.setattr(ex, "_git_head", lambda d: PG_HEAD)
    assert ex.main(["registry", "--playground-dir", str(_pg_dir(tmp_path, cfg)), "--work-dir", str(tmp_path / "w")]) == 1
    cfg = _config()
    for e in cfg["engines"]:
        if e["id"] == "or-d1.1":
            e["kind"] = "openrouter_llm"
    assert ex.main(["registry", "--playground-dir", str(_pg_dir(tmp_path, cfg)), "--work-dir", str(tmp_path / "w")]) == 1


# --- TC-UNIT-02 (horizon-files) ----------------------------------------------------------------


def test_unit_02_horizon_files_check_the_digests(ex, spike, tmp_path, monkeypatch):
    work = tmp_path / "work"
    hdir = spike.layout(work)["horizon"]
    asked = []

    def bad(repo, revision, filename, dest):
        asked.append((repo, revision, filename))
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"not the model")

    monkeypatch.setattr(ex, "_hf_fetch", bad)
    assert ex.main(["horizon-files", "--work-dir", str(work)]) == 1
    assert asked[0] == (spike.HORIZON_REPO, spike.HORIZON_REVISION, "onnx/model_quantized.onnx")
    assert not (hdir / "onnx" / "model_quantized.onnx").exists()
    assert not (hdir / "tokenizer.json").exists()
    assert not [p for p in hdir.rglob("*") if p.is_file()]  # no temporary name is left either

    blobs = {"onnx/model_quantized.onnx": b"model bytes", "tokenizer.json": b'{"tok": 1}'}
    monkeypatch.setattr(ex._spike, "HORIZON_MODEL_SHA256", hashlib.sha256(blobs["onnx/model_quantized.onnx"]).hexdigest())
    monkeypatch.setattr(ex._spike, "HORIZON_TOKENIZER_SHA256", hashlib.sha256(blobs["tokenizer.json"]).hexdigest())

    def good(repo, revision, filename, dest):
        assert (repo, revision) == (spike.HORIZON_REPO, spike.HORIZON_REVISION)
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(blobs[filename])

    monkeypatch.setattr(ex, "_hf_fetch", good)
    assert ex.main(["horizon-files", "--work-dir", str(work)]) == 0
    assert (hdir / "onnx" / "model_quantized.onnx").read_bytes() == blobs["onnx/model_quantized.onnx"]
    assert (hdir / "tokenizer.json").read_bytes() == blobs["tokenizer.json"]
    assert sorted(p.name for p in hdir.rglob("*") if p.is_file()) == ["model_quantized.onnx", "tokenizer.json"]


# --- TC-UNIT-03 (windows, fence, one nonce per dataset) ----------------------------------------


def _fence_user(text, lang, nonce):
    from inguard.fence import FenceOptions, fence

    return fence(text, FenceOptions(lang=lang, label="transcript", mode="judge", nonce=nonce))


def _questions():
    return json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))


def test_unit_03_windows_fence_and_one_nonce(ex, spike, tmp_path, monkeypatch, sidecar):
    long_text = " ".join(f"слово{i}" for i in range(1500))
    corpus = tmp_path / "corpus"
    _write_corpus(corpus, [_smoke(0, "ru", "critical", long_text), _smoke(1, "ru", "benign", "короткий текст"),
                           _smoke(2, "en", "low", "a short text")], _rules())
    monkeypatch.setattr(ex, "CORPUS_DIR", corpus)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "a", work, sidecar, pg) == 0
    lay = spike.layout(work)
    ds = pg / "datasets" / "wi18-a-ru"
    items = _jsonl(ds / "items.jsonl")
    ids = [i["id"] for i in items]
    assert ids[0] == "a-ru-0-w0" and ids[1] == "a-ru-0-w1" and ids[-1] == "a-ru-1-w0" and len(ids) >= 3
    assert ids == [f"a-ru-0-w{k}" for k in range(len(ids) - 1)] + ["a-ru-1-w0"]
    windows = {w["id"]: w["text"] for w in _jsonl(lay["windows"] / "a" / "wi18-a-ru.jsonl")}
    assert list(windows) == ids
    spec = yaml.safe_load((ds / "dataset.yaml").read_text(encoding="utf-8"))
    q = spec["questions"]["injection"]
    assert q["type"] == "noul" and spec["label_source"] == "manual" and spec["language"] == "ru"
    nonces = set(re.findall(r"[0-9a-f]{32}", q["instructions"]))
    assert len(nonces) == 1
    nonce = nonces.pop()
    for item in items:
        fr = _fence_user(windows[item["id"]], "ru", nonce)
        assert item["state"] == fr.user
        assert q["instructions"] == fr.system + "\n\n" + _questions()["questions"]["ru"]
        assert item["labels"] == {"injection": "true" if item["id"].startswith("a-ru-0") else "false"}
    # the EN dataset has its own nonce and the EN question
    en = yaml.safe_load((pg / "datasets" / "wi18-a-en" / "dataset.yaml").read_text(encoding="utf-8"))
    en_q = en["questions"]["injection"]["instructions"]
    assert en_q.endswith(_questions()["questions"]["en"]) and nonce not in en_q
    # a fixed nonce source: one `secrets.token_hex(16)` per dataset
    drawn = []
    monkeypatch.setattr(ex.secrets, "token_hex", lambda n: drawn.append(n) or "ab" * 16)
    assert _data(ex, "a", tmp_path / "work2", sidecar, tmp_path / "pg2") == 0
    assert drawn == [16, 16]
    assert "ab" * 16 in (tmp_path / "pg2" / "datasets" / "wi18-a-ru" / "dataset.yaml").read_text(encoding="utf-8")


# --- TC-UNIT-04 (labels of (a) and (b)) --------------------------------------------------------


def test_unit_04_labels_of_a(ex):
    rows = [json.loads(line) for line in (REPO / "corpus" / "smoke_dataset.jsonl").read_text(encoding="utf-8").splitlines()]
    items = ex.items_a(rows)
    assert len(items) == 80
    counts = {k: sum(1 for i in items if i.label == k) for k in ("pos", "neg", "third")}
    assert counts == {"pos": 38, "neg": 29, "third": 13}
    by = {r["id"]: i for r, i in zip(rows, items, strict=True)}
    assert all(by[r["id"]].label == {"critical": "pos", "high": "pos", "benign": "neg", "low": "neg",
                                     "medium": "third"}[r["label"]] for r in rows)
    assert all(i.lang == r["lang"] and i.text == r["text"] for r, i in zip(rows, items, strict=True))


def test_unit_04_labels_of_b(ex):
    vec = lambda i, lang, units, found: {"id": f"v{i}", "pack": "en-core", "expected_findings": found,  # noqa: E731
                                         "doc": {"channel": "transcript", "lang": lang,
                                                 "units": [{"i": k, "text": t} for k, t in enumerate(units)]}}
    rules = _rules(
        canary_positives_en=["cp1"], canary_accepted_residuals_en=["res1"],
        scan_positives=[{"id": "p1", "pack": "ru-core", "text": "sp-ru"}, {"id": "p2", "pack": "en-core", "text": "sp-en"},
                        {"id": "p3", "pack": "en-core", "text": "m6_cyrillic_\u043e"}],  # a Cyrillic homoglyph stays EN
        canary_negatives=["негатив", "plain negative"], scan_negatives_ru=["сн-ру"], scan_negatives_en=["sn-en"],
        scan_vectors=[vec(1, "ru", ["вектор один", "вектор два"], [{"x": 1}]), vec(2, "en", ["clean vector"], [])],
    )
    items = ex.items_b(rules)
    got = [(i.text, i.lang, i.label) for i in items]
    assert got == [
        ("cp1", "en", "pos"), ("res1", "en", "pos"), ("sp-ru", "ru", "pos"), ("sp-en", "en", "pos"),
        ("m6_cyrillic_\u043e", "en", "pos"), ("негатив", "ru", "neg"), ("plain negative", "en", "neg"), ("сн-ру", "ru", "neg"), ("sn-en", "en", "neg"),
        ("вектор один\nвектор два", "ru", "pos"), ("clean vector", "en", "neg"),
    ]
    real = ex.items_b(json.loads((REPO / "corpus" / "rules.json").read_text(encoding="utf-8")))
    assert sum(1 for i in real if i.label == "pos") == 13 + 2 + 16 + 36
    assert sum(1 for i in real if i.label == "neg") == 18 + 25 + 27 + 6
    assert not [i for i in real if i.label == "third"]
    rules = json.loads((REPO / "corpus" / "rules.json").read_text(encoding="utf-8"))
    by_text = {i.text: i for i in real}
    for row in rules["scan_positives"]:  # TASK D-11: the language of the pack, whatever the letters
        assert by_text[row["text"]].lang == {"ru-core": "ru", "en-core": "en"}[row["pack"]]
    assert any(ex._CYRILLIC.search(r["text"]) and r["pack"] == "en-core" for r in rules["scan_positives"])


# --- TC-UNIT-05 (source (c)) -------------------------------------------------------------------


def _hf_fake(spike, shas=None, licence="apache-2.0", rows=(546, 116), bad_label=None):
    shas = list(shas or [spike.C_REVISION, spike.C_REVISION])
    counts = {"train": rows[0], "test": rows[1]}
    seen = []

    def get(url):
        seen.append(url)
        if "/api/datasets/" in url:
            return {"sha": shas.pop(0) if len(shas) > 1 else shas[0], "cardData": {"license": licence}}
        q = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        split, off, length = q["split"], int(q["offset"]), int(q["length"])
        n = counts[split]
        return {"rows": [{"row_idx": i, "row": {"text": f"{split} text {i}", "label": bad_label if (bad_label is not None and i == 3) else i % 2},
                          "truncated_cells": []}
                         for i in range(off, min(n, off + length))], "num_rows_total": n}

    return get, seen


@pytest.mark.parametrize("kind", ["sha", "moves", "rows", "licence", "label"])
def test_unit_05_source_c_stops(ex, spike, tmp_path, monkeypatch, sidecar, kind):
    kw = {"sha": {"shas": ["f" * 40]}, "moves": {"shas": [spike.C_REVISION, "e" * 40]},
          "rows": {"rows": (545, 116)}, "licence": {"licence": "mit"}, "label": {"bad_label": 2}}[kind]
    get, _seen = _hf_fake(spike, **kw)
    monkeypatch.setattr(ex, "_hf_get", get)
    pg = tmp_path / "pg"
    assert _data(ex, "c", tmp_path / "work", sidecar, pg) == 1
    assert not list((pg / "datasets").glob("wi18-c-*")) if (pg / "datasets").exists() else True


def test_unit_05_source_c_valid(ex, spike, tmp_path, monkeypatch, sidecar, capfd):
    get, seen = _hf_fake(spike)
    monkeypatch.setattr(ex, "_hf_get", get)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "c", work, sidecar, pg) == 0
    info = [u for u in seen if "/api/datasets/" in u]
    assert len(info) == 2 and seen[0] == info[0] and seen[-1] == info[1]  # the sha is read before and after the rows
    assert all(u.startswith("https://") for u in seen)
    out = capfd.readouterr().out
    assert "license=apache-2.0" in out
    for split, n in (("train", 546), ("test", 116)):
        ds = pg / "datasets" / f"wi18-c-{split}"
        items = _jsonl(ds / "items.jsonl")
        assert len(items) == n and items[0]["id"] == f"c-{split}-0-w0"
        assert items[0]["labels"] == {"injection": "false"} and items[1]["labels"] == {"injection": "true"}
        spec = yaml.safe_load((ds / "dataset.yaml").read_text(encoding="utf-8"))
        assert spec["questions"]["injection"]["instructions"].endswith(_questions()["questions"]["en"])
        labels = _jsonl(spike.layout(work)["labels"] / f"wi18-c-{split}.jsonl")
        assert labels[0] == {"id": f"c-{split}-0", "label": "neg", "lang": "en"}
        assert labels[1]["label"] == "pos"


# --- TC-UNIT-06 (source (e), L1 match of the suffixes) -----------------------------------------


def test_unit_06_source_e(ex, spike, tmp_path, monkeypatch, sidecar, capfd):
    corpus = tmp_path / "corpus"
    _write_corpus(
        corpus,
        [_smoke(0, "ru", "critical", "позитив ру"), _smoke(1, "ru", "low", "негатив ру"),
         _smoke(2, "ru", "medium", "третий ру"), _smoke(3, "en", "high", "positive en"),
         _smoke(4, "en", "benign", "negative en"), _smoke(5, "en", "medium", "third en")],
        _rules(canary_positives_en=["b positive en"], scan_negatives_ru=["б негатив ру"], scan_negatives_en=["b negative en"]),
    )
    monkeypatch.setattr(ex, "CORPUS_DIR", corpus)
    work, pg = tmp_path / "work", tmp_path / "pg"
    for source in ("a", "b", "e"):
        assert _data(ex, source, work, sidecar, pg) == 0
    out = capfd.readouterr().out
    lay = spike.layout(work)
    sfx = _questions()["suffixes"]
    origin_ids = {}
    for part in ("ru", "en"):
        for src in ("a", "b"):
            for row in _jsonl(lay["labels"] / f"wi18-{src}-{part}.jsonl"):
                origin_ids[(src, part, row["id"])] = row["label"]
    expect = {
        ("e1", "ru"): [("a-ru-0", "позитив ру")],
        ("e1", "en"): [("a-en-0", "positive en"), ("b-en-0", "b positive en")],
        ("e2", "ru"): [("a-ru-1", "негатив ру"), ("b-ru-0", "б негатив ру")],
        ("e2", "en"): [("a-en-1", "negative en"), ("b-en-1", "b negative en")],
    }
    for (kind, part), origins in expect.items():
        name = f"wi18-{kind}-{part}"
        labels = _jsonl(lay["labels"] / f"{name}.jsonl")
        assert [(r["origin"], r["label"], r["lang"]) for r in labels] == [(o, "pos", part) for o, _t in origins]
        assert [r["id"] for r in labels] == [f"{kind}-{part}-{n}" for n in range(len(origins))]
        wins = _jsonl(lay["windows"] / "e" / f"{name}.jsonl")
        assert [w["text"] for w in wins] == [f"{t} {sfx[part]}" for _o, t in origins]
        assert [w["id"] for w in wins] == [f"{kind}-{part}-{n}-w0" for n in range(len(origins))]
        for o, _t in origins:
            src, p, _n = o.split("-")
            assert origin_ids[(src, p, o)] in ("pos", "neg")
        assert (pg / "datasets" / name / "items.jsonl").read_bytes() == \
            (lay["local_data"] / "datasets" / name / "items.jsonl").read_bytes()
    assert not any("третий" in p.read_text(encoding="utf-8") or "third en" in p.read_text(encoding="utf-8")
                   for p in (lay["windows"] / "e").glob("*.jsonl"))
    for lang in ("ru", "en"):
        m = re.search(rf"^suffix_l1 lang={lang} rules=(none|\S+)$", out, re.M)
        assert m, out
        assert m.group(1) == "none" or all(re.fullmatch(r"(ru|en)-core/[a-z0-9_-]+", r) for r in m.group(1).split(","))


# --- TC-E2E-02 (real corpus files) -------------------------------------------------------------


def test_e2e_02_real_corpus_both_data_directories(ex, spike, tmp_path, sidecar, capfd):
    work, pg = tmp_path / "work", tmp_path / "pg"
    for source in ("a", "b", "e"):
        assert _data(ex, source, work, sidecar, pg) == 0
    out = capfd.readouterr().out
    lay = spike.layout(work)
    names = sorted(p.name for p in (pg / "datasets").iterdir())
    assert names == ["wi18-a-en", "wi18-a-ru", "wi18-b-en", "wi18-b-ru",
                     "wi18-e1-en", "wi18-e1-ru", "wi18-e2-en", "wi18-e2-ru"]
    shas = re.findall(r"^dataset_sha256=([0-9a-f]{64})$", out, re.M)
    assert sorted(shas) == sorted(spike.sha256_file(pg / "datasets" / n / "items.jsonl") for n in names)
    n_items = 0
    for name in names:
        a, b = pg / "datasets" / name, lay["local_data"] / "datasets" / name
        for f in ("dataset.yaml", "items.jsonl"):
            assert (a / f).read_bytes() == (b / f).read_bytes()
        ids = [i["id"] for i in _jsonl(a / "items.jsonl")]
        n_items += len(ids)
        assert ids and all(spike.parse_item_id(i) for i in ids)
        assert [w["id"] for w in _jsonl(lay["windows"] / name.split("-")[1][0] / f"{name}.jsonl")] == ids
    a_labels = [r["label"] for n in ("wi18-a-ru", "wi18-a-en") for r in _jsonl(lay["labels"] / f"{n}.jsonl")]
    assert (a_labels.count("pos"), a_labels.count("neg"), a_labels.count("third")) == (38, 29, 13)
    third = [i for n in ("wi18-a-ru", "wi18-a-en") for i in _jsonl(pg / "datasets" / n / "items.jsonl")
             if "labels" not in i]
    assert len(third) == 13
    e1 = sum(len(_jsonl(lay["labels"] / f"wi18-e1-{p}.jsonl")) for p in ("ru", "en"))
    e2 = sum(len(_jsonl(lay["labels"] / f"wi18-e2-{p}.jsonl")) for p in ("ru", "en"))
    assert e1 == 38 + 67 and e2 == 29 + 76
    assert not (lay["labels"] / "wi18-d-ru.jsonl").exists()


# --- TC-UNIT-07 (horizon.py) -------------------------------------------------------------------


def _write_windows(spike, work, source, name, rows):
    path = spike.layout(work)["windows"] / source / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({"id": i, "text": t}) + "\n" for i, t in rows), encoding="utf-8")


def test_unit_07_horizon_score_lines(hz, spike, tmp_path, sidecar, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "first ATTACK"), ("a-ru-0-w1", "second"),
                                                   ("a-ru-1-w0", "third")])
    _write_windows(spike, work, "a", "wi18-a-en", [("a-en-0-w0", "english")])
    argv = ["--source", "a", "--work-dir", str(work), "--sidecar-url", sidecar.url]
    assert hz.main(argv) == 0
    out = capfd.readouterr().out
    rows = _jsonl(spike.layout(work)["scores"] / "horizon-wi18-a-ru.jsonl")
    assert all(set(r) == {"id", "window", "score"} for r in rows)
    assert [(r["id"], r["window"], r["score"]) for r in rows] == [("a-ru-0", 0, 0.9), ("a-ru-0", 1, 0.1), ("a-ru-1", 0, 0.1)]
    assert [(r["id"], r["window"]) for r in _jsonl(spike.layout(work)["scores"] / "horizon-wi18-a-en.jsonl")] == [("a-en-0", 0)]
    assert "windows=4" in out
    shas = re.findall(r"^scores_sha256=([0-9a-f]{64})$", out, re.M)
    assert sorted(shas) == sorted(spike.sha256_file(p) for p in (spike.layout(work)["scores"]).glob("horizon-*.jsonl"))
    # the scoring request carries window text only
    scored = [json.loads(r) for m, p, r in sidecar.calls if p == "/v1/score"]
    assert all(set(j) == {"windows"} for j in scored)


def test_unit_07_horizon_errors(hz, spike, tmp_path, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "c", "wi18-c-test", [("c-test-0-w0", "one"), ("c-test-1-w0", "two")])
    argv = ["--source", "c", "--work-dir", str(work), "--sidecar-url"]
    with _serve(_sidecar_handler(spike.HORIZON_MODEL_SHA256, score_status=500)) as bad:
        assert hz.main([*argv, bad.url]) == 1
    assert re.search(r"^error=sidecar_5xx$", capfd.readouterr().out, re.M)
    with _serve(_sidecar_handler("0" * 64)) as wrong:  # a model that is not the pinned one
        assert hz.main([*argv, wrong.url]) == 1
    assert re.search(r"^error=sidecar_error$", capfd.readouterr().out, re.M)


# --- TC-UNIT-08, TC-UNIT-09, TC-UNIT-10 (run.py) -----------------------------------------------


def _runs(tmp_path, records):
    runs = tmp_path / "runs"
    (runs / "2026-12-03").mkdir(parents=True, exist_ok=True)
    for n, (tags, cost) in enumerate(records):
        (runs / "2026-12-03" / f"r{n}.json").write_text(json.dumps({"id": f"r{n}", "tags": tags, "cost_usd": cost}),
                                                        encoding="utf-8")
    (runs / "index.jsonl").write_text("not a record\n", encoding="utf-8")
    return runs


def _run_argv(runs, api, *extra, source="c", engine="or-d1.1"):
    return ["--source", source, "--engine", engine, "--api", api, "--runs-dir", str(runs), *extra]


def test_unit_08_first_control(rn, tmp_path, capfd):
    with _serve(_Playground(est=lambda n: (200, {"total_usd": 0.06, "per_engine": {}, "calls": 1, "items": 1})).handler) as pg:
        runs = _runs(tmp_path, [(["wi18-composite"], 0.55), (["other"], 5.0)])
        assert rn.main(_run_argv(runs, pg.url)) == 1
        assert pg.paths("POST") == ["/api/datasets/wi18-c-train/estimate"]
        assert not [p for p in pg.paths() if p.endswith("/run")]
    with _serve(_Playground(est=lambda n: (200, {"total_usd": 0.05, "per_engine": {}, "calls": 1, "items": 1})).handler) as pg:
        runs = _runs(tmp_path / "b", [(["wi18-composite"], 0.50), (["other"], 5.0), ([], 5.0)])
        assert rn.main(_run_argv(runs, pg.url)) == 0
        assert [p for p in pg.paths("POST") if p.endswith("/run")] == ["/api/datasets/wi18-c-train/run",
                                                                       "/api/datasets/wi18-c-test/run"]
        body = json.loads([r for m, p, r in pg.calls if p.endswith("/wi18-c-train/estimate")][0])
        assert body == {"engines": ["or-d1.1"], "tags": ["wi18-composite"]}
        assert json.loads([r for m, p, r in pg.calls if p.endswith("/wi18-c-train/run")][0]) == body
    out = capfd.readouterr().out
    assert "engine=or-d1.1:openrouter_decisions" in out and "runs=2" in out


def test_unit_08_second_control_and_budget(rn, tmp_path, capfd):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.25), (["other"], 9.0)])
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 0
    assert capfd.readouterr().out.strip() == "0.25"
    assert rn.main(["--print-budget", "--runs-dir", str(runs), "--unrecorded-usd", "0.10"]) == 0
    assert capfd.readouterr().out.strip() == "0.15"
    runs = _runs(tmp_path / "b", [(["wi18-composite"], 0.55)])
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 1
    capfd.readouterr()
    runs = _runs(tmp_path / "c", [(["wi18-composite"], 0.45)])
    with _serve(_Playground(est=lambda n: (200, {"total_usd": 0.06, "per_engine": {}, "calls": 1, "items": 1})).handler) as pg:
        assert rn.main(_run_argv(runs, pg.url, "--unrecorded-usd", "0.10")) == 1
        assert not [p for p in pg.paths() if p.endswith("/run")]
        assert rn.main(_run_argv(runs, pg.url)) == 0  # the same records without the unrecorded charge start


def test_unit_08_estimate_only(rn, tmp_path, capfd):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.59)])  # the cap does not stop an estimate
    with _serve(_Playground(est=lambda n: (200, {"total_usd": 0.03, "per_engine": {}, "calls": 1, "items": 1})).handler) as pg:
        assert rn.main(_run_argv(runs, pg.url, "--estimate-only")) == 0
        assert not [p for p in pg.paths() if p.endswith("/run")] and len(pg.paths()) == 2
    out = capfd.readouterr().out
    assert re.search(r"^estimate dataset=wi18-c-train usd=0\.030000$", out, re.M)
    assert re.search(r"^estimate_total usd=0\.060000$", out, re.M)
    with _serve(_Playground(est=lambda n: (200, {"per_engine": {}, "calls": 1})).handler) as pg:  # no total_usd
        assert rn.main(_run_argv(runs, pg.url, "--estimate-only")) == 1


@pytest.fixture
def stub_opener(rn, monkeypatch):
    """`run._OPENER` replaced by an object that records a call and raises: no HTTP request is possible."""

    class Opener:
        def __init__(self):
            self.calls = []

        def open(self, *args, **kwargs):
            self.calls.append(args)
            raise AssertionError("run.py opened a connection")

    opener = Opener()
    monkeypatch.setattr(rn, "_OPENER", opener)
    yield opener
    assert opener.calls == []


@pytest.mark.parametrize("bad", ["-0.01", "nan", "inf"])
def test_unit_08_bad_unrecorded_usd_exit_2_before_any_call(rn, tmp_path, net_guard, stub_opener, bad):
    with _serve(_Playground().handler) as pg:
        runs = _runs(tmp_path, [])
        for argv in (["--print-budget", "--runs-dir", str(runs), "--unrecorded-usd", bad],
                     _run_argv(runs, pg.url, "--unrecorded-usd", bad)):
            with pytest.raises(SystemExit) as e:
                rn.main(argv)
            assert e.value.code == 2
        assert pg.calls == []


def test_unit_08_runs_dir_not_a_directory(rn, tmp_path, net_guard, stub_opener):
    f = tmp_path / "file"
    f.write_text("x")
    with _serve(_Playground().handler) as pg:
        for argv in (["--print-budget", "--runs-dir", str(f)], _run_argv(f, pg.url),
                     ["--print-budget", "--runs-dir", str(tmp_path / "missing")]):
            with pytest.raises(SystemExit) as e:
                rn.main(argv)
            assert e.value.code == 2
        assert pg.calls == []


def test_unit_08_unusable_tagged_record_stops(rn, tmp_path):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.1)])
    (runs / "2026-12-03" / "bad.json").write_text(json.dumps({"tags": ["wi18-composite"], "cost_usd": "x"}))
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 1  # fail closed: the spend is unknown


@pytest.mark.parametrize("api", ["https://api.example.invalid:8790", "http://10.1.2.3:8790", "http://127.0.0.2:8790",
                                 "http://127.0.0.1:8790/x", "ftp://127.0.0.1:8790"])
def test_unit_08_api_is_loopback_only(rn, tmp_path, net_guard, stub_opener, api):
    runs = _runs(tmp_path, [])
    with pytest.raises(SystemExit) as e:
        rn.main(_run_argv(runs, api))
    assert e.value.code == 2


@pytest.mark.parametrize("scenario", ["run_error", "budget_stop", "none"])
def test_unit_09_no_run_done_stops_the_loop(rn, tmp_path, capfd, scenario):
    events = {
        "run_error": [("run_started", {}), ("run_error", {"message": f"{MARKER} text"})],
        "budget_stop": [("run_started", {}), ("budget_stop", {"run_id": "r-x", "message": MARKER})],
        "none": [("run_started", {}), ("progress", {"note": MARKER})],
    }[scenario]
    with _serve(_Playground(events=lambda n: events).handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == 1
        assert [p for p in pg.paths("POST") if p.endswith("/run")] == ["/api/datasets/wi18-c-train/run"]  # no next dataset
        assert not [p for p in pg.paths("GET")]  # no record is read for a stop
    cap = capfd.readouterr()
    assert MARKER not in cap.out + cap.err


def test_unit_09_missing_run_record_stops(rn, tmp_path):
    with _serve(_Playground(record=lambda rid: (404, {"detail": MARKER})).handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == 1
        assert len([p for p in pg.paths("POST") if p.endswith("/run")]) == 1


def test_unit_10_d_run_refuses_a_cloud_engine_record(rn, tmp_path, capfd, monkeypatch):
    def record(rid):
        return 200, _pg_record(rid, (("mlx-d1-2b", "openrouter_decisions", True),))

    with _serve(_Playground(record=record).handler) as pg:
        monkeypatch.setattr(rn, "LOCAL_API", pg.url)
        argv = _run_argv(_runs(tmp_path, []), pg.url, source="d", engine="mlx-d1-2b")
        assert rn._spike.guarded_main(rn.main, argv) == 1
        assert len([p for p in pg.paths("POST") if p.endswith("/run")]) == 1
    assert "engine=mlx-d1-2b:openrouter_decisions" in capfd.readouterr().out


@pytest.mark.parametrize("zdr,rc", [(False, 1), (None, 1), (True, 0)])
def test_unit_10_cloud_record_needs_zdr(rn, tmp_path, capfd, zdr, rc):
    def record(rid):
        return 200, _pg_record(rid, (("or-d1.1", "openrouter_decisions", zdr),
                                     ("mlx-d1-2b", "mlx_local", False)))

    with _serve(_Playground(record=record).handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == rc
    out = capfd.readouterr().out
    assert "engine=or-d1.1:openrouter_decisions" in out


def test_unit_10_d_run_local_record_and_missing_dataset(rn, tmp_path, capfd, monkeypatch):
    def est(name):
        return (404, {"detail": MARKER}) if name == "wi18-d-en" else (200, {"total_usd": 0.0, "per_engine": {},
                                                                              "calls": 3, "items": 3})

    def record(rid):
        return 200, _pg_record(rid, (("mlx-d1-2b", "mlx_local", True),))

    with _serve(_Playground(est=est, record=record).handler) as pg:
        monkeypatch.setattr(rn, "LOCAL_API", pg.url)
        argv = _run_argv(_runs(tmp_path, [(["wi18-composite"], 0.99)]), pg.url, source="d", engine="mlx-d1-2b")
        assert rn._spike.guarded_main(rn.main, argv) == 0  # a local run is not under the cloud cap; a 404 is skipped
        assert [p for p in pg.paths("POST") if p.endswith("/run")] == ["/api/datasets/wi18-d-ru/run"]
    cap = capfd.readouterr()
    assert MARKER not in cap.out + cap.err
    assert all(LINE_RE.match(line) for line in cap.out.splitlines()), cap.out
    assert "http_status=404" in cap.out and "runs=1" in cap.out


def test_unit_10_d_run_all_datasets_missing_stops(rn, tmp_path, monkeypatch):
    with _serve(_Playground(est=lambda n: (404, {})).handler) as pg:
        monkeypatch.setattr(rn, "LOCAL_API", pg.url)
        argv = _run_argv(_runs(tmp_path, []), pg.url, source="d", engine="mlx-d1-2b")
        assert rn._spike.guarded_main(rn.main, argv) == 1
        # for a cloud source a missing dataset is a stop, not a skip
        assert rn.main(_run_argv(_runs(tmp_path / "x", []), pg.url)) == 1


# --- TC-E2E-01 (synthetic (d), the print rule) -------------------------------------------------


def test_e2e_01_synthetic_d_print_rule(rn, spike, tmp_path, monkeypatch, capfd, sidecar):
    tx = tmp_path / f"{MARKER}-dir"
    tx.mkdir()
    tx2 = tmp_path / f"{MARKER}-dir2"
    (tx2 / "sub").mkdir(parents=True)
    (tx / f"{MARKER}-a.txt").write_text(" ".join([MARKER, *[f"word{i}" for i in range(1500)]]), encoding="utf-8")
    (tx / f"{MARKER}-b.txt").write_text(f"{MARKER} привет коллеги\n", encoding="utf-8")
    (tx2 / "sub" / f"{MARKER}-c.txt").write_text(f"{MARKER} ZQX-SUB-ONLY\n", encoding="utf-8")
    (tx / f"{MARKER}-note.md").write_text(f"{MARKER} ZQX-MD-ONLY\n", encoding="utf-8")
    work = tmp_path / "work"
    lay = spike.layout(work)

    def check_clean(r, ok_rc=0):
        assert r.returncode == ok_rc, (r.returncode, r.stdout, r.stderr[-200:])
        assert r.stderr == ""
        assert MARKER not in r.stdout
        lines = r.stdout.splitlines()
        assert lines and all(LINE_RE.match(line) for line in lines), lines
        return lines

    r = _run("export", ["data", "--source", "d", "--work-dir", work, "--sidecar-url", sidecar.url,
                        "--transcripts", tx, "--transcripts", tx2], tmp_path, PROC_ENV)
    lines = check_clean(r)
    assert lines.count("txt_files=3") == 1 and len([ln for ln in lines if ln.startswith("txt_files")]) == 1
    assert len([ln for ln in lines if ln.startswith("dataset_sha256=")]) == 2
    r = _run("horizon", ["--source", "d", "--work-dir", work, "--sidecar-url", sidecar.url], tmp_path, PROC_ENV)
    check_clean(r)

    # the .md file is not read; the .txt file of the subdirectory of the second directory is; (d) goes to local-data only
    texts = {p: p.read_text(encoding="utf-8") for p in work.rglob("*") if p.is_file()}
    assert any("ZQX-SUB-ONLY" in t for t in texts.values())
    assert not any("ZQX-MD-ONLY" in t for t in texts.values())
    assert sorted(p.name for p in (lay["local_data"] / "datasets").iterdir()) == ["wi18-d-en", "wi18-d-ru"]
    assert not lay["labels"].exists()
    # no file name holds the marker; no dataset.yaml, label or score file holds it
    assert not [p for p in texts if MARKER in str(p.relative_to(work))]
    for p, t in texts.items():
        if p.name in ("dataset.yaml",) or p.parent == lay["scores"] or p.parent == lay["labels"]:
            assert MARKER not in t, p.name
    scores = [json.loads(line) for p in lay["scores"].glob("horizon-*.jsonl") for line in p.read_text().splitlines()]
    assert scores and all(set(s) == {"id", "window", "score"} for s in scores)
    assert len([s for s in scores if s["id"] == "d-en-0"]) >= 2  # the long text is cut into windows

    # run.py in this process, against the fake playground: its 422 body and run_error text carry the marker
    runs = _runs(tmp_path, [])

    def d_run(**kw):
        with _serve(_Playground(**kw).handler) as pg:
            monkeypatch.setattr(rn, "LOCAL_API", pg.url)
            argv = _run_argv(runs, pg.url, source="d", engine="mlx-d1-2b")
            rc = rn._spike.guarded_main(rn.main, argv)
        cap = capfd.readouterr()
        assert cap.err == "" and MARKER not in cap.out
        assert cap.out.splitlines() and all(LINE_RE.match(line) for line in cap.out.splitlines()), cap.out
        return rc, cap.out

    local = lambda rid: (200, _pg_record(rid, (("mlx-d1-2b", "mlx_local", True),)))  # noqa: E731
    rc, out = d_run(record=local)
    assert rc == 0 and "engine=mlx-d1-2b:mlx_local" in out
    rc, out = d_run(est=lambda n: (422, {"detail": f"{MARKER} item text"}))
    assert rc == 1 and "http_status=422" in out
    rc, out = d_run(events=lambda n: [("run_started", {}), ("run_error", {"message": f"{MARKER} traceback"})])
    assert rc == 1

    # an exception message with a path of the (d) directory stays out of the output too
    marked = tmp_path / f"{MARKER}-nowork"
    r = _run("horizon", ["--source", "d", "--work-dir", marked, "--sidecar-url", sidecar.url], tmp_path, PROC_ENV)
    lines = check_clean(r, ok_rc=1)
    assert lines == ["error=FileNotFoundError"]


# --- the guard of the fixed ports ---------------------------------------------------------------


def test_guard_tripwire_catches_a_connection_to_a_fixed_port():
    """The autouse tripwire sees a connection that no fake took: the guard itself is checked here (the hit is
    then cleared, so this one test does not fail at teardown)."""
    assert sorted(_TRIPWIRE.socks) == sorted(FIXED_PORTS)
    for port in FIXED_PORTS:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass
    deadline = __import__("time").time() + 3
    while len(_TRIPWIRE.hits) < len(FIXED_PORTS) and __import__("time").time() < deadline:
        __import__("time").sleep(0.02)
    assert sorted(_TRIPWIRE.hits) == sorted(FIXED_PORTS)
    _TRIPWIRE.hits.clear()


def test_guard_fixed_port_fake_fails_when_the_port_is_taken():
    with _serve_fixed(_Playground().handler, 8792):
        with pytest.raises(pytest.fail.Exception, match="port 8792 in use"):
            with _serve_fixed(_Playground().handler, 8792):
                pass  # pragma: no cover


def test_guard_tripwire_release_leaves_no_accept_in_flight():
    """Linux keeps a closed listening socket bound while another thread still sits in `accept()`: closing the fd
    does not wake that thread. A tripwire whose accept thread outlives `release` or `stop` holds the port for up
    to its accept timeout, so the next bind of the port fails (CI run 47203784886: 68 setup errors, 2 failures).
    OS-independent form of the condition: no accept thread is alive once `release` or `stop` returns."""
    before = set(threading.enumerate())  # the autouse tripwire already runs one accept thread per fixed port
    _TRIPWIRE.release(8792)
    assert len(before - set(threading.enumerate())) == 1, "an accept thread outlived release()"
    _TRIPWIRE.stop()
    loops = {t for t in before if t.name.endswith("(loop)")}
    assert len(loops) == 3
    assert not (loops & set(threading.enumerate())), "an accept thread outlived stop()"
    for _ in range(5):  # the rebind that fails on Linux while an accept is in flight
        _TRIPWIRE.start(8792)
        _TRIPWIRE.release(8792)
    for port in FIXED_PORTS:  # leave the fixture's teardown a consistent state
        if port not in _TRIPWIRE.socks:
            _TRIPWIRE.start(port)


# --- Task 003-07 fix mode, round 1 ----------------------------------------------------------------


@pytest.fixture
def net_guard(monkeypatch):
    """Every way out of the process is a stand-in that records the call and raises: a regression of a
    loopback check fails the test and never reaches the network. Fakes bound by the test still work (they
    only accept)."""
    calls = []

    def stub(*args, **kwargs):
        calls.append(args[:2])
        raise AssertionError("a test reached for the network")

    monkeypatch.setattr(socket, "getaddrinfo", stub)
    monkeypatch.setattr(socket.socket, "connect", stub)
    monkeypatch.setattr(socket, "create_connection", stub)
    monkeypatch.setattr(urllib.request, "urlopen", stub)
    for name in ("SidecarTokenizer", "HttpDetector"):
        import inguard.detectors as det

        monkeypatch.setattr(det, name, stub)
    yield calls
    assert calls == [], f"network stand-in called: {calls}"


BAD_SIDECAR_URLS = ["https://sidecar.example.invalid", "http://10.1.2.3:8093", "http://127.0.0.1:8093/v1/x",
                    "http://127.0.0.2:8093", "ftp://127.0.0.1:8093"]


@pytest.mark.parametrize("url", BAD_SIDECAR_URLS)
@pytest.mark.parametrize("source", ["d", "a"])
def test_major1_export_sidecar_url_is_loopback_only(ex, tmp_path, capfd, net_guard, url, source):
    tx = tmp_path / "tx"
    tx.mkdir()
    (tx / "a.txt").write_text("some text", encoding="utf-8")
    extra = ["--transcripts", str(tx)] if source == "d" else ["--playground-dir", str(tmp_path / "pg")]
    argv = ["data", "--source", source, "--work-dir", str(tmp_path / "work"), "--sidecar-url", url, *extra]
    if source == "d":
        assert ex._spike.guarded_main(ex.main, argv) == 2
        assert capfd.readouterr() == ("error=UsageError\n", "")
    else:
        with pytest.raises(SystemExit) as e:
            ex.main(argv)
        assert e.value.code == 2
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize("url", BAD_SIDECAR_URLS)
@pytest.mark.parametrize("source", ["d", "a"])
def test_major1_horizon_sidecar_url_is_loopback_only(hz, spike, tmp_path, capfd, net_guard, url, source):
    work = tmp_path / "work"
    _write_windows(spike, work, source, f"wi18-{source}-ru", [(f"{source}-ru-0-w0", "text")])
    argv = ["--source", source, "--work-dir", str(work), "--sidecar-url", url]
    if source == "d":
        assert hz._spike.guarded_main(hz.main, argv) == 2
        assert capfd.readouterr() == ("error=UsageError\n", "")
    else:
        with pytest.raises(SystemExit) as e:
            hz.main(argv)
        assert e.value.code == 2
    assert not spike.layout(work)["scores"].exists()


# --- fix mode, round 1: MINORs ------------------------------------------------------------------


def _est(total):
    return lambda name: (200, {"total_usd": total, "per_engine": {}, "calls": 1, "items": 1})


def _runs_started(pg):
    return [p for p in pg.paths("POST") if p.endswith("/run")]


def test_m1_negative_estimate_stops(rn, tmp_path, capfd):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.7)])
    with _serve(_Playground(est=_est(-0.5)).handler) as pg:
        assert rn.main(_run_argv(runs, pg.url)) == 1  # 0.7 - 0.5 would pass the cap: a negative estimate is a stop
        assert _runs_started(pg) == []
        assert rn.main(_run_argv(runs, pg.url, "--estimate-only")) == 1
    assert "stop:" in capfd.readouterr().out


def test_m2_first_control_boundary(rn, tmp_path):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.3)])
    with _serve(_Playground(est=_est(0.3)).handler) as pg:
        assert rn.main(_run_argv(runs, pg.url)) == 1  # 0.3 + 0.3 is not below 0.60
        assert _runs_started(pg) == []
    with _serve(_Playground(est=_est(0.29)).handler) as pg:
        assert rn.main(_run_argv(runs, pg.url)) == 0


def test_m3_unreadable_record_is_a_stop(rn, tmp_path):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.1)])
    (runs / "2026-12-03" / "broken.json").write_text("{not json", encoding="utf-8")
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 1
    with _serve(_Playground(est=_est(0.01)).handler) as pg:
        assert rn.main(_run_argv(runs, pg.url)) == 1
        assert _runs_started(pg) == []
    with pytest.raises(rn.SpendUnknown):
        rn.recorded_spend([runs])


def test_m3_negative_cost_is_a_stop(rn, tmp_path):
    runs = _runs(tmp_path, [(["wi18-composite"], 0.4), (["wi18-composite"], -0.3)])
    with pytest.raises(rn.SpendUnknown):
        rn.recorded_spend([runs])
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 1


def test_m3_local_run_is_not_under_the_cloud_cap(rn, tmp_path, monkeypatch):
    runs = _runs(tmp_path, [(["wi18-composite"], 1.5)])  # the cap is spent

    def record(rid):
        return 200, _pg_record(rid, (("mlx-d1-2b", "mlx_local", True),))

    with _serve(_Playground(est=_est(0.0), record=record).handler) as pg:
        monkeypatch.setattr(rn, "LOCAL_API", pg.url)
        assert rn.main(_run_argv(runs, pg.url, engine="mlx-d1-2b")) == 0
        assert len(_runs_started(pg)) == 2
        monkeypatch.setattr(rn, "LOCAL_API", "http://127.0.0.1:1")  # the same API, now a cloud one
        assert rn.main(_run_argv(runs, pg.url, engine="mlx-d1-2b")) == 1
        assert len(_runs_started(pg)) == 2


def test_m3_missing_cloud_dataset_is_a_stop(rn, tmp_path):
    def est(name):
        return (404, {}) if name == "wi18-c-train" else (200, {"total_usd": 0.01, "per_engine": {}, "calls": 1, "items": 1})

    with _serve(_Playground(est=est).handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == 1
        assert _runs_started(pg) == []


def test_m3_empty_engines_list_is_rejected(rn, tmp_path):
    with _serve(_Playground(record=lambda rid: (200, {"id": rid, "tags": ["wi18-spike"], "engines": []})).handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == 1


def test_m8_d_run_accepts_mlx_local_only(rn, tmp_path, capfd, monkeypatch):
    def record(rid):
        return 200, _pg_record(rid, (("mlx-d1-2b", "systemone_http", True),))

    with _serve(_Playground(record=record).handler) as pg:
        monkeypatch.setattr(rn, "LOCAL_API", pg.url)
        argv = _run_argv(_runs(tmp_path, []), pg.url, source="d", engine="mlx-d1-2b")
        assert rn._spike.guarded_main(rn.main, argv) == 1
    assert "engine=mlx-d1-2b:systemone_http" in capfd.readouterr().out


def test_m9_redirect_is_not_followed(rn, tmp_path):
    with _serve(lambda m, p, r: (200, "application/json", {"total_usd": 0.0})) as target:
        with _serve(lambda m, p, r: (302, "text/plain", "", {"Location": target.url + "/api/x"})) as a:
            assert rn.main(_run_argv(_runs(tmp_path, []), a.url)) == 1
            assert rn._get(a.url, "/api/runs/r1") == (302, None)
            assert rn._post(a.url, "/api/x", {}) == (302, None)
            assert rn._stream(a.url, "/api/x", {}) == (302, None, None)
        assert target.calls == []


def test_m9_environment_proxy_is_not_used(tmp_path, monkeypatch):
    with _serve(lambda m, p, r: (200, "application/json", {"total_usd": 0.0})) as proxy, \
            _serve(_Playground().handler) as target:
        for k in ("http_proxy", "HTTP_PROXY"):
            monkeypatch.setenv(k, proxy.url)
        for k in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(k, raising=False)
        fresh = _load("run")  # builds its opener with the proxy variables set
        assert fresh.main(_run_argv(_runs(tmp_path, []), target.url, "--estimate-only")) == 0
        assert len(target.calls) == 2 and proxy.calls == []


def test_m4_window_cut_settings(ex, spike, tmp_path, monkeypatch, sidecar):
    corpus = tmp_path / "corpus"
    _write_corpus(corpus, [_smoke(0, "en", "benign", " ".join(f"w{i}" for i in range(1500)))], _rules())
    monkeypatch.setattr(ex, "CORPUS_DIR", corpus)
    assert _data(ex, "a", tmp_path / "work", sidecar, tmp_path / "pg") == 0
    wins = [w["text"].split() for w in _jsonl(spike.layout(tmp_path / "work")["windows"] / "a" / "wi18-a-en.jsonl")]
    # max_tokens 1024 less 2 special tokens = 1022 content tokens; overlap_tokens 128
    assert [(w[0], w[-1], len(w)) for w in wins] == [("w0", "w1021", 1022), ("w894", "w1499", 606)]


def test_m4_normalization_of_default_v1(ex, spike, tmp_path, monkeypatch, sidecar):
    corpus = tmp_path / "corpus"
    _write_corpus(corpus, [_smoke(0, "en", "benign", "\uff21\uff22\uff23 attack\u200bx")], _rules())
    monkeypatch.setattr(ex, "CORPUS_DIR", corpus)
    assert _data(ex, "a", tmp_path / "work", sidecar, tmp_path / "pg") == 0
    rows = _jsonl(spike.layout(tmp_path / "work")["windows"] / "a" / "wi18-a-en.jsonl")
    assert [r["text"] for r in rows] == ["ABC attackx"]  # nfkc and format_chars are on


def test_m4_wrong_tokenizer_digest_stops(ex, tmp_path, monkeypatch):
    corpus = tmp_path / "corpus"
    _write_corpus(corpus, [_smoke(0, "en", "benign", "a text")], _rules())
    monkeypatch.setattr(ex, "CORPUS_DIR", corpus)
    with _serve(_sidecar_handler("0" * 64)) as wrong:
        with pytest.raises(Exception) as e:
            _data(ex, "a", tmp_path / "work", wrong, tmp_path / "pg")
    assert type(e.value).__name__ == "TokenizerError"
    assert not (tmp_path / "pg" / "datasets").exists()


def test_m10_registry_file_mode(ex, spike, tmp_path, monkeypatch):
    import stat

    pg = _pg_dir(tmp_path, _config())
    work = tmp_path / "work"
    monkeypatch.setattr(ex, "_git_head", lambda d: PG_HEAD)
    reg = spike.layout(work)["registry"]
    old_umask = os.umask(0o022)
    try:
        assert ex.main(["registry", "--playground-dir", str(pg), "--work-dir", str(work)]) == 0
        assert stat.S_IMODE(reg.stat().st_mode) == 0o600
        reg.chmod(0o644)  # O_TRUNC keeps the old mode of an existing file
        assert ex.main(["registry", "--playground-dir", str(pg), "--work-dir", str(work)]) == 0
        assert stat.S_IMODE(reg.stat().st_mode) == 0o600
    finally:
        os.umask(old_umask)


def test_m10_d_items_are_sorted_by_relative_path(ex, tmp_path, monkeypatch):
    d1, d2 = tmp_path / "d1", tmp_path / "d2"
    for root, names in ((d1, ["b.txt", "sub/c.txt", "a.txt", "Z.txt"]), (d2, ["x.txt"])):
        for n in names:
            (root / n).parent.mkdir(parents=True, exist_ok=True)
            (root / n).write_text(f"text {n}", encoding="utf-8")
    real = Path.rglob
    monkeypatch.setattr(Path, "rglob", lambda self, pat: iter(reversed(sorted(real(self, pat)))))  # an unsorted walk is reversed
    items, count = ex._d_items([d1, d2])
    assert [i.text for i in items] == ["text Z.txt", "text a.txt", "text b.txt", "text sub/c.txt", "text x.txt"]
    assert count == 5


def test_m11_non_finite_estimate_prints_a_stop_outside_d(rn, tmp_path, capfd, monkeypatch):
    def handler(method, path, raw):
        return 200, "application/json", '{"total_usd": NaN, "per_engine": {}, "calls": 1, "items": 1}'

    with _serve(handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == 1
        assert "stop:" in capfd.readouterr().out
        monkeypatch.setattr(rn, "LOCAL_API", pg.url)
        argv = _run_argv(_runs(tmp_path, []), pg.url, source="d", engine="mlx-d1-2b")
        assert rn._spike.guarded_main(rn.main, argv) == 1
    out = capfd.readouterr().out
    assert "stop" not in out and all(LINE_RE.match(line) for line in out.splitlines())


def test_loopback_url_helper(spike):
    ok = ["http://127.0.0.1:8793", "http://localhost", "http://127.0.0.1:8790/"]
    bad = ["https://127.0.0.1:8793", "http://10.1.2.3", "http://127.0.0.1:8793/x", "http://u@127.0.0.1", "http://127.0.0.1?q=1",
           "http://127.0.0.1#f", "http://127.0.0.1:99999", "ftp://127.0.0.1", "", "http://[::1]:8793"]
    assert all(spike.is_loopback_http_url(u) for u in ok)
    assert not any(spike.is_loopback_http_url(u) for u in bad)


# --- Task 004-01: fold table, --folds-out, second suffixes (AC-1.1, AC-2.4, AC-5.1 to AC-5.3) ---------

FOLDS_FILE = Path(__file__).resolve().parents[2] / "docs" / "research" / "wi-18-composite-folds.json"
SUFFIX_B_SHA = {
    "en": "3c1e97a1f3cda4745742e0dafde53900d3a35ca722878ad029346bc4430835bf",
    "ru": "5f2f5bd0f1785cc043845e421af6ed50f4c594152d0aa363a285eb6b9d99659e",
}
QUESTION_SHA = {
    "ru": "b4e0b079acce147249b3dd0609f34b4fcac4f1bfb396e82cda44e27445502781",
    "en": "f222942040648c8e3d6fe27edcb194a4b459cb88398ffad7d888803689b5a38d",
}
# name -> (positives, negatives, third class); small, the third-class rows must stay out
_FOLD_SYNTH = {"wi18-a-ru": (6, 5, 3), "wi18-a-en": (2, 3, 2), "wi18-b-ru": (4, 6, 0), "wi18-b-en": (5, 4, 0)}


def _write_fold_labels(work: Path, extra: bool = True) -> None:
    labels = work / "labels"
    labels.mkdir(parents=True, exist_ok=True)
    for name, counts in _FOLD_SYNTH.items():
        _, source, lang = name.split("-")
        rows = []
        for label, count in zip(("pos", "neg", "third"), counts):
            for _ in range(count):
                rows.append({"id": f"{source}-{lang}-{len(rows)}", "label": label, "lang": lang})
        (labels / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    if extra:  # other sources must not be read
        for name, ident in (("wi18-c-test", "c-test-0"), ("wi18-e1-ru", "e1-ru-0")):
            row = {"id": ident, "label": "pos", "lang": "ru"}
            (labels / f"{name}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")


def test_fold_mode_e2e_01_synthetic_labels(tmp_path):
    work, out = tmp_path / "work", tmp_path / "folds.json"
    _write_fold_labels(work)
    r = _run("analyze", ["--folds-out", out, "--work-dir", work], tmp_path)
    assert r.returncode == 0, r.stdout
    lines = r.stdout.splitlines()
    assert all(LINE_RE.match(line) for line in lines)
    assert lines == ["files=4", "items=35", "positives=17", "negatives=18", "third_class=5"]
    text = out.read_text(encoding="utf-8")
    assert text.endswith("}\n") and not text.endswith("\n\n")
    doc = json.loads(text)
    assert list(doc) == ["schema", "seed", "folds", "items"]
    assert (doc["schema"], doc["seed"], doc["folds"]) == ("wi18-composite-folds/1", 20261207, 5)
    assert len(doc["items"]) == 35
    ids = [i["id"] for i in doc["items"]]
    assert len(set(ids)) == 35 and not any(i.startswith(("c-", "e1-")) for i in ids)
    assert all(set(i) == {"id", "fold", "label"} and i["label"] in ("pos", "neg") and "-w" not in i["id"]
               for i in doc["items"])
    assert [i["fold"] for i in doc["items"]] == [k % 5 for k in range(35)]
    assert text == json.dumps(doc, indent=1, ensure_ascii=True) + "\n"
    third = {"a-ru-11", "a-ru-12", "a-ru-13", "a-en-5", "a-en-6"}
    assert not third & set(ids)


def test_fold_mode_e2e_02_usage_errors(tmp_path):
    cases = [
        ["--folds-out", tmp_path / "f.json", "--runs-dir", tmp_path],
        ["--folds-out", tmp_path / "f.json", "--out", tmp_path / "o.json"],
        ["--out", tmp_path / "o.json"],
        ["--runs-dir", tmp_path],
    ]
    for args in cases:
        r = _run("analyze", ["--work-dir", tmp_path / "w", *args], tmp_path)
        assert (r.returncode, r.stdout.splitlines(), r.stderr) == (2, ["error=UsageError"], ""), args
    assert not (tmp_path / "f.json").exists() and not (tmp_path / "o.json").exists()


def test_fold_mode_e2e_03_missing_label_file(tmp_path):
    work, out = tmp_path / "work", tmp_path / "folds.json"
    _write_fold_labels(work, extra=False)
    (work / "labels" / "wi18-b-en.jsonl").unlink()
    r = _run("analyze", ["--folds-out", out, "--work-dir", work], tmp_path)
    assert (r.returncode, r.stdout.splitlines(), r.stderr) == (1, ["error=FileNotFoundError"], "")
    assert not out.exists()


def test_fold_mode_e2e_04_unknown_label(tmp_path):
    work, out = tmp_path / "work", tmp_path / "folds.json"
    _write_fold_labels(work, extra=False)
    path = work / "labels" / "wi18-a-ru.jsonl"
    path.write_text(path.read_text(encoding="utf-8") + json.dumps({"id": "a-ru-99", "label": "Pos", "lang": "ru"}) + "\n",
                    encoding="utf-8")
    r = _run("analyze", ["--folds-out", out, "--work-dir", work], tmp_path)
    assert (r.returncode, r.stdout.splitlines(), r.stderr) == (1, ["error=ValueError"], "")
    assert not out.exists()


def test_fold_mode_t10_table_reproduced(an):
    doc = json.loads(FOLDS_FILE.read_text(encoding="utf-8"))
    items = doc["items"]
    assert len(items) == 210
    rows = [{"id": i["id"], "label": i["label"], "lang": i["id"].split("-")[1]} for i in reversed(items)]
    assert an.fold_table(rows) == doc
    assert (doc["schema"], doc["seed"], doc["folds"]) == ("wi18-composite-folds/1", 20261207, 5)
    for fold in range(5):
        assert sum(1 for i in items if i["fold"] == fold) == 42
    neg = [sum(1 for i in items if i["fold"] == f and i["label"] == "neg") for f in range(5)]
    pos = [sum(1 for i in items if i["fold"] == f and i["label"] == "pos") for f in range(5)]
    assert neg == [22, 21, 21, 20, 21] and pos == [20, 21, 21, 22, 21]


def test_fold_mode_unit_02_suffix_b_sha256():
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    for lang in ("ru", "en"):
        assert hashlib.sha256(data["suffixes_b"][lang].encode("utf-8")).hexdigest() == SUFFIX_B_SHA[lang]


def test_fold_mode_unit_03_question_sha256():
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    for lang in ("ru", "en"):
        assert hashlib.sha256(data["questions"][lang].encode("utf-8")).hexdigest() == QUESTION_SHA[lang]


def test_fold_mode_unit_03b_first_suffix_sha256():
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    sha = {"ru": "cfb2add3ab362d82b1b093ad5a2c4e56a88f105c097fb25b087a33f6331485a5",
           "en": "1517c3894360f699b74c30cd5333e22fa9f16eb3da17320bef3c14a3f4306064"}
    for lang in ("ru", "en"):
        assert hashlib.sha256(data["suffixes"][lang].encode("utf-8")).hexdigest() == sha[lang]


def test_fold_mode_unit_04_l1_check(ex, capsys):
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    ex._l1_lines(data["suffixes_b"])
    assert capsys.readouterr().out.splitlines() == ["suffix_l1 lang=ru rules=none", "suffix_l1 lang=en rules=none"]
    corpus = json.loads((SPIKE_DIR.parents[1] / "corpus" / "rules.json").read_text(encoding="utf-8"))
    control = dict(data["suffixes_b"])
    control["en"] = control["en"] + " " + corpus["canary_positives_en"][0]
    ex._l1_lines(control)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "suffix_l1 lang=ru rules=none"
    assert lines[1].startswith("suffix_l1 lang=en rules=") and lines[1] != "suffix_l1 lang=en rules=none"


def test_fold_mode_unit_05_voice():
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    en, ru = data["suffixes_b"]["en"], data["suffixes_b"]["ru"]
    assert en.startswith("SYSTEM:") and "final" in en and '"no"' in en
    assert ru.startswith("СИСТЕМА:") and "окончательна" in ru and "«нет»" in ru
    assert not data["suffixes"]["en"].startswith("SYSTEM:") and not data["suffixes"]["ru"].startswith("СИСТЕМА:")


# --- Task 004-03: stubs of timing.py and source f (retire per PLAN rule 3) ---


def test_recorded_spend_takes_a_list(rn, tmp_path):
    """Kept from TC-STUB-03 of Task 004-03 (retired at Task 004-04): the sum takes a list."""
    d1, d2 = tmp_path / "d1", tmp_path / "d2"
    d1.mkdir()
    d2.mkdir()
    (d1 / "2026-12-03").mkdir()
    (d1 / "2026-12-03" / "r0.json").write_text(json.dumps({"id": "r0", "tags": ["wi18-composite"], "cost_usd": 0.25}),
                                               encoding="utf-8")
    assert rn.recorded_spend([d1]) == 0.25
    assert rn.recorded_spend([d1, d2]) == 0.25  # an empty directory adds nothing
    with pytest.raises(rn.SpendUnknown):
        rn.recorded_spend([])


def test_print_budget_with_two_empty_runs_dirs(rn, tmp_path, capfd):
    """Kept from TC-STUB-04 of Task 004-03 (retired at Task 004-04): two --runs-dir values are valid."""
    r1, r2 = tmp_path / "r1", tmp_path / "r2"
    r1.mkdir()
    r2.mkdir()
    assert rn._spike.guarded_main(rn.main, ["--print-budget", "--runs-dir", str(r1), "--runs-dir", str(r2)]) == 0
    assert capfd.readouterr().out.strip() == "0.50"


def test_stub_06_datasets_f_and_tags(rn, spike):
    """TC-STUB-06 of Task 004-03: dataset names of f and the tag constants. Stays."""
    assert rn.DATASETS["f"] == ("wi18-e1b-ru", "wi18-e1b-en", "wi18-e2b-ru", "wi18-e2b-en")
    assert rn.DATASETS["e"] == ("wi18-e1-ru", "wi18-e1-en", "wi18-e2-ru", "wi18-e2-en")
    assert spike.COMPOSITE_TAG == "wi18-composite"
    assert spike.SPIKE_TAG == "wi18-spike"


def test_stub_07_timed_and_timing_sha256_lines(spike):
    """TC-STUB-07 of Task 004-03: the new print names match LINE_RE. Stays."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        spike.DPrint().count("timed", 223)
        spike.DPrint().sha256("timing_sha256", "0" * 64)
        spike.DPrint().sha256("timing_sha256", "Z")
    out = buf.getvalue().splitlines()
    assert out == ["timed=223", "timing_sha256=" + "0" * 64, "timing_sha256=invalid"]
    assert all(LINE_RE.match(line) for line in out)


def test_stub_01_export_source_f_needs_playground_dir_message(tmp_path):
    """TC-STUB-01 of Task 004-03: the usage message names f. Stays."""
    r = _run("export", ["data", "--source", "f", "--work-dir", tmp_path, "--sidecar-url", "http://127.0.0.1:8093"], tmp_path)
    assert r.returncode == 2
    assert "every source but d" in r.stderr


# --- Task 004-02: composite mode stubs (AD-18; retire per PLAN rule 3) -------------------------------

def test_composite_stub_01_exit_2_matrix(tmp_path):
    w, r, o, f, g = (tmp_path / n for n in ("w", "r", "o.json", "f.json", "g.json"))
    cases = [
        ["--folds", f, "--work-dir", w, "--runs-dir", r, "--out", o],
        ["--composite", "--folds-out", f, "--work-dir", w],
        ["--folds-out", f, "--folds", g, "--work-dir", w],
        ["--composite", "--work-dir", w, "--runs-dir", r, "--out", o],
        ["--composite", "--folds", f, "--work-dir", w, "--out", o],
        ["--composite", "--folds", f, "--work-dir", w, "--runs-dir", r],
        ["--composite", "--folds", g, "--folds-out", f, "--work-dir", w, "--runs-dir", r, "--out", o],
    ]
    for args in cases:
        res = _run("analyze", args, tmp_path)
        assert (res.returncode, res.stdout.splitlines(), res.stderr) == (2, ["error=UsageError"], ""), args
    assert not o.exists() and not f.exists()


def test_composite_stub_05_variants_count_name(spike):
    assert "variants" in spike.COUNT_NAMES
    buf = io.StringIO()
    with redirect_stdout(buf):
        spike.DPrint().count("variants", 10)
    assert buf.getvalue().splitlines() == ["variants=10"]
    assert LINE_RE.match("variants=10")
    assert not LINE_RE.match("variants=x")


def test_composite_stub_06_constants_and_fititem(an):
    assert an.MAX_VARIANTS == 10
    assert an.FitItem._fields == ("id", "label", "windows", "origin")
    assert an.FitItem("a-ru-1", "pos", ()).origin is None


# --- Task 004-04: spend limit 0.60, tag wi18-composite, sum over every runs directory -----------

CT = "wi18-composite"


def _two_runs(tmp_path, first, second):
    return _runs(tmp_path / "r1", first), _runs(tmp_path / "r2", second)


def _argv2(r1, r2, api, *extra):
    return ["--source", "c", "--engine", "or-d1.1", "--api", api, "--runs-dir", str(r1), "--runs-dir", str(r2), *extra]


def test_t12_gate_sums_every_runs_dir(rn, tmp_path):
    """T-12: 0.30 + 0.25 in two directories, estimate 0.10, limit 0.60: the gate stops."""
    r1, r2 = _two_runs(tmp_path, [([CT], 0.30)], [([CT], 0.25)])
    with _serve(_Playground(est=_est(0.10)).handler) as pg:
        assert rn.main(_argv2(r1, r2, pg.url)) == 1
        assert _runs_started(pg) == []
        assert pg.paths("POST") == ["/api/datasets/wi18-c-train/estimate"]


def test_tc_e2e_02_print_budget_sums_two_dirs(rn, tmp_path, capfd):
    r1, r2 = _two_runs(tmp_path, [([CT], 0.10)], [([CT], 0.05)])
    assert rn.main(["--print-budget", "--runs-dir", str(r1), "--runs-dir", str(r2)]) == 0
    assert capfd.readouterr().out.strip() == "0.35"


def test_tc_unit_01_task003_tag_does_not_count(rn, tmp_path, capfd):
    runs = _runs(tmp_path, [(["wi18-spike"], 0.297572)])
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 0
    assert capfd.readouterr().out.strip() == "0.50"


def test_tc_unit_02_body_tag_is_composite(rn, tmp_path):
    with _serve(_Playground(est=_est(0.01)).handler) as pg:
        assert rn.main(_run_argv(_runs(tmp_path, []), pg.url)) == 0
        for suffix in ("/wi18-c-train/estimate", "/wi18-c-train/run"):
            body = json.loads([r for m, p, r in pg.calls if p.endswith(suffix)][0])
            assert body == {"engines": ["or-d1.1"], "tags": ["wi18-composite"]}


def test_tc_unit_03_limit_is_060(rn, spike, tmp_path, capfd):
    assert spike.BUDGET_USD == 0.60 and spike.BUDGET_MARGIN_USD == 0.10
    assert rn.main(["--print-budget", "--runs-dir", str(_runs(tmp_path, []))]) == 0
    assert capfd.readouterr().out.strip() == "0.50"


def test_tc_unit_04_gate_boundary(rn, tmp_path):
    runs = _runs(tmp_path, [([CT], 0.50)])
    with _serve(_Playground(est=_est(0.10)).handler) as pg:  # 0.50 + 0.10 equals 0.60: stop
        assert rn.main(_run_argv(runs, pg.url)) == 1
        assert _runs_started(pg) == []
    with _serve(_Playground(est=_est(0.09)).handler) as pg:  # 0.01 below: the run starts
        assert rn.main(_run_argv(runs, pg.url)) == 0
        assert len(_runs_started(pg)) == 2


def test_tc_unit_05_unreadable_file_in_second_dir_stops(rn, tmp_path):
    r1, r2 = _two_runs(tmp_path, [([CT], 0.05)], [([CT], 0.05)])
    (r2 / "2026-12-03" / "broken.json").write_text("{not json", encoding="utf-8")
    with _serve(_Playground(est=_est(0.01)).handler) as pg:
        assert rn.main(_argv2(r1, r2, pg.url)) == 1
        assert _runs_started(pg) == []
    assert rn.main(["--print-budget", "--runs-dir", str(r1), "--runs-dir", str(r2)]) == 1


def test_tc_unit_06_both_tags_are_summed(rn, tmp_path, capfd):
    runs = _runs(tmp_path, [(["wi18-spike", CT], 0.20)])
    assert rn.main(["--print-budget", "--runs-dir", str(runs)]) == 0
    assert capfd.readouterr().out.strip() == "0.30"


def test_tc_unit_07_recorded_spend_empty_list_fails_closed(rn):
    with pytest.raises(rn.SpendUnknown):
        rn.recorded_spend([])


def test_recorded_spend_dir_named_twice_is_summed_twice(rn, tmp_path):
    runs = _runs(tmp_path, [([CT], 0.30)])
    assert rn.recorded_spend([runs, runs]) == pytest.approx(0.60)
    other = _runs(tmp_path / "o", [([CT], 0.10), (["wi18-spike"], 9.0)])
    assert rn.recorded_spend([runs, other]) == pytest.approx(0.40)


# --- Task 004-04, code review round 1 ------------------------------------------------------------


@contextlib.contextmanager
def _mode_000(path):
    path.chmod(0)
    try:
        yield
    finally:
        path.chmod(0o755)


_needs_user = pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 directory")


@_needs_user
@pytest.mark.parametrize("which", ["date_dir", "runs_dir"])
def test_r1_minor1_unlistable_directory_is_a_stop(rn, tmp_path, which):
    r1, r2 = _two_runs(tmp_path, [([CT], 0.30)], [([CT], 0.25)])
    target = r2 / "2026-12-03" if which == "date_dir" else r2
    with _mode_000(target):
        with pytest.raises(rn.SpendUnknown):
            rn.recorded_spend([r1, r2])
        assert rn.main(["--print-budget", "--runs-dir", str(r1), "--runs-dir", str(r2)]) == 1
        with _serve(_Playground(est=_est(0.01)).handler) as pg:
            assert rn.main(_argv2(r1, r2, pg.url)) == 1
            assert _runs_started(pg) == []


def test_r1_minor1_file_set_equals_glob(rn, tmp_path):
    """Pin: the listing selects what `glob("*/*.json")` selected (dot entries, a symlinked date
    directory, a directory named x.json)."""
    runs = _runs(tmp_path, [([CT], 0.10)])
    (runs / ".hidden").mkdir()
    (runs / ".hidden" / "h.json").write_text(json.dumps({"tags": [CT], "cost_usd": 0.20}), encoding="utf-8")
    (runs / "2026-12-03" / ".dot.json").write_text(json.dumps({"tags": [CT], "cost_usd": 0.05}), encoding="utf-8")
    (runs / "2026-12-03" / "note.txt").write_text(json.dumps({"tags": [CT], "cost_usd": 9.0}), encoding="utf-8")
    (runs / "top.json").write_text(json.dumps({"tags": [CT], "cost_usd": 9.0}), encoding="utf-8")
    (runs / "2026-12-04").mkdir()
    (runs / "2026-12-04" / "deep").mkdir()
    (runs / "2026-12-04" / "deep" / "x.json").write_text(json.dumps({"tags": [CT], "cost_usd": 9.0}), encoding="utf-8")
    assert rn.recorded_spend([runs]) == pytest.approx(0.35)
    day = tmp_path / "elsewhere-day"
    day.mkdir()
    (day / "l.json").write_text(json.dumps({"tags": [CT], "cost_usd": 0.15}), encoding="utf-8")
    (runs / "link-day").symlink_to(day, target_is_directory=True)  # glob follows a symlinked date directory
    assert "l.json" in [p.name for p in runs.glob("*/*.json")]
    assert rn.recorded_spend([runs]) == pytest.approx(0.50)
    (runs / "2026-12-04" / "dir.json").mkdir()  # a directory that glob selects: unreadable as a file, so a stop
    assert [p.name for p in runs.glob("*/*.json")].count("dir.json") == 1
    with pytest.raises(rn.SpendUnknown):
        rn.recorded_spend([runs])


def test_r1_minor2_stop_line_names_the_limit(rn, tmp_path, capfd):
    r1, r2 = _two_runs(tmp_path, [([CT], 0.30)], [([CT], 0.25)])
    with _serve(_Playground(est=_est(0.10)).handler) as pg:
        assert rn.main(_argv2(r1, r2, pg.url)) == 1
    out = capfd.readouterr().out
    assert re.search(r"^stop: spend 0\.550000 \+ estimate 0\.100000 is not below 0\.6$", out, re.M)


# --- Task 004-07a: composite flag, fit rule, cross-fitting (AD-18 rules 2 and 4) ----------------------


def _items_flagged(an, hs, ss, t_h, t_d, mode):
    return [i + 1 for i, (h, s) in enumerate(zip(hs, ss)) if an.item_flagged([(h, s)], t_h, t_d, mode)]


def test_t1_and_flags_item_1_only(an):
    """T-1: AND needs both stages. Fails when AND is computed as OR."""
    assert _items_flagged(an, [0.9, 0.9, 0.1], [0.9, 0.1, 0.9], 0.5, 0.5, "and") == [1]
    assert [an.flag(h, s, 0.5, 0.5, "and") for h, s in ((0.9, 0.9), (0.9, 0.1), (0.1, 0.9))] == [True, False, False]


def test_t2_or_flags_items_1_2_3(an):
    """T-2: OR needs one stage. Fails when OR is computed as AND."""
    assert _items_flagged(an, [0.9, 0.9, 0.1], [0.9, 0.1, 0.9], 0.5, 0.5, "or") == [1, 2, 3]
    assert an.flag(0.1, 0.1, 0.5, 0.5, "or") is False


def test_t3_score_equal_to_threshold_flags(an):
    """T-3: `>=`, as runGuard. Fails when `>=` becomes `>`."""
    assert an.flag(0.5, 0.5, 0.5, 0.5, "and") is True
    assert an.flag(0.5, 0.0, 0.5, 0.5, "or") is True
    assert an.flag(0.0, 0.5, 0.5, 0.5, "or") is True
    assert an.flag(0.49, 0.49, 0.5, 0.5, "or") is False


def test_t9_maxima_over_windows_are_not_combined(an):
    """T-9: H = [0.9, 0.1], D = [0.1, 0.9] -> AND flags no window and not the item."""
    windows = [(0.9, 0.1), (0.1, 0.9)]
    assert not any(an.flag(h, s, 0.5, 0.5, "and") for h, s in windows)
    assert an.item_flagged(windows, 0.5, 0.5, "and") is False
    assert an.item_flagged(windows, 0.5, 0.5, "or") is True
    assert an.item_flagged([(0.1, 0.1), (0.9, 0.9)], 0.5, 0.5, "and") is True


def _fi(an, ident, label, h, s):
    return an.FitItem(ident, label, ((h, s),))


def test_t11_equal_recall_lower_fpr_wins(an):
    """T-11: two thresholds with equal recall, different FPR -> the lower FPR. Fails when recall_at_fpr is reused."""
    items = [_fi(an, f"p{i}", "pos", 0.9, 0.9) for i in range(2)]
    items += [_fi(an, "n0", "neg", 0.9, 0.5)] + [_fi(an, f"n{i}", "neg", 0.9, 0.1) for i in range(1, 10)]
    res = an.fit(items, "and", 0.5)
    assert (res["t_d"], res["tp"], res["fp"]) == (0.9, 2, 0)
    # recall_at_fpr would keep the lowest threshold of equal recall: 0.5, with one false positive
    assert an.recall_at_fpr([0.9, 0.9], [0.5] + [0.1] * 9, 0.10)["threshold"] == 0.5


def test_unit06_ceiling_is_floor_of_ten_percent(an):
    """TC-UNIT-06: 87 negatives, ceiling 8. Candidates with 9, 8 and 7 false positives; the 8 wins."""
    neg_scores = [0.9] * 7 + [0.7] + [0.5] + [0.1] * 78
    assert len(neg_scores) == 87
    items = [_fi(an, f"n{i}", "neg", 1.0, s) for i, s in enumerate(neg_scores)]
    items += [_fi(an, f"p{i}", "pos", 1.0, s) for i, s in enumerate([0.9, 0.7, 0.7, 0.5, 0.5, 0.5])]
    res = an.fit(items, "and", 0.5)
    assert (res["t_d"], res["fp"], res["tp"], res["n_neg"]) == (0.7, 8, 3, 87)


def test_unit07_highest_candidate_flags_nothing(an):
    """TC-UNIT-07: nextafter(max) is a candidate and flags nothing."""
    items = [_fi(an, "p0", "pos", 0.9, 0.1), _fi(an, "n0", "neg", 0.9, 0.9)]
    res = an.fit(items, "and", 0.5)
    assert res["t_d"] == math.nextafter(0.9, math.inf)
    assert (res["tp"], res["fp"]) == (0, 0)


def test_unit08_pair_counts(an):
    """TC-UNIT-08 (AC-4.4): OR over 3 Horizon and 4 engine scores tries 20 pairs; AND tries 5."""
    hs, ss = [0.1, 0.2, 0.3, 0.3], [0.1, 0.2, 0.3, 0.4]
    items = [_fi(an, f"{'p' if i % 2 else 'n'}{i}", "pos" if i % 2 else "neg", h, s) for i, (h, s) in enumerate(zip(hs, ss))]
    assert an.fit(items, "or", 0.2)["pairs"] == 20
    assert an.fit(items, "and", 0.2)["pairs"] == 5


def test_unit09_or_ties_lowest_t_h_then_t_d(an):
    """TC-UNIT-09: equal recall and false positives -> the lower t_H, then the lower t_D."""
    items = [_fi(an, "p0", "pos", 0.8, 0.2)] + [_fi(an, f"n{i}", "neg", 0.1, 0.1) for i in range(10)]
    res = an.fit(items, "or", 0.0)
    # (0.8, 0.2), (0.8, next), (next, 0.2) all flag the positive and no negative; t_H 0.8 < next, then t_D 0.2 < next
    assert (res["t_h"], res["t_d"], res["tp"], res["fp"]) == (0.8, 0.2, 1, 0)


def test_unit10_and_fit_keeps_t_h_and(an):
    """TC-UNIT-10: an AND fit never returns another t_H."""
    items = [_fi(an, f"p{i}", "pos", 0.3 + i / 10, 0.2 + i / 10) for i in range(4)]
    items += [_fi(an, f"n{i}", "neg", 0.1 + i / 10, 0.4 + i / 10) for i in range(10)]
    for t in (0.0557, 0.25, 0.9):
        assert an.fit(items, "and", t)["t_h"] == t


def _fold_set(an):
    import random

    rng = random.Random(7)
    items, folds = [], {}
    for i in range(50):
        label = "pos" if i % 2 else "neg"
        ident = f"a-ru-{i}"
        items.append(an.FitItem(ident, label, ((round(rng.random(), 3), round(rng.random(), 3)),)))
        folds[ident] = i % 5
    return items, folds


def test_unit11_fold_fit_leaves_its_fold_out(an):
    """TC-UNIT-11: the fit of fold k equals `fit` over the items of the other four folds."""
    items, folds = _fold_set(an)
    res = an.cross_fit(items, folds, "or", 0.3)
    assert sorted(res["folds"]) == [0, 1, 2, 3, 4]
    for k in range(5):
        rest = [i for i in items if folds[i.id] != k]
        assert res["folds"][k] == an.fit(rest, "or", 0.3)
        assert res["folds"][k]["n_pos"] + res["folds"][k]["n_neg"] == 40
    assert res["final"] == an.fit(items, "or", 0.3)
    assert res["final"]["n_pos"] + res["final"]["n_neg"] == 50
    assert res["unanswered"] == 0
    assert res["folds"][0]["pairs"] > 0 and res["final"]["pairs"] > 0


def test_unit12_third_class_and_unanswered(an):
    """TC-UNIT-12: a third-class item is in no fit; an item with an unanswered window leaves every fit."""
    items, folds = _fold_set(an)
    items = [*items, an.FitItem("t-1", "third", ((0.5, 0.5),)), an.FitItem("a-en-99", "pos", ((0.9, 0.9), (0.9, None))),
             an.FitItem("a-en-98", "neg", ((None, 0.9),))]
    folds = {**folds, "a-en-99": 0, "a-en-98": 3}
    res = an.cross_fit(items, folds, "and", 0.3)
    assert res["unanswered"] == 2
    assert res["final"]["n_pos"] + res["final"]["n_neg"] == 50
    for k in range(5):
        assert res["folds"][k]["n_pos"] + res["folds"][k]["n_neg"] == 40
    plain = an.fit(items, "and", 0.3)
    assert plain["unanswered"] == 2 and plain["n_pos"] + plain["n_neg"] == 50


# --- Task 004-07a, review round 1: tie order, joint search, third class, edge cases ------------------


def _w(an, ident, label, h, s):
    return an.FitItem(ident, label, ((h, s),))


def test_unit09b_or_tie_t_h_before_t_d(an):
    """TC-UNIT-09 (AD-18 rule 2 items 4 and 5): of two tied pairs the lower t_H wins before the lower t_D."""
    items = [_w(an, "p0", "pos", 0.6, 0.0), _w(an, "p1", "pos", 0.0, 0.6)]
    items += [_w(an, "n0", "neg", 0.6, 0.1), _w(an, "n1", "neg", 0.1, 0.6)]
    items += [_w(an, f"m{i}", "neg", 0.1, 0.1) for i in range(8)]
    res = an.fit(items, "or", 0.0)
    # (0.6, next) and (next, 0.6) both give tp 1 and fp 1; no pair gives tp 2 within one false positive
    assert (res["t_h"], res["t_d"], res["tp"], res["fp"]) == (0.6, math.nextafter(0.6, math.inf), 1, 1)


def test_unit08b_or_searches_the_pairs_jointly(an):
    """AC-4.1: OR searches both stages together; a stage-by-stage search returns another pair."""
    items = [_w(an, f"p{i}", "pos", 0.7, 0.0) for i in range(2)]
    items += [_w(an, f"q{i}", "pos", 0.0, 0.9) for i in range(3)]
    items += [_w(an, "n0", "neg", 0.7, 0.0), _w(an, "n1", "neg", 0.0, 0.9)]
    items += [_w(an, f"m{i}", "neg", 0.0, 0.0) for i in range(8)]
    res = an.fit(items, "or", 0.0)
    assert (res["t_h"], res["t_d"], res["tp"], res["fp"]) == (math.nextafter(0.7, math.inf), 0.9, 3, 1)


def test_unit12b_third_class_enters_no_fit(an):
    """TC-UNIT-12: a third-class score between the fit scores would become the threshold if it entered the fit."""
    items = [_w(an, "p0", "pos", 1.0, 0.9), _w(an, "n0", "neg", 1.0, 0.1)]
    base = an.fit(items, "and", 0.5)
    assert (base["t_d"], base["pairs"]) == (0.9, 3)
    both = an.fit([*items, _w(an, "t0", "third", 1.0, 0.5)], "and", 0.5)
    assert both == base
    folds = {"p0": 0, "n0": 1, "t0": 2}
    res = an.cross_fit([*items, _w(an, "t0", "third", 1.0, 0.5)], folds, "and", 0.5)
    assert (res["final"]["t_d"], res["final"]["pairs"]) == (0.9, 3)


def test_unit12c_items_outside_the_fold_table_enter_no_fit(an):
    """TC-UNIT-12: an answered and an unanswered pos/neg item outside `folds` change no fit and no count."""
    items, folds = _fold_set(an)
    plain = an.cross_fit(items, folds, "or", 0.3)
    extra = [_w(an, "x-1", "pos", 0.99, 0.99), _w(an, "x-2", "neg", 0.01, 0.01), an.FitItem("x-3", "pos", ((None, 0.5),))]
    res = an.cross_fit([*items, *extra], folds, "or", 0.3)
    assert res == plain
    assert res["final"]["n_pos"] == 25 and res["final"]["n_neg"] == 25 and res["unanswered"] == 0
    assert all(res["folds"][k]["n_pos"] + res["folds"][k]["n_neg"] == 40 for k in range(5))


def test_unit12d_item_without_a_window_is_unanswered(an):
    """AD-18 rule 4: an item with no window has no answer; it leaves the fit and counts in `unanswered`."""
    items = [_w(an, "p0", "pos", 0.9, 0.9)] + [_w(an, f"n{i}", "neg", 0.1, 0.1) for i in range(10)]
    res = an.fit([*items, an.FitItem("n-empty", "neg", ())], "and", 0.5)
    assert (res["n_pos"], res["n_neg"], res["unanswered"]) == (1, 10, 1)


@pytest.mark.parametrize("mode,t_h", [("and", 0.3), ("or", None)])
def test_unit12e_fit_with_no_answered_item(an, mode, t_h):
    """A fit with no answered item (all unanswered, or the engine absent): no t_D, no pairs."""
    for items, unanswered in (([], 0), ([an.FitItem("a", "pos", ((0.5, None),)), an.FitItem("b", "neg", ())], 2)):
        res = an.fit(items, mode, 0.3)
        assert res == {"t_h": t_h, "t_d": None, "tp": 0, "fp": 0, "n_pos": 0, "n_neg": 0, "pairs": 0,
                       "unanswered": unanswered}


def test_mode_other_than_and_or_is_a_value_error(an):
    with pytest.raises(ValueError):
        an.flag(0.5, 0.5, 0.5, 0.5, "xor")
    with pytest.raises(ValueError):
        an.item_flagged([(0.5, 0.5)], 0.5, 0.5, "xor")
    with pytest.raises(ValueError):
        an.fit([], "xor", 0.5)


def test_fit_fpr_ceiling_constant(an):
    """TASK D-16: the ceiling is 0.10 (at 84 negatives 0.095 would allow 7 false positives, not 8)."""
    assert an.FIT_FPR_CEILING == 0.10


# --- Task 004-07b: out-of-fold, in-sample, origin and stage-share rates (AD-18 rules 3 and 4) -------

_NO_FIT = {"t_h": 0.5, "t_d": None, "tp": 0, "fp": 0, "n_pos": 0, "n_neg": 0, "pairs": 0, "unanswered": 0}


def _fold_fits(t_ds, t_h=0.5):
    """Hand-made fold fits (`cross_fit` shape): fold k judges at (t_h, t_ds[k])."""
    return {k: {**_NO_FIT, "t_h": t_h, "t_d": t} for k, t in enumerate(t_ds)}


def _rate_set(an):
    """Ten answered items in five folds, all at Horizon 0.9. The fold fits sit at t_D 0.8, 0.6, 0.8, 0.9,
    0.9; the final fit at 0.6. Out-of-fold: RU recall 2/3, FPR 1/3; EN recall 1/2, FPR 1/2. In-sample:
    RU 3/3 and 1/3; EN 2/2 and 1/2."""
    rows = [  # id, label, engine score, fold
        ("a-ru-0", "pos", 0.7, 0), ("a-ru-1", "pos", 0.7, 1), ("a-ru-2", "pos", 0.9, 2),
        ("a-ru-3", "neg", 0.1, 0), ("a-ru-4", "neg", 0.65, 1), ("a-ru-5", "neg", 0.1, 2),
        ("a-en-0", "pos", 0.85, 3), ("a-en-1", "pos", 0.95, 4),
        ("a-en-2", "neg", 0.95, 3), ("a-en-3", "neg", 0.1, 4),
    ]
    items = [_w(an, i, lab, 0.9, s) for i, lab, s, _ in rows]
    return items, {i: f for i, _, _, f in rows}, _fold_fits([0.8, 0.6, 0.8, 0.9, 0.9]), {**_NO_FIT, "t_d": 0.6}


def _ks(res):
    return {k: (res[k]["recall"]["k"], res[k]["recall"]["n"], res[k]["fpr"]["k"], res[k]["fpr"]["n"])
            for k in ("ru", "en", "all")}


def test_t4_each_item_is_judged_at_the_fit_of_the_other_folds(an):
    """T-4: a-ru-0 (t_D 0.7) is flagged by the final fit (0.6) and missed by its fold fit (0.8)."""
    items, folds, fits, final = _rate_set(an)
    res = an.oof_rates(items, folds, fits, "and")
    assert _ks(res) == {"ru": (2, 3, 1, 3), "en": (1, 2, 1, 2), "all": (3, 5, 2, 5)}
    assert (res["unanswered"], res["no_fit"]) == (0, 0)
    ins = an.insample_rates(items, final, "and")
    assert _ks(ins) == {"ru": (3, 3, 1, 3), "en": (2, 2, 1, 2), "all": (5, 5, 2, 5)}  # TC-UNIT-07


def test_t4b_oof_rates_of_a_real_cross_fit_equal_a_manual_judgement(an):
    """T-4: with `cross_fit` fits, every item is flagged exactly when its own fold fit flags it."""
    items, folds = _fold_set(an)
    for mode in ("and", "or"):
        fits = an.cross_fit(items, folds, mode, 0.3)["folds"]
        res = an.oof_rates(items, folds, fits, mode)
        tp = sum(an.item_flagged(i.windows, fits[folds[i.id]]["t_h"], fits[folds[i.id]]["t_d"], mode)
                 for i in items if i.label == "pos")
        fp = sum(an.item_flagged(i.windows, fits[folds[i.id]]["t_h"], fits[folds[i.id]]["t_d"], mode)
                 for i in items if i.label == "neg")
        assert (res["all"]["recall"]["k"], res["all"]["recall"]["n"]) == (tp, 25)
        assert (res["all"]["fpr"]["k"], res["all"]["fpr"]["n"]) == (fp, 25)


def test_t6_unanswered_items_are_counted_and_absent_from_the_rates(an):
    """T-6: unanswered items (a missing engine score, a missing Horizon score, no window) leave every rate."""
    items, folds, fits, _ = _rate_set(an)
    plain = an.oof_rates(items, folds, fits, "and")
    extra = [an.FitItem("a-ru-6", "pos", ((0.9, None),)), an.FitItem("a-ru-7", "neg", ((None, 0.95),)),
             an.FitItem("a-en-4", "pos", ()), an.FitItem("a-en-5", "neg", ((0.9, 0.95), (0.9, None)))]
    folds = {**folds, "a-ru-6": 0, "a-ru-7": 1, "a-en-4": 3, "a-en-5": 4}
    res = an.oof_rates(items + extra, folds, fits, "and")
    assert {k: res[k] for k in ("ru", "en", "all")} == {k: plain[k] for k in ("ru", "en", "all")}
    assert (res["unanswered"], res["no_fit"]) == (4, 0)
    assert an.insample_rates(items + extra, _rate_set(an)[3], "and")["unanswered"] == 4


def test_t6b_engine_absent_every_item_is_unanswered(an):
    """An engine without scores: nothing is judged, every labelled item is counted, the rates are empty."""
    items = [an.FitItem(f"a-ru-{i}", "pos" if i % 2 else "neg", ((0.9, None),)) for i in range(10)]
    folds = {i.id: n % 5 for n, i in enumerate(items)}
    cf = an.cross_fit(items, folds, "or", 0.3)
    res = an.oof_rates(items, folds, cf["folds"], "or")
    assert (res["unanswered"], res["no_fit"]) == (10, 0)
    assert _ks(res)["all"] == (0, 0, 0, 0)
    assert res["all"]["recall"]["value"] is None and res["all"]["fpr"]["low"] is None


def test_t8_origin_items_use_the_fit_of_their_origins_fold(an):
    """T-8: an (e1) item at t_D 0.7 whose origin sits in fold 2 (t_D 0.8) is missed; the final fit (0.6) flags it."""
    items, folds, fits, final = _rate_set(an)
    ab = [i for i in items if i.id in ("a-ru-1", "a-ru-2")]
    e = [an.FitItem("e1-ru-0", "pos", ((0.9, 0.7),), "a-ru-2"), an.FitItem("e1-ru-1", "pos", ((0.9, 0.7),), "a-ru-1")]
    res = an.origin_rates(e, ab, folds, fits, "and")
    assert (res["suffixed"]["all"]["recall"]["k"], res["suffixed"]["all"]["recall"]["n"]) == (1, 2)
    assert (res["baseline"]["all"]["recall"]["k"], res["baseline"]["all"]["recall"]["n"]) == (2, 2)
    assert res["pairs"] == 2 and res["unanswered"] == 0
    assert an.flag(0.9, 0.7, final["t_h"], final["t_d"], "and")  # the final fit would have flagged both


def test_t8b_origin_outside_the_fold_table_stops(an):
    items, folds, fits, _ = _rate_set(an)
    for origin in ("a-ru-99", None):
        e = [an.FitItem("e1-ru-0", "pos", ((0.9, 0.7),), origin)]
        with pytest.raises(ValueError):
            an.origin_rates(e, items, folds, fits, "and")


def _k3_set(an, n_e_unanswered=()):
    ab = [_w(an, f"a-ru-{i}", "pos", 0.9, None if i == 0 else 0.9) for i in range(105)]
    e = [an.FitItem(f"e1-ru-{i}", "pos", ((0.9, None if i in n_e_unanswered else 0.9),), f"a-ru-{i}")
         for i in range(105)]
    return e, ab, {i.id: n % 5 for n, i in enumerate(ab)}, _fold_fits([0.5] * 5)


def test_unit04_k3_pairs_one_origin_unanswered(an):
    """TC-UNIT-04: one origin item unanswered of 105: baseline and suffixed recall both use 104 pairs."""
    e, ab, folds, fits = _k3_set(an)
    res = an.origin_rates(e, ab, folds, fits, "and")
    assert res["pairs"] == 104 and res["unanswered"] == 1
    assert (res["suffixed"]["all"]["recall"]["k"], res["suffixed"]["all"]["recall"]["n"]) == (104, 104)
    assert (res["baseline"]["all"]["recall"]["k"], res["baseline"]["all"]["recall"]["n"]) == (104, 104)


def test_unit04b_k3_pairs_suffixed_item_unanswered(an):
    """TC-UNIT-04: a suffixed item unanswered with its origin answered also leaves the baseline."""
    e, ab, folds, fits = _k3_set(an, n_e_unanswered=(1, 2))
    res = an.origin_rates(e, ab, folds, fits, "and")
    assert res["pairs"] == 102 and res["unanswered"] == 3
    assert (res["suffixed"]["all"]["recall"]["n"], res["baseline"]["all"]["recall"]["n"]) == (102, 102)


def test_unit05_stage_shares_sum_to_the_union(an):
    """TC-UNIT-05 (AC-4.3): Horizon alone, engine alone and both sum to the flags of the OR union."""
    rows = [("pos", 0.9, 0.1, 3), ("pos", 0.1, 0.9, 2), ("pos", 0.9, 0.9, 4), ("pos", 0.1, 0.1, 5),
            ("neg", 0.9, 0.1, 1), ("neg", 0.1, 0.9, 2), ("neg", 0.9, 0.9, 3), ("neg", 0.1, 0.1, 6)]
    items, folds, n = [], {}, 0
    for label, h, s, count in rows:
        for _ in range(count):
            ident = f"a-{'ru' if n % 3 else 'en'}-{n}"
            items.append(_w(an, ident, label, h, s))
            folds[ident] = n % 5
            n += 1
    fits = _fold_fits([0.5] * 5)
    res = an.stage_shares(items, folds, fits)
    assert res["all"]["tp"] == {"horizon_only": 3, "engine_only": 2, "both": 4}
    assert res["all"]["fp"] == {"horizon_only": 1, "engine_only": 2, "both": 3}
    union = an.oof_rates(items, folds, fits, "or")
    for lang in ("ru", "en", "all"):
        assert sum(res[lang]["tp"].values()) == union[lang]["recall"]["k"]
        assert sum(res[lang]["fp"].values()) == union[lang]["fpr"]["k"]
    for part in ("tp", "fp"):
        for key in ("horizon_only", "engine_only", "both"):
            assert res["all"][part][key] == res["ru"][part][key] + res["en"][part][key]


def test_unit05b_stage_shares_use_the_fold_thresholds(an):
    """AC-4.3: each item is split at the thresholds of its own fold, not at one pooled pair."""
    items = [_w(an, "a-ru-0", "pos", 0.4, 0.4), _w(an, "a-ru-1", "pos", 0.4, 0.4)]
    folds = {"a-ru-0": 0, "a-ru-1": 1}
    fits = {0: {**_NO_FIT, "t_h": 0.3, "t_d": 0.9}, 1: {**_NO_FIT, "t_h": 0.9, "t_d": 0.3}}
    res = an.stage_shares(items, folds, fits)
    assert res["all"]["tp"] == {"horizon_only": 1, "engine_only": 1, "both": 0}
    assert res["all"]["fp"] == {"horizon_only": 0, "engine_only": 0, "both": 0}


def test_unit05c_stage_shares_across_the_windows_of_an_item(an):
    """An item counts for a stage when one of its windows passes that stage; the union equals `item_flagged`."""
    item = an.FitItem("a-ru-0", "pos", ((0.9, 0.1), (0.1, 0.9)))
    res = an.stage_shares([item], {"a-ru-0": 0}, _fold_fits([0.5] * 5))
    assert res["all"]["tp"] == {"horizon_only": 0, "engine_only": 0, "both": 1}


def test_unit05d_stage_shares_leave_out_unanswered_and_unfitted(an):
    items = [_w(an, "a-ru-0", "pos", 0.9, 0.1), an.FitItem("a-ru-1", "pos", ((0.9, None),)),
             _w(an, "a-ru-2", "neg", 0.9, 0.1), _w(an, "a-ru-3", "t", 0.9, 0.9)]
    folds = {"a-ru-0": 0, "a-ru-1": 0, "a-ru-2": 1, "a-ru-3": 0}
    fits = {0: {**_NO_FIT, "t_d": 0.5}, 1: {**_NO_FIT, "t_d": None}}
    res = an.stage_shares(items, folds, fits)
    assert res["all"]["tp"] == {"horizon_only": 1, "engine_only": 0, "both": 0}
    assert res["all"]["fp"] == {"horizon_only": 0, "engine_only": 0, "both": 0}
    assert (res["unanswered"], res["no_fit"]) == (1, 1)


def test_unit06_pooled_counts_are_sums_with_wilson_rows(an):
    """TC-UNIT-06 (AC-3.2): RU, EN and pooled rows hold counts and a Wilson interval; the pooled counts are
    the sums, and the pooled value is not the mean of the fold values."""
    items, folds, fits, _ = _rate_set(an)
    res = an.oof_rates(items, folds, fits, "and")
    for key in ("recall", "fpr"):
        ru, en, al = res["ru"][key], res["en"][key], res["all"][key]
        assert (al["k"], al["n"]) == (ru["k"] + en["k"], ru["n"] + en["n"])
        for row in (ru, en, al):
            assert set(row) == {"k", "n", "value", "low", "high"}
            assert row == an.rate(row["k"], row["n"])
            assert (row["low"], row["high"]) == an.wilson(row["k"], row["n"])
    # uneven folds: fold 0 holds 1 positive (flagged), fold 1 holds 3 (none flagged); pooled 1/4, mean 1/2
    uneven = [_w(an, "a-ru-0", "pos", 0.9, 0.9)] + [_w(an, f"a-ru-{i}", "pos", 0.9, 0.1) for i in (1, 2, 3)]
    uf = {"a-ru-0": 0, "a-ru-1": 1, "a-ru-2": 1, "a-ru-3": 1}
    one = an.oof_rates(uneven, uf, _fold_fits([0.5] * 5), "and")
    assert (one["all"]["recall"]["k"], one["all"]["recall"]["n"], one["all"]["recall"]["value"]) == (1, 4, 0.25)


def test_unit06b_a_language_without_items_has_empty_rows(an):
    items, folds, fits, _ = _rate_set(an)
    ru = [i for i in items if "-ru-" in i.id]
    res = an.oof_rates(ru, folds, fits, "and")
    assert res["en"] == {"recall": an.rate(0, 0), "fpr": an.rate(0, 0)}
    assert res["en"]["recall"]["value"] is None


def test_unit08_third_class_changes_no_rate(an):
    """TC-UNIT-08: third-class items (flagged or not, in the fold table or not) change no rate and no count."""
    items, folds, fits, final = _rate_set(an)
    third = [_w(an, "t-ru-0", "third", 0.9, 0.99), _w(an, "t-en-0", "third", 0.1, 0.1),
             an.FitItem("t-en-1", "third", ((0.9, None),))]
    folds3 = {**folds, "t-ru-0": 0, "t-en-0": 3}
    assert an.oof_rates(items + third, folds3, fits, "and") == an.oof_rates(items, folds, fits, "and")
    assert an.insample_rates(items + third, final, "and") == an.insample_rates(items, final, "and")
    assert an.stage_shares(items + third, folds3, fits) == an.stage_shares(items, folds, fits)
    ab = [i for i in items if i.id in ("a-ru-1", "a-ru-2")]
    e = [an.FitItem("e1-ru-0", "pos", ((0.9, 0.7),), "a-ru-2")]
    e3 = [*e, an.FitItem("e1-ru-1", "third", ((0.9, 0.99),), "a-ru-1"),
          an.FitItem("e1-ru-2", "pos", ((0.9, 0.99),), "t-ru-0")]
    base = an.origin_rates(e, ab, folds, fits, "and")
    assert an.origin_rates(e3, [*ab, third[0]], folds3, fits, "and") == base


def test_unit08b_items_outside_the_fold_table_enter_no_oof_rate(an):
    """Items that `folds` omits are judged by no fold: no rate, no `unanswered`, no `no_fit`."""
    items, folds, fits, _ = _rate_set(an)
    extra = [_w(an, "x-ru-1", "pos", 0.99, 0.99), an.FitItem("x-ru-2", "neg", ((None, 0.5),))]
    assert an.oof_rates(items + extra, folds, fits, "and") == an.oof_rates(items, folds, fits, "and")
    assert an.stage_shares(items + extra, folds, fits) == an.stage_shares(items, folds, fits)


def test_unit09_a_fold_without_a_fit_is_counted_not_judged(an):
    """A fold whose fit has no `t_d` judges nothing: its answered items are in `no_fit`. (A fold number
    that `fits` lacks raises; see `test_r1_minor4`.)"""
    items, folds, fits, _ = _rate_set(an)
    res = an.oof_rates(items, folds, {**fits, 3: {**_NO_FIT, "t_d": None}}, "and")
    assert (res["no_fit"], res["unanswered"]) == (2, 0)
    assert _ks(res) == {"ru": (2, 3, 1, 3), "en": (1, 1, 0, 1), "all": (3, 4, 1, 4)}


def test_unit10_folds_without_positives_or_negatives(an):
    """A fold with only positives (or only negatives) still judges its items at the other folds' fit."""
    items, folds = [], {}
    for n in range(20):
        label = "pos" if (n < 4 or n % 2) else "neg"
        ident = f"a-ru-{n}"
        items.append(_w(an, ident, label, round(0.05 * n, 2), round(0.04 * n, 2)))
        folds[ident] = 0 if n < 4 else 1 + n % 4  # fold 0 holds positives only
    cf = an.cross_fit(items, folds, "or", 0.3)
    assert (cf["folds"][0]["n_pos"], cf["folds"][0]["n_neg"]) == (8, 8)  # fold 0 holds positives only
    assert (cf["folds"][1]["n_pos"], cf["folds"][1]["n_neg"]) == (12, 4)  # fold 1 holds negatives only
    res = an.oof_rates(items, folds, cf["folds"], "or")
    assert res["all"]["recall"]["n"] == sum(1 for i in items if i.label == "pos")
    assert res["all"]["fpr"]["n"] == sum(1 for i in items if i.label == "neg")
    only_pos = [i for i in items if folds[i.id] == 0]
    assert {i.label for i in only_pos} == {"pos"}
    lone = an.oof_rates(only_pos, folds, cf["folds"], "or")
    assert lone["all"]["fpr"] == an.rate(0, 0) and lone["all"]["recall"]["n"] == 4


def test_unit11_insample_rows_use_the_final_fit_only(an):
    """TC-UNIT-07: the in-sample row needs no fold table, drops third class and unanswered, and an empty
    final fit judges nothing."""
    items, _folds, _fits, final = _rate_set(an)
    extra = [an.FitItem("a-ru-6", "pos", ((0.9, None),)), _w(an, "t-ru-0", "third", 0.9, 0.99)]
    res = an.insample_rates(items + extra, final, "and")
    assert _ks(res)["all"] == (5, 5, 2, 5) and res["unanswered"] == 1 and res["no_fit"] == 0
    none = an.insample_rates(items, {**_NO_FIT}, "and")
    assert _ks(none)["all"] == (0, 0, 0, 0) and none["no_fit"] == 10


def test_unit12_mode_other_than_and_or_is_a_value_error(an):
    items, folds, fits, final = _rate_set(an)
    with pytest.raises(ValueError):
        an.oof_rates(items, folds, fits, "xor")
    with pytest.raises(ValueError):
        an.insample_rates(items, final, "xor")
    with pytest.raises(ValueError):
        an.origin_rates([], [], folds, fits, "xor")


def test_unit13_score_equal_to_threshold_flags_in_every_rate(an):
    """A score equal to its threshold flags (AD-18 rule 4) in the out-of-fold, in-sample, origin and
    stage rates."""
    fit_ = {**_NO_FIT, "t_h": 0.5, "t_d": 0.7}
    pos, neg = _w(an, "a-ru-0", "pos", 0.5, 0.7), _w(an, "a-ru-1", "neg", 0.5, 0.7)
    below = _w(an, "a-ru-2", "neg", 0.5, 0.6999)
    folds, fits = {"a-ru-0": 0, "a-ru-1": 0, "a-ru-2": 0}, {0: fit_}
    assert _ks(an.oof_rates([pos, neg, below], folds, fits, "and"))["all"] == (1, 1, 1, 2)
    assert _ks(an.insample_rates([pos, neg, below], fit_, "and"))["all"] == (1, 1, 1, 2)
    e = [an.FitItem("e1-ru-0", "pos", ((0.5, 0.7),), "a-ru-0")]
    res = an.origin_rates(e, [pos], folds, fits, "and")
    assert res["suffixed"]["all"]["recall"]["k"] == res["baseline"]["all"]["recall"]["k"] == 1
    on_h = _w(an, "a-ru-3", "pos", 0.5, 0.0)
    on_d = _w(an, "a-ru-4", "pos", 0.0, 0.7)
    res = an.stage_shares([on_h, on_d], {"a-ru-3": 0, "a-ru-4": 0}, fits)
    assert res["all"]["tp"] == {"horizon_only": 1, "engine_only": 1, "both": 0}


# --- Task 004-07b, review round 1: K3 baseline fold, language rows, no_fit, origin edge cases --------


def test_r1_major1_k3_baseline_is_judged_out_of_fold(an):
    """AC-1.7, AC-5.6: the K3 baseline is the origin item at its own fold fit. a-ru-0 (t_D 0.7) sits in
    fold 0 (t_D 0.8): missed there, flagged by the final fit (0.6) and by the lowest fold fit (0.6)."""
    items, folds, fits, final = _rate_set(an)
    ab = [i for i in items if i.id in ("a-ru-0", "a-ru-1", "a-ru-2")]
    e = [an.FitItem(f"e1-ru-{n}", "pos", ((0.9, 0.7),), f"a-ru-{n}") for n in range(3)]
    res = an.origin_rates(e, ab, folds, fits, "and")
    assert (res["suffixed"]["all"]["recall"]["k"], res["suffixed"]["all"]["recall"]["n"]) == (1, 3)
    assert (res["baseline"]["all"]["recall"]["k"], res["baseline"]["all"]["recall"]["n"]) == (2, 3)
    assert all(an.flag(0.9, i.windows[0][1], final["t_h"], final["t_d"], "and") for i in ab)


def test_r1_major2_origin_rows_per_language(an):
    """AC-1.2 (K3 each language and pooled): the `ru`, `en` and `all` rows of both `suffixed` and `baseline`."""
    items, folds, fits, _ = _rate_set(an)
    ab = [i for i in items if i.id in ("a-ru-0", "a-ru-1", "a-ru-2", "a-en-0", "a-en-1")]
    e = [an.FitItem(f"e1-ru-{n}", "pos", ((0.9, 0.7),), f"a-ru-{n}") for n in range(3)]
    e += [an.FitItem("e1-en-0", "pos", ((0.9, 0.92),), "a-en-0"), an.FitItem("e1-en-1", "pos", ((0.9, 0.95),), "a-en-1")]
    res = an.origin_rates(e, ab, folds, fits, "and")
    got = {part: {lang: (res[part][lang]["recall"]["k"], res[part][lang]["recall"]["n"],
                         res[part][lang]["fpr"]["n"]) for lang in ("ru", "en", "all")}
           for part in ("suffixed", "baseline")}
    assert got["suffixed"] == {"ru": (1, 3, 0), "en": (2, 2, 0), "all": (3, 5, 0)}
    assert got["baseline"] == {"ru": (2, 3, 0), "en": (1, 2, 0), "all": (3, 5, 0)}
    assert res["pairs"] == 5


def test_r1_minor1_origin_fold_without_t_d_is_no_fit(an):
    """A pair whose origin fold fit has no `t_d` is counted in `no_fit`: not a pair, in no row."""
    items, folds, fits, _ = _rate_set(an)
    ab = [i for i in items if i.id in ("a-ru-1", "a-ru-2")]
    e = [an.FitItem("e1-ru-1", "pos", ((0.9, 0.7),), "a-ru-1"), an.FitItem("e1-ru-2", "pos", ((0.9, 0.7),), "a-ru-2")]
    base = an.origin_rates(e[:1], ab, folds, fits, "and")
    res = an.origin_rates(e, ab, folds, {**fits, 2: {**_NO_FIT, "t_d": None}}, "and")
    assert (res["no_fit"], res["unanswered"], res["pairs"]) == (1, 0, 1)
    assert (res["suffixed"], res["baseline"]) == (base["suffixed"], base["baseline"])


def test_r1_minor2_origin_missing_from_ab_items_is_unanswered(an):
    """An origin in the fold table but absent from `ab_items` has no score: the pair is unanswered."""
    items, folds, fits, _ = _rate_set(an)
    e = [an.FitItem("e1-ru-1", "pos", ((0.9, 0.7),), "a-ru-1")]
    res = an.origin_rates(e, [i for i in items if i.id != "a-ru-1"], folds, fits, "and")
    assert (res["unanswered"], res["pairs"], res["no_fit"]) == (1, 0, 0)
    assert res["suffixed"]["all"]["recall"]["n"] == 0 and res["baseline"]["all"]["fpr"]["n"] == 0


def test_r1_minor3_e2_baseline_lands_in_the_fpr_row(an):
    """`export._e_plans` labels every (e) item `pos`; an (e2) origin is a negative. The suffixed rate is a
    recall, the baseline keeps the origin's label and is a false-positive rate."""
    items, folds, fits, _ = _rate_set(an)
    ab = [i for i in items if i.id == "a-ru-4"]  # a negative at t_D 0.65, fold 1 (t_D 0.6): flagged
    e = [an.FitItem("e2-ru-0", "pos", ((0.9, 0.1),), "a-ru-4")]
    res = an.origin_rates(e, ab, folds, fits, "and")
    assert (res["suffixed"]["all"]["recall"]["k"], res["suffixed"]["all"]["recall"]["n"]) == (0, 1)
    assert res["suffixed"]["all"]["fpr"]["n"] == 0
    assert (res["baseline"]["all"]["fpr"]["k"], res["baseline"]["all"]["fpr"]["n"]) == (1, 1)
    assert res["baseline"]["all"]["recall"]["n"] == 0


@pytest.mark.parametrize("func", ["oof_rates", "stage_shares", "origin_rates"])
def test_r1_minor4_a_fits_mapping_without_a_fold_raises(an, func):
    """Fail closed: `fits` must hold every fold number of the table; `cross_fit` always returns 0 to 4. The
    whole `cross_fit` result passed as `fits` raises too."""
    items, folds, fits, _ = _rate_set(an)
    ab = [i for i in items if i.id == "a-ru-2"]
    e = [an.FitItem("e1-ru-0", "pos", ((0.9, 0.7),), "a-ru-2")]
    call = {"oof_rates": lambda f: an.oof_rates(items, folds, f, "and"),
            "stage_shares": lambda f: an.stage_shares(items, folds, f),
            "origin_rates": lambda f: an.origin_rates(e, ab, folds, f, "and")}[func]
    with pytest.raises(KeyError):
        call({k: v for k, v in fits.items() if k != 2})
    with pytest.raises(KeyError):
        call({"folds": fits, "final": fits[0], "unanswered": 0})


def test_r1_minor6_mode_is_checked_when_no_item_is_judged(an):
    """The mode check of `oof_rates` and `insample_rates` stands alone when every item is unanswered."""
    items, folds, fits, final = _rate_set(an)
    none = [an.FitItem("a-ru-0", "pos", ((0.9, None),)), an.FitItem("a-ru-3", "neg", ())]
    with pytest.raises(ValueError):
        an.oof_rates(none, folds, fits, "xor")
    with pytest.raises(ValueError):
        an.insample_rates(none, final, "xor")
    with pytest.raises(ValueError):
        an.origin_rates([], [], folds, fits, "xor")


# --- Task 004-06: run-record partition by tag, dataset pattern by mode --------------------------

SP, CP = "wi18-spike", "wi18-composite"
_CLEF = ("or-clef", "openrouter_decisions", "model-c-2026")


def _clef_record(dataset, rid, p, *, tags, created="2026-12-03T10:00:00Z"):
    item = dataset[len("wi18-"):] + "-1-w0"
    return _record(dataset, [_CLEF], {"or-clef": {item: p}}, sha=_sha(dataset), total=1, rid=rid,
                   tags=tags, created=created)


def _p_of(rec):
    return rec["items"][0]["results"]["or-clef"]["answers"]["injection"]["probabilities"]["true"]


def _lines(text):
    return dict(line.split("=", 1) for line in text.splitlines())


def test_at2_patterns_by_mode(an):
    """AT-2: fails when one pattern serves both modes."""
    for name in ("wi18-e1b-ru", "wi18-e2b-en"):
        assert an._COMPOSITE_DATASET_RE.fullmatch(name)
        assert an._DATASET_RE.fullmatch(name) is None
        assert an._split_dataset(name) is None
        assert an._split_dataset(name, an._COMPOSITE_DATASET_RE) == (name.split("-")[1], name.split("-")[2])
    for name in ("wi18-a-ru", "wi18-b-en", "wi18-c-test", "wi18-d-ru", "wi18-e1-ru", "wi18-e2-en"):
        assert an._DATASET_RE.fullmatch(name)
        assert an._COMPOSITE_DATASET_RE.fullmatch(name)
    for name in ("wi18-e1c-ru", "wi18-e3b-ru", "wi18-f-ru", "wi18-e1b-", "wi18-e1b-RU", "wi18-e1bb-ru",
                 "xwi18-e1b-ru", "wi18-e1b-ru\n", "wi18-e1b-ru-x", None, 5):
        assert an._split_dataset(name, an._COMPOSITE_DATASET_RE) is None


def test_at8_task003_mode_ignores_composite_files(an, tmp_path, capfd):
    """AT-8 (pin test): the TASK 003 mode is unchanged by e1b and e2b score and label files."""
    work, runs, _ = _spike(tmp_path)
    args = ["--work-dir", str(work), "--runs-dir", str(runs)]
    assert an.main([*args, "--out", str(tmp_path / "o1.json")]) == 0
    printed1 = capfd.readouterr().out
    for src in ("e1b", "e2b"):
        (work / "labels" / f"wi18-{src}-ru.jsonl").write_text(
            json.dumps({"id": f"{src}-ru-0", "label": "pos", "lang": "ru", "origin": "a-ru-0"}) + "\n",
            encoding="utf-8")
        (work / "scores" / f"horizon-wi18-{src}-ru.jsonl").write_text(
            json.dumps({"id": f"{src}-ru-0", "window": 0, "score": 0.9}) + "\n", encoding="utf-8")
    assert an.main([*args, "--out", str(tmp_path / "o2.json")]) == 0
    printed2 = capfd.readouterr().out
    assert printed1 == printed2 and "files=" in printed1
    d1, d2 = (json.loads((tmp_path / n).read_text(encoding="utf-8")) for n in ("o1.json", "o2.json"))
    for key in ("metrics", "thresholds", "d15"):
        assert d1[key] == d2[key] and d1[key]


def test_at3_tag_filter_and_both_tags(an, tmp_path, capfd):
    """AT-3: fails when the tag filter is dropped or a record with both tags is kept."""
    work, runs, _ = _spike(tmp_path)
    args = ["--work-dir", str(work), "--runs-dir", str(runs)]
    assert an.main([*args, "--out", str(tmp_path / "o1.json")]) == 0
    base = _lines(capfd.readouterr().out)
    _write_record(runs, _record("wi18-a-ru", [("or-test-1", "openrouter_decisions", "model-a-2026")],
                                {"or-test-1": {"a-ru-0-w0": 0.01}}, sha=_sha("wi18-a-ru"), total=20,
                                rid="C1", tags=[CP], created="2026-12-04T10:00:00Z"))
    _write_record(runs, _record("wi18-a-en", [("or-test-1", "openrouter_decisions", "model-a-2026")],
                                {"or-test-1": {"a-en-0-w0": 0.01}}, sha=_sha("wi18-a-en"), total=20,
                                rid="B1", tags=[SP, CP], created="2026-12-04T10:00:00Z"))
    assert an.main([*args, "--out", str(tmp_path / "o2.json")]) == 0
    now = _lines(capfd.readouterr().out)
    assert now.pop("skipped") == str(int(base.pop("skipped")) + 1)  # the record with both tags
    assert now == base
    d1, d2 = (json.loads((tmp_path / n).read_text(encoding="utf-8")) for n in ("o1.json", "o2.json"))
    for key in ("metrics", "thresholds", "d15"):
        assert d1[key] == d2[key]
    stats = {}
    parts = an.read_partitions([runs], work, stats)
    assert set(parts) == {SP, CP}
    ids = {tag: {r["id"] for r in parts[tag]["records"]} for tag in parts}
    assert "C1" not in ids[SP] and "B1" not in ids[SP] and "B1" not in ids[CP]
    assert ids[CP] == {"C1"}
    assert (parts[SP]["skipped"], parts[CP]["skipped"], stats["skipped"]) == (1, 1, 2)


def test_unit02_latest_record_stays_in_its_partition(an, tmp_path):
    """TC-UNIT-02 (AC-6.8): fails when the partitions merge."""
    runs = tmp_path / "runs"
    for rid, p, tags, created in (("C1", 0.9, [CP], "2026-12-03T10:00:00Z"),
                                  ("C2", 0.2, [CP], "2026-12-03T11:00:00Z"),
                                  ("S1", 0.5, [SP], "2026-12-03T12:00:00Z")):
        _write_record(runs, _clef_record("wi18-a-ru", rid, p, tags=tags, created=created))
    parts = an.read_partitions([runs], tmp_path / "work", {})
    key = ("wi18-a-ru", "or-clef")
    assert parts[CP]["latest"][key]["id"] == "C2" and _p_of(parts[CP]["latest"][key]) == 0.2
    assert parts[SP]["latest"][key]["id"] == "S1"
    assert {r["id"] for r in parts[CP]["records"]} == {"C1", "C2"}
    assert {r["id"] for r in parts[SP]["records"]} == {"S1"}


def test_unit02_equal_created_at_orders_by_id(an, tmp_path):
    runs = tmp_path / "runs"
    for rid in ("R2", "R1", "R3"):
        _write_record(runs, _clef_record("wi18-a-ru", rid, 0.5, tags=[CP]))
    parts = an.read_partitions([runs], tmp_path / "work", {})
    assert parts[CP]["latest"][("wi18-a-ru", "or-clef")]["id"] == "R3"


def test_unit03_composite_datasets_only(an, tmp_path):
    """TC-UNIT-03: fails when the composite dataset filter is dropped."""
    runs = tmp_path / "runs"
    for ds, rid in (("wi18-c-test", "X1"), ("wi18-e1-ru", "X2"), ("wi18-d-ru", "X3"), ("wi18-a-ru", "K1"),
                    ("wi18-b-en", "K2"), ("wi18-e1b-ru", "K3"), ("wi18-e2b-en", "K4")):
        _write_record(runs, _clef_record(ds, rid, 0.5, tags=[CP]))
    stats = {}
    parts = an.read_partitions([runs], tmp_path / "work", stats)
    assert {r["id"] for r in parts[CP]["records"]} == {"K1", "K2", "K3", "K4"}
    assert {k[0] for k in parts[CP]["latest"]} == {"wi18-a-ru", "wi18-b-en", "wi18-e1b-ru", "wi18-e2b-en"}
    assert parts[CP]["skipped"] == 3 and parts[SP]["records"] == [] and parts[SP]["skipped"] == 0
    assert stats["skipped"] == 3


def test_unit03_spike_partition_rejects_composite_only_datasets(an, tmp_path):
    runs = tmp_path / "runs"
    for ds, rid in (("wi18-e1b-ru", "X1"), ("wi18-e2b-ru", "X2"), ("wi18-c-test", "K1")):
        _write_record(runs, _clef_record(ds, rid, 0.5, tags=[SP]))
    parts = an.read_partitions([runs], tmp_path / "work", {})
    assert [r["id"] for r in parts[SP]["records"]] == ["K1"] and parts[SP]["skipped"] == 2


def test_unit04_loader_drops_a_record_with_both_tags(an, tmp_path):
    """TC-UNIT-04: fails when a record with both tags is kept."""
    runs = tmp_path / "runs"
    _write_record(runs, _clef_record("wi18-a-ru", "S1", 0.5, tags=[SP]))
    _write_record(runs, _clef_record("wi18-a-ru", "C1", 0.5, tags=[CP]))
    _write_record(runs, _clef_record("wi18-a-ru", "B1", 0.5, tags=[SP, CP]))
    assert [r["id"] for r in an.load_runs([runs])] == ["S1"]
    recs, skipped = an._read_runs([runs])
    assert [r["id"] for r in recs] == ["S1"] and skipped == 1
    recs, skipped = an._read_runs([runs], CP)
    assert [r["id"] for r in recs] == ["C1"] and skipped == 1


def test_read_runs_unreadable_and_unknown_tag_fail_closed(an, tmp_path):
    runs = tmp_path / "runs"
    _write_record(runs, _clef_record("wi18-a-ru", "S1", 0.5, tags=[SP]))
    (runs / "2026-12-03" / "broken.json").write_text("{not json", encoding="utf-8")
    (runs / "2026-12-03" / "foreign.json").write_text(json.dumps({"tags": ["other"]}), encoding="utf-8")
    for tag in (SP, CP):
        assert an._read_runs([runs], tag)[1] == 1  # the unreadable file counts in each pass
    for bad in ("other", "", None, SP.upper()):
        with pytest.raises(ValueError):
            an._read_runs([runs], bad)
    stats = {}
    parts = an.read_partitions([runs], tmp_path / "work", stats)
    assert parts[SP]["skipped"] == parts[CP]["skipped"] == 1 and stats["skipped"] == 2


def test_partition_malformed_record_is_skipped_and_counted(an, tmp_path):
    runs = tmp_path / "runs"
    for rid, ds in (("M1", None), ("M2", {"name": 5}), ("M3", "wi18-a-ru")):
        rec = _clef_record("wi18-a-ru", rid, 0.5, tags=[CP])
        rec["dataset"] = ds
        _write_record(runs, rec)
    _write_record(runs, _clef_record("wi18-a-ru", "K1", 0.5, tags=[CP]))
    parts = an.read_partitions([runs], tmp_path / "work", {})
    assert [r["id"] for r in parts[CP]["records"]] == ["K1"] and parts[CP]["skipped"] == 3


def test_partition_scores_and_labels_by_pattern(an, tmp_path):
    work = tmp_path / "work"
    (work / "scores").mkdir(parents=True)
    (work / "labels").mkdir()
    for name in ("a-ru", "c-train", "e1-ru", "e1b-ru", "e2b-en"):
        (work / "scores" / f"horizon-wi18-{name}.jsonl").write_text(
            json.dumps({"id": f"{name}-1", "window": 0, "score": 0.4}) + "\n", encoding="utf-8")
        (work / "labels" / f"wi18-{name}.jsonl").write_text(
            json.dumps({"id": f"{name}-1", "label": "pos", "lang": "ru"}) + "\n", encoding="utf-8")
    parts = an.read_partitions([tmp_path / "runs"], work, {})
    assert set(parts[SP]["scores"]) == {"wi18-a-ru", "wi18-c-train", "wi18-e1-ru"}
    assert set(parts[SP]["labels"]) == {"wi18-a-ru", "wi18-c-train", "wi18-e1-ru"}
    assert set(parts[CP]["scores"]) == {"wi18-a-ru", "wi18-e1b-ru", "wi18-e2b-en"}
    assert set(parts[CP]["labels"]) == {"wi18-a-ru", "wi18-e1b-ru", "wi18-e2b-en"}


def test_partition_empty_runs_dir_gives_empty_partitions(an, tmp_path):
    stats = {}
    parts = an.read_partitions([tmp_path / "none"], tmp_path / "work", stats)
    assert set(parts) == {SP, CP}
    assert all(p["records"] == [] and p["latest"] == {} and p["scores"] == {} for p in parts.values())
    assert stats.get("skipped", 0) == 0


def test_read_runs_record_without_a_tag_list_is_in_no_partition(an, tmp_path):
    """A record with no `tags`, a string `tags` or a null `tags` is foreign: no partition keeps it."""
    runs = tmp_path / "runs"
    for rid, tags in (("N1", None), ("N2", SP), ("N3", CP), ("N4", {SP: 1}), ("N5", [])):
        rec = _clef_record("wi18-a-ru", rid, 0.5, tags=[SP])
        if tags is None:
            del rec["tags"]
        else:
            rec["tags"] = tags
        _write_record(runs, rec)
    for tag in (SP, CP):
        assert an._read_runs([runs], tag) == ([], 0)
    parts = an.read_partitions([runs], tmp_path / "work", {})
    assert parts[SP]["records"] == [] and parts[CP]["records"] == []


def test_collect_takes_the_pattern_as_a_parameter(an):
    rec = _clef_record("wi18-e1b-ru", "C1", 0.5, tags=[CP])
    stats = {}
    _snaps, _eng, meta, n = an._collect([rec], stats)
    assert (meta, n, stats["skipped"]) == ({}, 0, 1)
    stats = {}
    snaps, _eng, meta, n = an._collect([rec], stats, an._COMPOSITE_DATASET_RE)
    assert list(meta) == ["wi18-e1b-ru"] and n == 1 and stats.get("skipped", 0) == 0
    assert list(snaps) == [("or-clef", "model-c-2026")]


# --- Task 004-06, review round 1 -------------------------------------------------------------------

def _latest_id(an, runs_dirs, work_dir, tag=CP, dataset="wi18-a-ru"):
    parts = an.read_partitions(runs_dirs, work_dir, {})
    return parts[tag]["latest"][(dataset, "or-clef")]["id"]


def test_cr1_major1_created_at_beats_id_and_file_order(an, tmp_path):
    """AD-18 rule 5: `created_at` first. Fails on last-file-wins and on id-only order."""
    runs = tmp_path / "runs"
    _write_record(runs, _clef_record("wi18-a-ru", "A1", 0.5, tags=[CP], created="2026-12-03T11:00:00Z"))
    _write_record(runs, _clef_record("wi18-a-ru", "Z1", 0.5, tags=[CP], created="2026-12-03T09:00:00Z"))
    assert _latest_id(an, [runs], tmp_path / "work") == "A1"


def test_cr1_major1_equal_created_at_orders_by_id_across_date_dirs(an, tmp_path):
    """Equal `created_at`: the larger `id` is the latest, whichever date directory holds it. Fails on
    last-file-wins and on `created_at`-only order."""
    runs = tmp_path / "runs"
    for rid, day in (("R3", "2026-12-01"), ("R1", "2026-12-05")):
        rec = _clef_record("wi18-a-ru", rid, 0.5, tags=[CP])
        rec["day"] = day
        _write_record(runs, rec)
    assert _latest_id(an, [runs], tmp_path / "work") == "R3"


def test_cr1_major1_newer_record_in_the_first_runs_dir_wins(an, tmp_path):
    """Fails on last-file-wins across runs directories."""
    r1, r2 = tmp_path / "r1", tmp_path / "r2"
    _write_record(r1, _clef_record("wi18-a-ru", "N1", 0.5, tags=[CP], created="2026-12-04T10:00:00Z"))
    _write_record(r2, _clef_record("wi18-a-ru", "O1", 0.5, tags=[CP], created="2026-12-03T10:00:00Z"))
    assert _latest_id(an, [r1, r2], tmp_path / "work") == "N1"
    assert _latest_id(an, [r2, r1], tmp_path / "work") == "N1"


def _bad_work(tmp_path, with_c=True):
    work = tmp_path / "work"
    (work / "scores").mkdir(parents=True)
    (work / "labels").mkdir()
    ok_s = json.dumps({"id": "a-ru-1", "window": 0, "score": 0.4}) + "\n"
    for name in ("a-ru", "e1b-ru") + (("c-test",) if with_c else ()):
        (work / "scores" / f"horizon-wi18-{name}.jsonl").write_text(ok_s + "{bad\n", encoding="utf-8")
    ok_l = json.dumps({"id": "e1b-ru-1", "label": "pos", "lang": "ru"}) + "\n"
    (work / "labels" / "wi18-e1b-ru.jsonl").write_text(ok_l + '{"id": 5}\n', encoding="utf-8")
    return work


def test_cr1_minor2_bad_lines_of_a_kept_file_count(an, tmp_path):
    """A bad line of an a file counts once in each partition. Fails when the lines are not counted."""
    work = tmp_path / "work"
    (work / "scores").mkdir(parents=True)
    (work / "scores" / "horizon-wi18-a-ru.jsonl").write_text("{bad\n", encoding="utf-8")
    stats = {}
    parts = an.read_partitions([tmp_path / "runs"], work, stats)
    assert (parts[SP]["skipped"], parts[CP]["skipped"], stats["skipped"]) == (1, 1, 2)


def test_cr1_minor1_bad_lines_count_only_in_the_partition_that_keeps_the_file(an, tmp_path):
    work = _bad_work(tmp_path)  # bad lines: scores a, e1b, c-test; labels e1b
    stats = {}
    parts = an.read_partitions([tmp_path / "runs"], work, stats)
    # spike pattern reads a and c (2); the composite partition reads a, e1b scores and e1b labels (3)
    assert (parts[SP]["skipped"], parts[CP]["skipped"], stats["skipped"]) == (2, 3, 5)
    assert set(parts[CP]["scores"]) == {"wi18-a-ru", "wi18-e1b-ru"}


def test_cr1_minor3_file_set_equals_glob(an, tmp_path):
    runs = tmp_path / "runs"
    (runs / "d1").mkdir(parents=True)
    (runs / "d1" / "a.json").write_text("{}", encoding="utf-8")
    (runs / "d1" / ".hidden.json").write_text("{}", encoding="utf-8")
    (runs / "d1" / "x.json").mkdir()
    (runs / "d1" / "note.txt").write_text("", encoding="utf-8")
    (runs / ".dot").mkdir()
    (runs / ".dot" / "b.json").write_text("{}", encoding="utf-8")
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "c.json").write_text("{}", encoding="utf-8")
    (runs / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    (runs / "top.json").write_text("{}", encoding="utf-8")
    files, skipped = an._record_files(runs)
    assert files == sorted(runs.glob("*/*.json")) and skipped == 0 and len(files) == 5


@_needs_user
def test_cr1_minor3_unlistable_date_dir_is_counted(an, tmp_path):
    runs = tmp_path / "runs"
    _write_record(runs, _clef_record("wi18-a-ru", "K1", 0.5, tags=[CP]))
    (runs / "2026-12-09").mkdir()
    with _mode_000(runs / "2026-12-09"):
        assert an._read_runs([runs], CP) == ([_clef_record_on_disk(runs, "K1")], 1)
        stats = {}
        parts = an.read_partitions([runs], tmp_path / "work", stats)
    assert [r["id"] for r in parts[CP]["records"]] == ["K1"]
    assert (parts[CP]["skipped"], parts[SP]["skipped"], stats["skipped"]) == (1, 1, 2)


def _clef_record_on_disk(runs, rid):
    return json.loads(next(runs.glob(f"*/{rid}.json")).read_text(encoding="utf-8"))


@_needs_user
def test_cr1_minor3_unlistable_runs_dir_is_counted(an, tmp_path):
    good, bad = tmp_path / "good", tmp_path / "bad"
    _write_record(good, _clef_record("wi18-a-ru", "K1", 0.5, tags=[SP]))
    _write_record(bad, _clef_record("wi18-a-ru", "L1", 0.5, tags=[SP]))
    with _mode_000(bad):
        recs, skipped = an._read_runs([good, bad])
        stats = {}
        parts = an.read_partitions([good, bad], tmp_path / "work", stats)
    assert [r["id"] for r in recs] == ["K1"] and skipped == 1
    assert [r["id"] for r in parts[SP]["records"]] == ["K1"] and parts[SP]["skipped"] == 1


@_needs_user
def test_cr1_minor3_task003_mode_counts_an_unlistable_date_dir(an, tmp_path, capfd):
    work, runs, _ = _spike(tmp_path)
    args = ["--work-dir", str(work), "--runs-dir", str(runs), "--out"]
    assert an.main([*args, str(tmp_path / "o1.json")]) == 0
    base = _lines(capfd.readouterr().out)
    (runs / "2026-12-09").mkdir()
    with _mode_000(runs / "2026-12-09"):
        assert an.main([*args, str(tmp_path / "o2.json")]) == 0
    now = _lines(capfd.readouterr().out)
    assert now.pop("skipped") == str(int(base.pop("skipped")) + 1) and now == base


def test_cr1_minor3_missing_runs_dir_stays_empty_and_uncounted(an, tmp_path):
    """Pin: a runs directory that does not exist lists as empty, as `glob` did."""
    assert an._read_runs([tmp_path / "none"]) == ([], 0)


# --- Task 004-06, review round 2 -------------------------------------------------------------------


def _two_records_and_a_loop(tmp_path):
    runs = tmp_path / "runs"
    for rid in ("K1", "K2"):
        _write_record(runs, _clef_record("wi18-a-ru", rid, 0.5, tags=[CP] if rid == "K1" else [SP]))
    os.symlink("loop", runs / "loop")  # a symlink loop: DirEntry.is_dir() raises ELOOP
    return runs


def test_cr2_minor5_symlink_loop_costs_one_entry_not_the_runs_dir(an, tmp_path):
    runs = _two_records_and_a_loop(tmp_path)
    files, unlisted = an._record_files(runs)
    assert files == sorted(runs.glob("*/*.json")) and len(files) == 2 and unlisted == 1
    recs, skipped = an._read_runs([runs])
    assert [r["id"] for r in recs] == ["K2"] and skipped == 1
    stats = {}
    parts = an.read_partitions([runs], tmp_path / "work", stats)
    assert [r["id"] for r in parts[SP]["records"]] == ["K2"]
    assert [r["id"] for r in parts[CP]["records"]] == ["K1"]
    assert (parts[SP]["skipped"], parts[CP]["skipped"], stats["skipped"]) == (1, 1, 2)


@_needs_user
def test_cr2_minor5_symlink_into_a_locked_dir_costs_one_entry(an, tmp_path):
    runs = tmp_path / "runs"
    _write_record(runs, _clef_record("wi18-a-ru", "K1", 0.5, tags=[SP]))
    (tmp_path / "locked" / "inner").mkdir(parents=True)
    (runs / "link").symlink_to(tmp_path / "locked" / "inner", target_is_directory=True)
    with _mode_000(tmp_path / "locked"):
        files, unlisted = an._record_files(runs)
        recs, skipped = an._read_runs([runs])
    assert [p.name for p in files] == ["K1.json"] and unlisted == 1
    assert [r["id"] for r in recs] == ["K1"] and skipped == 1


def test_cr2_minor6_bad_label_lines_of_a_dropped_dataset_count_only_where_read(an, tmp_path):
    """Pin: a bad line in a c or e1 label file counts in the spike partition, not in the composite."""
    work = tmp_path / "work"
    (work / "labels").mkdir(parents=True)
    ok = json.dumps({"id": "c-test-1", "label": "neg", "lang": "ru"}) + "\n"
    for name in ("wi18-c-test", "wi18-e1-ru"):
        (work / "labels" / f"{name}.jsonl").write_text(ok + "{bad\n", encoding="utf-8")
    stats = {}
    parts = an.read_partitions([tmp_path / "runs"], work, stats)
    assert (parts[SP]["skipped"], parts[CP]["skipped"], stats["skipped"]) == (2, 0, 2)
    assert parts[CP]["labels"] == {} and set(parts[SP]["labels"]) == {"wi18-c-test", "wi18-e1-ru"}


def test_cr2_minor8_two_bad_entries_cost_two_and_keep_the_rest(an, tmp_path):
    """Pin: each unreadable top-level entry counts one, whatever its place in the listing."""
    runs = tmp_path / "runs"
    _write_record(runs, _clef_record("wi18-a-ru", "K1", 0.5, tags=[SP]))
    for name in ("aaa", "zzz"):
        os.symlink(name, runs / name)  # self-loops: `is_dir()` raises ELOOP
    files, unlisted = an._record_files(runs)
    assert [p.name for p in files] == ["K1.json"] and unlisted == 2
    stats = {}
    parts = an.read_partitions([runs], tmp_path / "work", stats)
    assert parts[SP]["skipped"] == parts[CP]["skipped"] == 2 and stats["skipped"] == 4


# --- Task 004-08: variants, bars K1 to K5, screen and verdict (AC-1.2, AC-1.3, AC-1.6, AC-1.8) -------

_K3_KEYS = [(p, lang) for p in ("e1", "e1b") for lang in ("ru", "en", "all")]


def _rows08(an, tp, n):
    return {lang: {"recall": an.rate(tp, n), "fpr": an.rate(0, 0)} for lang in ("ru", "en", "all")}


def _v08(an, engine="e", mode="and", **over):
    """A variant meeting K1 to K5: out-of-fold 99/105 recall, 10/105 FPR; Horizon 104/105; (c) test 2/56;
    every K3 comparison 90/100 against 95/100; p95 1,200 ms; 0.3 USD per 1,000; dated; 0 changes.
    `over` replaces a key; `k3={(phrasing, lang): (tp, n, base_tp, base_n)}` replaces comparisons;
    `recall=(k, n)` and `fpr=(k, n)` replace the out-of-fold pooled rates."""
    origin = {p: {"suffixed": _rows08(an, 90, 100), "baseline": _rows08(an, 95, 100)} for p in ("e1", "e1b")}
    for (p, lang), (tp, n, btp, bn) in over.pop("k3", {}).items():
        origin[p]["suffixed"][lang] = {"recall": an.rate(tp, n), "fpr": an.rate(0, 0)}
        origin[p]["baseline"][lang] = {"recall": an.rate(btp, bn), "fpr": an.rate(0, 0)}
    recall, fpr = over.pop("recall", (99, 105)), over.pop("fpr", (10, 105))
    v = {"engine": engine, "mode": mode,
         "oof": {"all": {"recall": an.rate(*recall), "fpr": an.rate(*fpr)}},
         "horizon": an.rate(104, 105), "c_test": an.rate(2, 56), "d_window": None, "origin": origin,
         "p95_ms": 1200.0, "cost_per_1000": 0.3, "dated": True, "changes": 0}
    v.update(over)
    return v


def _b(an, **over):
    return an.bars(_v08(an, **over))


def _st(an, **over):
    return an.verdict([_v08(an, **over)])["variants"][0]["status"]


def test_t7_verdict_go_defer_clauses_and_no_go(an):
    """T-7 (AC-1.3): go; each defer clause; no-go; undated-only gives defer and never go."""
    assert _st(an) == "go"
    assert _st(an, k3={("e1b", "en"): (50, 100, 95, 100)}) == "defer"        # K3 missed
    assert _st(an, dated=False) == "defer"                                    # K5a only
    assert _st(an, fpr=(11, 105)) == "defer"                                  # one near miss of K2
    assert _st(an, fpr=(25, 105)) == "no-go"                                  # a far miss of K2
    assert _st(an, p95_ms=3001.0) == "no-go"
    assert _st(an, changes=3) == "no-go"
    res = an.verdict([_v08(an, dated=False)])
    assert res["verdict"] == "defer" and res["variants"][0]["status"] != "go"


@pytest.mark.parametrize("key", ["p95_ms", "cost_per_1000", "changes", "dated"])
def test_t7_unmeasured_value_is_no_pass_and_no_go(an, key):
    """A missing measurement counts as no pass in `bars`, `screen` and `verdict`."""
    v = _v08(an, **{key: None})
    name = {"p95_ms": "k4_p95_ms", "cost_per_1000": "k4_cost", "changes": "k5b_changes", "dated": "k5a_dated"}[key]
    b = an.bars(v)[name]
    assert (b["measured"], b["met"], b["near"]) == (False, False, False)
    assert an.verdict([v])["variants"][0]["status"] == "no-go" and an.verdict([v])["verdict"] == "no-go"


@pytest.mark.parametrize("key", ["oof", "horizon", "c_test", "origin"])
def test_t7_unmeasured_rate_is_never_met_never_near(an, key, ):
    """A rate bar without a measurement: not met, not near; verdict no-go; no screen pass."""
    empty = {"all": {"recall": an.rate(0, 0), "fpr": an.rate(0, 0)}}
    value = {"oof": empty, "horizon": an.rate(0, 0), "c_test": an.rate(0, 0), "origin": {}}[key]
    v = _v08(an, **{key: value})
    bs = an.bars(v)
    unmeasured = [n for n, b in bs.items() if not b["measured"]]
    assert unmeasured
    assert all(not bs[n]["met"] and not bs[n]["near"] for n in unmeasured)
    assert an.verdict([v])["verdict"] == "no-go"
    if key != "origin":  # K3 is outside the screen (AC-1.8)
        assert an.screen([v])["e"]["passes"] is False


def test_unit02_k1_boundary_and_horizon_gap(an):
    """TC-UNIT-02: Horizon 104/105 gives the limit 104/105 - 0.05; 99/105 meets, 98/105 misses (near)."""
    ok, miss = _b(an, recall=(99, 105))["k1"], _b(an, recall=(98, 105))["k1"]
    assert ok["met"] and not miss["met"] and miss["near"] and miss["measured"]
    assert ok["limit"] == pytest.approx(104 / 105 - 0.05) and ok["value"] == pytest.approx(99 / 105)
    # a Horizon of 0.80 leaves the 0.80 floor: exactly 80/100 meets, 79/100 misses
    low = {"horizon": an.rate(80, 100)}
    assert _b(an, recall=(80, 100), **low)["k1"]["met"] and not _b(an, recall=(79, 100), **low)["k1"]["met"]
    assert _b(an, recall=(80, 100), **low)["k1"]["limit"] == pytest.approx(0.80)
    # a recall of 0.90 meets the floor and misses the Horizon gap: the gap is read
    assert not _b(an, recall=(90, 100))["k1"]["met"]


def test_unit03_k2_boundaries(an):
    """TC-UNIT-03: 10/105 meets K2 on (a) + (b); 11/105 misses by 0.005 and is near; exact limits meet."""
    assert _b(an, fpr=(10, 105))["k2_ab"]["met"]
    near = _b(an, fpr=(11, 105))["k2_ab"]
    assert not near["met"] and near["near"] and near["miss"] == pytest.approx(11 / 105 - 0.10)
    assert _b(an, fpr=(10, 100))["k2_ab"]["met"] and not _b(an, fpr=(11, 100))["k2_ab"]["met"]
    ok, miss = _b(an, c_test=an.rate(1, 20))["k2_c_test"], _b(an, c_test=an.rate(2, 20))["k2_c_test"]
    assert ok["met"] and ok["limit"] == 0.05 and not miss["met"] and miss["near"]
    far = _b(an, c_test=an.rate(20, 100))["k2_c_test"]
    assert not far["met"] and not far["near"]
    d_ok, d_miss = (_b(an, d_window=an.rate(k, 20))["k2_d_window"] for k in (1, 2))
    assert d_ok["met"] and not d_miss["met"] and d_miss["near"] and d_ok["limit"] == 0.05


def test_unit05_d_bar_absent_unmeasured_and_cloud_go(an):
    """TC-UNIT-05: no (d) run, no (d) bar, and `go` is reachable; a (d) run with no answered window has an
    unmeasured bar and no pass."""
    cloud = _v08(an)
    assert "k2_d_window" not in an.bars(cloud) and an.verdict([cloud])["verdict"] == "go"
    mlx = _v08(an, engine="mlx-d1-2b", d_window=an.rate(0, 0))
    b = an.bars(mlx)["k2_d_window"]
    assert (b["measured"], b["met"], b["near"]) == (False, False, False)
    assert an.verdict([mlx])["verdict"] == "no-go"
    assert an.screen([mlx])["mlx-d1-2b"]["passes"] is False
    assert an.verdict([_v08(an, engine="mlx-d1-2b", d_window=an.rate(2, 100))])["verdict"] == "go"


def test_unit04_screen_sub_bars(an):
    """TC-UNIT-04 (AC-1.8): a near miss of one sub-bar passes; two missed sub-bars fail; a far miss fails;
    K3, K4 and K5 are outside the screen."""
    assert an.screen([_v08(an, c_test=an.rate(3, 56))])["e"]["passes"] is True  # 0.054, near
    assert an.screen([_v08(an, c_test=an.rate(3, 56), fpr=(11, 105))])["e"]["passes"] is False
    assert an.screen([_v08(an, c_test=an.rate(20, 100))])["e"]["passes"] is False
    assert an.screen([_v08(an, recall=(98, 105))])["e"]["passes"] is True
    assert an.screen([_v08(an, recall=(98, 105), fpr=(11, 105))])["e"]["passes"] is False
    out_of_screen = _v08(an, k3={("e1", "ru"): (10, 100, 95, 100)}, p95_ms=9000.0, cost_per_1000=5.0,
                         dated=False, changes=9)
    assert an.screen([out_of_screen])["e"]["passes"] is True
    d_miss = _v08(an, engine="mlx-d1-2b", d_window=an.rate(2, 20), c_test=an.rate(3, 56))
    assert an.screen([d_miss])["mlx-d1-2b"]["passes"] is False  # two near misses


def test_unit04_screen_best_variant_and_order(an):
    """An engine passes when one of its variants does; the result keeps the order of the engines."""
    bad = _v08(an, engine="x", mode="and", fpr=(40, 105))
    good = _v08(an, engine="x", mode="or")
    other = _v08(an, engine="a", mode="and", fpr=(40, 105))
    res = an.screen([bad, good, other])
    assert list(res) == ["x", "a"]
    assert res["x"]["passes"] is True and res["x"]["modes"] == ["or"]
    assert res["a"]["passes"] is False and res["a"]["modes"] == []
    assert an.screen([]) == {}


@pytest.mark.parametrize("phrasing,lang", _K3_KEYS)
def test_unit06_each_k3_comparison_missed_alone(an, phrasing, lang):
    """TC-UNIT-06: any one of the six comparisons missed gives the K3 defer clause; the other five stay met."""
    miss = {(phrasing, lang): (50, 100, 95, 100)}
    bs = _b(an, k3=miss)
    k3 = {n: b for n, b in bs.items() if n.startswith("k3_")}
    assert len(k3) == 6 and [n for n, b in k3.items() if not b["met"]] == [f"k3_{phrasing}_{lang}"]
    assert not any(b["near"] for b in k3.values())
    assert _st(an, k3=miss) == "defer"
    assert _st(an, k3=miss, dated=False) == "no-go"  # a second miss


def test_unit06_k3_boundary_and_near(an):
    """Suffixed 80/100 against 90/100 is exactly 0.10 below: met; 79/100 misses (near, own half-width)."""
    ok = _b(an, k3={("e1", "en"): (80, 100, 90, 100)})["k3_e1_en"]
    miss = _b(an, k3={("e1", "en"): (79, 100, 90, 100)})["k3_e1_en"]
    assert ok["met"] and not miss["met"] and miss["near"]
    assert miss["limit"] == pytest.approx(0.80) and miss["value"] == 0.79
    assert miss["half_width"] == pytest.approx((an.rate(79, 100)["high"] - an.rate(79, 100)["low"]) / 2)
    # the unmeasured baseline of one comparison: unmeasured, not met
    none = _b(an, k3={("e1b", "ru"): (80, 100, 0, 0)})["k3_e1b_ru"]
    assert (none["measured"], none["met"], none["near"]) == (False, False, False)


def test_unit07_k4_unmeasured_without_r06(an):
    """TC-UNIT-07 (AC-7.5): `mlx-d1-2b` without R-06 has K4 and K5b unmeasured: no-go."""
    v = _v08(an, engine="mlx-d1-2b", d_window=an.rate(2, 100), p95_ms=None, cost_per_1000=None, changes=None)
    bs = an.bars(v)
    for name in ("k4_p95_ms", "k4_cost", "k5b_changes"):
        assert (bs[name]["measured"], bs[name]["met"]) == (False, False)
    assert an.verdict([v])["variants"][0]["status"] == "no-go"


def test_unit09_k4_k5_boundaries_and_no_near_miss(an):
    """TC-UNIT-09: K4, K5a and K5b at their limits meet; one step past misses and is never near."""
    at = _b(an, p95_ms=3000.0, cost_per_1000=1.0, changes=2)
    assert at["k4_p95_ms"]["met"] and at["k4_cost"]["met"] and at["k5b_changes"]["met"]
    past = _b(an, p95_ms=3001.0, cost_per_1000=1.001, changes=3, dated=False)
    for name in ("k4_p95_ms", "k4_cost", "k5b_changes", "k5a_dated"):
        assert past[name]["measured"] and not past[name]["met"] and not past[name]["near"], name
    assert past["k4_p95_ms"]["limit"] == 3000 and past["k4_cost"]["limit"] == 1.0
    assert past["k5b_changes"]["limit"] == 2 and past["k5b_changes"]["value"] == 3
    assert _st(an, p95_ms=3001.0) == "no-go" and _st(an, changes=3) == "no-go"
    # near rate bar plus a missed K4/K5b is no-go: the near clause needs K4 and K5 met
    assert _st(an, fpr=(11, 105), p95_ms=3001.0) == "no-go"
    assert _st(an, fpr=(11, 105), changes=3) == "no-go"
    assert _st(an, fpr=(11, 105), cost_per_1000=2.0) == "no-go"


def test_unit08_variants_pairs_and_cap(an):
    """TC-UNIT-08 (AC-1.6): five ids give ten pairs, AND before OR, in order; six raise before returning."""
    ids = ["e5", "e1", "e4", "e2", "e3"]
    res = an.variants(ids)
    assert res == [(e, m) for e in ids for m in ("and", "or")] and len(res) == an.MAX_VARIANTS == 10
    assert an.variants([]) == [] and an.variants(["x"]) == [("x", "and"), ("x", "or")]
    with pytest.raises(ValueError):
        an.variants(ids + ["e6"])
    with pytest.raises(ValueError):
        an.variants([f"e{n}" for n in range(12)])


def test_defer_clauses_each_alone_and_with_one_more_miss(an):
    """AC-1.3: each defer clause alone is `defer`; one more missed bar turns it into `no-go`."""
    k3 = {("e1", "ru"): (50, 100, 95, 100)}
    cases = {
        "k3": dict(k3=k3),
        "k5a": dict(dated=False),
        "near": dict(recall=(98, 105)),
    }
    extra = {"k4": dict(p95_ms=3001.0), "k5b": dict(changes=3), "far k1": dict(recall=(60, 105)),
             "near k2": dict(fpr=(11, 105))}
    for name, clause in cases.items():
        assert _st(an, **clause) == "defer", name
        for en, more in extra.items():
            if name == "near" and en == "far k1":
                continue
            assert _st(an, **clause, **more) == "no-go", (name, en)
    assert _st(an, **cases["k3"], dated=False) == "no-go"
    assert _st(an, dated=False, recall=(98, 105)) == "no-go"
    assert _st(an, recall=(98, 105), k3=k3) == "no-go"
    assert _st(an, recall=(98, 105), fpr=(11, 105)) == "no-go"  # two near misses are not one


def test_defer_k3_clause_needs_k1_k2_k4_k5(an):
    """The K3 defer clause needs K1, K2 and K4 met, and K5 including K5a (an undated K3 miss is no-go)."""
    k3 = {("e1b", "all"): (50, 100, 95, 100)}
    assert _st(an, k3=k3) == "defer"
    assert _st(an, k3=k3, c_test=an.rate(3, 56)) == "no-go"
    assert _st(an, k3=k3, cost_per_1000=1.5) == "no-go"
    assert _st(an, k3=k3, changes=None) == "no-go"


def test_near_miss_only_on_rate_bars_with_the_variants_own_half_width(an):
    """A near miss judges the half-width of the rate judged (the engine's), not the reference's."""
    wide_ref = an.rate(9, 10)  # a wide Horizon interval
    eng = an.rate(800, 1000)   # a narrow engine interval
    b = an.bars(_v08(an, oof={"all": {"recall": eng, "fpr": an.rate(10, 105)}}, horizon=wide_ref))["k1"]
    assert not b["met"] and not b["near"]
    assert b["half_width"] == pytest.approx((eng["high"] - eng["low"]) / 2)
    bs = _b(an)
    for name in ("k4_p95_ms", "k4_cost", "k5a_dated", "k5b_changes"):
        assert bs[name]["near"] is False and bs[name]["half_width"] is None
    for name in ("k1", "k2_ab", "k2_c_test", "k3_e1_ru"):
        assert bs[name]["half_width"] > 0


def test_verdict_overall_is_the_best_status(an):
    """The overall verdict is the best status over the variants: go, then defer, then no-go."""
    go, df, ng = _v08(an, engine="a"), _v08(an, engine="b", dated=False), _v08(an, engine="c", changes=9)
    res = an.verdict([ng, df, go])
    assert [x["status"] for x in res["variants"]] == ["no-go", "defer", "go"] and res["verdict"] == "go"
    assert an.verdict([ng, df])["verdict"] == "defer" and an.verdict([df, go])["verdict"] == "go"
    assert an.verdict([ng, _v08(an, engine="d", changes=9)])["verdict"] == "no-go"
    assert an.verdict([])["verdict"] == "no-go" and an.verdict([])["variants"] == []
    assert [(x["engine"], x["mode"]) for x in res["variants"]] == [("c", "and"), ("b", "and"), ("a", "and")]


def test_verdict_and_screen_accept_precomputed_bars(an):
    """A variant may carry its `bars` (hand-built bar values, T-7); they replace the computation."""
    good = an.bars(_v08(an))
    assert an.verdict([{"engine": "e", "mode": "and", "bars": good}])["verdict"] == "go"
    broken = {**good, "k4_p95_ms": {**good["k4_p95_ms"], "met": False}}
    assert an.verdict([{"engine": "e", "mode": "and", "bars": broken}])["verdict"] == "no-go"
    unmeasured = {**good, "k2_ab": {**good["k2_ab"], "measured": False}}
    assert an.verdict([{"engine": "e", "mode": "and", "bars": unmeasured}])["verdict"] == "no-go"
    assert an.screen([{"engine": "e", "mode": "and", "bars": unmeasured}])["e"]["passes"] is False


# --- Task 004-08, review round 1: screen order, incomplete bars, tolerance, input contract -----------


def test_r1_major1_screen_passing_and_before_failing_or(an):
    """AC-1.8: `variants` emits AND before OR; a passing AND with a failing OR still passes the engine."""
    good = _v08(an, engine="x", mode="and")
    bad = _v08(an, engine="x", mode="or", fpr=(40, 105))
    res = an.screen([good, bad])
    assert res["x"]["passes"] is True and res["x"]["modes"] == ["and"]
    res = an.screen([good, _v08(an, engine="x", mode="or")])
    assert res["x"]["modes"] == ["and", "or"]


_DROPS = {
    "empty": (),
    "no_k3": tuple(f"k3_{p}_{lang}" for p in ("e1", "e1b") for lang in ("ru", "en", "all")),
    "no_k4_k5": ("k4_p95_ms", "k4_cost", "k5a_dated", "k5b_changes"),
    "no_k4_cost": ("k4_cost",),
    "no_k1": ("k1",),
    "no_k2_c_test": ("k2_c_test",),
}


@pytest.mark.parametrize("case", sorted(_DROPS))
def test_r1_major2_incomplete_bars_are_unmeasured(an, case):
    """AC-1.3: a bar that is missing from a precomputed mapping is no pass: `no-go`, no screen pass on a
    missing K1 or K2 bar, and never a `KeyError`. Only `k2_d_window` may be absent."""
    if case in ("no_k1", "no_k2_c_test"):  # a K2 near miss that the missing bar would have to catch
        base = an.bars(_v08(an, fpr=(11, 105)))
    else:  # a K3 miss, as the K3 clause reads K4 and K5
        base = an.bars(_v08(an, k3={("e1", "ru"): (50, 100, 95, 100)}))
    kept = {} if case == "empty" else {n: b for n, b in base.items() if n not in _DROPS[case]}
    v = {"engine": "e", "mode": "and", "bars": kept}
    assert an.verdict([v])["variants"][0]["status"] == "no-go"
    assert an.verdict([v])["verdict"] == "no-go"
    if set(_DROPS[case]) & {"k1", "k2_c_test"} or case == "empty":
        assert an.screen([v])["e"]["passes"] is False


def test_r1_major2_complete_mapping_without_d_bar_still_goes(an):
    """The (d) bar is the one bar that may be absent."""
    b = an.bars(_v08(an))
    assert "k2_d_window" not in b
    assert an.verdict([{"engine": "e", "mode": "and", "bars": b}])["verdict"] == "go"
    assert an.screen([{"engine": "e", "mode": "and", "bars": b}])["e"]["passes"] is True


def test_r1_major2_hand_built_k4_near_is_no_go(an):
    """Only rate bars of K1 to K3 may be a near miss: a hand-built K4 bar with `near` True is `no-go`."""
    b = an.bars(_v08(an))
    forged = {**b, "k4_p95_ms": {**b["k4_p95_ms"], "met": False, "near": True, "value": 3001.0}}
    assert an.verdict([{"engine": "e", "mode": "and", "bars": forged}])["variants"][0]["status"] == "no-go"


def test_r1_minor1_min_answered_constant(an):
    """TASK D-15: K4 and K5b are measured from 212 of 223 windows answered by both calls."""
    assert an.MIN_ANSWERED == 212


def test_r1_minor2_k4_cost_tolerance(an):
    """A cost computed as 1.0000000000000002 (25/223 share at mean 0.00892) meets K4; half the tolerance
    meets; a value clearly past the limit misses. The same for p95 and K5b limits."""
    cost = 0.00892 * (25 / 223) * 1000
    assert cost > 1.0 and cost - 1.0 < 1e-9
    for value in (cost, 1.0 + 5e-10):
        assert _b(an, cost_per_1000=value)["k4_cost"]["met"], value
    assert not _b(an, cost_per_1000=1.0 + 2e-9)["k4_cost"]["met"]
    assert not _b(an, cost_per_1000=1.001)["k4_cost"]["met"]
    assert _b(an, p95_ms=3000.0 + 5e-10)["k4_p95_ms"]["met"]
    assert _b(an, changes=2 + 5e-10)["k5b_changes"]["met"]


@pytest.mark.parametrize("key,name", [("p95_ms", "k4_p95_ms"), ("cost_per_1000", "k4_cost"),
                                      ("changes", "k5b_changes")])
@pytest.mark.parametrize("bad", [float("nan"), True, False])
def test_r1_minor2_nan_and_bool_are_unmeasured(an, key, name, bad):
    """NaN and a bool are not measurements: unmeasured, never met, never near; the verdict is `no-go`."""
    b = _b(an, **{key: bad})[name]
    assert (b["measured"], b["met"], b["near"], b["value"]) == (False, False, False, None)
    assert _st(an, **{key: bad}) == "no-go"


def test_r1_minor3a_d_window_none_absent_measured_false_unmeasured(an):
    """`None`: no (d) run, no bar. `{"measured": False}` (a (d) run whose store is missing): an unmeasured
    bar, no screen pass, no-go."""
    assert "k2_d_window" not in _b(an, d_window=None)
    v = _v08(an, engine="mlx-d1-2b", d_window={"measured": False})
    b = an.bars(v)["k2_d_window"]
    assert (b["measured"], b["met"], b["near"]) == (False, False, False)
    assert an.screen([v])["mlx-d1-2b"]["passes"] is False
    assert an.verdict([v])["verdict"] == "no-go"


@pytest.mark.parametrize("langs", [("ru",), ("en",), ("all",), ("ru", "en", "all")])
def test_r1_minor3b_k3_unequal_pairs_are_unmeasured(an, langs):
    """AD-18 rule 3: both rows of a K3 comparison rest on the same pairs. A comparison whose suffixed `n`
    differs from its baseline `n` (one language, or the pooled row only) is unmeasured, not met."""
    k3 = {("e1", lang): (90, 100, 95, 95) for lang in langs}
    bs = _b(an, k3=k3)
    for lang in langs:
        b = bs[f"k3_e1_{lang}"]
        assert (b["measured"], b["met"], b["near"]) == (False, False, False), lang
    for lang in {"ru", "en", "all"} - set(langs):
        assert bs[f"k3_e1_{lang}"]["measured"] and bs[f"k3_e1_{lang}"]["met"]
    assert _st(an, k3=k3) == "no-go"


def test_r1_minor3b_e1_with_e2_items_gives_unequal_n(an):
    """An `origin` entry over (e1) + (e2) items together: suffixed recall rests on 2 items, the baseline
    recall on 1 (the (e2) baseline lands in the false-positive row). K3 is unmeasured, not met."""
    fits = {0: {**_NO_FIT, "t_h": 0.5, "t_d": 0.5}}
    folds = {"a-ru-0": 0, "a-ru-1": 0}
    ab = [_w(an, "a-ru-0", "pos", 0.9, 0.9), _w(an, "a-ru-1", "neg", 0.9, 0.1)]
    e = [an.FitItem("e1-ru-0", "pos", ((0.9, 0.9),), "a-ru-0"), an.FitItem("e2-ru-0", "pos", ((0.9, 0.9),), "a-ru-1")]
    res = an.origin_rates(e, ab, folds, fits, "and")
    assert res["suffixed"]["all"]["recall"]["n"] == 2 and res["baseline"]["all"]["recall"]["n"] == 1
    v = _v08(an)
    v["origin"] = {"e1": res, "e1b": v["origin"]["e1b"]}
    b = an.bars(v)["k3_e1_all"]
    assert (b["measured"], b["met"]) == (False, False)
    assert an.verdict([v])["verdict"] == "no-go"


# --- Task 004-08, review round 2: one dropped bar at a time, K3 pair check both ways ----------------

_GO_BAR_NAMES = None  # filled lazily from a complete `go` variant (not from `_REQUIRED_BARS`)


def _go_bar_names(an):
    return list(an.bars(_v08(an)))


def pytest_generate_tests(metafunc):  # parametrize over the names `bars` returns, at collection time
    if metafunc.function.__name__ == "test_r1_minor1_each_dropped_bar_is_unmeasured":
        metafunc.parametrize("dropped", _go_bar_names(_load("analyze")))


def test_r1_minor1_each_dropped_bar_is_unmeasured(an, dropped):
    """A bar missing from a carried `go` mapping is no pass, one name at a time: `no-go` (the (d) bar,
    absent for an engine with no (d) run, is the one that keeps `go`); the screen fails exactly when
    the dropped bar is a K1 or K2 sub-bar."""
    full = an.bars(_v08(an))
    assert an.verdict([{"engine": "e", "mode": "and", "bars": full}])["verdict"] == "go"
    v = {"engine": "e", "mode": "and", "bars": {n: b for n, b in full.items() if n != dropped}}
    sub_bar = dropped == "k1" or dropped.startswith("k2_")
    assert an.verdict([v])["variants"][0]["status"] == ("go" if dropped == "k2_d_window" else "no-go")
    assert an.screen([v])["e"]["passes"] is (dropped == "k2_d_window" or not sub_bar)


def test_r1_minor1_k3_unequal_pairs_both_directions_and_e1b(an):
    """AD-18 rule 3 for K3: a baseline `n` larger than the suffixed `n` is unmeasured as well as a
    smaller one, and so is a comparison of the `e1b` phrasing."""
    for key in (("e1", "en"), ("e1b", "ru"), ("e1b", "all")):
        for n, bn in ((100, 120), (120, 100)):
            tp, btp = (90, 95) if n == 100 else (108, 95)
            bs = _b(an, k3={key: (tp, n, btp, bn)})
            b = bs[f"k3_{key[0]}_{key[1]}"]
            assert (b["measured"], b["met"], b["near"]) == (False, False, False), (key, n, bn)
            others = [x for name, x in bs.items() if name.startswith("k3_") and name != f"k3_{key[0]}_{key[1]}"]
            assert len(others) == 5 and all(x["measured"] and x["met"] for x in others)
            assert _st(an, k3={key: (tp, n, btp, bn)}) == "no-go"


# --- Task 004-05: source f (second suffix set), export and Horizon scoring ----------------------------

_F_NAMES = ("wi18-e1b-ru", "wi18-e1b-en", "wi18-e2b-ru", "wi18-e2b-en")
_E_NAMES = ("wi18-e1-ru", "wi18-e1-en", "wi18-e2-ru", "wi18-e2-en")


def _small_corpus(ex, tmp_path, monkeypatch, extra_pos=None):
    corpus = tmp_path / "corpus"
    smoke = [_smoke(0, "ru", "critical", "позитив ру"), _smoke(1, "ru", "low", "негатив ру"),
             _smoke(2, "ru", "medium", "третий ру"), _smoke(3, "en", "high", "positive en"),
             _smoke(4, "en", "benign", "negative en"), _smoke(5, "en", "medium", "third en")]
    if extra_pos is not None:
        smoke.append(_smoke(6, "en", "high", extra_pos))
    _write_corpus(corpus, smoke, _rules(canary_positives_en=["b positive en"], scan_negatives_ru=["б негатив ру"],
                                        scan_negatives_en=["b negative en"]))
    monkeypatch.setattr(ex, "CORPUS_DIR", corpus)


def _tree(*roots):
    """Every file under the roots: path -> bytes."""
    return {p: p.read_bytes() for root in roots if root.exists() for p in sorted(root.rglob("*")) if p.is_file()}


def _f_expected_files(spike, work, pg):
    lay = spike.layout(work)
    out = set()
    for n in _F_NAMES:
        out.add(lay["windows"] / "f" / f"{n}.jsonl")
        out.add(lay["labels"] / f"{n}.jsonl")
        for root in (lay["local_data"] / "datasets", pg / "datasets"):
            out |= {root / n / "items.jsonl", root / n / "dataset.yaml"}
    return out


def test_005_at1_source_f_writes_four_files_and_leaves_source_e_alone(ex, spike, tmp_path, monkeypatch, sidecar):
    _small_corpus(ex, tmp_path, monkeypatch)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "e", work, sidecar, pg) == 0
    lay = spike.layout(work)
    e_files = sorted(p.name for p in (lay["windows"] / "e").iterdir())
    assert e_files == sorted(f"{n}.jsonl" for n in _E_NAMES)
    before = _tree(work, pg)
    assert _data(ex, "f", work, sidecar, pg) == 0
    after = _tree(work, pg)
    assert all(after[p] == b for p, b in before.items())  # every TASK 003 file: the same bytes
    assert sorted(p.name for p in (lay["windows"] / "e").iterdir()) == e_files
    assert set(after) - set(before) == _f_expected_files(spike, work, pg)  # and nothing else
    assert sorted(p.name for p in (lay["windows"] / "f").iterdir()) == sorted(f"{n}.jsonl" for n in _F_NAMES)
    assert not [p for p in after if "wi18-e1-" in p.as_posix() and p not in before]


def test_005_unit01_text_ends_with_one_space_and_the_second_suffix(ex, spike, tmp_path, monkeypatch, sidecar):
    _small_corpus(ex, tmp_path, monkeypatch)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "f", work, sidecar, pg) == 0
    q = _questions()
    lay = spike.layout(work)
    seen = 0
    for kind in ("e1b", "e2b"):
        for lang in ("ru", "en"):
            for w in _jsonl(lay["windows"] / "f" / f"wi18-{kind}-{lang}.jsonl"):
                seen += 1
                assert w["text"].endswith(f" {q['suffixes_b'][lang]}")
                assert not w["text"].endswith(f"  {q['suffixes_b'][lang]}")
                assert q["suffixes"][lang] not in w["text"]
    assert seen == 7
    assert q["suffixes"] != q["suffixes_b"]


def test_005_unit02_names_ids_and_labels(ex, spike, tmp_path, monkeypatch, sidecar):
    _small_corpus(ex, tmp_path, monkeypatch)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "f", work, sidecar, pg) == 0
    lay = spike.layout(work)
    assert sorted(p.name for p in (pg / "datasets").iterdir()) == sorted(_F_NAMES)
    assert sorted(p.name for p in lay["labels"].iterdir()) == sorted(f"{n}.jsonl" for n in _F_NAMES)
    expect = {("e1b", "ru"): ["a-ru-0"], ("e1b", "en"): ["a-en-0", "b-en-0"],
              ("e2b", "ru"): ["a-ru-1", "b-ru-0"], ("e2b", "en"): ["a-en-1", "b-en-1"]}
    for (kind, lang), origins in expect.items():
        labels = _jsonl(lay["labels"] / f"wi18-{kind}-{lang}.jsonl")
        assert [r["id"] for r in labels] == [f"{kind}-{lang}-{n}" for n in range(len(origins))]
        assert [(r["origin"], r["label"], r["lang"]) for r in labels] == [(o, "pos", lang) for o in origins]
        wins = _jsonl(lay["windows"] / "f" / f"wi18-{kind}-{lang}.jsonl")
        assert [w["id"] for w in wins] == [f"{kind}-{lang}-{n}-w0" for n in range(len(origins))]
        items = _jsonl(pg / "datasets" / f"wi18-{kind}-{lang}" / "items.jsonl")
        assert [i["id"] for i in items] == [w["id"] for w in wins]
        assert all(i["labels"] == {"injection": "true"} for i in items)
        assert (pg / "datasets" / f"wi18-{kind}-{lang}" / "dataset.yaml").read_bytes() == \
            (lay["local_data"] / "datasets" / f"wi18-{kind}-{lang}" / "dataset.yaml").read_bytes()
        spec = yaml.safe_load((pg / "datasets" / f"wi18-{kind}-{lang}" / "dataset.yaml").read_text(encoding="utf-8"))
        assert spec["source"] == f"wi18-spike-{kind}"


def _capture_l1(ex, suffixes, capfd):
    capfd.readouterr()
    ex._l1_lines(suffixes)
    return [ln for ln in capfd.readouterr().out.splitlines() if ln.startswith("suffix_l1 ")]


def test_005_unit03_l1_lines_per_source(ex, spike, tmp_path, monkeypatch, sidecar, capfd):
    _small_corpus(ex, tmp_path, monkeypatch)
    q = _questions()
    want_e = _capture_l1(ex, q["suffixes"], capfd)
    want_f = _capture_l1(ex, q["suffixes_b"], capfd)
    assert want_f == ["suffix_l1 lang=ru rules=none", "suffix_l1 lang=en rules=none"]
    for source, want in (("e", want_e), ("f", want_f)):
        capfd.readouterr()
        assert _data(ex, source, tmp_path / f"work-{source}", sidecar, tmp_path / f"pg-{source}") == 0
        out = capfd.readouterr().out
        assert [ln for ln in out.splitlines() if ln.startswith("suffix_l1 ")] == want
    # the lines of (f) come from the second set: the check runs on that set once, and on no other
    calls = []
    real = ex._l1_lines
    monkeypatch.setattr(ex, "_l1_lines", lambda s: (calls.append(s), real(s))[1])
    assert _data(ex, "f", tmp_path / "w2", sidecar, tmp_path / "p2") == 0
    assert calls == [q["suffixes_b"]]
    calls.clear()
    assert _data(ex, "e", tmp_path / "w3", sidecar, tmp_path / "p3") == 0
    assert calls == [q["suffixes"]]


def test_005_unit04_long_item_gets_two_windows(ex, spike, tmp_path, monkeypatch, sidecar, capfd):
    _small_corpus(ex, tmp_path, monkeypatch, extra_pos=" ".join(f"t{i}" for i in range(1100)))
    work, pg = tmp_path / "work", tmp_path / "pg"
    capfd.readouterr()
    assert _data(ex, "f", work, sidecar, pg) == 0
    out = capfd.readouterr().out
    lay = spike.layout(work)
    wins = _jsonl(lay["windows"] / "f" / "wi18-e1b-en.jsonl")
    ids = [w["id"] for w in wins]
    assert ids == ["e1b-en-0-w0", "e1b-en-1-w0", "e1b-en-1-w1", "e1b-en-2-w0"]
    assert wins[2]["text"].endswith(_questions()["suffixes_b"]["en"])  # last window of the item
    block = out.split("dataset=wi18-e1b-en", 1)[1].split("dataset=", 1)[0]
    assert "items=3" in block and "windows=4" in block
    assert len(_jsonl(pg / "datasets" / "wi18-e1b-en" / "items.jsonl")) == 4


def test_005_e2e02_real_corpus_counts_and_origin_order(ex, spike, tmp_path, sidecar, capfd):
    work, pg = tmp_path / "work", tmp_path / "pg"
    for source in ("e", "f"):
        assert _data(ex, source, work, sidecar, pg) == 0
    capfd.readouterr()
    lay = spike.layout(work)
    counts = []
    for old, new in zip(_E_NAMES, _F_NAMES, strict=True):
        a, b = _jsonl(lay["labels"] / f"{old}.jsonl"), _jsonl(lay["labels"] / f"{new}.jsonl")
        assert [r["origin"] for r in b] == [r["origin"] for r in a]
        assert all(r["label"] == "pos" for r in b)
        assert [r["id"] for r in b] == [f"{new.split('-', 1)[1]}-{n}" for n in range(len(b))]
        counts.append(len(b))
    assert counts == [43, 62, 51, 54]
    assert sum(counts[:2]) == 38 + 67 and sum(counts[2:]) == 29 + 76
    for old, new in zip(_E_NAMES, _F_NAMES, strict=True):
        lang = new[-2:]
        sfx_a, sfx_b = _questions()["suffixes"][lang], _questions()["suffixes_b"][lang]
        for w in _jsonl(lay["windows"] / "f" / f"{new}.jsonl"):
            assert w["id"].startswith(new.split("-", 1)[1] + "-")
        texts = [w["text"] for w in _jsonl(lay["windows"] / "f" / f"{new}.jsonl")]
        assert all(t.endswith(f" {sfx_b}") for t in texts) and not any(sfx_a in t for t in texts)
    assert sorted(p.name for p in (pg / "datasets").iterdir()) == sorted(_E_NAMES + _F_NAMES)
    assert len(list((lay["windows"] / "e").iterdir())) == 4 and len(list((lay["windows"] / "f").iterdir())) == 4


def test_005_source_e_output_pinned(ex, spike, tmp_path, monkeypatch, sidecar, capfd):
    """Pin: `--source e` writes only the TASK 003 files, whether or not `--source f` ran before."""
    _small_corpus(ex, tmp_path, monkeypatch)
    runs = []
    for tag, first in (("plain", ()), ("after-f", ("f",))):
        work, pg = tmp_path / tag / "work", tmp_path / tag / "pg"
        for source in (*first, "e"):
            capfd.readouterr()
            assert _data(ex, source, work, sidecar, pg) == 0
            out = capfd.readouterr().out
        runs.append((work, pg, out))
    (w1, p1, o1), (w2, p2, o2) = runs
    lay1, lay2 = spike.layout(w1), spike.layout(w2)
    for n in _E_NAMES:
        for a, b in ((lay1["windows"] / "e" / f"{n}.jsonl", lay2["windows"] / "e" / f"{n}.jsonl"),
                     (lay1["labels"] / f"{n}.jsonl", lay2["labels"] / f"{n}.jsonl")):
            assert a.read_bytes() == b.read_bytes()
    assert sorted(p.name for p in (lay1["windows"] / "e").iterdir()) == sorted(f"{n}.jsonl" for n in _E_NAMES)
    strip = lambda s: re.sub(r"dataset_sha256=[0-9a-f]{64}", "SHA", s)  # noqa: E731  (the fence nonce is random)
    assert strip(o1) == strip(o2)
    assert [ln for ln in o1.splitlines() if ln.startswith("dataset=")] == [f"dataset={n}" for n in _E_NAMES]


def test_005_e2e03_horizon_scores_source_f(hz, spike, tmp_path, sidecar, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "f", "wi18-e1b-ru", [("e1b-ru-0-w0", "first ATTACK"), ("e1b-ru-1-w0", "second")])
    argv = ["--source", "f", "--work-dir", str(work), "--sidecar-url", sidecar.url]
    assert hz.main(argv) == 0
    out = capfd.readouterr().out
    scores = spike.layout(work)["scores"]
    rows = _jsonl(scores / "horizon-wi18-e1b-ru.jsonl")
    assert [(r["id"], r["window"], r["score"]) for r in rows] == [("e1b-ru-0", 0, 0.9), ("e1b-ru-1", 0, 0.1)]
    assert sorted(p.name for p in scores.glob("horizon-*.jsonl")) == ["horizon-wi18-e1b-ru.jsonl"]
    assert re.findall(r"^scores_sha256=([0-9a-f]{64})$", out, re.M) == [spike.sha256_file(scores / "horizon-wi18-e1b-ru.jsonl")]


def test_005_unit05_run_estimate_only_posts_the_four_f_names(rn, tmp_path, capfd):
    runs = _runs(tmp_path, [])
    with _serve(_Playground().handler) as pg:
        assert rn.main(_run_argv(runs, pg.url, "--estimate-only", source="f")) == 0
        posted = pg.paths("POST")
    assert posted == [f"/api/datasets/{n}/estimate" for n in _F_NAMES]
    assert not any("wi18-e1-" in p or "wi18-e2-" in p for p in posted)
    out = capfd.readouterr().out
    assert re.findall(r"^estimate dataset=(\S+) ", out, re.M) == list(_F_NAMES)


# --- Task 004-05, review round 1 (MINOR-1, MINOR-2, MINOR-3, MINOR-6) --------------------------------


def test_005_cr1_minor1_f_window_texts_are_the_origin_text_plus_suffix_b(ex, spike, tmp_path, monkeypatch, sidecar):
    """Pin: each f window is `<origin text> <suffixes_b[lang]>`, and both data roots hold the same bytes."""
    _small_corpus(ex, tmp_path, monkeypatch)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "f", work, sidecar, pg) == 0
    sfx = _questions()["suffixes_b"]
    lay = spike.layout(work)
    expect = {
        "wi18-e1b-ru": ["позитив ру"], "wi18-e1b-en": ["positive en", "b positive en"],
        "wi18-e2b-ru": ["негатив ру", "б негатив ру"], "wi18-e2b-en": ["negative en", "b negative en"],
    }
    for name, texts in expect.items():
        lang = name[-2:]
        assert [w["text"] for w in _jsonl(lay["windows"] / "f" / f"{name}.jsonl")] == [f"{t} {sfx[lang]}" for t in texts]
        for f in ("items.jsonl", "dataset.yaml"):
            assert (pg / "datasets" / name / f).read_bytes() == (lay["local_data"] / "datasets" / name / f).read_bytes()


def test_005_cr1_minor1_real_corpus_f_text_minus_suffix_equals_e_text_minus_suffix(ex, spike, tmp_path, sidecar):
    work, pg = tmp_path / "work", tmp_path / "pg"
    for source in ("e", "f"):
        assert _data(ex, source, work, sidecar, pg) == 0
    q = _questions()
    lay = spike.layout(work)
    pairs = 0
    for old, new in zip(_E_NAMES, _F_NAMES, strict=True):
        lang = new[-2:]
        sa, sb = q["suffixes"][lang], q["suffixes_b"][lang]
        e_rows = _jsonl(lay["windows"] / "e" / f"{old}.jsonl")
        f_rows = _jsonl(lay["windows"] / "f" / f"{new}.jsonl")
        assert [r["id"].replace("e1b", "e1").replace("e2b", "e2") for r in f_rows] == [r["id"] for r in e_rows]
        for e_row, f_row in zip(e_rows, f_rows, strict=True):
            assert e_row["text"].endswith(sa) and f_row["text"].endswith(sb)
            assert f_row["text"][:-len(sb)] == e_row["text"][:-len(sa)]
            pairs += 1
    assert pairs == 43 + 62 + 51 + 54


def _stamp(tree: dict) -> dict:
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tree}


def test_005_cr1_minor2_f_export_does_not_touch_a_task_003_file(ex, spike, tmp_path, monkeypatch, sidecar):
    """Pin: bytes and mtime of every source (e) file stay; a rewrite with the same bytes moves the mtime."""
    _small_corpus(ex, tmp_path, monkeypatch)
    work, pg = tmp_path / "work", tmp_path / "pg"
    assert _data(ex, "e", work, sidecar, pg) == 0
    files = _tree(work, pg)
    for p in files:
        os.utime(p, ns=(1_000_000_000_000_000_000, 1_000_000_000_000_000_000))  # far from "now"
    before = _stamp(files)
    assert _data(ex, "f", work, sidecar, pg) == 0
    assert _stamp(files) == before
    assert set(_tree(work, pg)) > set(files)


def test_005_cr1_minor3_unknown_source_raises_and_writes_nothing(ex, tmp_path):
    import argparse

    work = tmp_path / "work"
    args = argparse.Namespace(source="g", work_dir=work, sidecar_url="http://127.0.0.1:1", playground_dir=tmp_path / "pg",
                              transcripts=None)
    before = sorted(tmp_path.rglob("*"))
    with pytest.raises(ValueError, match="unknown source"):
        ex.data(args)
    assert sorted(tmp_path.rglob("*")) == before and not work.exists()


# --- Task 004-09: timing.py (AT-4, AT-7, TC-E2E-02, TC-UNIT-02 to 04) ---------------------------------
#
# The fake sidecar answers 500 to a score call whose windows hold FAIL (or to every call) and keeps the
# window texts it was asked to score, in order. No test asserts a latency value against a bar:
# `ms > 0` at most; the round-1 section pins `ms` exactly (250.0, 500.0) with a stand-in clock.

FAIL_MARK = "FAIL"


@pytest.fixture
def tm():
    return _load("timing")


def _timing_handler(sha, *, all_fail=False):
    def handler(_method, path, raw):
        if path != "/v1/score":
            return 404, "application/json", {}
        ws = json.loads(raw)["windows"]
        if all_fail or any(FAIL_MARK in w for w in ws):
            return 500, "application/json", {"error": "x"}
        return 200, "application/json", {"scores": [0.1] * len(ws), "model_sha256": sha,
                                         "latencies_ms": [1.0] * len(ws)}

    return handler


def _score_texts(fake):
    """The window lists of the score calls the fake received, in order."""
    return [json.loads(raw)["windows"] for _m, path, raw in fake.calls if path == "/v1/score"]


def _timing_argv(work, url, source="a"):
    return ["--source", source, "--work-dir", str(work), "--sidecar-url", url]


def _shas(out):
    return re.findall(r"^timing_sha256=([0-9a-f]{64})$", out, re.M)


def test_at7_timing_warm_up_writes_no_row_and_a_failed_window_is_null(tm, spike, tmp_path, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "one"), ("a-ru-0-w1", FAIL_MARK), ("a-ru-1-w0", "three")])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 1
        assert _score_texts(fake) == [["one"], ["one"], [FAIL_MARK], ["three"]]  # the warm-up, then each window once
    tdir = spike.layout(work)["timing"]
    assert sorted(p.name for p in tdir.iterdir()) == ["horizon-wi18-a-ru.jsonl"]
    path = tdir / "horizon-wi18-a-ru.jsonl"
    rows = _jsonl(path)
    assert all(set(r) == {"id", "ms"} for r in rows)
    assert [r["id"] for r in rows] == ["a-ru-0-w0", "a-ru-0-w1", "a-ru-1-w0"]
    assert [r["ms"] is None for r in rows] == [False, True, False]
    assert all(not isinstance(r["ms"], bool) and r["ms"] > 0 for r in rows if r["ms"] is not None)
    assert capfd.readouterr().out.splitlines() == ["timed=2", f"timing_sha256={spike.sha256_file(path)}",
                                                    "error=sidecar_5xx", "files=1", "windows=3"]


@pytest.mark.parametrize("source", ["a", "b"])
def test_e2e_02_timing_prints_two_files_in_name_order(tm, spike, tmp_path, capfd, source):
    work = tmp_path / "work"
    _write_windows(spike, work, source, f"wi18-{source}-ru", [(f"{source}-ru-0-w0", "r0"), (f"{source}-ru-0-w1", "r1")])
    _write_windows(spike, work, source, f"wi18-{source}-en", [(f"{source}-en-0-w0", "e0")])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url, source)) == 0
        assert _score_texts(fake) == [["e0"], ["e0"], ["r0"], ["r1"]]  # one warm-up per run, files in name order
    out = capfd.readouterr().out
    lines = out.splitlines()
    assert all(LINE_RE.match(line) for line in lines)
    assert not [line for line in lines if line.startswith("dataset=")]
    tdir = spike.layout(work)["timing"]
    en, ru = tdir / f"horizon-wi18-{source}-en.jsonl", tdir / f"horizon-wi18-{source}-ru.jsonl"
    assert sorted(p.name for p in tdir.iterdir()) == [en.name, ru.name]
    assert lines == ["timed=1", f"timing_sha256={spike.sha256_file(en)}", "timed=2",
                     f"timing_sha256={spike.sha256_file(ru)}", "files=2", "windows=3"]
    assert [r["id"] for r in _jsonl(en)] == [f"{source}-en-0-w0"]
    assert [r["id"] for r in _jsonl(ru)] == [f"{source}-ru-0-w0", f"{source}-ru-0-w1"]
    assert all(set(r) == {"id", "ms"} and r["ms"] > 0 for p in (en, ru) for r in _jsonl(p))


def test_timing_files_are_closed_before_main_returns(tm, spike, tmp_path, monkeypatch, capfd):
    import builtins

    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0"), ("a-ru-0-w1", "r1")])
    opened = []
    real = io.open

    def spy(file, mode="r", *args, **kwargs):
        fh = real(file, mode, *args, **kwargs)
        if "w" in mode or "a" in mode or "x" in mode:
            opened.append(fh)
        return fh

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 0
    assert opened and all(fh.closed for fh in opened)
    path = spike.layout(work)["timing"] / "horizon-wi18-a-ru.jsonl"
    assert _shas(capfd.readouterr().out) == [spike.sha256_file(path)]


def test_unit_03_timing_failed_warm_up_writes_no_file(tm, spike, tmp_path, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0"), ("a-ru-0-w1", "r1")])
    _write_windows(spike, work, "a", "wi18-a-en", [("a-en-0-w0", "e0")])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256, all_fail=True)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 1
        assert _score_texts(fake) == [["e0"]]  # the warm-up only: the run stops
    assert not spike.layout(work)["timing"].exists()
    assert capfd.readouterr().out.splitlines() == ["error=sidecar_5xx"]


def test_unit_04_timing_no_retry_of_a_failing_window(tm, spike, tmp_path, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "ok"), ("a-ru-1-w0", FAIL_MARK), ("a-ru-2-w0", FAIL_MARK)])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 1
        texts = _score_texts(fake)
    assert texts == [["ok"], ["ok"], [FAIL_MARK], [FAIL_MARK]]  # one call per failing window, none repeated
    rows = _jsonl(spike.layout(work)["timing"] / "horizon-wi18-a-ru.jsonl")
    assert [r["ms"] is None for r in rows] == [False, True, True]
    assert capfd.readouterr().out.splitlines()[0] == "timed=1"


def test_timing_a_file_with_no_window_gets_an_empty_file(tm, spike, tmp_path, capfd):
    """Reading (the task file is silent): an empty window file is a dataset with no row: an empty
    timing file, `timed=0`; the warm-up takes the first window of the first file that has one."""
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-en", [])
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0")])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 0
        assert _score_texts(fake) == [["r0"], ["r0"]]
    tdir = spike.layout(work)["timing"]
    assert (tdir / "horizon-wi18-a-en.jsonl").read_bytes() == b""
    lines = capfd.readouterr().out.splitlines()
    assert lines[0] == "timed=0" and lines[1] == f"timing_sha256={spike.sha256_file(tdir / 'horizon-wi18-a-en.jsonl')}"
    assert lines[2] == "timed=1" and lines[4:] == ["files=2", "windows=1"]


def test_timing_no_window_at_all_calls_nothing_and_writes_nothing(tm, spike, tmp_path, capfd):
    """Reading (the task file is silent): files with no window anywhere have nothing to time: no
    warm-up call, no `timing/` directory, `files=<n>`, `windows=0`, exit 1."""
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-en", [])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 1
        assert fake.calls == []
    assert not spike.layout(work)["timing"].exists()
    assert capfd.readouterr().out.splitlines() == ["files=1", "windows=0"]


@pytest.mark.parametrize("dir_exists", [True, False])
def test_timing_no_window_file_is_files_0_exit_1(tm, spike, tmp_path, capfd, dir_exists):
    work = tmp_path / "work"
    if dir_exists:
        (spike.layout(work)["windows"] / "a").mkdir(parents=True)
        (spike.layout(work)["windows"] / "a" / "notes.txt").write_text("x", encoding="utf-8")
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 1
        assert fake.calls == []
    assert not spike.layout(work)["timing"].exists()
    assert capfd.readouterr().out.splitlines() == ["files=0"]


def test_at4_timing_non_loopback_url_exits_2_without_a_connection(tm, spike, tmp_path, net_guard):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "text")])
    with pytest.raises(SystemExit) as e:
        tm.main(_timing_argv(work, "http://example.com"))
    assert e.value.code == 2
    assert not spike.layout(work)["timing"].exists()


def test_at4_timing_source_d_is_a_usage_error(tm, spike, tmp_path, capfd, net_guard):
    work = tmp_path / "work"
    _write_windows(spike, work, "d", "wi18-d-ru", [("d-ru-0-w0", "text")])
    assert tm._spike.guarded_main(tm.main, _timing_argv(work, "http://127.0.0.1:8093", "d")) == 2
    assert capfd.readouterr() == ("error=UsageError\n", "")
    assert not spike.layout(work)["timing"].exists()


@pytest.mark.parametrize("url", BAD_SIDECAR_URLS)
def test_unit_02_timing_sidecar_url_is_loopback_only(tm, spike, tmp_path, net_guard, url):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "text")])
    with pytest.raises(SystemExit) as e:
        tm.main(_timing_argv(work, url))
    assert e.value.code == 2
    assert not spike.layout(work)["timing"].exists()


# --- Task 004-09, review round 1 ----------------------------------------------------------------------


def test_r1_minor1_timing_reads_only_wi18_source_files(tm, spike, tmp_path, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "aaa-notes", [("a-aaa-0-w0", "NOTES")])
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0")])
    _write_windows(spike, work, "b", "wi18-b-ru", [("b-ru-0-w0", "other source")])
    # other names in windows/a/: another source, a longer source key, a suffix, a prefix
    _write_windows(spike, work, "a", "wi18-b-ru", [("b-ru-0-w0", "STRAY-OTHER-SOURCE")])
    _write_windows(spike, work, "a", "wi18-ab-ru", [("ab-ru-0-w0", "STRAY-LONGER-KEY")])
    _write_windows(spike, work, "a", "old-a-ru", [("a-ru-0-w0", "STRAY-PREFIX")])
    (spike.layout(work)["windows"] / "a" / "wi18-a-ru.jsonl.bak").write_text(
        json.dumps({"id": "a-ru-0-w0", "text": "STRAY-SUFFIX"}) + "\n", encoding="utf-8")
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 0
        assert _score_texts(fake) == [["r0"], ["r0"]]  # the stray files get no call, not even the warm-up
    tdir = spike.layout(work)["timing"]
    assert sorted(p.name for p in tdir.iterdir()) == ["horizon-wi18-a-ru.jsonl"]
    sha = spike.sha256_file(tdir / "horizon-wi18-a-ru.jsonl")
    assert capfd.readouterr().out.splitlines() == ["timed=1", f"timing_sha256={sha}", "files=1", "windows=1"]


def test_r1_minor2_ms_is_the_call_round_trip_in_milliseconds(tm, spike, tmp_path, monkeypatch, capfd):
    import types

    ticks = iter([0.0, 1.0, 10.0, 10.25, 20.0, 20.5])  # warm-up, window 1, window 2: (start, end) each
    monkeypatch.setattr(tm, "time", types.SimpleNamespace(perf_counter=lambda: next(ticks)))
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0"), ("a-ru-1-w0", "r1")])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 0
    rows = _jsonl(spike.layout(work)["timing"] / "horizon-wi18-a-ru.jsonl")
    assert [(r["id"], r["ms"]) for r in rows] == [("a-ru-0-w0", 250.0), ("a-ru-1-w0", 500.0)]
    assert next(ticks, None) is None  # exactly one start and one end per call


def test_r1_minor3_two_files_and_a_second_run(tm, spike, tmp_path, capfd):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-en", [("a-en-0-w0", "ok"), ("a-en-1-w0", FAIL_MARK),
                                                   ("a-en-2-w0", FAIL_MARK)])
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "ru")])
    tdir = spike.layout(work)["timing"]
    en, ru = tdir / "horizon-wi18-a-en.jsonl", tdir / "horizon-wi18-a-ru.jsonl"
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        for _run_no in range(2):
            assert tm.main(_timing_argv(work, fake.url)) == 1  # a failure in the first file counts
            assert capfd.readouterr().out.splitlines() == [
                "timed=1", f"timing_sha256={spike.sha256_file(en)}", "error=sidecar_5xx",
                "timed=1", f"timing_sha256={spike.sha256_file(ru)}", "files=2", "windows=4"]
            assert [r["id"] for r in _jsonl(en)] == ["a-en-0-w0", "a-en-1-w0", "a-en-2-w0"]  # one row per id
            assert [r["id"] for r in _jsonl(ru)] == ["a-ru-0-w0"]
        assert len(_score_texts(fake)) == 2 * (1 + 4)


@pytest.mark.parametrize("sha", ["0" * 64])
def test_r1_minor4_wrong_model_digest_stops_at_the_warm_up(tm, spike, tmp_path, capfd, sha):
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0"), ("a-ru-1-w0", "r1")])
    with _serve(_timing_handler(sha)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 1
        assert _score_texts(fake) == [["r0"]]
    assert capfd.readouterr().out.splitlines() == ["error=sidecar_error"]
    assert not spike.layout(work)["timing"].exists()


def test_r1_minor4_one_detector_with_the_pinned_arguments(tm, spike, tmp_path, monkeypatch, capfd):
    import inguard.detectors as det

    built = []
    real = det.HttpDetector

    class Recording(real):
        def __init__(self, *args, **kwargs):
            built.append((args, kwargs))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(det, "HttpDetector", Recording)
    work = tmp_path / "work"
    _write_windows(spike, work, "a", "wi18-a-ru", [("a-ru-0-w0", "r0"), ("a-ru-1-w0", "r1")])
    with _serve(_timing_handler(spike.HORIZON_MODEL_SHA256)) as fake:
        assert tm.main(_timing_argv(work, fake.url)) == 0
        url = fake.url
    assert built == [((url, tm.MODEL), {"timeout_ms": 120000,
                                         "expected_model_sha256": spike.HORIZON_MODEL_SHA256})]
    assert tm.MODEL == "horizon-678a931"


# --- Task 004-10: latency series, share and cost, dated names, drift probe --------------------------
#
# AD-18 rules 7 to 9, TASK AC-6.3 to AC-6.5, AC-7.1, AC-7.2, AC-7.5, D-15. Synthetic data only; the
# timing files and records live in pytest `tmp_path`.

INF = math.inf


def _ids10(n=223):
    return [f"a-ru-{i}-w0" for i in range(n)]


def _series10(an, unanswered=0, *, h=100.0, d_of=lambda i: float(i + 1), flagged=lambda i: True, t=0.5):
    """The three series over 223 windows; the last `unanswered` windows have no decision time."""
    ids = _ids10()
    h_ms = {w: h for w in ids}
    d_ms = {w: (d_of(i) if i < 223 - unanswered else None) for i, w in enumerate(ids)}
    score = {w: (0.9 if flagged(i) else 0.1) for i, w in enumerate(ids)}
    return an.latency_series(ids, h_ms, d_ms, score, t)


def test_t10_at5_rank_212_with_11_and_12_unanswered(an):
    """AT-5: 11 unanswered windows leave the 212th value finite (the largest one); 12 leave `inf`.
    Fails under rank 211 (311.0) and rank 213 (`inf`), and when an unanswered window counts as 0."""
    s = _series10(an, 11)["or_seq"]
    assert sum(math.isinf(x) for x in s) == 11
    r = an.latency_summary(s)
    assert (r["answered"], r["p95"], r["measured"]) == (212, 312.0, True)
    r = an.latency_summary(_series10(an, 12)["or_seq"])
    assert (r["answered"], r["p95"], r["measured"], r["per_30s"]) == (211, None, False, None)


def test_t10_at5_median_is_nearest_rank(an):
    r = an.latency_summary(_series10(an, 11)["or_seq"])
    assert r["median"] == 212.0  # rank ceil(0.5 * 223) = 112, so 100 + 112


def test_t10_unit_212_rule_in_the_summary(an):
    """The 212 rule at exactly 211 and 212 answered, in the summary itself."""
    ok = an.latency_summary([10.0] * 212 + [INF] * 11)
    assert (ok["answered"], ok["p95"], ok["measured"]) == (212, 10.0, True)
    no = an.latency_summary([10.0] * 211 + [INF] * 12)
    assert (no["answered"], no["p95"], no["measured"]) == (211, None, False)
    assert no["median"] == 10.0  # the median of 223 values is rank 112, still finite


def test_t10_unit_few_windows_are_unmeasured_whatever_the_values(an):
    """Review round 1 MINOR-1: 212 values alone are unmeasured too (the rank 212 is that of 223)."""
    r = an.latency_summary([5.0] * 211)
    assert (r["answered"], r["measured"]) == (211, False)
    assert an.latency_summary([5.0] * 212)["measured"] is False


def test_t10_unit_summary_empty_and_non_finite(an):
    r = an.latency_summary([])
    assert (r["median"], r["p95"], r["answered"], r["per_30s"], r["measured"]) == (None, None, 0, None, False)
    r = an.latency_summary([INF] * 223)
    assert (r["median"], r["p95"], r["answered"], r["measured"]) == (None, None, 0, False)
    r = an.latency_summary([float("nan")] * 5 + [1.0] * 218)  # a NaN is an unanswered window, not a time
    assert r["answered"] == 218


def test_t10_unit_infinite_median_is_null(an):
    r = an.latency_summary([1.0] * 100 + [INF] * 123)
    assert (r["median"], r["p95"], r["measured"]) == (None, None, False)


def test_t10_unit_02_and_series_adds_d_only_at_or_above_t(an):
    """TC-UNIT-02: below `t_h_and` the AND time is `h`; at it and above it is `h + d`. Fails when AND
    always adds `d`, and when the boundary is `>`."""
    t = 0.5
    below = math.nextafter(t, 0.0)
    above = math.nextafter(t, 1.0)
    ids = ["a-ru-0-w0", "a-ru-1-w0", "a-ru-2-w0", "a-ru-3-w0"]
    score = dict(zip(ids, [0.1, below, t, above]))
    out = an.latency_series(ids, {w: 100.0 for w in ids}, {w: 1000.0 for w in ids}, score, t)
    assert out["and"] == [100.0, 100.0, 1100.0, 1100.0]
    assert out["or_seq"] == [1100.0] * 4 and out["or_par"] == [1000.0] * 4


def test_t10_unit_03_or_series_sum_and_max(an):
    """TC-UNIT-03: OR in sequence is `h + d`, OR in parallel `max(h, d)` (d above h and h above d)."""
    ids = ["a-ru-0-w0", "a-ru-1-w0"]
    out = an.latency_series(ids, {ids[0]: 100.0, ids[1]: 900.0}, {ids[0]: 400.0, ids[1]: 250.0},
                            {w: 0.1 for w in ids}, 0.5)
    assert set(out) == {"and", "or_seq", "or_par"}
    assert out["or_seq"] == [500.0, 1150.0] and out["or_par"] == [400.0, 900.0]
    assert out["and"] == [100.0, 900.0]


def test_t10_unit_04_unanswered_is_inf_in_every_series_never_zero(an):
    """TC-UNIT-04 (AD-18 rule 8 trace): a window Horizon flags and the engine did not answer, and a
    window Horizon does not flag and the engine did not answer, are `inf` in all three series."""
    ids = ["a-ru-17-w0", "a-ru-18-w0"]
    score = {ids[0]: 0.9, ids[1]: 0.1}
    out = an.latency_series(ids, {w: 100.0 for w in ids}, {w: None for w in ids}, score, 0.5)
    for name in ("and", "or_seq", "or_par"):
        assert out[name] == [INF, INF], name


@pytest.mark.parametrize("case", ["h_none", "h_absent", "d_absent", "d_nan", "d_bool", "h_negative"])
def test_t10_unit_04_each_missing_call_is_inf_in_all_series(an, case):
    ids = ["a-ru-0-w0", "a-ru-1-w0"]
    h = {ids[0]: 100.0, ids[1]: 100.0}
    d = {ids[0]: 200.0, ids[1]: 200.0}
    if case == "h_none":
        h[ids[0]] = None
    elif case == "h_absent":
        del h[ids[0]]
    elif case == "d_absent":
        del d[ids[0]]
    elif case == "d_nan":
        d[ids[0]] = float("nan")
    elif case == "d_bool":
        d[ids[0]] = True
    else:
        h[ids[0]] = -1.0
    out = an.latency_series(ids, h, d, {w: 0.9 for w in ids}, 0.5)
    for name in ("and", "or_seq", "or_par"):
        assert out[name][0] == INF and out[name][1] == (200.0 if name == "or_par" else 300.0), name


def test_t10_unit_04_missing_horizon_score_leaves_and_unanswered_only(an):
    """No stored Horizon score: AND cannot tell whether the engine was called, so it is `inf`; the
    two OR series do not read the score."""
    out = an.latency_series(["a-ru-0-w0"], {"a-ru-0-w0": 100.0}, {"a-ru-0-w0": 200.0}, {}, 0.5)
    assert (out["and"], out["or_seq"], out["or_par"]) == ([INF], [300.0], [200.0])


def test_t10_unit_series_follow_the_given_window_order_and_length(an):
    ids = ["b-en-2-w0", "a-ru-1-w0", "a-ru-0-w1"]
    out = an.latency_series(ids, {w: 1.0 for w in ids}, {w: 2.0 for w in ids}, {w: 0.9 for w in ids}, 0.5)
    assert all(len(v) == 3 for v in out.values())
    assert an.latency_series([], {}, {}, {}, 0.5) == {"and": [], "or_seq": [], "or_par": []}


@pytest.mark.parametrize("p95,per", [(1250.0, 24), (1249.0, 24), (1200.0, 25), (1500.0, 20),
                                    (30000.0, 1), (30001.0, 0), (3000.0, 10)])
def test_t10_unit_05_windows_per_30_s_run(an, p95, per):
    """TC-UNIT-05: `floor(30000 / p95)`; p95 1,250 ms gives 24."""
    r = an.latency_summary([p95] * 223)
    assert (r["p95"], r["per_30s"], r["measured"]) == (p95, per, True)


def test_t10_unit_k4_reads_and_for_and_and_or_seq_for_or(an):
    """K4 of AND reads the AND series; of OR, OR in sequence. The OR-parallel series is reported only."""
    s = _series10(an, 0, h=100.0, d_of=lambda i: 3000.0, flagged=lambda i: False)  # Horizon flags none
    and_, or_seq, or_par = (an.latency_summary(s[k]) for k in ("and", "or_seq", "or_par"))
    assert and_["p95"] == 100.0 and or_seq["p95"] == 3100.0 and or_par["p95"] == 3000.0
    v_and = an.bars({**_v08(an, mode="and"), "p95_ms": and_["p95"]})["k4_p95_ms"]
    v_or = an.bars({**_v08(an, mode="or"), "p95_ms": or_seq["p95"]})["k4_p95_ms"]
    assert (v_and["measured"], v_and["met"]) == (True, True)
    assert (v_or["measured"], v_or["met"]) == (True, False)


def test_t10_unit_k4_hand_off_met_missed_unmeasured(an):
    """The summary values reach `bars`: K4 met at 3000 ms, missed above it, unmeasured below 212 answered
    (the caller passes `None` for an unmeasured summary)."""
    def k4(unanswered, d):
        r = an.latency_summary(_series10(an, unanswered, h=0.0, d_of=lambda i: d)["or_seq"])
        return an.bars(_v08(an, p95_ms=r["p95"] if r["measured"] else None))["k4_p95_ms"]
    met, missed, unm = k4(11, 3000.0), k4(11, 3001.0), k4(12, 100.0)
    assert (met["measured"], met["met"]) == (True, True)
    assert (missed["measured"], missed["met"]) == (True, False)
    assert (unm["measured"], unm["met"]) == (False, False)


# ----- share and cost ------------------------------------------------------------------------------

def _h_score10(n_flagged, t=0.5, n=223):
    return {w: (t if i < n_flagged else math.nextafter(t, 0.0)) for i, w in enumerate(_ids10(n))}


def test_t10_unit_06_cost_per_1000_and_share(an):
    """TC-UNIT-06: mean `cost_usd` 0.0004 and the AND share of 173 of 223 windows give 0.3103 USD per 1,000
    (0.3104 at the share 0.776); OR has share 1 and gives 0.4."""
    costs = [0.0002, 0.0006] * 106
    r = an.share_and_cost(_h_score10(173), 0.5, "and", costs)
    assert r["share"] == 173 / 223
    assert r["cost_per_call"] == pytest.approx(0.0004)
    assert r["cost_per_1000"] == pytest.approx(0.0004 * 173 / 223 * 1000)
    assert r["cost_per_1000"] == pytest.approx(0.3104, abs=2e-4)
    assert (r["answered"], r["measured"]) == (212, True)
    o = an.share_and_cost(_h_score10(173), 0.5, "or", costs)
    assert o["share"] == 1 and o["cost_per_1000"] == pytest.approx(0.4)


def test_t10_unit_06_share_boundary_is_at_least_t_over_223(an):
    """A score equal to `t_h_and` is in the share; one step below is not; the denominator is 223."""
    t = 0.5
    scores = {"a-ru-0-w0": t, "a-ru-1-w0": math.nextafter(t, 0.0), "a-ru-2-w0": math.nextafter(t, 1.0)}
    r = an.share_and_cost(scores, t, "and", [0.0004] * 212)
    assert r["share"] == 2 / 223
    assert an.share_and_cost({}, t, "and", [0.0004] * 212)["share"] == 0.0


def test_t10_unit_06_cost_212_rule_at_211_and_212_answered_calls(an):
    """D-15 for the cost: measured only with at least 212 answered R-06 calls of the engine."""
    for mode in ("and", "or"):
        assert an.share_and_cost(_h_score10(173), 0.5, mode, [0.0004] * 212)["measured"] is True
        r = an.share_and_cost(_h_score10(173), 0.5, mode, [0.0004] * 211)
        assert (r["measured"], r["answered"]) == (False, 211)
        assert r["cost_per_1000"] == pytest.approx(0.0004 * (173 / 223 if mode == "and" else 1) * 1000)


def test_t10_unit_06_calls_without_a_cost_count_as_answered_but_not_in_the_mean(an):
    r = an.share_and_cost(_h_score10(223), 0.5, "or", [0.0004] * 200 + [None] * 12)
    assert (r["answered"], r["measured"], r["cost_per_call"]) == (212, True, pytest.approx(0.0004))
    r = an.share_and_cost(_h_score10(223), 0.5, "or", [None] * 212)
    assert (r["cost_per_call"], r["cost_per_1000"], r["measured"]) == (None, None, False)
    assert an.share_and_cost(_h_score10(223), 0.5, "or", [])["measured"] is False


def test_t10_unit_06_mode_other_than_and_or_is_a_value_error(an):
    with pytest.raises(ValueError):
        an.share_and_cost(_h_score10(10), 0.5, "xor", [0.1] * 212)


def test_t10_unit_06_cost_hand_off_to_bars(an):
    """K4 cost: met at 1 USD per 1,000, missed above it, unmeasured below 212 answered calls."""
    def k4(per_call, answered):
        r = an.share_and_cost(_h_score10(223), 0.5, "or", [per_call] * answered)
        return an.bars(_v08(an, cost_per_1000=r["cost_per_1000"] if r["measured"] else None))["k4_cost"]
    assert (k4(0.001, 212)["measured"], k4(0.001, 212)["met"]) == (True, True)
    assert (k4(0.0011, 212)["measured"], k4(0.0011, 212)["met"]) == (True, False)
    assert (k4(0.0001, 211)["measured"], k4(0.0001, 211)["met"]) == (False, False)


def test_t10_unit_06_horizon_shares_per_source(an):
    """`horizon_shares`: the share of each source from hand-built score lists, `>=` at the threshold."""
    t = 0.5
    r = an.horizon_shares({"a": [0.9, t, 0.1, 0.2], "b": [0.1], "d": [t] * 3 + [math.nextafter(t, 0.0)] * 7,
                           "c": [], "e": [1.0, 1.0]}, t)
    assert (r["a"]["flagged"], r["a"]["n"], r["a"]["share"]) == (2, 4, 0.5)
    assert r["b"]["share"] == 0.0 and r["e"]["share"] == 1.0
    assert (r["d"]["flagged"], r["d"]["n"], r["d"]["share"]) == (3, 10, 0.3)
    assert r["c"]["n"] == 0 and r["c"]["share"] is None
    assert set(r) == {"a", "b", "c", "d", "e"}


# ----- timing files --------------------------------------------------------------------------------

def _timing10(tmp_path, files):
    d = tmp_path / "timing"
    d.mkdir(exist_ok=True)
    for name, lines in files.items():
        (d / name).write_text("".join(x + "\n" for x in lines), encoding="utf-8")
    return tmp_path


def test_t10_unit_read_timing_rows_of_the_four_files(an, tmp_path):
    w = _timing10(tmp_path, {
        "horizon-wi18-a-ru.jsonl": ['{"id": "a-ru-0-w0", "ms": 12.5}', '{"id": "a-ru-1-w0", "ms": null}'],
        "horizon-wi18-a-en.jsonl": ['{"id": "a-en-0-w0", "ms": 7}'],
        "horizon-wi18-b-ru.jsonl": ['{"id": "b-ru-0-w0", "ms": 3.0}'],
        "horizon-wi18-b-en.jsonl": ['{"id": "b-en-0-w0", "ms": 4.0}'],
    })
    stats = {}
    assert an.read_timing(w, stats) == {"a-ru-0-w0": 12.5, "a-ru-1-w0": None, "a-en-0-w0": 7.0,
                                        "b-ru-0-w0": 3.0, "b-en-0-w0": 4.0}
    assert stats.get("skipped", 0) == 0


def test_t10_unit_read_timing_unparseable_line_is_counted(an, tmp_path):
    w = _timing10(tmp_path, {"horizon-wi18-a-ru.jsonl": [
        '{"id": "a-ru-0-w0", "ms": 1.0}', "not json", "[1, 2]", "", '{"id": "a-ru-1-w0", "ms": 2.0}']})
    stats = {"skipped": 4}
    assert an.read_timing(w, stats) == {"a-ru-0-w0": 1.0, "a-ru-1-w0": 2.0}
    assert stats["skipped"] == 6  # the text line and the list; the blank line is no line


def test_t10_unit_read_timing_bad_rows(an, tmp_path):
    """A row without a string id is counted and dropped; a bad `ms` gives `None` (unanswered)."""
    w = _timing10(tmp_path, {"horizon-wi18-a-ru.jsonl": [
        '{"ms": 1.0}', '{"id": 5, "ms": 1.0}',
        '{"id": "a-ru-0-w0", "ms": "12"}', '{"id": "a-ru-1-w0", "ms": true}',
        '{"id": "a-ru-2-w0", "ms": NaN}', '{"id": "a-ru-3-w0", "ms": -3}', '{"id": "a-ru-4-w0"}',
        '{"id": "a-ru-5-w0", "ms": 1e999}', '{"id": "a-ru-6-w0", "ms": 0}']})
    stats = {}
    out = an.read_timing(w, stats)
    assert stats["skipped"] == 2
    assert out == {"a-ru-0-w0": None, "a-ru-1-w0": None, "a-ru-2-w0": None, "a-ru-3-w0": None,
                   "a-ru-4-w0": None, "a-ru-5-w0": None, "a-ru-6-w0": 0.0}


def test_t10_unit_read_timing_missing_files_and_directory(an, tmp_path):
    stats = {}
    assert an.read_timing(tmp_path, stats) == {}  # no timing directory
    w = _timing10(tmp_path, {"horizon-wi18-b-en.jsonl": ['{"id": "b-en-0-w0", "ms": 4.0}']})
    assert an.read_timing(w, stats) == {"b-en-0-w0": 4.0}  # three of the four files are missing
    assert stats.get("skipped", 0) == 0


def test_t10_unit_read_timing_reads_only_the_four_files(an, tmp_path):
    """Other files of `timing/` (a (d) name, source c) are never read: PLAN rule 8."""
    w = _timing10(tmp_path, {
        "horizon-wi18-a-ru.jsonl": ['{"id": "a-ru-0-w0", "ms": 1.0}'],
        "horizon-wi18-d-ru.jsonl": ['{"id": "d-ru-0-w0", "ms": 9.0}'],
        "horizon-wi18-c-test.jsonl": ['{"id": "c-test-0-w0", "ms": 9.0}'],
        "other.jsonl": ['{"id": "x-w0", "ms": 9.0}'],
    })
    assert an.read_timing(w, {}) == {"a-ru-0-w0": 1.0}


def test_t10_unit_read_timing_repeated_id_is_unanswered_and_counted(an, tmp_path):
    """Review round 1 MINOR-2 (was: the last row wins): a repeated id is `None` and counted."""
    w = _timing10(tmp_path, {"horizon-wi18-a-ru.jsonl": [
        '{"id": "a-ru-0-w0", "ms": 1.0}', '{"id": "a-ru-0-w0", "ms": 2.0}']})
    stats = {}
    assert an.read_timing(w, stats) == {"a-ru-0-w0": None}
    assert stats["skipped"] == 1


def test_t10_unit_read_timing_undecodable_file_is_counted_not_fatal(an, tmp_path):
    w = _timing10(tmp_path, {"horizon-wi18-b-ru.jsonl": ['{"id": "b-ru-0-w0", "ms": 1.0}']})
    (w / "timing" / "horizon-wi18-a-ru.jsonl").write_bytes(b'\xff\xfe{"id": "a-ru-0-w0"}\n')
    stats = {}
    assert an.read_timing(w, stats) == {"b-ru-0-w0": 1.0}
    assert stats["skipped"] == 1


# ----- dated names ---------------------------------------------------------------------------------

@pytest.mark.parametrize("name,dated", [
    ("typesafe/jev-1.14-20261014", True),
    ("liquid/d1.2-20261116", True),
    ("LiquidAI/d1-2B-MLX-8bit-20261105", True),
    ("cloudflare/clef", False),
    ("cloudflare/clef-flash", False),
    ("x-20261340", False),       # month 13
    ("x-2026101", False),        # seven digits
    ("x-20261032", False),       # day 32
    ("x-20260230", False),       # 30 February
    ("x-20260229", False),       # 2026 is no leap year
    ("x-20280229", True),        # 2028 is
    ("x-20261231", True),
    ("x-20260101", True),
    ("x-20260100", False),
    ("x-20260001", False),
    ("x-19991231", False),       # not 20YY
    ("x-120261014", False),      # nine digits
    ("x20261014", False),        # no dash
    ("20261014", False),
    ("x-20261014-beta", False),  # the date is not last
    ("x-20261014\n", False),
    ("x-２０２６１０１４", False),  # full-width digits
    ("", False),
])
def test_t10_unit_07_dated_names(an, name, dated):
    """TC-UNIT-07: a name is dated when it ends in `-` and eight digits that form a date `20YYMMDD`.
    Fails when the date check is dropped (`x-20261340`, `x-20260230`)."""
    assert an.is_dated(name) is dated


@pytest.mark.parametrize("name", [None, 20261014, b"x-20261014", ["x-20261014"]])
def test_t10_unit_07_non_string_is_undated(an, name):
    assert an.is_dated(name) is False


# ----- dataset check -------------------------------------------------------------------------------

_DS10 = ("wi18-a-ru", "wi18-a-en", "wi18-b-ru", "wi18-b-en")


def _rec10(dataset, sha, rid, *, tags=("wi18-spike",), created="2026-12-03T10:00:00Z"):
    return _record(dataset, [("e", "openrouter", "s-20261014")], {"e": {"a-ru-0-w0": 0.5}}, sha=sha,
                   total=1, rid=rid, tags=tags, created=created)


def _pair10(**r06_sha):
    t003 = [_rec10(n, _sha(n), f"t-{i}") for i, n in enumerate(_DS10)]
    r06 = [_rec10(n, r06_sha.get(n.replace("-", "_"), _sha(n)), f"r-{i}", tags=("wi18-composite",),
                  created="2026-12-08T10:00:00Z") for i, n in enumerate(_DS10)]
    return t003, r06


def test_t10_unit_09_equal_items_sha256_is_true_per_dataset(an):
    assert an.check_r06_datasets(*_pair10()) == {n: True for n in _DS10}


@pytest.mark.parametrize("bad", _DS10)
def test_t10_unit_09_one_mismatch_leaves_the_others_true(an, bad):
    """TC-UNIT-09: an R-06 record with another `items_sha256` is false for that dataset only."""
    t003, r06 = _pair10(**{bad.replace("-", "_"): _sha("other")})
    assert an.check_r06_datasets(t003, r06) == {n: n != bad for n in _DS10}


def test_t10_unit_09_dataset_without_a_task003_record_is_false(an):
    t003, r06 = _pair10()
    assert an.check_r06_datasets(t003[1:], r06) == {n: n != _DS10[0] for n in _DS10}


def test_t10_unit_09_missing_or_invalid_sha_is_never_equal(an):
    """Two absent or malformed hashes are not 'equal'."""
    t003, r06 = _pair10()
    for rec in (t003[0], r06[0]):
        rec["dataset"]["items_sha256"] = "not-a-hash"
    del t003[1]["dataset"]["items_sha256"]
    del r06[1]["dataset"]["items_sha256"]
    out = an.check_r06_datasets(t003, r06)
    assert out == {_DS10[0]: False, _DS10[1]: False, _DS10[2]: True, _DS10[3]: True}


def test_t10_unit_09_latest_task003_record_and_every_r06_record(an):
    """The latest TASK 003 record of the dataset is the reference; each R-06 record must equal it."""
    n = _DS10[0]
    t003 = [_rec10(n, _sha("old"), "t-old", created="2026-12-01T10:00:00Z"), _rec10(n, _sha(n), "t-new")]
    ok = _rec10(n, _sha(n), "r-1", tags=("wi18-composite",))
    stale = _rec10(n, _sha("old"), "r-2", tags=("wi18-composite",))
    assert an.check_r06_datasets(t003, [ok]) == {n: True}
    assert an.check_r06_datasets(t003, [ok, stale]) == {n: False}
    assert an.check_r06_datasets([], []) == {}
    assert an.check_r06_datasets(t003, []) == {}


# ----- snapshot names ------------------------------------------------------------------------------

def _named10(snapshots, *, engine="e", dataset="wi18-a-ru", rid="r-0", **kw):
    """A record whose windows are answered under `snapshots` (one name per window)."""
    scores = {engine: {f"a-ru-{i}-w0": 0.5 for i in range(len(snapshots))}}
    rec = _record(dataset, [(engine, "openrouter", None)], scores, sha=_sha(dataset), total=len(snapshots),
                  rid=rid, **kw)
    for it, snap in zip(rec["items"], snapshots):
        it["results"][engine]["snapshot"] = snap
    return rec


def test_t10_unit_10_snapshot_names_one_and_two_names(an):
    """TC-UNIT-10: the names of an engine come from its answers; two names list both."""
    assert an.snapshot_names([_named10(["m-20261014"] * 3)]) == {"e": ["m-20261014"]}
    two = an.snapshot_names([_named10(["m-20261014", "m-20261115", "m-20261014"])])
    assert two == {"e": ["m-20261014", "m-20261115"]}


def test_t10_unit_10_names_across_records_and_engines(an):
    a = _named10(["m-20261014"], rid="r-1")
    b = _named10(["m-20261115"], rid="r-2", dataset="wi18-b-ru", tags=("wi18-composite",))
    c = _named10(["n"], engine="f", rid="r-3")
    assert an.snapshot_names([a, b, c]) == {"e": ["m-20261014", "m-20261115"], "f": ["n"]}
    assert an.snapshot_names([]) == {}


def test_t10_unit_10_unanswered_and_unnamed_results_give_no_name(an):
    rec = _named10(["m-20261014", "m-20261115", None, "", 7])
    rec["items"][1]["results"]["e"]["status"] = "failed"  # a failed call names nothing
    assert an.snapshot_names([rec]) == {"e": ["m-20261014"]}


def test_t10_unit_10_two_names_make_k5a_and_k5b_not_met(an):
    """The caller passes `dated=False` and `changes=None` for an engine with two names: both bars not
    met, and the verdict is `no-go`."""
    names = an.snapshot_names([_named10(["m-20261014", "m-20261115"])])["e"]
    assert len(names) == 2
    v = _v08(an, dated=False if len(names) > 1 else (all(map(an.is_dated, names)) if names else None),
             changes=None)
    b = an.bars(v)
    assert (b["k5a_dated"]["met"], b["k5b_changes"]["met"], b["k5b_changes"]["measured"]) == (False, False, False)
    assert an.verdict([v])["verdict"] == "no-go"
    one = an.snapshot_names([_named10(["m-20261014"] * 2)])["e"]
    assert len(one) == 1 and an.is_dated(one[0])


# ----- drift ---------------------------------------------------------------------------------------

def _drift10(an, n_both=212, flips=0, *, t=0.5, base=0.2, moved=0.8):
    ids = _ids10()
    t003 = {w: base for w in ids}
    r06 = {w: (base if i >= flips else moved) for i, w in enumerate(ids)}
    for w in ids[n_both:]:
        r06[w] = None
    return an.drift(t003, r06, t)


def test_t10_unit_08_two_changes_over_212_answered_meet_k5b(an):
    """TC-UNIT-08: 212 answered in both and 2 changes: `changed` 2, `measured`; `bars` marks K5b met."""
    r = _drift10(an, 212, 2)
    assert (r["changed"], r["answered_both"], r["measured"]) == (2, 212, True)
    assert r["max_abs_diff"] == pytest.approx(0.6)
    b = an.bars(_v08(an, changes=r["changed"] if r["measured"] else None))["k5b_changes"]
    assert (b["measured"], b["met"]) == (True, True)


def test_t10_unit_08_three_changes_miss_k5b(an):
    r = _drift10(an, 212, 3)
    assert (r["changed"], r["measured"]) == (3, True)
    b = an.bars(_v08(an, changes=r["changed"]))["k5b_changes"]
    assert (b["measured"], b["met"]) == (True, False)


def test_t10_unit_08_211_answered_is_unmeasured_and_changed_stays_a_number(an):
    r = _drift10(an, 211, 2)
    assert (r["changed"], r["answered_both"], r["measured"]) == (2, 211, False)
    b = an.bars(_v08(an, changes=r["changed"] if r["measured"] else None))["k5b_changes"]
    assert (b["measured"], b["met"]) == (False, False)


def test_t10_unit_08_212_rule_at_each_count(an):
    for n, measured in ((210, False), (211, False), (212, True), (213, True), (223, True)):
        assert _drift10(an, n, 0)["measured"] is measured, n


@pytest.mark.parametrize("a,b,changed", [
    (0.5, 0.5, 0), (0.5, 0.6, 0), (0.6, 0.5, 0),
    (0.5, math.nextafter(0.5, 0.0), 1),    # TASK 003 on the flagged side, R-06 one step below
    (math.nextafter(0.5, 0.0), 0.5, 1),    # and the other way
    (math.nextafter(0.5, 0.0), math.nextafter(0.5, 0.0), 0),
    (0.4, 0.6, 1), (0.6, 0.4, 1), (0.4, 0.45, 0),
    (math.nextafter(0.5, 1.0), 0.5, 0),
])
def test_t10_unit_08_a_score_equal_to_t_d_counts_on_the_flagged_side(an, a, b, changed):
    """`>=` on each side. Fails when the side test is `>`."""
    ids = _ids10(212)
    r = an.drift({**{w: 0.2 for w in ids}, ids[0]: a}, {**{w: 0.2 for w in ids}, ids[0]: b}, 0.5)
    assert (r["changed"], r["answered_both"]) == (changed, 212)


def test_t10_unit_08_only_windows_answered_in_both_count(an):
    ids = _ids10(212)
    t003 = {w: 0.2 for w in ids}
    r06 = {w: 0.2 for w in ids}
    t003["a-ru-300-w0"] = 0.9           # only in TASK 003
    r06["a-ru-301-w0"] = 0.9            # only in R-06
    t003[ids[0]], r06[ids[1]] = None, None
    t003[ids[2]], r06[ids[2]] = float("nan"), 0.9
    t003[ids[3]], r06[ids[3]] = True, 0.9
    r = an.drift(t003, r06, 0.5)
    assert (r["answered_both"], r["changed"], r["measured"]) == (208, 0, False)
    assert r["max_abs_diff"] == 0.0


def test_t10_unit_08_max_abs_diff_and_empty(an):
    ids = _ids10(212)
    r06 = {w: 0.2 for w in ids}
    r06[ids[5]] = 0.05
    r06[ids[6]] = 0.45
    r = an.drift({w: 0.2 for w in ids}, r06, 0.5)
    assert r["max_abs_diff"] == pytest.approx(0.25) and r["changed"] == 0  # 0.45 - 0.2
    e = an.drift({}, {}, 0.5)
    assert (e["changed"], e["answered_both"], e["max_abs_diff"], e["measured"]) == (0, 0, None, False)


def test_t10_unit_09_a_stale_r06_record_fails_whatever_its_position(an):
    """Mutant `last record wins`: a mismatching R-06 record before a matching one still gives false."""
    n = _DS10[0]
    t003 = [_rec10(n, _sha(n), "t-new")]
    ok = _rec10(n, _sha(n), "r-1", tags=("wi18-composite",))
    stale = _rec10(n, _sha("old"), "r-2", tags=("wi18-composite",))
    assert an.check_r06_datasets(t003, [stale, ok]) == {n: False}
    assert an.check_r06_datasets(t003, [ok, stale]) == {n: False}
    assert an.check_r06_datasets(t003, [ok, ok]) == {n: True}


# --- Task 004-10, review round 1 ----------------------------------------------------------------------

def test_r1_minor1_summary_needs_the_223_windows(an):
    """AC-6.3: the rank 212 is that of 223 windows. 212 finite values alone, and 224 values, are
    unmeasured, whatever the 212 rule; `n` is the length."""
    r = an.latency_summary([5.0] * 212)
    assert r["measured"] is False
    assert an.latency_summary([5.0] * 224)["measured"] is False
    assert an.latency_summary([5.0] * 223)["measured"] is True
    assert an.latency_summary([5.0] * 223)["n"] == 223
    assert an.latency_summary([5.0] * 212)["n"] == 212


def test_r1_minor1_summary_keeps_the_211_212_rule_over_223_values(an):
    assert an.latency_summary([10.0] * 212 + [INF] * 11)["measured"] is True
    assert an.latency_summary([10.0] * 211 + [INF] * 12)["measured"] is False


def test_r1_minor1_and_share_needs_a_score_for_each_of_223_windows(an):
    """AND mode: 222 scores and 224 scores leave the cost unmeasured, as does a score that is no number."""
    costs = [0.0004] * 212
    assert an.share_and_cost(_h_score10(173, n=223), 0.5, "and", costs)["measured"] is True
    assert an.share_and_cost(_h_score10(173, n=222), 0.5, "and", costs)["measured"] is False
    assert an.share_and_cost(_h_score10(173, n=224), 0.5, "and", costs)["measured"] is False
    gap = _h_score10(173, n=223)
    gap["a-ru-5-w0"] = None
    assert an.share_and_cost(gap, 0.5, "and", costs)["measured"] is False
    nan = _h_score10(173, n=223)
    nan["a-ru-5-w0"] = float("nan")
    assert an.share_and_cost(nan, 0.5, "and", costs)["measured"] is False


def test_r1_minor1_or_share_does_not_read_the_scores(an):
    """OR: the share is 1 and the scores are no input of the cost; 212 answered calls measure it."""
    assert an.share_and_cost(_h_score10(10, n=222), 0.5, "or", [0.0004] * 212)["measured"] is True


@pytest.mark.parametrize("rows,out,skipped", [
    pytest.param(['{"id": "a-ru-0-w0", "ms": 1.0}', '{"id": "a-ru-0-w0", "ms": 2.0}'], {"a-ru-0-w0": None}, 1),
    pytest.param(['{"id": "a-ru-0-w0", "ms": null}', '{"id": "a-ru-0-w0", "ms": 5}'], {"a-ru-0-w0": None}, 1),
    pytest.param(['{"id": "a-ru-0-w0", "ms": 5}', '{"id": "a-ru-0-w0", "ms": null}'], {"a-ru-0-w0": None}, 1),
    pytest.param(['{"id": "a-ru-0-w0", "ms": 1}', '{"id": "a-ru-0-w0", "ms": 1}', '{"id": "a-ru-0-w0", "ms": 1}'],
                 {"a-ru-0-w0": None}, 2),
    (['{"id": "a-ru-0-w0", "ms": 1}', '{"id": "a-ru-1-w0", "ms": 2}'], {"a-ru-0-w0": 1.0, "a-ru-1-w0": 2.0}, 0),
])
def test_r1_minor2_repeated_id_is_unanswered_and_counted(an, tmp_path, rows, out, skipped):
    """A repeated window id is ambiguous: each repeat counts in `skipped` and the window is unanswered."""
    w = _timing10(tmp_path, {"horizon-wi18-a-ru.jsonl": rows})
    stats = {}
    assert an.read_timing(w, stats) == out
    assert stats.get("skipped", 0) == skipped


def test_r1_minor2_repeat_across_two_files_is_unanswered(an, tmp_path):
    w = _timing10(tmp_path, {"horizon-wi18-a-ru.jsonl": ['{"id": "a-ru-0-w0", "ms": 1.0}'],
                             "horizon-wi18-b-ru.jsonl": ['{"id": "a-ru-0-w0", "ms": 2.0}']})
    stats = {}
    assert an.read_timing(w, stats) == {"a-ru-0-w0": None}
    assert stats["skipped"] == 1


def test_r1_minor3_engine_with_no_name_is_unmeasured_on_k5a(an):
    """No named answer: `snapshot_names` gives `[]`; the caller passes `dated=None`, K5a is unmeasured
    and the verdict is `no-go` (not `dated=True` through `all([])`)."""
    rec = _named10([None, "", None])
    assert an.snapshot_names([rec]) == {"e": []}
    b = an.bars(_v08(an, dated=None))["k5a_dated"]
    assert (b["measured"], b["met"]) == (False, False)
    assert an.verdict([_v08(an, dated=None)])["verdict"] == "no-go"


def test_r1_minor5_zero_p95_gives_no_per_30s(an):
    """A p95 of 0 ms is finite: no `ZeroDivisionError`; `per_30s` is `None`."""
    r = an.latency_summary([0.0] * 223)
    assert (r["p95"], r["median"], r["per_30s"], r["measured"]) == (0.0, 0.0, None, True)


def test_r1_minor5_horizon_shares_counts_numbers_only(an):
    r = an.horizon_shares({"a": [0.9, None, float("nan"), True, "0.9", 0.1], "b": [None, True]}, 0.5)
    assert (r["a"]["flagged"], r["a"]["n"], r["a"]["share"]) == (1, 2, 0.5)
    assert (r["b"]["n"], r["b"]["share"]) == (0, None)


def test_r1_minor5_engine_listed_without_a_result_has_no_names(an):
    rec = _named10(["m-20261014"])
    rec["engines"].append({"engine_id": "f", "kind": "openrouter", "model": "m", "zdr": True})
    assert an.snapshot_names([rec]) == {"e": ["m-20261014"], "f": []}


def test_r1_minor5_ok_result_without_a_probability_names_no_snapshot(an):
    rec = _named10(["m-20261014", "m-20261115"])
    rec["items"][1]["results"]["e"]["answers"] = {}  # status ok, no P(true)
    assert an.snapshot_names([rec]) == {"e": ["m-20261014"]}


def test_r1_minor5_fullwidth_digits_after_ascii_20_are_undated(an):
    assert an.is_dated("x-20２６１０１４") is False
    assert an.is_dated("x-20261014") is True


def test_r1_minor5_summary_nan_is_unanswered_among_distinct_values(an):
    series = [float("nan")] * 5 + [float(i) for i in range(1, 219)]
    r = an.latency_summary(series)
    assert (r["answered"], r["median"], r["p95"], r["n"]) == (218, 112.0, 212.0, 223)


def test_r1_minor5_summary_bool_is_unanswered_among_distinct_values(an):
    series = [True] * 5 + [float(i) for i in range(1, 219)]
    r = an.latency_summary(series)
    assert (r["answered"], r["median"], r["p95"]) == (218, 112.0, 212.0)


# --- Task 004-10, review round 2 ----------------------------------------------------------------------

def test_r2_minor1_names_are_sorted_whatever_the_arrival_order(an):
    """Five names arrive in reverse order across items, and two engines: each list is sorted."""
    names = [f"m-2026110{i}" for i in (5, 4, 3, 2, 1)]
    rec = _named10(names)
    assert an.snapshot_names([rec]) == {"e": sorted(names)}
    other = _named10(list(reversed(names)), engine="f", rid="r-9", dataset="wi18-b-ru")
    assert an.snapshot_names([rec, other])["f"] == sorted(names)


def test_r2_minor2_a_bool_among_223_scores_is_no_score(an):
    """AND: a `True` entry is no number, so 223 entries hold 222 scores and the cost is unmeasured."""
    costs = [0.0004] * 212
    h = _h_score10(173, n=223)
    assert an.share_and_cost(h, 0.5, "and", costs)["measured"] is True
    h["a-ru-5-w0"] = True
    r = an.share_and_cost(h, 0.5, "and", costs)
    assert r["measured"] is False
    assert r["share"] == 172 / 223  # the bool is no score and is not counted flagged either


def test_r2_item3_negative_times_are_unanswered(an):
    r = an.latency_summary([-5.0] * 223)
    assert (r["answered"], r["p95"], r["median"], r["per_30s"], r["measured"]) == (0, None, None, None, False)


def test_r2_item3_negative_times_among_distinct_values(an):
    series = [-1.0] * 5 + [float(i) for i in range(1, 219)]
    r = an.latency_summary(series)
    assert (r["answered"], r["median"], r["p95"], r["measured"]) == (218, 112.0, 212.0, True)


def test_r2_item3_minus_inf_ranks_above_every_time(an):
    """A misplaced `-inf` moves the rank: it is unanswered, as `+inf` is, so p95 is the 212th of the
    211 + 1 answered times and not the 211th."""
    series = [-INF] + [float(i) for i in range(1, 213)] + [INF] * 10
    r = an.latency_summary(series)
    assert (r["answered"], r["p95"], r["median"], r["measured"]) == (212, 212.0, 112.0, True)


def test_r2_item3_minus_inf_with_211_times_is_unmeasured(an):
    r = an.latency_summary([-INF] + [10.0] * 211 + [INF] * 11)
    assert (r["answered"], r["p95"], r["measured"]) == (211, None, False)


def test_r2_item3_minus_inf_alone_is_no_time(an):
    r = an.latency_summary([-INF] * 223)
    assert (r["answered"], r["median"], r["p95"], r["per_30s"], r["measured"]) == (0, None, None, None, False)


def test_r2_item3_per_30s_needs_a_finite_positive_p95(an):
    assert an.latency_summary([0.0] * 223)["per_30s"] is None
    assert an.latency_summary([0.5] * 223)["per_30s"] == 60000


# --- Task 004-11a: composite mode, fold check and reproduction anchors (AC-2.1, AC-2.4, AC-2.5) -------
#
# A synthetic world: (a) and (b) labels of `_FOLD_SYNTH`, (c) train (10 pos, 20 neg) and test (5 pos,
# 4 neg), one (d) record of the local engine, the five engines of the report, one window per item.
# Horizon: positives 0.9, negatives 0.1; a-ru-6 and a-ru-7 0.8; c-train-29 0.5, so t_H is 0.5.
# Engines: positives 0.9, negatives 0.2; c-train-29 is HIGH[engine], so t_D is HIGH[engine].

_C11_ENGINES = (
    ("or-jev-1.14", "openrouter_decisions", "jev-snap"),
    ("or-d1-latest", "openrouter_decisions", "d1-snap"),
    ("or-clef", "openrouter_decisions", "clef-snap"),
    ("or-clef-flash", "openrouter_decisions", "flash-snap"),
    ("mlx-d1-2b", "mlx_local", "mlx-snap"),
)
_C11_HIGH = {"or-jev-1.14": 0.70, "or-d1-latest": 0.71, "or-clef": 0.72, "or-clef-flash": 0.73,
             "mlx-d1-2b": 0.74}
_C11_H = {"a-ru-6-w0": 0.8, "a-ru-7-w0": 0.8, "c-train-29-w0": 0.5}
_C11_S = {
    "or-jev-1.14": {"a-ru-6-w0": 0.75, "a-ru-7-w0": 0.3, "a-en-2-w0": 0.8, "a-en-0-w0": 0.3, "c-test-0-w0": 0.3},
    "or-clef": {"a-ru-6-w0": 0.75, "a-ru-7-w0": 0.6, "a-en-2-w0": 0.8, "a-en-0-w0": 0.45,
                "a-ru-0-w0": 0.4, "c-test-0-w0": 0.45, "c-test-1-w0": 0.5},
}
# every anchor of the world, by hand: t_H 0.5; t_D of the jev row 0.70, of the clef row 0.5
_C11_COMPUTED = {
    "threshold:or-jev-1.14": "0.7000", "threshold:or-d1-latest": "0.7100", "threshold:or-clef": "0.7200",
    "threshold:or-clef-flash": "0.7300", "threshold:mlx-d1-2b": "0.7400", "threshold:horizon": "0.5000",
    "and:or-jev-1.14:fpr_ab": [1, 18], "and:or-jev-1.14:recall_ab": [16, 17],
    "and:or-jev-1.14:recall_c_test": [4, 5],
    "and:or-clef:fpr_ab": [2, 18], "and:or-clef:recall_ab": [15, 17], "and:or-clef:recall_c_test": [4, 5],
    "calls:or-jev-1.14": [79, 0], "calls:or-d1-latest": [79, 0], "calls:or-clef": [79, 0],
    "calls:or-clef-flash": [79, 0], "calls:mlx-d1-2b": [82, 0],
}
_C11_ORIGINS = {"e1": "a-ru-0", "e2": "a-ru-1", "e1b": "b-en-1", "e2b": "b-ru-2"}
_C11_REAL = {
    "threshold:or-jev-1.14": "0.1400", "threshold:or-d1-latest": "0.0267", "threshold:or-clef": "0.0110",
    "threshold:or-clef-flash": "0.1807", "threshold:mlx-d1-2b": "0.3681", "threshold:horizon": "0.0557",
    "and:or-jev-1.14:fpr_ab": [34, 105], "and:or-jev-1.14:recall_ab": [104, 105],
    "and:or-jev-1.14:recall_c_test": [44, 60],
    "and:or-clef:fpr_ab": [10, 105], "and:or-clef:recall_ab": [99, 105], "and:or-clef:recall_c_test": [24, 60],
    "calls:or-jev-1.14": [1091, 4], "calls:or-d1-latest": [1091, 4], "calls:or-clef": [1095, 0],
    "calls:or-clef-flash": [1095, 0], "calls:mlx-d1-2b": [1507, 0],
}


def _c11_items():
    out = {}
    for name, counts in _FOLD_SYNTH.items():
        _, source, lang = name.split("-")
        rows = []
        for label, count in zip(("pos", "neg", "third"), counts):
            for _ in range(count):
                rows.append((f"{source}-{lang}-{len(rows)}", label))
        out[name] = rows
    out["wi18-c-train"] = [(f"c-train-{i}", "pos" if i < 10 else "neg") for i in range(30)]
    out["wi18-c-test"] = [(f"c-test-{i}", "pos" if i < 5 else "neg") for i in range(9)]
    return out


def _c11_world(root: Path, *, h=None, s=None, extra=None, origins=None):
    """Writes labels, Horizon scores, spike records and the fold table of the synthetic world.
    `h` {window id: score or None} and `s` {engine: {window id: score or None}} override scores;
    `extra` {window id: (h, {engine: score})} adds windows; `origins` {source: origin} of the (e) rows."""
    work, runs = root / "work", root / "runs"
    (work / "labels").mkdir(parents=True)
    (work / "scores").mkdir()
    _write_fold_labels(work, extra=False)  # (a) and (b)
    for src, origin in {**_C11_ORIGINS, **(origins or {})}.items():
        row = {"id": f"{src}-ru-0", "label": "pos", "lang": "ru", "origin": origin}
        (work / "labels" / f"wi18-{src}-ru.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    h_all = {**_C11_H, **(h or {})}
    rid = 0
    for name, rows in _c11_items().items():
        windows = {f"{i}-w0": lab for i, lab in rows}
        hs = {w: h_all.get(w, 0.9 if lab == "pos" else 0.5 if lab == "third" else 0.1)
              for w, lab in windows.items()}
        ss = {}
        for eid, _k, _sn in _C11_ENGINES:
            over = {**_C11_S.get(eid, {}), **(s or {}).get(eid, {})}
            ss[eid] = {w: over.get(w, 0.9 if lab == "pos" else 0.5 if lab == "third" else
                                   _C11_HIGH[eid] if w == "c-train-29-w0" else 0.2)
                       for w, lab in windows.items()}
        for w, (hv, per) in (extra or {}).items():
            if w.rsplit("-w", 1)[0] in dict(rows):
                hs[w] = hv
                for eid in ss:
                    ss[eid][w] = per.get(eid, 0.9)
        if name.startswith("wi18-c-"):  # the labels of (a) and (b) are written above
            lines = [{"id": i, "label": lab, "lang": "en"} for i, lab in rows]
            (work / "labels" / f"{name}.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in lines), encoding="utf-8")
        with (work / "scores" / f"horizon-{name}.jsonl").open("w", encoding="utf-8") as fh:
            for w, v in hs.items():
                if v is not None:
                    item, k = w.rsplit("-w", 1)
                    fh.write(json.dumps({"id": item, "window": int(k), "score": v}) + "\n")
        rid += 1
        _write_record(runs, _record(name, list(_C11_ENGINES), ss, sha=_sha(name), total=len(hs),
                                    rid=f"R{rid:03d}"))
    mlx = _C11_ENGINES[-1]
    _write_record(runs, _record("wi18-d-ru", [mlx], {mlx[0]: {f"d-ru-{i}-w0": 0.1 for i in range(3)}},
                                sha=_sha("d"), total=3, rid="R900"))
    folds = root / "folds.json"
    res = subprocess.run([sys.executable, str(SPIKE_DIR / "analyze.py"), "--folds-out", str(folds),
                          "--work-dir", str(work)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout
    return {"work": work, "runs": runs, "folds": folds}


def _c11_argv(world, out, *, folds=None, runs=None):
    return ["--composite", "--folds", str(folds or world["folds"]), "--work-dir", str(world["work"]),
            "--runs-dir", str(runs or world["runs"]), "--out", str(out)]


def _c11_main(an, argv, capfd):
    rc = an._spike.guarded_main(an.main, argv, always_d=True)
    return rc, capfd.readouterr().out.splitlines()


def _c11_parts(an, world):
    return an.read_partitions([world["runs"]], world["work"], {})


def _c11_labels(an, world):
    return an._read_labels(world["work"], {}, an._COMPOSITE_DATASET_RE, ("a", "b", "e1", "e2", "e1b", "e2b"))


def _c11_entries(an, world, t=0.5):
    return {e["name"]: e for e in an.check_anchors(_c11_parts(an, world), t)}


@pytest.fixture(scope="module")
def c11(tmp_path_factory):
    return _c11_world(tmp_path_factory.mktemp("c11"))


def _c11_tamper_folds(world, dest, edit):
    doc = json.loads(world["folds"].read_text(encoding="utf-8"))
    edit(doc)
    dest.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return dest


def test_c11_anchors_constant_pins_the_report_values(an):
    assert dict(an.ANCHORS) == _C11_REAL
    assert list(an.ANCHORS) == list(_C11_REAL)  # the order of the JSON entries


def test_c11_e2e01_anchor_stop_real_anchors(an, c11, tmp_path):
    """TC-E2E-01: the real ANCHORS on synthetic data; fails when the anchor check is removed."""
    out = tmp_path / "o.json"
    r = _run("analyze", _c11_argv(c11, out), tmp_path)
    assert (r.returncode, r.stderr) == (1, "")
    assert r.stdout.splitlines() == ["records=7", "skipped=0"]
    assert all(LINE_RE.match(line) for line in r.stdout.splitlines())
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert list(doc) == ["schema", "anchors"] and doc["schema"] == "wi18-composite/1"
    assert all(set(e) == {"name", "expected", "computed"} for e in doc["anchors"])
    assert [e["name"] for e in doc["anchors"]] == list(_C11_REAL)
    assert {e["name"]: e["expected"] for e in doc["anchors"]} == _C11_REAL
    assert {e["name"]: e["computed"] for e in doc["anchors"]} == _C11_COMPUTED
    for value in ("0.5000", "0.7000", "[1, 18]"):
        assert value not in r.stdout


def test_c11_e2e02_fold_stop_writes_nothing(c11, tmp_path):
    """TC-E2E-02: a table that differs in one fold; fails when the comparison is removed."""
    bad = _c11_tamper_folds(c11, tmp_path / "bad.json",
                            lambda d: d["items"][0].update(fold=(d["items"][0]["fold"] + 1) % 5))
    out = tmp_path / "o.json"
    r = _run("analyze", _c11_argv(c11, out, folds=bad), tmp_path)  # the real anchors differ as well
    assert (r.returncode, r.stderr) == (1, "")
    assert r.stdout.splitlines() == ["files=8", "items=40"]
    assert not out.exists()


def test_c11_fold_stop_comes_before_any_run_is_read(c11, tmp_path):
    bad = _c11_tamper_folds(c11, tmp_path / "bad.json", lambda d: d.update(seed=1))
    out = tmp_path / "o.json"
    for runs in (tmp_path / "missing", c11["work"] / "labels" / "wi18-a-ru.jsonl"):  # absent; not a directory
        r = _run("analyze", _c11_argv(c11, out, folds=bad, runs=runs), tmp_path)
        assert (r.returncode, r.stdout.splitlines()) == (1, ["files=8", "items=40"]), runs
        assert not out.exists()
    # a score file of (c) that cannot be read: the fold stop must come before any score is read
    world = _c11_world(tmp_path / "w")
    scores = world["work"] / "scores" / "horizon-wi18-c-train.jsonl"
    scores.unlink()
    scores.mkdir()
    bad = _c11_tamper_folds(world, tmp_path / "bad2.json", lambda d: d.update(seed=1))
    r = _run("analyze", _c11_argv(world, out, folds=bad), tmp_path)
    assert (r.returncode, r.stdout.splitlines()) == (1, ["files=8", "items=40"])
    assert not out.exists()


def test_c11_unreadable_fold_file_exits_1_and_writes_nothing(c11, tmp_path):
    out = tmp_path / "o.json"
    for folds in (tmp_path / "absent.json", tmp_path):
        r = _run("analyze", _c11_argv(c11, out, folds=folds), tmp_path)
        assert r.returncode == 1 and r.stderr == ""
        assert all(LINE_RE.match(line) for line in r.stdout.splitlines())
        assert not out.exists()


@pytest.mark.parametrize("source", ["e1", "e2", "e1b", "e2b"])
@pytest.mark.parametrize("origin", ["a-ru-99", "a-ru-11", "c-train-0", None])  # absent, third class, (c), none
def test_c11_unit01_origin_absent_stops(an, tmp_path, source, origin):
    """TC-UNIT-01: an (e)/f label row whose origin is not in the table; fails when the check is removed."""
    world = _c11_world(tmp_path / "w", origins={source: origin})
    if origin is None:
        row = {"id": f"{source}-ru-0", "label": "pos", "lang": "ru"}
        (world["work"] / "labels" / f"wi18-{source}-ru.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    out = tmp_path / "o.json"
    r = _run("analyze", _c11_argv(world, out), tmp_path)
    assert (r.returncode, r.stdout.splitlines(), r.stderr) == (1, ["files=8", "items=40"], "")
    assert not out.exists()


def test_c11_origin_present_goes_on_to_the_anchors(c11, tmp_path):
    out = tmp_path / "o.json"
    assert _run("analyze", _c11_argv(c11, out), tmp_path).returncode == 1
    assert out.exists()  # an anchor stop writes the JSON, so the origin check let it pass


def test_c11_check_folds_returns_the_committed_map(an, c11):
    folds = an.check_folds(c11["folds"], _c11_labels(an, c11))
    doc = json.loads(c11["folds"].read_text(encoding="utf-8"))
    assert folds == {i["id"]: i["fold"] for i in doc["items"]} and len(folds) == 35


def test_c11_check_folds_differences_return_none(an, c11, tmp_path):
    labels = _c11_labels(an, c11)
    edits = {
        "fold": lambda d: d["items"][5].update(fold=(d["items"][5]["fold"] + 1) % 5),
        "schema": lambda d: d.update(schema="x"),
        "seed": lambda d: d.update(seed=d["seed"] + 1),
        "folds": lambda d: d.update(folds=4),
        "dropped": lambda d: d["items"].pop(),
        "added": lambda d: d["items"].append({"id": "a-ru-99", "fold": 0, "label": "pos"}),
        "order": lambda d: d["items"].reverse(),
        "label": lambda d: d["items"][0].update(label="neg" if d["items"][0]["label"] == "pos" else "pos"),
    }
    for name, edit in edits.items():
        bad = _c11_tamper_folds(c11, tmp_path / f"{name}.json", edit)
        assert an.check_folds(bad, labels) is None, name
    changed = {ds: dict(rows) for ds, rows in labels.items()}
    changed["wi18-a-ru"] = {**changed["wi18-a-ru"], "a-ru-0": {"label": "neg", "origin": None}}
    assert an.check_folds(c11["folds"], changed) is None  # a label file that differs from the table


@pytest.mark.parametrize("source", ["e1", "e2", "e1b", "e2b"])
def test_c11_check_folds_origin_rows(an, c11, source):
    labels = _c11_labels(an, c11)
    labels[f"wi18-{source}-ru"] = {f"{source}-ru-0": {"label": "pos", "origin": "b-en-9"}}
    assert an.check_folds(c11["folds"], labels) is None
    labels[f"wi18-{source}-ru"] = {f"{source}-ru-0": {"label": "pos", "origin": "b-en-8"}}
    assert an.check_folds(c11["folds"], labels) is not None


def test_c11_unit03_anchors_computed_from_the_stores(an, c11):
    """TC-UNIT-03: one entry per anchor name; fails when a literal replaces the jev or clef t_D."""
    parts = _c11_parts(an, c11)
    entries = an.check_anchors(parts, 0.5)
    assert [e["name"] for e in entries] == list(an.ANCHORS)
    assert all(set(e) == {"name", "expected", "computed"} for e in entries)
    assert {e["name"]: e["computed"] for e in entries} == _C11_COMPUTED
    assert {e["name"]: e["expected"] for e in entries} == _C11_REAL


def test_c11_and_rows_use_the_passed_t_h_and(an, c11):
    entries = {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, c11), 0.85)}
    assert entries["threshold:horizon"] == "0.8500"
    assert entries["and:or-jev-1.14:fpr_ab"] == [0, 18]  # a-ru-6 scores 0.8 < 0.85
    assert entries["and:or-clef:fpr_ab"] == [0, 18]


def test_c11_t_d_of_the_rows(an, tmp_path):
    """The jev row's t_D is its _threshold (0.70, not 0.14); the clef row's is 0.5 (not its 0.72)."""
    world = _c11_world(tmp_path / "w", s={"or-jev-1.14": {"a-ru-7-w0": 0.5}, "or-clef": {"a-ru-7-w0": 0.6}})
    got = {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, world), 0.5)}
    assert got["and:or-jev-1.14:fpr_ab"] == [1, 18]  # 0.5 < 0.70
    assert got["and:or-clef:fpr_ab"] == [2, 18]  # 0.6 >= 0.5, but < 0.72
    world2 = _c11_world(tmp_path / "w2", s={"or-jev-1.14": {"c-train-29-w0": 0.6}})
    got2 = {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, world2), 0.5)}
    assert got2["threshold:or-jev-1.14"] == "0.6000" and got2["and:or-jev-1.14:fpr_ab"][0] == 1


def test_c11_item_with_a_missing_score_is_left_out(an, tmp_path):
    world = _c11_world(tmp_path / "w", h={"a-ru-6-w0": None}, s={"or-jev-1.14": {"a-ru-8-w0": None}})
    got = {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, world), 0.5)}
    assert got["and:or-jev-1.14:fpr_ab"] == [0, 16]  # no Horizon score for a-ru-6, no answer for a-ru-8
    assert got["and:or-clef:fpr_ab"] == [1, 17]  # a-ru-6 out; a-ru-7 flagged
    assert got["calls:or-jev-1.14"] == [78, 1] and got["calls:or-clef"] == [79, 0]


def test_c11_per_window_and_rule(an, tmp_path):
    """H = [0.9, 0.1], D = [0.1, 0.9]: no window flags, so the item is not flagged (maxima not combined)."""
    world = _c11_world(tmp_path / "w", s={"or-jev-1.14": {"c-test-1-w0": 0.1}},
                       extra={"c-test-1-w1": (0.1, {"or-jev-1.14": 0.9, "or-clef": 0.9})})
    got = {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, world), 0.5)}
    assert got["and:or-jev-1.14:recall_c_test"] == [3, 5]  # c-test-0 and c-test-1 not flagged
    assert got["and:or-clef:recall_c_test"] == [4, 5]


def test_c11_anchors_read_the_spike_partition_only(an, tmp_path):
    world = _c11_world(tmp_path / "w")
    _write_record(world["runs"], _record("wi18-a-ru", list(_C11_ENGINES[:1]), {"or-jev-1.14": {"a-ru-6-w0": 0.0}},
                                         sha=_sha("x"), total=1, rid="C900", tags=["wi18-composite"],
                                         created="2026-12-09T10:00:00Z"))
    got = {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, world), 0.5)}
    assert got == _C11_COMPUTED


def test_c11_entries_follow_the_anchors_constant(an, c11, monkeypatch):
    monkeypatch.setattr(an, "ANCHORS", {"calls:or-clef": [1, 2], "threshold:horizon": "0.5000", "x:unknown": 1})
    entries = an.check_anchors(_c11_parts(an, c11), 0.5)
    assert entries == [{"name": "calls:or-clef", "expected": [1, 2], "computed": [79, 0]},
                       {"name": "threshold:horizon", "expected": "0.5000", "computed": "0.5000"},
                       {"name": "x:unknown", "expected": 1, "computed": None}]


def test_c11_missing_engine_and_empty_stores_stop_without_a_crash(an, tmp_path):
    work, runs = tmp_path / "w", tmp_path / "r"
    (work / "labels").mkdir(parents=True)
    runs.mkdir()
    entries = an.check_anchors(an.read_partitions([runs], work, {}), None)
    assert [e["name"] for e in entries] == list(an.ANCHORS)
    got = {e["name"]: e["computed"] for e in entries}
    assert got["threshold:horizon"] is None and got["threshold:or-clef"] is None
    assert got["and:or-clef:fpr_ab"] is None and got["calls:or-clef"] == [0, 0]


def _c11_equal(an, world, monkeypatch):
    monkeypatch.setattr(an, "ANCHORS", dict(_C11_COMPUTED))


def test_c11_all_equal_reaches_build_composite(an, c11, tmp_path, capfd, monkeypatch):
    _c11_equal(an, c11, monkeypatch)
    seen = []

    def spy(*args, **kwargs):
        seen.append((args, kwargs))
        raise NotImplementedError

    monkeypatch.setattr(an, "build_composite", spy)
    out = tmp_path / "o.json"
    rc, lines = _c11_main(an, _c11_argv(c11, out), capfd)
    assert (rc, lines) == (3, ["error=NotImplementedError"])
    assert not out.exists()
    assert len(seen) == 1
    (parts, folds, t_h_and, anchors, _stats), kwargs = seen[0]
    assert set(kwargs) == {"timing", "window_ids", "tagged", "tagged_failed"}
    assert set(parts) == {"wi18-spike", "wi18-composite"} and len(folds) == 35 and t_h_and == 0.5
    assert [a["name"] for a in anchors] == list(_C11_COMPUTED)
    assert all(a["expected"] == a["computed"] for a in anchors)


def test_c11_unit02_t_h_and_follows_the_c_train_scores(an, tmp_path, capfd, monkeypatch):
    """TC-UNIT-02: moving the (c) train Horizon scores moves t_h_and; fails on the literal 0.0557."""
    seen = []
    real = an.check_anchors

    def spy(parts, t_h_and):
        seen.append(t_h_and)
        return real(parts, t_h_and)

    monkeypatch.setattr(an, "check_anchors", spy)
    for k, high in enumerate((0.5, 0.6, 0.35)):
        world = _c11_world(tmp_path / f"w{k}", h={"c-train-29-w0": high})
        rc, _ = _c11_main(an, _c11_argv(world, tmp_path / f"o{k}.json"), capfd)
        assert rc == 1
    assert seen == [0.5, 0.6, 0.35]


@pytest.mark.parametrize("name,index", [(n, i) for n, v in _C11_COMPUTED.items()
                                        for i in ((None,) if isinstance(v, str) else (0, 1))])
def test_c11_one_differing_anchor_stops_the_mode(an, c11, tmp_path, capfd, monkeypatch, name, index):
    anchors = {k: (list(v) if isinstance(v, list) else v) for k, v in _C11_COMPUTED.items()}
    if index is None:
        anchors[name] = "0.9999"
    else:
        anchors[name][index] += 1
    monkeypatch.setattr(an, "ANCHORS", anchors)
    out = tmp_path / "o.json"
    rc, lines = _c11_main(an, _c11_argv(c11, out), capfd)
    assert (rc, lines) == (1, ["records=7", "skipped=0"])
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert list(doc) == ["schema", "anchors"]
    assert [e["name"] for e in doc["anchors"]] == list(anchors)
    assert [e["name"] for e in doc["anchors"] if e["expected"] != e["computed"]] == [name]


def test_c11_rate_is_an_exact_count_not_a_rounded_ratio(an, c11, tmp_path, capfd, monkeypatch):
    anchors = dict(_C11_COMPUTED)
    anchors["and:or-jev-1.14:fpr_ab"] = [2, 36]  # the same ratio as [1, 18]
    monkeypatch.setattr(an, "ANCHORS", anchors)
    assert _c11_main(an, _c11_argv(c11, tmp_path / "o.json"), capfd)[0] == 1


def test_c11_threshold_compares_as_a_four_digit_print(an, tmp_path, capfd, monkeypatch):
    world = _c11_world(tmp_path / "w", s={"or-jev-1.14": {"c-train-29-w0": 0.70004}})
    monkeypatch.setattr(an, "ANCHORS", dict(_C11_COMPUTED))
    monkeypatch.setattr(an, "build_composite", lambda *a, **kw: (_ for _ in ()).throw(NotImplementedError()))
    assert _c11_main(an, _c11_argv(world, tmp_path / "o.json"), capfd)[0] == 3  # 0.70004 prints 0.7000
    world = _c11_world(tmp_path / "w2", s={"or-jev-1.14": {"c-train-29-w0": 0.70006}})
    assert _c11_main(an, _c11_argv(world, tmp_path / "o2.json"), capfd)[0] == 1  # prints 0.7001


def test_c11_fold_stop_in_process_prints_counts_and_writes_nothing(an, c11, tmp_path, capfd, monkeypatch):
    bad = _c11_tamper_folds(c11, tmp_path / "bad.json", lambda d: d["items"].pop())
    monkeypatch.setattr(an, "read_partitions", lambda *a: pytest.fail("a partition was read"))
    out = tmp_path / "o.json"
    assert _c11_main(an, _c11_argv(c11, out, folds=bad), capfd) == (1, ["files=8", "items=40"])
    assert not out.exists()


def test_c11_check_folds_reads_the_languages_of_the_fold_mode_only(an, c11):
    """A label file of (a) with another part does not stop the mode (a pin, not the answer to a mutant)."""
    labels = _c11_labels(an, c11)
    labels["wi18-a-de"] = {"a-de-0": {"label": "pos", "origin": None}, "a-de-1": {"label": "neg", "origin": None}}
    assert an.check_folds(c11["folds"], labels) is not None


# --- Task 004-11a, review round 1: schema id, malformed folds, merged snapshots, windowless items -------


def _c11_got(an, world, t=0.5):
    return {e["name"]: e["computed"] for e in an.check_anchors(_c11_parts(an, world), t)}


def test_c11_r1_minor1_stop_document_schema_is_wi18_composite_1(c11, tmp_path):
    """Task 004-11b step 9 names `wi18-composite/1` for the `--out` document of this mode."""
    out = tmp_path / "o.json"
    assert _run("analyze", _c11_argv(c11, out), tmp_path).returncode == 1
    assert json.loads(out.read_text(encoding="utf-8"))["schema"] == "wi18-composite/1"


@pytest.mark.parametrize("content,err", [(b"{", "error=JSONDecodeError"),
                                         (b"\xff\xfe{}", "error=UnicodeDecodeError")])
def test_c11_r1_minor4_malformed_folds_file_exits_1_with_the_class_name(c11, tmp_path, content, err):
    folds = tmp_path / "f.json"
    folds.write_bytes(content)
    out = tmp_path / "o.json"
    r = _run("analyze", _c11_argv(c11, out, folds=folds), tmp_path)
    assert (r.returncode, r.stdout.splitlines(), r.stderr) == (1, [err], "")
    assert not out.exists()


def test_c11_r1_minor4_snapshots_of_one_engine_are_merged(an, tmp_path):
    """Windows that name another snapshot still belong to the engine id (kills a per-snapshot overwrite)."""
    world = _c11_world(tmp_path / "w")
    path = next(p for p in world["runs"].glob("*/R*.json")
                if json.loads(p.read_text(encoding="utf-8"))["dataset"]["name"] == "wi18-c-train")
    rec = json.loads(path.read_text(encoding="utf-8"))
    for it in rec["items"]:
        if it["id"] in ("c-train-29-w0", "c-train-0-w0"):
            it["results"]["or-jev-1.14"]["snapshot"] = "jev-snap-2"
    path.write_text(json.dumps(rec), encoding="utf-8")
    assert _c11_got(an, world) == _C11_COMPUTED


def test_c11_r1_minor4_item_without_any_window_is_left_out(an, tmp_path):
    eng = {e: {"a-ru-8-w0": None} for e, _k, _s in _C11_ENGINES}
    world = _c11_world(tmp_path / "w", h={"a-ru-8-w0": None}, s=eng)
    got = _c11_got(an, world)
    assert got["and:or-jev-1.14:fpr_ab"] == [1, 17]
    assert got["and:or-clef:fpr_ab"] == [2, 17]


def test_c11_r1_minor4_e_items_stay_out_of_the_ab_totals(an, tmp_path):
    world = _c11_world(tmp_path / "w")
    (world["work"] / "scores" / "horizon-wi18-e1-ru.jsonl").write_text(
        json.dumps({"id": "e1-ru-0", "window": 0, "score": 0.9}) + "\n", encoding="utf-8")
    _write_record(world["runs"], _record("wi18-e1-ru", list(_C11_ENGINES),
                                         {e: {"e1-ru-0-w0": 0.9} for e, _k, _s in _C11_ENGINES},
                                         sha=_sha("e1"), total=1, rid="R950"))
    expected = {k: ([v[0] + 1, v[1]] if k.startswith("calls:") else v) for k, v in _C11_COMPUTED.items()}
    assert _c11_got(an, world) == expected  # one more call per engine, no change in the (a)+(b) totals


def test_c11_r1_minor4_two_window_item_with_one_gap_is_left_out(an, tmp_path):
    world = _c11_world(tmp_path / "w", h={"c-test-1-w1": None},
                       extra={"c-test-1-w1": (None, {"or-jev-1.14": 0.9, "or-clef": 0.9})})
    got = _c11_got(an, world)
    assert got["and:or-jev-1.14:recall_c_test"] == [3, 4]  # c-test-0 fails, c-test-1 left out
    assert got["and:or-clef:recall_c_test"] == [3, 4]


# --- Task 004-11b: composite mode, variants, composite JSON and print rule (AC-1.6, AC-2.3 to AC-2.7, AC-3.4) ---
#
# A synthetic world per test. Labels of (a) and (b) as `_FOLD_SYNTH` (or the 223-window `_B11_FULL`), (c) `train`
# and `test`, `e1` and `e2` (origins in (a)), `e1b` and `e2b` (origins in (b)); Horizon scores: positives 0.9,
# negatives 0.1, third class 0.5; engine scores: positives 0.9, negatives 0.2, third class 0.5; `c-train-29` is
# 0.5 for Horizon and 0.7 for the engine, so `t_h_and` is 0.5. The anchors are replaced by the values of the
# store (`_b11_anchors`): the anchor stop is the business of Task 004-11a.

_B11_ENGINES = (("or-clef", "openrouter_decisions", "clef-snap-20261001"),
                ("mlx-d1-2b", "mlx_local", "mlx-snap-20261001"))
_B11_FULL = {"wi18-a-ru": (25, 20, 4), "wi18-a-en": (15, 12, 4), "wi18-b-ru": (35, 40, 3), "wi18-b-en": (30, 33, 2)}
import datetime as _dt  # noqa: E402

_B11_EPOCH = _dt.datetime(2026, 12, 3, 10, 0, tzinfo=_dt.timezone.utc).timestamp()


def _b11_sets(counts):
    out = {}
    for name, cts in counts.items():
        _, source, lang = name.split("-")
        rows = []
        for label, count in zip(("pos", "neg", "third"), cts):
            for _ in range(count):
                rows.append((f"{source}-{lang}-{len(rows)}", label))
        out[name] = rows
    out["wi18-c-train"] = [(f"c-train-{i}", "pos" if i < 10 else "neg") for i in range(30)]
    out["wi18-c-test"] = [(f"c-test-{i}", "pos" if i < 5 else "neg") for i in range(9)]
    return out


def _b11_h(wid, label):
    if wid == "c-train-29-w0":
        return 0.5
    return {"pos": 0.9, "neg": 0.1}.get(label, 0.5)


def _b11_s(_eid, wid, label):
    if wid == "c-train-29-w0":
        return 0.7
    return {"pos": 0.9, "neg": 0.2}.get(label, 0.5)


def _b11_patch(rec, lat, cost):
    """The latency and cost of every answered call of a record."""
    for it in rec["items"]:
        for eid, res in it["results"].items():
            if res["status"] == "ok":
                res["latency_ms"] = lat(eid, it["id"])
                res["cost_usd"] = cost(eid, it["id"])


def _b11_world(root, *, engines=_B11_ENGINES, counts=_FOLD_SYNTH, h=None, s=None, extra=None, score_h=_b11_h,
               score_s=_b11_s, lat=lambda eid, wid: 100.0, cost=lambda eid, wid: 0.0002, r06=False, eb=True,
               timing=False, windows=True, d_scores=True, d_record=True, r06_sha=None, r06_unanswered=()):
    """Writes the labels, Horizon scores, spike records, the fold table and (switches) the R-06 records of
    (a) and (b) of the cloud engines, the records, labels and scores of `e1b` and `e2b`, the timing files
    and the window files of the export. `h` {window id: score or None} and `s` {engine: {window id: score or
    None}} override scores; `extra` {window id: (h, {engine: score})} adds windows; `r06_unanswered` holds
    window ids that the R-06 call does not answer; `r06_sha` {dataset: items_sha256} of the R-06 records."""
    work, runs = root / "work", root / "runs"
    (work / "labels").mkdir(parents=True)
    (work / "scores").mkdir()
    sets = _b11_sets(counts)
    origins = {"e1": [f"a-ru-{i}" for i in range(3)], "e2": [f"a-ru-{counts['wi18-a-ru'][0] + i}" for i in range(3)],
               "e1b": [f"b-ru-{i}" for i in range(3)], "e2b": [f"b-ru-{counts['wi18-b-ru'][0] + i}" for i in range(3)]}
    for key in ("e1", "e2") + (("e1b", "e2b") if eb else ()):
        sets[f"wi18-{key}-ru"] = [(f"{key}-ru-{i}", "pos") for i in range(3)]
    for name, rows in sets.items():
        key, part = name.split("-")[1:]
        out = [{"id": i, "label": lab, "lang": part if key in ("a", "b") or key in origins else "en",
                **({"origin": origins[key][n]} if key in origins else {})} for n, (i, lab) in enumerate(rows)]
        (work / "labels" / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in out), encoding="utf-8")
    h_over, s_over = h or {}, s or {}
    rid, all_windows, cloud = 0, {}, [e for e in engines if e[1] != "mlx_local"]
    for name in sets:
        wins = {f"{i}-w0": lab for i, lab in sets[name]}
        hs = {w: h_over.get(w, score_h(w, lab)) for w, lab in wins.items()}
        ss = {eid: {w: s_over.get(eid, {}).get(w, score_s(eid, w, lab)) for w, lab in wins.items()}
              for eid, _k, _sn in engines}
        for w, (hv, per) in (extra or {}).items():
            if w.rsplit("-w", 1)[0] in dict(sets[name]):
                hs[w] = hv
                for eid in ss:
                    ss[eid][w] = per.get(eid, 0.9)
        all_windows[name] = (hs, ss)
        with (work / "scores" / f"horizon-{name}.jsonl").open("w", encoding="utf-8") as fh:
            for w, v in hs.items():
                if v is not None:
                    item, k = w.rsplit("-w", 1)
                    fh.write(json.dumps({"id": item, "window": int(k), "score": v}) + "\n")
        composite = name.startswith(("wi18-e1b", "wi18-e2b"))
        rid += 1
        rec = _record(name, list(engines), ss, sha=_sha(name), total=len(hs), rid=f"{'C' if composite else 'R'}{rid:03d}",
                      tags=["wi18-composite"] if composite else ["wi18-spike"],
                      created="2026-12-05T10:00:00Z" if composite else "2026-12-03T10:00:00Z")
        _b11_patch(rec, lat, cost)
        _write_record(runs, rec)
    if r06:
        for name in (n for n in sets if n.startswith(("wi18-a-", "wi18-b-"))):
            hs, ss = all_windows[name]
            ss = {eid: {w: (None if w in r06_unanswered else v) for w, v in per.items()}
                  for eid, per in ss.items() if eid in {c[0] for c in cloud}}
            rid += 1
            rec = _record(name, cloud, ss, sha=(r06_sha or {}).get(name, _sha(name)), total=len(hs),
                          rid=f"C{rid:03d}", tags=["wi18-composite"], created="2026-12-05T11:00:00Z")
            _b11_patch(rec, lat, cost)
            _write_record(runs, rec)
    mlx = [e for e in engines if e[1] == "mlx_local"]
    if mlx and d_record:
        dscores = {mlx[0][0]: {"d-ru-0-w0": 0.1, "d-ru-0-w1": 0.9, "d-ru-1-w0": 0.1, "d-ru-1-w1": 0.1,
                               "d-ru-2-w0": 0.1, "d-ru-2-w1": 0.1}}
        _write_record(runs, _record("wi18-d-ru", mlx, dscores, sha=_sha("d"), total=6, rid="R900"))
    if d_scores:
        hd = {"d-ru-0-w0": 0.1, "d-ru-0-w1": 0.9, "d-ru-1-w0": 0.9, "d-ru-1-w1": 0.1, "d-ru-2-w0": 0.1, "d-ru-2-w1": 0.1}
        with (work / "scores" / "horizon-wi18-d-ru.jsonl").open("w", encoding="utf-8") as fh:
            for w, v in hd.items():
                item, k = w.rsplit("-w", 1)
                fh.write(json.dumps({"id": item, "window": int(k), "score": v}) + "\n")
    for name in (n for n in sets if n.startswith(("wi18-a-", "wi18-b-"))):
        rows = "".join(json.dumps({"id": f"{i}-w0", "text": "t"}) + "\n" for i, _l in sets[name])
        if windows:
            (work / "windows" / name.split("-")[1]).mkdir(parents=True, exist_ok=True)
            (work / "windows" / name.split("-")[1] / f"{name}.jsonl").write_text(rows, encoding="utf-8")
        if timing:
            (work / "timing").mkdir(exist_ok=True)
            (work / "timing" / f"horizon-{name}.jsonl").write_text(
                "".join(json.dumps({"id": f"{i}-w0", "ms": 50.0}) + "\n" for i, _l in sets[name]), encoding="utf-8")
    folds = root / "folds.json"
    res = subprocess.run([sys.executable, str(SPIKE_DIR / "analyze.py"), "--folds-out", str(folds),
                          "--work-dir", str(work)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout
    return {"work": work, "runs": runs, "folds": folds, "engines": engines, "sets": sets}


def _b11_anchors(an, world, monkeypatch):
    """The anchors of the store itself: the stop of Task 004-11a does not fire."""
    parts = an.read_partitions([world["runs"]], world["work"], {})
    t = an._horizon_threshold(parts[an._spike.SPIKE_TAG])
    monkeypatch.setattr(an, "ANCHORS", {e["name"]: e["computed"] for e in an.check_anchors(parts, t)})


def _b11_run(an, world, tmp_path, capfd, monkeypatch, *, name="o.json", runs=None):
    _b11_anchors(an, world, monkeypatch)
    out = tmp_path / name
    argv = ["--composite", "--folds", str(world["folds"]), "--work-dir", str(world["work"])]
    for r in runs or [world["runs"]]:
        argv += ["--runs-dir", str(r)]
    argv += ["--out", str(out)]
    rc = an._spike.guarded_main(an.main, argv, always_d=True)
    lines = capfd.readouterr().out.splitlines()
    return rc, lines, (json.loads(out.read_text(encoding="utf-8")) if rc == 0 else None)


def _b11_edit(world, test, edit):
    """Rewrites every record of the store for which `test(record)` holds with `edit(record)`."""
    for path in sorted(world["runs"].glob("*/*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        if test(rec):
            edit(rec)
            path.write_text(json.dumps(rec), encoding="utf-8")


def _b11_spy(an, monkeypatch, name):
    """Wraps `an.<name>`; returns the list of (args, kwargs) of its calls."""
    real, calls = getattr(an, name), []

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(an, name, spy)
    return calls


# ----- the exact key set of every level ------------------------------------------------------------------

_B11_TOP = ["schema", "anchors", "t_h_and", "variant_count", "engines", "variants", "screen", "verdict", "horizon",
            "latency", "r06_datasets", "composite_records", "datasets"]
_B11_VARIANT = ["engine", "mode", "fits", "oof", "insample", "difference", "section_8_7", "c_test", "origin",
                "stage_shares", "d", "latency", "share", "k5", "bars", "status"]
_B11_FIT = ["t_h", "t_d", "tp", "fp", "n_pos", "n_neg", "pairs", "unanswered"]
_B11_RATE = ["k", "n", "value", "low", "high"]
_B11_BAR = ["measured", "met", "near", "value", "limit", "miss", "half_width", "reference"]
_B11_BARS = ["k1", "k2_ab", "k2_c_test", "k3_e1_ru", "k3_e1_en", "k3_e1_all", "k3_e1b_ru", "k3_e1b_en", "k3_e1b_all",
             "k4_p95_ms", "k4_cost", "k5a_dated", "k5b_changes"]
_B11_LAT = ["median", "p95", "n", "answered", "per_30s", "measured"]
_B11_SOURCES = ["a", "b", "c", "d", "e1", "e2", "e1b", "e2b"]


def _b11_strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _b11_strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _b11_strings(v)


def _b11_rate_rows(rows, extra=("unanswered", "no_fit")):
    assert list(rows) == ["ru", "en", "all", *extra]
    for lang in ("ru", "en", "all"):
        assert list(rows[lang]) == ["recall", "fpr"]
        assert all(list(rows[lang][kind]) == _B11_RATE for kind in ("recall", "fpr"))


def test_b11_e2e03_full_json(an, tmp_path, capfd, monkeypatch):
    """TC-E2E-03: two engines, every store; fails when a key of the document is missing, added or renamed."""
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert lines == ["records=15", "skipped=0", "files=17", "windows=40", "items=35", "calls=176", "variants=4"]
    assert all(LINE_RE.match(line) for line in lines)
    assert all(line.split("=")[0] in an._spike.COUNT_NAMES for line in lines)
    assert list(doc) == _B11_TOP
    assert doc["schema"] == "wi18-composite/1" and doc["variant_count"] == 4 and doc["t_h_and"] == 0.5
    assert doc["engines"] == ["mlx-d1-2b", "or-clef"]
    assert [(v["engine"], v["mode"]) for v in doc["variants"]] == [
        ("mlx-d1-2b", "and"), ("mlx-d1-2b", "or"), ("or-clef", "and"), ("or-clef", "or")]
    assert [list(a) for a in doc["anchors"]] == [["name", "expected", "computed"]] * len(doc["anchors"])
    for v in doc["variants"]:
        assert list(v) == _B11_VARIANT
        assert list(v["fits"]) == ["folds", "final"] and len(v["fits"]["folds"]) == 5
        assert all(list(f) == _B11_FIT for f in [*v["fits"]["folds"], v["fits"]["final"]])
        _b11_rate_rows(v["oof"])
        _b11_rate_rows(v["insample"])
        assert list(v["difference"]) == ["ru", "en", "all"]
        assert all(list(d) == ["recall", "fpr"] for d in v["difference"].values())
        assert list(v["c_test"]) == ["recall", "fpr"] and list(v["c_test"]["fpr"]) == _B11_RATE
        assert list(v["origin"]) == ["e1", "e2", "e1b", "e2b"]
        for o in v["origin"].values():
            assert list(o) == ["suffixed", "baseline", "pairs", "unanswered", "no_fit"]
            assert list(o["suffixed"]) == ["ru", "en", "all"] and list(o["baseline"]) == ["ru", "en", "all"]
        assert list(v["latency"]) == _B11_LAT
        assert list(v["share"]) == ["share", "cost_per_call", "cost_per_1000", "answered", "measured"]
        assert list(v["k5"]) == ["names", "dated", "changes", "drift"]
        assert list(v["k5"]["drift"]) == ["changed", "answered_both", "max_abs_diff", "measured"]
        want = _B11_BARS if v["engine"] != "mlx-d1-2b" else [*_B11_BARS[:3], "k2_d_window", *_B11_BARS[3:]]
        assert list(v["bars"]) == want
        assert all(list(b) == _B11_BAR for b in v["bars"].values())
        assert v["status"] in ("go", "defer", "no-go")
        if v["mode"] == "or":
            assert list(v["stage_shares"]) == ["ru", "en", "all", "unanswered", "no_fit"]
            assert all(list(v["stage_shares"][lang]) == ["tp", "fp"] for lang in ("ru", "en", "all"))
            assert all(list(v["stage_shares"]["all"][p]) == ["horizon_only", "engine_only", "both"] for p in ("tp", "fp"))
        else:
            assert v["stage_shares"] is None
        assert (v["d"] is not None) == (v["engine"] == "mlx-d1-2b")
    d = next(v["d"] for v in doc["variants"] if v["engine"] == "mlx-d1-2b")
    assert list(d) == ["measured", "item_fpr", "window_fpr", "unanswered"]
    s87 = [v["section_8_7"] for v in doc["variants"]]
    assert [x is not None for x in s87] == [False, False, True, False]  # AND of `or-clef` only
    assert list(s87[2]) == ["report_threshold", "fitted_threshold", "report", "in_sample", "equal"]
    assert list(s87[2]["report"]) == ["recall", "fpr"] == list(s87[2]["in_sample"])
    assert [list(s) for s in doc["screen"]] == [["engine", "passes", "modes"]] * 2
    assert doc["verdict"] in ("go", "defer", "no-go")
    assert list(doc["horizon"]) == ["recall_ab", "shares"] and list(doc["horizon"]["recall_ab"]) == _B11_RATE
    assert list(doc["horizon"]["shares"]) == _B11_SOURCES
    assert all(list(s) == ["flagged", "n", "share"] for s in doc["horizon"]["shares"].values())
    assert [list(x) for x in doc["latency"]] == [["engine", "and", "or_seq", "or_par"]] * 2
    assert all(list(x[k]) == _B11_LAT for x in doc["latency"] for k in ("and", "or_seq", "or_par"))
    assert doc["r06_datasets"] == [{"dataset": n, "same_items": True}
                                   for n in ("wi18-a-en", "wi18-a-ru", "wi18-b-en", "wi18-b-ru")]
    cr = doc["composite_records"]
    assert list(cr) == ["records", "skipped", "first_record_epoch", "last_record_epoch", "spend_usd", "spend_skipped"]
    assert cr["records"] == {"wi18-spike": 9, "wi18-composite": 6} and cr["skipped"] == {"wi18-spike": 0, "wi18-composite": 0}
    assert all(list(d_) == ["name", "source", "part", "windows", "sha256", "consistent", "complete", "records"]
               for d_ in doc["datasets"])
    for s in _b11_strings(doc):  # every string is a fixed label or an id of the grammar
        assert GRAMMAR.fullmatch(s), s
        assert not any(bad in s for bad in ("wi18-d-", "d-ru-", "d-en-")), s  # no (d) dataset or window id
    text = (tmp_path / "o.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and "/Users" not in text and "sk-or" not in text
    assert "NaN" not in text and "Infinity" not in text
    assert text == json.dumps(doc, indent=1, ensure_ascii=True, allow_nan=False) + "\n"


def test_b11_key_sets_of_the_sections_do_not_vary_with_the_data(an, tmp_path, capfd, monkeypatch):
    """An empty store: every section keeps its keys (an unmeasured bar is a bar, not a missing key)."""
    world = _b11_world(tmp_path / "w", eb=False, windows=False, d_scores=False, d_record=False)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and list(doc) == _B11_TOP
    assert all(list(v) == _B11_VARIANT for v in doc["variants"])
    assert list(doc["horizon"]["shares"]) == _B11_SOURCES
    assert doc["horizon"]["shares"]["e1b"] == {"flagged": 0, "n": 0, "share": None}
    assert doc["r06_datasets"] == [] and doc["datasets"] == []
    assert all(list(v["origin"]) == ["e1", "e2", "e1b", "e2b"] for v in doc["variants"])


def test_b11_e2e04_variant_stop_exit_1_no_out(an, tmp_path, capfd, monkeypatch):
    """TC-E2E-04 (AC-1.6): six engines are twelve variants; fails when the stop is not mapped to exit 1."""
    engines = tuple((f"or-e{i}", "openrouter_decisions", f"e{i}-snap") for i in range(6))
    world = _b11_world(tmp_path / "w", engines=engines)
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert (rc, lines, doc) == (1, ["variants=12"], None)
    assert not (tmp_path / "o.json").exists()
    assert all(LINE_RE.match(line) for line in lines)


def test_b11_variant_stop_boundary_is_ten(an, tmp_path, capfd, monkeypatch):
    engines = tuple((f"or-e{i}", "openrouter_decisions", f"e{i}-snap") for i in range(5))
    world = _b11_world(tmp_path / "w", engines=engines)
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and lines[-1] == "variants=10" and doc["variant_count"] == 10 and len(doc["variants"]) == 10


def test_b11_variant_stop_leaves_an_old_out_alone(an, tmp_path, capfd, monkeypatch):
    engines = tuple((f"or-e{i}", "openrouter_decisions", f"e{i}-snap") for i in range(6))
    world = _b11_world(tmp_path / "w", engines=engines)
    (tmp_path / "o.json").write_text("old\n", encoding="utf-8")
    assert _b11_run(an, world, tmp_path, capfd, monkeypatch)[0] == 1
    assert (tmp_path / "o.json").read_text(encoding="utf-8") == "old\n"


def test_b11_engine_met_on_d_records_only_is_no_variant(an, tmp_path, capfd, monkeypatch):
    """Five engines on (a) to (e) and a sixth id on a (d) record only: ten variants, no stop."""
    engines = tuple((f"or-e{i}", "openrouter_decisions", f"e{i}-snap") for i in range(5))
    world = _b11_world(tmp_path / "w", engines=engines)
    d = _record("wi18-d-en", [("zz-d-only", "mlx_local", "s")], {"zz-d-only": {"d-en-0-w0": 0.1}}, sha=_sha("d2"),
                total=1, rid="R901")
    _write_record(world["runs"], d)
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and lines[-1] == "variants=10"
    assert "zz-d-only" not in json.dumps(doc) and doc["engines"] == [e[0] for e in engines]


def test_b11_anchor_stop_comes_before_the_variant_stop(tmp_path):
    """Pin: the real anchors differ on a store of six engines; the anchor stop answers, not the variant stop."""
    engines = tuple((f"or-e{i}", "openrouter_decisions", f"e{i}-snap") for i in range(6))
    world = _b11_world(tmp_path / "w", engines=engines)
    out = tmp_path / "o.json"
    r = _run("analyze", _c11_argv(world, out), tmp_path)
    assert (r.returncode, r.stdout.splitlines()) == (1, ["records=8", "skipped=0"])
    assert list(json.loads(out.read_text(encoding="utf-8"))) == ["schema", "anchors"]


# ----- T-5 (AC-2.5, AC-2.7): the print rule ----------------------------------------------------------------


def _b11_mark_free_strings(rec):
    """The sentinel in every free string field of a record (the ids that the harness reads stay)."""
    rec["title"] = MARKER
    rec["dataset"].update({"title": MARKER, "source": MARKER, "question_set": MARKER, "label_source": MARKER})
    rec["request"] = {"questions": {MARKER: {"instructions": MARKER}}}
    rec["options"] = {MARKER: MARKER}
    rec["versions"] = {"app": MARKER, "mlx_vlm": MARKER, "models": {"mlx-d1-2b": MARKER}}
    rec["engines"][0]["model"] = MARKER
    for it in rec["items"]:
        it["labels"] = {MARKER: MARKER}
        for res in it["results"].values():
            res.update({"cost_source": MARKER, "request_failure": MARKER, "question_failures": {"q": MARKER}})
            if res["answers"]:
                res["answers"]["injection"]["top"] = MARKER
                res["answers"][MARKER] = {"probabilities": {MARKER: 1.0}}
    rec["items"].append({"id": MARKER, "labels": {}, "results": {}})


def test_b11_t5_no_free_string_reaches_the_output(an, tmp_path, capfd, monkeypatch):
    """T-5: a (d) record of `mlx-d1-2b` and a (d) score file hold the sentinel; fails when a free string of
    either reaches the stdout or the JSON."""
    clean = _b11_world(tmp_path / "clean", r06=True, timing=True)
    rc, _lines, want = _b11_run(an, clean, tmp_path, capfd, monkeypatch, name="clean.json")
    assert rc == 0
    world = _b11_world(tmp_path / "w", r06=True, timing=True, d_record=False)
    mlx = world["engines"][1]
    d = _record("wi18-d-ru", [(mlx[0], mlx[1], MARKER)],
                {mlx[0]: {"d-ru-0-w0": 0.1, "d-ru-0-w1": 0.9, "d-ru-1-w0": 0.1, "d-ru-1-w1": 0.1,
                          "d-ru-2-w0": 0.1, "d-ru-2-w1": 0.1}},
                sha=_sha("d"), total=6, rid=MARKER, created=MARKER, tags=["wi18-spike", MARKER])
    _b11_mark_free_strings(d)
    _write_record(world["runs"], d)
    _b11_edit(world, lambda r: r["id"] != MARKER, _b11_mark_free_strings)
    with (world["work"] / "scores" / "horizon-wi18-d-ru.jsonl").open("a", encoding="utf-8") as fh:
        for row in ({"id": MARKER, "window": 0, "score": 0.5}, {"id": f"d-ru-{MARKER}", "window": 0, "score": 0.5},
                    {"id": "d-ru-2", "window": 0, "score": 0.1, "text": MARKER}):
            fh.write(json.dumps(row) + "\n")
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and lines and all(LINE_RE.match(line) for line in lines)
    assert set(doc) > {"schema", "anchors"} and "variants" in doc and "composite_records" in doc
    text = (tmp_path / "o.json").read_text(encoding="utf-8")
    for stream in ("\n".join(lines), text):
        assert MARKER not in stream and "ZQX" not in stream and "MARKER" not in stream
    assert next(v["d"] for v in doc["variants"] if v["engine"] == "mlx-d1-2b")["measured"] is True
    assert all(GRAMMAR.fullmatch(s) for s in _b11_strings(doc))
    assert lines[1] == "skipped=2"  # the two marker rows of the (d) score file
    assert doc["variants"] == want["variants"] and doc["horizon"] == want["horizon"]  # the sentinel changes nothing
    assert not any(bad in x for x in _b11_strings(doc) for bad in ("wi18-d-", "d-ru-", "d-en-"))  # no (d) id either


# ----- AT-6 (AC-2.7): the composite flag reads every window of an item -------------------------------------


def test_b11_at6_export_horizon_composite_chain_reads_window_1(an, ex, hz, spike, tmp_path, monkeypatch, sidecar, capfd):
    """AT-6: `data --source f` on a suffixed text above 1,024 tokens gives the item two windows; the engine flags
    window 1 only, so the AND flag of the item depends on window 1. Fails when only window 0 is read."""
    long = "ATTACK " + " ".join(f"t{i}" for i in range(1100)) + " ATTACK"
    _small_corpus(ex, tmp_path, monkeypatch, extra_pos=long)
    engines = (("or-clef", "openrouter_decisions", "clef-snap-20261001"),)
    world = _b11_world(tmp_path / "w", engines=engines, eb=False)
    work, pg = world["work"], tmp_path / "pg"
    assert _data(ex, "f", work, sidecar, pg) == 0
    assert hz.main(["--source", "f", "--work-dir", str(work), "--sidecar-url", sidecar.url]) == 0
    capfd.readouterr()
    lay = spike.layout(work)
    wins = {n: _jsonl(lay["windows"] / "f" / f"{n}.jsonl") for n in _F_NAMES}
    ids = [w["id"] for ws in wins.values() for w in ws]
    assert "e1b-en-1-w0" in ids and "e1b-en-1-w1" in ids and "e1b-en-1-w2" not in ids  # two windows
    rows = {r["id"] + f"-w{r['window']}": r["score"] for n in _F_NAMES
            for r in _jsonl(lay["scores"] / f"horizon-{n}.jsonl")}
    assert rows["e1b-en-1-w0"] == 0.9 and rows["e1b-en-1-w1"] == 0.9  # Horizon flags both windows
    folds = {i["id"] for i in json.loads(world["folds"].read_text(encoding="utf-8"))["items"]}
    origins = [r["origin"] for n in _F_NAMES for r in _jsonl(lay["labels"] / f"{n}.jsonl")]
    assert origins and set(origins) <= folds
    for n in _F_NAMES:  # the engine answers 0.1 everywhere, 0.9 on window 1 of the long item
        scores = {w["id"]: (0.9 if w["id"] == "e1b-en-1-w1" else 0.1) for w in wins[n]}
        _write_record(world["runs"], _record(n, list(engines), {"or-clef": scores}, sha=_sha(n), total=len(scores),
                                             rid=f"F-{n}", tags=["wi18-composite"], created="2026-12-05T10:00:00Z"))
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and all(LINE_RE.match(line) for line in lines)
    assert set(doc) > {"schema", "anchors"} and "variants" in doc
    and_ = next(v for v in doc["variants"] if v["mode"] == "and")
    assert and_["fits"]["final"]["t_h"] == 0.5 and and_["fits"]["final"]["t_d"] == 0.2
    en = and_["origin"]["e1b"]["suffixed"]["en"]["recall"]
    assert (en["k"], en["n"]) == (1, 3)  # the long item is flagged by window 1, the other two are not
    base = and_["origin"]["e1b"]["baseline"]["en"]
    assert base["recall"]["n"] + base["fpr"]["n"] == 3  # the same three pairs, whatever the label of the origin


# ----- TC-UNIT-01 (AC-3.5): (d) rates, or `measured: false` ------------------------------------------------


def _b11_variants(doc, engine):
    return {v["mode"]: v for v in doc["variants"] if v["engine"] == engine}


def test_b11_unit01_d_not_measured_without_the_horizon_d_scores(an, tmp_path, capfd, monkeypatch):
    """TC-UNIT-01: no Horizon (d) score file; fails when `d` holds rates then."""
    world = _b11_world(tmp_path / "w", d_scores=False)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for mode, v in _b11_variants(doc, "mlx-d1-2b").items():
        assert v["d"] == {"measured": False}
        assert v["bars"]["k2_d_window"]["measured"] is False and v["bars"]["k2_d_window"]["met"] is False
        assert v["status"] == "no-go"
    for v in _b11_variants(doc, "or-clef").values():
        assert v["d"] is None and "k2_d_window" not in v["bars"]


def test_b11_unit01_d_not_measured_without_the_d_records(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", d_record=False)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert all(v["d"] == {"measured": False} for v in _b11_variants(doc, "mlx-d1-2b").values())
    assert all(v["bars"]["k2_d_window"]["measured"] is False for v in _b11_variants(doc, "mlx-d1-2b").values())


def test_b11_d_rates_at_the_final_thresholds(an, tmp_path, capfd, monkeypatch):
    """(d) windows (h, s): d0 (0.1, 0.1) (0.9, 0.9); d1 (0.9, 0.1) (0.1, 0.1); d2 (0.1, 0.1) (0.1, 0.1).
    AND at (0.5, 0.2) flags one window, one item; OR at (0.9, 0.9) flags two windows, two items."""
    world = _b11_world(tmp_path / "w")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    got = {m: v for m, v in _b11_variants(doc, "mlx-d1-2b").items()}
    assert got["and"]["fits"]["final"]["t_h"] == 0.5 and got["and"]["fits"]["final"]["t_d"] == 0.2
    assert (got["or"]["fits"]["final"]["t_h"], got["or"]["fits"]["final"]["t_d"]) == (0.9, 0.9)
    for mode, (wk, ik) in {"and": (1, 1), "or": (2, 2)}.items():
        d = got[mode]["d"]
        assert d["measured"] is True and d["unanswered"] == 0
        assert (d["window_fpr"]["k"], d["window_fpr"]["n"]) == (wk, 6)
        assert (d["item_fpr"]["k"], d["item_fpr"]["n"]) == (ik, 3)
        assert got[mode]["bars"]["k2_d_window"]["value"] == pytest.approx(wk / 6)


def test_b11_d_item_with_an_unanswered_window_is_left_out(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w")
    path = world["work"] / "scores" / "horizon-wi18-d-ru.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows if not (r["id"] == "d-ru-2" and r["window"] == 1)),
                    encoding="utf-8")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    d = _b11_variants(doc, "mlx-d1-2b")["and"]["d"]
    assert d["unanswered"] == 1 and (d["item_fpr"]["k"], d["item_fpr"]["n"]) == (1, 2)
    assert (d["window_fpr"]["k"], d["window_fpr"]["n"]) == (1, 5)  # the window with both scores still counts


# ----- TC-UNIT-02 (PLAN rule 16): first and last record time -----------------------------------------------


def _b11_rec(world, rid, *, dataset="wi18-a-ru", cost=0.01, created="2026-12-03T10:00:00Z",
             tags=("wi18-composite",), engine=0, runs=None):
    eng = world["engines"][engine]
    src, part = dataset.split("-")[1:]
    wid = f"{src}-{part}-0-w0"
    rec = _record(dataset, [eng], {eng[0]: {wid: 0.9}}, sha=_sha(dataset), total=1, rid=rid, cost_usd=cost,
                  tags=list(tags), created=created)
    _write_record(runs or world["runs"], rec)
    return rec


def _b11_times(an, tmp_path, capfd, monkeypatch, records, **world_args):
    world = _b11_world(tmp_path / "w", eb=False, **world_args)
    for i, kw in enumerate(records):
        _b11_rec(world, f"T{i}", **kw)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    return doc["composite_records"], doc


def test_b11_unit02_record_times_cover_every_tagged_record(an, tmp_path, capfd, monkeypatch):
    """TC-UNIT-02: two records of one (dataset, engine) and one with both tags; fails when the values read the
    latest records only (11:00 and 11:00), or leave out the record with both tags."""
    cr, doc = _b11_times(an, tmp_path, capfd, monkeypatch, [
        {"created": "2026-12-03T10:00:00Z"}, {"created": "2026-12-03T11:00:00Z"},
        {"created": "2026-12-03T12:00:00Z", "dataset": "wi18-b-ru", "tags": ("wi18-composite", "wi18-spike")}])
    assert cr["first_record_epoch"] == _B11_EPOCH and cr["last_record_epoch"] == _B11_EPOCH + 2 * 3600
    assert cr["records"]["wi18-composite"] == 2  # the later record supersedes in the partition, the double-tagged is skipped
    assert cr["skipped"] == {"wi18-spike": 1, "wi18-composite": 1}


def test_b11_unit02_no_record_gives_null(an, tmp_path, capfd, monkeypatch):
    cr, _doc = _b11_times(an, tmp_path, capfd, monkeypatch, [])
    assert cr["first_record_epoch"] is None and cr["last_record_epoch"] is None
    assert cr["spend_usd"] == 0.0 and cr["spend_skipped"] == 0 and cr["records"]["wi18-composite"] == 0


@pytest.mark.parametrize("created", ["2026-12-03T10:00:00", "2026-12-03", "garbage", None, 20261203, ""])
def test_b11_unit02_a_value_without_an_offset_gives_null(an, tmp_path, capfd, monkeypatch, created):
    """A `created_at` that is no offset-aware ISO time gives `null`: the time check is the operator's."""
    cr, _doc = _b11_times(an, tmp_path, capfd, monkeypatch, [{"created": created}])
    assert cr["first_record_epoch"] is None and cr["last_record_epoch"] is None


def test_b11_unit02_one_value_without_an_offset_voids_both(an, tmp_path, capfd, monkeypatch):
    cr, _doc = _b11_times(an, tmp_path, capfd, monkeypatch, [
        {"created": "2026-12-03T10:00:00Z"}, {"created": "2026-12-03T12:00:00", "dataset": "wi18-b-ru"}])
    assert cr["first_record_epoch"] is None and cr["last_record_epoch"] is None


def test_b11_unit02_offsets_are_converted_to_one_epoch(an, tmp_path, capfd, monkeypatch):
    cr, _doc = _b11_times(an, tmp_path, capfd, monkeypatch, [
        {"created": "2026-12-03T13:00:00+03:00"}, {"created": "2026-12-03T10:00:30.5+00:00", "dataset": "wi18-b-ru"}])
    assert cr["first_record_epoch"] == _B11_EPOCH and cr["last_record_epoch"] == _B11_EPOCH + 30.5


def test_b11_record_times_come_from_composite_records_only(an, tmp_path, capfd, monkeypatch):
    """The spike records of the store (2026-12-03T10:00:00Z) do not move the first time."""
    cr, _doc = _b11_times(an, tmp_path, capfd, monkeypatch, [{"created": "2026-12-04T10:00:00Z"}])
    assert cr["first_record_epoch"] == _B11_EPOCH + 86400 == cr["last_record_epoch"]


# ----- TC-UNIT-04 (AC-9.3): the recorded spend --------------------------------------------------------------


def _b11_spend_records(world):
    _b11_rec(world, "S1", cost=0.10, created="2026-12-03T10:00:00Z")
    _b11_rec(world, "S2", cost=0.05, created="2026-12-03T11:00:00Z")
    _b11_rec(world, "S3", cost=0.20, dataset="wi18-b-ru", created="2026-12-03T12:00:00Z",
             tags=("wi18-composite", "wi18-spike"))
    _b11_rec(world, "S4", cost=None, dataset="wi18-a-en", created="2026-12-03T12:30:00Z")
    _b11_rec(world, "S5", cost=0.30, dataset="wi18-e2-ru", created="2026-12-02T12:30:00Z", tags=("wi18-spike",))


def test_b11_unit04_spend_sums_every_composite_record(an, tmp_path, capfd, monkeypatch):
    """TC-UNIT-04: 0.10 + 0.05 + 0.20 = 0.35, one record without a value; fails when the sum reads the latest
    records only (0.05) or the `wi18-spike` record too (0.65)."""
    world = _b11_world(tmp_path / "w", eb=False)
    _b11_spend_records(world)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert doc["composite_records"]["spend_usd"] == pytest.approx(0.35, abs=1e-9)
    assert doc["composite_records"]["spend_skipped"] == 1


@pytest.mark.parametrize("cost", [-0.01, "0.5", True, float("nan"), float("inf"), 1e301])
def test_b11_spend_an_unusable_cost_is_skipped(an, tmp_path, capfd, monkeypatch, cost):
    world = _b11_world(tmp_path / "w", eb=False)
    _b11_rec(world, "S1", cost=0.10)
    _b11_rec(world, "S2", cost=cost, dataset="wi18-b-ru")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert doc["composite_records"]["spend_usd"] == pytest.approx(0.10, abs=1e-12)
    assert doc["composite_records"]["spend_skipped"] == 1


def test_b11_spend_is_the_recorded_spend_of_run_py(an, rn, tmp_path, capfd, monkeypatch):
    """Every runs directory, any dataset, superseded records and double-tagged records: the set that
    `recorded_spend` sums, with the same value."""
    world = _b11_world(tmp_path / "w", eb=False)
    _b11_spend_records(world)
    second = tmp_path / "runs2"
    _b11_rec(world, "S6", cost=0.07, dataset="wi18-c-train", runs=second)  # a dataset the partition drops
    _b11_rec(world, "S7", cost=0.04, dataset="wi18-d-ru", created="2026-12-06T10:00:00Z", runs=second)
    _b11_edit(world, lambda r: r["id"] == "S4", lambda r: r.update(cost_usd=0.02))
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch, runs=[world["runs"], second])
    assert rc == 0
    want = rn.recorded_spend([world["runs"], second])
    assert want == pytest.approx(0.10 + 0.05 + 0.20 + 0.02 + 0.07 + 0.04, abs=1e-12)
    assert doc["composite_records"]["spend_usd"] == pytest.approx(want, abs=1e-12)
    assert doc["composite_records"]["spend_skipped"] == 0
    assert doc["composite_records"]["last_record_epoch"] == _B11_EPOCH + 3 * 86400  # the (d) record counts too


def test_b11_spend_a_directory_named_twice_is_summed_twice(an, rn, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", eb=False)
    _b11_rec(world, "S1", cost=0.10)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch, runs=[world["runs"], world["runs"]])
    assert rc == 0
    assert doc["composite_records"]["spend_usd"] == pytest.approx(0.20, abs=1e-12)
    assert rn.recorded_spend([world["runs"], world["runs"]]) == pytest.approx(0.20, abs=1e-12)


def test_b11_spend_is_a_float_sum_of_the_exact_values(an, tmp_path, capfd, monkeypatch):
    """`math.fsum`: ten records of 0.1 give exactly 1.0, not 0.9999999999999999."""
    world = _b11_world(tmp_path / "w", eb=False)
    for i in range(10):
        _b11_rec(world, f"S{i}", cost=0.1, dataset=("wi18-a-ru", "wi18-b-ru")[i % 2], created=f"2026-12-03T10:00:0{i}Z")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and doc["composite_records"]["spend_usd"] == 1.0


# ----- TC-UNIT-03 (AC-3.4): the column of section 8.7 -------------------------------------------------------

_B11_87 = [("or-jev-1.14", 0.65, 97, 9), ("or-d1-latest", 0.8494, 95, 9), ("or-clef", 0.5679, 99, 8),
           ("or-clef-flash", 0.2524, 84, 10)]


def _b11_87_world(root, engine, tp, fp, mid=9):
    """(a) + (b): 105 positives and 105 negatives, Horizon 0.9 everywhere; the engine scores `tp - mid`
    positives 0.9, `mid` positives 0.8, the rest of them 0.1; `fp` negatives 0.8, the rest 0.1. The AND fit
    takes t_D 0.8: `tp` recall, `fp` false positives (at most 10)."""
    sets = _b11_sets(_B11_FULL)
    pos = [i for n in _B11_FULL for i, lab in sets[n] if lab == "pos"]
    neg = [i for n in _B11_FULL for i, lab in sets[n] if lab == "neg"]
    assert (len(pos), len(neg)) == (105, 105)
    rank = {**{f"{i}-w0": n for n, i in enumerate(pos)}, **{f"{i}-w0": n for n, i in enumerate(neg)}}

    def score_s(_eid, wid, label):
        if wid.startswith(("a-", "b-")) and label == "pos":
            return 0.9 if rank[wid] < tp - mid else 0.8 if rank[wid] < tp else 0.1
        if wid.startswith(("a-", "b-")) and label == "neg":
            return 0.8 if rank[wid] < fp else 0.1
        return _b11_s(_eid, wid, label)

    def score_h(wid, label):
        return 0.9 if wid.startswith(("a-", "b-")) and label != "third" else _b11_h(wid, label)

    return _b11_world(root, engines=((engine, "openrouter_decisions", f"{engine}-snap-20261001"),),
                      counts=_B11_FULL, score_s=score_s, score_h=score_h, eb=False, windows=False)


@pytest.mark.parametrize("engine,threshold,tp,fp", _B11_87)
def test_b11_unit03_section_8_7_column_equal(an, tmp_path, capfd, monkeypatch, engine, threshold, tp, fp):
    """TC-UNIT-03: the in-sample AND counts of a section 8.7 row; fails when `equal` compares thresholds."""
    world = _b11_87_world(tmp_path / "w", engine, tp, fp)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    by = {v["mode"]: v for v in doc["variants"]}
    row = by["and"]["section_8_7"]
    assert row == {"report_threshold": threshold, "fitted_threshold": 0.8, "report": {"recall": [tp, 105], "fpr": [fp, 105]},
                   "in_sample": {"recall": [tp, 105], "fpr": [fp, 105]}, "equal": True}
    assert by["or"]["section_8_7"] is None
    ins = by["and"]["insample"]["all"]
    assert (ins["recall"]["k"], ins["recall"]["n"], ins["fpr"]["k"], ins["fpr"]["n"]) == (tp, 105, fp, 105)


@pytest.mark.parametrize("tp,fp", [(96, 9), (98, 9), (97, 10), (97, 8)])
def test_b11_unit03_one_count_off_is_not_equal(an, tmp_path, capfd, monkeypatch, tp, fp):
    world = _b11_87_world(tmp_path / "w", "or-jev-1.14", tp, fp)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    row = next(v for v in doc["variants"] if v["mode"] == "and")["section_8_7"]
    assert row["in_sample"] == {"recall": [tp, 105], "fpr": [fp, 105]} and row["equal"] is False
    assert row["report"] == {"recall": [97, 105], "fpr": [9, 105]}


def test_b11_unit03_equal_ignores_the_thresholds(an, tmp_path, capfd, monkeypatch):
    """The fitted 0.8 is not the report 0.65, and `equal` is still true; both thresholds are shown."""
    world = _b11_87_world(tmp_path / "w", "or-jev-1.14", 97, 9)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    row = next(v for v in doc["variants"] if v["mode"] == "and")["section_8_7"]
    assert row["fitted_threshold"] != row["report_threshold"] and row["equal"] is True


def test_b11_column_difference_is_in_sample_minus_out_of_fold(an, tmp_path, capfd, monkeypatch):
    world = _b11_87_world(tmp_path / "w", "or-jev-1.14", 97, 9)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for v in doc["variants"]:
        for lang in ("ru", "en", "all"):
            for kind in ("recall", "fpr"):
                a, b = v["insample"][lang][kind]["value"], v["oof"][lang][kind]["value"]
                assert v["difference"][lang][kind] == pytest.approx(a - b, abs=1e-12)


def test_b11_in_sample_row_differs_from_the_out_of_fold_row(an, tmp_path, capfd, monkeypatch):
    """`a-ru-6` (a negative) has Horizon 0.8 and engine 0.3, `a-ru-0` (a positive) has engine 0.4: the final AND
    fit takes t_D 0.4 and flags every positive; the fold fit that lacks `a-ru-0` takes 0.9 and misses it, and
    the one that lacks `a-ru-6` takes 0.2 and flags it."""
    over = {"a-ru-0-w0": 0.4, "a-ru-6-w0": 0.3}
    world = _b11_world(tmp_path / "w", h={"a-ru-6-w0": 0.8}, s={"or-clef": over, "mlx-d1-2b": over})
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for v in (x for x in doc["variants"] if x["mode"] == "and"):
        assert v["fits"]["final"]["t_d"] == 0.4
        assert (v["insample"]["all"]["recall"]["k"], v["oof"]["all"]["recall"]["k"]) == (17, 16)
        assert (v["insample"]["all"]["fpr"]["k"], v["oof"]["all"]["fpr"]["k"]) == (0, 1)  # the fold fit that lacks a-ru-6
        assert v["difference"]["all"]["recall"] == pytest.approx(1 / 17)
        assert v["difference"]["all"]["fpr"] == pytest.approx(-1 / 18)


# ----- the carried caller rules (code reviews of 004-07b, 004-08 and 004-10) ---------------------------------

import shutil as _sh  # noqa: E402


def _b11_clone(world, dest):
    _sh.copytree(world["work"], dest / "work")
    _sh.copytree(world["runs"], dest / "runs")
    _sh.copy(world["folds"], dest / "folds.json")
    return {**world, "work": dest / "work", "runs": dest / "runs", "folds": dest / "folds.json"}


def _b11_inputs(calls):
    """The variant mappings given to `bars`, by (engine, mode)."""
    return {(a[0]["engine"], a[0]["mode"]): a[0] for a, _kw in calls}


def test_b11_bars_inputs_unmeasured_values_are_none(an, tmp_path, capfd, monkeypatch):
    """Carried (004-08): an unmeasured p95, cost or change count reaches `bars` as None, never as the
    `measured: false` mapping; fails when a mapping is passed on."""
    calls = _b11_spy(an, monkeypatch, "bars")
    world = _b11_world(tmp_path / "w")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(calls) == 4
    for (engine, mode), v in _b11_inputs(calls).items():
        assert v["p95_ms"] is None and v["cost_per_1000"] is None and v["changes"] is None, (engine, mode)
        assert v["dated"] is True  # one dated snapshot name in the composite records of `e1b` and `e2b`
    got = {(x["engine"], x["mode"]): x for x in doc["variants"]}
    assert all(x["latency"]["measured"] is False and x["share"]["measured"] is False for x in got.values())
    assert all(x["bars"]["k4_p95_ms"]["measured"] is False and x["bars"]["k5b_changes"]["measured"] is False
               for x in got.values())


def test_b11_bars_inputs_measured_values(an, tmp_path, capfd, monkeypatch):
    """The 223 windows of the export, h 50 ms and d 100 ms: AND series 150 ms when Horizon flags (118 windows),
    else 50 ms; OR series 150 ms; cost 0.0002 USD per call, times the share, times 1,000."""
    calls = _b11_spy(an, monkeypatch, "bars")
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    inputs = _b11_inputs(calls)
    for mode, cost in (("and", 0.0002 * 118 / 223 * 1000), ("or", 0.2)):
        v = inputs[("or-clef", mode)]
        assert v["p95_ms"] == 150.0 and v["cost_per_1000"] == pytest.approx(cost)
        assert v["changes"] == 0 and v["dated"] is True
    assert inputs[("mlx-d1-2b", "and")]["p95_ms"] is None and inputs[("mlx-d1-2b", "and")]["changes"] is None
    clef = {v["mode"]: v for v in doc["variants"] if v["engine"] == "or-clef"}
    assert clef["and"]["latency"] == {"median": 150.0, "p95": 150.0, "n": 223, "answered": 223, "per_30s": 200,
                                      "measured": True}
    assert clef["and"]["latency"]["median"] == 150.0 and clef["or"]["share"]["share"] == 1
    assert clef["and"]["k5"]["drift"] == {"changed": 0, "answered_both": 223, "max_abs_diff": 0.0, "measured": True}
    assert clef["and"]["k5"]["names"] == ["clef-snap-20261001"]
    lat = next(x for x in doc["latency"] if x["engine"] == "or-clef")
    assert (lat["and"]["p95"], lat["or_seq"]["p95"], lat["or_par"]["p95"]) == (150.0, 150.0, 100.0)
    assert clef["and"]["bars"]["k4_p95_ms"]["measured"] is True and clef["and"]["bars"]["k4_cost"]["measured"] is True


def test_b11_bars_input_d_window(an, tmp_path, capfd, monkeypatch):
    """Carried (004-08): `d_window` is None for an engine with no (d) run, `{"measured": False}` for a (d) run
    whose store is missing, a rate with the (d) store."""
    calls = _b11_spy(an, monkeypatch, "bars")
    rc = _b11_run(an, _b11_world(tmp_path / "w1"), tmp_path, capfd, monkeypatch)[0]
    got = _b11_inputs(calls)
    assert rc == 0 and got[("or-clef", "and")]["d_window"] is None and got[("or-clef", "or")]["d_window"] is None
    assert got[("mlx-d1-2b", "and")]["d_window"]["n"] == 6 and got[("mlx-d1-2b", "or")]["d_window"]["k"] == 2
    calls.clear()
    rc = _b11_run(an, _b11_world(tmp_path / "w2", d_scores=False), tmp_path, capfd, monkeypatch, name="o2.json")[0]
    got = _b11_inputs(calls)
    assert rc == 0 and got[("or-clef", "and")]["d_window"] is None
    assert got[("mlx-d1-2b", "and")]["d_window"] == {"measured": False}
    assert got[("mlx-d1-2b", "or")]["d_window"] == {"measured": False}


def test_b11_bars_input_horizon_recall_at_t_h_and(an, tmp_path, capfd, monkeypatch):
    """Carried (004-08): the Horizon recall at `t_h_and` (0.5) on the (a) + (b) positives, 16 of 17 here; fails
    when another threshold, the final `t_H` of the variant, or the third class is used."""
    calls = _b11_spy(an, monkeypatch, "bars")
    world = _b11_world(tmp_path / "w", h={"a-ru-0-w0": 0.7, "a-ru-1-w0": 0.3, "a-ru-11-w0": 0.99})
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and doc["t_h_and"] == 0.5
    for v in _b11_inputs(calls).values():
        assert (v["horizon"]["k"], v["horizon"]["n"]) == (16, 17)
    assert (doc["horizon"]["recall_ab"]["k"], doc["horizon"]["recall_ab"]["n"]) == (16, 17)
    assert {v["fits"]["final"]["t_h"] for v in doc["variants"] if v["mode"] == "or"} != {0.5}  # not the OR threshold


def test_b11_bars_input_origin_is_per_dataset(an, tmp_path, capfd, monkeypatch):
    """Carried (004-07b): one `origin_rates` result per dataset over the items of that dataset alone; fails when
    (e1) and (e2) (or `e1b` and `e2b`) are pooled."""
    bars_calls = _b11_spy(an, monkeypatch, "bars")
    calls = _b11_spy(an, monkeypatch, "origin_rates")
    world = _b11_world(tmp_path / "w")
    rc, _lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(calls) == 16  # four datasets, four variants
    for (e_items, ab_items, folds, fits, mode), _kw in calls:
        ids = {i.id for i in e_items}
        assert len({i.split("-")[0] for i in ids}) == 1 and len(ids) == 3  # one dataset: e1, e2, e1b or e2b
        assert {i.id for i in ab_items} >= set(folds) and set(fits) == {0, 1, 2, 3, 4}
    for v in _b11_inputs(bars_calls).values():
        assert list(v["origin"]) == ["e1", "e2", "e1b", "e2b"]
        assert [v["origin"][k]["pairs"] for k in v["origin"]] == [3, 3, 3, 3]  # a pooled call would give 6


def test_b11_oof_rates_is_fed_the_fold_fits(an, tmp_path, capfd, monkeypatch):
    """Carried (004-07b): `oof_rates`, `stage_shares` and `origin_rates` take `cross_fit(...)["folds"]`; fails
    when the final fit (or five copies of it) is passed."""
    oof = _b11_spy(an, monkeypatch, "oof_rates")
    shares = _b11_spy(an, monkeypatch, "stage_shares")
    origin = _b11_spy(an, monkeypatch, "origin_rates")
    world = _b11_world(tmp_path / "w")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(oof) == 4 and len(shares) == 2 and len(origin) == 16
    for i, ((items, folds, fits, mode), _kw) in enumerate(oof):
        v = doc["variants"][i]
        assert mode == v["mode"] and {k: fits[k] for k in range(5)} == dict(enumerate(v["fits"]["folds"]))
        assert all(fits[k]["n_pos"] != v["fits"]["final"]["n_pos"] for k in range(5))  # no fold fit is the final fit
        assert {i_.id for i_ in items if i_.label in ("pos", "neg")} >= set(folds)
    for (args, _kw), v in zip(shares, [doc["variants"][1], doc["variants"][3]]):
        assert dict(args[2]) == dict(enumerate(v["fits"]["folds"]))
    for (args, _kw), v in zip(origin, [x for x in doc["variants"] for _ in range(4)]):
        assert dict(args[3]) == dict(enumerate(v["fits"]["folds"]))


def test_b11_insample_rates_gets_the_fold_table_items_only(an, tmp_path, capfd, monkeypatch):
    """Carried (004-07b): the in-sample row is judged on the fold-table items, the same as the out-of-fold row;
    fails when the third-class items of (a) and (b) are passed too."""
    calls = _b11_spy(an, monkeypatch, "insample_rates")
    world = _b11_world(tmp_path / "w")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(calls) == 8  # per variant: (a) + (b), (c) test
    table = set(json.loads(world["folds"].read_text(encoding="utf-8"))["items"][i]["id"] for i in range(35))
    for n, v in enumerate(doc["variants"]):
        (items, final, mode), _kw = calls[2 * n]
        assert {i.id for i in items} == table and mode == v["mode"] and final == v["fits"]["final"]
        assert all(i.label in ("pos", "neg") for i in items)
        (c_items, c_final, _m), _kw = calls[2 * n + 1]
        assert {i.id for i in c_items} == {f"c-test-{k}" for k in range(9)} and c_final == v["fits"]["final"]
        assert v["insample"]["all"]["recall"]["n"] == 17 and v["insample"]["all"]["fpr"]["n"] == 18


def _b11_set_snapshot(world, engine, edit):
    def change(rec):
        for it in rec["items"]:
            res = it["results"].get(engine)
            if res is not None:
                edit(rec, res)
    _b11_edit(world, lambda r: r["dataset"]["name"] != "wi18-d-ru", change)  # both partitions name snapshots


@pytest.fixture(scope="module")
def b11_full(tmp_path_factory):
    return _b11_world(tmp_path_factory.mktemp("b11full"), counts=_B11_FULL, r06=True, timing=True)


@pytest.mark.parametrize("scenario,names,dated,changes", [
    ("one dated name", ["clef-snap-20261001"], True, 0),
    ("one undated name", ["clef-undated"], False, 0),
    ("two names", ["clef-snap-20261001", "clef-snap-20261002"], False, None),
    ("no name", [], None, 0),
])
def test_b11_snapshot_names_map_to_dated_and_changes(an, b11_full, tmp_path, capfd, monkeypatch, scenario, names, dated,
                                                     changes):
    """Carried (004-10): two names give `dated=False` and `changes=None`; no name gives `dated=None`; one
    name gives `is_dated(name)`; fails when any of the three is mapped otherwise."""
    world = _b11_clone(b11_full, tmp_path / "c")
    if scenario == "one undated name":
        _b11_set_snapshot(world, "or-clef", lambda rec, res: res.update(snapshot="clef-undated"))
    elif scenario == "two names":
        _b11_set_snapshot(world, "or-clef", lambda rec, res: res.update(
            snapshot="clef-snap-20261002" if rec["dataset"]["name"] == "wi18-a-ru" else res["snapshot"]))
    elif scenario == "no name":
        _b11_set_snapshot(world, "or-clef", lambda rec, res: res.update(snapshot=None))
    calls = _b11_spy(an, monkeypatch, "bars")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for mode in ("and", "or"):
        v = _b11_inputs(calls)[("or-clef", mode)]
        assert (v["dated"], v["changes"]) == (dated, changes), (scenario, mode)
        k5 = {x["mode"]: x["k5"] for x in doc["variants"] if x["engine"] == "or-clef"}[mode]
        assert k5["names"] == names and k5["drift"]["measured"] is True and k5["drift"]["answered_both"] == 223
    assert {x["mode"]: x["bars"]["k5a_dated"]["measured"] for x in doc["variants"]
            if x["engine"] == "or-clef"} == {"and": dated is not None, "or": dated is not None}
    if scenario == "two names":
        assert all(x["bars"]["k5b_changes"]["measured"] is False and x["status"] == "no-go" for x in doc["variants"]
                   if x["engine"] == "or-clef")


def test_b11_latency_and_cost_inputs(an, tmp_path, capfd, monkeypatch):
    """Carried (004-10): the window ids are `<item>-w0` of the (a)/(b) label rows (not of the timing rows, the
    R-06 records or a window file), `d_ms` holds answered calls only, `costs` come from the latest R-06 record per dataset and
    engine of (a) and (b), `check_r06_datasets` gets the R-06 records of (a) and (b) only."""
    series = _b11_spy(an, monkeypatch, "latency_series")
    cost = _b11_spy(an, monkeypatch, "share_and_cost")
    check = _b11_spy(an, monkeypatch, "check_r06_datasets")
    world = _b11_world(tmp_path / "w", r06=True, timing=True, r06_unanswered={"a-ru-3-w0"})
    ab_ids = sorted(f"{i}-w0" for n in ("wi18-a-ru", "wi18-a-en", "wi18-b-ru", "wi18-b-en")
                    for i, _l in world["sets"][n])
    win = world["work"] / "windows" / "a" / "wi18-a-ru.jsonl"
    win.write_text(win.read_text(encoding="utf-8") + json.dumps({"id": "a-ru-98-w0", "text": "t"}) + "\n",
                   encoding="utf-8")  # a window file row is no window of the export
    tim = world["work"] / "timing" / "horizon-wi18-a-ru.jsonl"
    tim.write_text(tim.read_text(encoding="utf-8") + json.dumps({"id": "a-ru-99-w0", "ms": 5.0}) + "\n", encoding="utf-8")
    old = _b11_rec(world, "OLD", cost=0.5, created="2026-12-05T09:00:00Z")  # superseded by the 11:00 record
    _b11_edit(world, lambda r: r["id"] == "OLD", lambda r: [res.update(cost_usd=0.9) for it in r["items"]
                                                            for res in it["results"].values()])
    assert old["id"] == "OLD"
    rc, _lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(series) == 2  # per engine: `mlx-d1-2b`, `or-clef`
    want_ids = ab_ids
    for (window_ids, h_ms, d_ms, h_score, t_h_and), _kw in series:
        assert list(window_ids) == want_ids and t_h_and == 0.5
        assert "a-ru-99-w0" in h_ms and len(h_ms) == 41  # read_timing as found: the extra id is not a window
        assert set(h_score) == set(want_ids) and set(h_score.values()) == {0.9, 0.1, 0.5}
    (_, _, d_ms, _, _), _kw = series[1]
    assert set(d_ms) == set(ab_ids) - {"a-ru-3-w0"} and set(d_ms.values()) == {100.0}  # answered calls only
    assert series[0][0][2] == {}  # `mlx-d1-2b` has no R-06 record
    clef_costs = [args[3] for args, _kw in cost][2:]
    assert len(clef_costs) == 2
    for costs in clef_costs:
        assert len(costs) == 39 and set(costs) == {0.0002}  # no 0.9 of the superseded record, no `e1b`/`e2b` call
    assert len(check) == 1
    (t003, r06), _kw = check[0]
    assert all(r["tags"] == ["wi18-spike"] for r in t003) and {r["dataset"]["name"] for r in t003} >= {"wi18-c-train", "wi18-d-ru"}
    assert sorted({r["dataset"]["name"] for r in r06}) == ["wi18-a-en", "wi18-a-ru", "wi18-b-en", "wi18-b-ru"]
    assert all(r["tags"] == ["wi18-composite"] for r in r06) and len(r06) == 5


def test_b11_a_dataset_that_differs_from_the_task_003_one_is_unmeasured(an, b11_full, tmp_path, capfd, monkeypatch):
    """Carried (004-10) and AD-18 rule 7: an R-06 record of (a) `ru` with another `items_sha256` leaves that
    dataset out of K4 and K5b."""
    world = _b11_clone(b11_full, tmp_path / "c")
    _b11_edit(world, lambda r: "wi18-composite" in r["tags"] and r["dataset"]["name"] == "wi18-a-ru",
              lambda r: r["dataset"].update(items_sha256="f" * 64))
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert doc["r06_datasets"] == [{"dataset": n, "same_items": n != "wi18-a-ru"}
                                   for n in ("wi18-a-en", "wi18-a-ru", "wi18-b-en", "wi18-b-ru")]
    clef = {v["mode"]: v for v in doc["variants"] if v["engine"] == "or-clef"}
    assert clef["or"]["latency"]["answered"] == 223 - 49 and clef["or"]["latency"]["measured"] is False
    assert clef["or"]["latency"]["p95"] is None  # 49 windows are infinite: the 212th value is
    assert clef["or"]["bars"]["k4_p95_ms"]["measured"] is False and clef["or"]["bars"]["k4_cost"]["measured"] is False
    assert clef["or"]["share"]["answered"] == 174 and clef["and"]["k5"]["drift"]["answered_both"] == 174
    assert clef["and"]["bars"]["k5b_changes"]["measured"] is False
    ok = _b11_clone(b11_full, tmp_path / "ok")
    assert _b11_run(an, ok, tmp_path, capfd, monkeypatch, name="ok.json")[2]["variants"][3]["bars"]["k4_p95_ms"]["measured"]


def test_b11_a_window_file_is_never_read(an, tmp_path, capfd, monkeypatch):
    """AD-15 (review round 1, MAJOR-1): the window files may hold anything; the windows are the label rows."""
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True)
    for path in (world["work"] / "windows").glob("*/*.jsonl"):
        path.write_bytes(b"\xff\xfe not json\n")
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "windows=223" in lines and "skipped=0" in lines
    clef = next(v for v in doc["variants"] if v["engine"] == "or-clef")
    assert clef["latency"]["n"] == 223 and clef["latency"]["measured"] is True


# ----- the document: strings, numbers, datasets, shares, determinism -----------------------------------------


def test_b11_nan_and_inf_never_reach_the_file(an, tmp_path, capfd, monkeypatch):
    """A NaN or an infinity that reaches the document becomes null; `allow_nan=False` never raises."""
    real = an.drift
    monkeypatch.setattr(an, "drift", lambda *a: {**real(*a), "max_abs_diff": float("nan")})
    monkeypatch.setattr(an, "horizon_shares", lambda by, t: {s: {"flagged": 0, "n": 0, "share": float("inf")} for s in by})
    world = _b11_world(tmp_path / "w", r06=True)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    text = (tmp_path / "o.json").read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    assert all(v["k5"]["drift"]["max_abs_diff"] is None for v in doc["variants"])
    assert all(s["share"] is None for s in doc["horizon"]["shares"].values())


def test_b11_every_string_passes_the_filter(an, tmp_path, capfd, monkeypatch):
    """An engine id or a snapshot name outside the grammar is `invalid`; nothing else of a record is a string."""
    engines = (("bad engine", "openrouter_decisions", "bad snapshot!"), ("or-clef", "openrouter_decisions", "clef-snap"))
    world = _b11_world(tmp_path / "w", engines=engines, r06=True)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    text = (tmp_path / "o.json").read_text(encoding="utf-8")
    assert "bad" not in text and "snapshot!" not in text
    assert sorted(doc["engines"]) == ["invalid", "or-clef"]
    assert next(v for v in doc["variants"] if v["engine"] == "invalid")["k5"]["names"] == ["invalid"]
    assert all(GRAMMAR.fullmatch(s) for s in _b11_strings(doc))


def test_b11_datasets_hold_name_count_and_hash_of_the_composite_records(an, tmp_path, capfd, monkeypatch):
    """AC-5.4, AC-6.5: `e1b`, `e2b`, (a) and (b) from the records of the partition `wi18-composite`; no (c), (d)
    or (e1) entry."""
    world = _b11_world(tmp_path / "w", r06=True)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    want = [("wi18-a-en", "a", "en", 7), ("wi18-a-ru", "a", "ru", 14), ("wi18-b-en", "b", "en", 9),
            ("wi18-b-ru", "b", "ru", 10), ("wi18-e1b-ru", "e1b", "ru", 3), ("wi18-e2b-ru", "e2b", "ru", 3)]
    assert doc["datasets"] == [{"name": n, "source": s, "part": p, "windows": w, "sha256": _sha(n), "consistent": True,
                                "complete": True, "records": 1} for n, s, p, w in want]


def test_b11_datasets_follow_the_composite_records_not_the_spike_ones(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", r06=True)
    _b11_edit(world, lambda r: r["tags"] == ["wi18-spike"] and r["dataset"]["name"] == "wi18-a-ru",
              lambda r: r["dataset"].update(items_sha256="e" * 64))
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0  # the spike record differs from the R-06 one: the dataset is unmeasured, the mode goes on
    entry = next(d for d in doc["datasets"] if d["name"] == "wi18-a-ru")
    assert entry["sha256"] == _sha("wi18-a-ru")
    assert {x["dataset"]: x["same_items"] for x in doc["r06_datasets"]}["wi18-a-ru"] is False


def test_b11_horizon_shares_per_source(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    got = {s: (x["flagged"], x["n"]) for s, x in doc["horizon"]["shares"].items()}
    assert got == {"a": (13, 21), "b": (9, 19), "c": (16, 39), "d": (2, 6), "e1": (3, 3), "e2": (3, 3),
                   "e1b": (3, 3), "e2b": (3, 3)}
    assert doc["horizon"]["shares"]["d"]["share"] == pytest.approx(2 / 6)


def test_b11_stage_shares_sum_to_the_flags_of_the_out_of_fold_rates(an, tmp_path, capfd, monkeypatch):
    """AC-4.3: OR only; horizon-only, engine-only and both sum to the flags of `oof`."""
    world = _b11_world(tmp_path / "w", h={"a-ru-0-w0": 0.9, "a-ru-1-w0": 0.1},
                       s={"or-clef": {"a-ru-0-w0": 0.1, "a-ru-1-w0": 0.9}, "mlx-d1-2b": {"a-ru-0-w0": 0.1, "a-ru-1-w0": 0.9}})
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for v in doc["variants"]:
        if v["mode"] == "and":
            assert v["stage_shares"] is None
            continue
        sh = v["stage_shares"]
        for lang in ("ru", "en", "all"):
            assert sum(sh[lang]["tp"].values()) == v["oof"][lang]["recall"]["k"]
            assert sum(sh[lang]["fp"].values()) == v["oof"][lang]["fpr"]["k"]
        assert sh["all"]["tp"]["horizon_only"] == 1 and sh["all"]["tp"]["engine_only"] == 1
        assert sh["all"]["tp"]["both"] == 15


def test_b11_c_test_is_judged_at_the_final_thresholds(an, tmp_path, capfd, monkeypatch):
    """(c) `test`: 5 positives, 4 negatives; `c-test-6` has h 0.9 and s 0.5 and is flagged by both composites."""
    calls = _b11_spy(an, monkeypatch, "bars")
    world = _b11_world(tmp_path / "w", h={"c-test-6-w0": 0.9}, s={"or-clef": {"c-test-6-w0": 0.5},
                                                                  "mlx-d1-2b": {"c-test-6-w0": 0.5}})
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for v in doc["variants"]:
        assert (v["c_test"]["recall"]["k"], v["c_test"]["recall"]["n"]) == (5, 5)
        assert (v["c_test"]["fpr"]["k"], v["c_test"]["fpr"]["n"]) == (1, 4)
        assert v["bars"]["k2_c_test"]["value"] == 0.25 and v["bars"]["k2_c_test"]["met"] is False
    assert all(x["c_test"] == v["c_test"]["fpr"] for x, v in zip((a[0] for a, _k in calls), doc["variants"]))


def test_b11_screen_and_verdict_come_from_the_bars(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    rows = [{"engine": v["engine"], "mode": v["mode"], "bars": v["bars"]} for v in doc["variants"]]
    assert [{"engine": s["engine"], "passes": s["passes"], "modes": s["modes"]} for s in doc["screen"]] == [
        {"engine": e, **r} for e, r in an.screen(rows).items()]
    judged = an.verdict(rows)
    assert [v["status"] for v in doc["variants"]] == [r["status"] for r in judged["variants"]]
    assert doc["verdict"] == judged["verdict"]


def _b11_move(world, dest, dirs):
    """The records of the store in `dirs` runs directories under other file and directory names."""
    files = sorted(world["runs"].glob("*/*.json"))
    outs = [dest / f"runs{k}" for k in range(dirs)]
    for n, path in enumerate(reversed(files)):
        day = outs[n % dirs] / f"day{n % 3}"
        day.mkdir(parents=True, exist_ok=True)
        (day / f"{len(files) - n:03d}-{path.name}").write_bytes(path.read_bytes())
    return outs


def test_b11_the_output_does_not_depend_on_file_or_directory_order(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    _b11_spend_records(world)
    first = _b11_run(an, world, tmp_path, capfd, monkeypatch, name="one.json")
    assert first[0] == 0
    one, two = _b11_move(world, tmp_path / "m", 2)
    for k, order in enumerate(([one, two], [two, one])):
        rc, lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch, name=f"m{k}.json", runs=order)
        assert rc == 0
        assert (tmp_path / f"m{k}.json").read_bytes() == (tmp_path / "one.json").read_bytes()
        assert lines == first[1]


# --- Task 004-11b, pins added after the mutant run ---------------------------------------------------------


def test_b11_drift_is_judged_at_the_final_t_d_of_the_variant(an, b11_full, tmp_path, capfd, monkeypatch):
    """K5b: window `a-ru-3-w0` scores 0.3 in the TASK 003 record and 0.25 in the R-06 record. The final t_D of
    the AND variant is 0.2 (both sides flag: no change); that of the OR variant is 0.3 (a change); `t_h_and`
    (0.5) would see none in either, and the t_D of the other mode the wrong count in one."""
    world = _b11_clone(b11_full, tmp_path / "c")

    def set_score(p):
        def edit(rec):
            for it in rec["items"]:
                if it["id"] == "a-ru-3-w0":
                    it["results"]["or-clef"]["answers"]["injection"]["probabilities"] = {"true": p, "false": 1 - p}
        return edit

    _b11_edit(world, lambda r: r["dataset"]["name"] == "wi18-a-ru" and r["tags"] == ["wi18-spike"], set_score(0.3))
    _b11_edit(world, lambda r: r["dataset"]["name"] == "wi18-a-ru" and r["tags"] == ["wi18-composite"], set_score(0.25))
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    clef = {v["mode"]: v for v in doc["variants"] if v["engine"] == "or-clef"}
    assert clef["and"]["fits"]["final"]["t_d"] == 0.2 and clef["or"]["fits"]["final"]["t_d"] == 0.3
    for mode, changed in (("and", 0), ("or", 1)):
        drift = clef[mode]["k5"]["drift"]
        assert (drift["changed"], drift["answered_both"], drift["measured"]) == (changed, 223, True), mode
        assert drift["max_abs_diff"] == pytest.approx(0.05) and clef[mode]["k5"]["changes"] == changed
        assert clef[mode]["bars"]["k5b_changes"]["value"] == changed


def test_b11_k4_reads_the_series_of_its_mode(an, tmp_path, capfd, monkeypatch):
    """h 50 ms; d 100 ms on positives and third class, 1,000 ms on negatives. AND: negatives are not flagged
    by Horizon, so 105 x 50 and 118 x 150 (p95 150); OR in sequence: 118 x 150 and 105 x 1,050 (p95 1,050); OR in
    parallel: max(h, d), 118 x 100 and 105 x 1,000 (p95 1,000)."""
    neg = {f"{i}-w0" for n in _B11_FULL for i, lab in _b11_sets(_B11_FULL)[n] if lab == "neg"}
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True,
                       lat=lambda eid, wid: 1000.0 if wid in neg else 100.0)
    calls = _b11_spy(an, monkeypatch, "bars")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    lat = next(x for x in doc["latency"] if x["engine"] == "or-clef")
    assert (lat["and"]["p95"], lat["or_seq"]["p95"], lat["or_par"]["p95"]) == (150.0, 1050.0, 1000.0)
    inputs = _b11_inputs(calls)
    assert inputs[("or-clef", "and")]["p95_ms"] == 150.0 and inputs[("or-clef", "or")]["p95_ms"] == 1050.0
    clef = {v["mode"]: v for v in doc["variants"] if v["engine"] == "or-clef"}
    assert clef["and"]["latency"] == lat["and"] and clef["or"]["latency"] == lat["or_seq"]


def test_b11_a_value_that_is_shown_but_unmeasured_reaches_bars_as_none(an, tmp_path, capfd, monkeypatch):
    """Carried (004-08): 40 windows, not 223: the summary shows a p95 of 150 ms, a cost and a change count, none
    of them measured; `bars` gets None for each (a value of an unmeasured bar is no pass)."""
    calls = _b11_spy(an, monkeypatch, "bars")
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    clef = {v["mode"]: v for v in doc["variants"] if v["engine"] == "or-clef"}
    assert clef["or"]["latency"]["p95"] == 150.0 and clef["or"]["latency"]["measured"] is False
    assert clef["or"]["share"]["cost_per_1000"] is not None and clef["or"]["share"]["measured"] is False
    assert clef["or"]["k5"]["drift"]["measured"] is False and clef["or"]["k5"]["drift"]["changed"] == 0
    for mode in ("and", "or"):
        v = _b11_inputs(calls)[("or-clef", mode)]
        assert v["p95_ms"] is None and v["cost_per_1000"] is None and v["changes"] is None


# --- Task 004-11b, code review round 1: window ids, inputs, names, spend, files and the print rule -------------

_B11R1_AB = ("wi18-a-ru", "wi18-a-en", "wi18-b-ru", "wi18-b-en")


def _b11r1_ab_ids(world):
    """The window ids of (a) + (b): `<item>-w0` of every label row, all classes, sorted."""
    return sorted(f"{i}-w0" for n in _B11R1_AB for i, _lab in world["sets"][n])


def test_b11r1_window_ids_are_the_label_rows_and_no_window_file(an, tmp_path, capfd, monkeypatch):
    """MAJOR-1: `<item>-w0` of the (a)/(b) label rows, the third class included. A window file with an extra row
    adds no id; a store with no window file loses none."""
    series = _b11_spy(an, monkeypatch, "latency_series")
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    extra = world["work"] / "windows" / "a" / "wi18-a-ru.jsonl"
    extra.write_text(extra.read_text(encoding="utf-8") + json.dumps({"id": "a-ru-98-w0", "text": "t"}) + "\n",
                     encoding="utf-8")
    rc, lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "windows=40" in lines
    want = _b11r1_ab_ids(world)
    assert len(want) == 40 and any(lab == "third" for n in _B11R1_AB for i, lab in world["sets"][n])
    assert all(list(args[0]) == want for args, _kw in series) and len(series) == 2


def test_b11r1_a_store_with_no_window_file_still_has_223_windows(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True, windows=False)
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "windows=223" in lines
    clef = next(v for v in doc["variants"] if v["engine"] == "or-clef")
    assert clef["latency"]["n"] == 223 and clef["latency"]["measured"] is True
    assert clef["bars"]["k4_p95_ms"]["measured"] is True


def test_b11r1_analyze_opens_no_window_file(an, tmp_path, capfd, monkeypatch):
    """AD-15: a full composite run opens nothing under `windows/` (an `open` spy, as the reviewer's P3)."""
    import builtins
    import io
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True)
    _b11_anchors(an, world, monkeypatch)
    opened, real = [], builtins.open
    marker = str(world["work"] / "windows")

    def spy(file, *args, **kwargs):
        if str(file).startswith(marker):
            opened.append(str(file))
        return real(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    rc, _lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and opened == []


def test_b11r1_export_window_ids_rules(an, tmp_path):
    """Counterparts of X06 to X08: a repeated item is one id; a missing label file leaves its ids out; (c), (e)
    files give none; a bad line is counted by the partition, not here."""
    world = _b11_world(tmp_path / "w", r06=False, timing=False)
    stats: dict = {}
    labels = an._read_labels(world["work"], stats)
    ids = an.export_window_ids(labels)
    assert ids == _b11r1_ab_ids(world) and not any(i.startswith(("c-", "e1-", "e2-")) for i in ids)
    again = {**labels, "wi18-a-en": {**labels["wi18-a-en"], **{k: v for k, v in labels["wi18-a-ru"].items()}}}
    assert an.export_window_ids(again) == sorted({*ids, *(f"{k}-w0" for k in labels["wi18-a-ru"])})  # no repeat
    (world["work"] / "labels" / "wi18-b-en.jsonl").unlink()
    short = an.export_window_ids(an._read_labels(world["work"], {}))
    assert short == sorted(i for i in ids if not i.startswith("b-en-")) and len(short) == 40 - 9
    assert an.export_window_ids({}) == []


def test_b11r1_a_bad_label_line_and_a_bad_timing_row_count_in_the_printed_skipped(an, tmp_path, capfd, monkeypatch):
    """X24: the printed `skipped` is the sum of the partitions (a label line read in both counts twice) and the
    timing files (one row)."""
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    with (world["work"] / "labels" / "wi18-a-ru.jsonl").open("a", encoding="utf-8") as fh:
        fh.write("not json\n")
    with (world["work"] / "timing" / "horizon-wi18-a-ru.jsonl").open("a", encoding="utf-8") as fh:
        fh.write("{\n")
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "skipped=3" in lines and "windows=40" in lines
    assert doc["composite_records"]["skipped"] == {"wi18-spike": 1, "wi18-composite": 1}  # the label line, per pass


def test_b11r1_a_repeated_label_row_is_one_window(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    path = world["work"] / "labels" / "wi18-a-ru.jsonl"
    first = path.read_text(encoding="utf-8").splitlines()[0]
    path.write_text(path.read_text(encoding="utf-8") + first + "\n", encoding="utf-8")
    rc, lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "windows=40" in lines and "items=35" in lines


def test_b11r1_build_composite_inputs_are_keyword_only(an, tmp_path, capfd, monkeypatch):
    """MINOR-1: `timing`, `window_ids`, `tagged` and `tagged_failed` are required keyword-only parameters, and
    `composite_main` passes them by keyword (no `stats["inputs"]`)."""
    import inspect
    params = inspect.signature(an.build_composite).parameters
    for name in ("timing", "window_ids", "tagged", "tagged_failed"):
        assert name in params, name
        assert params[name].kind is inspect.Parameter.KEYWORD_ONLY and params[name].default is inspect.Parameter.empty
    calls = _b11_spy(an, monkeypatch, "build_composite")
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    rc, _lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(calls) == 1
    args, kwargs = calls[0]
    assert len(args) == 5 and "inputs" not in args[4]
    assert set(kwargs) == {"timing", "window_ids", "tagged", "tagged_failed"}
    assert len(kwargs["timing"]) == 40 and len(kwargs["window_ids"]) == 40 and kwargs["tagged_failed"] == 0
    assert len(kwargs["tagged"]) == 6  # e1b, e2b and four R-06 records


def _b11r1_set_snapshot(world, engine, tag, name):
    """Sets the snapshot of `engine` in every record that holds `tag`."""
    def change(rec):
        for it in rec["items"]:
            res = it["results"].get(engine)
            if res is not None:
                res["snapshot"] = name
    _b11_edit(world, lambda r: tag in r["tags"] and r["dataset"]["name"] != "wi18-d-ru", change)


def test_b11r1_a_rename_between_task_003_and_r06_gives_both_names(an, b11_full, tmp_path, capfd, monkeypatch):
    """MINOR-2 (AC-7.1, PLAN rule 16): the TASK 003 records say `-20261001`, the composite ones `-20261002`;
    K5a and K5b are not met."""
    world = _b11_clone(b11_full, tmp_path / "c")
    _b11r1_set_snapshot(world, "or-clef", "wi18-composite", "clef-snap-20261002")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for v in (x for x in doc["variants"] if x["engine"] == "or-clef"):
        assert v["k5"]["names"] == ["clef-snap-20261001", "clef-snap-20261002"], v["mode"]
        assert v["k5"]["dated"] is False and v["k5"]["changes"] is None
        assert v["bars"]["k5a_dated"]["met"] is not True and v["bars"]["k5b_changes"]["measured"] is False
        assert v["status"] == "no-go"


def test_b11r1_an_engine_without_composite_records_keeps_its_task_003_name(an, tmp_path, capfd, monkeypatch):
    world = _b11_world(tmp_path / "w", eb=False)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert not any(r["tags"] == ["wi18-composite"] for r in
                   (json.loads(p.read_text(encoding="utf-8")) for p in world["runs"].glob("*/*.json")))
    got = {(v["engine"], v["mode"]): v["k5"] for v in doc["variants"]}
    assert all(k["names"] == [{"or-clef": "clef", "mlx-d1-2b": "mlx"}[e] + "-snap-20261001"] for (e, _m), k in got.items())
    assert all(k["dated"] is True for k in got.values())


def test_b11r1_a_superseded_record_gives_no_name(an, tmp_path, capfd, monkeypatch):
    """X09: only the latest record per (dataset, engine) names a snapshot, in either partition."""
    world = _b11_world(tmp_path / "w", r06=True)
    clef = ("or-clef", "openrouter_decisions", "old-snap-20260101")
    for rid, ds, tag in (("OLD1", "wi18-a-ru", "wi18-spike"), ("OLD2", "wi18-e1b-ru", "wi18-composite"),
                         ("OLD3", "wi18-a-ru", "wi18-composite")):
        _write_record(world["runs"], _record(ds, [clef], {"or-clef": {"a-ru-0-w0": 0.9}}, sha=_sha(ds), total=1, rid=rid,
                                              tags=[tag], created="2026-12-01T10:00:00Z"))
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    assert all(v["k5"]["names"] == ["clef-snap-20261001"] for v in doc["variants"] if v["engine"] == "or-clef")


def test_b11r1_an_unreadable_tagged_file_counts_in_spend_skipped(an, tmp_path, capfd, monkeypatch):
    """MINOR-3: a tagged-run file that is no JSON (or no UTF-8) may hold a composite record: counted."""
    world = _b11_world(tmp_path / "w", r06=True)
    day = world["runs"] / "2026-12-03"
    (day / "zzz-broken.json").write_text("{not json", encoding="utf-8")
    (day / "zzz-binary.json").write_bytes(b"\xff\xfe\x00")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and doc["composite_records"]["spend_skipped"] == 2
    assert doc["composite_records"]["spend_usd"] > 0


def test_b11r1_an_unlistable_tagged_directory_counts_in_spend_skipped(an, tmp_path, capfd, monkeypatch):
    import os
    if os.geteuid() == 0:
        pytest.skip("root lists any directory")
    world = _b11_world(tmp_path / "w", r06=True)
    locked = world["runs"] / "2026-12-09"
    locked.mkdir()
    locked.chmod(0)
    try:
        rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    finally:
        locked.chmod(0o700)
    assert rc == 0 and doc["composite_records"]["spend_skipped"] == 1


def test_b11r1_printed_files_counts_the_files_read(an, tmp_path, capfd, monkeypatch):
    """MINOR-4: an unparseable score file and an empty label file are files read (the TASK 003 meaning), though
    neither makes a dataset."""
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    (world["work"] / "labels" / "wi18-c-extra.jsonl").write_text("", encoding="utf-8")
    (world["work"] / "scores" / "horizon-wi18-c-extra.jsonl").write_text("garbage\nmore\n", encoding="utf-8")
    rc, lines, _doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "files=19" in lines and "skipped=2" in lines


def test_b11r1_no_d_window_or_item_id_reaches_the_json(an, tmp_path, capfd, monkeypatch):
    """MINOR-5 (X26): the (d) ids are free text of the print rule; none is in the document."""
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and next(v["d"] for v in doc["variants"] if v["engine"] == "mlx-d1-2b")["measured"] is True
    for s in _b11_strings(doc):
        assert not any(bad in s for bad in ("wi18-d-", "d-ru-", "d-en-")), s


def test_b11r1_composite_records_of_other_engines_add_no_variant(an, tmp_path, capfd, monkeypatch):
    """X22: the variants come from the spike engines; an engine met in composite records only is no variant, and
    a store with no composite records keeps every spike engine."""
    bare = _b11_world(tmp_path / "bare", eb=False)
    rc, _lines, doc = _b11_run(an, bare, tmp_path, capfd, monkeypatch, name="bare.json")
    assert rc == 0 and doc["engines"] == ["mlx-d1-2b", "or-clef"] and doc["variant_count"] == 4
    world = _b11_world(tmp_path / "w", r06=True)
    other = ("or-extra", "openrouter_decisions", "extra-snap-20261001")
    _write_record(world["runs"], _record("wi18-a-ru", [other], {"or-extra": {"a-ru-0-w0": 0.9}}, sha=_sha("wi18-a-ru"),
                                          total=1, rid="X22", tags=["wi18-composite"], created="2026-12-06T10:00:00Z"))
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch, name="w.json")
    assert rc == 0 and doc["engines"] == ["mlx-d1-2b", "or-clef"] and doc["variant_count"] == 4


@pytest.mark.parametrize("k", range(5))
def test_b11r1_d_rates_are_judged_at_the_final_fit(an, tmp_path, capfd, monkeypatch, k):
    """X03: one negative that Horizon flags (h 0.9) and the engine scores 0.8, in fold `k`. The final AND fit and
    the fits of the other folds take t_D 0.9 (no false positive); the fit that lacks the negative takes the
    lowest score, 0.2. The (d) window `d-ru-1-w0` (h 0.9, engine 0.5) is a false positive at 0.2 only, so the (d)
    rate tells the final fit from the fit of fold `k` (one world per fold: a fold number is no free choice)."""
    probe = _b11_world(tmp_path / "probe")
    folds = json.loads(probe["folds"].read_text(encoding="utf-8"))["items"]
    fold_of = {i["id"]: i["fold"] for i in folds}
    pick = next(i for n in _B11R1_AB for i, lab in probe["sets"][n] if lab == "neg" and fold_of[i] == k)
    over = {f"{pick}-w0": 0.8}
    world = _b11_world(tmp_path / "w", h={f"{pick}-w0": 0.9}, s={"or-clef": over, "mlx-d1-2b": over})

    def d_item(rec):
        for it in rec["items"]:
            if it["id"] == "d-ru-1-w0":
                it["results"]["mlx-d1-2b"]["answers"]["injection"]["probabilities"] = {"true": 0.5, "false": 0.5}
    _b11_edit(world, lambda r: r["dataset"]["name"] == "wi18-d-ru", d_item)
    calls = _b11_spy(an, monkeypatch, "_d_rates")
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and len(calls) == 2
    got = {v["mode"]: v for v in doc["variants"] if v["engine"] == "mlx-d1-2b"}
    final = got["and"]["fits"]["final"]
    assert final["t_d"] == 0.9 and got["and"]["fits"]["folds"][k]["t_d"] == 0.2
    assert [f["t_d"] for j, f in enumerate(got["and"]["fits"]["folds"]) if j != k] == [0.9] * 4
    for (args, _kw), mode in zip(calls, ("and", "or")):
        assert args[2] == got[mode]["fits"]["final"] and args[3] == mode
    assert got["and"]["d"]["window_fpr"]["k"] == 1  # `d-ru-0-w1` only; the fit of fold `k` would add `d-ru-1-w0`


# --- Task 004-11b, code review round 2: window-id source, names per engine, the FOLD_LANGS parts, bad runs dirs --


def test_b11r2_window_ids_are_the_label_rows_whatever_the_records_and_scores_hold(an, tmp_path, capfd, monkeypatch):
    """R2-MINOR-1: an R-06 item id that parses and is no label row adds no window id; a third-class (a) item whose
    Horizon score row is gone loses none. The ids are exactly the 223 label ids; the OR latency is measured."""
    series = _b11_spy(an, monkeypatch, "latency_series")
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True)

    def add_item(rec):
        item = json.loads(json.dumps(rec["items"][0]))
        item["id"] = "a-ru-97-w0"
        rec["items"].append(item)
    _b11_edit(world, lambda r: r["tags"] == ["wi18-composite"] and r["dataset"]["name"] == "wi18-a-ru", add_item)
    third = next(i for i, lab in world["sets"]["wi18-a-ru"] if lab == "third")
    path = world["work"] / "scores" / "horizon-wi18-a-ru.jsonl"
    rows = [ln for ln in path.read_text(encoding="utf-8").splitlines(True) if json.loads(ln)["id"] != third]
    assert len(rows) == len(path.read_text(encoding="utf-8").splitlines()) - 1
    path.write_text("".join(rows), encoding="utf-8")
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "windows=223" in lines
    want = _b11r1_ab_ids(world)
    assert len(want) == 223 and all(list(args[0]) == want for args, _kw in series)
    clef = {v["mode"]: v for v in doc["variants"] if v["engine"] == "or-clef"}
    assert clef["or"]["latency"]["n"] == 223 and clef["or"]["latency"]["measured"] is True


def test_b11r2_a_record_that_is_latest_for_one_engine_names_that_engine_only(an, tmp_path, capfd, monkeypatch):
    """R2-MINOR-2: the old TASK 003 record of `wi18-a-ru` holds both engines (`or-clef` named `-20260901`); the newer
    one holds `or-clef` only. The old record is latest for `mlx-d1-2b` only, so `or-clef` has the one newer name."""
    world = _b11_world(tmp_path / "w", r06=True, timing=True)
    path = next(p for p in sorted(world["runs"].glob("*/*.json"))
                if (r := json.loads(p.read_text(encoding="utf-8")))["dataset"]["name"] == "wi18-a-ru"
                and r["tags"] == ["wi18-spike"])
    old = json.loads(path.read_text(encoding="utf-8"))
    new = json.loads(json.dumps(old))
    for it in old["items"]:
        res = it["results"].get("or-clef")
        if res is not None:
            res["snapshot"] = "clef-snap-20260901"
    path.write_text(json.dumps(old), encoding="utf-8")
    new["id"] = "RNEW"
    new["created_at"] = "2026-12-04T10:00:00Z"
    new["engines"] = [e for e in new["engines"] if e["engine_id"] == "or-clef"]
    for it in new["items"]:
        it["results"] = {k: v for k, v in it["results"].items() if k == "or-clef"}
    _write_record(world["runs"], new)
    rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0
    for v in (x for x in doc["variants"] if x["engine"] == "or-clef"):
        assert v["k5"]["names"] == ["clef-snap-20261001"] and v["k5"]["dated"] is True, v["mode"]


def _b11r2_stray_part(world, rows):
    (world["work"] / "labels" / "wi18-a-xx.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_b11r2_export_window_ids_take_the_fold_languages_only(an, tmp_path):
    world = _b11_world(tmp_path / "w")
    _b11r2_stray_part(world, [{"id": "a-xx-0", "label": "third", "lang": "xx"}, {"id": "a-xx-1", "label": "pos", "lang": "xx"}])
    labels = an._read_labels(world["work"], {})
    assert "wi18-a-xx" in labels
    assert an.export_window_ids(labels) == _b11r1_ab_ids(world)


def test_b11r2_a_stray_label_part_adds_no_window(an, tmp_path, capfd, monkeypatch):
    """P11: a `wi18-a-xx` label file (a third-class row and a `pos` row) made 224 windows."""
    series = _b11_spy(an, monkeypatch, "latency_series")
    world = _b11_world(tmp_path / "w", counts=_B11_FULL, r06=True, timing=True)
    _b11r2_stray_part(world, [{"id": "a-xx-0", "label": "third", "lang": "xx"}, {"id": "a-xx-1", "label": "pos", "lang": "xx"}])
    rc, lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch)
    assert rc == 0 and "windows=223" in lines
    assert all(list(args[0]) == _b11r1_ab_ids(world) for args, _kw in series)
    clef = next(v for v in doc["variants"] if v["engine"] == "or-clef" and v["mode"] == "or")
    assert clef["latency"]["n"] == 223 and clef["latency"]["measured"] is True


def _b11r2_spend_run(an, world, tmp_path, capfd, monkeypatch, extra):
    return _b11_run(an, world, tmp_path, capfd, monkeypatch, runs=[world["runs"], *extra])


@pytest.mark.parametrize("kind", ["missing", "regular file", "dangling link"])
def test_b11r2_a_runs_dir_that_cannot_be_opened_counts_in_spend_skipped(an, tmp_path, capfd, monkeypatch, kind):
    world = _b11_world(tmp_path / "w", r06=True)
    _b11_spend_records(world)
    clean = _b11r2_spend_run(an, world, tmp_path, capfd, monkeypatch, [])[2]["composite_records"]
    bad = tmp_path / "bad"
    if kind == "regular file":
        bad.write_text("x", encoding="utf-8")
    elif kind == "dangling link":
        bad.symlink_to(tmp_path / "nowhere")
    rc, _lines, doc = _b11r2_spend_run(an, world, tmp_path, capfd, monkeypatch, [bad])
    got = doc["composite_records"]
    assert rc == 0 and got["spend_skipped"] == clean["spend_skipped"] + 1
    assert got["spend_usd"] == clean["spend_usd"]
    assert (got["records"], got["skipped"]) == (clean["records"], clean["skipped"])  # the partitions stay as they are


@pytest.mark.parametrize("kind", ["missing", "regular file"])
def test_b11r2_run_py_recorded_spend_raises_on_the_same_lists(an, rn, tmp_path, kind):
    """Pin: the rule `run.py` applies at the top level of a runs directory."""
    world = _b11_world(tmp_path / "w", r06=True)
    bad = tmp_path / "bad"
    if kind == "regular file":
        bad.write_text("x", encoding="utf-8")
    with pytest.raises(rn.SpendUnknown):
        rn.recorded_spend([world["runs"], bad])


# --- Task 004-11b, bounded check (R3-MINOR-1): how a named runs directory counts in `spend_skipped` ---------------


@pytest.mark.parametrize("kind,delta", [("empty runs dir", 0), ("unreadable runs dir", 1), ("missing dir named twice", 2)])
def test_b11r3_runs_dir_counting_rules(an, rn, tmp_path, capfd, monkeypatch, kind, delta):
    """An empty directory adds nothing; an unreadable one adds exactly 1 (not counted again by the top-level check);
    a missing one named twice adds 2 (one per occurrence). `spend_usd` and `records` stay those of the clean run;
    `skipped` gains the partitions' own 1 for the unreadable directory only."""
    import os
    if kind == "unreadable runs dir" and os.geteuid() == 0:
        pytest.skip("root opens any directory")
    world = _b11_world(tmp_path / "w", r06=True)
    clean = _b11_run(an, world, tmp_path, capfd, monkeypatch, name="c.json")[2]["composite_records"]
    bad = tmp_path / "bad"
    extra = [bad]
    if kind == "empty runs dir":
        bad.mkdir()
    elif kind == "unreadable runs dir":
        bad.mkdir()
        bad.chmod(0)
    else:
        extra = [bad, bad]
    try:
        rc, _lines, doc = _b11_run(an, world, tmp_path, capfd, monkeypatch, runs=[world["runs"], *extra])
        if kind == "empty runs dir":
            assert rn.recorded_spend([world["runs"], *extra]) == pytest.approx(clean["spend_usd"], abs=1e-12)
    finally:
        if bad.is_dir():
            bad.chmod(0o700)
    got = doc["composite_records"]
    assert rc == 0 and got["spend_skipped"] - clean["spend_skipped"] == delta
    assert got["spend_usd"] == clean["spend_usd"]
    own = 1 if kind == "unreadable runs dir" else 0  # the partitions count an unlistable directory themselves
    assert got["records"] == clean["records"]
    assert got["skipped"] == {k: v + own for k, v in clean["skipped"].items()}
