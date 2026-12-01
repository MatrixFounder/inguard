"""E2E contract tests for `inguard.core` policy, severity, decide, and audit modules."""

from __future__ import annotations

from dataclasses import asdict
import json

from _resolved_policy import make_resolved_policy

from inguard import resolve_resource_path
from inguard._schemas import validate_schema
from inguard.core import (
    BuildAuditRecordParams,
    DecideOptions,
    Decision,
    DetectorError,
    PolicyKey,
    PolicyResolutionError,
    PolicyResolutionOk,
    SeverityError,
    build_audit_record,
    decide,
    load_policy,
    resolve_policy,
    severity_of,
)

DEFAULT_V1_SHA256 = "959c2f791d55fe4893e48ae1502c514831a30edc4fd47beef6dc735c17ef4af0"


def test_e2e_core_policy_severity_decide_and_audit() -> None:
    """TC-E2E-01 (contract): load_policy, resolve_policy, severity_of, decide, build_audit_record."""
    default_yaml = resolve_resource_path("assets", "policies", "default-v1.yaml").read_text(
        encoding="utf-8"
    )
    handle = load_policy(default_yaml)
    assert handle == load_policy(raw=default_yaml)
    assert handle.policy_sha256 == DEFAULT_V1_SHA256
    assert handle.policy_doc["schema"] == "inguard.policy/1"

    key = PolicyKey(tenant="default", type="default")
    res = resolve_policy(handle, key)
    assert isinstance(res, PolicyResolutionOk)
    assert res.policy.policy_sha256 == DEFAULT_V1_SHA256
    assert resolve_policy(policy_doc=handle, key=key) == res
    assert resolve_policy(handle, PolicyKey(tenant="missing", type="default")) == PolicyResolutionError(
        code="policy_missing"
    )

    sample_finding = {
        "addressee": "this_system",
        "target": "score_or_checks",
        "mode": "command",
    }
    assert severity_of(sample_finding) == "critical"
    assert severity_of(finding=sample_finding) == "critical"
    err = SeverityError()
    assert isinstance(err, ValueError)
    assert err.code == "judge_invalid"
    assert str(err) == "judge_invalid"
    assert str(SeverityError("")) == ""

    policy = make_resolved_policy(policy_sha256=DEFAULT_V1_SHA256, channels=("transcript",))
    decision = decide((), policy, ())
    assert decision == Decision(action="pass", severity=None)
    assert decide((), policy, (DetectorError(source="core:policy", code="policy_missing"),)).action == "hold"
    assert decide(findings=(), policy=policy, errors=(), opts=DecideOptions(channel="transcript")) == (
        decision
    )
    assert validate_schema("decision", json.loads(json.dumps(asdict(decision)))).ok is True

    params = BuildAuditRecordParams(
        record_kind="decision",
        stage="guard_input",
        channel="transcript",
        action="hold",
        ts="2026-01-02T03:04:05.678Z",
    )
    audit_row = build_audit_record(params)
    assert audit_row.ts == "2026-01-02T03:04:05.678Z"
    assert audit_row == build_audit_record(params=params)
    assert audit_row.schema == "inguard.audit/2"
    assert audit_row.action == "hold"
    assert validate_schema("audit", json.loads(json.dumps(asdict(audit_row)))).ok is True
