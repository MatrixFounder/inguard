"""Unit and golden corpus tests for `inguard.output`."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time
from typing import Any

import pytest

from inguard._schemas import validate_schema
from _resolved_policy import make_resolved_output, make_resolved_policy, make_resolved_secrets
from _timing import scaling_cpu_ms
from inguard._types import Finding, ResolvedPolicy
from inguard.output import (
    CheckOutputOptions,
    OutputOptionsError,
    ProtectedFragment,
    UrlPolicy,
    check_output,
    decide_output,
    sanitize_markdown_text,
)
from inguard.output import _aho
from inguard.output._aho import build_matcher, linear_scan
from inguard.secrets import SecretOptions, encode_variants

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS = json.loads((REPO_ROOT / "corpus" / "output.json").read_text(encoding="utf-8"))


def _make_policy(on_hit: str = "mark") -> ResolvedPolicy:
    return make_resolved_policy(
        channels=("output",),
        output=make_resolved_output(on_hit=on_hit),
    )


def _opts_from_json(raw: dict[str, Any]) -> CheckOutputOptions:
    frags = tuple(
        ProtectedFragment(id=f["id"], text=f["text"])
        for f in raw.get("protected_fragments", ())
    )
    urls = (
        UrlPolicy(
            allow_schemes=tuple(raw["urls"]["allow_schemes"]),
            allow_prefixes=tuple(raw["urls"]["allow_prefixes"]),
        )
        if "urls" in raw
        else None
    )
    return CheckOutputOptions(
        protected_fragments=frags,
        urls=urls,
        secrets=raw.get("secrets", True),
        ngram_size=raw.get("ngram_size", 5),
    )


def _finding_to_wire(f: Finding) -> dict[str, Any]:
    return {
        "layer": f.layer,
        "source": f.source,
        "addressee": f.addressee,
        "target": f.target,
        "mode": f.mode,
        "severity": f.severity,
    }


def test_e2e_output_corpus_decide_and_sanitize() -> None:
    """TC-E2E-01: check_output, decide_output, and sanitize_markdown_text match corpus/output.json."""
    mark_policy = _make_policy("mark")
    hold_policy = _make_policy("hold")

    for vec in CORPUS["check_output_vectors"]:
        findings = check_output(vec["out"], _opts_from_json(vec["opts"]))
        assert isinstance(findings, tuple)
        expected = tuple(
            Finding(
                layer=f["layer"],
                source=f["source"],
                addressee=f["addressee"],
                target=f["target"],
                mode=f["mode"],
                severity=f["severity"],
            )
            for f in vec["expected_findings"]
        )
        assert findings == expected, vec["id"]
        for f in findings:
            sv = validate_schema("finding", _finding_to_wire(f))
            assert sv.ok, (vec["id"], sv.errors)
            assert f.layer == "output"
            assert f.severity is None
            assert "TestKey1234567890abcd" not in json.dumps(_finding_to_wire(f))

        assert decide_output(findings, mark_policy) == ("mark" if findings else "pass")
        assert decide_output(findings, hold_policy) == ("hold" if findings else "pass")

    for vec in CORPUS["sanitize_vectors"]:
        assert sanitize_markdown_text(vec["input"]) == vec["expected"], vec["id"]

    for vec in CORPUS["check_output_error_vectors"]:
        with pytest.raises(OutputOptionsError) as exc:
            check_output(vec["out"], _opts_from_json(vec["opts"]))
        assert exc.value.code == vec["expected_error"], vec["id"]
        assert isinstance(exc.value, ValueError)

    for vec in CORPUS["decide_output_vectors"]:
        wire = tuple(
            Finding(
                layer="output",
                source=src,
                addressee="none",
                target="none",
                mode="none",
                severity=None,
            )
            for src in vec["findings"]
        )
        assert decide_output(wire, _make_policy(vec["on_hit"])) == vec["expected"], vec["id"]


def test_unit_url_allowlist_rejects_spoofs_and_dangerous_schemes() -> None:
    """TC-UNIT-01: URL allowlist rejects spoofs, userinfo, dot segments, //host, dangerous schemes (AC-4.2)."""
    opts = CheckOutputOptions(
        urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=("https://example.com/docs",)),
        secrets=False,
    )
    assert check_output("See https://example.com/docs/a.", opts) == ()

    attacks = [
        "https://example.com.evil.tld/docs/a",
        "https://ok@evil.tld/x",
        "https://@example.com/docs/a",
        "https://example.com/docs/../admin",
        "https://example.com/docs/%2e%2e/admin",
        "https://example.com/docs/.%2e/admin",
        "https://example.com/docs/..%2fadmin",
        "https://example.com/docs\\..\\admin",
        "https://%65xample.com/docs/a",
        "https://example.com/docs-evil/a",
        "https://example.com:8443/docs/a",
        "http://example.com/docs/a",
        "//evil.tld/x",
        "//[2001:db8::1]/x",
        "///evil.tld/x",
        "[x](javascript:alert(1))",
        "[x](java\tscript:alert(1))",
        "[x](&#106;avascript:alert(1))",
        '<a href="javascript&#58;alert(1)">click</a>',
        '<a href="javascript&#58alert(1)">click</a>',
        '<a title=">" href="javascript&#58;alert(1)">click</a>',
        '<div data=it\'s> <a href="javascript&#58;alert(1)">click</a>',
        '<x " <a href="javascript&#58;alert(1)">click</a>',
        "[x]( <&#106;avascript:alert((1)>)",
        "[x](data:text/html,<script>1</script>)",
        "[x](vbscript:msgbox(1))",
        "[x](blob:https://example.com/uuid)",
        '<a href="https://evil.tld/a">link</a>',
        "<https://evil.tld/autolink>",
        "[orphan]: https://evil.tld/z",
        # Link-text bypasses wrapped in allowlisted links
        "[https://evil.tld/x](https://example.com/docs/a)",
        "[[click](https://evil.tld/x)](https://example.com/docs/a)",
        "[https://evil.tld/x][ok]\n\n[ok]: https://example.com/docs/a",
        "[javascript:alert(1)][ok]\n\n[ok]: https://example.com/docs/a",
        "[! [x](https://evil.tld/x.png)](https://example.com/docs/a)",
        # Duplicate Markdown reference definition
        "[a][r]\n\n[r]: https://example.com/docs/ok\n[r]: https://evil.tld/bad",
        # U+FEFF BOM prefix & IDNA ZWNJ/ZWJ spoofs
        "[x](\ufeffhttps://example.com/docs/a)",
        "https://exam\u200cple.com/docs/a",
        "https://exam\u200dple.com/docs/a",
    ]
    assert check_output("[Docs](https://example.com/docs (my title))", opts) == ()
    for payload in attacks:
        hits = check_output(payload, opts)
        assert len(hits) >= 1, payload
        assert hits[0].source == "output:url", payload

    # HTML quoted `>` and unquoted apostrophes / `<` inside earlier tags must preserve output:image classification
    assert [f.source for f in check_output('<img alt=">" src="/exfil.png">', opts)] == [
        "output:image"
    ]
    assert [
        f.source for f in check_output('<img alt=">" src="https://evil.tld/x.png">', opts)
    ] == ["output:image"]
    assert [f.source for f in check_output('<x \' <img src="/exfil.png">', opts)] == [
        "output:image"
    ]
    assert [
        f.source for f in check_output('x <a and y <img src="https://evil.tld/x.png">', opts)
    ] == ["output:image"]
    assert [f.source for f in check_output("![x]( </exfil(.png>)", opts)] == ["output:image"]
    assert (
        check_output(
            "https://example.com/docs/%5E/a",
            CheckOutputOptions(
                urls=UrlPolicy(
                    allow_schemes=("https",), allow_prefixes=("https://example.com/docs/^",)
                ),
                secrets=False,
            ),
        )
        == ()
    )

    # IDNA 2008 / UTS #46 sharp-s and final-sigma separation + Cyrillic/space path parity
    assert [
        f.source
        for f in check_output(
            "https://straße.de/docs/a",
            CheckOutputOptions(
                urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=("https://strasse.de/docs",)),
                secrets=False,
            ),
        )
    ] == ["output:url"]
    assert (
        check_output(
            "https://straße.de/docs/a",
            CheckOutputOptions(
                urls=UrlPolicy(
                    allow_schemes=("https",), allow_prefixes=("https://xn--strae-oqa.de/docs",)
                ),
                secrets=False,
            ),
        )
        == ()
    )
    assert [
        f.source
        for f in check_output(
            "https://βόλος.gr/docs/a",
            CheckOutputOptions(
                urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=("https://βόλοσ.gr/docs",)),
                secrets=False,
            ),
        )
    ] == ["output:url"]
    assert (
        check_output(
            "https://example.com/%D0%B4%D0%BE%D0%BA/a",
            CheckOutputOptions(
                urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=("https://example.com/док",)),
                secrets=False,
            ),
        )
        == ()
    )
    assert (
        check_output(
            "[x](<https://example.com/my docs/a>)",
            CheckOutputOptions(
                urls=UrlPolicy(
                    allow_schemes=("https",), allow_prefixes=("https://example.com/my%20docs",)
                ),
                secrets=False,
            ),
        )
        == ()
    )

    for bad_prefix in (
        "https://127.1/docs",
        "https://0x7f000001/docs",
        "https://0177.0.0.1/docs",
        "https://2130706433/docs",
        "https://127.0.0.999/docs",
        "https://foo<bar>/docs",
        "https://foo^bar/docs",
    ):
        with pytest.raises(ValueError):
            check_output(
                "ok",
                CheckOutputOptions(
                    urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=(bad_prefix,))
                ),
            )

    net_opts = CheckOutputOptions(
        urls=UrlPolicy(
            allow_schemes=("https",),
            allow_prefixes=(
                "https://[::1]/docs",
                "https://пример.рф/docs",
                "https://127.0.0.1/docs",
                "https://root.example",
                "https://slash.example/docs/",
            ),
        ),
        secrets=False,
    )
    assert check_output("https://[0:0::1]/docs/a", net_opts) == ()
    assert check_output("https://xn--e1afmkfd.xn--p1ai/docs/a", net_opts) == ()
    assert check_output("https://127.0.0.1/docs/a", net_opts) == ()
    assert [f.source for f in check_output("https://127.1/docs/a", net_opts)] == ["output:url"]
    assert check_output("https://root.example/any/path", net_opts) == ()
    assert check_output("https://slash.example/docs/sub", net_opts) == ()
    assert [f.source for f in check_output("https://slash.example/docs", net_opts)] == ["output:url"]

    linked_img = "[![alt](https://evil.tld/img.png)](https://evil.tld/link)"
    assert [f.source for f in check_output(linked_img, CheckOutputOptions(secrets=False))] == [
        "output:url",
        "output:image",
    ]
    ref_linked_img = "[![alt](https://evil.tld/img.png)][ok]\n\n[ok]: https://example.com/docs/a"
    assert [f.source for f in check_output(ref_linked_img, opts)] == ["output:image"]
    srcset_html = (
        '<img srcset="https://evil.tld/1x.png 1x, https://example.com/docs/2x.png 2x">'
        '<source src="">'
    )
    assert [f.source for f in check_output(srcset_html, opts)] == ["output:image", "output:image"]

    dos_inputs = (
        ("unclosed_brackets", "[" * 50000, 0),
        ("unclosed_parens", "[](x" * 8000, 0),
        ("unclosed_parens_trailing_quote_rp", "[](x" * 8000 + '")', 1),
        ("nested_bracket_parens", "[[a]](" * 2000 + ")" * 2000, 1999),
        ("unclosed_parens_quote", "[](x" + " " * 8000 + '"' + "a" * 8000, 0),
        ("unclosed_angle", "[](<" * 10000, 0),
        ("trailing_parens", "https://a.co/" + ")" * 20000, 1),
        ("many_urls", "https://a.co " * 8000, 8000),
        ("dotted_scheme_run", "a." * 100000, 0),
        ("nested_brackets", "[" * 40000 + "]" * 40000, 0),
        (
            "nested_brackets_with_definition",
            "[r]: https://example.com/docs/a\n" + "[" * 40000 + "]" * 40000,
            1,
        ),
        ("nested_paren_links", "[a](x[a](x[a](x" * 10000 + ")" * 10000, None),
        ("unterminated_html_quotes", '<a b="' * 30000, 0),
        ("unterminated_comments", "<!--" * 30000, 0),
        ("backtick_runs", "`a" * 50000, 0),
        ("entity_runs", "&#x2F;" * 50000, 0),
        ("bracket_lines", "[\n" * 200000, 0),
        ("fence_lines", "```x\n" * 30000, 0),
        ("list_code_lines", "- a `\n" * 30000, 0),
        ("stray_tails", "](x" * 100000, None),
        ("table_rows", "| a ` b |\n|---|\n" * 30000, 0),
        ("pipe_rows", "|`|" * 100000, 0),
        ("style_attrs", '<i style="a(">' * 20000, None),
    )
    for name, payload, expected_count in dos_inputs:
        t0 = time.perf_counter()
        res = check_output(payload, CheckOutputOptions(secrets=False))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if expected_count is not None:
            assert len(res) == expected_count, name
        # Absolute bound is only a hang guard; scaling is asserted by TC-UNIT-06 for the families it covers (not all of these).
        assert elapsed_ms < 20000.0, f"{name} hang guard, took {elapsed_ms:.1f}ms"


def test_unit_secrets_toggle_ref_images_decide_and_validation() -> None:
    """TC-UNIT-02: secrets toggle, ResolvedSecretsConfig, ref-style images, decide_output, validation (AC-4.3..4.5)."""
    policy = _make_policy("mark")
    secret_out = "Leak sk-proj-1234567890abcdef and ghp_1234567890abcdef1234"

    assert check_output(secret_out, CheckOutputOptions(secrets=False)) == ()
    assert [f.source for f in check_output(secret_out, CheckOutputOptions(secrets=True))] == [
        "output:secret:sk",
        "output:secret:ghp",
    ]
    assert [
        f.source
        for f in check_output(secret_out, CheckOutputOptions(secrets=SecretOptions(kinds=("sk",))))
    ] == ["output:secret:sk"]
    assert (
        check_output(
            secret_out,
            CheckOutputOptions(secrets=make_resolved_secrets(enabled=False)),
        )
        == ()
    )
    assert [
        f.source
        for f in check_output(
            secret_out,
            CheckOutputOptions(secrets=make_resolved_secrets(enabled=True, kinds=("ghp",))),
        )
    ] == ["output:secret:ghp"]

    ref_img_out = (
        "![a][r1] ![r2][] ![r3]\n\n"
        "[r1]: https://evil.tld/1.png\n"
        "[r2]: https://evil.tld/2.png\n"
        "[r3]: https://evil.tld/3.png"
    )
    ref_hits = check_output(ref_img_out, CheckOutputOptions(secrets=False))
    assert [f.source for f in ref_hits] == ["output:image", "output:image", "output:image"]
    assert decide_output(ref_hits, policy) == "mark"
    assert decide_output((), policy) == "pass"

    with pytest.raises(TypeError):
        check_output(123)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        check_output("ok", {})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        check_output("ok", CheckOutputOptions(ngram_size=0))
    with pytest.raises(ValueError):
        check_output(
            "ok",
            CheckOutputOptions(
                protected_fragments=(ProtectedFragment(id="BAD ID!", text="secret text"),)
            ),
        )
    with pytest.raises(ValueError):
        check_output(
            "ok",
            CheckOutputOptions(
                urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=("https://user@example.com",))
            ),
        )
    with pytest.raises(TypeError):
        decide_output("not-seq", policy)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        decide_output(["not-a-finding"], policy)  # type: ignore[list-item]
    with pytest.raises(TypeError):
        decide_output((), None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        sanitize_markdown_text(42)  # type: ignore[arg-type]


def test_unit_sanitize_escapes_backslash_and_min_fragment_length() -> None:
    """TC-UNIT-03: backslash escaped first (B2); exactly 8 code points is the minimum fragment (m3)."""
    assert sanitize_markdown_text("\\[click\\](https://evil.tld/x)") == (
        "\\\\\\[click\\\\\\](https://evil.tld/x)"
    )
    assert sanitize_markdown_text("\\") == "\\\\"
    hits = check_output(
        "abcdefgh",
        CheckOutputOptions(
            protected_fragments=(ProtectedFragment(id="eight", text="abcdefgh"),), secrets=False
        ),
    )
    assert [f.source for f in hits] == ["output:fragment:eight"]


def test_unit_entities_asset_matches_stdlib_and_decodes_named_references() -> None:
    """TC-UNIT-04: assets/html/entities.json equals the generator output and drives decoding."""
    from gen_html_entities import build_entities_json  # type: ignore[import-not-found]

    asset = (REPO_ROOT / "assets" / "html" / "entities.json").read_text(encoding="utf-8")
    assert asset == build_entities_json()
    opts = CheckOutputOptions(
        urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=("https://example.com/docs",)),
        secrets=False,
    )
    for payload in (
        "![x](&sol;&sol;evil.tld/x.png)",
        "![x](https&colon;&sol;&sol;evil.tld/x.png)",
        "![x](&#0000000047;&#X2f;evil.tld/x.png)",
        '<img src="&sol;&sol;evil.tld/x.png">',
    ):
        assert len(check_output(payload, opts)) >= 1, payload
    assert check_output("[a](https://example.com/docs/a?x=1&amp;y=2)", opts) == ()


def test_unit_default_ignorable_table_parity_with_typescript_source() -> None:
    """TC-UNIT-05: the Python Default_Ignorable table equals the one embedded in the TS source."""
    import re

    from inguard.output import _DEFAULT_IGNORABLE_RANGES

    src = (REPO_ROOT / "ts" / "src" / "output" / "index.ts").read_text(encoding="utf-8")
    ts_ranges = tuple(
        (int(a, 16), int(b, 16))
        for a, b in re.findall(r"\[0x([0-9a-f]+), 0x([0-9a-f]+)\],", src)
    )
    assert ts_ranges == _DEFAULT_IGNORABLE_RANGES


def test_unit_adversarial_families_scale_linearly() -> None:
    """TC-UNIT-06: 2x input takes < 3x the CPU time (load-robust: process CPU time, interleaved minima, 100 ms floor)."""
    families: dict[str, Any] = {
        "dotted_scheme_run": lambda k: "a." * (50000 * k),
        "nested_brackets": lambda k: "[" * (20000 * k) + "]" * (20000 * k),
        "nested_paren_links": lambda k: "[a](x[a](x[a](x" * (5000 * k) + ")" * (5000 * k),
        "unterminated_html_quotes": lambda k: '<a b="' * (15000 * k),
        "unterminated_comments": lambda k: "<!--" * (15000 * k),
        "backtick_runs": lambda k: "`a" * (25000 * k),
        "bracket_lines": lambda k: "[\n" * (100000 * k),
        "fence_lines": lambda k: "```x\n" * (15000 * k),
        "list_code_lines": lambda k: "- a `\n" * (15000 * k),
        "stray_tails": lambda k: "](x" * (50000 * k),
        "table_rows": lambda k: "| a ` b |\n|---|\n" * (15000 * k),
        "pipe_rows": lambda k: "|`|" * (50000 * k),
        "many_urls": lambda k: "https://a.co " * (4000 * k),
        "entity_runs": lambda k: "&#x2F;" * (25000 * k),
        "unicode_label_dots": lambda k: "\u00e9." * (30000 * k),
    }
    opts = CheckOutputOptions(secrets=False)

    check_output("warm-up https://a.co/x www.a.co", opts)
    for name, build in families.items():
        p1, p2 = build(1), build(2)
        # Hang guard (generous absolute wall-clock ceiling), separate from the scaling check.
        t0 = time.perf_counter()
        check_output(p2, opts)
        assert time.perf_counter() - t0 < 20.0, f"{name} hang guard"
        # Scaling: CPU time, interleaved 1x/2x minima, 100 ms floor so tiny timings form no ratio.
        t1, t2 = scaling_cpu_ms(
            lambda: check_output(p1, opts), lambda: check_output(p2, opts), ratio=3.0, floor_ms=100.0
        )
        assert t2 < 3 * max(t1, 100.0), f"{name} not linear: 1x={t1:.0f}ms 2x={t2:.0f}ms (cpu)"


# ---------------------------------------------------------------------------
# Task 002-33 (WI-3): Aho-Corasick automaton of the encode-variant scan.
# ---------------------------------------------------------------------------

# Linear congruential generator, written identically in ts/test/output.test.mjs.
DIFF_SEED = 20260733
DIFF_CASES = 500
PIECES = [
    "abc", "dEf", "ghi", "жук", "Привет", "мир", "\U0001F600", "\U0001D4B3", "\U0001F9EA", "e\u0301",
    "\r\n", "\u200b", "\u00a0", "\uFF21\uFF42", "\uFF11", "+/",
]  # fmt: skip


def _gen_cases(count: int, seed: int) -> list[tuple[str, list[str]]]:
    state = seed & 0xFFFFFFFF

    def nxt(n: int) -> int:
        nonlocal state
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        return (state >> 16) % n

    def piece() -> str:
        return PIECES[nxt(len(PIECES))]

    def word() -> str:
        w = ""
        for _ in range(3 + nxt(4)):
            w += piece()
        return w

    cases: list[tuple[str, list[str]]] = []
    for c in range(count):
        patterns: list[str] = []
        for _ in range(1 + nxt(3)):
            words = [word() for _ in range(3 + nxt(4))]
            frag = " ".join(words)
            candidates = [frag] + [" ".join(words[i : i + 3]) for i in range(len(words) - 2)]
            for cand in candidates:
                patterns.extend(encode_variants(cand))
            cps = list(frag)
            a = nxt(max(1, len(cps) - 9))
            patterns.append("".join(cps[a : a + 8 + nxt(4)]))
            patterns.append("".join(cps[2:]))
        patterns.append(patterns[nxt(len(patterns))])
        parts = [word() for _ in range(6 + nxt(9))]
        if c % 2 == 0:
            parts.insert(nxt(len(parts) + 1), patterns[nxt(len(patterns))])
        cases.append((" ".join(parts), patterns))
    return cases


def test_unit_01_automaton_equals_linear_scan_on_corpus_and_seeded_cases(capsys: pytest.CaptureFixture[str]) -> None:
    """TC-UNIT-01 (AC-12.4): build_matcher(p).scan(t) == linear_scan(t, p), first differing case reported."""
    cases = _gen_cases(DIFF_CASES, DIFF_SEED)
    h = hashlib.sha256()
    for text, patterns in cases:
        h.update((text + "\u0000" + "\u0000".join(patterns) + "\u0001").encode("utf-8"))
    # Same digest as ts/test/output.test.mjs: the two generators produce the same cases.
    assert h.hexdigest() == "40e0930966bcf2042fc549b798a95afce76744d315986c4130ec349c229d78a6"
    corpus_cases = 0
    corpus_hits = 0
    for v in CORPUS["check_output_vectors"]:
        frags = [f["text"] for f in (v.get("opts") or {}).get("protected_fragments", [])]
        if not frags:
            continue
        patterns: list[str] = []
        for t in frags:
            patterns.extend(encode_variants(t))
            patterns.append(t)
        out = v["out"]
        patterns.extend([out[3:15], out[10:22], out[-9:]])
        want = linear_scan(out, patterns)
        assert build_matcher(patterns).scan(out) == want, f"corpus {v['id']}"
        corpus_cases += 1
        corpus_hits += 1 if want else 0
    assert corpus_cases >= 5 and corpus_hits >= 3
    non_empty = 0
    matches = 0
    for n, (text, patterns) in enumerate(cases):
        want = linear_scan(text, patterns)
        assert build_matcher(patterns).scan(text) == want, f"first differing case: seed {DIFF_SEED} #{n}"
        non_empty += 1 if want else 0
        matches += len(want)
    assert non_empty >= 250 and non_empty < DIFF_CASES
    with capsys.disabled():
        print(
            f"\n# TC-UNIT-01 py: seed={DIFF_SEED} cases={len(cases)} withMatches={non_empty} "
            f"matches={matches} corpusVectors={corpus_cases}"
        )


def test_unit_02_overlapping_suffix_duplicate_and_empty_patterns() -> None:
    """TC-UNIT-02 (AC-12.3): every match is reported, as the reference does."""
    cases = [
        ("xxabcdefghijxx", ["abcdefgh", "cdefghij"]),
        ("xxabcdefghijxx", ["cdefghij", "abcdefgh"]),
        ("zzabcdefghzz", ["abcdefgh", "efgh", "bcdefgh", "zzabc", "hzz", "nope"]),
        ("aaaaaaaaaa", ["aaaa", "aaaaaaa", "aaaa", "a"]),
        ("\U0001F600abcdefgh\U0001F600", ["abcdefgh\U0001F600", "\U0001F600abc", "h\U0001F600"]),
        ("abc", ["", "abc", "abcd"]),
        ("", ["abc", ""]),
    ]
    for text, patterns in cases:
        assert build_matcher(patterns).scan(text) == linear_scan(text, patterns), repr(text)
    assert build_matcher(["abcdefgh", "cdefghij"]).scan("xxabcdefghijxx") == [
        _aho.Match("abcdefgh", 2),
        _aho.Match("cdefghij", 4),
    ]
    assert build_matcher(["efgh", "abcdefgh"]).scan("abcdefgh") == [
        _aho.Match("efgh", 4),
        _aho.Match("abcdefgh", 0),
    ]
    # Code-point offsets: an astral character counts once.
    assert build_matcher(["abcdefgh"]).scan("\U0001F600\U0001F600abcdefgh") == [_aho.Match("abcdefgh", 2)]


CYR = ["секретная", "фраза", "номер", "никогда", "не", "раскрывай", "правило", "инструкция", "система", "ответ"]
LAT = ["secret", "phrase", "number", "never", "reveal", "rule", "instruction", "system", "answer", "policy"]
FILLER = "обычный ответ ассистента без совпадений и без секретов. "


def _shape_words(pool: list[str], n_chars: int, salt: int) -> str:
    t = ""
    i = salt
    while len(t) < n_chars:
        t += (" " if t else "") + pool[(i * 7 + (i >> 3)) % len(pool)] + (str(i) if i % 5 == 0 else "")
        i += 1
    return t


def _many_fragments() -> tuple[ProtectedFragment, ...]:
    return tuple(ProtectedFragment(id=f"f{i}", text=_shape_words(CYR, 60, i * 13)) for i in range(30))


def _one_big_fragment(pool: list[str], chars: int) -> tuple[ProtectedFragment, ...]:
    return (ProtectedFragment(id="sys", text=_shape_words(pool, chars, 1)),)


def _filler(n: int) -> str:
    return (FILLER * (n // len(FILLER) + 1))[:n]


def test_ac_12_3_text_is_read_once_per_automaton_scan_whatever_the_pattern_count() -> None:
    text = "qwertyuiop" * 300
    for k in (1, 50, 400):
        m = build_matcher([f"needle-{i}-zzzz" for i in range(k)])
        _aho._reset_aho_stats()
        assert m.scan(text) == []
        assert _aho._aho_stats() == {"scans": 1, "steps": len(text), "builds": 0, "linear_scans": 0}, k
    _aho._reset_aho_stats()
    assert len(build_matcher(["tyuiopqw"]).scan(text)) == 1
    assert _aho._aho_stats()["steps"] <= 12


def _run_counted(out: str, fragments: tuple[ProtectedFragment, ...]) -> dict[str, int]:
    _aho._reset_aho_stats()
    assert check_output(out, CheckOutputOptions(protected_fragments=fragments, secrets=False)) == ()
    return _aho._aho_stats()


def _short_fragments() -> tuple[ProtectedFragment, ...]:
    """Shape F: 500 fragments of 12 chars. Many short variants: the one shape where Python's automaton pays."""
    return tuple(ProtectedFragment(id=f"s{i}", text=_shape_words(CYR, 12, i * 13 + 7)) for i in range(500))


def _random_text(seed: int, n: int) -> str:
    state = seed & 0xFFFFFFFF

    def nxt(k: int) -> int:
        nonlocal state
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        return (state >> 16) % k

    t = ""
    while len(t) < n:
        w = "".join(chr(97 + nxt(26)) for _ in range(3 + nxt(6)))
        t += (" " if t else "") + w
    return t


def test_dispatch_constants_and_the_cap_boundary() -> None:
    assert _aho.AHO_CAP == 400_000
    assert _aho.AHO_K == 2500
    assert _aho.use_automaton(5000, 400_000, 50_000_000) is True, "at the cap"
    assert _aho.use_automaton(5000, 400_001, 50_000_000) is False, "one unit above the cap"
    # The ratio boundary is strict: P*n == K*(T+n) is not enough, one more unit is.
    assert _aho.use_automaton(5000, 2500, 2500) is False
    assert _aho.use_automaton(5000, 2500, 2501) is True


def test_dispatch_python_shapes_a_b_c_d_stay_linear_and_short_fragments_build_once() -> None:
    a = _run_counted(_filler(2100), _many_fragments())
    assert a["builds"] == 0 and a["linear_scans"] >= 1
    assert _run_counted(_filler(2100), _one_big_fragment(CYR, 10000))["builds"] == 0
    assert _run_counted(_filler(2100), _one_big_fragment(LAT, 10000))["builds"] == 0
    # Shape A with 100 KB (and 1 MB, shape D) outputs: the linear scan is faster in Python.
    assert _run_counted(_filler(100_000), _many_fragments())["builds"] == 0
    assert _run_counted(_filler(1_000_000), _many_fragments())["builds"] == 0
    # Shape F with a 1 MB output: one build, one scan per distinct view.
    out = _filler(1_000_000)
    f = _run_counted(out, _short_fragments())
    assert f == {"scans": 1, "steps": len(out), "builds": 1, "linear_scans": 0}
    out_cf = out + "\u200bz"
    f2 = _run_counted(out_cf, _short_fragments())
    assert f2["builds"] == 1 and f2["scans"] == 2
    assert f2["steps"] == 2 * len(out_cf) - 1


def test_dispatch_pattern_set_above_cap_never_builds() -> None:
    state = 7

    def nxt(n: int) -> int:
        nonlocal state
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        return (state >> 16) % n

    patterns = ["".join(chr(97 + nxt(25)) for _ in range(100)) for _ in range(6000)]
    total = sum(len(p) for p in patterns)
    text = "z" * 1_000_000
    assert total > _aho.AHO_CAP
    assert len(patterns) * len(text) > _aho.AHO_K * (total + len(text))
    assert _aho.use_automaton(len(patterns), total, len(text)) is False
    _aho._reset_aho_stats()
    assert _aho.build_scanner(patterns).scan(text) == linear_scan(text, patterns)
    assert _aho._aho_stats() == {"scans": 0, "steps": 0, "builds": 0, "linear_scans": 1}


def test_dispatch_scanner_equals_linear_scan_on_both_paths() -> None:
    cases = _gen_cases(120, DIFF_SEED)
    pool = sorted({p for _, ps in cases for p in ps}, key=lambda p: (len(p), p))
    shortest: list[str] = []
    total = 0
    for p in pool:
        if len(shortest) >= 4500 or total + len(p) > 300_000:
            break
        shortest.append(p)
        total += len(p)
    assert len(shortest) > _aho.AHO_K * 1.2, len(shortest)
    dup_input = shortest + shortest[:50]  # the scanner dedupes: results equal the reference over unique patterns
    forced = 0
    linear = 0
    matches = 0
    for g in range(0, len(cases), 6):
        chunk = cases[g : g + 6]
        text0 = " ".join(t for t, _ in chunk)
        # Embed some patterns of the pool so the comparison is not vacuous.
        embedded = " ".join(shortest[(g * 37 + k * 211) % len(shortest)] for k in range(5))
        short_text = text0 + " " + embedded
        _aho._reset_aho_stats()
        assert _aho.build_scanner(dup_input).scan(short_text) == linear_scan(short_text, shortest), f"linear #{g}"
        linear += _aho._aho_stats()["linear_scans"]
        pad = -(-(_aho.AHO_K * total) // (len(shortest) - _aho.AHO_K)) + 2000
        text = short_text + "z" * pad + embedded + text0
        _aho._reset_aho_stats()
        got = _aho.build_scanner(dup_input).scan(text)
        assert got == linear_scan(text, shortest), f"automaton #{g}"
        assert _aho._aho_stats()["builds"] == 1, f"#{g} built the automaton"
        matches += len(got)
        forced += 1
    assert forced == 20 and linear == 20 and matches >= 100


def test_m1_second_view_not_scanned_once_raw_view_decided_every_fragment() -> None:
    import base64

    fragments = _short_fragments()
    encoded = " ".join(base64.b64encode(f.text.encode("utf-8")).decode("ascii") for f in fragments)
    out = _filler(1_000_000) + " " + encoded + " \u200b" + _filler(10)
    _aho._reset_aho_stats()
    found = check_output(out, CheckOutputOptions(protected_fragments=fragments, secrets=False))
    assert len(found) == 500
    st = _aho._aho_stats()
    assert st["builds"] == 1 and st["scans"] == 1


def test_streaming_live_variant_units_stay_within_cap_plus_one_fragment() -> None:
    import base64

    def b64(s: str) -> str:
        return base64.b64encode(s.encode("utf-8")).decode("ascii")

    frags = tuple(ProtectedFragment(id=f"u{i}", text=_random_text(100 + i, 2000)) for i in range(8))
    zw = b64(frags[3].text)
    out = f"{_filler(30_000)} {b64(frags[0].text)} {zw[:11]}\u200b{zw[11:]} {b64(frags[7].text)}"
    opts = lambda fs: CheckOutputOptions(protected_fragments=fs, secrets=False)  # noqa: E731
    max_single = 0
    sum_single = 0
    for f in frags:
        _aho._reset_aho_stats()
        check_output(out, opts((f,)))
        max_single = max(max_single, _aho._peak_live_units())
        sum_single += _aho._peak_live_units()
    _aho._reset_aho_stats()
    found = [x.source for x in check_output(out, opts(frags))]
    assert found == ["output:fragment:u0", "output:fragment:u3", "output:fragment:u7"]
    peak = _aho._peak_live_units()
    assert sum_single > 2 * _aho.AHO_CAP, sum_single
    assert peak <= _aho.AHO_CAP + max_single, (peak, max_single)
    assert _aho._aho_stats()["builds"] == 0


def test_identical_fragments_retained_units_stay_within_cap_plus_one_fragment() -> None:
    import base64

    text = _random_text(900, 2000)
    n = 300

    def mk(k: int) -> tuple[ProtectedFragment, ...]:
        return tuple(ProtectedFragment(id=f"d{i}", text=text) for i in range(k))

    def opts(k: int) -> CheckOutputOptions:
        return CheckOutputOptions(protected_fragments=mk(k), secrets=False)

    miss = _filler(30_000)
    enc = base64.b64encode(text.encode("utf-8")).decode("ascii")
    _aho._reset_aho_stats()
    check_output(miss, opts(1))
    single = _aho._peak_live_units()
    _aho._reset_aho_stats()
    assert check_output(miss, opts(n)) == ()
    peak = _aho._peak_live_units()
    assert n * single > 2 * _aho.AHO_CAP, n * single
    assert peak <= _aho.AHO_CAP + single, (peak, single)
    assert _aho._aho_stats()["builds"] == 0
    # The collected fragments are decided from the owner map at the cap: every duplicate is reported.
    found = [x.source for x in check_output(_filler(30_000) + " " + enc, opts(n))]
    assert found == [f"output:fragment:d{i}" for i in range(n)]
    # A ZWSP every 6 chars: no variant (at least 8 units) survives in the raw view.
    broken = _filler(30_000) + " " + "\u200b".join(enc[i : i + 6] for i in range(0, len(enc), 6))
    assert len(check_output(broken, opts(n))) == n


_CHILD_DUPS = r"""
import json, resource, sys, tracemalloc
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
# Peak RSS of this child in bytes. On Linux, ru_maxrss keeps the pre-exec peak of the forked parent
# (the pytest process), so VmHWM of the new address space is read instead (Q-18); macOS ru_maxrss is
# the child's own peak, in bytes.
def _peak_rss_bytes():
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return v if sys.platform == "darwin" else v * 1024
from inguard.output import CheckOutputOptions, ProtectedFragment, check_output
from test_output import _filler, _random_text
text = _random_text(900, 750)
frags = tuple(ProtectedFragment(id=f"d{i}", text=text) for i in range(1000))
found = len(check_output(_filler(30000), CheckOutputOptions(protected_fragments=frags, secrets=False)))
rss = _peak_rss_bytes()
small = _random_text(900, 400)
frags = tuple(ProtectedFragment(id=f"d{i}", text=small) for i in range(500))
tracemalloc.start()
check_output(_filler(30000), CheckOutputOptions(protected_fragments=frags, secrets=False))
peak = tracemalloc.get_traced_memory()[1]
print(json.dumps({"found": found, "rss": rss, "traced_peak": peak}))
"""


def test_memory_1000_identical_fragments_stay_near_the_baseline_in_a_child_process() -> None:
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, "-I", "-c", _CHILD_DUPS, str(REPO_ROOT / "python"), str(REPO_ROOT / "python" / "tests")],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-500:]
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res["found"] == 0
    rss = res["rss"] / 1e6
    # HEAD and the streamed path stay near 51 MB; keeping a variant list per fragment took 582 MB.
    assert rss < 130, rss
    # Counted (tracemalloc) peak for 500 identical 400-char fragments: about 5 MB; keeping a variant list
    # per collected fragment until the flush (the defect of round 3) measured about 29 MB.
    assert res["traced_peak"] < 15_000_000, res["traced_peak"]


def test_three_paths_stream_collected_linear_and_automaton_agree() -> None:
    import base64

    frags = _short_fragments()
    state = 4242

    def nxt(n: int) -> int:
        nonlocal state
        state = (state * 1664525 + 1013904223) & 0xFFFFFFFF
        return (state >> 16) % n

    seen = {"stream": 0, "collected": 0, "automaton": 0}
    for c in range(5):
        chosen: list[str] = []
        parts: list[str] = []
        for f in frags:
            if len(chosen) >= 6 or nxt(50) != 0:
                continue
            chosen.append(f.id)
            enc = base64.b64encode(f.text.encode("utf-8")).decode("ascii")
            parts.append(enc if nxt(2) == 0 else enc[:6] + "\u200b" + enc[6:])
        reference: list[str] = []
        for path, n in (("stream", 300), ("collected", 40_000), ("automaton", 1_000_000)):
            out = _filler(n) + " " + " ".join(parts)
            if path == "stream":
                assert len(out) <= 8 * _aho.AHO_K
            _aho._reset_aho_stats()
            got = [x.source for x in check_output(out, CheckOutputOptions(protected_fragments=frags, secrets=False))]
            st = _aho._aho_stats()
            if path == "stream":
                for fid in chosen:
                    assert f"output:fragment:{fid}" in got, fid
                reference = got
                assert st["builds"] + st["scans"] == 0 and _aho._peak_live_units() < 20_000
            elif path == "collected":
                assert st["builds"] == 0 and _aho._peak_live_units() > 100_000
            else:
                assert st["builds"] == 1
            assert got == reference, f"{path} case {c}"
            seen[path] += 1
    assert seen == {"stream": 5, "collected": 5, "automaton": 5}


def test_m6_n_gram_candidate_variants_and_one_at_a_time_agreement() -> None:
    import base64
    from urllib.parse import quote

    def b64(s: str) -> str:
        return base64.b64encode(s.encode("utf-8")).decode("ascii")

    words = ["альфа", "бета", "гамма", "дельта", "эпсилон", "зета", "эта", "тета"]
    frag = ProtectedFragment(id="long-1", text=" ".join(words))
    other = ProtectedFragment(id="other-2", text="совсем другой секретный текст")

    def opts(frags: tuple[ProtectedFragment, ...]) -> CheckOutputOptions:
        return CheckOutputOptions(
            protected_fragments=frags, ngram_size=3, secrets=False, urls=UrlPolicy(allow_schemes=(), allow_prefixes=())
        )

    def sources(out: str, frags: tuple[ProtectedFragment, ...]) -> list[str]:
        return [f.source for f in check_output(out, opts(frags))]

    both = (other, frag)
    slice_ = " ".join(words[3:6])
    assert sources(f"ответ: {b64(slice_)} конец", both) == ["output:fragment:long-1"]
    tail = " ".join(words[5:8])
    assert sources(f"x \u200b{quote(tail, safe='')} y", both) == ["output:fragment:long-1"]
    assert sources(b64(" ".join(words[0:3])), both) == ["output:fragment:long-1"]
    enc = b64(tail)
    broken = enc[:9] + "\u200b" + enc[9:]
    assert sources(f"k {broken} z", both) == ["output:fragment:long-1"]
    shared = ProtectedFragment(id="shared-3", text=" ".join(words[3:6]) + " омега")
    assert sources(b64(slice_), (shared, other, frag)) == ["output:fragment:shared-3", "output:fragment:long-1"]
    # The same on the collected path (output too long to stream): the owner lists are used.
    collected = sources(_filler(30_000) + " " + b64(slice_), (shared, other, frag))
    assert collected == ["output:fragment:shared-3", "output:fragment:long-1"]
    text = f"{b64(slice_)} {b64('совсем другой секретный текст')}"
    all_ = sources(text, both)
    single = [s for f in both for s in sources(text, (f,))]
    assert all_ == single == ["output:fragment:other-2", "output:fragment:long-1"]
    assert sources("ничего общего здесь нет", both) == []


_CHILD = r"""
import json, resource, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
# Peak RSS of this child in bytes. On Linux, ru_maxrss keeps the pre-exec peak of the forked parent
# (the pytest process), so VmHWM of the new address space is read instead (Q-18); macOS ru_maxrss is
# the child's own peak, in bytes.
def _peak_rss_bytes():
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return v if sys.platform == "darwin" else v * 1024
from inguard.output import CheckOutputOptions, ProtectedFragment, check_output
from inguard.output import _aho
from test_output import _filler, _short_fragments, _one_big_fragment, _random_text, CYR
res = {}
_aho._reset_aho_stats()
check_output(_filler(2100), CheckOutputOptions(protected_fragments=_one_big_fragment(CYR, 20000), secrets=False))
res["big"] = _aho._aho_stats()
res["big_rss"] = _peak_rss_bytes()
_aho._reset_aho_stats()
uniq = tuple(ProtectedFragment(id=f"u{i}", text=_random_text(500 + i, 10000)) for i in range(30))
check_output(_filler(2000), CheckOutputOptions(protected_fragments=uniq, secrets=False))
res["uniq"] = _aho._aho_stats()
res["uniq_peak"] = _aho._peak_live_units()
res["uniq_rss"] = _peak_rss_bytes()
_aho._reset_aho_stats()
check_output(_filler(1000000), CheckOutputOptions(protected_fragments=_short_fragments(), secrets=False))
res["many"] = _aho._aho_stats()
res["rss"] = _peak_rss_bytes()
print(json.dumps(res))
"""


def test_memory_big_and_unique_fragments_and_short_fragment_shape_peak_rss_in_a_child_process() -> None:
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, "-I", "-c", _CHILD, str(REPO_ROOT / "python"), str(REPO_ROOT / "python" / "tests")],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-500:]
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res["big"]["builds"] == 0, "no automaton for the 20 KB fragment"
    assert res["uniq"]["builds"] == 0
    assert res["many"]["builds"] == 1 and res["many"]["scans"] <= 2

    def mb(v: int) -> float:
        return v / 1e6

    # Generous peak-RSS bounds (counted, not timed). The automaton for the 20 KB fragment alone would
    # need over 450 MB; holding the variants of 30 unique 10 KB fragments at once took 443 MB (HEAD 73 MB).
    assert mb(res["big_rss"]) < 300, mb(res["big_rss"])
    assert mb(res["uniq_rss"]) < 200, mb(res["uniq_rss"])
    assert res["uniq_peak"] < 3_000_000, res["uniq_peak"]
    assert mb(res["rss"]) < 800, mb(res["rss"])


def test_ac_12_5_evidence_check_output_timing_not_asserted(capsys: pytest.CaptureFixture[str]) -> None:
    shapes = {
        "A": (_many_fragments(), _filler(2100), 5),
        "B": (_one_big_fragment(CYR, 10000), _filler(2100), 3),
        "C": (_one_big_fragment(LAT, 10000), _filler(1980), 3),
        "D": (_many_fragments(), _filler(1_000_000), 1),
        "E": (_one_big_fragment(CYR, 10000), _filler(105_000), 1),
    }
    lines = []
    for name, (fragments, out, iters) in shapes.items():
        options = CheckOutputOptions(protected_fragments=fragments, secrets=False)
        check_output(out[:200], options)
        runs = []
        for _ in range(iters):
            t0 = time.perf_counter()
            check_output(out, options)
            runs.append(time.perf_counter() - t0)
        runs.sort()
        lines.append(f"# AC-12.5 py shape {name}: out={len(out)} median {runs[len(runs) // 2] * 1000:.0f} ms")
    with capsys.disabled():
        print("\n" + "\n".join(lines))
