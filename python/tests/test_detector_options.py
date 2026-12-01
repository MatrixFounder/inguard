"""corpus/detector_options.json through the option validators. Task 002-08 asserts
`expected_model_sha256` (validator and both constructors); `revision` and `max_tokens` stay at the
stub stage until Task 002-13."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from inguard.detectors import HttpDetector, SidecarTokenizer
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
    "allow_insecure_http": ["http_detector", "sidecar_tokenizer"],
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
    ("expected_model_sha256", "JSON null (absent)", lambda v: v is None, "accepted"),
]  # fmt: skip
# constructor-only vectors: (option, label, predicate on the whole vector, expected)
CTOR_ONLY = [
    ("allow_insecure_http", "null + https", lambda v: v["value"] is None and v["url"] == "https://example.com", "accepted"),
    ("allow_insecure_http", "null + remote http", lambda v: v["value"] is None and v["url"] == "http://10.0.0.5", "rejected"),
]  # fmt: skip


def test_corpus_holds_every_required_form_once_per_constructor() -> None:
    """TC-UNIT-01."""
    assert list(CORPUS) == ["vectors"]
    vectors = CORPUS["vectors"]
    ids = [v["id"] for v in vectors]
    assert len(set(ids)) == len(ids)
    for v in vectors:
        # `url` is present exactly on the constructor-only `allow_insecure_http` vectors
        keys = ["constructor", "expected", "id", "option", "value"]
        assert sorted(v) == (sorted([*keys, "url"]) if v["option"] == "allow_insecure_http" else keys), v["id"]
        assert v["constructor"] in ("llm_judge", "http_detector", "sidecar_tokenizer")
        assert v["option"] in CONSTRUCTORS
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
    for option, label, vpred, expected in CTOR_ONLY:
        for ctor in CONSTRUCTORS[option]:
            n = sum(
                1
                for v in vectors
                if v["option"] == option and v["constructor"] == ctor and vpred(v) and v["expected"] == expected
            )
            assert n == 1, f"{ctor}/{option}/{label} present {n} times"
            total += 1
    assert len(vectors) == total


def _verdict(fn: object) -> str:
    try:
        fn()  # type: ignore[operator]
    except ValueError:
        return "rejected"
    return "accepted"


def test_expected_model_sha256_vectors_validator_and_constructor_equal_expected() -> None:
    """TC-UNIT-02."""
    n = 0
    for v in CORPUS["vectors"]:
        if v["option"] != "expected_model_sha256":
            continue
        val = v["value"]
        assert _verdict(lambda val=val: check_expected_model_sha256(val)) == v["expected"], v["id"]
        if v["constructor"] == "http_detector":
            make = lambda val=val: HttpDetector("https://example.com", "m", expected_model_sha256=val)  # noqa: E731
        else:
            make = lambda val=val: SidecarTokenizer("https://example.com", expected_model_sha256=val)  # noqa: E731
        assert _verdict(make) == v["expected"], v["id"]
        n += 1
    assert n == 16
    check_expected_model_sha256(None)
    for bad in ("", True, 0, b"a" * 64, [], HEX.upper(), HEX + "\n", "\n" + HEX):
        with pytest.raises(ValueError):
            check_expected_model_sha256(bad)


def test_null_allow_insecure_http_means_absent() -> None:
    """JSON null is Python None: https allowed, remote http is S10."""
    n = 0
    for v in CORPUS["vectors"]:
        if v["option"] != "allow_insecure_http":
            continue
        url, val = v["url"], v["value"]
        if v["constructor"] == "http_detector":
            make = lambda url=url, val=val: HttpDetector(url, "m", allow_insecure_http=val)  # noqa: E731
        else:
            make = lambda url=url, val=val: SidecarTokenizer(url, allow_insecure_http=val)  # noqa: E731
        assert _verdict(make) == v["expected"], v["id"]
        n += 1
    assert n == 4


def test_stub_stage_revision_and_max_tokens_accept_every_vector() -> None:
    """TC-E2E-02 (until Task 002-13)."""
    for v in CORPUS["vectors"]:
        if v["option"] in ("revision", "max_tokens"):
            VALIDATORS[v["option"]](v["value"])  # must not raise at the stub stage
