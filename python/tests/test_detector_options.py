"""Task 002-03 (stub stage): corpus/detector_options.json through the option validators.
Tasks 002-08 and 002-13 flip the assertions from the stub values to `expected`."""

from __future__ import annotations

import json
from pathlib import Path

from inguard.detectors._options import check_expected_model_sha256, check_max_tokens, check_revision

CORPUS = json.loads((Path(__file__).resolve().parents[2] / "corpus" / "detector_options.json").read_text("utf-8"))
VALIDATORS = {
    "revision": check_revision,
    "max_tokens": check_max_tokens,
    "expected_model_sha256": check_expected_model_sha256,
}
CONSTRUCTORS = {
    "revision": ["llm_judge", "http_detector"],
    "max_tokens": ["llm_judge", "http_detector"],
    "expected_model_sha256": ["http_detector", "sidecar_tokenizer"],
}
HEX = "0123456789abcdef" * 4
_BAD = ("\n", "\u2028", "\u001c", "\u200b")


def _plain(v: object) -> bool:
    return isinstance(v, str) and not any(c in v for c in _BAD)


# (option, label, predicate on value, expected)
FORMS = [
    ("revision", "plain", lambda v: v == "r1", "accepted"),
    ("revision", "128 cp astral", lambda v: _plain(v) and len(v) == 128 and any(ord(c) > 0xFFFF for c in v), "accepted"),
    ("revision", "empty", lambda v: v == "", "rejected"),
    ("revision", "129 cp", lambda v: _plain(v) and len(v) == 129, "rejected"),
    ("revision", "U+2028", lambda v: v == "a\u2028b", "rejected"),
    ("revision", "U+001C", lambda v: v == "a\u001cb", "rejected"),
    ("revision", "LF", lambda v: v == "a\nb", "rejected"),
    ("revision", "U+200B", lambda v: v == "a\u200bb", "rejected"),
    ("revision", "trailing LF", lambda v: v == "r1\n", "rejected"),
    ("max_tokens", "1024", lambda v: type(v) is int and v == 1024, "accepted"),
    ("max_tokens", "max safe integer", lambda v: type(v) is int and v == 9007199254740991, "accepted"),
    ("max_tokens", "0", lambda v: type(v) is int and v == 0, "rejected"),
    ("max_tokens", "-1", lambda v: type(v) is int and v == -1, "rejected"),
    ("max_tokens", "1.5", lambda v: type(v) is float and v == 1.5, "rejected"),
    ("max_tokens", "true", lambda v: v is True, "rejected"),
    ("max_tokens", '"5"', lambda v: v == "5", "rejected"),
    ("max_tokens", "unsafe integer 2^53", lambda v: type(v) is int and v == 9007199254740992, "rejected"),
    ("expected_model_sha256", "lowercase 64", lambda v: v == HEX, "accepted"),
    ("expected_model_sha256", "uppercase 64", lambda v: v == HEX.upper(), "rejected"),
    ("expected_model_sha256", "leading space", lambda v: v == " " + HEX, "rejected"),
    ("expected_model_sha256", "63 hex", lambda v: v == HEX[:63], "rejected"),
    ("expected_model_sha256", "number 123", lambda v: type(v) is int and v == 123, "rejected"),
    ("expected_model_sha256", "trailing LF", lambda v: v == HEX + "\n", "rejected"),
    ("expected_model_sha256", "65 hex", lambda v: v == HEX + "0", "rejected"),
]  # fmt: skip


def test_corpus_holds_every_required_form_once_per_constructor() -> None:
    """TC-UNIT-01."""
    assert list(CORPUS) == ["vectors"]
    vectors = CORPUS["vectors"]
    ids = [v["id"] for v in vectors]
    assert len(set(ids)) == len(ids)
    for v in vectors:
        assert sorted(v) == ["constructor", "expected", "id", "option", "value"]
        assert v["constructor"] in ("llm_judge", "http_detector", "sidecar_tokenizer")
        assert v["option"] in VALIDATORS
        assert v["expected"] in ("accepted", "rejected")
        assert v["constructor"] in CONSTRUCTORS[v["option"]], v["id"]
    total = 0
    for option, label, pred, expected in FORMS:
        for ctor in CONSTRUCTORS[option]:
            n = sum(
                1
                for v in vectors
                if v["option"] == option and v["constructor"] == ctor and pred(v["value"]) and v["expected"] == expected
            )
            assert n == 1, f"{ctor}/{option}/{label} present {n} times"
            total += 1
    assert len(vectors) == total


def test_stub_stage_every_vector_is_accepted() -> None:
    """TC-E2E-02."""
    for v in CORPUS["vectors"]:
        VALIDATORS[v["option"]](v["value"])  # must not raise at the stub stage
