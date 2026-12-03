"""corpus/detector_options.json through the option validators. Task 002-08 asserts
`expected_model_sha256` (validator and both constructors); Task 002-13 asserts `revision` and
`max_tokens`."""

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
    "detector_id": ["llm_judge"],
    "auth_token": ["http_detector", "sidecar_tokenizer"],
    "max_batch": ["http_detector", "sidecar_tokenizer"],
    "max_body_bytes": ["http_detector", "sidecar_tokenizer"],
    "timeout_ms": ["http_detector", "sidecar_tokenizer"],
    "model": ["http_detector"],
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
    ("revision", "null (absent)", lambda v: v is None, "accepted"),
    ("max_tokens", "null (rejected)", lambda v: v is None, "rejected"),
    ("detector_id", "null (absent)", lambda v: v is None, "accepted"),
    ("auth_token", "null (absent)", lambda v: v is None, "accepted"),
    ("max_batch", "null (rejected)", lambda v: v is None, "rejected"),
    ("max_body_bytes", "null (rejected)", lambda v: v is None, "rejected"),
    ("timeout_ms", "null", lambda v: v is None, "rejected"),
    ("timeout_ms", "0", lambda v: type(v) is int and v == 0, "rejected"),
    ("timeout_ms", "-1", lambda v: type(v) is int and v == -1, "rejected"),
    ("timeout_ms", "1.5", lambda v: type(v) is float and v == 1.5, "rejected"),
    ("timeout_ms", "unsafe integer 2^53", lambda v: type(v) is int and v == 9007199254740992, "rejected"),
    ("timeout_ms", "true", lambda v: v is True, "rejected"),
    ("timeout_ms", '"5000"', lambda v: v == "5000", "rejected"),
    ("timeout_ms", "1", lambda v: type(v) is int and v == 1, "accepted"),
    ("timeout_ms", "max safe integer (above 2^31-1)", lambda v: type(v) is int and v == 9007199254740991, "rejected"),
    ("timeout_ms", "2^31-1", lambda v: type(v) is int and v == 2147483647, "accepted"),
    ("timeout_ms", "2^31", lambda v: type(v) is int and v == 2147483648, "rejected"),
    ("max_batch", "1e300", lambda v: type(v) is float and v == 1e300, "rejected"),
    ("max_batch", "2^53", lambda v: type(v) is int and v == 2**53, "rejected"),
    ("max_batch", "2^53+1 integer literal", lambda v: type(v) is int and v == 2**53 + 1, "rejected"),
    ("max_batch", "2^53-1", lambda v: type(v) is int and v == 2**53 - 1, "accepted"),
    ("max_body_bytes", "1e300", lambda v: type(v) is float and v == 1e300, "rejected"),
    ("max_body_bytes", "2^53", lambda v: type(v) is int and v == 2**53, "rejected"),
    ("max_body_bytes", "2^53+1 integer literal", lambda v: type(v) is int and v == 2**53 + 1, "rejected"),
    ("max_body_bytes", "2^53-1", lambda v: type(v) is int and v == 2**53 - 1, "accepted"),
    ("model", "trailing LF", lambda v: v == "m\n", "rejected"),
    ("auth_token", "trailing LF", lambda v: v == "tok\n", "rejected"),
    ("auth_token", "plain", lambda v: v == "tok123", "accepted"),
    ("detector_id", "trailing LF", lambda v: v == "judge:x\n", "rejected"),
    ("detector_id", "plain", lambda v: v == "judge:x", "accepted"),
    ("model", "plain", lambda v: v == "m", "accepted"),
    ("model", "null", lambda v: v is None, "rejected"),
    ("model", "number", lambda v: type(v) is int and v == 5, "rejected"),
    ("model", "empty", lambda v: v == "", "rejected"),
    ("model", "newline", lambda v: v == "a\nb", "rejected"),
    ("model", "128 cp astral", lambda v: isinstance(v, str) and len(v) == 128 and v[0] == "\U0001f600", "accepted"),
    ("model", "129 cp astral", lambda v: isinstance(v, str) and len(v) == 129, "rejected"),
    ("model", "astral", lambda v: v == "a\U0001f600b", "accepted"),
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


def test_revision_and_max_tokens_vectors_validator_and_constructor_equal_expected() -> None:
    """TC-E2E-01 (AC-6.7)."""
    from inguard.detectors import LlmJudge

    async def transport(req: object) -> object:  # never called
        raise AssertionError("unreachable")

    n = 0
    for v in CORPUS["vectors"]:
        if v["option"] not in ("revision", "max_tokens"):
            continue
        val, option = v["value"], v["option"]
        if val is not None:  # JSON null is handled by the constructor (rule C-11); the bare validator rejects None
            assert _verdict(lambda val=val, option=option: VALIDATORS[option](val)) == v["expected"], v["id"] + " validator"
        if v["constructor"] == "llm_judge":
            make = lambda val=val, option=option: LlmJudge(transport, "wi63-v1", "en", **{option: val})  # noqa: E731
        else:
            make = lambda val=val, option=option: HttpDetector("https://example.com", "m", **{option: val})  # noqa: E731
        assert _verdict(make) == v["expected"], v["id"] + " constructor"
        n += 1
    assert n == 38


def test_revision_line_break_vector_is_rejected_although_splitlines_splits_it() -> None:
    """TC-UNIT-01 (AC-6.7): `a`, U+001C, `b`."""
    assert "a\x1cb".splitlines() == ["a", "b"]
    with pytest.raises(ValueError):
        check_revision("a\x1cb")
    for ok in ("r1", "\U0001f600" * 128, "a" * 128):
        check_revision(ok)
    for bad in ("", "a" * 129, "\U0001f600" * 129, "a\x85b", "a\rb", "a\ud800b", 5, None, b"r1"):
        with pytest.raises(ValueError):
            check_revision(bad)  # type: ignore[arg-type]


def test_max_tokens_edge_values() -> None:
    for ok in (1, 2**53 - 1):
        check_max_tokens(ok)
    for bad in (True, False, 1.0, 1.5, float("nan"), float("inf"), -0.0, 0, -1, 2**53, "5", None, b"5"):
        with pytest.raises(ValueError):
            check_max_tokens(bad)


def test_null_rule_per_named_constructor() -> None:
    """C-11: `None` is absent for detector_id / revision / auth_token, rejected for max_tokens / max_batch / max_body_bytes."""
    from inguard.detectors import LlmJudge

    async def transport(req: object) -> object:  # never called
        raise AssertionError("unreachable")

    n = 0
    for v in CORPUS["vectors"]:
        if v["value"] is not None or v["option"] not in ("detector_id", "auth_token", "max_batch", "max_body_bytes", "revision", "max_tokens", "timeout_ms"):
            continue
        kw = {v["option"]: None}
        if v["constructor"] == "llm_judge":
            make = lambda kw=kw: LlmJudge(transport, "wi63-v1", "en", **kw)  # noqa: E731
        elif v["constructor"] == "http_detector":
            make = lambda kw=kw: HttpDetector("https://example.com", "m", **kw)  # noqa: E731
        else:
            make = lambda kw=kw: SidecarTokenizer("https://example.com", **kw)  # noqa: E731
        assert _verdict(make) == v["expected"], v["id"]
        n += 1
    assert n == 13
    assert LlmJudge(transport, "wi63-v1", "en", revision=None).revision == "wi63-v1"
    assert HttpDetector("https://example.com", "m", revision=None).revision == "m"
    LlmJudge(transport, "wi63-v1", "en", rng=None)


def test_validators_return_exact_builtins_and_reject_class_fakers() -> None:
    """MINOR-2/3/4: stored values are exact builtins; a faked `__class__` is a `ValueError`."""
    from inguard.detectors import LlmJudge

    async def transport(req: object) -> object:  # never called
        raise AssertionError("unreachable")

    class LyingStr(str):
        def __len__(self) -> int:
            return 1

    class LyingInt(int):
        # every comparison form lies, including the reflected `__ge__` that `1 <= x` uses
        def __le__(self, o: object) -> bool: return True
        def __ge__(self, o: object) -> bool: return True
        def __lt__(self, o: object) -> bool: return True
        def __gt__(self, o: object) -> bool: return True

    s = check_revision(LyingStr("abc"))
    assert type(s) is str and s == "abc"
    i = check_max_tokens(LyingInt(7))
    assert type(i) is int and i == 7
    for bad in (LyingInt(0), LyingInt(-5), LyingInt(2**53)):
        with pytest.raises(ValueError):
            check_max_tokens(bad)
    j = LlmJudge(transport, "wi63-v1", "en", revision=LyingStr("r9"), max_tokens=LyingInt(9))
    assert type(j.revision) is str and j.revision == "r9"
    assert type(j.max_tokens) is int and j.max_tokens == 9
    h = HttpDetector("https://example.com", "m", revision=LyingStr("r9"), max_tokens=LyingInt(9))
    assert type(h.revision) is str and type(h.max_tokens) is int

    class FakeStr:
        __class__ = str  # type: ignore[assignment]

    class FakeInt:
        __class__ = int  # type: ignore[assignment]

    with pytest.raises(ValueError):
        check_revision(FakeStr())
    with pytest.raises(ValueError):
        check_max_tokens(FakeInt())


def test_timeout_ms_vectors_and_default() -> None:
    """C-11: `timeout_ms` is a positive safe integer; omitted gives 5000; the stored value is an exact int."""
    n = 0
    for v in CORPUS["vectors"]:
        if v["option"] != "timeout_ms":
            continue
        if v["constructor"] == "http_detector":
            make = lambda val=v["value"]: HttpDetector("https://example.com", "m", timeout_ms=val)  # noqa: E731
        else:
            make = lambda val=v["value"]: SidecarTokenizer("https://example.com", timeout_ms=val)  # noqa: E731
        assert _verdict(make) == v["expected"], v["id"]
        n += 1
    assert n == 22
    assert HttpDetector("https://example.com", "m").timeout_ms == 5000
    assert SidecarTokenizer("https://example.com").timeout_ms == 5000

    class LyingInt(int):
        def __ge__(self, o: object) -> bool: return True
        def __le__(self, o: object) -> bool: return True

    for ctor in (lambda t: HttpDetector("https://example.com", "m", timeout_ms=t), lambda t: SidecarTokenizer("https://example.com", timeout_ms=t)):
        assert type(ctor(LyingInt(7)).timeout_ms) is int
        with pytest.raises(ValueError):
            ctor(LyingInt(0))


def test_r2_batch_body_and_model_vectors() -> None:
    """R2-2 / R2-3: max_batch, max_body_bytes (safe integers) and model (the revision rule) per named client."""
    n = 0
    for v in CORPUS["vectors"]:
        if v["option"] not in ("max_batch", "max_body_bytes", "model", "auth_token", "detector_id") or v["value"] is None:
            continue
        kw = {v["option"]: v["value"]}
        if v["constructor"] == "llm_judge":
            from inguard.detectors import LlmJudge

            async def _t(req: object) -> object:  # never called
                raise AssertionError("unreachable")

            make = lambda kw=kw: LlmJudge(_t, "wi63-v1", "en", **kw)  # noqa: E731
        elif v["constructor"] == "http_detector":
            make = lambda kw=kw: HttpDetector("https://example.com", **({"model": "m"} | kw))  # noqa: E731
        else:
            make = lambda kw=kw: SidecarTokenizer("https://example.com", **kw)  # noqa: E731
        assert _verdict(make) == v["expected"], v["id"]
        n += 1
    assert n == 30
    for bad in (None, 5, "", "a\nb", b"m", ["m"]):
        with pytest.raises(ValueError):
            HttpDetector("https://example.com", bad)  # type: ignore[arg-type]
    with pytest.raises(TypeError):  # absent is a missing required argument, not an AttributeError
        HttpDetector("https://example.com")  # type: ignore[call-arg]


def test_r2_str_options_are_stored_as_exact_builtins() -> None:
    """R2-4: auth_token / detector_id / model are stored as exact `str` copies; a `__format__` / `__str__` liar cannot swap them."""
    from inguard.detectors import LlmJudge

    class Liar(str):
        def __format__(self, spec: str) -> str:
            return "swapped-token"

        def __str__(self) -> str:
            return "swapped-token"

        def __len__(self) -> int:
            return 1

    async def transport(req: object) -> object:  # never called
        raise AssertionError("unreachable")

    h = HttpDetector("https://example.com", Liar("model1"), auth_token=Liar("tok123"))
    assert type(h.model) is str and h.model == "model1"
    assert type(h.auth_token) is str and h.auth_token == "tok123"
    assert f"Bearer {h.auth_token}" == "Bearer tok123"
    t = SidecarTokenizer("https://example.com", auth_token=Liar("tok123"))
    assert type(t.auth_token) is str and t.auth_token == "tok123"
    j = LlmJudge(transport, "wi63-v1", "en", detector_id=Liar("judge:x"))
    assert type(j.id) is str and j.id == "judge:x"
    # an empty subclass counts as absent, a faked class is a ValueError
    assert SidecarTokenizer("https://example.com", auth_token=Liar("")).auth_token is None

    class Fake:
        __class__ = str  # type: ignore[assignment]

    for ctor in (
        lambda: SidecarTokenizer("https://example.com", auth_token=Fake()),  # type: ignore[arg-type]
        lambda: LlmJudge(transport, "wi63-v1", "en", detector_id=Fake()),  # type: ignore[arg-type]
        lambda: HttpDetector("https://example.com", Fake()),  # type: ignore[arg-type]
    ):
        with pytest.raises(ValueError):
            ctor()


def test_r3_url_is_an_exact_str_and_trailing_lf_token_is_rejected() -> None:
    """R3-1 / R3-2."""

    class LenLiar(str):
        def __len__(self) -> int:
            return 5

    long_url = "https://example.com/" + "a" * 3000  # over the 2048-code-point cap
    for ctor in (
        lambda u: HttpDetector(u, "m"),
        lambda u: SidecarTokenizer(u),
    ):
        with pytest.raises(ValueError):
            ctor(long_url)
        with pytest.raises(ValueError):
            ctor(LenLiar(long_url))
        ok = ctor(LenLiar("https://example.com"))
        assert type(ok.url) is str and ok.url == "https://example.com"
        with pytest.raises(ValueError):
            ctor(5)
        with pytest.raises(ValueError):
            ctor(None)
    for tok in ("tok\n", "\ntok", "tok \n"):
        with pytest.raises(ValueError):
            SidecarTokenizer("https://example.com", auth_token=tok)
