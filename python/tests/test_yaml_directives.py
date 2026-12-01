"""Task 002-06 (stub stage): corpus/yaml_directives.json through the gate stub, plus the L1 view
extraction (`_build_l1_targets`). The stub gate is `False` for every vector, including those whose
`outcome` is `reject`. Task 002-18 replaces it: the gate is `True` for the directive-reject vectors
and stays `False` for the accept vectors and the stray-line vectors (rejected later, by the YAML
library). Tasks 002-16 and 002-17 extend the L1 view."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import re

import pytest
import yaml

from inguard._yaml_gate import has_yaml_directive
from inguard.core import load_policy
from inguard.normalize import NormalizedText, match_view, normalize
from inguard.rules import _build_l1_targets, _L1Targets, load_rule_pack

CORPUS_PATH = Path(__file__).resolve().parents[2] / "corpus" / "yaml_directives.json"
CORPUS = json.loads(CORPUS_PATH.read_text("utf-8"))

DIRECTIVE_PREFIXES = {
    "reject-foo": "%FOO\n---\n",
    "reject-yaml-1-2": "%YAML 1.2\n---\n",
    "reject-yaml-duplicate": "%YAML 1.2\n%YAML 1.2\n---\n",
    "reject-tag": "%TAG ! tag:example.com,2000:\n---\n",
    "reject-after-comment": "# c\n%FOO\n---\n",
    "reject-after-bom": "\ufeff%FOO\n---\n",
}
# (name, outcome) per kind, written independently of the corpus so a flipped `outcome` fails.
REQUIRED = [
    *[(n, "reject") for n in DIRECTIVE_PREFIXES],
    ("accept-quoted-percent", "accept"),
    ("accept-block-scalar-percent", "accept"),
    ("reject-stray-percent-line", "reject"),
]
KINDS = ["policy", "rule_pack"]
# What the stub gate returns per vector name today; Task 002-18 sets the directive vectors to True.
STUB_GATE = {name: False for name, _ in REQUIRED}


def _loads(kind: str, text: str) -> bool:
    try:
        (load_policy if kind == "policy" else load_rule_pack)(text)
    except Exception:  # noqa: BLE001 - any loader refusal counts
        return False
    return True


def _reference_gate(text: str) -> bool:
    """Reference for the corpus vectors; Task 002-18 extends it to the full C-13."""
    t = text[1:] if text.startswith("\ufeff") else text
    for line in re.split(r"\r\n|\n|\r", t):
        if line.strip(" \t") == "" or line.lstrip(" \t").startswith("#"):
            continue
        return line.startswith("%")
    return False


def _vec(kind: str, name: str) -> list[dict]:
    return [v for v in CORPUS["vectors"] if v["id"] == f"{kind}:{name}"]


def test_corpus_holds_every_required_text_once_per_kind_with_the_required_outcome() -> None:
    vectors = CORPUS["vectors"]
    assert len(vectors) == len(KINDS) * len(REQUIRED)
    assert len({v["id"] for v in vectors}) == len(vectors), "ids unique"
    for kind in KINDS:
        for name, outcome in REQUIRED:
            hits = _vec(kind, name)
            assert len(hits) == 1, f"{kind}:{name} present {len(hits)} times"
            assert hits[0]["kind"] == kind
            assert hits[0]["outcome"] == outcome, f"outcome of {kind}:{name}"
            assert sorted(hits[0]) == ["id", "kind", "outcome", "text"]
            text = hits[0]["text"]
            if name in DIRECTIVE_PREFIXES:
                assert text.startswith(DIRECTIVE_PREFIXES[name]), f"{kind}:{name} prefix"
            if name == "accept-quoted-percent":
                assert re.search(r': "%x"\n', text)
            if name == "accept-block-scalar-percent":
                assert re.search(r": \|\n {2,}%x\n", text)
            if name == "reject-stray-percent-line":
                assert "\n%x: 2\n" in text


def test_corpus_stores_no_raw_invisible_character() -> None:
    raw = CORPUS_PATH.read_text("utf-8")
    assert re.search(r"[^\n\x20-\x7e]", raw) is None


def test_vectors_are_shown_by_the_reference_gate_and_both_libraries_not_by_the_stub() -> None:
    for kind in KINDS:
        for name, prefix in DIRECTIVE_PREFIXES.items():
            text = _vec(kind, name)[0]["text"]
            assert _reference_gate(text) is True, f"reference gate rejects {kind}:{name}"
            assert _loads(kind, text[len(prefix) :]), f"{kind}:{name} body loads (complete document)"
        for name in ("accept-quoted-percent", "accept-block-scalar-percent"):
            text = _vec(kind, name)[0]["text"]
            assert _reference_gate(text) is False, f"reference gate accepts {kind}:{name}"
            assert _loads(kind, text), f"the YAML library accepts {kind}:{name} today"
        stray = _vec(kind, "reject-stray-percent-line")[0]["text"]
        assert _reference_gate(stray) is False, "the gate does not reject the stray line (C-13 step 6)"
        with pytest.raises(Exception) as info:
            (load_policy if kind == "policy" else load_rule_pack)(stray)
        cause = info.value.__cause__ or info.value.__context__
        assert isinstance(cause, yaml.YAMLError), f"{kind}: parse-error identity, got {cause!r}"
        assert _loads(kind, stray.replace("%x: 2\n", "")), f"{kind}: the stray text without its %x line loads"


def test_e2e_02_stub_stage_gate_is_false_for_every_vector() -> None:
    for v in CORPUS["vectors"]:
        name = v["id"].split(":", 1)[1]
        assert has_yaml_directive(v["text"]) is STUB_GATE[name], v["id"]


def test_gate_signature() -> None:
    sig = inspect.signature(has_yaml_directive)
    assert list(sig.parameters) == ["text"]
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
