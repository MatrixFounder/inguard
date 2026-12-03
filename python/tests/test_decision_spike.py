"""Task 003-02: stub tests of the WI-18 decision-spike harness (`eval/decision-spike/`).

TC-STUB-01 to TC-STUB-07. Task 003-06 replaced the `analyze.py` case of TC-STUB-03; Task 003-07 replaces the rest. Every test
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
]


@pytest.mark.parametrize("script,args", STUB_VALID)
def test_stub_03_valid_arguments_exit_3(script, args, tmp_path):
    # Task 003-07 replaces these cases (Task 003-06 replaced the analyze case).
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
    got = {d["name"]: (d["items"], d["sha256"]) for d in doc["datasets"]}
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
        + json.dumps({"id": "a-ru-2-w0", "window": 0, "score": 0.2}) + "\n", encoding="utf-8")
    assert an.load_scores(work) == {"wi18-a-ru": {"a-ru-1-w1": 0.4, "a-ru-2-w0": 0.2}}
    (work / "labels" / "wi18-a-ru.jsonl").write_text(
        json.dumps({"id": "a-ru-1", "label": "pos", "lang": "ru"}) + "\n", encoding="utf-8")
    (work / "labels" / "wi18-d-ru.jsonl").write_text(
        json.dumps({"id": "d-ru-1", "label": "pos", "lang": "ru"}) + "\n", encoding="utf-8")
    labels = an.load_labels(work)
    assert labels["wi18-a-ru"]["a-ru-1"]["label"] == "pos"
    assert "wi18-d-ru" not in labels  # every (d) item is a negative (D-10)
