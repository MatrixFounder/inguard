"""Stub-stage tests of Task 002-04: sidecar startup contract (constants, codes, CLI helpers)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, get_args

from synthetic.make_synthetic_onnx import build_synthetic_model_dir
import pytest

import inguard.sidecar as sidecar
from inguard.sidecar import __main__ as sidecar_main
from inguard.sidecar.model import STARTUP_FAILURE_CODES, SidecarErrorCode

_ENV_NAMES = (
    "INGUARD_AUTH_TOKEN",
    "INGUARD_ALLOW_UNAUTHENTICATED_BIND",
    "INGUARD_PORT",
    "INGUARD_MAX_BODY_BYTES",
    "INGUARD_MODEL_DIR",
    "INGUARD_MODEL_FILE",
    "INGUARD_MODEL_SHA256",
    "INGUARD_TOKENIZER_SHA256",
)

# `tokenizer.json` v2.2.2 (revision `68b61bf`, TASK 006 AC-1.1).
_TOKENIZER_V2_2_2 = "d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1"
# v2.2.1 (revision `678a931`): its normalizer deletes the text inside ANSI OSC sequences (SEC-20).
_TOKENIZER_V2_2_1_SEC_20 = "f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5"


def test_e2e_main_127_0_0_1_keeps_current_behaviour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-E2E-01: loopback without a token still starts (Task 002-09 keeps it)."""
    art = build_synthetic_model_dir(tmp_path / "m")
    calls: list[tuple[str, int]] = []

    def fake_serve(app: Any, host: str, port: int) -> None:
        calls.append((host, port))

    monkeypatch.setattr(sidecar_main, "_serve", fake_serve)
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256)
    rc = sidecar_main.main(["--model-dir", str(art.model_dir), "--host", "127.0.0.1"])
    assert rc == 0
    assert calls == [("127.0.0.1", 8080)]


def test_unit_tokenizer_digest_literal_and_export() -> None:
    """TC-UNIT-01 (TASK 006 AC-1.1, AC-1.5): the v2.2.2 literal, never the v2.2.1 file of SEC-20."""
    assert sidecar.DEFAULT_HORIZON_TOKENIZER_SHA256 != _TOKENIZER_V2_2_1_SEC_20
    assert sidecar.DEFAULT_HORIZON_TOKENIZER_SHA256 == _TOKENIZER_V2_2_2
    assert "DEFAULT_HORIZON_TOKENIZER_SHA256" in sidecar.__all__
    assert "DEFAULT_HORIZON_MODEL_SHA256" in sidecar.__all__
    assert sidecar.TOKENIZER_SHA256_UNPINNED == "unpinned"
    assert sidecar.STARTUP_FAILURE_CODES is STARTUP_FAILURE_CODES
    assert "TOKENIZER_SHA256_UNPINNED" in sidecar.__all__
    assert "STARTUP_FAILURE_CODES" in sidecar.__all__
    assert sidecar.SidecarConfig(model_dir=Path("x")).expected_tokenizer_sha256 == _TOKENIZER_V2_2_2


def test_unit_startup_failure_codes_closed_set() -> None:
    """TC-UNIT-02: exactly the seven codes of ARCHITECTURE §4.1."""
    assert isinstance(STARTUP_FAILURE_CODES, frozenset)
    assert STARTUP_FAILURE_CODES == {
        "invalid_configuration",
        "auth_token_required",
        "model_file_missing",
        "tokenizer_sha256_invalid",
        "model_sha256_mismatch",
        "tokenizer_sha256_mismatch",
        "model_load_failed",
    }
    assert set(get_args(SidecarErrorCode)) == {
        "model_file_missing",
        "model_sha256_mismatch",
        "tokenizer_sha256_invalid",
        "tokenizer_sha256_mismatch",
        "window_exceeds_max_tokens",
    }


def test_unit_cli_helpers() -> None:
    """TC-UNIT-03 (Task 002-04 stub, Task 002-09 rule C-9 outcomes)."""
    assert sidecar_main.resolve_port(None, {}) == 8080
    assert sidecar_main.resolve_port(None, {"INGUARD_PORT": "9090"}) == 9090
    assert sidecar_main.resolve_port("9091", {"INGUARD_PORT": "9090"}) == 9091
    assert sidecar_main.parse_opt_in("1") is True
    assert sidecar_main.parse_opt_in(None) is False
    assert sidecar_main.parse_opt_in("") is False
    assert sidecar_main.check_bind_guard("0.0.0.0", "", False) == "auth_token_required"
    assert sidecar_main.check_bind_guard("0.0.0.0", "", True) is None
    assert sidecar_main.check_bind_guard("0.0.0.0", "t" * 32, False) is None
    assert sidecar_main.check_bind_guard("127.0.0.1", "", False) is None
    assert {"resolve_port", "parse_opt_in", "check_bind_guard"} <= set(sidecar_main.__all__)


def test_unit_fail_rejects_unknown_code(capsys: pytest.CaptureFixture[str]) -> None:
    """TC-UNIT-04 (m-18): a code outside the closed set is a programming error."""
    with pytest.raises(ValueError):
        sidecar_main._fail("not_a_code")
    assert capsys.readouterr().err == ""
    for code in sorted(STARTUP_FAILURE_CODES):
        assert sidecar_main._fail(code) == 1
        line = json.loads(capsys.readouterr().err.strip())
        assert line == {"event": "startup_failed", "error": code}


def test_unit_fail_rejects_unknown_code_under_python_o() -> None:
    """TC-UNIT-04 (m-18): the check is an explicit `if`, so `python -O` keeps it."""
    probe = (
        "from inguard.sidecar.__main__ import _fail\n"
        "try:\n"
        "    _fail('not_a_code')\n"
        "except ValueError:\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(3)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-O", "-c", probe], capture_output=True, text=True, check=False, timeout=60
    )
    assert proc.returncode == 0, proc.stderr


def test_unit_main_warmup_overflow_is_model_load_failed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """B-1: a warm-up `WindowExceedsMaxTokens` prints one `model_load_failed` line, no traceback."""
    from tokenizers import Tokenizer
    from tokenizers.processors import TemplateProcessing

    art = build_synthetic_model_dir(tmp_path / "m")
    tok = Tokenizer.from_file(str(art.tokenizer_path))
    tok.post_processor = TemplateProcessing(
        single="[CLS] " * 1025 + "$A", special_tokens=[("[CLS]", 2)]
    )
    tok.save(str(art.tokenizer_path))
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: None)
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    # The test edits tokenizer.json on purpose, so pin the edited file's digest.
    monkeypatch.setenv(
        "INGUARD_TOKENIZER_SHA256", hashlib.sha256(art.tokenizer_path.read_bytes()).hexdigest()
    )
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    lines = [ln for ln in capsys.readouterr().err.splitlines() if "startup_failed" in ln]
    assert len(lines) == 1
    assert json.loads(lines[0]) == {
        "event": "startup_failed",
        "error": "model_load_failed",
        "detail": "WindowExceedsMaxTokens",
    }


# --- Task 002-09: rule C-9 bind guard, token minimum, opt-in, port ---------------------------------

_TOKEN32 = "t" * 32

def _run_main(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    env: dict[str, str] | None = None,
    tokenizer_sha: str | None = None,
) -> tuple[int, list[dict[str, Any]], list[tuple[str, int]]]:
    """Run `main()` with a stubbed `_serve`; return (rc, JSON stderr lines, served (host, port))."""
    art = build_synthetic_model_dir(tmp_path / "m")
    served: list[tuple[str, int]] = []
    monkeypatch.setattr(sidecar_main, "_serve", lambda app, host, port: served.append((host, port)))
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", tokenizer_sha or art.tokenizer_sha256)
    for k, v in (env or {}).items():
        monkeypatch.setenv(k, v)
    capsys.readouterr()
    rc = sidecar_main.main(["--model-dir", str(art.model_dir), *argv])
    lines = []
    for ln in capsys.readouterr().err.splitlines():
        if ln.startswith("{"):
            lines.append(json.loads(ln))
    return rc, lines, served


def _failed(lines: list[dict[str, Any]]) -> list[str]:
    return [ln["error"] for ln in lines if ln.get("event") == "startup_failed"]


@pytest.mark.parametrize(
    ("env", "code"),
    [
        ({}, "auth_token_required"),
        ({"INGUARD_AUTH_TOKEN": ""}, "auth_token_required"),
        ({"INGUARD_AUTH_TOKEN": "t" * 31}, "invalid_configuration"),
        ({"INGUARD_ALLOW_UNAUTHENTICATED_BIND": "yes"}, "invalid_configuration"),
        ({"INGUARD_ALLOW_UNAUTHENTICATED_BIND": "0"}, "invalid_configuration"),
        ({"INGUARD_ALLOW_UNAUTHENTICATED_BIND": "false"}, "invalid_configuration"),
        ({"INGUARD_AUTH_TOKEN": "t" * 31, "INGUARD_ALLOW_UNAUTHENTICATED_BIND": "1"}, "invalid_configuration"),
    ],
)
def test_unit_main_non_loopback_failures_print_one_line_and_bind_nothing(
    env: dict[str, str],
    code: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """TC-UNIT-01 / TC-UNIT-02 (AC-3.1, AC-3.2, AC-3.3, AC-3.4): one line, exit 1, nothing served."""
    rc, lines, served = _run_main(tmp_path, monkeypatch, capsys, ["--host", "0.0.0.0"], env)
    assert rc == 1
    assert _failed(lines) == [code]
    assert served == []


@pytest.mark.parametrize(
    ("argv", "env"),
    [
        (["--port", "0"], {}),
        ([], {"INGUARD_PORT": "70000"}),
        ([], {"INGUARD_MAX_BODY_BYTES": "x"}),
        ([], {"INGUARD_MAX_BODY_BYTES": "0"}),
    ],
)
def test_unit_main_config_errors_report_before_the_bind_guard(
    argv: list[str],
    env: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Rule C-9 order: steps 2 and 3 report before step 4 (no token on a non-loopback host)."""
    rc, lines, served = _run_main(tmp_path, monkeypatch, capsys, ["--host", "0.0.0.0", *argv], env)
    assert rc == 1
    assert _failed(lines) == ["invalid_configuration"]
    assert served == []


def test_unit_main_non_loopback_accepts_32_char_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-UNIT-01, TC-E2E-01: 32 characters pass; no opt-in event without the waiver."""
    rc, lines, served = _run_main(
        tmp_path, monkeypatch, capsys, ["--host", "0.0.0.0"], {"INGUARD_AUTH_TOKEN": _TOKEN32}
    )
    assert rc == 0
    assert served == [("0.0.0.0", 8080)]
    assert _failed(lines) == []
    assert not [ln for ln in lines if ln.get("event") == "unauthenticated_bind_allowed"]


def test_unit_main_opt_in_waives_guard_and_serves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-UNIT-01 (AC-3.3): opt-in `1` and no token serves."""
    rc, lines, served = _run_main(
        tmp_path, monkeypatch, capsys, ["--host", "0.0.0.0"], {"INGUARD_ALLOW_UNAUTHENTICATED_BIND": "1"}
    )
    assert rc == 0
    assert served == [("0.0.0.0", 8080)]
    assert _failed(lines) == []  # the event itself is asserted through caplog in the next test


def test_unit_main_opt_in_event_is_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """AC-3.3: the event is logged at WARNING level."""
    art = build_synthetic_model_dir(tmp_path / "m")
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: None)
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256)
    monkeypatch.setenv("INGUARD_ALLOW_UNAUTHENTICATED_BIND", "1")
    caplog.set_level("INFO", logger="inguard.sidecar")
    assert sidecar_main.main(["--model-dir", str(art.model_dir), "--host", "0.0.0.0"]) == 0
    hits = [r for r in caplog.records if "unauthenticated_bind_allowed" in r.getMessage()]
    assert len(hits) == 1
    assert hits[0].levelname == "WARNING"
    assert json.loads(hits[0].getMessage()) == {"event": "unauthenticated_bind_allowed"}


def test_unit_main_no_event_when_opt_in_waived_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The event marks a waived guard only: loopback, or a token, logs none."""
    art = build_synthetic_model_dir(tmp_path / "m")
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: None)
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256)
    monkeypatch.setenv("INGUARD_ALLOW_UNAUTHENTICATED_BIND", "1")
    caplog.set_level("INFO", logger="inguard.sidecar")
    assert sidecar_main.main(["--model-dir", str(art.model_dir), "--host", "127.0.0.1"]) == 0
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", _TOKEN32)
    assert sidecar_main.main(["--model-dir", str(art.model_dir), "--host", "0.0.0.0"]) == 0
    assert not [r for r in caplog.records if "unauthenticated_bind_allowed" in r.getMessage()]


def test_e2e_main_loopback_without_token_and_non_loopback_with_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-E2E-01: both start and `_serve` receives the resolved port."""
    rc, _, served = _run_main(tmp_path, monkeypatch, capsys, ["--host", "127.0.0.1", "--port", "9091"])
    assert (rc, served) == (0, [("127.0.0.1", 9091)])
    rc, _, served = _run_main(
        tmp_path / "b",
        monkeypatch,
        capsys,
        ["--host", "0.0.0.0"],
        {"INGUARD_AUTH_TOKEN": _TOKEN32, "INGUARD_PORT": "9090"},
    )
    assert (rc, served) == (0, [("0.0.0.0", 9090)])


@pytest.mark.parametrize("host", ["::1", "localhost", "127.5.5.5"])
def test_unit_main_loopback_hosts_need_no_token(
    host: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, _, served = _run_main(tmp_path, monkeypatch, capsys, ["--host", host])
    assert (rc, served) == (0, [(host, 8080)])


@pytest.mark.parametrize(
    ("argv", "env", "code", "port"),
    [
        (["--port", "9091"], {"INGUARD_PORT": "70000"}, "invalid_configuration", None),
        ([], {"INGUARD_PORT": "9090"}, None, 9090),
        (["--port", "9091"], {"INGUARD_PORT": "9090"}, None, 9091),
        (["--port", "0"], {}, "invalid_configuration", None),
        (["--port", "08080"], {}, "invalid_configuration", None),
        (["--port", "-1"], {}, "invalid_configuration", None),
        (["--port", "65536"], {}, "invalid_configuration", None),
        (["--port", "65535"], {}, None, 65535),
        (["--port", "1"], {}, None, 1),
        (["--port", " 80"], {}, "invalid_configuration", None),
        (["--port", "1\u0660"], {}, "invalid_configuration", None),
        (["--port", "8080\n"], {}, "invalid_configuration", None),
        ([], {"INGUARD_PORT": "8080\n"}, "invalid_configuration", None),
        ([], {"INGUARD_PORT": "\u0661\u0662"}, "invalid_configuration", None),
        ([], {"INGUARD_PORT": "0"}, "invalid_configuration", None),
        ([], {"INGUARD_PORT": ""}, "invalid_configuration", None),
        ([], {}, None, 8080),
    ],
)
def test_unit_main_port_rules(
    argv: list[str],
    env: dict[str, str],
    code: str | None,
    port: int | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """TC-UNIT-03 (AC-3.6): each present port value is validated; precedence flag, env, default."""
    rc, lines, served = _run_main(tmp_path, monkeypatch, capsys, argv, env)
    if code is None:
        assert (rc, served) == (0, [("127.0.0.1", port)])
        assert _failed(lines) == []
    else:
        assert rc == 1
        assert _failed(lines) == [code]
        assert served == []


def test_unit_main_guard_reports_before_model_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-UNIT-04 (rule C-9 trace): step 4 reports before step 5 (a bad tokenizer digest)."""
    rc, lines, served = _run_main(
        tmp_path, monkeypatch, capsys, ["--host", "0.0.0.0"], tokenizer_sha="zz"
    )
    assert rc == 1
    assert _failed(lines) == ["auth_token_required"]
    assert served == []


def test_unit_resolve_port_validates_overridden_env() -> None:
    """AC-3.6: an `INGUARD_PORT` that `--port` overrides is still validated."""
    with pytest.raises(ValueError):
        sidecar_main.resolve_port("9091", {"INGUARD_PORT": "70000"})


@pytest.mark.parametrize("raw", ["0", "false", "yes", "true", "2", "01", " 1", "1 "])
def test_unit_parse_opt_in_accepts_only_one(raw: str) -> None:
    with pytest.raises(ValueError):
        sidecar_main.parse_opt_in(raw)


def test_unit_create_app_enforces_token_minimum_and_no_host_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-UNIT-02 (AC-3.2, AC-3.5): `create_app` raises on 31 characters and has no host check."""
    from inguard.sidecar import SidecarConfig, create_app

    art = build_synthetic_model_dir(tmp_path / "m")
    cfg = SidecarConfig(
        model_dir=art.model_dir,
        model_file=art.model_rel_path,
        expected_model_sha256=art.model_sha256,
        expected_tokenizer_sha256=art.tokenizer_sha256,
    )
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", "t" * 31)
    with pytest.raises(ValueError):
        create_app(cfg)
    monkeypatch.setenv("INGUARD_AUTH_TOKEN", _TOKEN32)
    create_app(cfg)
    monkeypatch.delenv("INGUARD_AUTH_TOKEN")
    create_app(cfg)  # no token: open, whatever host the embedder binds
