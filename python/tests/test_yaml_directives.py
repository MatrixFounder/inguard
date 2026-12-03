"""Task 002-18: corpus/yaml_directives.json through the four C-13 gates (A raw text, B directives,
C explicit tags, D structure) and both loaders, plus the L1 view extraction (`_build_l1_targets`,
Tasks 002-16 / 002-17). Expectations are pinned below, independent of the corpus `outcome`."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import re

import pytest
import yaml

from inguard._yaml_gate import (
    has_explicit_yaml_tag,
    has_yaml_directive,
    has_yaml_raw_hazard,
    violates_yaml_structure,
)
from inguard.core import PolicyError, load_policy
from inguard.normalize import NormalizedText, match_view, normalize
from inguard.rules import _build_l1_targets, _L1Targets, load_rule_pack

CORPUS_PATH = Path(__file__).resolve().parents[2] / "corpus" / "yaml_directives.json"
CORPUS = json.loads(CORPUS_PATH.read_text("utf-8"))

# (kind, name, outcome, Gate B verdict, Gate A verdict) per vector.
EXPECT = [
    ("policy", "reject-foo", "reject", True, False),
    ("policy", "reject-yaml-1-2", "reject", True, False),
    ("policy", "reject-yaml-duplicate", "reject", True, False),
    ("policy", "reject-tag", "reject", True, False),
    ("policy", "reject-after-comment", "reject", True, False),
    ("policy", "reject-after-bom", "reject", True, False),
    ("policy", "accept-quoted-percent", "accept", False, False),
    ("policy", "reject-block-scalar-percent", "reject", False, False),
    ("policy", "reject-stray-percent-line", "reject", False, False),
    ("rule_pack", "reject-foo", "reject", True, False),
    ("rule_pack", "reject-yaml-1-2", "reject", True, False),
    ("rule_pack", "reject-yaml-duplicate", "reject", True, False),
    ("rule_pack", "reject-tag", "reject", True, False),
    ("rule_pack", "reject-after-comment", "reject", True, False),
    ("rule_pack", "reject-after-bom", "reject", True, False),
    ("rule_pack", "accept-quoted-percent", "accept", False, False),
    ("rule_pack", "reject-block-scalar-percent", "reject", False, False),
    ("rule_pack", "reject-stray-percent-line", "reject", False, False),
    ("rule_pack", "reject-tab-comment-directive", "reject", True, True),
    ("rule_pack", "reject-tab-line-directive", "reject", True, True),
    ("rule_pack", "reject-nel-directive", "reject", False, True),
    ("rule_pack", "reject-ls-directive", "reject", False, True),
    ("rule_pack", "reject-ps-directive", "reject", False, True),
    ("rule_pack", "reject-bom-mid-directive", "reject", False, True),
    ("rule_pack", "reject-bom-mid-blank", "reject", False, True),
    ("rule_pack", "reject-comment-nel-tag-directive", "reject", False, True),
    ("rule_pack", "reject-comment-ls-tag-directive", "reject", False, True),
    ("rule_pack", "reject-comment-ps-tag-directive", "reject", False, True),
    ("rule_pack", "reject-comment-nel-foo", "reject", False, True),
    ("rule_pack", "reject-doc-comment-nel-tag-directive", "reject", False, True),
    ("rule_pack", "reject-raw-nel-in-pattern", "reject", False, True),
    ("rule_pack", "reject-raw-ls-in-description", "reject", False, True),
    ("rule_pack", "reject-bom-bom", "reject", False, True),
    ("rule_pack", "accept-comment-doc-start", "accept", False, False),
    ("rule_pack", "accept-bom-leading", "accept", False, False),
    ("rule_pack", "accept-escaped-x85-in-pattern", "accept", False, False),
    ("rule_pack", "accept-escaped-x85-in-description", "accept", False, False),
    ("policy", "reject-nel-directive", "reject", False, True),
    ("policy", "reject-comment-nel-tag-directive", "reject", False, True),
    ("policy", "reject-comment-bom-directive", "reject", False, True),
    ("policy", "reject-doc-comment-nel-tag-directive", "reject", False, True),
    ("rule_pack", "reject-tag-null", "reject", False, False),
    ("rule_pack", "reject-tag-int", "reject", False, False),
    ("rule_pack", "reject-tag-bool", "reject", False, False),
    ("rule_pack", "reject-tag-str", "reject", False, False),
    ("rule_pack", "reject-tag-local", "reject", False, False),
    ("rule_pack", "reject-tag-non-specific", "reject", False, False),
    ("rule_pack", "reject-tag-verbatim", "reject", False, False),
    ("rule_pack", "reject-tag-anchor-str", "reject", False, False),
    ("rule_pack", "reject-tag-str-quoted", "reject", False, False),
    ("rule_pack", "reject-tag-empty-value", "reject", False, False),
    ("rule_pack", "reject-tag-on-key", "reject", False, False),
    ("rule_pack", "reject-tag-in-flow-mapping", "reject", False, False),
    ("rule_pack", "reject-tag-in-flow-sequence", "reject", False, False),
    ("rule_pack", "reject-tag-rule-entry-map", "reject", False, False),
    ("rule_pack", "reject-tag-rules-seq", "reject", False, False),
    ("rule_pack", "reject-tag-root-map", "reject", False, False),
    ("rule_pack", "reject-anchor-on-pack-scalar", "reject", False, False),
    ("rule_pack", "reject-tag-comment-then-tag", "reject", False, False),
    ("policy", "reject-tag-policy-id", "reject", False, False),
    ("policy", "reject-tag-version", "reject", False, False),
    ("policy", "reject-tag-defaults-map", "reject", False, False),
    ("rule_pack", "accept-bang-double-quoted", "accept", False, False),
    ("policy", "accept-bang-double-quoted", "accept", False, False),
    ("rule_pack", "accept-bang-plain", "accept", False, False),
    ("policy", "accept-bang-plain", "accept", False, False),
    ("rule_pack", "accept-tag-text-single-quoted", "accept", False, False),
    ("policy", "accept-tag-text-single-quoted", "accept", False, False),
    ("rule_pack", "accept-tag-text-plain", "accept", False, False),
    ("policy", "accept-tag-text-plain", "accept", False, False),
    ("rule_pack", "reject-block-scalar-tag-line", "reject", False, False),
    ("policy", "reject-block-scalar-tag-line", "reject", False, False),
    ("rule_pack", "accept-quoted-bang-mid", "accept", False, False),
    ("policy", "accept-quoted-bang-mid", "accept", False, False),
    ("rule_pack", "accept-comment-tag-text", "accept", False, False),
    ("policy", "accept-comment-tag-text", "accept", False, False),
    ("rule_pack", "accept-comment-percent-text", "accept", False, False),
    ("policy", "accept-comment-percent-text", "accept", False, False),
    ("rule_pack", "reject-tab-lead-comment-doc", "reject", False, True),
    ("rule_pack", "reject-tab-lead-comment-end", "reject", False, True),
    ("rule_pack", "reject-tab-before-colon", "reject", False, True),
    ("rule_pack", "reject-tab-after-quote", "reject", False, True),
    ("rule_pack", "reject-tab-in-pattern", "reject", False, True),
    ("rule_pack", "accept-escaped-tab-in-pattern", "accept", False, False),
    ("rule_pack", "reject-c0-ff-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-vt-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-fs-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-us-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-nul-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-soh-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-esc-after-quote", "reject", False, True),
    ("rule_pack", "reject-c0-fs-in-key", "reject", False, True),
    ("rule_pack", "reject-c0-ff-in-pattern", "reject", False, True),
    ("rule_pack", "reject-del-in-description", "reject", False, True),
    ("rule_pack", "reject-c1-80-in-description", "reject", False, True),
    ("rule_pack", "reject-c1-9f-in-description", "reject", False, True),
    ("rule_pack", "reject-fffe-in-description", "reject", False, True),
    ("rule_pack", "reject-ffff-in-description", "reject", False, True),
    ("rule_pack", "reject-lone-high-surrogate-raw", "reject", False, True),
    ("rule_pack", "reject-lone-low-surrogate-raw", "reject", False, True),
    ("rule_pack", "accept-astral-raw", "accept", False, False),
    ("rule_pack", "accept-nbsp-and-zwsp-raw", "accept", False, False),
    ("rule_pack", "reject-bare-cr-lead", "reject", False, True),
    ("rule_pack", "reject-bare-cr-in-description", "reject", False, True),
    ("rule_pack", "reject-bare-cr-end", "reject", False, True),
    ("rule_pack", "reject-bare-cr-line-break", "reject", False, True),
    ("rule_pack", "accept-crlf-all", "accept", False, False),
    ("rule_pack", "accept-crlf-comment-doc-start", "accept", False, False),
    ("rule_pack", "reject-escaped-surrogate-pair", "reject", False, True),
    ("rule_pack", "reject-escaped-high-surrogate", "reject", False, True),
    ("rule_pack", "reject-escaped-low-surrogate-upper", "reject", False, True),
    ("rule_pack", "reject-escaped-surrogate-U", "reject", False, True),
    ("rule_pack", "reject-escaped-surrogate-in-pattern", "reject", False, True),
    ("rule_pack", "reject-surrogate-text-single-quoted", "reject", False, True),
    ("rule_pack", "reject-escaped-backslash-then-surrogate-text", "reject", False, True),
    ("rule_pack", "accept-escaped-astral-U", "accept", False, False),
    ("rule_pack", "accept-escaped-bmp-u", "accept", False, False),
    ("rule_pack", "reject-explicit-key-block", "reject", False, True),
    ("rule_pack", "reject-explicit-key-no-value", "reject", False, True),
    ("rule_pack", "reject-explicit-key-empty", "reject", False, True),
    ("rule_pack", "reject-empty-key-line", "reject", False, True),
    ("rule_pack", "reject-explicit-key-in-sequence-item", "reject", False, True),
    ("rule_pack", "reject-colon-line-after-key", "reject", False, True),
    ("rule_pack", "accept-question-and-colon-in-quoted", "accept", False, False),
    ("rule_pack", "accept-question-start-of-quoted", "accept", False, False),
    ("rule_pack", "accept-colon-in-quoted-description", "accept", False, False),
    ("rule_pack", "reject-dq-multiline-indented", "reject", False, False),
    ("rule_pack", "reject-sq-multiline-indented", "reject", False, False),
    ("rule_pack", "reject-dq-multiline-col0", "reject", False, False),
    ("rule_pack", "reject-dq-multiline-doc-end-col0", "reject", False, True),
    ("rule_pack", "reject-dq-multiline-doc-start-col0", "reject", False, False),
    ("rule_pack", "reject-dq-multiline-percent-col0", "reject", False, False),
    ("rule_pack", "reject-dq-multiline-hash-col0", "reject", False, False),
    ("rule_pack", "reject-sq-multiline-doc-end-col0", "reject", False, True),
    ("rule_pack", "reject-dq-escaped-newline-fold", "reject", False, False),
    ("rule_pack", "reject-dq-escaped-closing-quote", "reject", False, False),
    ("rule_pack", "reject-sq-doubled-closing-quote", "reject", False, False),
    ("rule_pack", "reject-dq-multiline-crlf", "reject", False, False),
    ("rule_pack", "accept-dq-escaped-quote-single-line", "accept", False, False),
    ("rule_pack", "accept-sq-doubled-quote-single-line", "accept", False, False),
    ("rule_pack", "accept-dq-escaped-newline", "accept", False, False),
    ("rule_pack", "reject-dq-hash-adjacent", "reject", False, False),
    ("rule_pack", "reject-sq-hash-adjacent", "reject", False, False),
    ("rule_pack", "accept-hash-after-space-comment", "accept", False, False),
    ("rule_pack", "accept-hash-inside-plain", "accept", False, False),
    ("rule_pack", "reject-flow-rules-seq", "reject", False, False),
    ("rule_pack", "reject-flow-rules-multiline", "reject", False, False),
    ("rule_pack", "reject-flow-question-key", "reject", False, False),
    ("rule_pack", "reject-flow-colon-start", "reject", False, False),
    ("rule_pack", "reject-flow-in-pattern-value", "reject", False, False),
    ("rule_pack", "reject-empty-flow-seq-as-key", "reject", False, False),
    ("rule_pack", "reject-empty-flow-map-as-key", "reject", False, False),
    ("rule_pack", "reject-block-literal-pattern", "reject", False, False),
    ("rule_pack", "reject-block-folded-strip-description", "reject", False, False),
    ("rule_pack", "reject-block-indent-indicator", "reject", False, False),
    ("rule_pack", "reject-block-literal-eof-no-newline", "reject", False, False),
    ("rule_pack", "reject-anchor-on-scalar", "reject", False, False),
    ("rule_pack", "reject-alias", "reject", False, False),
    ("rule_pack", "reject-anchor-name-with-hash", "reject", False, False),
    ("rule_pack", "accept-trailing-comment-line", "accept", False, False),
    ("rule_pack", "accept-plain-multiline-scalar", "accept", False, False),
    ("rule_pack", "accept-bom-leading-crlf", "accept", False, False),
    ("policy", "reject-tab-in-comment", "reject", False, True),
    ("policy", "reject-bare-cr", "reject", False, True),
    ("policy", "accept-crlf", "accept", False, False),
    ("policy", "reject-lone-surrogate-raw", "reject", False, True),
    ("policy", "reject-escaped-surrogate-pair", "reject", False, True),
    ("policy", "accept-escaped-astral-U", "accept", False, False),
    ("policy", "reject-explicit-key", "reject", False, True),
    ("policy", "reject-empty-key-line", "reject", False, True),
    ("policy", "reject-dq-multiline", "reject", False, False),
    ("policy", "reject-dq-multiline-col0-doc-end", "reject", False, True),
    ("policy", "reject-block-literal", "reject", False, False),
    ("policy", "reject-flow-nonempty", "reject", False, False),
    ("policy", "reject-flow-nonempty-map", "reject", False, False),
    ("policy", "reject-flow-colon-start", "reject", False, False),
    ("policy", "reject-dq-hash-adjacent", "reject", False, False),
    ("policy", "reject-empty-flow-seq-as-key", "reject", False, False),
    ("policy", "reject-anchor", "reject", False, False),
    ("policy", "accept-empty-flow-map", "accept", False, False),
    ("rule_pack", "reject-bare-cr-directive-comment-x-foo", "reject", True, True),
    ("rule_pack", "reject-bare-cr-directive-comment-x-yaml11", "reject", True, True),
    ("rule_pack", "reject-bare-cr-directive-comment-x-yaml12", "reject", True, True),
    ("rule_pack", "reject-bare-cr-directive-comment-x-tag", "reject", True, True),
    ("rule_pack", "reject-bare-cr-directive-comment-doc-start-foo", "reject", True, True),
    ("rule_pack", "reject-bare-cr-directive-comment-key-foo", "reject", True, True),
    ("rule_pack", "reject-after-doc-end-foo", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-yaml12", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-yaml11", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-tag", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-comment-foo", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-foo-doc-end", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-foo-comment", "reject", False, True),
    ("rule_pack", "reject-after-doc-end-foo-no-final-lf", "reject", False, True),
    ("rule_pack", "reject-doc-end-marker-only", "reject", False, True),
    ("rule_pack", "reject-doc-end-marker-twice", "reject", False, True),
    ("policy", "reject-after-doc-end-yaml12", "reject", False, True),
    ("policy", "reject-after-doc-end-foo", "reject", False, True),
    ("policy", "reject-after-doc-end-tag", "reject", False, True),
    ("policy", "reject-doc-end-marker-only", "reject", False, True),
    ("rule_pack", "reject-tag-empty-verbatim-value", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-no-value", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-after-anchor", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-before-anchor", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-rule-entry", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-rules-seq", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-doc-start", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-on-key", "reject", False, False),
    ("rule_pack", "reject-tag-empty-verbatim-in-flow", "reject", False, False),
    ("rule_pack", "accept-empty-verbatim-text-in-quoted", "accept", False, False),
    ("rule_pack", "accept-empty-verbatim-text-in-comment", "accept", False, False),
    ("policy", "reject-tag-empty-verbatim-policy-id", "reject", False, False),
    ("policy", "reject-tag-empty-verbatim-defaults", "reject", False, False),
    ("policy", "reject-tag-empty-verbatim-empty-flow", "reject", False, False),
    ("policy", "reject-tag-empty-verbatim-on-key", "reject", False, False),
    ("policy", "reject-tag-empty-verbatim-doc-start", "reject", False, False),
    ("rule_pack", "reject-alias-over-cap", "reject", False, False),
    ("rule_pack", "reject-flow-depth-400", "reject", False, False),
    ("rule_pack", "reject-flow-depth-1000", "reject", False, False),
    ("rule_pack", "reject-block-depth-65", "reject", False, False),
    ("rule_pack", "reject-block-depth-2000", "reject", False, False),
    ("policy", "reject-flow-depth-1000", "reject", False, False),
    ("policy", "reject-block-depth-65", "reject", False, False),
    ("policy", "accept-json-tab-indent", "accept", False, True),
    ("policy", "accept-json-surrogate-escape", "accept", False, True),
    ("policy", "accept-json-nonempty-flow", "accept", False, True),
    ("policy", "reject-key-astral-513", "reject", False, False),
    ("policy", "reject-key-astral-513-quoted", "reject", False, False),
    ("policy", "reject-key-schema-property-600", "reject", False, False),
    ("policy", "reject-key-ascii-513", "reject", False, False),
    ("policy", "reject-key-mixed-342", "reject", False, False),
    ("policy", "accept-key-astral-512", "accept", False, False),
    ("policy", "accept-key-ascii-512", "accept", False, False),
    ("policy", "accept-key-quoted-512", "accept", False, False),
    ("policy", "accept-key-mixed-256", "accept", False, False),
    ("policy", "reject-key-astral-512-space-colon", "reject", False, False),
    ("policy", "reject-key-astral-400-pad-500", "reject", False, False),
    ("policy", "reject-key-quoted-510-pad-5", "reject", False, False),
    ("policy", "reject-key-single-quoted-510-pad-5", "reject", False, False),
    ("policy", "accept-key-ascii-511-space-colon", "accept", False, False),
    ("policy", "accept-key-astral-256-pad-256", "accept", False, False),
    ("policy", "reject-key-ascii-500-pad-13", "reject", False, False),
    ("policy", "accept-key-ascii-500-pad-12", "accept", False, False),
]
BY_ID = {v["id"]: v for v in CORPUS["vectors"]}
HAZARD = "forbidden character, surrogate escape, key-indicator line, or document-end line"


def _load(kind: str, text: str) -> object:
    return (load_policy if kind == "policy" else load_rule_pack)(text)


def _load_error(kind: str, text: str) -> Exception | None:
    try:
        _load(kind, text)
    except Exception as exc:  # noqa: BLE001 - the test classifies the error itself
        return exc
    return None


def _reference_gate_b(text: str) -> bool:
    """Independent reference for Gate B (rule C-13 steps 1-3; LF and CRLF only)."""
    t = text[1:] if text.startswith("\ufeff") else text
    for raw in t.split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if line.strip(" \t") == "" or line.lstrip(" \t").startswith("#"):
            continue
        return line.startswith("%")
    return False


def _reference_gate_a(text: str) -> bool:
    """Independent reference for Gate A (A1 to A4)."""
    t = text[1:] if text.startswith("\ufeff") else text
    if re.search("[\x00-\x09\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff\ud800-\udfff]|\r(?!\n)", t):
        return True
    if re.search(r"\\(?:u[dD][89a-fA-F][0-9a-fA-F]{2}|U0000[dD][89a-fA-F][0-9a-fA-F]{2})", text):
        return True
    for raw in t.split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if re.match(r"\.\.\.(?: |$)", line) or re.match(r" *(?:- +)*[?:](?: |$)", line):
            return True
    return False


def _expected_message(kind: str, name: str, gate_a: bool, gate_b: bool, text: str) -> str:
    """Message of the loader error, by the gate that must fire first (A, then B, then C).

    Gate D and parse errors differ per runtime and are checked by outcome only.
    """
    if kind == "policy":
        # the policy character gate also rejects a leading BOM, ahead of Gate B
        if gate_a or text.startswith("\ufeff"):
            return rf"forbidden control, TAB, or line-break character|{HAZARD}"
        if gate_b:
            return r"YAML % directive"
        if name.startswith("reject-tag-"):
            return r"explicit YAML tags|not valid YAML/JSON"
        return r"."
    if gate_a:
        return HAZARD
    if gate_b:
        return r"YAML % directive"
    if name.startswith("reject-tag-"):
        return r"explicit YAML tag\b|Failed to parse rule pack YAML|portable YAML subset"
    return r"."


def test_corpus_holds_exactly_the_pinned_vectors_with_the_pinned_outcome() -> None:
    assert len(CORPUS["vectors"]) == len(EXPECT) == 243
    assert len({(k, n) for k, n, *_ in EXPECT}) == len(EXPECT), "pins unique"
    assert len(BY_ID) == len(CORPUS["vectors"]), "ids unique"
    for kind, name, outcome, *_ in EXPECT:
        v = BY_ID[f"{kind}:{name}"]
        assert v["kind"] == kind
        assert v["outcome"] == outcome, f"outcome of {kind}:{name}"
        assert sorted(v) == ["id", "kind", "outcome", "text"]


def test_corpus_stores_no_raw_invisible_character() -> None:
    assert re.search(r"[^\n\x20-\x7e]", CORPUS_PATH.read_text("utf-8")) is None


def test_pinned_gate_verdicts_match_the_references_and_the_gates() -> None:
    for kind, name, _outcome, gate_b, gate_a in EXPECT:
        text = BY_ID[f"{kind}:{name}"]["text"]
        assert _reference_gate_b(text) is gate_b, f"reference B {kind}:{name}"
        assert _reference_gate_a(text) is gate_a, f"reference A {kind}:{name}"
        assert has_yaml_directive(text) is gate_b, f"Gate B {kind}:{name}"
        assert has_yaml_raw_hazard(text) is gate_a, f"Gate A {kind}:{name}"


def test_e2e_01_every_vector_loads_or_fails_through_its_loader_with_the_stated_error_kind() -> None:
    for kind, name, outcome, gate_b, gate_a in EXPECT:
        text = BY_ID[f"{kind}:{name}"]["text"]
        err = _load_error(kind, text)
        if outcome == "accept":
            assert err is None, f"{kind}:{name} loads, got {err!r}"
            continue
        assert err is not None, f"{kind}:{name} is rejected"
        if kind == "policy":
            assert isinstance(err, PolicyError), f"{kind}:{name} got {err!r}"
            assert err.code == "policy_invalid"
        else:
            assert type(err) is ValueError, f"{kind}:{name} is a ValueError, got {type(err).__name__}"
        assert re.search(_expected_message(kind, name, gate_a, gate_b, text), str(err)), f"{kind}:{name}: {err}"


def test_stray_percent_line_is_rejected_by_the_yaml_library_not_the_gate() -> None:
    for kind in ("policy", "rule_pack"):
        stray = BY_ID[f"{kind}:reject-stray-percent-line"]["text"]
        assert has_yaml_directive(stray) is False
        err = _load_error(kind, stray)
        assert err is not None
        cause = err.__cause__ or err.__context__
        assert isinstance(cause, yaml.YAMLError), f"{kind}: parse-error identity, got {cause!r}"


def test_unit_02_every_yaml_directive_before_a_valid_policy_is_policy_invalid() -> None:
    body = BY_ID["policy:accept-comment-tag-text"]["text"].replace("# !!null\n", "")
    for version in ("1.1", "1.2", "1.3"):
        with pytest.raises(PolicyError) as info:
            load_policy(f"%YAML {version}\n---\n{body}")
        assert info.value.code == "policy_invalid"
    load_policy(body)


def test_gate_b_verdicts_lf_and_crlf_line_model() -> None:
    assert has_yaml_directive("%FOO") is True
    assert has_yaml_directive("# c\n%FOO\n---") is True
    assert has_yaml_directive("---\n%x: 1") is False
    assert has_yaml_directive("\ufeff%YAML 1.2") is True
    assert has_yaml_directive("\ufeff\ufeff%YAML 1.2") is False, "only one BOM is stripped"
    assert has_yaml_directive("a: 1\n%x: 2") is False
    assert has_yaml_directive("\u00a0%FOO") is False, "NBSP is not a space"
    assert has_yaml_directive("\u00a0\n%FOO") is False, "a NBSP line is content and ends the run"
    assert has_yaml_directive("\x0c\n%FOO") is False, "a form feed line is content and ends the run"
    assert has_yaml_directive(" %FOO\n---\n") is False, "a space before % ends the run"
    assert has_yaml_directive(" \n%FOO") is True, "a spaces-only line is skipped"
    assert has_yaml_directive("\t\n%FOO") is True, "TAB-only line is skipped (defence in depth)"
    assert has_yaml_directive("\t# c\n%FOO") is True
    assert has_yaml_directive("# c\r\n \t\n%FOO") is True, "CRLF"
    assert has_yaml_directive("# c\rX\n%FOO") is True, "LF-only model: a bare CR is part of the comment line"
    assert has_yaml_directive("# c\r%FOO") is False, "LF-only model: one comment line"
    assert has_yaml_directive("%") is True
    assert has_yaml_directive("") is False
    assert has_yaml_directive("\n\n  ") is False


A_REJECT = [
    # A1
    "a\tb", "a\x00b", "a\x01b", "a\x0bb", "a\x0cb", "a\x1cb", "a\x1fb", "a\rb", "a\r", "\r# c\n", "a\x7fb",
    "a\u0080b", "a\u0085b", "a\u009fb", "a\u2028b", "a\u2029b", "a\ufffeb", "a\uffffb", "a\ud800b", "a\udc00b",
    "a\ud800", "\ufeff\ufeffa: 1", "a\ufeff",
    # A2
    'a: "\\ud83d\\ude00"', "a: '\\ud800'", 'a: "\\uDFFF"', 'a: "\\U0000D800"', "# \\ud800", 'a: "\\\\ud800"',
    # A3
    "? a\n: b", "a: 1\n: x", "a:\n  - ? b", "?\n", "a: b\n  : v", "- : x", ":", "? ", "- - ? x",
    # A4
    "a: b\n...\n", "...", "... # c", "a: b\r\n...\r\n", "a: b\n...\n%FOO",
]
A_ACCEPT = [
    "a: b", "a: b\r\nc: d\r\n", "\ufeffa: 1", 'a: "\U0001f600"', 'a: "\u00a0\u200b"', 'a: "\\t"', 'a: "\\U0001F600"',
    'a: "\\u0041\\ud7ff\\ue000"', 'a: "? x"', "a: ?x", "?x: 1", "a:b", 'a: "a ? b : c"', "a: b\n...x", 'a: "..."', " ...",
    "--- # c\na: b", "a: b\n---", 'a: "x" # c',
]


def test_gate_a_rejects_a1_characters_a2_escapes_a3_key_lines_a4_document_end_lines() -> None:
    for t in A_REJECT:
        assert has_yaml_raw_hazard(t) is True, f"reject {t!r}"
    for t in A_ACCEPT:
        assert has_yaml_raw_hazard(t) is False, f"accept {t!r}"


C_TAGGED = ["a: !!str x", "a: !foo x", "a: ! x", "a: !<tag:yaml.org,2002:str> x", "a: !!map {b: c}",
            "a: !!seq []", "!!map\na: b", "a: [!!str b]", "{a: !!str b}", "? !!str k\n: v", "a: &x !!str b", "a: !!str",
            '- !!null ""', "--- !!map\na: b"]
C_CLEAN = ['a: "wow!"', "a: wow!", "a: 'a !!int b'", "a: x !!int", "a: |\n  !!int 1", "# !!null\na: b", "a: &x b\nc: *x",
           'a: "!!str"', "a: x ! y", 'a: [b, "!c"]', 'a: "!<> ok"', "# !<>\na: b", "a: b!c"]


def test_gate_c_reports_explicit_tags_on_the_parse_events_only() -> None:
    for t in C_TAGGED:
        assert has_explicit_yaml_tag(t) is True, t
    for t in C_CLEAN:
        assert has_explicit_yaml_tag(t) is False, t
    for t in ("a: !<> x", "a: !<>", "!<> a: b", "a: [!<> b]", "- !<>\n  b: c"):
        # PyYAML's scanner raises on the empty verbatim tag: the loader maps it to a ValueError
        with pytest.raises(yaml.YAMLError):
            has_explicit_yaml_tag(t)
    with pytest.raises(yaml.YAMLError):
        has_explicit_yaml_tag("a: [")


def _nest(n: int) -> str:
    return "- " * n + "x\n"


D_REJECT = {
    "D1": ['a: "x\n  y"\n', "a: 'x\n  y'\n", 'a: "x"#c\n', "a: 'x'#c\n", 'a: "x\\\n\n y"\n'],
    "D2": ["a: [b]\n", "a: {b: c}\n", "a: []#c\n", "a: {}#c\n", "a: [\n]\n", "a: [?a]\n", "a: {x}\n"],
    "D3": ["[]: x\n", "{}: x\n"],
    "D4": ["a: |\n  x\n", "a: >-\n  x\n", "a: |2\n   x\n", "a: |\n  x"],
    "D5": ["a: &x b\n", "a: &x b\nc: *x\n", "a: *x\n", "&x a: b\n"],
    "D6": [_nest(65)],
    "D7": [
        "k" * 513 + ": x\n",
        chr(0x1F600) * 513 + ": x\n",
        '"' + chr(0x1F600) * 511 + '": x\n',
        ("a" + chr(0x1F600)) * 342 + ": x\n",
        "k" * 512 + " : x\n",
        chr(0x1F600) * 512 + " : x\n",
        chr(0x1F600) * 400 + " " * 500 + ": x\n",
        '"' + chr(0x1F600) * 510 + '"' + " " * 5 + ": x\n",
        "'" + chr(0x1F600) * 510 + "'" + " " * 5 + ": x\n",
    ],
}
D_ACCEPT = ['a: "x"\n', 'a: "x" # c\n', "a: 'it''s'\n", 'a: "a\\"b"\n', 'a: "a\\nb"\n', "a: []\n", "a: {}\n", "a: [] # c\n",
            "a: b#c\n", "a: ok\n  ok\n", "a:\n  - b\n  - c\n", _nest(64), "k" * 512 + ": x\n", chr(0x1F600) * 512 + ": x\n", '"' + chr(0x1F600) * 510 + '": x\n',
            ("a" + chr(0x1F600)) * 256 + ": x\n",
            "k" * 511 + " : x\n", chr(0x1F600) * 256 + " " * 256 + ": x\n", "---\na: b\n", "# end\na: b\n# tail\n"]


def test_gate_d_rejects_d1_to_d6_on_the_events_and_keeps_the_portable_subset() -> None:
    for rule, texts in D_REJECT.items():
        for t in texts:
            assert violates_yaml_structure(t, yaml.SafeLoader) is True, f"{rule} {t!r}"
    for t in D_ACCEPT:
        assert violates_yaml_structure(t, yaml.SafeLoader) is False, f"accept {t!r}"
    # the Python scanner never yields an unclosed scalar, so D1(b) is TS-only; the events carry the rest
    with pytest.raises(yaml.YAMLError):
        violates_yaml_structure("a: [", yaml.SafeLoader)


def test_loader_maps_a_non_yaml_error_to_the_contract_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    pack = BY_ID["rule_pack:accept-comment-doc-start"]["text"]
    policy = BY_ID["policy:accept-comment-tag-text"]["text"]

    def boom(exc: Exception):
        def raiser(*_a: object, **_k: object) -> object:
            raise exc

        return raiser

    with monkeypatch.context() as m:
        m.setattr(yaml, "load", boom(RecursionError("planted")))
        with pytest.raises(ValueError, match="RecursionError") as info:
            load_rule_pack(pack)
        assert type(info.value) is ValueError
    with monkeypatch.context() as m:
        m.setattr(yaml, "load", boom(OSError("planted")))  # not a YAMLError, ValueError, TypeError or RecursionError
        with pytest.raises(PolicyError) as pinfo:
            load_policy(policy)
        assert pinfo.value.code == "policy_invalid"


def test_n1_files_keep_every_cr_for_gate_a_bare_cr_is_rejected_crlf_loads(tmp_path: Path) -> None:
    pack = BY_ID["rule_pack:accept-comment-doc-start"]["text"].replace("# c\n---\n", "")

    def write(name: str, text: str) -> Path:
        f = tmp_path / name
        f.write_bytes(text.encode("utf-8"))
        return f

    assert len(load_rule_pack(write("crlf.yaml", pack.replace("\n", "\r\n"))).rules) == 1
    bare = {
        "all-cr.yaml": pack.replace("\n", "\r"),
        "trailing-cr.yaml": pack + "\r",
        "leading-cr.yaml": "\r# c\n" + pack,
        "lf-cr.yaml": pack.replace("\n", "\n\r"),
        "folded-cr.yaml": pack.replace('description: "ok"', "description: ok\r      ok2"),
    }
    for name, text in bare.items():
        with pytest.raises(ValueError):
            load_rule_pack(write(name, text))
        with pytest.raises(ValueError):  # the str path of an existing file reads the same bytes
            load_rule_pack(str(write(name, text)))


def test_n1_the_eval_kit_policy_file_is_read_strictly_keeping_every_cr_and_the_bom(tmp_path: Path) -> None:
    from inguard.eval_kit import create_offline_runner

    policy = BY_ID["policy:accept-empty-flow-map"]["text"]

    def write(name: str, data: bytes) -> Path:
        f = tmp_path / name
        f.write_bytes(data)
        return f

    assert callable(create_offline_runner(write("ok.yaml", b"# x\n" + policy.encode("utf-8"))))
    assert callable(create_offline_runner(write("crlf.yaml", policy.replace("\n", "\r\n").encode("utf-8"))))
    for name, data in (
        ("cr.yaml", policy.replace("\n", "\r").encode("utf-8")),
        ("bom.yaml", ("\ufeff" + policy).encode("utf-8")),
        ("bad.yaml", b"# \xff\n" + policy.encode("utf-8")),
    ):
        with pytest.raises(PolicyError) as info:
            create_offline_runner(write(name, data))
        assert info.value.code == "policy_invalid", name


def _counting_parse(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Count `yaml.parse` calls and the events they yield (a deterministic cost measure)."""
    counts = {"calls": 0, "events": 0}
    real = yaml.parse

    def counting(*args: object, **kwargs: object):  # noqa: ANN202
        counts["calls"] += 1
        for event in real(*args, **kwargs):  # type: ignore[arg-type]
            counts["events"] += 1
            yield event

    monkeypatch.setattr(yaml, "parse", counting)
    return counts


def test_n3_gates_c_and_d_make_one_event_pass_that_leaves_at_the_first_violation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pack = BY_ID["rule_pack:accept-comment-doc-start"]["text"]
    counts = _counting_parse(monkeypatch)
    load_rule_pack(pack)
    assert counts["calls"] == 1, "a valid pack pays one event pass for Gates C and D"
    one_pass_events = counts["events"]
    assert one_pass_events > 10
    # deep flow nesting: D2 leaves at the first child, a tag after it is never read
    deep = pack.replace('description: "ok"', "description: " + "[" * 20000 + "]" * 20000)
    counts["calls"] = counts["events"] = 0
    with pytest.raises(ValueError):
        load_rule_pack(deep)
    assert counts["calls"] == 1
    assert counts["events"] < 100, f"Gate D must leave early, consumed {counts['events']} events"
    # deep block nesting: D6 leaves at the 65th collection
    block = pack.replace('description: "ok"', "description:\n" + "".join("  " * (i + 2) + "-\n" for i in range(3000)) + "    x: y")
    counts["calls"] = counts["events"] = 0
    with pytest.raises(ValueError):
        load_rule_pack(block)
    assert counts["events"] < 400, f"D6 must leave early, consumed {counts['events']} events"


def test_m8_a_wide_flow_collection_is_rejected_at_its_first_child(monkeypatch: pytest.MonkeyPatch) -> None:
    pack = BY_ID["rule_pack:accept-comment-doc-start"]["text"]
    counts = _counting_parse(monkeypatch)
    wide = pack.replace('description: "ok"', "description: [" + "a," * 100000 + "a]")
    with pytest.raises(ValueError):
        load_rule_pack(wide)
    assert counts["events"] < 100, f"D2 must leave at the first child, consumed {counts['events']} events"


def test_b2_a_rule_pack_file_keeps_its_bom_one_bom_loads_two_are_rejected(tmp_path: Path) -> None:
    pack = BY_ID["rule_pack:accept-comment-doc-start"]["text"].replace("# c\n---\n", "")
    one = tmp_path / "one.yaml"
    two = tmp_path / "two.yaml"
    one.write_bytes(b"\xef\xbb\xbf" + pack.encode("utf-8"))
    two.write_bytes(b"\xef\xbb\xbf\xef\xbb\xbf" + pack.encode("utf-8"))
    assert len(load_rule_pack(one).rules) == 1
    with pytest.raises(ValueError):
        load_rule_pack(two)


def test_gate_signatures() -> None:
    for fn in (has_yaml_directive, has_yaml_raw_hazard):
        sig = inspect.signature(fn)
        assert list(sig.parameters) == ["text"]
        assert sig.return_annotation in (bool, "bool")
        assert sig.parameters["text"].annotation in (str, "str")
    for fn in (has_explicit_yaml_tag, violates_yaml_structure):
        sig = inspect.signature(fn)
        assert list(sig.parameters) == ["text", "loader"]
        assert sig.return_annotation in (bool, "bool")
        assert sig.parameters["text"].annotation in (str, "str")


def test_build_l1_targets_matches_match_view_of_normalize() -> None:
    raw = "Ignore  Previous"
    t = _build_l1_targets(raw, True)
    assert t.view == match_view(normalize(raw).text)
    assert t.view == "ignore  previous"
    assert t.folded == t.view
    assert t.targets == (t.view,)
    assert t.norm.text == normalize(raw).text
    mixed = _build_l1_targets("ign\u043ere", True)
    assert mixed.targets == ("ign\u043ere", "ignore")
    assert mixed.folded == "ignore"
    assert len(_build_l1_targets("ign\u043ere", False).targets) == 1


def test_build_l1_targets_signature_and_result_shape() -> None:
    sig = inspect.signature(_build_l1_targets)
    assert list(sig.parameters) == ["raw_unit_text", "en_pack"]
    assert sig.parameters["raw_unit_text"].annotation in (str, "str")
    assert sig.parameters["en_pack"].annotation in (bool, "bool")
    assert sig.return_annotation in (_L1Targets, "_L1Targets")
    assert [f for f in _L1Targets.__dataclass_fields__] == ["norm", "view", "folded", "targets", "utf16_to_cp"]
    assert _L1Targets.__dataclass_fields__["norm"].type in (NormalizedText, "NormalizedText")
    t = _build_l1_targets("x", True)
    with pytest.raises(Exception):  # frozen dataclass
        t.view = "y"  # type: ignore[misc]
