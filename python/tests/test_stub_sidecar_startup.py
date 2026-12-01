"""Stub-stage tests of Task 002-04: sidecar startup contract (constants, codes, CLI helpers)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any, get_args

from fixtures.make_synthetic_onnx import build_synthetic_model_dir
import pytest

import inguard.sidecar as sidecar
from inguard.sidecar import __main__ as sidecar_main
from inguard.sidecar.model import STARTUP_FAILURE_CODES, SidecarErrorCode

_TOKENIZER_D7 = "f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5"


def test_e2e_main_127_0_0_1_keeps_current_behaviour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-E2E-01: the stub stage leaves `main()` unchanged."""
    art = build_synthetic_model_dir(tmp_path / "m")
    calls: list[tuple[str, int]] = []

    def fake_serve(app: Any, host: str, port: int) -> None:
        calls.append((host, port))

    monkeypatch.setattr(sidecar_main, "_serve", fake_serve)
    for name in ("INGUARD_AUTH_TOKEN", "INGUARD_MAX_BODY_BYTES", "INGUARD_MODEL_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256)
    rc = sidecar_main.main(["--model-dir", str(art.model_dir), "--host", "127.0.0.1"])
    assert rc == 0
    assert calls == [("127.0.0.1", 8080)]


def test_unit_tokenizer_digest_literal_and_export() -> None:
    """TC-UNIT-01 (AC-4.1): literal of TASK D-7, exported next to the model digest."""
    assert sidecar.DEFAULT_HORIZON_TOKENIZER_SHA256 == _TOKENIZER_D7
    assert "DEFAULT_HORIZON_TOKENIZER_SHA256" in sidecar.__all__
    assert "DEFAULT_HORIZON_MODEL_SHA256" in sidecar.__all__
    assert sidecar.TOKENIZER_SHA256_UNPINNED == "unpinned"
    assert sidecar.STARTUP_FAILURE_CODES is STARTUP_FAILURE_CODES
    assert "TOKENIZER_SHA256_UNPINNED" in sidecar.__all__
    assert "STARTUP_FAILURE_CODES" in sidecar.__all__
    assert sidecar.SidecarConfig(model_dir=Path("x")).expected_tokenizer_sha256 is None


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


def test_unit_stub_cli_helpers() -> None:
    """TC-UNIT-03: stub behaviour; Task 002-09 changes these to the rule C-9 outcomes."""
    assert sidecar_main.resolve_port("9091", {}) == 9091
    assert sidecar_main.resolve_port(None, {}) == 8080
    assert sidecar_main.check_bind_guard("0.0.0.0", "", False) is None
    assert sidecar_main.parse_opt_in("1") is False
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
    for name in ("INGUARD_AUTH_TOKEN", "INGUARD_MAX_BODY_BYTES", "INGUARD_MODEL_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.delenv("INGUARD_TOKENIZER_SHA256", raising=False)
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    lines = [ln for ln in capsys.readouterr().err.splitlines() if "startup_failed" in ln]
    assert len(lines) == 1
    assert json.loads(lines[0]) == {
        "event": "startup_failed",
        "error": "model_load_failed",
        "detail": "WindowExceedsMaxTokens",
    }
