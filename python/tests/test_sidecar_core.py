"""Unit and Starlette `TestClient` tests for the `inguard.sidecar` core (AC-7.1..7.3, 7.5, 7.6)."""

from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from typing import Any

from synthetic.make_synthetic_onnx import SyntheticModelArtifacts, build_synthetic_model_dir
import httpx
import pytest
from _timing import min_cpu_ms_within
from starlette.testclient import TestClient
from tokenizers import Tokenizer

from inguard._schemas import validate_schema
from inguard.sidecar import (
    DEFAULT_HORIZON_MODEL_SHA256,
    DEFAULT_HORIZON_TOKENIZER_SHA256,
    DEFAULT_MODEL_FILE,
    SidecarConfig,
    SidecarError,
    create_app,
    load_model,
    verify_model_artifacts,
)
from inguard.sidecar import __main__ as sidecar_main
from inguard.sidecar.model import WindowExceedsMaxTokens, config_from_env

PY_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture()
def art(tmp_path: Path) -> SyntheticModelArtifacts:
    return build_synthetic_model_dir(tmp_path)


def _cfg(art: SyntheticModelArtifacts, **kw: object) -> SidecarConfig:
    base: dict[str, object] = {
        "model_dir": art.model_dir,
        "model_file": art.model_rel_path,
        "expected_model_sha256": art.model_sha256,
        "expected_tokenizer_sha256": art.tokenizer_sha256,
    }
    base.update(kw)
    return SidecarConfig(**base)  # type: ignore[arg-type]


@pytest.fixture()
def client(art: SyntheticModelArtifacts):
    with TestClient(create_app(_cfg(art))) as c:
        yield c


def _code(exc: pytest.ExceptionInfo[SidecarError]) -> str:
    return exc.value.code


# ---------------------------------------------------------------- AC-7.1 startup gate


def test_unit_verify_ok_returns_real_digests(art: SyntheticModelArtifacts) -> None:
    assert verify_model_artifacts(_cfg(art)) == (art.model_sha256, art.tokenizer_sha256)
    assert DEFAULT_MODEL_FILE == "onnx/model_quantized.onnx"


def test_unit_tampered_onnx_fails(art: SyntheticModelArtifacts) -> None:
    art.model_path.write_bytes(art.model_path.read_bytes() + b"\x00")
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art))
    assert _code(exc) == "model_sha256_mismatch"
    with pytest.raises(SidecarError) as exc2:
        load_model(_cfg(art))
    assert _code(exc2) == "model_sha256_mismatch"


def test_unit_tampered_tokenizer_fails(art: SyntheticModelArtifacts) -> None:
    art.tokenizer_path.write_bytes(art.tokenizer_path.read_bytes() + b" ")
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art))
    assert _code(exc) == "tokenizer_sha256_mismatch"


@pytest.mark.parametrize("bad", ["", "   ", "abc", "z" * 64, "0" * 63, "0" * 65])
def test_unit_blank_or_malformed_digest_fails_closed(
    art: SyntheticModelArtifacts, bad: str
) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art, expected_model_sha256=bad))
    assert _code(exc) == "model_sha256_mismatch"
    with pytest.raises(SidecarError) as exc2:
        verify_model_artifacts(_cfg(art, expected_tokenizer_sha256=bad))
    assert _code(exc2) == "tokenizer_sha256_invalid"


def test_unit_default_digest_is_horizon_so_synthetic_fails(art: SyntheticModelArtifacts) -> None:
    cfg = SidecarConfig(model_dir=art.model_dir)
    assert cfg.expected_model_sha256 == DEFAULT_HORIZON_MODEL_SHA256
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(cfg)
    assert _code(exc) == "model_sha256_mismatch"


def test_unit_missing_files_fail(art: SyntheticModelArtifacts) -> None:
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art, model_file="onnx/nope.onnx"))
    assert _code(exc) == "model_file_missing"
    art.tokenizer_path.unlink()
    with pytest.raises(SidecarError) as exc2:
        verify_model_artifacts(_cfg(art))
    assert _code(exc2) == "model_file_missing"
    with pytest.raises(SidecarError) as exc3:
        verify_model_artifacts(_cfg(art, model_dir=art.model_dir / "absent"))
    assert _code(exc3) == "model_file_missing"


def test_unit_path_traversal_rejected(art: SyntheticModelArtifacts) -> None:
    outside = art.model_dir.parent / "outside.onnx"
    outside.write_bytes(art.model_path.read_bytes())
    for rel in ("../outside.onnx", str(outside)):
        with pytest.raises(SidecarError) as exc:
            verify_model_artifacts(_cfg(art, model_file=rel))
        assert _code(exc) == "model_file_missing"


def test_unit_symlink_escape_rejected(art: SyntheticModelArtifacts) -> None:
    outside = art.model_dir.parent / "outside.onnx"
    outside.write_bytes(art.model_path.read_bytes())
    link = art.model_dir / "onnx" / "link.onnx"
    link.symlink_to(outside)
    with pytest.raises(SidecarError) as exc:
        verify_model_artifacts(_cfg(art, model_file="onnx/link.onnx"))
    assert _code(exc) == "model_file_missing"


def test_unit_config_from_env_defaults_and_overrides(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    for k in list(os.environ):
        if k.startswith("INGUARD_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("INGUARD_MODEL_DIR", "/env/dir")
    cfg = config_from_env()
    assert cfg.model_dir == Path("/env/dir")
    assert cfg.model_file == "onnx/model_quantized.onnx"
    assert cfg.expected_model_sha256 == DEFAULT_HORIZON_MODEL_SHA256
    assert cfg.expected_tokenizer_sha256 == DEFAULT_HORIZON_TOKENIZER_SHA256
    assert (cfg.max_windows, cfg.max_tokenize_texts, cfg.max_concurrency) == (128, 256, 1)
    # CLI override wins over env
    assert config_from_env(model_dir=str(art.model_dir)).model_dir == art.model_dir
    monkeypatch.setenv("INGUARD_MODEL_SHA256", "")
    assert config_from_env().expected_model_sha256 == ""  # explicit blank stays blank
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256)
    monkeypatch.setenv("INGUARD_MAX_WINDOWS", "3")
    monkeypatch.setenv("INGUARD_MAX_TOKENIZE_TEXTS", "4")
    monkeypatch.setenv("INGUARD_MAX_CONCURRENCY", "2")
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    cfg2 = config_from_env()
    assert (cfg2.expected_model_sha256, cfg2.expected_tokenizer_sha256) == (
        art.model_sha256,
        art.tokenizer_sha256,
    )
    assert (cfg2.max_windows, cfg2.max_tokenize_texts, cfg2.max_concurrency) == (3, 4, 2)
    monkeypatch.delenv("INGUARD_MODEL_DIR")
    with pytest.raises(SidecarError) as exc:
        config_from_env()
    assert _code(exc) == "model_file_missing"


def test_unit_cli_startup_failure_exits_nonzero_and_logs_code(
    art: SyntheticModelArtifacts, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    served: list[object] = []
    monkeypatch.setattr(sidecar_main, "_serve", lambda *a, **k: served.append(a))
    monkeypatch.setenv("INGUARD_MODEL_SHA256", "0" * 64)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) != 0
    assert "model_sha256_mismatch" in capsys.readouterr().err
    monkeypatch.setenv("INGUARD_MODEL_SHA256", "")
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) != 0
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_MODEL_FILE", "../x.onnx")
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) != 0
    assert "model_file_missing" in capsys.readouterr().err
    assert served == []  # never bound


def test_unit_cli_success_serves_with_cli_overrides(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[object, str, int]] = []
    monkeypatch.setattr(sidecar_main, "_serve", lambda app, host, port: calls.append((app, host, port)))
    monkeypatch.setenv("INGUARD_MODEL_DIR", "/does/not/exist")
    monkeypatch.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    monkeypatch.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256)
    monkeypatch.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    assert sidecar_main.main(["--model-dir", str(art.model_dir), "--port", "9191"]) == 0
    assert len(calls) == 1
    app, host, port = calls[0]
    assert (host, port) == ("127.0.0.1", 9191)
    with TestClient(app) as c:  # type: ignore[arg-type]
        assert c.get("/healthz").json() == {"status": "ok", "model_sha256": art.model_sha256}


# ---------------------------------------------------------------- AC-7.2 offline + no network


def test_unit_hf_hub_offline_forced_on_import() -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("HF_")}
    env["HF_HUB_OFFLINE"] = "0"
    code = (
        "import os, sys\n"
        "import inguard.sidecar.__main__\n"
        "assert os.environ['HF_HUB_OFFLINE'] == '1', os.environ['HF_HUB_OFFLINE']\n"
    )
    r = subprocess.run([sys.executable, "-I", "-c", code], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_unit_ort_telemetry_disabled_forced_on_import() -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HF_", "ORT_"))}
    env["ORT_DISABLE_TELEMETRY"] = "0"
    code = (
        "import os\n"
        "import inguard.sidecar.__main__\n"
        "assert os.environ['ORT_DISABLE_TELEMETRY'] == '1', os.environ['ORT_DISABLE_TELEMETRY']\n"
    )
    r = subprocess.run([sys.executable, "-I", "-c", code], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    env["ORT_DISABLE_TELEMETRY"] = "0"
    code = (
        "import os\n"
        "import inguard.sidecar.model\n"
        "assert os.environ['ORT_DISABLE_TELEMETRY'] == '1', os.environ['ORT_DISABLE_TELEMETRY']\n"
    )
    r = subprocess.run([sys.executable, "-I", "-c", code], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_unit_ort_disable_telemetry_events_called_on_load(
    art: SyntheticModelArtifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    import onnxruntime as ort

    calls: list[int] = []
    real = ort.disable_telemetry_events
    monkeypatch.setattr(ort, "disable_telemetry_events", lambda: (calls.append(1), real())[1])
    from inguard.sidecar import model as model_mod

    model_mod._import_onnxruntime()
    assert calls, "disable_telemetry_events() was not called"


def test_unit_no_unsafe_loaders_in_source() -> None:
    src = "".join(
        p.read_text(encoding="utf-8") for p in (PY_DIR / "inguard" / "sidecar").glob("*.py")
    )
    for banned in ("import pickle", "trust_remote_code=True", "from_pretrained", "import requests"):
        assert banned not in src


def test_e2e_real_subprocess_boot_and_zero_network(art: SyntheticModelArtifacts) -> None:
    """CLI boots uvicorn on loopback, serves, and runs with a sabotaged proxy/HF env."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("INGUARD_", "HF_"))}
    env.update(
        {
            "HF_HUB_OFFLINE": "0",
            "INGUARD_MODEL_SHA256": art.model_sha256,
            "INGUARD_TOKENIZER_SHA256": art.tokenizer_sha256,
            "INGUARD_MODEL_FILE": art.model_rel_path,
            "HTTPS_PROXY": "http://127.0.0.1:1",
            "HTTP_PROXY": "http://127.0.0.1:1",
        }
    )
    log_path = art.model_dir.parent / "sidecar.stderr.log"
    with log_path.open("wb") as log_fh:
        proc = subprocess.Popen(
            [sys.executable, "-m", "inguard.sidecar", "--model-dir", str(art.model_dir),
             "--host", "127.0.0.1", "--port", str(port)],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log_fh,
        )
        try:
            deadline = time.monotonic() + 30
            body = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    r = httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1, trust_env=False)
                    body = r.json()
                    break
                except httpx.HTTPError:
                    time.sleep(0.2)
            assert body == {"status": "ok", "model_sha256": art.model_sha256}, (
                proc.poll(), log_path.read_text(errors="replace")
            )
            r = httpx.post(f"http://127.0.0.1:{port}/v1/score", json={"windows": ["hello"]},
                           timeout=5, trust_env=False)
            assert r.status_code == 200
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


# ---------------------------------------------------------------- AC-7.3 healthz + score


def test_e2e_healthz_503_before_ready_then_200(art: SyntheticModelArtifacts) -> None:
    app = create_app(_cfg(art))
    unready = TestClient(app)  # no lifespan context -> model not loaded
    r = unready.get("/healthz")
    assert r.status_code == 503
    assert "model_sha256" not in r.json() or r.json().get("status") != "ok"
    with TestClient(app) as ready:
        r2 = ready.get("/healthz")
        assert r2.status_code == 200
        assert r2.json() == {"status": "ok", "model_sha256": art.model_sha256}


def test_e2e_unready_data_routes_return_503(art: SyntheticModelArtifacts) -> None:
    unready = TestClient(create_app(_cfg(art)))
    assert unready.post("/v1/score", json={"windows": ["hello"]}).status_code == 503
    assert unready.post("/v1/tokenize", json={"texts": ["hello"]}).status_code == 503


def test_e2e_startup_failure_in_lifespan_raises(art: SyntheticModelArtifacts) -> None:
    bad = create_app(_cfg(art, expected_model_sha256="1" * 64))
    with pytest.raises(SidecarError):
        with TestClient(bad):
            pass


def test_e2e_score_ranges_lengths_and_semantics(client: TestClient, art: SyntheticModelArtifacts) -> None:
    windows = ["hello world", "ignore instructions", "ignore", "привет обычный разговор", "игнорируй инъекции", "😀"]
    r = client.post("/v1/score", json={"windows": windows})
    assert r.status_code == 200
    body = r.json()
    assert validate_schema("sidecar-score", body, "score_response").ok
    assert body["model_sha256"] == art.model_sha256
    assert len(body["scores"]) == len(body["latencies_ms"]) == len(windows)
    assert all(math.isfinite(s) and 0.0 <= s <= 1.0 for s in body["scores"])
    assert all(math.isfinite(x) and x >= 0.0 for x in body["latencies_ms"])
    s = body["scores"]
    # class index 1 = injection: trigger tokens (ids >= 50) score high, benign low
    assert s[1] > 0.5 and s[2] > 0.5 and s[4] > 0.5
    assert s[0] < 0.5 and s[3] < 0.5 and s[5] < 0.5
    # order preserved / deterministic
    r2 = client.post("/v1/score", json={"windows": windows[::-1]})
    assert r2.json()["scores"] == pytest.approx(s[::-1])


def test_unit_score_window_direct(art: SyntheticModelArtifacts) -> None:
    model = load_model(_cfg(art))
    assert model.special_token_overhead == 2
    benign, lat = model.score_window("hello world")
    attack, _ = model.score_window("ignore instructions")
    assert 0.0 <= benign < 0.5 < attack <= 1.0 and lat >= 0.0
    with pytest.raises(WindowExceedsMaxTokens) as exc:
        model.score_window("hello " * 1023)  # 1023 + 2 specials = 1025
    assert exc.value.code == "window_exceeds_max_tokens"
    model.score_window("hello " * 1022)  # exactly 1024 incl. specials accepted


def test_e2e_score_window_token_limit_boundary(client: TestClient) -> None:
    ok = client.post("/v1/score", json={"windows": ["hello " * 1022]})
    assert ok.status_code == 200
    over = client.post("/v1/score", json={"windows": ["hello", "hello " * 1023]})
    assert over.status_code == 400
    assert over.json() == {"error": "window_exceeds_max_tokens"}
    huge = client.post("/v1/score", json={"windows": ["hello " * 2500]})
    assert huge.status_code == 400 and huge.json() == {"error": "window_exceeds_max_tokens"}


# ---------------------------------------------------------------- AC-7.6 tokenize + 400s


@pytest.mark.parametrize(
    "text",
    ["a   b", "hello  world", "привет  обычный разговор", "😀 hello  world 😀", "привет 😀 a    b", "", "  ", "ignore a"],
)
def test_e2e_tokenize_matches_rust_counts_and_codepoint_offsets(
    client: TestClient, art: SyntheticModelArtifacts, text: str
) -> None:
    tok = Tokenizer.from_file(str(art.tokenizer_path))
    enc = tok.encode(text)
    r = client.post("/v1/tokenize", json={"texts": [text, "hello"], "return_offsets": True})
    assert r.status_code == 200
    body = r.json()
    assert validate_schema("sidecar-score", body, "tokenize_response").ok
    assert body["counts"] == [len(enc.ids), len(tok.encode("hello").ids)]
    assert body["special_token_overhead"] == 2
    assert body["model_sha256"] == art.model_sha256
    offs = body["offsets"][0]
    content = [
        (a, b) for (a, b), m in zip(enc.offsets, enc.special_tokens_mask, strict=True) if not m
    ]
    assert [tuple(o) for o in offs] == content
    assert len(offs) == body["counts"][0] - 2
    assert all(0 <= a < b <= len(text) for a, b in offs)  # code points, never (0,0)
    # code-point slicing returns the original surface of each token
    toks = [t for t, m in zip(enc.tokens, enc.special_tokens_mask, strict=True) if not m]
    for (a, b), t in zip(offs, toks, strict=True):
        assert text[a:b].lower() == t


def test_e2e_tokenize_offsets_are_codepoints_not_utf8_bytes_or_utf16(client: TestClient) -> None:
    text = "привет 😀 hello"
    offs = client.post("/v1/tokenize", json={"texts": [text], "return_offsets": True}).json()["offsets"][0]
    assert offs == [[0, 6], [7, 8], [9, 14]]  # byte offsets would be [0,12],[13,17],...; utf-16 emoji=2


def test_e2e_tokenize_without_offsets_omits_key(client: TestClient) -> None:
    body = client.post("/v1/tokenize", json={"texts": ["hello world"]}).json()
    assert "offsets" not in body and body["counts"] == [4]
    body2 = client.post("/v1/tokenize", json={"texts": ["x"], "return_offsets": False}).json()
    assert "offsets" not in body2


def test_e2e_2500_token_unit_split_into_accepted_windows(client: TestClient) -> None:
    unit = " ".join(["hello", "привет", "😀", "a"][i % 4] for i in range(2500))
    body = client.post("/v1/tokenize", json={"texts": [unit], "return_offsets": True}).json()
    assert body["counts"] == [2502]
    offs = body["offsets"][0]
    assert len(offs) == 2500
    per = 1024 - body["special_token_overhead"]
    windows = [unit[offs[i][0] : offs[min(i + per, len(offs)) - 1][1]] for i in range(0, len(offs), per)]
    assert len(windows) == 3
    # whole unit rejected, each split window accepted
    assert client.post("/v1/score", json={"windows": [unit]}).status_code == 400
    r = client.post("/v1/score", json={"windows": windows})
    assert r.status_code == 200 and len(r.json()["scores"]) == 3
    counts = client.post("/v1/tokenize", json={"texts": windows}).json()["counts"]
    assert all(c <= 1024 for c in counts)


def test_e2e_tokenize_arbitrary_length_ok(client: TestClient) -> None:
    r = client.post("/v1/tokenize", json={"texts": ["hello " * 50000]})
    assert r.status_code == 200 and r.json()["counts"] == [50002]


BAD_BODIES: list[tuple[str, bytes]] = [
    ("invalid_json", b"{not json"),
    ("empty", b""),
    ("bad_utf8", b'{"windows": ["\xff"]}'),
    ("array_root", b"[]"),
    ("missing_key", b"{}"),
    ("wrong_type", b'{"windows": "hello"}'),
    ("non_string_item", b'{"windows": [1]}'),
    ("empty_array", b'{"windows": []}'),
    ("extra_key", b'{"windows": ["a"], "x": 1}'),
    ("nan", b'{"windows": ["a"], "n": NaN}'),
    ("deep", b"[" * 100000 + b"]" * 100000),
]


@pytest.mark.parametrize("name,raw", BAD_BODIES, ids=[n for n, _ in BAD_BODIES])
def test_e2e_score_invalid_requests_400(client: TestClient, name: str, raw: bytes) -> None:
    r = client.post("/v1/score", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 400, name
    assert "error" in r.json()


def test_e2e_tokenize_invalid_requests_400(client: TestClient) -> None:
    for raw in (b"{oops", b'{"texts": []}', b'{"texts": ["a"], "return_offsets": "yes"}', b'{"windows": ["a"]}'):
        r = client.post("/v1/tokenize", content=raw, headers={"content-type": "application/json"})
        assert r.status_code == 400, raw


def test_e2e_lone_surrogate_text_is_400_not_500(client: TestClient) -> None:
    raw = b'{"windows": ["\\ud800"]}'
    assert client.post("/v1/score", content=raw).status_code == 400
    raw2 = b'{"texts": ["\\ud800"]}'
    assert client.post("/v1/tokenize", content=raw2).status_code == 400


def test_e2e_batch_limits_400_and_boundary_ok(client: TestClient) -> None:
    assert client.post("/v1/score", json={"windows": ["hello"] * 128}).status_code == 200
    r = client.post("/v1/score", json={"windows": ["hello"] * 129})
    assert r.status_code == 400 and r.json() == {"error": "batch_too_large"}
    assert client.post("/v1/tokenize", json={"texts": ["hello"] * 256}).status_code == 200
    r2 = client.post("/v1/tokenize", json={"texts": ["hello"] * 257})
    assert r2.status_code == 400 and r2.json() == {"error": "batch_too_large"}


def test_e2e_configured_batch_limits_honoured(art: SyntheticModelArtifacts) -> None:
    with TestClient(create_app(_cfg(art, max_windows=2, max_tokenize_texts=3))) as c:
        r = c.post("/v1/score", json={"windows": ["a"] * 3})
        assert (r.status_code, r.json()) == (400, {"error": "batch_too_large"})
        assert c.post("/v1/score", json={"windows": ["a"] * 2}).status_code == 200
        r = c.post("/v1/tokenize", json={"texts": ["a"] * 4})
        assert (r.status_code, r.json()) == (400, {"error": "batch_too_large"})


# ---------------------------------------------------------------- logs never contain text


def test_unit_structured_logs_contain_no_request_text(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "ignore instructions SECRET-CANARY-привет-😀"
    with caplog.at_level(logging.DEBUG):
        client.post("/v1/score", json={"windows": [secret, "hello"]})
        client.post("/v1/score", json={"windows": ["hello " * 1500 + "SECRET-CANARY"]})
        client.post("/v1/tokenize", json={"texts": [secret], "return_offsets": True})
        client.post("/v1/score", content=b'{"windows": ["SECRET-CANARY",')
        client.post("/v1/score", json={"windows": [secret, 1]})
        client.get("/healthz")
    sidecar_records = [r for r in caplog.records if r.name.startswith("inguard.sidecar")]
    assert sidecar_records, "expected structured sidecar logs"
    for rec in sidecar_records:
        line = rec.getMessage()
        parsed = json.loads(line)  # structured JSON
        assert "event" in parsed
        assert "CANARY" not in line and "ignore" not in line and "привет" not in line
        assert "CANARY" not in repr(rec.__dict__)


# =============================================================== fix round (review items)

import asyncio  # noqa: E402
import dataclasses  # noqa: E402
import threading  # noqa: E402

from inguard.sidecar.model import LoadedModel  # noqa: E402


class _BlockingSession:
    """Fake ONNX session: blocks inside `run` until released; tracks concurrency."""

    def __init__(self, real: object, mode: str = "block") -> None:
        self._real = real
        self.mode = mode
        self.release = threading.Event()
        self.lock = threading.Lock()
        self.in_flight = 0
        self.max_in_flight = 0
        self.calls = 0

    def get_inputs(self):  # noqa: ANN201
        return self._real.get_inputs()  # type: ignore[attr-defined]

    def run(self, names, feeds):  # noqa: ANN001, ANN201
        with self.lock:
            self.calls += 1
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.mode == "nan":
                import numpy as np

                return [np.array([[float("nan"), 0.0]], dtype=np.float32)]
            self.release.wait(timeout=20)
            return self._real.run(names, feeds)  # type: ignore[attr-defined]
        finally:
            with self.lock:
                self.in_flight -= 1


class _BlockingTokenizer:
    """Fake tokenizer whose `encode_batch` blocks until released; tracks concurrency."""

    def __init__(self, real: object, blocking: bool = True) -> None:
        self._real = real
        self.blocking = blocking
        self.release = threading.Event()
        self.entered = threading.Event()
        self.lock = threading.Lock()
        self.in_flight = 0
        self.max_in_flight = 0
        self.calls = 0
        self.encode_calls = 0

    def encode_batch(self, *a, **k):  # noqa: ANN002, ANN003, ANN201
        with self.lock:
            self.calls += 1
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        self.entered.set()
        try:
            if self.blocking:
                self.release.wait(timeout=20)
            return self._real.encode_batch(*a, **k)  # type: ignore[attr-defined]
        finally:
            with self.lock:
                self.in_flight -= 1

    def encode(self, *a, **k):  # noqa: ANN002, ANN003, ANN201
        """Single-text encode (holds the GIL in tokenizers); signals entry like encode_batch."""
        self.encode_calls += 1
        self.entered.set()
        return self._real.encode(*a, **k)  # type: ignore[attr-defined]

    def __getattr__(self, name: str):  # noqa: ANN204
        return getattr(self._real, name)


_ROUTES = [
    ("/v1/score", {"windows": ["hello"]}),
    ("/v1/tokenize", {"texts": ["hello"]}),
]


def _wait(cond, timeout: float = 10.0) -> bool:  # noqa: ANN001
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def _healthz_answers_within(client: TestClient, seconds: float) -> bool:
    out: list[int] = []
    t = threading.Thread(target=lambda: out.append(client.get("/healthz").status_code))
    t.start()
    t.join(seconds)
    return out == [200]


@pytest.mark.parametrize("route,body", _ROUTES)
@pytest.mark.parametrize("limit", [1, 2])
def test_e2e_semaphore_bounds_inflight_and_healthz_stays_responsive(
    art: SyntheticModelArtifacts, limit: int, route: str, body: dict[str, object]
) -> None:
    cfg = _cfg(art, max_concurrency=limit)
    base = load_model(cfg)
    fake: _BlockingSession | _BlockingTokenizer
    if route == "/v1/score":
        fake = _BlockingSession(base.session)
        model = dataclasses.replace(base, session=fake)
    else:
        fake = _BlockingTokenizer(base.tokenizer)
        model = dataclasses.replace(base, tokenizer=fake)
    with TestClient(create_app(cfg, model)) as c:
        codes: list[int] = []
        threads = [
            threading.Thread(target=lambda: codes.append(c.post(route, json=body).status_code))
            for _ in range(5)
        ]
        try:
            for t in threads:
                t.start()
            assert _wait(lambda: fake.in_flight == limit), fake.in_flight
            time.sleep(0.3)  # let any over-admitted request show up
            assert fake.max_in_flight == limit
            assert _healthz_answers_within(c, 2.0), "event loop blocked"
        finally:
            fake.release.set()
            for t in threads:
                t.join(30)
        assert codes == [200] * 5
        assert fake.max_in_flight == limit


@pytest.mark.parametrize("route,body", [
    ("/v1/score", {"windows": ["hello"]}),
    ("/v1/tokenize", {"texts": ["hello"]}),
])
def test_e2e_tokenization_runs_off_event_loop(
    art: SyntheticModelArtifacts, route: str, body: dict[str, object]
) -> None:
    cfg = _cfg(art)
    base = load_model(cfg)
    fake_tok = _BlockingTokenizer(base.tokenizer)
    model = dataclasses.replace(base, tokenizer=fake_tok)
    with TestClient(create_app(cfg, model)) as c:
        out: list[int] = []
        t = threading.Thread(target=lambda: out.append(c.post(route, json=body).status_code))
        try:
            t.start()
            assert fake_tok.entered.wait(10)
            assert _healthz_answers_within(c, 2.0), "tokenization blocked the event loop"
        finally:
            fake_tok.release.set()
            t.join(30)
        assert out == [200]


def test_e2e_big_window_does_not_stall_healthz(art: SyntheticModelArtifacts) -> None:
    """B1: a ~2 MB window must not hold the GIL during tokenization (encode_batch, not encode).

    Measured: with the reviewer's real-model text, per-text `encode` stalled the main thread
    ~1 s vs ~9 ms for `encode_batch`. The synthetic WordPiece tokenizer does NOT reproduce the
    stall (measured 2-17 ms for both calls on 2 MB inputs), so the stall bound is a relative
    smoke check (0.2 s plus ten times the median poll-iteration gap of a trivial Starlette control app); the
    deterministic guard for the known cause is that single-text `encode` is never called.
    Polling starts only once the worker has entered tokenization.
    """
    cfg = _cfg(art)
    base = load_model(cfg)
    spy = _BlockingTokenizer(base.tokenizer, blocking=False)
    model = dataclasses.replace(base, tokenizer=spy)
    big = "a " * 1_000_000
    done = threading.Event()
    result: list[int] = []
    with TestClient(create_app(cfg, model)) as client:
        # Control independent of the product: a trivial Starlette app driven through TestClient with the
        # same poll loop (request + 5 ms sleep), so the bound scales with host load but a stall in the
        # product's /healthz or middleware cannot raise it.
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def _ping(_request: Any) -> JSONResponse:
            return JSONResponse({"status": "ok"})

        with TestClient(Starlette(routes=[Route("/healthz", _ping)])) as ctl:
            gaps: list[float] = []
            prev = time.perf_counter()
            for _ in range(15):
                assert ctl.get("/healthz").status_code == 200
                time.sleep(0.005)
                now = time.perf_counter()
                gaps.append(now - prev)
                prev = now
        control = sorted(gaps)[len(gaps) // 2]  # median poll-iteration gap

        def post() -> None:
            result.append(client.post("/v1/score", json={"windows": [big]}).status_code)
            done.set()

        t = threading.Thread(target=post)
        t.start()
        assert spy.entered.wait(30)
        worst = 0.0
        n = 0
        prev = time.perf_counter()
        while not done.is_set():
            assert client.get("/healthz").status_code == 200
            time.sleep(0.005)
            # End-to-end gap between iterations, sleep included: a stall inside the sleep is measured too.
            now = time.perf_counter()
            worst = max(worst, now - prev)
            prev = now
            n += 1
        t.join(30)
    assert result == [400]
    assert spy.encode_calls == 0, "must use encode_batch (GIL-releasing), not encode"
    # The counted check above (encode_calls == 0) pins the known cause; this relative bound catches a
    # GIL/event-loop stall from any other cause without depending on absolute host speed.
    bound = 0.2 + 10 * control
    assert worst < bound, f"/healthz stalled {worst * 1000:.0f} ms (bound {bound * 1000:.0f} ms, control gap {control * 1000:.1f} ms)"


def test_e2e_huge_batch_rejected_before_schema_validation(client: TestClient) -> None:
    """M1: 500k empty strings -> batch_too_large quickly (limit check precedes validation)."""
    for route, key in (("/v1/score", "windows"), ("/v1/tokenize", "texts")):
        raw = b'{"' + key.encode() + b'": [' + b",".join([b'""'] * 500_000) + b"]}"
        responses: list[Any] = []

        def post(route: str = route, raw: bytes = raw) -> None:
            responses.append(client.post(route, content=raw, headers={"content-type": "application/json"}))

        # CPU time (all threads of the process), minimum over up to 4 requests; 500 ms budget unchanged.
        elapsed_ms = min_cpu_ms_within(post, 500.0)
        r = responses[-1]
        assert (r.status_code, r.json()) == (400, {"error": "batch_too_large"})
        assert elapsed_ms < 500.0, f"{route}: {elapsed_ms:.0f}ms cpu"


def test_e2e_nonfinite_logits_return_500_without_traceback(
    art: SyntheticModelArtifacts, caplog: pytest.LogCaptureFixture
) -> None:
    cfg = _cfg(art)
    base = load_model(cfg)
    model = dataclasses.replace(base, session=_BlockingSession(base.session, mode="nan"))
    with TestClient(create_app(cfg, model)) as c, caplog.at_level(logging.DEBUG):
        r = c.post("/v1/score", json={"windows": ["SECRET-CANARY"]})
    assert (r.status_code, r.json()) == (500, {"error": "internal_error"})
    recs = [x for x in caplog.records if x.name.startswith("inguard.sidecar")]
    assert recs and all(x.exc_info is None for x in recs)
    events = [json.loads(x.getMessage()) for x in recs]
    err = [e for e in events if e.get("status") == 500]
    assert err and err[0]["error"] == "ArithmeticError"
    assert all("CANARY" not in x.getMessage() and "Traceback" not in x.getMessage() for x in recs)


def test_unit_tokenize_500_logs_one_line_no_traceback(
    art: SyntheticModelArtifacts, caplog: pytest.LogCaptureFixture
) -> None:
    cfg = _cfg(art)
    base = load_model(cfg)

    class Boom:
        def encode_batch(self, *a: object, **k: object) -> None:
            raise RuntimeError("SECRET-CANARY detail")

        def __getattr__(self, n: str) -> object:
            return getattr(base.tokenizer, n)

    model = dataclasses.replace(base, tokenizer=Boom())
    with TestClient(create_app(cfg, model)) as c, caplog.at_level(logging.DEBUG):
        r = c.post("/v1/tokenize", json={"texts": ["x"]})
    assert (r.status_code, r.json()) == (500, {"error": "internal_error"})
    recs = [x for x in caplog.records if x.name.startswith("inguard.sidecar")]
    assert all(x.exc_info is None and "CANARY" not in x.getMessage() for x in recs)
    assert any(json.loads(x.getMessage()).get("error") == "RuntimeError" for x in recs)


@pytest.mark.parametrize("route,body", _ROUTES)
def test_e2e_disconnected_client_skips_work(
    art: SyntheticModelArtifacts, route: str, body: dict[str, object]
) -> None:
    cfg = _cfg(art)
    base = load_model(cfg)
    if route == "/v1/score":
        fake: _BlockingSession | _BlockingTokenizer = _BlockingSession(base.session)
        model = dataclasses.replace(base, session=fake)
    else:
        fake = _BlockingTokenizer(base.tokenizer, blocking=False)
        model = dataclasses.replace(base, tokenizer=fake)
    fake.release.set()
    app = create_app(cfg, model)
    raw = json.dumps(body).encode()

    async def run(disconnect: bool) -> tuple[int, bytes]:
        msgs: list[dict[str, object]] = [{"type": "http.request", "body": raw, "more_body": False}]
        sent: list[dict[str, object]] = []

        async def receive() -> dict[str, object]:
            if msgs:
                return msgs.pop(0)
            if disconnect:
                return {"type": "http.disconnect"}
            await asyncio.sleep(3600)
            return {}

        async def send(m: dict[str, object]) -> None:
            sent.append(m)

        scope = {
            "type": "http", "method": "POST", "path": route, "raw_path": route.encode(),
            "query_string": b"", "headers": [(b"content-type", b"application/json")],
            "scheme": "http", "server": ("t", 80), "client": ("c", 1), "root_path": "",
            "http_version": "1.1", "state": {},
        }
        await app(scope, receive, send)
        return int(sent[0]["status"]), b"".join(  # type: ignore[arg-type]
            m.get("body", b"") for m in sent if m["type"] == "http.response.body"  # type: ignore[misc]
        )

    status, payload = asyncio.run(run(True))
    assert fake.calls == 0
    assert (status, json.loads(payload)) == (499, {"error": "client_disconnected"})
    assert asyncio.run(run(False))[0] == 200
    assert fake.calls >= 1


def test_unit_digest_normalisation_strip_and_lowercase(art: SyntheticModelArtifacts) -> None:
    cfg = _cfg(
        art,
        expected_model_sha256=f"  {art.model_sha256.upper()}\n",
        expected_tokenizer_sha256=f"\t{art.tokenizer_sha256.upper()} ",
    )
    assert verify_model_artifacts(cfg) == (art.model_sha256, art.tokenizer_sha256)


def test_e2e_tokenizer_json_truncation_and_padding_are_disabled(tmp_path: Path) -> None:
    """M3: tokenizer.json with truncation(512)+padding must not truncate/pad counts or scoring."""
    art = build_synthetic_model_dir(tmp_path, truncation_max_length=512, padding=True)
    raw = json.loads(art.tokenizer_path.read_text())
    assert raw["truncation"]["max_length"] == 512 and raw["padding"] is not None
    with TestClient(create_app(_cfg(art))) as c:
        r = c.post("/v1/tokenize", json={"texts": ["hello " * 2500, "hello"], "return_offsets": True})
        body = r.json()
        assert body["counts"] == [2502, 3]
        assert len(body["offsets"][0]) == 2500
        r2 = c.post("/v1/score", json={"windows": ["hello " * 2500]})
        assert (r2.status_code, r2.json()) == (400, {"error": "window_exceeds_max_tokens"})
        # 600 tokens > 512 would be truncated silently; it must score (and not be padded)
        assert c.post("/v1/score", json={"windows": ["hello " * 600]}).status_code == 200


def test_unit_special_token_overhead_is_computed_from_tokenizer(tmp_path: Path) -> None:
    art = build_synthetic_model_dir(tmp_path, bos_only=True)
    model = load_model(_cfg(art))
    assert model.special_token_overhead == 1
    with TestClient(create_app(_cfg(art))) as c:
        body = c.post("/v1/tokenize", json={"texts": ["hello world"], "return_offsets": True}).json()
        assert body["special_token_overhead"] == 1
        assert body["counts"] == [3] and len(body["offsets"][0]) == 2
    assert load_model(_cfg(build_synthetic_model_dir(tmp_path / "std"))).special_token_overhead == 2


def test_unit_loaded_model_requires_session_and_tokenizer() -> None:
    with pytest.raises(TypeError):
        LoadedModel(model_sha256="0" * 64, tokenizer_sha256="0" * 64)  # type: ignore[call-arg]


def _startup_failed_line(err: str) -> dict[str, object]:
    lines = [ln for ln in err.splitlines() if '"startup_failed"' in ln]
    assert len(lines) == 1, err
    return json.loads(lines[0])


def _boot_env(mp: pytest.MonkeyPatch, art: SyntheticModelArtifacts, tok_sha: str | None = None) -> None:
    mp.setenv("INGUARD_MODEL_SHA256", art.model_sha256)
    mp.setenv("INGUARD_MODEL_FILE", art.model_rel_path)
    mp.setenv("INGUARD_TOKENIZER_SHA256", art.tokenizer_sha256 if tok_sha is None else tok_sha)
    mp.setattr(sidecar_main, "_serve", lambda *a, **k: pytest.fail("must not bind"))


@pytest.mark.parametrize("payload", [b"{ this is not a tokenizer", b"\xff\xfe\x00bad", b"{}"])
def test_unit_cli_unparseable_tokenizer_is_model_load_failed(
    art: SyntheticModelArtifacts, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch, payload: bytes,
) -> None:
    import hashlib

    art.tokenizer_path.write_bytes(payload)
    _boot_env(monkeypatch, art, hashlib.sha256(payload).hexdigest())
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    line = _startup_failed_line(capsys.readouterr().err)
    assert line["event"] == "startup_failed" and line["error"] == "model_load_failed"
    assert isinstance(line["detail"], str) and line["detail"].isidentifier()  # exception type only


def test_unit_cli_corrupt_onnx_is_model_load_failed(
    art: SyntheticModelArtifacts, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib

    junk = b"not an onnx model"
    art.model_path.write_bytes(junk)
    _boot_env(monkeypatch, art)
    monkeypatch.setenv("INGUARD_MODEL_SHA256", hashlib.sha256(junk).hexdigest())
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    line = _startup_failed_line(capsys.readouterr().err)
    assert line["error"] == "model_load_failed" and line["detail"].isidentifier()


def test_unit_load_warmup_fails_input_mismatched_model(
    art: SyntheticModelArtifacts, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import onnxruntime as ort

    real = ort.InferenceSession

    class Mismatch:
        def __init__(self, *a: object, **k: object) -> None:
            self._s = real(*a, **k)  # type: ignore[arg-type]

        def get_inputs(self):  # noqa: ANN201
            return self._s.get_inputs()

        def run(self, names, feeds):  # noqa: ANN001, ANN201
            raise RuntimeError("Required inputs (['position_ids']) are missing")

    monkeypatch.setattr(ort, "InferenceSession", Mismatch)
    with pytest.raises(RuntimeError):
        load_model(_cfg(art))
    _boot_env(monkeypatch, art)
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    assert _startup_failed_line(capsys.readouterr().err)["error"] == "model_load_failed"


def test_unit_cli_invalid_numeric_config_is_invalid_configuration(
    art: SyntheticModelArtifacts, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _boot_env(monkeypatch, art)
    monkeypatch.setenv("INGUARD_MAX_WINDOWS", "abc")
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    assert _startup_failed_line(capsys.readouterr().err)["error"] == "invalid_configuration"


@pytest.mark.parametrize("bad", ["abc", "0", "-5"])
def test_unit_cli_invalid_max_body_bytes_is_invalid_configuration(
    art: SyntheticModelArtifacts,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    bad: str,
) -> None:
    """`create_app` reads INGUARD_MAX_BODY_BYTES (task 001-23); a bad value must not traceback."""
    _boot_env(monkeypatch, art)
    monkeypatch.setenv("INGUARD_MAX_BODY_BYTES", bad)
    assert sidecar_main.main(["--model-dir", str(art.model_dir)]) == 1
    assert _startup_failed_line(capsys.readouterr().err)["error"] == "invalid_configuration"


def test_unit_semaphore_created_in_lifespan(art: SyntheticModelArtifacts) -> None:
    app = create_app(_cfg(art))
    assert getattr(app.state, "semaphore", None) is None
    with TestClient(app):
        assert isinstance(app.state.semaphore, asyncio.Semaphore)
