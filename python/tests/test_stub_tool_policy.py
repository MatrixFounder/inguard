"""E2E contract tests for `inguard.tool_policy`."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from inguard.tool_policy import (
    TOOL_LABELS,
    Approval,
    ApprovalResult,
    SessionLabels,
    ToolCall,
    ToolVerdict,
    check,
    verify_approval,
)

EXPECTED_SHA = "8a0c23b8e1d1348d0cc9cb2767c89c3796824437cc2b7d7de2a37e79c70d8a82"


def test_e2e_tool_policy_shapes_and_kwargs() -> None:
    """TC-E2E-01: check and verify_approval return real verdicts and canonical args_sha256."""
    assert TOOL_LABELS == ("A", "B", "C")
    call = ToolCall(tool="admin.tokens.mint", args={"scope": "all"})
    default_call = ToolCall(tool="admin.ping")
    policy = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny", "tools": []}
    labels = SessionLabels(labels=frozenset({"A"}))

    expected_missing = ToolVerdict(verdict="deny", rule_id="policy_missing", args_sha256=EXPECTED_SHA)
    expected_unlisted = ToolVerdict(verdict="deny", rule_id="unlisted_tool", args_sha256=EXPECTED_SHA)
    assert check(call, None) == expected_missing
    assert check(call, policy, labels) == expected_unlisted
    assert check(call=call, policy=policy, session_labels=labels) == expected_unlisted

    approval = Approval(
        args_sha256=EXPECTED_SHA,
        approver_id="admin-1",
        agent_actor_id="agent-1",
    )
    expected_approval = ApprovalResult(verdict="allow", reason=None)
    assert verify_approval(call, approval) == expected_approval
    assert verify_approval(call=call, approval=approval) == expected_approval

    with pytest.raises(FrozenInstanceError):
        expected_missing.verdict = "allow"  # type: ignore[misc]
    default_args: Any = default_call.args
    with pytest.raises(TypeError):
        default_args["x"] = 1
