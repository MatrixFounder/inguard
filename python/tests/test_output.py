"""Unit and golden corpus tests for `inguard.output`."""

from __future__ import annotations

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
from inguard.secrets import SecretOptions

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
