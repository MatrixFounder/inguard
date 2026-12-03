"""Task 002-08: corpus/detector_urls.json through the loopback classifier and both client
constructors; every vector must yield `expected` (rule C-10)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from inguard._loopback import classify_detector_url, is_loopback_bind_host, parser_host_is_loopback
from inguard.detectors import HttpDetector, SidecarTokenizer

CORPUS = json.loads((Path(__file__).resolve().parents[2] / "corpus" / "detector_urls.json").read_text("utf-8"))

# (url, allow_insecure_http, expected) per amended rule C-10 (S1..S10, step 4/5 host forms).
# Written independently of the corpus so a flipped corpus `expected` fails.
REQUIRED_URLS = [
    ("http://localhost", False, "allowed"),
    ("http://LOCALHOST:8080", False, "allowed"),
    ("http://127.0.0.1:8080", False, "allowed"),
    ("http://127.255.0.1", False, "allowed"),
    ("http://[::1]:8080", False, "allowed"),
    ("http://[0:0:0:0:0:0:0:1]", False, "allowed"),
    ("HTTPS://Localhost", False, "allowed"),
    ("http://127.1", False, "rejected"),
    ("http://0x7f.0.0.1", False, "rejected"),
    ("http://2130706433", False, "rejected"),
    ("http://0177.0.0.1", False, "rejected"),
    ("http://localhost.", False, "rejected"),
    ("http://[::ffff:127.0.0.1]", False, "rejected"),
    ("http://0.0.0.0", False, "rejected"),
    ("http://127.0.0.1.evil.com", False, "rejected"),
    ("http://127.0.0.256", False, "rejected"),
    ("http://127.0.0.01", False, "rejected"),
    ("http://10.0.0.5", False, "rejected"),
    ("HTTP://10.0.0.5", False, "rejected"),
    ("https://example.com", False, "allowed"),
    ("ftp://127.0.0.1", False, "rejected"),
    ("http://user@127.0.0.1", False, "rejected"),
    ("http://127.0.0.1\\x", False, "rejected"),
    ("http://[::1", False, "rejected"),
    ("https:example.com", False, "rejected"),
    ("https:/example.com", False, "rejected"),
    ("http://127.0.0.1/\t", False, "rejected"),
    ("https://example.com\t", False, "rejected"),
    ("https://example.com\n", False, "rejected"),
    ("http://LOCALHOST/\t", False, "rejected"),
    ("https://example.com/\u3000", False, "rejected"),
    ("https://example.com/\u00a0", False, "rejected"),
    ("https://example.com/\u007f", False, "rejected"),
    ("https://example.com/\ufeff", False, "rejected"),
    ("https://example.com/\ud800", False, "rejected"),
    ("https://", False, "rejected"),
    ("https://:8080", False, "rejected"),
    ("https://exa mple.com", False, "rejected"),
    ("https://exa!mple.com", False, "rejected"),
    ("https://ex\u00e4mple.com", False, "rejected"),
    ("https://[::1%25eth0]", False, "rejected"),
    ("https://[::g]", False, "rejected"),
    ("http://127.0.0.1:99999", False, "rejected"),
    ("http://127.0.0.1:", False, "rejected"),
    ("http://127.0.0.1:0", False, "rejected"),
    ("http://127.0.0.1:080", False, "rejected"),
    ("https://example.com:65536", False, "rejected"),
    ("https://example.com:80a", False, "rejected"),
    ("http://127.0.0.1:65535", False, "allowed"),
    ("https://[::1]:", False, "rejected"),
    ("http://10.0.0.5", True, "allowed"),
    ("ftp://10.0.0.5", True, "rejected"),
    ("http://u@10.0.0.5", True, "rejected"),
    ("http://10.0.0.5\\x", True, "rejected"),
    ("http://[::1", True, "rejected"),
    ("https://u@example.com", False, "rejected"),
    ("https://example.com", "false", "rejected"),
    ("https://example.com", 1, "rejected"),
    ("http://10.0.0.5", "false", "rejected"),
    ("http://10.0.0.5", 1, "rejected"),
    ("http://10.0.0.5", None, "rejected"),
    ("https://example.com", None, "allowed"),
    ("https://10.0.0.5", False, "allowed"),
    ("https://[2001:db8::1]", False, "allowed"),
    ("http://LOCALHOST/x", False, "allowed"),
    ("HTTP://10.0.0.5", True, "allowed"),
    ("ftp://example.com", False, "rejected"),
    ("https://user@example.com", False, "rejected"),
    ("https://example.com/\\x", False, "rejected"),
    ("https://exa%20mple.com", False, "rejected"),
    ("https://127.0.0.01", False, "rejected"),
    ("https://127.0.0.256", False, "rejected"),
    ("https://0177.0.0.1", False, "rejected"),
    ("https://1.2.3.4.5", False, "rejected"),
    ("https://999999999999", False, "rejected"),
    ("https://1.2.3.0x100", False, "rejected"),
    ("https://xn--ls8h", False, "rejected"),
    ("https://xn--a", False, "rejected"),
    ("https://XN--A", False, "rejected"),
    ("https://example.com.", False, "rejected"),
    ("https://a..b", False, "rejected"),
    ("https://[::1", False, "rejected"),
    ("http://127.0.0.01", True, "rejected"),
    ("http://127.0.0.1:65536", False, "rejected"),
    ("http://127.0.0.1:80a", False, "rejected"),
    ("https://[1::2::3]", False, "rejected"),
    ("http://10.0.0.5", "true", "rejected"),
    ("http://127.0.0.1/" + "a" * 2031, False, "allowed"),
    ("http://127.0.0.1/" + "a" * 2032, False, "rejected"),
    ("http://127.0.0.1/" + "a" * 2030 + "\U0001f600", False, "allowed"),
    ("http://127.0.0.1/" + "a" * 2031 + "\U0001f600", False, "rejected"),
    ("http://127.0.0.1/" + "a" * 65520, False, "rejected"),
    ("https://example.com/\U0001f4a9", False, "allowed"),
    ("http://[0::1]", False, "rejected"),
    ("http://[::0:1]", False, "rejected"),
    ("http://[0000::1]", False, "rejected"),
    ("https://example.com#x", False, "allowed"),
    ("https://example.com?x", False, "allowed"),
    ("httpsx://example.com", False, "rejected"),
    ("httpx://example.com", False, "rejected")

]  # fmt: skip
REQUIRED_HOSTS = [
    ("localhost", "loopback"),
    ("LOCALHOST", "loopback"),
    ("127.0.0.1", "loopback"),
    ("127.255.255.254", "loopback"),
    ("::1", "loopback"),
    ("0:0:0:0:0:0:0:1", "loopback"),
    ("[::1]", "non-loopback"),
    ("0.0.0.0", "non-loopback"),
    ("::", "non-loopback"),
    ("127.1", "non-loopback"),
    ("localhost.", "non-loopback"),
    ("", "non-loopback"),
    ("0x7f.0.0.1", "non-loopback"),
    ("2130706433", "non-loopback"),
    ("0177.0.0.1", "non-loopback"),
    ("::ffff:127.0.0.1", "non-loopback"),
    ("127.0.0.1.evil.com", "non-loopback"),
    ("[0:0:0:0:0:0:0:1]", "non-loopback"),
    ("127.0.0.256", "non-loopback"),
    ("127.0.0.01", "non-loopback")

]  # fmt: skip


def _same(a: object, b: object) -> bool:
    return type(a) is type(b) and a == b


def test_corpus_holds_every_required_form_once() -> None:
    """TC-UNIT-01."""
    assert sorted(CORPUS) == ["hosts", "urls"]
    ids = [v["id"] for v in CORPUS["urls"] + CORPUS["hosts"]]
    assert len(set(ids)) == len(ids)
    for v in CORPUS["urls"]:
        assert sorted(v) == ["allow_insecure_http", "expected", "id", "url"]
        assert v["expected"] in ("allowed", "rejected")
        assert v["allow_insecure_http"] is None or isinstance(v["allow_insecure_http"], (bool, str, int))
    for v in CORPUS["hosts"]:
        assert sorted(v) == ["expected", "host", "id"]
        assert v["expected"] in ("loopback", "non-loopback")
    assert len(CORPUS["urls"]) == len(REQUIRED_URLS)
    for url, opt_in, expected in REQUIRED_URLS:
        hits = [v for v in CORPUS["urls"] if v["url"] == url and _same(v["allow_insecure_http"], opt_in)]
        assert len(hits) == 1, f"url form {url!r} opt-in={opt_in!r} present {len(hits)} times"
        assert hits[0]["expected"] == expected, f"expected of {hits[0]['id']}"
    assert len(CORPUS["hosts"]) == len(REQUIRED_HOSTS)
    for host, expected in REQUIRED_HOSTS:
        hits = [v for v in CORPUS["hosts"] if v["host"] == host]
        assert len(hits) == 1, f"host form {host!r} present {len(hits)} times"
        assert hits[0]["expected"] == expected, f"expected of {hits[0]['id']}"


def _build(make: object) -> str:
    try:
        make()  # type: ignore[operator]
    except ValueError:
        return "rejected"
    return "allowed"


def test_every_url_vector_yields_expected_through_classifier_and_both_clients() -> None:
    """TC-E2E-01."""
    for v in CORPUS["urls"]:
        opt, url = v["allow_insecure_http"], v["url"]
        assert classify_detector_url(url, allow_insecure_http=opt) == v["expected"], v["id"]
        assert _build(lambda: SidecarTokenizer(url, allow_insecure_http=opt)) == v["expected"], v["id"]
        assert _build(lambda: HttpDetector(url, "m", allow_insecure_http=opt)) == v["expected"], v["id"]
    for v in CORPUS["hosts"]:
        got = "loopback" if is_loopback_bind_host(v["host"]) else "non-loopback"
        assert got == v["expected"], v["id"]


def test_bind_guard_agrees_with_every_host_vector() -> None:
    """AC-3.8 (host section): `check_bind_guard` with no token and the opt-in off."""
    from inguard.sidecar.__main__ import check_bind_guard

    for v in CORPUS["hosts"]:
        want = None if v["expected"] == "loopback" else "auth_token_required"
        assert check_bind_guard(v["host"], "", False) == want, v["id"]


def test_opt_in_waives_only_remote_http_and_must_be_boolean() -> None:
    """TC-UNIT-01."""

    def c(url: str, o: object) -> str:
        return classify_detector_url(url, allow_insecure_http=o)

    assert c("http://10.0.0.5", True) == "allowed"
    assert c("http://10.0.0.5", False) == "rejected"
    assert c("http://10.0.0.5", None) == "rejected"
    for bad in ("true", "false", 1, 0, 1.0, {}, []):
        assert c("http://10.0.0.5", bad) == "rejected", bad
        assert c("https://example.com", bad) == "rejected", bad
    for url in (
        "ftp://10.0.0.5",
        "http://u@10.0.0.5",
        "http://10.0.0.5\\x",
        "http://10.0.0.5/\t",
        "http://127.0.0.01",
        "http://10.0.0.5:0",
        "http://[1::2::3]",
        "http://[::1",
        "http://xn--a",
        "http://a..b",
    ):
        assert c(url, True) == "rejected", url
    with pytest.raises(ValueError):
        SidecarTokenizer("http://10.0.0.5", allow_insecure_http="true")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        HttpDetector("http://10.0.0.5", "m", allow_insecure_http=1)  # type: ignore[arg-type]
    SidecarTokenizer("http://10.0.0.5", allow_insecure_http=True)


def test_s7_punycode_label_valid_in_idna2008_is_still_a_defect() -> None:
    """S7: no parser decides punycode."""
    for o in (False, True):
        assert classify_detector_url("https://xn--bcher-kva.example", allow_insecure_http=o) == "rejected"
        assert classify_detector_url("https://www.XN--BCHER-KVA.example/x", allow_insecure_http=o) == "rejected"
    assert classify_detector_url("https://a-xn--b.example", allow_insecure_http=False) == "allowed"


def test_s11_length_bound_counts_code_points_and_runs_first() -> None:
    """S11."""
    from inguard._loopback import MAX_DETECTOR_URL_CODE_POINTS

    def c(u: str) -> str:
        return classify_detector_url(u, allow_insecure_http=False)

    p = "http://127.0.0.1/"
    assert MAX_DETECTOR_URL_CODE_POINTS == 2048
    assert c(p + "a" * 2031) == "allowed"
    assert c(p + "a" * 2032) == "rejected"
    assert c(p + "a" * 2030 + "\U0001f600") == "allowed"
    assert c(p + "a" * 2031 + "\U0001f600") == "rejected"
    assert c("x" * 100000) == "rejected"
    with pytest.raises(ValueError):
        SidecarTokenizer(p + "a" * 2032)
    with pytest.raises(ValueError):
        HttpDetector(p + "a" * 65520, "m")


def test_step7_call_site_a_disagreeing_parser_makes_raw_loopback_non_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    """m-6: the parser result is consulted at the call site."""
    import httpx

    real = httpx.URL

    def c(u: str, o: object = False) -> str:
        return classify_detector_url(u, allow_insecure_http=o)

    assert c("http://127.0.0.1:8080") == "allowed"

    class Disagree:
        def __init__(self, url: str) -> None:
            self.host = "example.com"

    monkeypatch.setattr(httpx, "URL", Disagree)
    assert c("http://127.0.0.1:8080") == "rejected"
    assert c("http://localhost") == "rejected"
    assert c("http://[::1]") == "rejected"
    assert c("http://127.0.0.1:8080", True) == "allowed"
    assert c("https://example.com") == "allowed"
    monkeypatch.setattr(httpx, "URL", real)
    assert c("http://127.0.0.1:8080") == "allowed"


def test_plain_urls_construct_unchanged() -> None:
    """TC-UNIT-03."""
    for url in ("https://example.com", "http://127.0.0.1:8080"):
        SidecarTokenizer(url)
        HttpDetector(url, "m")


def test_parser_agreement_is_an_internal_function_of_the_parser_host() -> None:
    """TC-UNIT-04."""
    for h in ("127.0.0.1.evil.com", "::ffff:7f00:1", "example.com", "10.0.0.5", "::2", "127.0.0.1.", ""):
        assert parser_host_is_loopback(h) is False, h
    for h in ("localhost", "LOCALHOST", "127.0.0.1", "127.255.255.254", "::1", "0:0:0:0:0:0:0:1"):
        assert parser_host_is_loopback(h) is True, h


def test_constructors_accept_new_options_keyword_only_and_read_only() -> None:
    """TC-UNIT-02: options exist, are keyword-only, and cannot be reassigned after construction."""
    sha = "a" * 64
    t = SidecarTokenizer("http://localhost:1", allow_insecure_http=True, expected_model_sha256=sha)
    d = HttpDetector("http://localhost:1", "m", allow_insecure_http=True, expected_model_sha256=sha)
    for c in (t, d):
        assert c.allow_insecure_http is True
        assert c.expected_model_sha256 == sha
        with pytest.raises(AttributeError):
            c.allow_insecure_http = False  # type: ignore[misc]
        with pytest.raises(AttributeError):
            c.expected_model_sha256 = None  # type: ignore[misc]
    for cls in (SidecarTokenizer, HttpDetector):
        params = inspect.signature(cls.__init__).parameters
        for name in ("allow_insecure_http", "expected_model_sha256"):
            assert params[name].kind is inspect.Parameter.KEYWORD_ONLY, f"{cls.__name__}.{name}"
    with pytest.raises(TypeError):
        SidecarTokenizer("http://localhost:1", bogus=True)  # type: ignore[call-arg]
