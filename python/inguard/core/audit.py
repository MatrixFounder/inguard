"""Text-free `inguard.audit/1` record builder (`inguard.core`).

Every row is assembled from an explicit field whitelist, `as_said` / `nonce` are reduced to
SHA-256 digests, and the result is validated against `schemas/audit.schema.json` before it is
returned.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
import time
from typing import Any

from inguard._canonical import sha256_utf8
from inguard.core._schema_errors import schema_problems
from inguard.tool_policy import _is_trimmable
from inguard.core.types import (
    AuditActor,
    AuditApproval,
    AuditPolicyRef,
    AuditRecord,
    AuditSecretCut,
    AuditSubject,
    BuildAuditRecordParams,
    DetectorError,
    Span,
)

_TOOL_VERDICT_ACTION = {"allow": "pass", "approve": "hold", "deny": "stop"}
_NULL_SEVERITY_LAYERS = frozenset({"L1", "output", "secrets"})


class AuditError(ValueError):
    """Typed error raised by `build_audit_record` when the row would violate `inguard.audit/1`.

    Messages never echo input values.
    """

    code = "audit_invalid"

    def __init__(self, message: str | None = None) -> None:
        super().__init__("audit_invalid" if message is None else message)


def _is_blank(text: str) -> bool:
    # Unicode White_Space plus Cf, shared with `tool_policy.verify_approval` trimming.
    return all(_is_trimmable(ch) for ch in text)


def _digest(text: Any, field: str) -> str | None:
    if text is None:
        return None
    if not isinstance(text, str):
        raise AuditError(f"{field} must be a string")
    try:
        return sha256_utf8(text)
    except TypeError:
        raise AuditError(f"{field} is not valid Unicode text") from None


def _default_ts() -> str:
    ms = time.time_ns() // 10**6
    moment = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


def _plain(record: AuditRecord) -> dict[str, Any]:
    return json.loads(json.dumps(asdict(record)))


def _is_nonneg_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _assemble(params: BuildAuditRecordParams) -> AuditRecord:
    p = params
    ctx = p.audit_context
    subject = AuditSubject(kind=ctx.subject.kind, id=ctx.subject.id) if ctx and ctx.subject else None
    actor = AuditActor(kind=ctx.actor.kind, id=ctx.actor.id) if ctx and ctx.actor else None
    policy = (
        AuditPolicyRef(id=p.policy.id, version=p.policy.version, sha256=p.policy.sha256)
        if p.policy is not None
        else None
    )
    span = (
        Span(
            unit_from=p.span.unit_from,
            unit_to=p.span.unit_to,
            char_from=p.span.char_from,
            char_to=p.span.char_to,
        )
        if p.span is not None
        else None
    )
    error = DetectorError(source=p.error.source, code=p.error.code) if p.error is not None else None
    cuts = (
        tuple(AuditSecretCut(kind=c.kind, at=c.at, len=c.len) for c in p.secret_cuts)
        if p.secret_cuts is not None
        else None
    )
    approval = None
    if p.approval is not None:
        approver = p.approval.approver_id
        if isinstance(approver, str) and _is_blank(approver):
            approver = None
        approval = AuditApproval(approver_id=approver, verdict=p.approval.verdict, reason=p.approval.reason)

    is_tool_call = p.stage == "tool_call"
    tool_verdict = p.tool_verdict if is_tool_call else None
    action: Any = p.action
    if isinstance(tool_verdict, str) and tool_verdict in _TOOL_VERDICT_ACTION:
        action = _TOOL_VERDICT_ACTION[tool_verdict]
    labels = None
    if is_tool_call and p.labels is not None:
        labels = tuple(sorted(set(p.labels)))
    severity = None if p.layer in _NULL_SEVERITY_LAYERS else p.severity

    quote = _digest(p.as_said, "as_said")
    nonce = _digest(p.nonce, "nonce")

    record = AuditRecord(
        schema="inguard.audit/1",
        record_kind=p.record_kind,
        ts=_default_ts() if p.ts is None else p.ts,
        stage=p.stage,
        channel=p.channel,
        action=action,
        tenant=p.tenant,
        subject=subject,
        actor=actor,
        correlation_id=ctx.correlation_id if ctx else None,
        conversation_type=p.conversation_type,
        composite_of=p.composite_of,
        policy=policy,
        model_sha256=p.model_sha256,
        layer=p.layer,
        source=p.source,
        threshold=p.threshold,
        window=p.window,
        span=span,
        addressee=p.addressee,
        target=p.target,
        mode=p.mode,
        severity=severity,
        score=p.score,
        quote_sha256=quote if quote is not None else p.quote_sha256,
        nonce_sha256=nonce if nonce is not None else p.nonce_sha256,
        span_check=p.span_check,
        attempt=p.attempt,
        error=error,
        llm_call_id=p.llm_call_id,
        secret_cuts=cuts,
        tool=p.tool,
        rule_id=p.rule_id,
        args_sha256=p.args_sha256,
        tool_verdict=tool_verdict,
        labels=labels,
        approval=approval,
        latency_ms=p.latency_ms,
    )
    try:
        problems = schema_problems("audit", _plain(record))
    except (TypeError, ValueError):
        raise AuditError("audit record is not JSON-serializable") from None
    if problems:
        raise AuditError("audit record violates inguard.audit/1: " + "; ".join(problems))
    if span is not None and all(
        _is_nonneg_int(v) for v in (span.unit_from, span.unit_to, span.char_from, span.char_to)
    ):
        if span.unit_from > span.unit_to or (
            span.unit_from == span.unit_to and span.char_from > span.char_to
        ):
            raise AuditError("span ordering violated (unit_from <= unit_to; char order within one unit)")
    return record


def build_audit_record(params: BuildAuditRecordParams) -> AuditRecord:
    """Build a schema-valid, text-free `inguard.audit/1` `AuditRecord`.

    `as_said` becomes `quote_sha256 = sha256(utf8(as_said))` and `nonce` becomes
    `nonce_sha256`; neither raw value is stored. `severity` is forced to `None` for layers
    `L1`, `output`, `secrets`. For `stage == "tool_call"` the `tool_verdict` / `labels` are
    recorded and the verdict decides the `action` (`allow -> pass`, `approve -> hold`,
    `deny -> stop`). A blank approver id becomes `None`. `ts` defaults to the UTC clock formatted
    `YYYY-MM-DDTHH:MM:SS.mmmZ`.

    Args:
        params: Stage envelope, positions, digests, and closed error/action codes.

    Returns:
        Frozen schema-valid `AuditRecord`.

    Raises:
        AuditError: With `code == "audit_invalid"` when the row violates `inguard.audit/1`
            (including `unit_from > unit_to`, or `char_from > char_to` inside one unit).
    """
    try:
        return _assemble(params)
    except AuditError:
        raise
    except (AttributeError, TypeError, ValueError, KeyError):
        raise AuditError("audit params have an invalid shape") from None


__all__ = ["AuditError", "build_audit_record"]
