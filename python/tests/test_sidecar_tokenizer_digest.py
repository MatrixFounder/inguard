"""Task 002-10: fail-closed tokenizer digest (R-04, AC-4.2..4.7, rule C-9 step 5)."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Any

from _sidecar_ready import healthz_ok, log_has_listen_line
from synthetic.make_synthetic_onnx import SyntheticModelArtifacts, build_synthetic_model_dir
import pytest
from starlette.testclient import TestClient

from inguard.sidecar import (
    DEFAULT_HORIZON_TOKENIZER_SHA256,
    TOKENIZER_SHA256_UNPINNED,
    SidecarConfig,
    SidecarError,
    create_app,
    verify_model_artifacts,
)
from inguard.sidecar import __main__ as sidecar_main
from inguard.sidecar.model import config_from_env

REPO = Path(__file__).resolve().parents[2]
PY_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture()
def art(tmp_path: Path) -> SyntheticModelArtifacts:
    return build_synthetic_model_dir(tmp_path)


def _cfg(art: SyntheticModelArtifacts, **kw: Any) -> SidecarConfig:
    base: dict[str, Any] = {
        "model_dir": art.model_dir,
        "model_file": art.model_rel_path,
        "expected_model_sha256": art.model_sha256,
        "expected_tokenizer_sha256": art.tokenizer_sha256,
    }
    base.update(kw)
    return SidecarConfig(**base)


def _events(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [
        json.loads(r.getMessage()) for r in caplog.records if r.name.startswith("inguard.sidecar")
    ]


def _clean_env(mp: pytest.MonkeyPatch) -> None:
    for k in list(os.environ):
        if k.startswith("INGUARD_"):
            mp.delenv(k)


# --- TC-UNIT-01 (AC-4.2)


def test_unit_default_is_horizon_digest(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clean_env(monkeypatch)
    assert SidecarConfig(model_dir=art.model_dir).expected_tokenizer_sha256 == (
        DEFAULT_HORIZON_TOKENIZER_SHA256
    )
    monkeypatch.setenv("INGUARD_MODEL_DIR", str(art.model_dir))
    assert config_from_env().expected_tokenizer_sha256 == DEFAULT_HORIZON_TOKENIZER_SHA256
    cfg = SidecarConfig(
        model_dir=art.model_dir,
        model_file=art.model_rel_path,
        expected_model_sha256=art.model_sha256,
    )
    with pytest.raises(SidecarError) as exc:
        with TestClient(create_app(cfg)):
            pass
    assert exc.value.code == "tokenizer_sha256_mismatch"


# --- TC-UNIT-02 (AC-4.4)


@pytest.mark.parametrize("value", ["unpinned", "UNPINNED", " unpinned "])
def test_unit_unpinned_opt_out_starts_with_one_pin_disabled_event(
    art: SyntheticModelArtifacts, caplog: pytest.LogCaptureFixture, value: str
) -> None:
    assert TOKENIZER_SHA256_UNPINNED == "unpinned"
    with caplog.at_level(logging.DEBUG):
        with TestClient(create_app(_cfg(art, expected_tokenizer_sha256=value))) as c:
            assert c.get("/healthz").status_code == 200
    names = [e["event"] for e in _events(caplog)]
    assert names.count("tokenizer_pin_disabled") == 1
    assert "tokenizer_unpinned" not in names
    rec = [r for r in caplog.records if "tokenizer_pin_disabled" in r.getMessage()][0]
    assert rec.levelno == logging.WARNING


def test_unit_pinned_start_logs_no_pin_disabled_event(
    art: SyntheticModelArtifacts, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        with TestClient(create_app(_cfg(art))):
            pass
    assert "tokenizer_pin_disabled" not in [e["event"] for e in _events(caplog)]


def test_unit_pin_disabled_event_fires_with_preloaded_model(
    art: SyntheticModelArtifacts, caplog: pytest.LogCaptureFixture
) -> None:
    """CLI path hands a loaded model to `create_app`; the event must still fire."""
    from inguard.sidecar.model import load_model

    cfg = _cfg(art, expected_tokenizer_sha256="unpinned")
    model = load_model(cfg)
    with caplog.at_level(logging.DEBUG):
        with TestClient(create_app(cfg, model)):
            pass
    assert [e["event"] for e in _events(caplog)].count("tokenizer_pin_disabled") == 1


def test_unit_env_unpinned_through_main_starts(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    served: list[object] = []
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: served.append(a))
    _clean_env(monkeypatch)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", "UNPINNED")
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 0
    assert len(served) == 1


# --- TC-UNIT-03 (AC-4.5)


@pytest.mark.parametrize("value", ["", "zz", "a" * 63, "g" * 64, "unpinned!"])
def test_unit_invalid_tokenizer_digest_values(art: SyntheticModelArtifacts, value: str) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art, expected_tokenizer_sha256=value))
    assert exc.value.code == "tokenizer_sha256_invalid"


def test_unit_none_tokenizer_digest_is_invalid(art: SyntheticModelArtifacts) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art, expected_tokenizer_sha256=None))
    assert exc.value.code == "tokenizer_sha256_invalid"
    with pytest.raises(SidecarError) as exc2:
        with TestClient(create_app(_cfg(art, expected_tokenizer_sha256=None))):
            pass
    assert exc2.value.code == "tokenizer_sha256_invalid"


def test_unit_uppercase_hex_starts(art: SyntheticModelArtifacts) -> None:
    cfg = _cfg(art, expected_tokenizer_sha256=art.tokenizer_sha256.upper())
    assert verify_model_artifacts(cfg) == (art.model_sha256, art.tokenizer_sha256)


def test_unit_tokenizer_mismatch_code(art: SyntheticModelArtifacts) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art, expected_tokenizer_sha256="0" * 64))
    assert exc.value.code == "tokenizer_sha256_mismatch"


def test_unit_blank_env_value_through_main_is_invalid_not_opt_out(
    art: SyntheticModelArtifacts,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: pytest.fail("must not bind"))
    _clean_env(monkeypatch)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", "")
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    err = capsys.readouterr().err
    lines = [ln for ln in err.splitlines() if "startup_failed" in ln]
    assert len(lines) == 1 and "Traceback" not in err
    assert json.loads(lines[0]) == {"event": "startup_failed", "error": "tokenizer_sha256_invalid"}


# --- TC-UNIT-04 (AC-4.6)


def test_unit_custom_model_digest_does_not_unpin_tokenizer(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clean_env(monkeypatch)
    monkeypatch.setenv("INGUARD_MODEL_DIR", str(art.model_dir))
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    cfg = config_from_env()
    assert cfg.expected_tokenizer_sha256 == DEFAULT_HORIZON_TOKENIZER_SHA256
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(cfg)
    assert exc.value.code == "tokenizer_sha256_mismatch"


# --- TC-UNIT-05 (rule C-9 step 5): the model code reports when both are invalid


def test_unit_both_digests_malformed_reports_model_code(art: SyntheticModelArtifacts) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(
            _cfg(art, expected_model_sha256="zz", expected_tokenizer_sha256="zz")
        )
    assert exc.value.code == "model_sha256_mismatch"


def test_unit_digest_validation_precedes_file_reads(art: SyntheticModelArtifacts) -> None:
    """A malformed tokenizer digest wins over a missing model file (validate, then read)."""
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(
            _cfg(art, model_file="onnx/missing.onnx", expected_tokenizer_sha256="zz")
        )
    assert exc.value.code == "tokenizer_sha256_invalid"


def test_unit_model_mismatch_precedes_tokenizer_mismatch(art: SyntheticModelArtifacts) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(
            _cfg(art, expected_model_sha256="0" * 64, expected_tokenizer_sha256="1" * 64)
        )
    assert exc.value.code == "model_sha256_mismatch"


# --- TC-E2E-01 (AC-4.3)


def _stop(proc: subprocess.Popen[bytes]) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _cli_env(art: SyntheticModelArtifacts, tokenizer_digest: str, port: int) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("INGUARD_")}
    env.update(
        {
            "INGUARD_MODEL_SHA256": art.model_sha256,
            "INGUARD_MODEL_FILE": art.model_rel_path,
            "INGUARD_TOKENIZER_SHA256": tokenizer_digest,
            "INGUARD_PORT": str(port),
        }
    )
    return env


def _watch(
    proc: subprocess.Popen[bytes],
    log_path: Path,
    port: int,
    stop_on_failure: bool,
    model_sha256: str,
) -> tuple[str, bool]:
    """Poll until the child is ready, exits, or (optionally) prints `startup_failed`.

    Ready is the shared rule of `_sidecar_ready` (200, exact `model_sha256`, bounded attempt, and
    the child's own `Uvicorn running on` line), so a foreign server on the port never counts.
    """
    deadline = time.monotonic() + 60
    ready = False
    while time.monotonic() < deadline and proc.poll() is None:
        text = log_path.read_text(encoding="utf-8", errors="replace")
        if stop_on_failure and '"startup_failed"' in text:
            break
        ready = (
            log_has_listen_line(log_path, port)
            and healthz_ok(f"http://127.0.0.1:{port}", model_sha256)
            and proc.poll() is None
        )
        if ready:
            break
        time.sleep(0.2)
    return log_path.read_text(encoding="utf-8", errors="replace"), ready


def test_unit_watch_requires_digest_and_own_log_line(
    art: SyntheticModelArtifacts, tmp_path: Path
) -> None:
    """`_watch` never reports ready for a foreign server on the port (wrong body, or no log line)."""
    import http.server
    import threading

    def serve(payload: bytes) -> tuple[http.server.HTTPServer, int]:
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a: object) -> None:
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, int(srv.server_address[1])

    right = json.dumps({"status": "ok", "model_sha256": art.model_sha256}).encode()
    for name, payload, log_has_line in (
        ("foreign 200 {}", b"{}", True),
        ("twin with the right digest, log lacks the line", right, False),
        ("right digest and own log line", right, True),
    ):
        srv, port = serve(payload)
        log = tmp_path / f"{name.split()[0]}-{port}.log"
        log.write_text(f"INFO: Uvicorn running on http://127.0.0.1:{port}\n" if log_has_line else "")
        # a stand-in child that stays alive long enough for a few polls, then exits
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
        try:
            _, ready = _watch(proc, log, port, False, art.model_sha256)
        finally:
            _stop(proc)
            srv.shutdown()
            srv.server_close()
        assert ready is (name == "right digest and own log line"), name


def test_e2e_changed_tokenizer_byte_fails_before_bind(tmp_path: Path) -> None:
    art = build_synthetic_model_dir(tmp_path / "m")
    original = art.tokenizer_sha256
    art.tokenizer_path.write_bytes(art.tokenizer_path.read_bytes() + b" ")  # JSON stays valid
    port = _free_port()
    log_path = tmp_path / "mismatch.log"
    with log_path.open("wb") as fh:
        proc = subprocess.Popen(
            [sys.executable, "-m", "inguard.sidecar", "--model-dir", str(art.model_dir)],
            env=_cli_env(art, original, port),
            cwd=PY_DIR,
            stdout=fh,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )
        try:
            text, ready = _watch(
                proc, log_path, port, stop_on_failure=True, model_sha256=art.model_sha256
            )
            if proc.poll() is None:
                time.sleep(0.5)  # let the failing child finish exiting
                text = log_path.read_text(encoding="utf-8", errors="replace")
        finally:
            _stop(proc)
    assert not ready, text
    lines = [ln for ln in text.splitlines() if '"startup_failed"' in ln]
    assert len(lines) == 1 and "Traceback" not in text, text
    assert json.loads(lines[0]) == {"event": "startup_failed", "error": "tokenizer_sha256_mismatch"}
    assert "Uvicorn running" not in text


# --- TC-UNIT-06 (AC-4.7)

_HEX64_RE = re.compile(r"[0-9a-f]{64}")


def test_unit_container_script_and_ci_pin_fixture_tokenizer_digest() -> None:
    script = (REPO / "docker/test-sidecar-container.sh").read_text(encoding="utf-8")
    ci = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    # Container script: `-e "INGUARD_TOKENIZER_SHA256=$TOKENIZER_SHA"`, read from the fixture JSON.
    values = re.findall(r"INGUARD_TOKENIZER_SHA256=(\S+?)\"?\s", script)
    assert values == ["$TOKENIZER_SHA"]
    assert re.search(r'"tokenizer_sha256":\s*art\.tokenizer_sha256', script)
    # CI gate 5: the written value is the fixture artifact's digest.
    ci_values = re.findall(r"INGUARD_TOKENIZER_SHA256=(\{[^}]*\}|\S+?)(?:\\n|\s|\")", ci)
    assert ci_values == ["{art.tokenizer_sha256}"]
    assert "unpinned" not in {v.lower() for v in values + ci_values}
    for v in values + ci_values:
        assert v.startswith(("$", "{")) or _HEX64_RE.fullmatch(v), v


# --- review fixes: opt-out never relaxes the model pin; real-CLI event count; no event on invalid


def test_unit_unpinned_does_not_relax_model_pin(art: SyntheticModelArtifacts) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(
            _cfg(art, expected_model_sha256="0" * 64, expected_tokenizer_sha256="unpinned")
        )
    assert exc.value.code == "model_sha256_mismatch"


def test_unit_unpinned_with_wrong_model_digest_through_main(
    art: SyntheticModelArtifacts,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: pytest.fail("must not bind"))
    _clean_env(monkeypatch)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", "0" * 64)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", "unpinned")
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    err = capsys.readouterr().err
    lines = [ln for ln in err.splitlines() if "startup_failed" in ln]
    assert len(lines) == 1 and "Traceback" not in err
    assert json.loads(lines[0]) == {"event": "startup_failed", "error": "model_sha256_mismatch"}


@pytest.mark.parametrize("value", [None, "", "zz", "a" * 63])
def test_unit_invalid_values_log_no_pin_disabled_event(
    art: SyntheticModelArtifacts, caplog: pytest.LogCaptureFixture, value: str | None
) -> None:
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(SidecarError):
            with TestClient(create_app(_cfg(art, expected_tokenizer_sha256=value))):
                pass
    assert "tokenizer_pin_disabled" not in " ".join(r.getMessage() for r in caplog.records)


def test_e2e_real_cli_unpinned_logs_exactly_one_pin_disabled_event(
    art: SyntheticModelArtifacts, tmp_path: Path
) -> None:
    text = ""
    for attempt in range(5):  # retry on a lost port race (child exits before it is ready)
        port = _free_port()
        log_path = tmp_path / f"unpinned-{attempt}.log"
        with log_path.open("wb") as fh:
            proc = subprocess.Popen(
                [sys.executable, "-m", "inguard.sidecar", "--model-dir", str(art.model_dir)],
                env=_cli_env(art, "unpinned", port),
                cwd=PY_DIR,
                stdout=fh,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
            try:
                text, ready = _watch(
                    proc, log_path, port, stop_on_failure=False, model_sha256=art.model_sha256
                )
            finally:
                _stop(proc)
        if ready:
            break
        assert "Address already in use" in text or "address already in use" in text, text
    else:
        pytest.fail(f"sidecar never became ready:\n{text}")
    text = log_path.read_text(encoding="utf-8", errors="replace")
    assert text.count("tokenizer_pin_disabled") == 1, text
    assert "tokenizer_unpinned" not in text
