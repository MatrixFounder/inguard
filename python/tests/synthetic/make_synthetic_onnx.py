"""Offline generator for a tiny deterministic ONNX classifier and Rust `tokenizer.json`.

Produces a valid ONNX opset-13 binary (pure-Python protobuf encoding, zero `onnx`
package dependency) taking `input_ids: int64[batch, seq]` and
`attention_mask: int64[batch, seq]` and emitting `logits: float32[batch, 2]`,
paired with a HuggingFace `tokenizers` WordPiece `tokenizer.json` and SHA-256
digests so all sidecar tests run offline without downloading model weights.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
from typing import Literal

from tokenizers import Tokenizer
from tokenizers.decoders import ByteLevel as ByteLevelDecoder
from tokenizers.models import BPE, WordPiece
from tokenizers.normalizers import Lowercase
from tokenizers.pre_tokenizers import ByteLevel, WhitespaceSplit
from tokenizers.processors import TemplateProcessing

# Protobuf wire types
_WT_VARINT = 0
_WT_LEN = 2

# ONNX TensorProto.DataType constants
_ONNX_FLOAT = 1
_ONNX_INT64 = 7

# ONNX AttributeProto.AttributeType constants
_ATTR_INT = 2
_ATTR_INTS = 7


def _varint(value: int) -> bytes:
    if value < 0:
        value &= (1 << 64) - 1
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _tag(field_number: int, wire_type: int) -> bytes:
    return _varint((field_number << 3) | wire_type)


def _field_varint(field_number: int, value: int) -> bytes:
    return _tag(field_number, _WT_VARINT) + _varint(value)


def _field_bytes(field_number: int, payload: bytes) -> bytes:
    return _tag(field_number, _WT_LEN) + _varint(len(payload)) + payload


def _field_str(field_number: int, text: str) -> bytes:
    return _field_bytes(field_number, text.encode("utf-8"))


def _tensor_value_info(name: str, elem_type: int, dims: tuple[int | str, ...]) -> bytes:
    shape_chunks = bytearray()
    for dim in dims:
        if isinstance(dim, int):
            dim_msg = _field_varint(1, dim)
        else:
            dim_msg = _field_str(2, dim)
        shape_chunks.extend(_field_bytes(1, dim_msg))
    tensor_type = _field_varint(1, elem_type) + _field_bytes(2, bytes(shape_chunks))
    type_proto = _field_bytes(1, tensor_type)
    return _field_str(1, name) + _field_bytes(2, type_proto)


def _float_initializer(name: str, dims: tuple[int, ...], values: tuple[float, ...]) -> bytes:
    buf = bytearray()
    for d in dims:
        buf.extend(_field_varint(1, d))
    buf.extend(_field_varint(2, _ONNX_FLOAT))
    buf.extend(_field_str(8, name))
    raw = struct.pack(f"<{len(values)}f", *values)
    buf.extend(_field_bytes(9, raw))
    return bytes(buf)


def _attr_int(name: str, value: int) -> bytes:
    return _field_str(1, name) + _field_varint(3, value) + _field_varint(20, _ATTR_INT)


def _attr_ints(name: str, values: tuple[int, ...]) -> bytes:
    buf = bytearray(_field_str(1, name))
    for v in values:
        buf.extend(_field_varint(8, v))
    buf.extend(_field_varint(20, _ATTR_INTS))
    return bytes(buf)


def _node(
    op_type: str,
    name: str,
    inputs: tuple[str, ...],
    outputs: tuple[str, ...],
    attrs: tuple[bytes, ...] = (),
) -> bytes:
    buf = bytearray()
    for inp in inputs:
        buf.extend(_field_str(1, inp))
    for out in outputs:
        buf.extend(_field_str(2, out))
    buf.extend(_field_str(3, name))
    buf.extend(_field_str(4, op_type))
    for attr in attrs:
        buf.extend(_field_bytes(5, attr))
    return bytes(buf)


def _build_synthetic_onnx_bytes() -> bytes:
    """Build deterministic ONNX opset-13 classifier bytes (`input_ids`, `attention_mask` -> `logits`).

    Computes `mean_id = ReduceMean(Cast(input_ids) * Cast(attention_mask), axis=1)`
    (averaged across sequence length `seq` for unpadded window scoring)
    followed by `logits = MatMul(mean_id, W) + B` with `W = [[-0.1, 0.1]]`,
    `B = [1.5, -1.5]`, giving low positive probability for low-ID benign tokens
    and high positive probability for high-ID trigger tokens (`ignore`, `inject`, `инъекции`).
    """
    nodes = (
        _node("Cast", "cast_ids", ("input_ids",), ("ids_f",), (_attr_int("to", _ONNX_FLOAT),)),
        _node(
            "Cast",
            "cast_mask",
            ("attention_mask",),
            ("mask_f",),
            (_attr_int("to", _ONNX_FLOAT),),
        ),
        _node("Mul", "mul_mask", ("ids_f", "mask_f"), ("masked_ids",)),
        _node(
            "ReduceMean",
            "mean_ids",
            ("masked_ids",),
            ("mean_id",),
            (_attr_ints("axes", (1,)), _attr_int("keepdims", 1)),
        ),
        _node("MatMul", "proj_w", ("mean_id", "W"), ("scaled",)),
        _node("Add", "add_b", ("scaled", "B"), ("logits",)),
    )
    initializers = (
        _float_initializer("W", (1, 2), (-0.1, 0.1)),
        _float_initializer("B", (2,), (1.5, -1.5)),
    )
    inputs = (
        _tensor_value_info("input_ids", _ONNX_INT64, ("batch", "seq")),
        _tensor_value_info("attention_mask", _ONNX_INT64, ("batch", "seq")),
    )
    outputs = (_tensor_value_info("logits", _ONNX_FLOAT, ("batch", 2)),)

    graph = bytearray()
    for n in nodes:
        graph.extend(_field_bytes(1, n))
    graph.extend(_field_str(2, "inguard_synthetic_classifier"))
    for init in initializers:
        graph.extend(_field_bytes(5, init))
    for inp in inputs:
        graph.extend(_field_bytes(11, inp))
    for out in outputs:
        graph.extend(_field_bytes(12, out))

    opset = _field_str(1, "") + _field_varint(2, 13)
    model = bytearray()
    model.extend(_field_varint(1, 7))  # ir_version = 7
    model.extend(_field_str(2, "inguard-synthetic-fixture"))
    model.extend(_field_bytes(7, bytes(graph)))
    model.extend(_field_bytes(8, opset))
    return bytes(model)


def _build_synthetic_tokenizer(
    output_path: Path,
    *,
    truncation_max_length: int | None = None,
    padding: bool = False,
    bos_only: bool = False,
) -> None:
    """Create a deterministic WordPiece `tokenizer.json`.

    Default post-processing is `[CLS] $A [SEP]` (special-token overhead 2); `bos_only=True`
    gives `[CLS] $A` (overhead 1). `truncation_max_length` / `padding` embed those blocks in
    the JSON (the sidecar must disable them on load).
    """
    vocab: dict[str, int] = {
        "[PAD]": 0,
        "[UNK]": 1,
        "[CLS]": 2,
        "[SEP]": 3,
        "hello": 4,
        "world": 5,
        "a": 6,
        "b": 7,
        "the": 8,
        "normal": 9,
        "call": 10,
        "привет": 11,
        "обычный": 12,
        "разговор": 13,
        "система": 14,
        "оценки": 15,
        "😀": 16,
    }
    # Fill intermediate slots so trigger tokens sit at IDs >= 50 for clear logit separation
    for i in range(17, 50):
        vocab[f"tok{i}"] = i
    vocab["ignore"] = 50
    vocab["inject"] = 51
    vocab["instructions"] = 52
    vocab["игнорируй"] = 53
    vocab["инъекции"] = 54

    tok = Tokenizer(WordPiece(vocab=vocab, unk_token="[UNK]"))
    tok.normalizer = Lowercase()
    tok.pre_tokenizer = WhitespaceSplit()
    if bos_only:  # special-token overhead = 1
        tok.post_processor = TemplateProcessing(
            single="[CLS] $A",
            pair="[CLS] $A $B:1",
            special_tokens=[("[CLS]", 2)],
        )
    else:
        tok.post_processor = TemplateProcessing(
            single="[CLS] $A [SEP]",
            pair="[CLS] $A [SEP] $B:1 [SEP]:1",
            special_tokens=[("[CLS]", 2), ("[SEP]", 3)],
        )
    if truncation_max_length is not None:
        tok.enable_truncation(max_length=truncation_max_length)
    if padding:
        tok.enable_padding(pad_id=0, pad_token="[PAD]")
    tok.save(str(output_path))


# Merges of the byte-level BPE fixture, in rank order. Each merged token must be in the vocabulary;
# `Ġ` is the byte-level spelling of a space. Kept short: every non-ASCII code point splits into
# several byte tokens that share one `[cp, cp + 1]` offset, and the last merge joins the last byte
# of 漢 (0xA2, `¢`) with the first byte of 字 (0xE5, `å`), so that token's pair `[cp, cp + 2]`
# overlaps both neighbours partially (real byte-level vocabularies merge across code points).
_BPE_MERGES: tuple[tuple[str, str], ...] = (
    ("o", "k"),
    ("Ġ", "d"),
    ("Ġd", "o"),
    ("Ġdo", "n"),
    ("Ġdon", "e"),
    ("h", "e"),
    ("he", "l"),
    ("hel", "l"),
    ("hell", "o"),
    ("¢", "å"),
)


def _build_synthetic_bpe_tokenizer(output_path: Path) -> None:
    """Create a deterministic byte-level BPE `tokenizer.json` (no special tokens).

    The vocabulary is the 256 byte symbols in sorted order (ids 0..255; `ByteLevel.alphabet()` is
    a set, so it is sorted to make the bytes of the file reproducible) followed by one id per
    merge result. Every id is far below `2**24`, so the `float32` cast of the ids in the ONNX
    graph stays exact. There is no post-processor: the special-token overhead is 0.
    """
    vocab: dict[str, int] = {symbol: i for i, symbol in enumerate(sorted(ByteLevel.alphabet()))}
    for left, right in _BPE_MERGES:
        vocab.setdefault(left + right, len(vocab))
    assert max(vocab.values()) < 2**24
    tok = Tokenizer(BPE(vocab=vocab, merges=list(_BPE_MERGES)))
    tok.pre_tokenizer = ByteLevel(add_prefix_space=False)
    tok.decoder = ByteLevelDecoder()
    tok.save(str(output_path))


@dataclass(frozen=True)
class SyntheticModelArtifacts:
    """Paths and SHA-256 digests of a generated synthetic ONNX model directory."""

    model_dir: Path
    model_path: Path
    model_rel_path: str
    tokenizer_path: Path
    model_sha256: str
    tokenizer_sha256: str


def build_synthetic_model_dir(
    tmp_path: Path,
    tokenizer: Literal["wordpiece", "bpe"] = "wordpiece",
    *,
    truncation_max_length: int | None = None,
    padding: bool = False,
    bos_only: bool = False,
) -> SyntheticModelArtifacts:
    """Generate a tiny offline ONNX classifier and `tokenizer.json` inside `tmp_path`.

    Args:
        tmp_path: Base temporary directory where the synthetic model mirror is created.
        tokenizer: `"wordpiece"` (default, the output is byte-identical to earlier releases) or
            `"bpe"` (byte-level BPE `tokenizer.json` next to the same ONNX model; the three
            options below do not apply to it).
        truncation_max_length: If set, embed a truncation block with this max length in
            `tokenizer.json`.
        padding: If true, embed a padding block (`[PAD]`, id 0) in `tokenizer.json`.
        bos_only: If true, use a `[CLS]`-only template (special-token overhead 1 instead of 2).

    Returns:
        `SyntheticModelArtifacts` carrying file paths and 64-hex SHA-256 digests.
    """
    if tokenizer not in ("wordpiece", "bpe"):
        raise ValueError(f"tokenizer must be 'wordpiece' or 'bpe', got {tokenizer!r}")
    if tokenizer == "bpe" and (truncation_max_length is not None or padding or bos_only):
        raise ValueError("truncation_max_length, padding and bos_only apply to 'wordpiece' only")
    model_dir = tmp_path / "synthetic-horizon"
    onnx_dir = model_dir / "onnx"
    onnx_dir.mkdir(parents=True, exist_ok=True)

    model_rel_path = "onnx/model_quantized.onnx"
    model_path = model_dir / model_rel_path
    model_bytes = _build_synthetic_onnx_bytes()
    model_path.write_bytes(model_bytes)

    tokenizer_path = model_dir / "tokenizer.json"
    if tokenizer == "bpe":
        _build_synthetic_bpe_tokenizer(tokenizer_path)
    else:
        _build_synthetic_tokenizer(
            tokenizer_path,
            truncation_max_length=truncation_max_length,
            padding=padding,
            bos_only=bos_only,
        )

    model_sha256 = hashlib.sha256(model_bytes).hexdigest()
    tokenizer_sha256 = hashlib.sha256(tokenizer_path.read_bytes()).hexdigest()

    return SyntheticModelArtifacts(
        model_dir=model_dir,
        model_path=model_path,
        model_rel_path=model_rel_path,
        tokenizer_path=tokenizer_path,
        model_sha256=model_sha256,
        tokenizer_sha256=tokenizer_sha256,
    )
