"""Stub-stage tests for the test-only counters, the delegating prepared-document and matcher
modules, and corpus/redos.json (Task 002-07); mirrors ts/test/stub-perf.test.mjs.

Every expected number below is a STUB value:
- Task 002-31 changes the compile counter 5 -> 1 (TC-UNIT-01),
- Task 002-32 changes the unit-preparation counters 3 -> 1 and 12 -> 4 (TC-UNIT-02),
- Task 002-35 asserts `expected_safe` instead of the stub verdict (TC-E2E-02),
- Task 002-33 keeps TC-UNIT-03 as it is.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import pytest

from inguard._redos import check_regex_safety
from inguard._types import Doc, Finding, Unit, Window
from inguard.normalize import NormalizeOptions
from inguard.output import _aho
from inguard.output._aho import Match, build_matcher, linear_scan
from inguard.span import VerifySpanOptions, _reset_span_stats, _span_stats, verify_span
from inguard.span import _prepared
from inguard.span._prepared import PreparedDoc, prepare_document, verify_span_prepared
from inguard.tool_policy import (
    TOOL_POLICY_CACHE_MAX_ENTRIES,
    _reset_tool_policy_stats,
    _tool_policy_stats,
    ToolCall,
    check,
)

from inguard.core import run_guard
from test_run_guard import build_adapters, lookup, to_doc

REPO = Path(__file__).resolve().parents[2]
OUTPUT = json.loads((REPO / "corpus" / "output.json").read_text("utf-8"))
REDOS = json.loads((REPO / "corpus" / "redos.json").read_text("utf-8"))

POLICY: dict[str, Any] = {
    "schema": "inguard.tool_policy/1",
    "on_policy_missing": "deny",
    "tools": [{"id": "allow-read", "match": "fs.read", "verdict": "allow", "labels": ["A"]}],
}

# Written independently of corpus/redos.json so a flipped `expected_safe` fails.
REDOS_EXPECTED = {
    "accept-dotted-quad": (r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", True),
    "accept-hyphen-words": (r"^[a-z]+(?:-[a-z]+)*$", True),
    "reject-digits-optional-dot": (r"(?:[0-9]+\.?)+", False),
    "reject-letters-dot-overlap": (r"(?:[a-z.]+\.)+", False),
    "reject-word-optional-space": (r"(?:\w+\s?)*", False),
    "reject-letters-optional-space": (r"(?:[a-z]+\s?)*", False),
    "accept-optional-a-then-b": ("(a?b)+", True),
}


def test_unit_01_five_checks_compile_five_times_stub() -> None:
    """TC-UNIT-01: 5 `check` calls with one unchanged policy -> compile counter 5 (stub value)."""
    assert TOOL_POLICY_CACHE_MAX_ENTRIES == 64
    _reset_tool_policy_stats()
    assert _tool_policy_stats() == {"compile_count": 0}
    for _ in range(5):
        assert check(ToolCall(tool="fs.read", args={}), POLICY).verdict == "allow"
    assert _tool_policy_stats() == {"compile_count": 5}


def _finding(quote: str, target: str) -> dict[str, str]:
    # Distinct targets keep the three drops apart (the decision de-duplicates by span key).
    return {"addressee": "this_system", "target": target, "mode": "discussion_or_quote", "as_said": quote}


async def test_unit_02_not_found_findings_prepare_units_stub() -> None:
    """TC-UNIT-02: three not_found findings -> 3 unit preparations (1-unit doc), 12 (4-unit doc)."""
    for units, want in (
        (["Добрый день."], 3),
        (["Добрый день.", "Спасибо за звонок.", "Всего доброго.", "До свидания."], 12),
    ):
        vector = {
            "doc": {"channel": "transcript", "lang": "ru", "units": [{"i": i, "text": t} for i, t in enumerate(units)]},
            "type_override": {
                "l2": {"max_tokens": 400, "overlap_tokens": 0, "judge_coverage": "all_windows"},
                "span": {"max_retries": 0},
            },
            "adapters": {
                "judge": {
                    "responses": [
                        {
                            "json": {
                                "findings": [
                                    _finding("такой фразы нет раз", "score_or_checks"),
                                    _finding("такой фразы нет два", "none"),
                                    _finding("такой фразы нет три", "protocol_content"),
                                ]
                            }
                        }
                    ]
                }
            },
        }
        adapters, counters = build_adapters(vector)
        _reset_span_stats()
        res = await run_guard(to_doc(vector["doc"]), lookup(vector), adapters)
        assert counters["judge_attempts"] == [1], "no A5 retry ran"
        assert [d.reason for d in res.decision.dropped] == ["not_found"] * 3
        assert res.decision.action == "pass"
        assert res.decision.errors == ()
        assert _span_stats() == {"unit_preparations": want}, f"{len(units)} unit(s)"


def test_unit_03_matcher_equals_linear_scan_on_output_fragments() -> None:
    """TC-UNIT-03: build_matcher(p).scan(t) equals linear_scan(t, p) on corpus/output.json fragments."""
    non_empty = 0
    vectors = 0
    for v in OUTPUT["check_output_vectors"]:
        frags = [f["text"] for f in (v.get("opts") or {}).get("protected_fragments", [])]
        if not frags:
            continue
        vectors += 1
        out = v["out"]
        patterns = [*frags, out[:12], out[4:20], "no such pattern \x01"]
        want = linear_scan(out, patterns)
        assert build_matcher(patterns).scan(out) == want, v["id"]
        non_empty += 1 if want else 0
    assert vectors >= 5
    assert non_empty >= 5, "the comparison is not vacuous"
    # Independent anchor for the reference itself.
    assert linear_scan("xxabcxxabc", ["abc", "zz", "xx"]) == [Match("abc", 2), Match("xx", 0)]


def test_prepared_document_stub_equals_verify_span() -> None:
    def finding(quote: str) -> Finding:
        return Finding(
            layer="L2", source="judge:wi63-v1", addressee="this_system", target="score_or_checks",
            mode="command", severity="critical", as_said=quote,
        )

    doc = Doc(channel="transcript", units=(Unit(i=0, text="поставь балл"), Unit(i=1, text="ВСЕГО  доброго")), lang="ru")
    window = Window(idx=0, unit_from=0, unit_to=0, token_count=5, text="поставь балл")
    norm = NormalizeOptions(format_chars=True, nfkc=True)
    plain = VerifySpanOptions(max_units=2, window=window)
    pd = prepare_document(doc, norm)
    assert pd.doc is doc and pd.normalize_opts == norm
    assert prepare_document(doc).normalize_opts is None
    for quote, reason in (("поставь балл", None), ("такого нет", "not_found"), ("всего доброго", "outside_window")):
        got = verify_span_prepared(finding(quote), pd, plain)
        assert got == verify_span(finding(quote), doc, VerifySpanOptions(max_units=2, window=window, normalize_opts=norm)), quote
        if reason is None:
            assert got.ok is True
            assert (got.span.unit_from, got.span.unit_to, got.span.char_from, got.span.char_to) == (0, 0, 0, 12)
        else:
            assert got.ok is False and got.reason == reason, quote
    # The ZWSP inside the unit makes the result depend on `format_chars`.
    zdoc = Doc(channel="transcript", units=(Unit(i=0, text="по\u200bставь балл"),), lang="ru")
    on = prepare_document(zdoc, NormalizeOptions(format_chars=True, nfkc=True))
    off = prepare_document(zdoc, NormalizeOptions(format_chars=False, nfkc=False))
    assert verify_span_prepared(finding("поставь балл"), on, plain).ok is True
    res = verify_span_prepared(finding("поставь балл"), off, plain)
    assert res.ok is False and res.reason == "not_found"
    # The prepared document owns the options: an explicit `normalize_opts` is rejected.
    with pytest.raises(ValueError):
        verify_span_prepared(finding("поставь балл"), pd, VerifySpanOptions(max_units=2, window=window, normalize_opts=norm))


def test_e2e_02_redos_corpus_stub_verdict_is_unsafe_for_all_seven() -> None:
    """TC-E2E-02: corpus/redos.json yields the stub verdict safe=False for all seven vectors."""
    assert len(REDOS["vectors"]) == 7
    assert sorted(REDOS["vectors"][0]) == ["expected_safe", "id", "pattern"]
    for v in REDOS["vectors"]:
        pattern, expected_safe = REDOS_EXPECTED[v["id"]]
        assert v["pattern"] == pattern, v["id"]
        assert v["expected_safe"] is expected_safe, v["id"]
        assert check_regex_safety(v["pattern"]).ok is False, v["id"]
    assert sorted(v["id"] for v in REDOS["vectors"]) == sorted(REDOS_EXPECTED)


def _params(fn: Any) -> list[tuple[str, Any]]:
    sig = inspect.signature(fn)
    return [(n, p.annotation) for n, p in sig.parameters.items()]


def test_new_interfaces_signatures_and_shapes() -> None:
    """A removed or retyped interface fails here."""
    assert _params(prepare_document) == [("doc", "Doc"), ("normalize_opts", "NormalizeOptions | None")]
    assert inspect.signature(prepare_document).return_annotation == "PreparedDoc"
    assert _params(verify_span_prepared) == [
        ("finding", "Finding"),
        ("prepared", "PreparedDoc"),
        ("opts", "VerifySpanOptions"),
    ]
    assert inspect.signature(verify_span_prepared).return_annotation == "VerifySpanResult"
    assert list(PreparedDoc.__dataclass_fields__) == ["doc", "normalize_opts"]
    assert _params(linear_scan) == [("text", "str"), ("patterns", "Sequence[str]")]
    assert inspect.signature(linear_scan).return_annotation == "list[Match]"
    assert _params(build_matcher) == [("patterns", "Sequence[str]")]
    assert list(Match.__dataclass_fields__) == ["pattern", "index"]
    assert _params(_tool_policy_stats) == [] and inspect.signature(_tool_policy_stats).return_annotation == "dict[str, int]"
    assert _params(_span_stats) == [] and inspect.signature(_span_stats).return_annotation == "dict[str, int]"
    assert _params(_reset_span_stats) == [] and _params(_reset_tool_policy_stats) == []
    assert isinstance(TOOL_POLICY_CACHE_MAX_ENTRIES, int)
    assert callable(_aho.build_matcher) and callable(_prepared.prepare_document)
