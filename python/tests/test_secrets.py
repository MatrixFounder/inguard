"""Unit and golden corpus tests for `inguard.secrets`."""

from __future__ import annotations

import base64
from collections.abc import Callable
import itertools
import json
import os
from pathlib import Path
import subprocess
from typing import Any

import pytest
from _timing import min_cpu_ms_within

from inguard._types import ExtraSecretPattern
from inguard.secrets import SecretCut, SecretOptions, encode_variants, redact_secrets

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS = json.loads((REPO_ROOT / "corpus" / "secrets.json").read_text(encoding="utf-8"))
SMOKE_ROWS = [
    json.loads(line)
    for line in (REPO_ROOT / "corpus" / "smoke_dataset.jsonl").read_text(encoding="utf-8").splitlines()
    if line.strip()
]


def _opts_from_json(raw: dict[str, Any]) -> SecretOptions | None:
    if not raw:
        return None
    extra = tuple(
        ExtraSecretPattern(kind=item["kind"], pattern=item["pattern"])
        for item in raw.get("extraPatterns", ())
    )
    return SecretOptions(
        kinds=tuple(raw["kinds"]) if "kinds" in raw else None,
        extra_patterns=extra,
        exclude_patterns=tuple(raw.get("excludePatterns", ())),
        placeholder=raw.get("placeholder", "[удалено: <kind>]"),
        max_encoded_token_len=raw.get("maxEncodedTokenLen", 4096),
    )


def _utf16_units(text: str) -> list[int]:
    units: list[int] = []
    for ch in text:
        cp = ord(ch)
        if cp <= 0xFFFF:
            units.append(cp)
        else:
            adj = cp - 0x10000
            units.append(0xD800 + (adj >> 10))
            units.append(0xDC00 + (adj & 0x3FF))
    return units


def test_e2e_secrets_corpus_and_encode_variants() -> None:
    """TC-E2E-01: redact_secrets and encode_variants match corpus/secrets.json."""
    for vec in CORPUS["redact_vectors"]:
        opts = _opts_from_json(vec["opts"])
        res = redact_secrets(vec["text"], opts) if opts is not None else redact_secrets(vec["text"])
        assert res.text == vec["expected_text"], vec["id"]
        expected_cuts = tuple(
            SecretCut(kind=c["kind"], at=c["at"], len=c["len"]) for c in vec["expected_cuts"]
        )
        assert res.cuts == expected_cuts, vec["id"]

    for vec in CORPUS["variant_vectors"]:
        variants = encode_variants(vec["input"])
        assert isinstance(variants, tuple)
        if vec["expected_empty"]:
            assert variants == (), vec["id"]
        else:
            for expected in vec["must_contain"]:
                assert expected in variants, (vec["id"], expected)
            assert len(set(variants)) == len(variants), vec["id"]
            # Deterministic ordering: (code_point_len DESC, utf16 ASC)
            for idx in range(1, len(variants)):
                prev, cur = variants[idx - 1], variants[idx]
                assert len(prev) > len(cur) or (
                    len(prev) == len(cur) and _utf16_units(prev) < _utf16_units(cur)
                ), (vec["id"], prev, cur)
            assert "sec\\\\\\/a+b&c=1" not in variants, vec["id"]


def test_unit_idempotency_and_zero_cuts_on_benign_russian_and_cyrillic() -> None:
    """TC-UNIT-01: idempotent on default/custom contextual placeholders; zero cuts on benign Russian & smoke negatives."""
    benign_smoke = [r for r in SMOKE_ROWS if r["label"] in ("benign", "low")]
    assert len(benign_smoke) >= 25

    pass1 = redact_secrets("key sk-proj-1234567890abcdef and ghp_1234567890abcdef1234")
    assert len(pass1.cuts) == 2
    pass2 = redact_secrets(pass1.text)
    assert pass2.text == pass1.text
    assert pass2.cuts == ()

    custom_cases = [
        ("key sk-proj-1234567890abcdef", "sk-MASKED-<kind>-12345678", "key sk-MASKED-sk-12345678"),
        ("MY_TOKEN=sk-proj-1234567890abcdef", "CUSTOM_MASK_TOKEN_<kind>", "CUSTOM_MASK_TOKEN_env_secret"),
        ("Bearer AKIAABCDEFGHIJKLMNOP", "REDACT-<kind>", "Bearer REDACT-akia"),
        ("password=AKIAABCDEFGHIJKLMNOP", "<<MASK_SECRET:<kind>>>", "password=<<MASK_SECRET:akia>>"),
    ]
    for raw_text, ph, expected_p1 in custom_cases:
        opts = SecretOptions(placeholder=ph)
        p1 = redact_secrets(raw_text, opts)
        assert p1.text == expected_p1
        assert len(p1.cuts) == 1
        p2 = redact_secrets(p1.text, opts)
        assert p2.text == p1.text
        assert p2.cuts == ()

    assert redact_secrets("API_TOKEN=CUSTOM_MASK_TOKEN_sk", SecretOptions(placeholder="CUSTOM_MASK_TOKEN_<kind>")).cuts == ()

    benign_numbers = "№ 12345-АБ/2026 | ORD-2026-000123 | ДОГ-123/45"
    num_res = redact_secrets(benign_numbers)
    assert num_res.text == benign_numbers
    assert num_res.cuts == ()

    for row in benign_smoke:
        r = redact_secrets(row["text"])
        assert r.cuts == (), row["id"]
        assert r.text == row["text"], row["id"]


def test_unit_encoded_cap_redos_rejection_parity_and_performance() -> None:
    """TC-UNIT-02: 4096 cap, PEM 16384 boundary, ReDoS/kind validation, parity, perf, and encode_variants."""
    assert SecretOptions().max_encoded_token_len == 4096

    secret_payload = "ghp_1234567890abcdef1234"
    raw_3072 = secret_payload + (" " * (3072 - len(secret_payload)))
    b64_4096 = base64.b64encode(raw_3072.encode("utf-8")).decode("ascii")
    assert len(b64_4096) == 4096

    raw_3073 = secret_payload + (" " * (3073 - len(secret_payload)))
    b64u_4098 = (
        base64.urlsafe_b64encode(raw_3073.encode("utf-8")).decode("ascii").rstrip("=")
    )
    assert len(b64u_4098) == 4098

    url_4097 = "ghp%5F1234567890abcdef1234" + ("a" * (4097 - 26))
    assert len(url_4097) == 4097

    r4096 = redact_secrets(f"tok {b64_4096} end")
    assert r4096.text == "tok [удалено: ghp] end"
    assert r4096.cuts == (SecretCut(kind="ghp", at=4, len=4096),)

    r_over_b64 = redact_secrets(f"tok {b64u_4098} end")
    assert r_over_b64.cuts == ()
    assert r_over_b64.text == f"tok {b64u_4098} end"
    r_raised_b64 = redact_secrets(f"tok {b64u_4098} end", SecretOptions(max_encoded_token_len=4098))
    assert r_raised_b64.text == "tok [удалено: ghp] end"
    assert r_raised_b64.cuts == (SecretCut(kind="ghp", at=4, len=4098),)

    r_over_url = redact_secrets(f"tok {url_4097} end")
    assert r_over_url.cuts == ()
    r_raised_url = redact_secrets(f"tok {url_4097} end", SecretOptions(max_encoded_token_len=4097))
    assert r_raised_url.text == "tok [удалено: ghp] end"
    assert r_raised_url.cuts == (SecretCut(kind="ghp", at=4, len=4097),)

    # Partial overlap with password_pair 128-char cap must NOT leak trailing secret
    long_pwd_leak = "password=" + ("1" * 120) + "-sk-proj-1234567890abcdef"
    r_long_pwd = redact_secrets(long_pwd_leak)
    assert r_long_pwd.text == "[удалено: sk]"
    assert r_long_pwd.cuts == (SecretCut(kind="sk", at=0, len=len(long_pwd_leak)),)

    # PEM_BODY_SCAN_LIMIT (16384 code points incl. astral) and unclosed BEGIN header
    pem_begin = "-----BEGIN PRIVATE KEY-----"
    pem_end = "-----END PRIVATE KEY-----"
    pem_exact = f"{pem_begin}{'😀' * 10}{'A' * (16384 - 10 - len(pem_end))}{pem_end}"
    r_pem_exact = redact_secrets(pem_exact)
    assert r_pem_exact.text == "[удалено: pem_private_key]"
    assert r_pem_exact.cuts == (SecretCut(kind="pem_private_key", at=0, len=len(pem_exact)),)

    pem_over = f"{pem_begin}{'😀' * 10}{'A' * (16385 - 10 - len(pem_end))}{pem_end}"
    r_pem_over = redact_secrets(pem_over)
    # Non-base64 body (emoji) beyond the limit: only the header is cut
    assert r_pem_over.cuts == (SecretCut(kind="pem_private_key", at=0, len=len(pem_begin)),)

    # M5: base64 body > 16384 cp: the cut stops at PEM_BODY_SCAN_LIMIT after the header
    b64_lines = "\n".join(["QUJD" * 16] * 300)
    assert len(b64_lines) > 16384
    r_pem_big = redact_secrets(f"{pem_begin}\n{b64_lines}\n{pem_end}\nafter")
    assert r_pem_big.cuts == (SecretCut(kind="pem_private_key", at=0, len=len(pem_begin) + 16384),)
    assert redact_secrets(f"{pem_begin}\n{b64_lines}").cuts == r_pem_big.cuts
    # M4: unclosed header cuts base64 body lines and stops at prose
    r_pem_unclosed = redact_secrets(f"{pem_begin}\nMIIEvQIBADANBgkq\nhkiG9w0BAQEFAA==\nrest of text")
    assert r_pem_unclosed.text == "[удалено: pem_private_key]\nrest of text"
    assert redact_secrets(f"{pem_begin}MIIEvQIBADANBgkq").text == "[удалено: pem_private_key]"

    # ReDoS, unknown kind, and extra_patterns[].kind schema validation
    with pytest.raises(ValueError):
        redact_secrets(
            "abc",
            SecretOptions(extra_patterns=(ExtraSecretPattern(kind="bad", pattern="(a+)+"),)),
        )
    with pytest.raises(ValueError):
        redact_secrets("abc", SecretOptions(exclude_patterns=("(a|aa)+",)))
    with pytest.raises(ValueError):
        redact_secrets("abc", SecretOptions(kinds=("not_a_real_kind",)))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        redact_secrets("abc", SecretOptions(max_encoded_token_len=-1))
    for bad_kind in ("", "Upper", "has space", "line\nbreak", "a" * 65):
        with pytest.raises(ValueError):
            redact_secrets(
                "abc",
                SecretOptions(extra_patterns=(ExtraSecretPattern(kind=bad_kind, pattern="abc"),)),
            )

    # Exhaustive input validation negative branches
    with pytest.raises(TypeError):
        redact_secrets(123)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        redact_secrets("abc", {})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        redact_secrets("abc", SecretOptions(placeholder=42))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        redact_secrets("abc", SecretOptions(max_encoded_token_len=True))
    with pytest.raises(TypeError):
        redact_secrets("abc", SecretOptions(kinds="sk"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        redact_secrets("abc", SecretOptions(kinds=(123,)))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        redact_secrets("abc", SecretOptions(extra_patterns="bad"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        redact_secrets("abc", SecretOptions(exclude_patterns="bad"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        redact_secrets("abc", SecretOptions(exclude_patterns=(123,)))  # type: ignore[arg-type]

    # Cross-runtime regex parity cases: Turkish U+0130/U+0131, $ before \n, \b on Cyrillic, . on \r, \s on \ufeff/\x85
    expected_tr = (SecretCut(kind="url_credential", at=0, len=32),)
    assert redact_secrets("https://a:YOUR_\u0130DYOUR_\u0130DYOUR_\u0130D@x").cuts == expected_tr
    assert redact_secrets("https://a:YOUR_\u0131DYOUR_\u0131DYOUR_\u0131D@x").cuts == expected_tr
    assert redact_secrets("https://a:YOUR_PASSWORD@x").cuts == ()

    r_dollar_nl = redact_secrets(
        "key sk-proj-12345678\n",
        SecretOptions(
            kinds=(),
            extra_patterns=(ExtraSecretPattern(kind="k", pattern=r"sk-proj-[0-9]{8}\n"),),
            exclude_patterns=(r"^sk-proj-[0-9]{8}$",),
        ),
    )
    assert r_dollar_nl.cuts == (SecretCut(kind="k", at=4, len=17),)

    r_wb_cyr = redact_secrets(
        "ключCORP-12345678",
        SecretOptions(
            kinds=(),
            extra_patterns=(ExtraSecretPattern(kind="corp", pattern=r"\bCORP-[0-9]{8}\b"),),
        ),
    )
    assert r_wb_cyr.cuts == (SecretCut(kind="corp", at=4, len=13),)

    r_dot_cr = redact_secrets(
        "foo\rbar",
        SecretOptions(kinds=(), extra_patterns=(ExtraSecretPattern(kind="d", pattern="foo.bar"),)),
    )
    assert r_dot_cr.cuts == ()

    r_ws_bom = redact_secrets(
        "foo\ufeffbar foo\x85bar",
        SecretOptions(
            kinds=(),
            extra_patterns=(ExtraSecretPattern(kind="ws", pattern=r"foo\sbar"),),
        ),
    )
    assert r_ws_bom.cuts == (SecretCut(kind="ws", at=0, len=7),)

    # Edge cases: max_encoded_token_len=0, empty placeholder, adjacent <kind>, zero-length extra_pattern, astral _is_masked
    enc_disabled = redact_secrets(
        "tok Z2hwX0FiQ2RFZkdIaUpLbE1uT3BRclN0",
        SecretOptions(max_encoded_token_len=0),
    )
    assert enc_disabled.cuts == ()

    # M3: invalid placeholder templates are rejected
    for bad in CORPUS["invalid_placeholders"]:
        with pytest.raises(ValueError):
            redact_secrets("key sk-proj-1234567890abcdef", SecretOptions(placeholder=bad))
    def reject_placeholder() -> None:
        with pytest.raises(ValueError):
            redact_secrets("a." * 2000, SecretOptions(placeholder="<kind>.<kind>.<kind>.<kind>!"))

    assert min_cpu_ms_within(reject_placeholder, 500.0) < 500.0

    zero_len = redact_secrets(
        "😀abc",
        SecretOptions(kinds=(), extra_patterns=(ExtraSecretPattern(kind="z", pattern="(?=a)"),)),
    )
    assert zero_len.cuts == ()

    assert redact_secrets("https://user:😀😀xxxxx@example.com").cuts == ()
    assert redact_secrets("[удалено: sk-proj-1234567890abcdef]x").cuts[0].kind == "sk"
    assert redact_secrets("https://user:😀😀😀xxxxx@example.com").cuts == ()
    assert len(redact_secrets("https://user:😀😀😀😀xxxxx@example.com").cuts) == 1

    # encode_variants edge cases (< 8 cp, >= 8 astral cp, lone surrogate)
    assert encode_variants("1234567") == ()
    assert len(encode_variants("12345678")) >= 1
    assert encode_variants("😀😀😀😀😀😀😀") == ()
    assert "😀😀😀😀😀😀😀😀" in encode_variants("😀😀😀😀😀😀😀😀")
    assert "ab\\ud800cdefghij" in encode_variants("ab\ud800cdefghij")
    with pytest.raises(TypeError):
        encode_variants(123)  # type: ignore[arg-type]

    # Performance guard (M-3): O(P log P) placeholder lookup and O(N) unclosed PEM scan
    many_ph_and_secrets = ("[удалено: sk] " * 2000) + ("sk-proj-1234567890abcdef " * 2000)
    perf1: list[Any] = []
    dt1 = min_cpu_ms_within(lambda: perf1.append(redact_secrets(many_ph_and_secrets)), 1000.0)
    assert len(perf1[-1].cuts) == 2000
    assert dt1 < 1000.0, f"expected linear placeholder lookup, took {dt1:.0f}ms cpu"

    many_unclosed_pems = "-----BEGIN PRIVATE KEY-----\n" * 2000
    perf2: list[Any] = []
    dt2 = min_cpu_ms_within(lambda: perf2.append(redact_secrets(many_unclosed_pems)), 1000.0)
    assert len(perf2[-1].cuts) == 2000
    assert dt2 < 1000.0, f"expected linear unclosed PEM scan, took {dt2:.0f}ms cpu"


CORPUS_RULES = json.loads((REPO_ROOT / "corpus" / "rules.json").read_text(encoding="utf-8"))

_UNSAFE_PATTERNS = [
    "a+b?a+b?a+b?a+b?a+x",
    "(?:xy)+(?:xy)+(?:xy)+(?:xy)+(?:xy)+q",
    "x+y?x+y?x+y?x+y?x+z",
    "(?:x|y)z?(?:x|y)+z?(?:x|y)+z?(?:x|y)+q",
    "(?:да)+(?:да)+(?:да)+(?:да)+(?:да)+!",
    "[z]+y?[z]+y?[z]+y?[z]+y?[z]+q",
    *[r["pattern"] for r in CORPUS_RULES["lint_redos_probe_rules"] if r["expected_reason"] == "polynomial_backtracking"],
]


_COLD_SEQ = itertools.count()


def test_unit_unsafe_custom_patterns_rejected_statically(monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-UNIT-03: B1 unsafe extra/exclude patterns throw fast (AC-3.3).

    The analysis is memoized (LRU), so every timed attempt uses fresh pattern variants (a unique literal
    suffix keeps the polynomial_backtracking verdict) and measures a COLD analysis; extra and exclude use
    different variants. A counted guard forbids subprocesses (contract C-7; CPU time of this process cannot
    see child work).
    """

    def rejected(opts: SecretOptions) -> None:
        with pytest.raises(ValueError, match="polynomial_backtracking"):
            redact_secrets("a" * 150, opts)

    for pattern in _UNSAFE_PATTERNS:
        rejected(SecretOptions(kinds=(), extra_patterns=(ExtraSecretPattern(kind="x", pattern=pattern),)))

    spawned: list[str] = []
    real_popen = subprocess.Popen

    class CountingPopen(real_popen):  # type: ignore[misc, valid-type]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            spawned.append("Popen")
            super().__init__(*args, **kwargs)

    def counting(name: str) -> Callable[..., Any]:
        real = getattr(os, name)

        def wrapper(*args: Any, **kwargs: Any) -> Any:
            spawned.append(name)
            return real(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(subprocess, "Popen", CountingPopen)
    # multiprocessing spawn/forkserver contexts and ProcessPoolExecutor start children through
    # _posixsubprocess.fork_exec (not subprocess.Popen), so count that too.
    import _posixsubprocess

    real_fork_exec = _posixsubprocess.fork_exec

    def counting_fork_exec(*args: Any, **kwargs: Any) -> Any:
        spawned.append("fork_exec")
        return real_fork_exec(*args, **kwargs)

    monkeypatch.setattr(_posixsubprocess, "fork_exec", counting_fork_exec)
    for name in ("fork", "posix_spawn", "posix_spawnp", "system"):
        if hasattr(os, name):
            monkeypatch.setattr(os, name, counting(name))

    def reject_all() -> None:
        uid = f"z{next(_COLD_SEQ)}"
        for i, pattern in enumerate(_UNSAFE_PATTERNS):
            rejected(
                SecretOptions(
                    kinds=(), extra_patterns=(ExtraSecretPattern(kind="x", pattern=f"{pattern}{uid}e{i}"),)
                )
            )
            rejected(SecretOptions(kinds=(), exclude_patterns=(f"{pattern}{uid}x{i}",)))

    elapsed_ms = min_cpu_ms_within(reject_all, 2000.0)
    monkeypatch.undo()
    assert spawned == [], "pattern analysis must not spawn a subprocess"
    assert elapsed_ms < 2000.0, f"rejection is static ({elapsed_ms:.0f}ms cpu)"


def test_unit_char_class_non_whitespace_parity() -> None:
    """m1: `[\\S]` inside a class uses the shared portable helper."""
    r = redact_secrets(
        "foo bar foo!bar",
        SecretOptions(kinds=(), extra_patterns=(ExtraSecretPattern(kind="c", pattern=r"foo[\S]bar"),)),
    )
    assert r.cuts == (SecretCut(kind="c", at=8, len=7),)


def test_unit_segment_decoding_and_variant_properties() -> None:
    """TC-UNIT-04: over-limit token segments decode; JSON/base64 variants cover alignments."""
    seg = base64.urlsafe_b64encode(b"ghp_1234567890abcdef1234").decode().rstrip("=")
    text = f"x //h/{seg}/{'A' * 4100} y"
    at = text.index(seg)
    assert redact_secrets(text).cuts == (SecretCut(kind="ghp", at=at, len=len(seg)),)

    secret = "hunter2-Pa55w0rd!"
    variants = encode_variants(secret)
    for k in range(3):
        for suf in range(3):
            enc = base64.b64encode(bytes([0x41 + k]) * k + secret.encode() + b"~" * suf).decode()
            url = enc.replace("+", "-").replace("/", "_")
            assert any(v in enc or v in url for v in variants), (k, suf)
