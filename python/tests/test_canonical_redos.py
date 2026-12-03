"""Unit and golden corpus tests for `inguard._canonical` and `inguard._redos`."""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path
import re
from types import MappingProxyType
from typing import Any
import warnings

import pytest
import yaml

from inguard._canonical import CanonicalError, canonical_json, sha256_canonical, sha256_utf8
from inguard._redos import (
    MAX_REGEX_LENGTH,
    RegexSafetyOptions,
    RegexSafetyResult,
    _check_regex_safety_cached,
    check_regex_safety,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS = json.loads((REPO_ROOT / "corpus" / "canonical_hash.json").read_text(encoding="utf-8"))

WB_L = "(?<![А-Яа-яЁёA-Za-z0-9_])"
WB_R = "(?![А-Яа-яЁёA-Za-z0-9_])"
GAP = "(?:[ \\t]*\\n[ \\t]*|[ \\t]+)"

SPECIAL_NUMBERS: dict[str, float] = {
    "NaN": math.nan,
    "Infinity": math.inf,
    "-Infinity": -math.inf,
}


def _make_nested_list(depth: int) -> Any:
    node: Any = 0
    for _ in range(depth):
        node = [node]
    return node


def test_e2e_canonical_hash_corpus_and_error_handling() -> None:
    """TC-E2E-01: _canonical matches every vector in corpus/canonical_hash.json."""
    for vec in CORPUS["vectors"]:
        actual_json = canonical_json(vec["input"])
        assert actual_json == vec["expected_canonical"], vec["id"]
        actual_hash = sha256_canonical(vec["input"])
        assert actual_hash == vec["expected_sha256"], vec["id"]
        assert sha256_utf8(actual_json) == vec["expected_sha256"], vec["id"]

    # Raw UTF-8 check: Cyrillic and emoji must NOT be \uXXXX-escaped
    ru = canonical_json({"ключ": "Привет 😀"})
    assert ru == '{"ключ":"Привет 😀"}'
    assert "\\u" not in ru

    # Non-canonical numbers rejected at root, inside dicts, and inside lists
    for key in CORPUS["non_canonical_numbers"]:
        bad = SPECIAL_NUMBERS[key]
        for payload in (bad, {"x": bad}, [1, bad]):
            with pytest.raises(CanonicalError) as exc_info:
                canonical_json(payload)
            assert exc_info.value.code == "non_canonical_number"
            with pytest.raises(CanonicalError) as exc_hash_info:
                sha256_canonical(payload)
            assert exc_hash_info.value.code == "non_canonical_number"

    # Every int goes through the IEEE-754 double value (JCS / JSON.parse parity)
    assert canonical_json(2**53) == "9007199254740992"
    assert canonical_json(2**53 + 1) == "9007199254740992"
    assert canonical_json(10**20) == "100000000000000000000"
    assert canonical_json(10**21) == "1e+21"
    assert canonical_json(10**23) == "1e+23"
    assert canonical_json(123456789012345678901234567890) == "1.2345678901234568e+29"
    with pytest.raises(CanonicalError) as exc_big:
        canonical_json(10**400)
    assert exc_big.value.code == "non_canonical_number"

    # Lone UTF-16 surrogates rejected identically in canonical_json (values & keys) and sha256_utf8
    for lone in ("\ud800", "\udfff", "ok\ud800tail"):
        with pytest.raises(TypeError):
            canonical_json(lone)
        with pytest.raises(TypeError):
            canonical_json({lone: 1})
        with pytest.raises(TypeError):
            sha256_utf8(lone)

    # Depth guard: 256 accepted, 257 rejected
    assert isinstance(canonical_json(_make_nested_list(256)), str)
    with pytest.raises(TypeError):
        canonical_json(_make_nested_list(257))

    # Tuples, MappingProxyType, booleans (not treated as ints), shared acyclic DAG, cycles, bad types
    assert canonical_json((True, False, 1, 0)) == "[true,false,1,0]"
    assert canonical_json(MappingProxyType({"b": 2, "a": 1})) == '{"a":1,"b":2}'
    shared = {"k": 1}
    assert canonical_json([shared, shared]) == '[{"k":1},{"k":1}]'

    cyclic: dict[str, Any] = {}
    cyclic["self"] = cyclic
    with pytest.raises(TypeError):
        canonical_json(cyclic)
    with pytest.raises(TypeError):
        canonical_json({1: "non-string-key"})
    with pytest.raises(TypeError):
        canonical_json({1, 2})
    with pytest.raises(TypeError):
        canonical_json(b"bytes")


def test_unit_astral_plane_key_sorting_utf16_order() -> None:
    """TC-UNIT-01: U+10000 (0xD800) precedes U+E000 (0xE000) under UTF-16 code-unit order."""
    obj = {"\ue000": "pua", "\U00010000": "astral"}
    assert canonical_json(obj) == '{"\U00010000":"astral","\ue000":"pua"}'


def test_unit_check_regex_safety_portable_dialect_and_redos() -> None:
    """TC-UNIT-02: check_regex_safety enforces AC-6.4 constructs, ReDoS guards, and bounded LRU."""
    assert MAX_REGEX_LENGTH == 512

    rejected_cases: list[tuple[str, RegexSafetyOptions | None, str]] = [
        ("", None, "empty_pattern"),
        ("a" * 513, None, "pattern_too_long"),
        ("😀" * 513, None, "pattern_too_long"),
        (r"\bбот\b", RegexSafetyOptions(lang="ru"), "word_boundary_ru"),
        (r"\Bбот", RegexSafetyOptions(lang="ru"), "word_boundary_ru"),
        (r"\p{L}+", None, "unicode_property_escape"),
        (r"\P{L}+", None, "unicode_property_escape"),
        (r"[\p{Nd}]+", None, "unicode_property_escape"),
        (r"\w+", None, "shorthand_char_class"),
        (r"\W+", None, "shorthand_char_class"),
        (r"\d+", None, "shorthand_char_class"),
        (r"\D+", None, "shorthand_char_class"),
        (r"[\w-]+", None, "shorthand_char_class"),
        (r"[\d]+", None, "shorthand_char_class"),
        (r"(?i)abc", None, "inline_flags"),
        (r"(?m)^abc", None, "inline_flags"),
        (r"(?i:abc)", None, "inline_flags"),
        (r"(?-i:abc)", None, "inline_flags"),
        (r"(a)\1", None, "backreference"),
        (r"(a)(b)\2", None, "backreference"),
        (r"(a)\k<name>", None, "named_backreference"),
        (r"(?P=name)", None, "named_backreference"),
        (r"(?<name>abc)", None, "named_capture_group"),
        (r"(?P<name>abc)", None, "named_capture_group"),
        (r"(?<=a+)b", None, "variable_width_lookbehind"),
        (r"(?<!a*)b", None, "variable_width_lookbehind"),
        (r"(?<=a?)b", None, "variable_width_lookbehind"),
        (r"(?<=a{1,3})b", None, "variable_width_lookbehind"),
        (r"(?<=(?:ab)+)c", None, "variable_width_lookbehind"),
        (r"(?<=a|bb)c", None, "variable_width_lookbehind"),
        (r"(a+)+", None, "nested_quantifier"),
        (r"(a*)+", None, "nested_quantifier"),
        (r"(a+)*", None, "nested_quantifier"),
        (r"(a{1,5})+", None, "nested_quantifier"),
        (r"([a-z]+)+", None, "nested_quantifier"),
        (r"((a+))+", None, "nested_quantifier"),
        (r"(a+){2,}", None, "nested_quantifier"),
        (r"(a?)+", None, "nested_quantifier"),
        (r"(?:a?b?)+", None, "nested_quantifier"),
        # B-1 regressions: optional atoms inside repeated groups / finite repeats
        (r"(a?a)+$", None, "nested_quantifier"),
        (r"(a?a?a)+$", None, "nested_quantifier"),
        (r"([a-z]?[a-z])+$", None, "nested_quantifier"),
        (r"((?:a|b)?a)+$", None, "nested_quantifier"),
        (r"(a?){24}a{24}", None, "nested_quantifier"),
        (r"(a?){2,24}a{24}", None, "nested_quantifier"),
        # Overlapping alternations + M-1 regressions (Python `\r` in `.`, Unicode `\s`)
        (r"(a|aa)+", None, "overlapping_alternation"),
        (r"((a|aa))+", None, "overlapping_alternation"),
        (r"(?:x|(a|aa))+", None, "overlapping_alternation"),
        (r"(a|ab)*", None, "overlapping_alternation"),
        (r"(ab|a){2,}", None, "overlapping_alternation"),
        (r"([a-z]|[a-c])+", None, "overlapping_alternation"),
        (r"(a|.)+", None, "overlapping_alternation"),
        (r"^(\r|.)+x$", None, "overlapping_alternation"),
        ("^(\\s|\u3000)+x$", None, "overlapping_alternation"),
        ("(\\s|\u0085)+", None, "overlapping_alternation"),
        ("(\\S|\u0085)+", None, "overlapping_alternation"),
        # B-2 regressions: `{,n}`, non-portable escapes, unescaped `{`/`}`/`]`, `[\s-a]`, `[]a]`
        (r"(a{,3})+$", None, "invalid_syntax"),
        (r"(?<=a{,3})b", None, "invalid_syntax"),
        (r"a{,999999}", None, "invalid_syntax"),
        (r"a{b}", None, "invalid_syntax"),
        (r"a]b", None, "invalid_syntax"),
        (r"[[a]]", None, "invalid_syntax"),
        (r"[]a]", None, "invalid_syntax"),
        (r"[^]a]", None, "invalid_syntax"),
        (r"[\s-a]", None, "invalid_syntax"),
        (r"\q", None, "invalid_syntax"),
        (r"\00", None, "invalid_syntax"),
        (r"[\1]", None, "invalid_syntax"),
        (r"[\B]", None, "invalid_syntax"),
        (r"\-", None, "invalid_syntax"),
        (r"\a", None, "non_portable_escape"),
        (r"\z", None, "non_portable_escape"),
        (r"\ud83d\ude00", None, "non_portable_escape"),
        (r"\u00", None, "invalid_syntax"),
        # M2: static polynomial rule
        (r"a*a*a*a*a*a*b", None, "polynomial_backtracking"),
        (r".*.*.*.*.*=", None, "polynomial_backtracking"),
        (r"[a-z]*[a-z]*[a-z]*[a-z]*[a-z]*!", None, "polynomial_backtracking"),
        (r"a+a+b", None, "polynomial_backtracking"),
        (r"a*b?a*c", None, "polynomial_backtracking"),
        (r"[a-z]+\s*[a-z]+x", None, "polynomial_backtracking"),
        (r"x.*\s*y", None, "polynomial_backtracking"),
        # R1: repeats hidden in groups/alternations, absorbable separators, large bounded repeats
        (r"(a*)(a*)(a*)(a*)(a*)(a*)b", None, "polynomial_backtracking"),
        (r".*a.*a.*a.*a.*a.*b", None, "polynomial_backtracking"),
        (r"a{0,999}a{0,999}a{0,999}a{0,999}a{0,999}b", None, "polynomial_backtracking"),
        (r"(?:a*|x)(?:a*|y)(?:a*|z)(?:a*|w)(?:a*|v)!", None, "polynomial_backtracking"),
        (r"(?:x|a+)(?:y|a+)(?:z|a+)(?:w|a+)(?:v|a+)!", None, "polynomial_backtracking"),
        (r"(?:a+b?)(?:a+b?)(?:a+b?)(?:a+b?)!", None, "polynomial_backtracking"),
        # X1: chains of bounded repeats (product of range sizes > 10^4)
        ("a?" * 14 + "a" * 14, None, "polynomial_backtracking"),
        ("a?" * 28 + "a" * 28, None, "polynomial_backtracking"),
        ("a{0,32}" * 6 + "b", None, "polynomial_backtracking"),
        ("a{1,32}" * 6 + "b", None, "polynomial_backtracking"),
        (".{0,32}" * 5 + "=", None, "polynomial_backtracking"),
        ("a{0,30}b?" * 5 + "x", None, "polynomial_backtracking"),
        ("(?:x|a{0,32})" * 5 + "!", None, "polynomial_backtracking"),
        (r"a{1,32}b?a{1,32}b?a{1,32}b?a{1,32}x", None, "polynomial_backtracking"),
        # X2: trailing overlap is not counted, but a required tail after it still rejects
        (r"\S+@\S+\.\S+", None, "polynomial_backtracking"),
        # X3: partially overlapping separators are absorbed
        (r"a*[ab]a*[ab]a*[ab]a*[ab]a*[ab]a*c", None, "polynomial_backtracking"),
        (r"[a-c]*[a-z][a-c]*[a-z][a-c]*[a-z][a-c]*[a-z][a-c]*!", None, "polynomial_backtracking"),
        (r"a+b?a+b?a+b?a+b?a+x", None, "polynomial_backtracking"),
        (r"(?:xy)+(?:xy)+(?:xy)+(?:xy)+(?:xy)+q", None, "polynomial_backtracking"),
        (r"(?:x|y)z?(?:x|y)+z?(?:x|y)+z?(?:x|y)+q", None, "polynomial_backtracking"),
        (r"(?:да)+(?:да)+(?:да)+(?:да)+(?:да)+!", None, "polynomial_backtracking"),
        (r"\Afoo\Z", None, "non_portable_escape"),
        (r"a{1001}", None, "quantifier_too_large"),
        (r"a+??", None, "invalid_syntax"),
        (r"a+{2}", None, "invalid_syntax"),
        (r"[unterminated", None, "invalid_syntax"),
        (r"(unclosed", None, "invalid_syntax"),
        ("trailing\\", None, "invalid_syntax"),
    ]

    for pattern, opts, expected_reason in rejected_cases:
        res = check_regex_safety(pattern, opts)
        assert res == RegexSafetyResult(ok=False, reason=expected_reason), (pattern, res)

    accepted_cases: list[tuple[str, RegexSafetyOptions | None]] = [
        ("a" * 512, None),
        ("😀" * 512, None),
        (r"\\bбот", RegexSafetyOptions(lang="ru")),
        (r"\bhello\b", RegexSafetyOptions(lang="en")),
        (r"(?<![А-Яа-яЁёA-Za-z0-9_])бот", RegexSafetyOptions(lang="ru")),
        (r"(?<=abc)d", None),
        (r"(?<=ab|cd)e", None),
        (r"(?<=a{3})b", None),
        (r"(a+)?", None),
        (r"(a?)?", None),
        (r"(a|aa)?", None),
        (r"(?:a{2})+", None),
        (r"(a|b)+", None),
        (r"(foo|bar)+", None),
        (r"(foo|faz)+", None),
        (r"(a|[^a])+", None),
        (r"[a\-z]+", None),
        ("[😀-🙏]+", None),
        (r"[+*?()\b]+", RegexSafetyOptions(lang="ru")),
        (r"\u0041", None),
        # R2: exact JS \s / \S sets must not overlap
        (r"Bearer\s+\S+", None),
        (r"token\s*[:=]\s*\S+", None),
        (r"\S+\s+\S+", None),
        (r"[A-Za-z0-9_]+\s*=\s*\S+", None),
        (r"a{3}a{3}a{40}b", None),
        # X1/X2 realistic accepts
        (r"a?a?a?a?a?aaaaa", None),
        (r"a{0,5}a{0,5}b", None),
        (r".*secret.*", None),
        (r"^.*password.*$", None),
        (r"[^@\s]+@[^@\s]+\.[^@\s]+", None),
        (r"(?:api|secret)[_-]?key\s*[:=]\s*\S{16,64}", None),
        (r"^https://[a-z0-9.-]+/", None),
        (r"[\u0430-\u044f]+x", None),
        (r"a*b+a*", None),
        (r"a+ba+", None),
        (r"a*\s+a*", None),
        (r"\s*foo\s*bar", None),
    ]

    for pattern, opts in accepted_cases:
        res = check_regex_safety(pattern, opts)
        assert res == RegexSafetyResult(ok=True, reason=None), (pattern, res)
        assert re.compile(pattern) is not None

    # Cache key separation by `lang`
    assert check_regex_safety(r"\bcache_lang_sep", RegexSafetyOptions(lang="en")) == (
        RegexSafetyResult(ok=True)
    )
    assert check_regex_safety(r"\bcache_lang_sep", RegexSafetyOptions(lang="ru")) == (
        RegexSafetyResult(ok=False, reason="word_boundary_ru")
    )

    # All 16 shipped rules from ru-core.yaml and en-core.yaml (expanded) must pass
    for rel in ("assets/rules/ru-core.yaml", "assets/rules/en-core.yaml"):
        doc = yaml.safe_load((REPO_ROOT / rel).read_text(encoding="utf-8"))
        for rule in doc["rules"]:
            expanded = (
                rule["pattern"]
                .replace("{{WB_L}}", WB_L)
                .replace("{{WB_R}}", WB_R)
                .replace("{{GAP}}", GAP)
            )
            res = check_regex_safety(expanded, RegexSafetyOptions(lang=doc["lang"]))
            assert res == RegexSafetyResult(ok=True), (rel, rule["id"], res)

    # Prove bounded 1024-entry LRU behavior, eviction, and oversized non-pollution
    _check_regex_safety_cached.cache_clear()
    assert _check_regex_safety_cached.cache_info().maxsize == 1024

    assert check_regex_safety("lru_hot_py").ok is True
    assert check_regex_safety("lru_cold_py").ok is True
    info_before_hit = _check_regex_safety_cached.cache_info()
    assert check_regex_safety("lru_hot_py").ok is True
    assert _check_regex_safety_cached.cache_info().hits == info_before_hit.hits + 1

    for i in range(1022):
        assert check_regex_safety(f"lru_fill_py_{i}").ok is True
    assert _check_regex_safety_cached.cache_info().currsize == 1024

    # Touch hot -> evictor evicts cold (not hot)
    hits_before_touch = _check_regex_safety_cached.cache_info().hits
    assert check_regex_safety("lru_hot_py").ok is True
    assert _check_regex_safety_cached.cache_info().hits == hits_before_touch + 1
    assert check_regex_safety("lru_evictor_py").ok is True
    assert _check_regex_safety_cached.cache_info().currsize == 1024

    hits_check = _check_regex_safety_cached.cache_info().hits
    assert check_regex_safety("lru_hot_py").ok is True
    assert _check_regex_safety_cached.cache_info().hits == hits_check + 1

    misses_check = _check_regex_safety_cached.cache_info().misses
    assert check_regex_safety("lru_cold_py").ok is True
    assert _check_regex_safety_cached.cache_info().misses == misses_check + 1

    # Oversized (> 512) patterns must NOT pollute or touch the LRU cache
    info_before_over = _check_regex_safety_cached.cache_info()
    for i in range(1100):
        res = check_regex_safety("a" * 513 + str(i))
        assert res == RegexSafetyResult(ok=False, reason="pattern_too_long")
    assert _check_regex_safety_cached.cache_info() == info_before_over

    # Zero subprocess spawning: _redos.py must not import subprocess
    src = (REPO_ROOT / "python" / "inguard" / "_redos.py").read_text(encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("error", SyntaxWarning)
        tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name != "subprocess" for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "subprocess"


def test_float_and_int_subclasses_use_base_value() -> None:
    """B2: subclasses with custom repr/str serialize through the IEEE-754 value."""

    class WeirdFloat(float):
        def __repr__(self) -> str:
            return "WeirdFloat(<<)"

        __str__ = __repr__

    class WeirdInt(int):
        def __repr__(self) -> str:
            return "WeirdInt(<<)"

        __str__ = __repr__

    assert canonical_json(WeirdFloat(1.5)) == "1.5"
    assert canonical_json(WeirdFloat(1e21)) == "1e+21"
    assert canonical_json(WeirdInt(7)) == "7"
    assert canonical_json(WeirdInt(2**60)) == "1152921504606847000"
    assert canonical_json([True, False, 1e21, -0.0]) == "[true,false,1e+21,0]"

    np = pytest.importorskip("numpy")
    assert canonical_json(np.float64(1.5)) == "1.5"
    assert canonical_json({"x": np.float64(1e21)}) == '{"x":1e+21}'
    assert canonical_json(np.float64(-0.0)) == "0"
    with pytest.raises(CanonicalError):
        canonical_json(np.float64("nan"))


def test_lang_is_case_insensitive() -> None:
    """M2: `lang='RU'` behaves like `'ru'`."""
    assert check_regex_safety(r"\bfoo", RegexSafetyOptions(lang="RU")) == RegexSafetyResult(
        ok=False, reason="word_boundary_ru"
    )


def test_compile_portable_ecma_regex_js_semantics() -> None:
    """Shared helper: JS-identical `\\s`, `.`, `$` semantics under Python `re`."""
    from inguard._redos import compile_portable_ecma_regex

    assert compile_portable_ecma_regex(r"a\sb").search("a\ufeffb")
    assert compile_portable_ecma_regex(r"a[\s]b").search("a\u2029b")
    assert not compile_portable_ecma_regex(r"a\Sb").search("a\ufeffb")
    assert compile_portable_ecma_regex(r"a[\S]b").search("a-b")
    assert not compile_portable_ecma_regex(r"a.b").search("a\u2028b")
    assert compile_portable_ecma_regex(r"a.b").search("a\x0bb")
    assert not compile_portable_ecma_regex(r"b$").search("b\n")
    assert compile_portable_ecma_regex(r"^b").search("b")


def test_lang_normalization_trim_lower_primary_subtag() -> None:
    """Minor 2: ' ru', 'ru-RU', 'RU_ru' apply the RU word-boundary ban; 'en-US' does not."""
    for lang in (" ru", "ru-RU", "RU_ru", "\tRu\n", "\u00a0ru", "\u3000RU\ufeff"):
        assert check_regex_safety(r"\bfoo", RegexSafetyOptions(lang=lang)) == RegexSafetyResult(  # type: ignore[arg-type]
            ok=False, reason="word_boundary_ru"
        ), lang
    assert check_regex_safety(r"\bfoo", RegexSafetyOptions(lang="en-US")).ok is True  # type: ignore[arg-type]


# Task 002-35 (AD-13, rule C-2): delimiter-guarded repeats. Written independently of
# `corpus/redos.json`: (pattern, reason), where `None` means accepted. `D` is an unquantified
# single-character atom at the start or end of the body, outside every optional quantifier and
# alternation branch, with a set disjoint from every other body element.
DELIMITER_CASES: list[tuple[str, str | None]] = [
    # AC-13.1 accepts (TC-E2E-01)
    (r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", None),
    (r"^[a-z]+(?:-[a-z]+)*$", None),
    ("(a?b)+", None),
    # TC-UNIT-02: the group's leading set is D, not the union of the body sets. A required `!`
    # after the group makes a union leading set overlap the preceding `[a-z]+` and reject.
    ("^[a-z]+(?:-[a-z]+)*!", None),
    # condition 3: variable-length elements pairwise disjoint; a fixed-length element may overlap
    # anything only before the first or after the last variable-length element
    (r"(?:[a-z]+[0-9]+-)+", None),
    (r"(?:a[a-z]+-)+", None),
    (r"(?:[a-z]+a-)+", None),
    (r"(?:a?b?-)+", None),
    # accepted by the rule: negated class, groups around the body, leading D, class and escape D
    (r"(?:[^.]+\.)+", None),
    ("(?:([a-z]+)-)+", None),
    ("(?:(?:[a-z]+)-)+", None),
    ("(?:-[a-z]+)+", None),
    ("(?:[a-z]+[-_])+", None),
    (r"(?:[a-z]+\s)+", None),
    (r"(?:[a-z]+\.)+", None),
    (r"(?:\n+.)+", None),
    ("(?:-[a-z]+_)+", None),
    ("(?:[a-z]*-)+", None),
    ("(?:[a-z]+-)*", None),
    ("(?:[a-z]+-){2,}", None),
    # only the last (first) character of `ab` is the single-character atom `D`; `a` is another element
    ("(?:[0-9]+ab)+", None),
    ("(?:ab[0-9]+)+", None),
    # no flag handling: sets are case-sensitive (inline flags are rejected; callers compile with `u`/`gu`)
    ("(?:[a-z]+A)+", None),
    # neighbour rule: the group trails with `D` and with its leading set (another iteration can follow)
    ("(?:[a-z]+-)+[a-z]+", None),
    ("(?:[a-z]+-){0,2}[a-z]+", None),
    ("(?:[a-z]+-)+[a-z]*x", "polynomial_backtracking"),
    # AC-13.3 rejects through this rule
    (r"(?:[0-9]+\.?)+", "nested_quantifier"),
    (r"(?:[a-z.]+\.)+", "nested_quantifier"),
    (r"(?:[a-z]+\s?)*", "nested_quantifier"),
    (r"(?:\w+\s?)*", "shorthand_char_class"),
    # D overlaps another element
    ("(?:[a-z]+ab)+", "nested_quantifier"),
    (r"(?:.+\.)+", "nested_quantifier"),
    ("(?:[a-z]+.)+", "nested_quantifier"),
    # D is not required, or not a single unquantified atom
    ("(?:[a-z]+(?:-|_))+", "nested_quantifier"),
    ("(?:-|[a-z]+)+", "nested_quantifier"),
    ("(?:[a-z]+-?)+", "nested_quantifier"),
    ("(?:[a-z]+-{1,2})+", "nested_quantifier"),
    ("(?:[a-z]+-+)+", "nested_quantifier"),
    ("(?:[a-z]+-{1})+", "nested_quantifier"),
    ("(?:(?:[a-z]+-))+", "nested_quantifier"),
    ("(?:(?:[a-z]+)+-)+", "nested_quantifier"),
    # condition 3 fails: ambiguous iteration (exponential on a failing input)
    (r"(?:a?a?a?-)+", "nested_quantifier"),
    (r"(?:[a-z]+[a-z]?-)+", "nested_quantifier"),
    (r"(?:[a-z]+[0-9]?[a-z]+-)+", "nested_quantifier"),
    (r"(?:(?:a?a?)-)+", "nested_quantifier"),
    (r"(?:[a-z]?x[a-z]?-)+", "nested_quantifier"),
    (r"(?:a?[ab]?-)+", "nested_quantifier"),
    (r"(?:[0-9]{1,3}[0-9]{1,2}\.)+", "nested_quantifier"),
    # D at both ends: the other end overlaps D
    ("(?:-[a-z]+-)+", "nested_quantifier"),
    # lookarounds in the body: no `D` (the check did not accept these before)
    ("(?:(?=a)[a-z]+-)+", "nested_quantifier"),
    ("(?:-[a-z]+(?=x))+", "nested_quantifier"),
    ("(?:[a-z]+(?=x)-)+", "nested_quantifier"),
    ("(?:[a-z]+-(?!x))+", "nested_quantifier"),
    ("(?:(?<![0-9])-[a-z]+)+", "nested_quantifier"),
    # review round 1: fixed element between variable ones, optional over nullable, consecutive groups
    (r"(?:a+[ab]b+-)+", "nested_quantifier"),
    (r"^(?:[a-z]+[a-z0-9][0-9]+-)+$", "nested_quantifier"),
    (r"(?:-a+[ab]b+)+", "nested_quantifier"),
    (r"(?:(?:a?)?-)+", "nested_quantifier"),
    (r"(?:[a-z]+-)+(?:[a-z]+-)+!", "polynomial_backtracking"),
    (r"(?:-[a-z]+)+(?:-[a-z]+)+!", "polynomial_backtracking"),
    (r"(?:x{1,2}0)+(?:x{1,2}0)+!", "polynomial_backtracking"),
    (r"(?:[a-z]+-)+[a-z]+-[a-z-]*!", "polynomial_backtracking"),
    (r"[a-z-]*-(?:[a-z]+-)+$", "polynomial_backtracking"),
    (r"\S+[^a](?:[0-9]+[x-])+!", "polynomial_backtracking"),
    (r"(?:(?:a+)?-)+", None),
    (r"(?:[a-z]+-)+(?:[0-9]+_)+!", None),
    # the trailing set is `D` plus the leading set `a`, not the union of the body sets; `[0-9]*`
    # overlaps neither (kills the trailing-union mutant)
    ("(?:a+[0-9]+-)+[0-9]*x", None),
    # B-4: a body ending in a bounded repeat recurs at every iteration boundary
    (r"(?:-a?)+(?:a-+)+!", "polynomial_backtracking"),
    (r"(?:\s[ab]?)+(?:a\n+)+!", "polynomial_backtracking"),
    (r"(?:-[a-z]{0,3})+(?:ab-+)+!", "polynomial_backtracking"),
    (r"(?:-a?)+a-+!", None),
    # other rules keep their reason codes
    (r"(?:(a)\1-)+", "backreference"),
    (r"(?:[a-z]+\-)+", "invalid_syntax"),
    (r"(?:\w+\s)+", "shorthand_char_class"),
    (r"(?:[a-z]+\p{Zs})+", "unicode_property_escape"),
    ("(?:a*a*-)+", "nested_quantifier"),
    # neighbour overlap on the group as a whole
    ("[a-z-]+(?:-[a-z]+)*", "polynomial_backtracking"),
    ("[a-z-]+(?:-[a-z]+)*x", "polynomial_backtracking"),
    ("[a-z-]+(?:-[a-z]+)*$", "polynomial_backtracking"),
    ("[a-z]*(?:[a-z]+-)+", "polynomial_backtracking"),
    ("(?:[a-z]+-)+-*x", "polynomial_backtracking"),
]


@pytest.mark.parametrize(("pattern", "reason"), DELIMITER_CASES)
def test_unit_01_delimiter_guarded_repeats(pattern: str, reason: str | None) -> None:
    """TC-UNIT-01 (002-35): only the AD-13 shape is accepted; reason codes are stable."""
    res = check_regex_safety(pattern)
    if reason is None:
        assert res == RegexSafetyResult(ok=True), pattern
    else:
        assert res == RegexSafetyResult(ok=False, reason=reason), pattern


def test_e2e_01_redos_corpus_yields_expected_safe() -> None:
    """TC-E2E-01 (002-35): every vector of corpus/redos.json yields `expected_safe`."""
    corpus = json.loads((REPO_ROOT / "corpus" / "redos.json").read_text(encoding="utf-8"))
    ids = [v["id"] for v in corpus["vectors"]]
    assert len(set(ids)) == len(ids)
    for v in corpus["vectors"]:
        assert isinstance(v["expected_safe"], bool), v["id"]
        assert check_regex_safety(v["pattern"]).ok is v["expected_safe"], v["id"]
    by_pattern = {v["pattern"]: v["expected_safe"] for v in corpus["vectors"]}
    for p in (r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", "^[a-z]+(?:-[a-z]+)*$", "(a?b)+"):
        assert by_pattern[p] is True, p
    for p in (r"(?:[0-9]+\.?)+", r"(?:[a-z.]+\.)+", r"(?:[a-z]+\s?)*", r"(?:\w+\s?)*"):
        assert by_pattern[p] is False, p


# Task 002-40 (SEC-19): the sound crossing test, fixed-width absorption and assertions as required
# elements. Pinned independently of the corpus.
SEC19_CASES: list[tuple[str, str | None]] = [
    ("[a-z]*[a-z]{2}[a-z]*!", "polynomial_backtracking"),
    ("[a-z]*(?:ab)[a-z]*!", "polynomial_backtracking"),
    ("a+a+$", "polynomial_backtracking"),
    (r"a+a+\b", "polynomial_backtracking"),
    ("a+a+(?=x)", "polynomial_backtracking"),
    ("[a-z-]*-(?:a-)+$", "polynomial_backtracking"),
    ("^a*a*a*$", "polynomial_backtracking"),
    ("(?:a*-)+-+$", "polynomial_backtracking"),
    ("(?:b*a)+a+$", "polynomial_backtracking"),
    (r"\S+[^a][0-9]+!", "polynomial_backtracking"),
    (r"\S+[^a](?:1x)+!", "polynomial_backtracking"),
    ("[ab-]*[a-]-*!", "polynomial_backtracking"),
    ("(?:[ab]{0,2}-)+[a-]-*!", "polynomial_backtracking"),
    ("[a-z]+-[0-9]+", None),
    (r"\S+ [0-9]+", None),
    ("^.*password.*$", None),
    (".*secret.*", None),
    (r"[ \t>]*>[ \t]*x", None),
    ("(?:[a-z]+-)+[a-z]+", None),
    ("[a-z-]*-((?:a-)+)$", "polynomial_backtracking"),
    ("[ab-]*-(?:(?:a-)+)!", "polynomial_backtracking"),
    ("a+a+(?:x|$)", "polynomial_backtracking"),
    (".*secret.*(?:$)", "polynomial_backtracking"),
    ("^a*a*b*b*$", "polynomial_backtracking"),
    ("^.*.*(?=.*x)", "polynomial_backtracking"),
    (".*(?=.*x)", "polynomial_backtracking"),
    ("a*(?=a*x)", "polynomial_backtracking"),
    (".*secret.*$", "polynomial_backtracking"),
    (r"^\s*(.*?)\s*$", "polynomial_backtracking"),
    (r"\S+@\S+$", "polynomial_backtracking"),
    (".*token=.*$", "polynomial_backtracking"),
    ("[ab]+[ab]+(?<=a)", "polynomial_backtracking"),
    ("^a*a*(?=.*x)", "polynomial_backtracking"),
    # the fixed prefix before a lookahead's repeat must be absorbable by the open run
    ("a*(?=b.*x)", None),
    ("a*(?:b(?=.*x))", None),
    (".*(?:b(?=.*x))", "polynomial_backtracking"),
    (r"(?:[a-z0-9]+\.)+[a-z]{2,}$", None),
    (r"(?:[a-z0-9-]+\.)+[a-z]{2,}\b", None),
    (r"[a-z0-9._%+-]+@(?:[a-z0-9-]+\.)+[a-z]{2,}\b", None),
    (r"(?:[a-z]+\s)+[a-z]+$", None),
    (r"(?:[a-z]+-)+[a-z]+\b", None),
    ("^(?=.*[0-9])(?=.*[a-z]).{8,}$", None),
    ("(?=.*password).*", None),
    ("[a-z]+(?=-[0-9]+)", None),
    (r"\S+(?=\s|$)", None),
    ("secret.*$", None),
    ("token=.*$", None),
    (r"^(?:[a-z0-9-]+\.)+[a-z]{2,}$", None),
    (".*(?=b.*x)", "polynomial_backtracking"),
    (".*(?:(?=.*x))", "polynomial_backtracking"),
    (".*(?:y|(?=.*x))", "polynomial_backtracking"),
    (".*(?=(?=.*x))", "polynomial_backtracking"),
    ("a*(?<=(?=a*x)a)", "polynomial_backtracking"),
    ("^a*a*(?=(?=.*x))", "polynomial_backtracking"),
    ("^a*a*(?<=(?=.*x)a)", "polynomial_backtracking"),
    ("(?:a(?=.*x))*!", "polynomial_backtracking"),
    ("^a*a*(?=b*x)", None),
    ("^a*a*(?=[^a]*x)", None),
    ("^(?=.*[0-9]).*password.*$", None),
    (r".*secret.*(?=\s|$)", None),
    (".*secret.*(?![a-z0-9])", None),
    (r"password\s*[:=]\s*.+(?=\s|$)", None),
    (r"[^\s@]+@[^\s@]+\.[^\s@]+(?![a-z0-9])", None),
    ("^a*a*", None),
    ("[a-z]+-[0-9]+$", None),
    ("a+a+", None),
]

# 36 x `[a-z]*[a-z]{2}` + `[a-z]*!` (511 characters): degree 37.
SEC19_GROUPS_36 = "[a-z]*[a-z]{2}" * 36 + "[a-z]*!"


@pytest.mark.parametrize(("pattern", "reason"), SEC19_CASES)
def test_unit_01_sec19_crossing_and_assertions(pattern: str, reason: str | None) -> None:
    """TC-UNIT-01 (002-40): SEC-19 rejects and the accepted side of the rules."""
    res = check_regex_safety(pattern)
    if reason is None:
        assert res == RegexSafetyResult(ok=True), pattern
    else:
        assert res == RegexSafetyResult(ok=False, reason=reason), pattern


def test_unit_01_sec19_36_groups() -> None:
    """TC-UNIT-01 (002-40): the 36-group pattern is generated, not stored."""
    assert len(SEC19_GROUPS_36) == 511
    assert check_regex_safety(SEC19_GROUPS_36) == RegexSafetyResult(
        ok=False, reason="polynomial_backtracking"
    )


# Task 003-03 (AD-14, rule C-2 rules 1 to 10): the vectors of AC-4.3, pinned independently of
# `corpus/redos.json` (Task 003-04 copies the ids and patterns into the corpus). `(id, pattern,
# reason)`, where `None` means accepted. The tests below carry EXPECTED_FAIL_REASON in the red run:
# the library at `0efbcf9` gives the opposite verdict for 37 rows.
PB = "polynomial_backtracking"

# 32 and 33 distinct literal characters (rule 10 vectors).
L32 = "0123456789ABCDEFGHIJKLMNOPQRSTUV"
L33 = L32 + "W"
_LET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _groups_n(n: int) -> str:
    """`n` optional groups `(?:xy*)?` with distinct letters."""
    return "".join(f"(?:{_LET[2 * i]}{_LET[2 * i + 1]}*)?" for i in range(n))


T3_CASES: list[tuple[str, str, str | None]] = [
    ("reject-t3-sec19-gap4-class-bounded-group", "[ab-]*[-b]{1,3}(?:a-b)+!", PB),
    ("reject-t3-sec19-gap4-group-bounded-group", "(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!", PB),
    ("reject-t3-sec19-gap4-groups-bounded-run", "(?:-a*){2,}a{1,3}(?:--*a){2,}!", PB),
    ("reject-t3-sec19-gap4-dot-star-alternation", ".*(?:password|secret).*$", PB),
    ("reject-t3-sec19-gap6-rotation", "(?:ab)+a(?:ba)+!", PB),
    ("reject-t3-sec19-gap6-rotation-dollar", "(?:a-)+a*(?:-a)*$", PB),
    ("reject-t3-sec19-res7-dot-star-group-dollar", ".*(secret.*)$", PB),
    ("reject-t3-sec19-res7-dot-star-group-x", ".*(b.*)x", PB),
    ("reject-t3-sec19-res7-nonspace-group-dollar", r"\S+(@\S+)$", PB),
    ("reject-t3-sec19-res7-class-group-bang", "[a-z]*([a-z]{2}[a-z]*)!", PB),
    ("reject-t3-sec19-res8-letter-group", "a*(a*b)", PB),
    ("reject-t3-sec19-res8-dot-star-group", ".*(.*x)", PB),
    ("reject-t3-sec19-res8-nonspace-group", r"\S+(\S+@)", PB),
    ("reject-t3-sec19-res9-lookahead-bounded", ".*(?=c{1,3}.*x)", PB),
    ("reject-t3-sec19-res9-group-lookahead", ".*(?:c{1,3}(?=.*x))", PB),
    ("reject-t3-sec19-res9-lookahead-alternation", ".*(?=(?:password|secret).*x)", PB),
    ("reject-t3-sec19-d13-absorbed-before-pair", ".*x[a]*[a]*!", PB),
    ("reject-t3-sec19-d13-alternation-group", "a*(?:a*b|c)", PB),
    ("reject-t3-sec19-d13-optional-group", ".*(?:secret.*)?$", PB),
    ("reject-t3-sec19-d13-optional-trailing-repeat", "(?:[ab]b+)?b+$", PB),
    ("reject-t3-sec19-d13-rotation-by-two", "(?:abc)+ab(?:cab)+!", PB),
    ("reject-t3-sec19-rule9-optional-trailing-bang", "(?:[ab-]b+)?b+!", PB),
    ("reject-t3-sec19-n1-nullable-branch-rotation", "(?:ba)+(?:b?a|z)(?:ba)+!", PB),
    ("reject-t3-sec19-n1-nullable-branch-carry", "a*(?:ab?|z)a*!", PB),
    ("reject-t3-sec19-walkstop-group", "(?:-xa*){2,}(?:" + "a" * 16 + "-(?:xa*-)+y|z)!", PB),
    ("reject-t3-sec19-walkstop-lookahead", "(?:-xa*){2,}(?=" + "a" * 16 + "-(?:xa*-)+y)!", PB),
    ("reject-t3-sec1-false-rule6-reading", "(?:-a*){1,3}a{1,3}-(?:-*a)+!", PB),
    ("reject-t3-sec1-false-quadratic-optional", "(?:xb+)?b+$", PB),
    ("reject-t3-sec1-false-chain-33", "".join(c + "?" for c in L33), PB),
    ("reject-t3-sec1-false-groups-17", _groups_n(17), PB),
    ("reject-t3-sec1-false-paths-65", "a*(?:" + "|".join(["b*c"] * 65) + ")", PB),
    ("reject-t3-sec1-false-walk-17th", ".*(?:" + "a" * 16 + "-a*x|z)!", PB),
    ("reject-t3-guard-group-wrapped-head", "(.*secret).*$", PB),
    ("reject-t3-guard-noncapture-wrapped-head", "(?:.*secret).*$", PB),
    ("reject-t3-guard-whole-set-pin", "[ab]*b(?:ab)+!", PB),
    ("reject-t3-guard-trailing-count", "a*(?:a?b{0,5}|z)b+!", PB),
    ("reject-t3-guard-absorbed-cap-33rd", ".*" + L32 + "Z[0-9A-V]*!", PB),
    ("reject-t3-guard-b1-inner-group-trailing", "(?:-(?:a+a)b+)+b+!", PB),
    ("accept-t3-ac14-disjoint-bounded-separator", "[a-z]+[0-9]{1,3}[a-z]+!", None),
    ("accept-t3-ac14-end-guard-lookahead", r".*(?:password|secret).*(?=\s|$)", None),
    ("accept-t3-ac14-anchored-pair", "^.*(?:password|secret).*$", None),
    ("accept-t3-ac34-anchor-in-leading-group", "(^.*)(?:password|secret).*$", None),
    ("accept-t3-b1-guard-inner-group", "(?:-(?:a+a)b+)+", None),
    ("accept-t3-b1-guard-inner-groups-dollar", "(?:(?:[ab]*a)c+(?:c)-)+$", None),
    ("accept-t3-ac14-lookahead-no-open-repeat", ".*(?=c{1,3}x)", None),
    ("accept-t3-ac22-separator-outside-group", "(?:ab)+c(?:ba)+!", None),
    ("accept-t3-ac22-separator-not-iteration-start", "(?:ab)+b(?:ba)+!", None),
    ("accept-t3-ac33-pinned-group", "[a-z]+(-[0-9]+)", None),
    ("accept-t3-ac33-literal-group", ".*(secret)", None),
    ("accept-t3-ac33-open-end-group", ".*(.*)", None),
    ("accept-t3-ac33-group-then-x", "(.*b)x", None),
    ("accept-t3-near-inlined-separator", "a+(?:-a)[ab]*x!", None),
    ("accept-t3-near-pinned-bounded-dot", r"[^\n]{0,60}?five[ \t]+of[ \t]+six", None),
    ("accept-t3-near-chain-emptied", "[ab-]*[-b]{1,3}x(?:a-b)+!", None),
    ("accept-t3-near-bounded-word-run", r"[ \t]*[^\n]{0,30}(?:word|words)[^\n]*!", None),
    ("accept-t3-path-branch-group", "(?:ab)+(?:b(?:ab)+|q)!", None),
    ("accept-t3-path-flat", "(?:ab)+b(?:ab)+!", None),
    ("accept-t3-path-lookahead", "(?:ab)+(?=b(?:ab)+!)", None),
    ("accept-t3-optb-bounded-group", "(?:ab){1,40}[a-][-b]*!", None),
    ("accept-t3-optb-quadratic-guard", "(?:a-)*a?-{0,40}!", None),
    ("accept-t3-n4-req-class-b", "(?:[ab]b)+a*!", None),
    ("accept-t3-n4-req-class-x", "(?:.x)+y*!", None),
    ("accept-t3-cap-chain-32", "".join(c + "?" for c in L32), None),
    ("accept-t3-cap-groups-16", _groups_n(16), None),
    ("accept-t3-cap-paths-64", "a*(?:" + "|".join(["b*c"] * 64) + ")", None),
    ("accept-t3-cap-absorbed-32-literals", ".*" + L32, None),
    ("accept-t3-cap-absorbed-33-literals", ".*" + L33, None),
    ("accept-t3-cap-absorbed-32nd-pin", ".*" + L32[:31] + "Z[0-9A-U]*!", None),
    ("accept-t3-cap-walk-15", ".*(?:" + "a" * 15 + "-a*x|z)!", None),
]


def _verdict(pattern: str) -> RegexSafetyResult:
    return check_regex_safety(pattern)


def _expect(pattern: str, reason: str | None) -> None:
    res = _verdict(pattern)
    if reason is None:
        assert res == RegexSafetyResult(ok=True), pattern
    else:
        assert res == RegexSafetyResult(ok=False, reason=reason), pattern


@pytest.mark.parametrize(("vec_id", "pattern", "reason"), T3_CASES, ids=[c[0] for c in T3_CASES])
def test_unit_t3_cases(vec_id: str, pattern: str, reason: str | None) -> None:
    """TC-E2E-01 (003-03), EXPECTED_FAIL_REASON at 0efbcf9: the C-2 verdict of each AC-4.3 vector."""
    assert len(pattern) <= MAX_REGEX_LENGTH, vec_id
    _expect(pattern, reason)


def test_unit_t3_class_counts() -> None:
    """AC-4.3 (003-03), EXPECTED_FAIL_REASON: 69 ids, unique, in four classes."""
    ids = [c[0] for c in T3_CASES]
    assert len(ids) == len(set(ids)) == 69
    assert sum(i.startswith("reject-t3-sec19-") for i in ids) == 26
    assert sum(i.startswith("reject-t3-sec1-false-") for i in ids) == 6
    assert sum(i.startswith("reject-t3-guard-") for i in ids) == 6
    assert sum(i.startswith("accept-t3-") for i in ids) == 31
    # the cap vectors are built from 32 and 33 distinct characters
    assert len(set(L32)) == 32 and len(set(L33)) == 33


# Every pattern that the Rejected and Accepted lists and the traces of C-2 rules 1 to 10 name, with
# the verdict of the text. A pattern that `T3_CASES` holds is left out.
C2_EXAMPLES: list[tuple[str, str | None]] = [
    # rule 1
    (r"\S+[^a][0-9]+!", PB),
    ("[ab-]*[a-]-*!", PB),
    ("[a-z-]*-((?:a-)+)$", PB),
    ("[a-z]+-[0-9]+", None),
    (r"[ \t>]*>[ \t]*x", None),
    # rule 2 (neighbour)
    ("^[ab-]*[-b]{1,3}(?:a-b)+!", PB),
    # rule 3
    ("a*a*b", PB),
    ("a+a+$", PB),
    ("a+a+(?:x|$)", PB),
    ("(?:[a-z0-9-]+\\.)+[a-z]{2,}$", None),
    (r"[^\s@]+@[^\s@]+\.[^\s@]+(?![a-z0-9])", None),
    # rule 4
    ("^.*password.*$", None),
    ("^a*a*(?=b*x)", None),
    ("^a*a*a*$", PB),
    ("^a*a*b*b*$", PB),
    ("^a*a*(?=.*x)", PB),
    ("^(?:ab)+a(?:ba)+!", PB),
    (".*secret.*", None),
    ("(?:[a-z]+-)+[a-z]+", None),
    ("(?:a*a*|z)", PB),
    ("x(?=.*.*)", PB),
    # rule 5
    ("a*(?=a*x)", PB),
    (".*(?=b.*x)", PB),
    (".*(?:(?=.*x))", PB),
    ("(?:a(?=.*x))*!", PB),
    ("(?=.*password).*", None),
    ("^(?=.*[0-9])(?=.*[a-z]).{8,}$", None),
    ("a*(?=c{1,3}a*x)", None),
    # rule 6
    ("(?:ab)+a?(?:ba)+!", PB),
    ("(?:abc)+b(?:cab)+!", None),
    (r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", None),
    ("^[a-z]+(?:-[a-z]+)*$", None),
    # rule 7 (trace)
    (".*secret", None),
    # rule 8
    (".*(?:secret.*|zzz)$", PB),
    (".*(?:b.*x|y)x", PB),
    (r"\S+(?:@\S+|zzz)$", PB),
    ("[a-z]*(?:[a-z]{2}[a-z]*|9)!", PB),
    ("a*(?:b|c)", None),
    (".*(?:secret|x)$", None),
    ("^[a-z]+(?:-[a-z]+)?$", None),
    # rule 9
    ("(?:a-)?[a-z]+$", None),
]


@pytest.mark.parametrize(("pattern", "reason"), C2_EXAMPLES)
def test_unit_c2_examples(pattern: str, reason: str | None) -> None:
    """TC-UNIT-01 (003-03), EXPECTED_FAIL_REASON: the verdict that the C-2 text gives."""
    _expect(pattern, reason)


# The top-level elements of the 26 literal patterns of AC-1.1, AC-1.2, AC-1.4, AC-2.1, AC-2.2,
# AC-3.1, AC-3.2 and AC-3.3.
WRAP_ELEMENTS: dict[str, list[str]] = {
    '[ab-]*[-b]{1,3}(?:a-b)+!': ['[ab-]*', '[-b]{1,3}', '(?:a-b)+', '!'],
    '(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!': ['(?:-*[ab])*', '[-b]{1,3}', '(?:a[ab]*-)*', '!'],
    '(?:-a*){2,}a{1,3}(?:--*a){2,}!': ['(?:-a*){2,}', 'a{1,3}', '(?:--*a){2,}', '!'],
    '.*(?:password|secret).*$': ['.*', '(?:password|secret)', '.*', '$'],
    '(?:ab)+a(?:ba)+!': ['(?:ab)+', 'a', '(?:ba)+', '!'],
    '(?:a-)+a*(?:-a)*$': ['(?:a-)+', 'a*', '(?:-a)*', '$'],
    '.*(secret.*)$': ['.*', '(secret.*)', '$'],
    '.*(b.*)x': ['.*', '(b.*)', 'x'],
    '\\S+(@\\S+)$': ['\\S+', '(@\\S+)', '$'],
    '[a-z]*([a-z]{2}[a-z]*)!': ['[a-z]*', '([a-z]{2}[a-z]*)', '!'],
    'a*(a*b)': ['a*', '(a*b)'],
    '.*(.*x)': ['.*', '(.*x)'],
    '\\S+(\\S+@)': ['\\S+', '(\\S+@)'],
    '.*(?=c{1,3}.*x)': ['.*', '(?=c{1,3}.*x)'],
    '.*(?:c{1,3}(?=.*x))': ['.*', '(?:c{1,3}(?=.*x))'],
    '.*(?=(?:password|secret).*x)': ['.*', '(?=(?:password|secret).*x)'],
    '[a-z]+[0-9]{1,3}[a-z]+!': ['[a-z]+', '[0-9]{1,3}', '[a-z]+', '!'],
    '.*(?:password|secret).*(?=\\s|$)': ['.*', '(?:password|secret)', '.*', '(?=\\s|$)'],
    '^.*(?:password|secret).*$': ['^', '.*', '(?:password|secret)', '.*', '$'],
    '.*(?=c{1,3}x)': ['.*', '(?=c{1,3}x)'],
    '(?:ab)+c(?:ba)+!': ['(?:ab)+', 'c', '(?:ba)+', '!'],
    '(?:ab)+b(?:ba)+!': ['(?:ab)+', 'b', '(?:ba)+', '!'],
    '[a-z]+(-[0-9]+)': ['[a-z]+', '(-[0-9]+)'],
    '.*(secret)': ['.*', '(secret)'],
    '.*(.*)': ['.*', '(.*)'],
    '(.*b)x': ['(.*b)', 'x'],
}


def _wrap_splits() -> list[tuple[str, str, str]]:
    """`(pattern, form, rewritten)` for every split X, Y of the elements (X, Y non-empty, no lone
    assertion) in the five wrap forms of AC-3.4."""
    lone = {"^", "$", r"\b", r"\B"}
    out: list[tuple[str, str, str]] = []
    for pattern, els in WRAP_ELEMENTS.items():
        assert "".join(els) == pattern
        for k in range(1, len(els)):
            if els[:k] == [els[0]] and (els[0] in lone or els[0].startswith(("(?=", "(?!", "(?<"))):
                continue
            if els[k:] == [els[-1]] and (els[-1] in lone or els[-1].startswith(("(?=", "(?!", "(?<"))):
                continue
            x, y = "".join(els[:k]), "".join(els[k:])
            out += [
                (pattern, "X(Y)", f"{x}({y})"),
                (pattern, "X(?:Y)", f"{x}(?:{y})"),
                (pattern, "(X)Y", f"({x}){y}"),
                (pattern, "(?:X)Y", f"(?:{x}){y}"),
                (pattern, "(X)(Y)", f"({x})({y})"),
            ]
    return out


def test_unit_group_wrap_invariance() -> None:
    """TC-UNIT-02 (AC-3.4, 003-03), EXPECTED_FAIL_REASON: group wrapping keeps the verdict."""
    wrapped = _wrap_splits()
    assert len(WRAP_ELEMENTS) == 26
    # 215 wrapped forms: 43 splits of the 26 patterns, five forms each (AD-14 counts the forms).
    assert len(wrapped) == 215 == 43 * 5
    for pattern, form, rewritten in wrapped:
        base = _verdict(pattern)
        got = _verdict(rewritten)
        assert (got.ok, got.reason) == (base.ok, base.reason), (form, rewritten, pattern)


def test_unit_delimiter_cases_distinct() -> None:
    """TC-UNIT-03 (AC-4.1, 003-03): the 81 delimiter cases are 81 distinct patterns."""
    assert len(DELIMITER_CASES) == 81
    assert len({p for p, _ in DELIMITER_CASES}) == 81


def test_unit_t3_cases_match_corpus() -> None:
    """TC-UNIT-04 (003-04): every `T3_CASES` id is in `corpus/redos.json` with the same pattern, and
    `expected_safe` equals `reason is None`."""
    corpus = json.loads((REPO_ROOT / "corpus" / "redos.json").read_text(encoding="utf-8"))
    by_id = {v["id"]: v for v in corpus["vectors"]}
    for vec_id, pattern, reason in T3_CASES:
        assert vec_id in by_id, vec_id
        assert by_id[vec_id]["pattern"] == pattern, vec_id
        assert by_id[vec_id]["expected_safe"] is (reason is None), vec_id


# C-2 rule 10, walk memo key: the key holds the first `_WALK_CAP + 1` prefix entries, so two prefixes
# share a walk only when each has, or each lacks, a 17th entry. Not in T3_CASES or the corpus.
MEMO_KEY_CASES = [
    "(?:-xa*){2,}(?:" + "a" * 16 + "(?:b*x|-(?:xa*-)+y)|z)!",
    "(?:-xa*){2,}(?:" + "a" * 16 + "(?:-(?:xa*-)+y|b*x)|z)!",
]


@pytest.mark.parametrize("pattern", MEMO_KEY_CASES)
def test_unit_c2_rule10_walk_memo_key_17th_entry(pattern: str) -> None:
    """C-2 rule 10 (003-04): the walk memo key holds a 17th prefix entry; a 16-entry key accepts."""
    _expect(pattern, PB)
