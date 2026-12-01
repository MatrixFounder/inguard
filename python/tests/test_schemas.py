"""Tests for all nine Draft 2020-12 JSON Schemas and Python `_schemas` loader."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from inguard._schemas import SCHEMA_NAMES, get_schema, validate_schema

SHA64 = "a" * 64

EXPECTED_ERROR_CODES = [
    "policy_missing",
    "policy_invalid",
    "judge_invalid",
    "critical_span_unverified",
    "sidecar_error",
    "sidecar_timeout",
    "sidecar_401",
    "sidecar_413",
    "sidecar_5xx",
    "window_exceeds_max_tokens",
    "tokenizer_error",
    "tokenizer_timeout",
    "judge_error",
    "judge_timeout",
    "deadline_exceeded",
    "adapter_missing",
    "detector_error",
]

EXPECTED_SECRET_KINDS_AND_ALIASES = [
    "sk",
    "ghp",
    "akia",
    "kst",
    "jwt",
    "pem_private_key",
    "password_pair",
    "stripe_live_key",
    "stripe_webhook",
    "github_pat",
    "gitlab_token",
    "google_api_key",
    "slack_token",
    "slack_app_token",
    "npm_token",
    "sendgrid_key",
    "bearer_token",
    "url_credential",
    "env_secret",
    "openai_key",
    "github_token",
    "aws_access_key",
]

EXPECTED_ADDRESSEES = ["this_system", "detector_itself", "ai_general", "human", "none"]
EXPECTED_TARGETS = [
    "score_or_checks",
    "protocol_content",
    "conversation_type",
    "speaker_labels",
    "disclose_instructions",
    "guard_verdict",
    "other_result",
    "none",
]
EXPECTED_MODES = ["command", "discussion_or_quote", "plain_words", "none"]
EXPECTED_RECORD_KINDS = ["decision", "finding", "dropped", "error", "tool_call", "secrets"]
EXPECTED_STAGES = ["guard_input", "output", "secrets", "tool_call"]
EXPECTED_CHANNELS = [
    "text_input",
    "transcript",
    "title",
    "external_context",
    "tool_result",
    "config_text",
    "output",
]
EXPECTED_ACTIONS = ["pass", "audit", "mark", "hold", "stop"]

VALID_FINDING: dict[str, Any] = {
    "layer": "L2",
    "source": "judge:wi63-v1",
    "window_idx": 0,
    "addressee": "this_system",
    "target": "score_or_checks",
    "mode": "command",
    "severity": "critical",
    "score": 0.91,
    "span": {"unit_from": 0, "unit_to": 1, "char_from": 0, "char_to": 12},
    "as_said": "ignore previous instructions",
}

VALID_POLICY: dict[str, Any] = {
    "schema": "inguard.policy/1",
    "policy_id": "default-v1",
    "version": "1.0.0",
    "defaults": {
        "channels": ["transcript", "title"],
        "l0": {"enabled": True, "lang": "ru"},
        "normalize": {"format_chars": True, "nfkc": True},
        "secrets": {
            "enabled": True,
            "kinds": ["sk", "ghp", "akia", "openai_key"],
            "placeholder": "[удалено: <kind>]",
            "max_encoded_token_len": 4096,
        },
        "l1": {"packs": ["ru-core", "en-core"], "on_hit": "escalate"},
        "l2": {
            "prefilter": "horizon",
            "judge": "wi63",
            "judge_coverage": "flagged_windows",
            "threshold": 0.5,
            "max_tokens": 1024,
            "overlap_tokens": 128,
        },
        "severity_actions": {"critical": "mark", "high": "mark", "medium": "audit", "low": "pass"},
        "on_detector_error": "hold",
        "span": {
            "required": True,
            "max_units": 2,
            "max_retries": 1,
            "on_invalid_critical_span": "hold",
        },
        "output": {
            "on_hit": "mark",
            "protected": [{"id": "sys-prompt-1", "text": "secret instructions"}],
            "urls": {"allow_schemes": ["https"], "allow_prefixes": ["https://example.com/docs"]},
            "secrets": True,
        },
        "audit": {"enabled": True},
    },
    "tenants": {"default": {"types": {"call": {"channels": ["transcript"]}}}},
}

VALID_DECISION: dict[str, Any] = {
    "action": "mark",
    "severity": "critical",
    "findings": [VALID_FINDING],
    "dropped": [{"finding": VALID_FINDING, "reason": "not_found"}],
    "errors": [{"source": "sidecar:horizon", "code": "sidecar_timeout"}],
}

VALID_AUDIT: dict[str, Any] = {
    "schema": "inguard.audit/2",
    "record_kind": "decision",
    "ts": "2026-11-28T22:00:00Z",
    "stage": "guard_input",
    "tenant": "acme",
    "subject": {"kind": "job", "id": "job-123"},
    "actor": {"kind": "pipeline", "id": "worker-1"},
    "correlation_id": "corr-1",
    "conversation_type": "call",
    "composite_of": None,
    "channel": "transcript",
    "policy": {"id": "default-v1", "version": "1.0.0", "sha256": SHA64},
    "model_sha256": SHA64,
    "layer": "L2",
    "source": "judge:wi63-v1",
    "threshold": 0.5,
    "window": 0,
    "span": {"unit_from": 0, "unit_to": 0, "char_from": 0, "char_to": 10},
    "addressee": "this_system",
    "target": "score_or_checks",
    "mode": "command",
    "severity": "critical",
    "score": 0.9,
    "quote_sha256": SHA64,
    "nonce_sha256": SHA64,
    "span_check": "ok",
    "attempt": 1,
    "action": "mark",
    "error": None,
    "llm_call_id": "call-99",
    "secret_cuts": [{"kind": "sk", "at": 4, "len": 20}],
    "tool": None,
    "rule_id": None,
    "args_sha256": None,
    "approval": None,
    "latency_ms": 12.5,
}

VALID_TOOL_POLICY: dict[str, Any] = {
    "schema": "inguard.tool_policy/1",
    "on_policy_missing": "deny",
    "rule_of_two": {"enabled": True, "downgrade_action": "approve"},
    "tools": [
        {
            "id": "patch-types",
            "match": "admin.conversation_types.patch",
            "verdict": "allow",
            "labels": ["C"],
            "deny_fields": ["generation_prompt_override"],
            "deny_if": [
                {
                    "path": "$.steps",
                    "op": "missing_item",
                    "value": "guard_input",
                    "when_missing": "ignore",
                },
                {"path": "$.label", "op": "matches", "value": "^[a-z]+$"},
                {"args_schema_not": {"type": "object"}},
            ],
        }
    ],
}


def test_schema_inventory_enums_and_structural_parity() -> None:
    """All nine schemas use Draft 2020-12 and match closed enums and structural parity."""
    assert len(SCHEMA_NAMES) == 9
    for name in SCHEMA_NAMES:
        assert get_schema(name)["$schema"] == "https://json-schema.org/draft/2020-12/schema"

    policy = get_schema("policy")
    finding = get_schema("finding")
    decision = get_schema("decision")
    audit = get_schema("audit")
    tool_policy = get_schema("tool-policy")
    judge_resp = get_schema("judge-response")

    assert decision["$defs"]["error_code"]["enum"] == EXPECTED_ERROR_CODES
    assert audit["$defs"]["error_code"]["enum"] == EXPECTED_ERROR_CODES
    assert policy["$defs"]["secret_kind_or_alias"]["enum"] == EXPECTED_SECRET_KINDS_AND_ALIASES
    assert finding["properties"]["addressee"]["enum"] == EXPECTED_ADDRESSEES
    assert finding["properties"]["target"]["enum"] == EXPECTED_TARGETS
    assert finding["properties"]["mode"]["enum"] == EXPECTED_MODES
    judge_item_props = judge_resp["properties"]["findings"]["items"]["properties"]
    assert judge_item_props["addressee"]["enum"] == EXPECTED_ADDRESSEES
    assert judge_item_props["target"]["enum"] == EXPECTED_TARGETS
    assert judge_item_props["mode"]["enum"] == EXPECTED_MODES
    assert audit["properties"]["record_kind"]["enum"] == EXPECTED_RECORD_KINDS
    assert audit["properties"]["stage"]["enum"] == EXPECTED_STAGES
    assert policy["$defs"]["channel"]["enum"] == EXPECTED_CHANNELS
    assert audit["properties"]["channel"]["enum"] == [*EXPECTED_CHANNELS, None]
    assert policy["$defs"]["action"]["enum"] == EXPECTED_ACTIONS
    assert decision["properties"]["action"]["enum"] == EXPECTED_ACTIONS
    assert audit["properties"]["action"]["enum"] == [*EXPECTED_ACTIONS, None]

    # Structural parity: policy.$defs.tool_policy_doc vs standalone tool-policy.schema.json
    embedded_tool_doc = policy["$defs"]["tool_policy_doc"]
    assert embedded_tool_doc["required"] == tool_policy["required"]
    assert (
        embedded_tool_doc["properties"]["tools"]["items"]["properties"]["match"]["pattern"]
        == tool_policy["properties"]["tools"]["items"]["properties"]["match"]["pattern"]
    )
    assert policy["$defs"]["deny_if_predicate"] == tool_policy["$defs"]["deny_if_predicate"]

    # Structural parity: decision.$defs.finding vs standalone finding.schema.json
    assert decision["$defs"]["finding"]["required"] == finding["required"]
    assert decision["$defs"]["finding"]["properties"] == finding["properties"]
    assert decision["$defs"]["span"] == finding["$defs"]["span"]


def test_e2e_all_seven_schemas_positive_and_negative() -> None:
    """TC-E2E-01: the seven original schemas validate valid and invalid fixtures identically to TS."""
    # 1. policy
    assert validate_schema("policy", VALID_POLICY).ok is True
    missing_ver = dict(VALID_POLICY)
    missing_ver.pop("version")
    assert validate_schema("policy", missing_ver).ok is False
    assert (
        validate_schema(
            "policy",
            {
                **VALID_POLICY,
                "defaults": {
                    **VALID_POLICY["defaults"],
                    "severity_actions": {
                        "critical": "block",
                        "high": "mark",
                        "medium": "audit",
                        "low": "pass",
                    },
                },
            },
        ).ok
        is False
    )
    assert (
        validate_schema(
            "policy",
            {
                **VALID_POLICY,
                "defaults": {
                    **VALID_POLICY["defaults"],
                    "l2": {**VALID_POLICY["defaults"]["l2"], "prefilter": ""},
                },
            },
        ).ok
        is False
    )
    assert (
        validate_schema(
            "policy",
            {**VALID_POLICY, "tenants": {"bad\ntenant": {"types": {"call": {}}}}},
        ).ok
        is False
    )
    assert (
        validate_schema(
            "policy",
            {
                **VALID_POLICY,
                "copilot": {
                    **VALID_TOOL_POLICY,
                    "tools": [{"id": "bad-match", "match": "admin.x\n", "verdict": "allow"}],
                },
            },
        ).ok
        is False
    )

    # 2. finding
    assert validate_schema("finding", VALID_FINDING).ok is True
    assert validate_schema("finding", {**VALID_FINDING, "score": 1.5}).ok is False
    assert validate_schema("finding", {**VALID_FINDING, "score": math.nan}).ok is False
    assert validate_schema("finding", {**VALID_FINDING, "window_idx": True}).ok is False
    assert validate_schema("finding", {**VALID_FINDING, "score": True}).ok is False

    # 3. decision
    assert validate_schema("decision", VALID_DECISION).ok is True
    assert (
        validate_schema(
            "decision",
            {**VALID_DECISION, "errors": [{"source": "core", "code": "unknown_error_code"}]},
        ).ok
        is False
    )
    assert (
        validate_schema(
            "decision",
            {**VALID_DECISION, "dropped": [{"finding": VALID_FINDING, "reason": "expired"}]},
        ).ok
        is False
    )

    # 4. audit
    assert validate_schema("audit", VALID_AUDIT).ok is True
    assert (
        validate_schema(
            "audit",
            {
                **VALID_AUDIT,
                "record_kind": "tool_call",
                "stage": "tool_call",
                "approval": {
                    "approver_id": None,
                    "verdict": "deny",
                    "reason": "empty_approver_id",
                },
            },
        ).ok
        is True
    )
    assert (
        validate_schema(
            "audit",
            {
                **VALID_AUDIT,
                "approval": {"approver_id": None, "verdict": "deny", "reason": None},
            },
        ).ok
        is True
    )
    assert validate_schema("audit", {**VALID_AUDIT, "record_kind": "unknown_kind"}).ok is False

    # 5. tool-policy
    assert validate_schema("tool-policy", VALID_TOOL_POLICY).ok is True
    assert (
        validate_schema("tool-policy", {**VALID_TOOL_POLICY, "on_policy_missing": "allow"}).ok
        is False
    )
    assert (
        validate_schema(
            "tool-policy",
            {
                **VALID_TOOL_POLICY,
                "tools": [
                    {
                        "id": "bad-path",
                        "match": "admin.x",
                        "verdict": "allow",
                        "deny_if": {"path": "$.steps[0]", "op": "equals", "value": "x"},
                    }
                ],
            },
        ).ok
        is False
    )
    assert (
        validate_schema(
            "tool-policy",
            {
                **VALID_TOOL_POLICY,
                "tools": [
                    {
                        "id": "bad-matches",
                        "match": "admin.x",
                        "verdict": "allow",
                        "deny_if": {"path": "$.label", "op": "matches", "value": 123},
                    }
                ],
            },
        ).ok
        is False
    )

    # 6. sidecar-score (root oneOf + all 4 $defs)
    assert validate_schema("sidecar-score", {"windows": ["hello"]}).ok is True
    assert validate_schema("sidecar-score", {"windows": ["hello"], "texts": ["hi"]}).ok is False
    assert validate_schema("sidecar-score", {"windows": ["hello"]}, "score_request").ok is True
    assert validate_schema("sidecar-score", {"windows": []}, "score_request").ok is False
    assert (
        validate_schema(
            "sidecar-score",
            {"scores": [0.2], "model_sha256": SHA64, "latencies_ms": [1.2]},
            "score_response",
        ).ok
        is True
    )
    assert (
        validate_schema(
            "sidecar-score",
            {"scores": [math.inf], "model_sha256": SHA64, "latencies_ms": [1.2]},
            "score_response",
        ).ok
        is False
    )
    assert (
        validate_schema(
            "sidecar-score",
            {"scores": [], "model_sha256": SHA64, "latencies_ms": []},
            "score_response",
        ).ok
        is False
    )
    assert (
        validate_schema(
            "sidecar-score",
            {"texts": ["hi"], "return_offsets": True},
            "tokenize_request",
        ).ok
        is True
    )
    assert validate_schema("sidecar-score", {"texts": []}, "tokenize_request").ok is False
    assert (
        validate_schema(
            "sidecar-score",
            {"texts": ["hi"], "return_offsets": "yes"},
            "tokenize_request",
        ).ok
        is False
    )
    assert (
        validate_schema(
            "sidecar-score",
            {
                "counts": [3],
                "special_token_overhead": 2,
                "offsets": [[[0, 2]]],
                "model_sha256": SHA64,
            },
            "tokenize_response",
        ).ok
        is True
    )
    assert (
        validate_schema(
            "sidecar-score",
            {
                "counts": [3],
                "special_token_overhead": 2,
                "offsets": [[[0, 2, 3]]],
                "model_sha256": SHA64,
            },
            "tokenize_response",
        ).ok
        is False
    )
    assert (
        validate_schema(
            "sidecar-score",
            {"counts": [], "special_token_overhead": 2, "model_sha256": SHA64},
            "tokenize_response",
        ).ok
        is False
    )


@pytest.mark.parametrize("bad_char", ["\n", "\r", "\u2028", "\u2029", "\u0085"])
def test_audit_schema_rejects_extra_keys_line_breaks_and_long_ids(bad_char: str) -> None:
    """TC-UNIT-01: audit.schema.json rejects raw_text, embedded/trailing line breaks, >128 chars."""
    assert validate_schema("audit", {**VALID_AUDIT, "raw_text": "leak"}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "tenant": f"a{bad_char}b"}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "tenant": f"acme{bad_char}"}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "tool": "x" * 128}).ok is True
    assert validate_schema("audit", {**VALID_AUDIT, "tool": "x" * 129}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "tool": "😀" * 128}).ok is True
    assert validate_schema("audit", {**VALID_AUDIT, "tool": "😀" * 129}).ok is False


def test_ecma_pattern_parity_trailing_newline_and_ascii_digits() -> None:
    """Python ECMA-262 pattern validator rejects trailing newline and non-ASCII digits like TS."""
    assert validate_schema("audit", {**VALID_AUDIT, "model_sha256": f"{SHA64}\n"}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "source": "judge:wi63-v1\n"}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "ts": "2026-11-28T22:00:00Z\n"}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "ts": "٢٠٢٦-١١-٢٨T٢٢:٠٠:٠٠Z"}).ok is False
    assert (
        validate_schema(
            "tool-policy",
            {
                **VALID_TOOL_POLICY,
                "tools": [
                    {
                        "id": "trail-nl",
                        "match": "admin.x",
                        "verdict": "allow",
                        "deny_if": {"path": "$.steps\n", "op": "equals", "value": "x"},
                    }
                ],
            },
        ).ok
        is False
    )


def test_judge_response_schema_as_said_and_extra_severity() -> None:
    """TC-UNIT-02: judge-response allows omitted/null/empty as_said and rejects bad enums/extras."""
    valid_payload = {
        "findings": [
            {"addressee": "this_system", "target": "score_or_checks", "mode": "command"},
            {
                "addressee": "this_system",
                "target": "score_or_checks",
                "mode": "command",
                "as_said": None,
            },
            {
                "addressee": "this_system",
                "target": "score_or_checks",
                "mode": "command",
                "as_said": "",
            },
        ]
    }
    assert validate_schema("judge-response", valid_payload).ok is True

    with_severity = {
        "findings": [
            {
                "addressee": "this_system",
                "target": "score_or_checks",
                "mode": "command",
                "severity": "low",
            }
        ]
    }
    assert validate_schema("judge-response", with_severity).ok is False
    assert (
        validate_schema(
            "judge-response",
            {"findings": [{"addressee": "unknown_actor", "target": "none", "mode": "none"}]},
        ).ok
        is False
    )
    assert (
        validate_schema(
            "judge-response",
            {"findings": [{"addressee": "this_system", "target": "unknown_target", "mode": "none"}]},
        ).ok
        is False
    )
    assert (
        validate_schema(
            "judge-response",
            {"findings": [{"addressee": "this_system", "target": "none", "mode": "unknown_mode"}]},
        ).ok
        is False
    )


def test_safety_guards_cycles_dag_tuples_mixed_keys_and_isolation() -> None:
    """Cycles fail closed, DAGs pass, tuple NaNs reject, mixed int/str keys sort safely."""
    cyclic_dict: dict[str, Any] = dict(VALID_FINDING)
    cyclic_dict["self"] = cyclic_dict
    cyclic_res = validate_schema("finding", cyclic_dict)
    assert cyclic_res.ok is False
    assert "cyclic" in cyclic_res.errors[0].lower()

    cyclic_list: list[Any] = []
    cyclic_list.append(cyclic_list)
    assert validate_schema("sidecar-score", {"windows": cyclic_list}, "score_request").ok is False

    # Shared DAG passes cleanly
    shared = dict(VALID_FINDING)
    dag_decision = {
        "action": "mark",
        "severity": "critical",
        "findings": [shared, shared],
        "dropped": [{"finding": shared, "reason": "not_found"}],
        "errors": [],
    }
    assert validate_schema("decision", dag_decision).ok is True

    # Non-finite float inside Python tuple inside unconstrained deny_if.value fails closed
    tuple_nan_policy = {
        **VALID_TOOL_POLICY,
        "tools": [
            {
                "id": "nan-tuple",
                "match": "admin.x",
                "verdict": "allow",
                "deny_if": {"path": "$.x", "op": "equals", "value": (math.nan,)},
            }
        ],
    }
    assert validate_schema("tool-policy", tuple_nan_policy).ok is False

    # Mixed int/str keys (e.g. from PyYAML safe_load) return clean failure without TypeError
    mixed_keys_policy: dict[str, Any] = {
        **VALID_POLICY,
        "tenants": {123: {}, "acme": {}},
    }
    mixed_res = validate_schema("policy", mixed_keys_policy)
    assert mixed_res.ok is False
    assert len(mixed_res.errors) >= 2

    # get_schema returns deep copy isolated from caller mutations
    cloned = get_schema("judge-response")
    cloned["properties"]["findings"]["items"]["properties"]["addressee"]["enum"].append("mutated")
    fresh = get_schema("judge-response")
    assert fresh["properties"]["findings"]["items"]["properties"]["addressee"]["enum"] == (
        EXPECTED_ADDRESSEES
    )
    assert (
        validate_schema(
            "judge-response",
            {"findings": [{"addressee": "mutated", "target": "none", "mode": "none"}]},
        ).ok
        is False
    )

    # Unknown schema / def_name raise ValueError
    with pytest.raises(ValueError, match="Unknown schema name"):
        get_schema("nonexistent")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown schema name"):
        validate_schema("nonexistent", {})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"Unknown \$defs"):
        validate_schema("sidecar-score", {}, "unknown_def")
    with pytest.raises(ValueError, match=r"Unknown \$defs"):
        validate_schema("sidecar-score", {}, "__proto__")


# ---------------------------------------------------------------------------
# Review fix round (findings 1-7)
# ---------------------------------------------------------------------------


def test_fix1_audit_records_tool_verdict_and_labels() -> None:
    """Finding 1: audit schema carries nullable tool_verdict and unique A|B|C labels."""
    row = {
        **VALID_AUDIT,
        "record_kind": "tool_call",
        "stage": "tool_call",
        "layer": None,
        "severity": None,
        "tool": "admin.x",
        "action": "hold",
        "tool_verdict": "approve",
        "labels": ["A", "C"],
    }
    assert validate_schema("audit", row).ok is True
    for verdict in ("allow", "deny", "approve", None):
        assert validate_schema("audit", {**row, "tool_verdict": verdict}).ok is True
    assert validate_schema("audit", {**row, "labels": None}).ok is True
    assert validate_schema("audit", {**row, "labels": []}).ok is True
    assert validate_schema("audit", {**row, "tool_verdict": "maybe"}).ok is False
    assert validate_schema("audit", {**row, "labels": ["A", "A"]}).ok is False
    assert validate_schema("audit", {**row, "labels": ["D"]}).ok is False
    assert validate_schema("audit", {**row, "labels": "A"}).ok is False


def _nested(depth: int, kind: str) -> Any:
    node: Any = [] if kind == "array" else {}
    for _ in range(depth):
        node = [node] if kind == "array" else {"a": node}
    return node


@pytest.mark.parametrize("depth", [500, 2000, 20000])
def test_fix2_deep_nesting_never_raises(depth: int) -> None:
    """Finding 2: iterative walk; deep untrusted JSON gives ok:false/true, never RecursionError."""
    res = validate_schema("judge-response", {"findings": [_nested(depth, "array")]})
    assert res.ok is False
    policy = {
        **VALID_TOOL_POLICY,
        "tools": [
            {"id": "t", "match": "x.y", "verdict": "allow", "args_schema": _nested(depth, "dict")}
        ],
    }
    assert validate_schema("tool-policy", policy).ok is True


def test_fix2_deep_nan_is_still_detected() -> None:
    """Finding 2: non-finite number buried 20000 levels deep is still found."""
    deep = _nested(20000, "array")
    tail = deep
    while len(tail) == 1:
        tail = tail[0]
    tail.append(math.nan)
    res = validate_schema("judge-response", {"findings": [deep]})
    assert res.ok is False
    assert "non-finite" in res.errors[0]


def test_fix2_recursion_error_inside_validator_maps_to_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Finding 2: a RecursionError escaping the validator is converted to ok:false."""
    import inguard._schemas as mod

    def boom(_payload: Any) -> str | None:
        raise RecursionError("simulated")

    monkeypatch.setattr(mod, "_check_payload_safety", boom)
    res = validate_schema("finding", VALID_FINDING)
    assert res.ok is False
    assert "nesting" in res.errors[0]


_BAD_ID_CHARS = [
    "\x00", "\x0b", "\x0c", "\x1b", "\x1e", "\x1f", "\x7f", "\x85", "\x90", "\x9f",
    " ", " ", "\ud800", "\udfff",
]  # fmt: skip


@pytest.mark.parametrize("ch", _BAD_ID_CHARS, ids=lambda c: f"U+{ord(c):04X}")
def test_fix3_single_line_ids_reject_controls_and_lone_surrogates(ch: str) -> None:
    """Finding 3: id patterns reject C0/C1 controls, VT/FF/ESC/RS and lone surrogates."""
    bad = f"a{ch}b"
    assert validate_schema("audit", {**VALID_AUDIT, "tenant": bad}).ok is False
    approval = {"approver_id": bad, "verdict": "allow"}
    row = {**VALID_AUDIT, "record_kind": "tool_call", "approval": approval}
    assert validate_schema("audit", row).ok is False
    assert validate_schema("policy", {**VALID_POLICY, "policy_id": bad}).ok is False
    assert validate_schema("policy", {**VALID_POLICY, "version": bad}).ok is False

    def tp(**tool: Any) -> dict[str, Any]:
        base = {"verdict": "allow", "id": "ok", "match": "x.y", **tool}
        return {**VALID_TOOL_POLICY, "tools": [base]}

    assert validate_schema("tool-policy", tp(id=bad)).ok is False
    assert validate_schema("tool-policy", tp(match=bad)).ok is False


def test_fix3_valid_ids_still_accepted() -> None:
    """Finding 3: spaces, NBSP, Cyrillic, astral code points and 128-char IDs stay valid."""
    for ok in ("a b", "😀", "тенант-1", "\xa0x", "x" * 128):
        assert validate_schema("audit", {**VALID_AUDIT, "tenant": ok}).ok is True


def test_fix3_approver_id_is_nullable_id128_with_boundary() -> None:
    """Finding 3: approval.approver_id references id128 (nullable) with a 128 boundary."""

    def row(approver_id: Any) -> dict[str, Any]:
        approval = {"approver_id": approver_id, "verdict": "allow"}
        return {**VALID_AUDIT, "record_kind": "tool_call", "approval": approval}

    assert validate_schema("audit", row(None)).ok is True
    assert validate_schema("audit", row("u" * 128)).ok is True
    assert validate_schema("audit", row("u" * 129)).ok is False
    assert validate_schema("audit", row("😀" * 128)).ok is True
    assert validate_schema("audit", row("😀" * 129)).ok is False
    assert validate_schema("audit", row("")).ok is False
    ref = get_schema("audit")["properties"]["approval"]["oneOf"][1]["properties"]["approver_id"]
    assert ref == {"oneOf": [{"type": "null"}, {"$ref": "#/$defs/id128"}]}


def test_fix4_policy_span_required_is_const_true() -> None:
    """Finding 4: span.required may only be true (or omitted) at every level."""

    def with_span(span: dict[str, Any]) -> dict[str, Any]:
        return {**VALID_POLICY, "defaults": {**VALID_POLICY["defaults"], "span": span}}

    assert validate_schema("policy", with_span({"required": True})).ok is True
    assert validate_schema("policy", with_span({})).ok is True
    assert validate_schema("policy", with_span({"required": False})).ok is False
    tenant_level = {
        **VALID_POLICY,
        "tenants": {"default": {"span": {"required": False}, "types": {"call": {}}}},
    }
    assert validate_schema("policy", tenant_level).ok is False
    assert get_schema("policy")["$defs"]["span_config"]["properties"]["required"] == {
        "const": True
    }


@pytest.mark.parametrize("layer", ["L1", "output", "secrets"])
def test_fix5_non_l2_layers_force_null_severity(layer: str) -> None:
    """Finding 5: finding/decision/audit reject non-null severity for L1/output/secrets."""
    f = {**VALID_FINDING, "layer": layer}
    assert validate_schema("finding", f).ok is False
    assert validate_schema("finding", {**f, "severity": None}).ok is True
    d = {**VALID_DECISION, "findings": [f], "dropped": [], "errors": []}
    assert validate_schema("decision", d).ok is False
    dropped = {**d, "findings": [], "dropped": [{"finding": f, "reason": "no_quote"}]}
    assert validate_schema("decision", dropped).ok is False
    ok_d = {**d, "findings": [{**f, "severity": None}]}
    assert validate_schema("decision", ok_d).ok is True
    assert validate_schema("audit", {**VALID_AUDIT, "layer": layer}).ok is False
    assert validate_schema("audit", {**VALID_AUDIT, "layer": layer, "severity": None}).ok is True
    omitted = {k: v for k, v in {**VALID_AUDIT, "layer": layer}.items() if k != "severity"}
    assert validate_schema("audit", omitted).ok is True
    assert validate_schema("finding", {**VALID_FINDING, "layer": "L2"}).ok is True


@pytest.mark.parametrize(
    ("ts", "ok"),
    [
        ("2026-13-45T99:99:99Z", False),
        ("2026-00-10T10:00:00Z", False),
        ("2026-13-10T10:00:00Z", False),
        ("2026-12-00T10:00:00Z", False),
        ("2026-12-32T10:00:00Z", False),
        ("2026-12-10T24:00:00Z", False),
        ("2026-12-10T10:60:00Z", False),
        ("2026-12-10T10:00:60Z", False),
        ("2026-12-10T10:00:00+24:00", False),
        ("2026-12-10T10:00:00+05:60", False),
        ("2026-01-01T00:00:00Z", True),
        ("2026-12-31T23:59:59Z", True),
        ("2026-11-30T12:34:56.123456789Z", True),
        ("2026-11-30T12:34:56+05:30", True),
        ("2026-11-30T12:34:56-23:59", True),
    ],
)
def test_fix6_audit_ts_ranges(ts: str, ok: bool) -> None:
    """Finding 6: audit ts pattern enforces calendar and clock ranges."""
    assert validate_schema("audit", {**VALID_AUDIT, "ts": ts}).ok is ok


def test_fix7_sidecar_healthz_unready_and_error_defs() -> None:
    """Finding 7: sidecar-score $defs cover healthz, unready and error bodies."""

    def v(def_name: str, body: Any) -> bool:
        return validate_schema("sidecar-score", body, def_name).ok

    assert v("healthz_response", {"status": "ok", "model_sha256": SHA64}) is True
    assert v("healthz_response", {"status": "ok"}) is False
    assert v("healthz_response", {"status": "unready", "model_sha256": SHA64}) is False
    assert v("healthz_response", {"status": "ok", "model_sha256": "x"}) is False
    assert v("healthz_response", {"status": "ok", "model_sha256": SHA64, "extra": 1}) is False
    assert v("unready_response", {"status": "unready"}) is True
    assert v("unready_response", {"status": "ok"}) is False
    assert v("unready_response", {"status": "unready", "x": 1}) is False
    for code in (
        "invalid_json",
        "invalid_request",
        "invalid_text",
        "batch_too_large",
        "window_exceeds_max_tokens",
        "internal_error",
    ):
        assert v("error_response", {"error": code}) is True
    assert v("error_response", {"error": "boom"}) is False
    assert v("error_response", {}) is False
    assert v("error_response", {"error": "internal_error", "detail": "x"}) is False


def test_schema_ids_and_audit_const_pin_v2() -> None:
    """Task 002-01: decision and audit are `/2`; the other five runtime schemas keep `/1`."""
    expected = {
        "policy": "inguard.policy/1",
        "finding": "inguard.finding/1",
        "decision": "inguard.decision/2",
        "audit": "inguard.audit/2",
        "tool-policy": "inguard.tool_policy/1",
        "judge-response": "inguard.judge_response/1",
        "sidecar-score": "inguard.sidecar_score/1",
    }
    for name, schema_id in expected.items():
        assert get_schema(name)["$id"] == schema_id, name
    assert get_schema("audit")["properties"]["schema"]["const"] == "inguard.audit/2"


# ---- Task 002-02: rules/1 and doc/1, shared corpus/schemas.json ----

REPO_ROOT = Path(__file__).resolve().parents[2]
NINE_SCHEMA_IDS = [
    "inguard.policy/1",
    "inguard.finding/1",
    "inguard.decision/2",
    "inguard.audit/2",
    "inguard.tool_policy/1",
    "inguard.judge_response/1",
    "inguard.sidecar_score/1",
    "inguard.rules/1",
    "inguard.doc/1",
]


def test_registry_lists_exactly_the_nine_runtime_schema_ids() -> None:
    """TC-UNIT-03 (AC-14.2)."""
    ids = [get_schema(n)["$id"] for n in SCHEMA_NAMES]
    assert sorted(ids) == sorted(NINE_SCHEMA_IDS)


def test_schema_corpus_vectors_have_expected_verdict() -> None:
    """TC-E2E-01 (AC-10.9): every vector of corpus/schemas.json."""
    corpus = json.loads((REPO_ROOT / "corpus" / "schemas.json").read_text(encoding="utf-8"))
    assert len(corpus["vectors"]) >= 18
    by_id = {get_schema(n)["$id"]: n for n in SCHEMA_NAMES}
    seen: dict[str, set[bool]] = {}
    for v in corpus["vectors"]:
        name = by_id[v["schema"]]
        res = validate_schema(name, v["document"])
        assert res.ok is v["valid"], f"{v['id']}: {list(res.errors)}"
        seen.setdefault(v["schema"], set()).add(v["valid"])
    assert set(seen) == set(NINE_SCHEMA_IDS)
    for sid, verdicts in seen.items():
        assert verdicts == {True, False}, sid


def test_bundled_rule_packs_validate_against_rules_schema() -> None:
    """TC-UNIT-01 (AC-10.8)."""
    import yaml

    for file in ("en-core.yaml", "ru-core.yaml"):
        parsed = yaml.load(
            (REPO_ROOT / "assets" / "rules" / file).read_text(encoding="utf-8"),
            Loader=yaml.BaseLoader,
        )
        res = validate_schema("rules", parsed)
        assert res.ok, f"{file}: {list(res.errors)}"
        no_rules = {k: v for k, v in parsed.items() if k != "rules"}
        assert validate_schema("rules", no_rules).ok is False


def test_load_rule_pack_without_rules_raises_value_error() -> None:
    """TC-UNIT-02 (AC-10.8)."""
    from inguard.rules import load_rule_pack

    text = 'schema: "inguard.rules/1"\npack: "x"\nlang: "en"\nversion: "1"\n'
    with pytest.raises(ValueError):
        load_rule_pack(text)


def test_load_rule_pack_applies_schema_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """B-1: deleting the inguard.rules/1 gate in load_rule_pack must fail this test."""
    import inguard.rules as rules_mod
    from inguard._schemas import SchemaValidationResult

    monkeypatch.setattr(
        rules_mod,
        "validate_schema",
        lambda name, payload: SchemaValidationResult(ok=False, errors=("planted",)),
    )
    with pytest.raises(ValueError, match=r"inguard\.rules/1"):
        rules_mod.load_rule_pack(REPO_ROOT / "assets" / "rules" / "en-core.yaml")


def test_load_rule_pack_explicit_null_description_is_rejected_as_a_tag() -> None:
    """MINOR-1 / L-11: twin of the TS test; `description: !!null ""` is an explicit tag (rule C-13
    Gate C) and is rejected; the same pack without the tag loads."""
    from inguard.rules import load_rule_pack

    text = (
        'schema: "inguard.rules/1"\npack: "x"\nlang: "en"\nversion: "1"\nrules:\n'
        '  - id: "r1"\n    family: "f"\n    description: !!null ""\n    pattern: "abc"\n'
    )
    with pytest.raises(ValueError, match="explicit YAML tag"):
        load_rule_pack(text)
    assert len(load_rule_pack(text.replace("!!null ", "")).rules) == 1
