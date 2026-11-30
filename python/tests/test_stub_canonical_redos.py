"""E2E stub tests for `inguard._canonical`, `inguard._redos`, and `inguard._types`."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from _resolved_policy import make_resolved_policy

from inguard._canonical import CanonicalError, canonical_json, sha256_canonical, sha256_utf8
from inguard._redos import (
    MAX_REGEX_LENGTH,
    REDOS_PROBE_MS,
    START_ALLOWANCE_MS,
    RegexSafetyOptions,
    RegexSafetyResult,
    check_regex_safety,
)
from inguard._schemas import get_schema
from inguard._types import (
    ACTIONS,
    ADDRESSEES,
    CANONICAL_SECRET_KINDS,
    CHANNELS,
    DROP_REASONS,
    ERROR_CODES,
    LAYERS,
    MODES,
    SEVERITIES,
    TARGETS,
    Decision,
    Doc,
    Finding,
    PolicyResolutionError,
    PolicyResolutionOk,
    Span,
    Unit,
)

EXPECTED_OBJ_SHA256 = "bbd142b69e5d209152d2618b70f78c7350776a12ff03d8649962008ecc4e6b26"
EXPECTED_STR_SHA256 = "e58f1e8c55fa105bdd3f40e5037eb0b039b5998d52c05e6cd98878dd2da5cab2"
STUB_SHA64 = "0" * 64
LEGACY_SECRET_ALIASES = frozenset({"openai_key", "github_token", "aws_access_key"})


def test_e2e_stub_canonical_and_redos_shapes() -> None:
    """TC-E2E-01: _canonical and _redos satisfy positional & keyword-arg contracts."""
    assert canonical_json({"b": 1, "a": "привет"}) == '{"a":"привет","b":1}'
    assert canonical_json(value={"b": 1, "a": "привет"}) == '{"a":"привет","b":1}'
    assert sha256_canonical({"b": 1, "a": "привет"}) == EXPECTED_OBJ_SHA256
    assert sha256_canonical(value={"b": 1, "a": "привет"}) == EXPECTED_OBJ_SHA256
    assert sha256_utf8("привет") == EXPECTED_STR_SHA256
    assert sha256_utf8(text="привет") == EXPECTED_STR_SHA256

    err = CanonicalError("non_canonical_number")
    assert isinstance(err, ValueError)
    assert err.code == "non_canonical_number"
    assert str(err) == "non_canonical_number"

    empty_msg_err = CanonicalError("non_canonical_number", "")
    assert str(empty_msg_err) == ""

    assert MAX_REGEX_LENGTH == 512
    assert REDOS_PROBE_MS == 50
    assert START_ALLOWANCE_MS == 2000
    assert check_regex_safety("abc") == RegexSafetyResult(ok=True)
    assert check_regex_safety(pattern="abc", opts=RegexSafetyOptions(lang="ru")) == (
        RegexSafetyResult(ok=True)
    )
    assert check_regex_safety(r"\bбот", RegexSafetyOptions(lang="ru")) == (
        RegexSafetyResult(ok=False, reason="word_boundary_ru")
    )
    assert check_regex_safety(r"(a+)+") == (
        RegexSafetyResult(ok=False, reason="nested_quantifier")
    )


def test_types_closed_enums_match_schemas_and_resolved_policy_is_immutable() -> None:
    """All 10 `_types` closed-enum registries match schemas and `ResolvedPolicy` is immutable."""
    policy_schema = get_schema("policy")
    finding_schema = get_schema("finding")
    decision_schema = get_schema("decision")

    canonical_secrets_from_schema = tuple(
        k
        for k in policy_schema["$defs"]["secret_kind_or_alias"]["enum"]
        if k not in LEGACY_SECRET_ALIASES
    )
    severities_from_schema = tuple(
        v for v in finding_schema["properties"]["severity"]["enum"] if v is not None
    )

    assert CHANNELS == tuple(policy_schema["$defs"]["channel"]["enum"])
    assert ACTIONS == tuple(policy_schema["$defs"]["action"]["enum"])
    assert SEVERITIES == severities_from_schema
    assert LAYERS == tuple(finding_schema["properties"]["layer"]["enum"])
    assert ADDRESSEES == tuple(finding_schema["properties"]["addressee"]["enum"])
    assert TARGETS == tuple(finding_schema["properties"]["target"]["enum"])
    assert MODES == tuple(finding_schema["properties"]["mode"]["enum"])
    assert DROP_REASONS == tuple(
        decision_schema["properties"]["dropped"]["items"]["properties"]["reason"]["enum"]
    )
    assert ERROR_CODES == tuple(decision_schema["$defs"]["error_code"]["enum"])
    assert CANONICAL_SECRET_KINDS == canonical_secrets_from_schema

    # Representative frozen dataclasses and discriminated PolicyResolution union
    doc = Doc(channel="transcript", units=(Unit(i=0, text="hello"),), lang="en")
    finding = Finding(
        layer="L2",
        source="judge:wi63-v1",
        addressee="this_system",
        target="score_or_checks",
        mode="command",
        severity="critical",
        span=Span(unit_from=0, unit_to=0, char_from=0, char_to=5),
    )
    decision = Decision(action="mark", severity="critical", findings=(finding,))
    assert doc.units[0].text == "hello"
    assert decision.action == "mark"

    policy = make_resolved_policy(policy_sha256=STUB_SHA64, channels=("transcript",))
    ok_res = PolicyResolutionOk(policy=policy)
    err_res = PolicyResolutionError(code="policy_missing")
    assert ok_res.ok is True and ok_res.policy is policy
    assert err_res.ok is False and err_res.code == "policy_missing"

    # Immutability: nested sub-dataclasses and MappingProxyType reject mutation
    with pytest.raises(FrozenInstanceError):
        policy.severity_actions.critical = "stop"  # type: ignore[misc]
    overrides: Any = policy.channel_error_overrides
    with pytest.raises(TypeError):
        overrides["transcript"] = "pass"
