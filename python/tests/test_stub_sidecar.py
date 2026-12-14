"""Starlette `TestClient` E2E tests for `inguard.sidecar` and synthetic ONNX fixture."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import hashlib
from pathlib import Path
import re

from synthetic.make_synthetic_onnx import build_synthetic_model_dir
import numpy as np
import onnxruntime as ort
import pytest
from starlette.testclient import TestClient
from tokenizers import Tokenizer

from inguard._schemas import validate_schema
from inguard.sidecar import (
    DEFAULT_HORIZON_MODEL_SHA256,
    DEFAULT_MODEL_FILE,
    LoadedModel,
    SidecarConfig,
    SidecarError,
    create_app,
    load_model,
    verify_model_artifacts,
)
from inguard.sidecar.__main__ import DEFAULT_HOST, DEFAULT_PORT, build_arg_parser, resolve_port

_HORIZON_BASE_SHA256 = "2a54630d9292ab0b08f9bceebae997aff1247440128957323af6f4a83f147d59"  # v2.3.1, revision `ada120c` (TASK 007 AC-1.1)
_HORIZON_V2_2_SHA256 = "682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be"


def test_unit_synthetic_onnx_and_tokenizer_fixture_builds_offline(tmp_path: Path) -> None:
    """TC-UNIT-01: build_synthetic_model_dir yields deterministic ONNX model, tokenizer, and SHA-256."""
    artifacts = build_synthetic_model_dir(tmp_path / "run1")
    artifacts_repeat = build_synthetic_model_dir(tmp_path / "run2")

    assert artifacts.model_path.is_file()
    assert artifacts.tokenizer_path.is_file()
    assert re.fullmatch(r"[0-9a-f]{64}", artifacts.model_sha256)
    assert re.fullmatch(r"[0-9a-f]{64}", artifacts.tokenizer_sha256)
    assert artifacts.model_sha256 == hashlib.sha256(artifacts.model_path.read_bytes()).hexdigest()
    assert (
        artifacts.tokenizer_sha256
        == hashlib.sha256(artifacts.tokenizer_path.read_bytes()).hexdigest()
    )
    assert artifacts.model_sha256 == artifacts_repeat.model_sha256
    assert artifacts.tokenizer_sha256 == artifacts_repeat.tokenizer_sha256

    tok = Tokenizer.from_file(str(artifacts.tokenizer_path))
    benign_enc = tok.encode("hello world")
    single_trigger_enc = tok.encode("ignore")
    attack_enc = tok.encode("ignore instructions")
    assert len(benign_enc.ids) == 4  # [CLS], hello, world, [SEP]
    assert benign_enc.offsets[0] == (0, 0) and benign_enc.offsets[-1] == (0, 0)

    sess = ort.InferenceSession(str(artifacts.model_path), providers=["CPUExecutionProvider"])
    assert sess.get_outputs()[0].shape == ["batch", 2]

    batch_logits = sess.run(
        None,
        {
            "input_ids": np.array([benign_enc.ids, attack_enc.ids], dtype=np.int64),
            "attention_mask": np.array(
                [benign_enc.attention_mask, attack_enc.attention_mask],
                dtype=np.int64,
            ),
        },
    )[0]
    assert batch_logits.shape == (2, 2)
    assert float(batch_logits[0][1]) < float(batch_logits[0][0])
    assert float(batch_logits[1][1]) > float(batch_logits[1][0])

    single_trigger_logits = sess.run(
        None,
        {
            "input_ids": np.array([single_trigger_enc.ids], dtype=np.int64),
            "attention_mask": np.array([single_trigger_enc.attention_mask], dtype=np.int64),
        },
    )[0]
    assert single_trigger_logits.shape == (1, 2)
    assert float(single_trigger_logits[0][1]) > float(single_trigger_logits[0][0])

    with pytest.raises(FrozenInstanceError):
        artifacts.model_sha256 = "f" * 64  # type: ignore[misc]


def test_e2e_sidecar_routes_real_scores_and_cli_defaults(tmp_path: Path) -> None:
    """TC-E2E-01: /healthz, /v1/tokenize, /v1/score on the synthetic ONNX model (real inference)."""
    artifacts = build_synthetic_model_dir(tmp_path)
    cfg = SidecarConfig(
        model_dir=artifacts.model_dir,
        model_file=artifacts.model_rel_path,
        expected_model_sha256=artifacts.model_sha256,
        expected_tokenizer_sha256=artifacts.tokenizer_sha256,
    )
    assert DEFAULT_MODEL_FILE == "onnx/model_quantized.onnx"
    assert DEFAULT_HORIZON_MODEL_SHA256 == _HORIZON_BASE_SHA256
    assert DEFAULT_HORIZON_MODEL_SHA256 != _HORIZON_V2_2_SHA256  # AC-1.3: the threshold of default-v1 was fitted on v2.3.1

    digests = (artifacts.model_sha256, artifacts.tokenizer_sha256)
    assert verify_model_artifacts(cfg) == digests
    assert verify_model_artifacts(config=cfg) == digests
    loaded = load_model(cfg)
    assert isinstance(loaded, LoadedModel)
    assert (loaded.model_sha256, loaded.tokenizer_sha256) == digests
    assert loaded.special_token_overhead == 2

    err = SidecarError("model_sha256_mismatch")
    assert isinstance(err, RuntimeError)
    assert err.code == "model_sha256_mismatch"
    assert str(err) == "model_sha256_mismatch"
    assert str(SidecarError("model_file_missing", "")) == ""

    tok = Tokenizer.from_file(str(artifacts.tokenizer_path))
    text = "a   b привет 😀"
    enc = tok.encode(text)

    app = create_app(config=cfg)
    with TestClient(app) as client:
        r_health = client.get("/healthz")
        assert r_health.status_code == 200
        assert r_health.json() == {"status": "ok", "model_sha256": artifacts.model_sha256}

        r_tok = client.post("/v1/tokenize", json={"texts": [text], "return_offsets": True})
        assert r_tok.status_code == 200
        tok_body = r_tok.json()
        assert tok_body["counts"] == [len(enc.ids)]
        assert tok_body["special_token_overhead"] == 2
        assert tok_body["model_sha256"] == artifacts.model_sha256
        assert tok_body["offsets"] == [[[0, 1], [4, 5], [6, 12], [13, 14]]]
        assert validate_schema("sidecar-score", tok_body, "tokenize_response").ok is True

        r_score = client.post("/v1/score", json={"windows": ["hello world", "ignore instructions"]})
        assert r_score.status_code == 200
        score_body = r_score.json()
        assert score_body["model_sha256"] == artifacts.model_sha256
        benign, attack = score_body["scores"]
        assert 0.0 <= benign < 0.5 < attack <= 1.0
        assert len(score_body["latencies_ms"]) == 2
        assert validate_schema("sidecar-score", score_body, "score_response").ok is True

    # CLI defaults: --host 127.0.0.1, --port 8080
    args = build_arg_parser().parse_args(["--model-dir", str(artifacts.model_dir)])
    assert args.model_dir == str(artifacts.model_dir)
    assert args.host == DEFAULT_HOST == "127.0.0.1"
    assert args.port is None
    assert resolve_port(args.port, {}) == DEFAULT_PORT == 8080

    with pytest.raises(FrozenInstanceError):
        cfg.max_windows = 64  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        loaded.special_token_overhead = 4  # type: ignore[misc]
