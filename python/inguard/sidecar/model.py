"""Model configuration, artifact verification, and loader for `inguard.sidecar`.

Implements the UC-7 startup gate: containment-checked `INGUARD_MODEL_FILE`, non-blank 64-hex
SHA-256 pins for the ONNX file and `tokenizer.json` (the Horizon digest by default; `unpinned`
opts out), then loading a CPU-only `onnxruntime.InferenceSession` and a Rust
`tokenizers.Tokenizer`. No pickle, no `trust_remote_code`, no network (`HF_HUB_OFFLINE=1` is
forced before runtime libraries import).

Artifacts are read into memory exactly once, hashed, and the *same bytes* are handed to the
runtimes, so there is no verify-then-reopen (TOCTOU) window.
"""

from __future__ import annotations

import os

# Must be set before `tokenizers` / `onnxruntime` (or anything HF-related) is imported.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

from dataclasses import dataclass  # noqa: E402
import hashlib  # noqa: E402
import math  # noqa: E402
from pathlib import Path  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402
from typing import Any, Literal  # noqa: E402

DEFAULT_MODEL_FILE = "onnx/model_quantized.onnx"
# sha256 of `onnx/model_quantized.onnx` and of `tokenizer.json` in the Hugging Face repository
# `Horizon-Labs/prompt-injection-guard-base` at revision `ada120c45cc8b32ef3e692b84f9cb3810bb3ed89`
# (v2.3.1; 641,125,912 and 34,388,095 bytes). The threshold of `default-v1` is fitted on these weights.
DEFAULT_HORIZON_MODEL_SHA256 = (
    "2a54630d9292ab0b08f9bceebae997aff1247440128957323af6f4a83f147d59"
)
# v2.2.2 has the same tokenizer. The v2.2.1 file of revision `678a931` deletes the text inside ANSI OSC
# sequences (SEC-20).
DEFAULT_HORIZON_TOKENIZER_SHA256 = (
    "d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1"
)
# `INGUARD_TOKENIZER_SHA256=unpinned` is the explicit opt-out of the tokenizer pin (Task 002-10).
TOKENIZER_SHA256_UNPINNED = "unpinned"
# Closed set of `startup_failed` codes (ARCHITECTURE §4.1, rule C-9).
STARTUP_FAILURE_CODES: frozenset[str] = frozenset(
    {
        "invalid_configuration",
        "auth_token_required",
        "model_file_missing",
        "tokenizer_sha256_invalid",
        "model_sha256_mismatch",
        "tokenizer_sha256_mismatch",
        "model_load_failed",
    }
)
TOKENIZER_FILE = "tokenizer.json"
MAX_WINDOW_TOKENS = 1024

# Output logits are `[batch, 2]` = (benign, injection). Class index 1 is "injection";
# `score = softmax(logits)[INJECTION_CLASS_INDEX]`. Matches the synthetic fixture
# (`B = [1.5, -1.5]`, `W = [[-0.1, 0.1]]`: high token ids push logit[1] up).
INJECTION_CLASS_INDEX = 1

_HEX64 = re.compile(r"[0-9a-f]{64}")

SidecarErrorCode = Literal[
    "model_file_missing",
    "model_sha256_mismatch",
    "tokenizer_sha256_invalid",
    "tokenizer_sha256_mismatch",
    "window_exceeds_max_tokens",
]


class SidecarError(RuntimeError):
    """Typed error raised by sidecar startup verification or scoring."""

    def __init__(self, code: SidecarErrorCode, message: str | None = None) -> None:
        super().__init__(code if message is None else message)
        self.code: SidecarErrorCode = code

    def __reduce__(self) -> tuple[type, tuple[str, str], dict[str, object] | None]:
        # Pickle / copy: `args` holds only the message, but `__init__` takes the code first. The
        # instance state (`code`, `__notes__`, extra attributes) travels as BaseException's default does.
        return (type(self), (self.code, str(self)), self.__dict__ or None)


class WindowExceedsMaxTokens(SidecarError):
    """A `/v1/score` window exceeds `MAX_WINDOW_TOKENS` tokens (incl. special tokens)."""

    def __init__(self, token_count: int) -> None:
        super().__init__("window_exceeds_max_tokens")
        self.token_count = token_count

    def __reduce__(self) -> tuple[type, tuple[int], dict[str, object] | None]:
        return (type(self), (self.token_count,), self.__dict__ or None)


@dataclass(frozen=True)
class SidecarConfig:
    """Configuration for booting `inguard.sidecar` from a local model mirror."""

    model_dir: Path
    model_file: str = DEFAULT_MODEL_FILE
    expected_model_sha256: str = DEFAULT_HORIZON_MODEL_SHA256
    expected_tokenizer_sha256: str = DEFAULT_HORIZON_TOKENIZER_SHA256
    max_windows: int = 128
    max_tokenize_texts: int = 256
    max_concurrency: int = 1
    intra_op_num_threads: int = 1


def config_from_env(
    model_dir: str | os.PathLike[str] | None = None,
    environ: dict[str, str] | None = None,
) -> SidecarConfig:
    """Build `SidecarConfig` from ARCHITECTURE.md §10.3 environment variables.

    Args:
        model_dir: CLI `--model-dir` override; wins over `INGUARD_MODEL_DIR`.
        environ: Environment mapping (defaults to `os.environ`).

    Returns:
        Config. An explicitly set (even blank) `INGUARD_MODEL_SHA256` or
        `INGUARD_TOKENIZER_SHA256` is kept as-is so verification fails closed; only an *unset*
        variable gets the Horizon default.

    Raises:
        SidecarError: `model_file_missing` when no model directory is configured.
        ValueError: A numeric limit variable is not a positive integer.
    """
    env = os.environ if environ is None else environ
    chosen = model_dir if model_dir is not None else env.get("INGUARD_MODEL_DIR")
    if chosen is None or str(chosen) == "":
        raise SidecarError("model_file_missing", "no model directory (--model-dir / INGUARD_MODEL_DIR)")

    def _int(name: str, default: int) -> int:
        raw = env.get(name)
        if raw is None:
            return default
        value = int(raw)
        if value < 1:
            raise ValueError(f"{name} must be >= 1")
        return value

    return SidecarConfig(
        model_dir=Path(chosen),
        model_file=env.get("INGUARD_MODEL_FILE", DEFAULT_MODEL_FILE),
        expected_model_sha256=env.get("INGUARD_MODEL_SHA256", DEFAULT_HORIZON_MODEL_SHA256),
        expected_tokenizer_sha256=env.get(
            "INGUARD_TOKENIZER_SHA256", DEFAULT_HORIZON_TOKENIZER_SHA256
        ),
        max_windows=_int("INGUARD_MAX_WINDOWS", 128),
        max_tokenize_texts=_int("INGUARD_MAX_TOKENIZE_TEXTS", 256),
        max_concurrency=_int("INGUARD_MAX_CONCURRENCY", 1),
    )


def _normalize_digest(value: str | None, what: str) -> str:
    if value is None or not isinstance(value, str):
        raise SidecarError("model_sha256_mismatch", f"{what} digest is not configured")
    digest = value.strip().lower()
    if not _HEX64.fullmatch(digest):
        raise SidecarError("model_sha256_mismatch", f"{what} digest is blank or not 64 hex chars")
    return digest


def _tokenizer_pin_form(value: object) -> str | None:
    """The one normalization rule: trimmed, lowercased string, or `None` for a non-string."""
    return value.strip().lower() if isinstance(value, str) else None


def is_tokenizer_unpinned(value: object) -> bool:
    """True when `value` is the explicit opt-out (`unpinned`, after trim and lowercase)."""
    return _tokenizer_pin_form(value) == TOKENIZER_SHA256_UNPINNED


def _normalize_tokenizer_pin(value: str | None) -> str:
    """Return the 64-hex digest or `unpinned`; anything else (incl. `None`, blank) is invalid."""
    pin = _tokenizer_pin_form(value)
    if pin is not None and (is_tokenizer_unpinned(pin) or _HEX64.fullmatch(pin)):
        return pin
    raise SidecarError(
        "tokenizer_sha256_invalid", "tokenizer digest is blank, not 64 hex chars, or not 'unpinned'"
    )


def _read_contained(base: Path, rel: str, what: str) -> bytes:
    """Read `base/rel` once, requiring the resolved path to stay inside `base`."""
    try:
        base_resolved = base.resolve(strict=True)
        target = (base_resolved / rel).resolve(strict=False)
    except (OSError, ValueError, RuntimeError) as exc:
        raise SidecarError("model_file_missing", f"{what}: model directory unusable") from exc
    if "\x00" in rel or not target.is_relative_to(base_resolved):
        raise SidecarError("model_file_missing", f"{what}: path escapes model directory")
    try:
        if not target.is_file():
            raise SidecarError("model_file_missing", f"{what}: file not found")
        return target.read_bytes()
    except OSError as exc:
        raise SidecarError("model_file_missing", f"{what}: file unreadable") from exc


def _read_verified(config: SidecarConfig) -> tuple[bytes, bytes, str, str]:
    expected_model = _normalize_digest(config.expected_model_sha256, "model")
    # Rule C-9 step 5: the model digest is validated first, so its code wins when both are bad.
    expected_tok = _normalize_tokenizer_pin(config.expected_tokenizer_sha256)
    model_bytes = _read_contained(config.model_dir, config.model_file, "model")
    tok_bytes = _read_contained(config.model_dir, TOKENIZER_FILE, "tokenizer")
    model_sha = hashlib.sha256(model_bytes).hexdigest()
    tok_sha = hashlib.sha256(tok_bytes).hexdigest()
    if model_sha != expected_model:
        raise SidecarError("model_sha256_mismatch", "model file sha256 mismatch")
    if expected_tok != TOKENIZER_SHA256_UNPINNED and tok_sha != expected_tok:
        raise SidecarError("tokenizer_sha256_mismatch", "tokenizer.json sha256 mismatch")
    return model_bytes, tok_bytes, model_sha, tok_sha


def verify_model_artifacts(config: SidecarConfig) -> tuple[str, str]:
    """Verify local ONNX model and tokenizer digests before binding HTTP routes.

    Args:
        config: Sidecar model directory and expected SHA-256 digests.

    Returns:
        `(model_sha256, tokenizer_sha256)` computed digests.

    Raises:
        SidecarError: `model_file_missing` (missing file, containment escape) or
            `model_sha256_mismatch` (blank/non-hex model pin, model digest mismatch),
            `tokenizer_sha256_invalid` (tokenizer pin is `None`, blank, or neither 64 hex nor
            `unpinned`) or `tokenizer_sha256_mismatch`.
    """
    _, _, model_sha, tok_sha = _read_verified(config)
    return (model_sha, tok_sha)


@dataclass(frozen=True)
class LoadedModel:
    """Verified local ONNX session and Rust tokenizer state."""

    model_sha256: str
    tokenizer_sha256: str
    special_token_overhead: int
    session: Any
    tokenizer: Any

    # -- tokenization -------------------------------------------------------------------

    def tokenize_batch(
        self, texts: list[str], return_offsets: bool = False
    ) -> tuple[list[int], list[list[list[int]]] | None]:
        """Tokenize with `add_special_tokens=True`, no truncation.

        Returns:
            `(counts, offsets)`; `offsets` is `None` unless requested, else per text a list of
            `[cp_from, cp_to]` Unicode code-point pairs for content tokens only (special
            tokens, flagged by `special_tokens_mask`, are excluded).

        Note:
            `tokenizers` (Python binding) already reports offsets as indices into the original
            `str` in Unicode code points (verified on 0.23 with Cyrillic, astral emoji and
            repeated spaces), so no UTF-8 byte -> code-point conversion is applied; offsets are
            only clamped to `len(text)`.
        """
        encodings = self.tokenizer.encode_batch(texts, add_special_tokens=True)
        counts = [len(e.ids) for e in encodings]
        if not return_offsets:
            return counts, None
        out: list[list[list[int]]] = []
        for text, enc in zip(texts, encodings, strict=True):
            n = len(text)
            pairs: list[list[int]] = []
            for (a, b), special in zip(enc.offsets, enc.special_tokens_mask, strict=True):
                if special:
                    continue
                pairs.append([min(a, n), min(b, n)])
            out.append(pairs)
        return counts, out

    # -- scoring ------------------------------------------------------------------------

    def encode_windows(self, texts: list[str]) -> list[Any]:
        """Encode windows in one `encode_batch` call (`truncation=False`, specials on).

        `Tokenizer.encode_batch` releases the GIL; single `encode` does not (it would stall the
        event loop on multi-MB inputs). Rejects any window over `MAX_WINDOW_TOKENS`.
        """
        encodings = self.tokenizer.encode_batch(texts, add_special_tokens=True)
        for enc in encodings:
            if len(enc.ids) > MAX_WINDOW_TOKENS:
                raise WindowExceedsMaxTokens(len(enc.ids))
        return list(encodings)

    def encode_window(self, text: str) -> Any:
        """Encode one window via `encode_windows`; reject `> MAX_WINDOW_TOKENS`."""
        return self.encode_windows([text])[0]

    def score_encoding(self, enc: Any) -> float:
        """Run ONNX inference (batch of 1) and return `softmax(logits)[INJECTION_CLASS_INDEX]`."""
        import numpy as np

        ids = np.asarray([enc.ids], dtype=np.int64)
        feeds: dict[str, Any] = {}
        for inp in self.session.get_inputs():
            if inp.name == "input_ids":
                feeds[inp.name] = ids
            elif inp.name == "attention_mask":
                feeds[inp.name] = np.asarray([enc.attention_mask], dtype=np.int64)
            elif inp.name == "token_type_ids":
                feeds[inp.name] = np.asarray([enc.type_ids], dtype=np.int64)
        logits = np.asarray(self.session.run(None, feeds)[0], dtype=np.float64)[0]
        shifted = logits - np.max(logits)
        probs = np.exp(shifted) / np.sum(np.exp(shifted))
        score = float(probs[INJECTION_CLASS_INDEX])
        if not math.isfinite(score):
            raise ArithmeticError("non-finite score")
        return min(1.0, max(0.0, score))

    def score_window(self, text: str) -> tuple[float, float]:
        """Tokenize and score one window; return `(score, latency_ms)`.

        Raises:
            WindowExceedsMaxTokens: Window has more than 1024 tokens incl. special tokens.
        """
        start = time.perf_counter()
        enc = self.encode_window(text)
        score = self.score_encoding(enc)
        return score, (time.perf_counter() - start) * 1000.0



def _import_onnxruntime() -> Any:
    """Import onnxruntime with 1DS telemetry disabled (env forced at module import, plus API call)."""
    import onnxruntime as ort

    ort.disable_telemetry_events()
    return ort


def load_model(config: SidecarConfig) -> LoadedModel:
    """Verify, then load the ONNX session and Rust tokenizer from the verified bytes.

    Args:
        config: Sidecar model configuration.

    Returns:
        Ready `LoadedModel`.

    Raises:
        SidecarError: Same codes as `verify_model_artifacts`.
    """
    model_bytes, tok_bytes, model_sha, tok_sha = _read_verified(config)

    ort = _import_onnxruntime()
    from tokenizers import Tokenizer

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = config.intra_op_num_threads
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(
        model_bytes, sess_options=opts, providers=["CPUExecutionProvider"]
    )
    tokenizer = Tokenizer.from_str(tok_bytes.decode("utf-8"))
    # tokenizer.json may embed truncation/padding blocks; never let them alter counts or inputs.
    tokenizer.no_truncation()
    tokenizer.no_padding()
    overhead = sum(tokenizer.encode("", add_special_tokens=True).special_tokens_mask)
    loaded = LoadedModel(
        model_sha256=model_sha,
        tokenizer_sha256=tok_sha,
        special_token_overhead=overhead,
        session=session,
        tokenizer=tokenizer,
    )
    # Warm-up: an input-mismatched model must fail startup, not the first request.
    loaded.score_window("")
    return loaded


__all__ = [
    "DEFAULT_HORIZON_MODEL_SHA256",
    "DEFAULT_HORIZON_TOKENIZER_SHA256",
    "DEFAULT_MODEL_FILE",
    "INJECTION_CLASS_INDEX",
    "MAX_WINDOW_TOKENS",
    "STARTUP_FAILURE_CODES",
    "TOKENIZER_SHA256_UNPINNED",
    "LoadedModel",
    "SidecarConfig",
    "SidecarError",
    "SidecarErrorCode",
    "WindowExceedsMaxTokens",
    "config_from_env",
    "load_model",
    "verify_model_artifacts",
]
