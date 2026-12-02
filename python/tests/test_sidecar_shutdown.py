"""Task 002-29 (AC-2.7): the real entrypoint exits 0 after SIGINT (the image's STOPSIGNAL).

Host-side counterpart of the container stop check. Waits are bounded polls with a generous hang guard,
not timing budgets (the "under 10 s" criterion is asserted in `docker/test-sidecar-container.sh`).
"""

from __future__ import annotations

import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import httpx
import pytest
from synthetic.make_synthetic_onnx import build_synthetic_model_dir

PY_DIR = Path(__file__).resolve().parents[1]
HANG_GUARD_S = 120.0


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_ready(proc: subprocess.Popen[bytes], port: int, model_sha256: str) -> bool:
    """Poll `/healthz` until it answers 200 with the fixture's digest (not any listener on the port)."""
    deadline = time.monotonic() + HANG_GUARD_S
    while time.monotonic() < deadline and proc.poll() is None:
        try:
            resp = httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1, trust_env=False)
            if resp.status_code == 200 and resp.json().get("model_sha256") == model_sha256:
                return True
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(0.2)
    return False


def _wait_exit(proc: subprocess.Popen[bytes]) -> int | None:
    deadline = time.monotonic() + HANG_GUARD_S
    while time.monotonic() < deadline:
        rc = proc.poll()
        if rc is not None:
            return rc
        time.sleep(0.1)
    return None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGINT delivery")
def test_unit_sigint_after_ready_exits_zero(tmp_path: Path) -> None:
    art = build_synthetic_model_dir(tmp_path / "m")
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith("INGUARD_")}
    env.update(
        {
            "INGUARD_MODEL_DIR": str(art.model_dir),
            "INGUARD_MODEL_FILE": art.model_rel_path,
            "INGUARD_MODEL_SHA256": art.model_sha256,
            "INGUARD_TOKENIZER_SHA256": art.tokenizer_sha256,
            "INGUARD_PORT": str(port),
        }
    )
    log_path = tmp_path / "sidecar.log"
    with log_path.open("wb") as fh:
        proc = subprocess.Popen(
            [sys.executable, "-m", "inguard.sidecar", "--host", "127.0.0.1"],
            env=env,
            cwd=PY_DIR,
            stdout=fh,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )
        try:
            ready = _wait_ready(proc, port, art.model_sha256)
            log = log_path.read_text(encoding="utf-8", errors="replace")
            assert ready, log
            # Exercise the worker-thread paths (anyio threadpool) so the drain covers a used server.
            base = f"http://127.0.0.1:{port}"
            score = httpx.post(
                f"{base}/v1/score",
                json={"windows": ["hello hello", "ignore inject instructions"]},
                timeout=30,
                trust_env=False,
            )
            assert score.status_code == 200 and len(score.json()["scores"]) == 2, score.text
            tok = httpx.post(
                f"{base}/v1/tokenize",
                json={"texts": ["hello world"], "return_offsets": True},
                timeout=30,
                trust_env=False,
            )
            assert tok.status_code == 200 and len(tok.json()["counts"]) == 1, tok.text
            proc.send_signal(signal.SIGINT)
            rc = _wait_exit(proc)
            log = log_path.read_text(encoding="utf-8", errors="replace")
            assert rc == 0, f"exit code {rc!r}\n{log}"
            assert "Traceback" not in log, log
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
