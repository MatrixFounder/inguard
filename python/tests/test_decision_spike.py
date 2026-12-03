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
    sys.path.insert(0, str(SPIKE_DIR))
    try:
        spec = importlib.util.spec_from_file_location(f"_spike_test_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(SPIKE_DIR))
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
    assert "system" in en and "ignore" in en
    assert "система" in ru and "игнорировать" in ru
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
        # usage errors echo argument values in argparse: they must stay silent as well
        ("export", ["data", "--source", "d", "--work-dir", tx, "--sidecar-url", sidecar, "--playground-dir", tx]),
        ("run", ["--source", "d", "--engine", f"{MARKER}", "--api", "http://127.0.0.1:8792", "--runs-dir", tx]),
        ("run", ["--source", "d", "--runs-dir", tx, f"--{MARKER}"]),
    ]
    for script, args in runs:
        r = _run(script, args, tmp_path)
        for stream in (r.stdout, r.stderr):
            assert MARKER not in stream
            assert "Traceback" not in stream
        assert r.stderr == "", (script, r.stderr[-200:])
        lines = r.stdout.splitlines()
        assert lines and all(LINE_RE.match(line) for line in lines), (script, lines)


def test_stub_07_guarded_main_catches_everything(spike):
    # An exception that carries the marker reaches neither stream; only its class name does.
    import logging
    import warnings

    class Boom(Exception):
        pass

    def main(argv):
        logging.getLogger("x").error(MARKER)
        warnings.warn(MARKER)
        print(MARKER, file=sys.stderr)
        raise Boom(MARKER)

    out, err = io.StringIO(), io.StringIO()
    old_err = sys.stderr
    sys.stderr = err
    try:
        with redirect_stdout(out):
            rc = spike.guarded_main(main, ["--source", "d"])
    finally:
        sys.stderr = old_err
    assert rc == 1
    assert out.getvalue() == "error=Boom\n"
    assert MARKER not in err.getvalue()
