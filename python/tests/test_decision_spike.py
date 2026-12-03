"""Task 003-02: stub tests of the WI-18 decision-spike harness (`eval/decision-spike/`).

TC-STUB-01 to TC-STUB-07. Tasks 003-06 and 003-07 replace the stub case (TC-STUB-03). Every test
writes into a pytest temporary directory; none reads the spike work directory.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

SPIKE_DIR = Path(__file__).resolve().parents[2] / "eval" / "decision-spike"
SCRIPTS = ("export", "horizon", "run", "analyze")
MARKER = "ZQX-D-MARKER"
LINE_RE = re.compile(
    r"^(?:"
    r"(?:txt_files|items|windows|files|rows|positives|negatives|third_class|records|scored|skipped|runs|calls)=[0-9]+"
    r"|(?:dataset_sha256|scores_sha256)=(?:[0-9a-f]{64}|invalid)"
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
    ]
    for script, args in cases:
        r = _run(script, args, tmp_path)
        assert r.returncode == 2, (script, args, r.returncode, r.stderr[-300:])


STUB_VALID = [
    ("export", ["registry", "--playground-dir", "{d}", "--work-dir", "{d}"]),
    ("export", ["horizon-files", "--work-dir", "{d}"]),
    ("export", ["data", "--source", "a", "--work-dir", "{d}", "--sidecar-url", "http://127.0.0.1:8093",
                "--playground-dir", "{d}"]),
    ("horizon", ["--source", "c", "--work-dir", "{d}", "--sidecar-url", "http://127.0.0.1:8093"]),
    ("run", ["--print-budget", "--runs-dir", "{d}"]),
    ("run", ["--source", "a", "--engine", "or-d1.1", "--api", "http://127.0.0.1:8790", "--runs-dir", "{d}",
             "--estimate-only"]),
    ("run", ["--source", "d", "--engine", "mlx-d1-2b", "--api", "http://127.0.0.1:8792", "--runs-dir", "{d}"]),
    ("analyze", ["--work-dir", "{d}", "--runs-dir", "{d}", "--out", "{d}/out.json"]),
]


@pytest.mark.parametrize("script,args", STUB_VALID)
def test_stub_03_valid_arguments_exit_3(script, args, tmp_path):
    # Tasks 003-06 and 003-07 replace this case.
    args = [a.replace("{d}", str(tmp_path)) for a in args]
    r = _run(script, args, tmp_path)
    assert r.returncode == 3, r.stderr[-300:]
    assert r.stdout.splitlines() == ["error=NotImplementedError"]
    assert r.stderr == ""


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
    assert spike.SHA256_NAMES == {"dataset_sha256", "scores_sha256"}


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


def test_stub_04_horizon_pins_equal_sidecar():
    from inguard.sidecar import model

    spike = _load("_spike")
    assert spike.HORIZON_MODEL_SHA256 == model.DEFAULT_HORIZON_MODEL_SHA256
    assert spike.HORIZON_TOKENIZER_SHA256 == model.DEFAULT_HORIZON_TOKENIZER_SHA256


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
    assert set(lay) == {"windows", "labels", "local_data", "scores", "horizon", "registry"}
    assert all(str(p).startswith(str(tmp_path / "w")) for p in lay.values())
    assert not (tmp_path / "w").exists()
    assert str(spike.default_work_dir()).startswith(str(tmp_path / "home"))


def test_stub_06_questions_file():
    data = json.loads((SPIKE_DIR / "questions.json").read_text(encoding="utf-8"))
    assert set(data) == {"questions", "suffixes"}
    assert set(data["questions"]) == {"ru", "en"} and set(data["suffixes"]) == {"ru", "en"}
    texts = {}
    for group in ("questions", "suffixes"):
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
    sidecar = "http://127.0.0.1:8093"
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
