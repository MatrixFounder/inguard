"""Core orchestration types for `inguard.core`.

Composes `Detector` and `Tokenizer` from `inguard.detectors.types`, `RulePack`
from `inguard.rules`, and re-exports all shared leaf domain entities from
`inguard._types`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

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
    Action,
    Addressee,
    ApprovalReason,
    AuditActor,
    AuditApproval,
    AuditContext,
    AuditPolicyRef,
    AuditRecord,
    AuditRecordKind,
    AuditSecretCut,
    AuditStage,
    AuditToolLabel,
    AuditToolVerdict,
    AuditSubject,
    Channel,
    Decision,
    DetectorError,
    Doc,
    DroppedFinding,
    DropReason,
    ErrorCode,
    ExtraSecretPattern,
    Finding,
    Lang,
    Layer,
    Mode,
    PolicyDoc,
    PolicyProtectedFragment,
    PolicyResolution,
    PolicyResolutionError,
    PolicyResolutionOk,
    PolicyUrlConfig,
    ResolvedAuditConfig,
    ResolvedL0Config,
    ResolvedL1Config,
    ResolvedL2Config,
    ResolvedNormalizeConfig,
    ResolvedOutputConfig,
    ResolvedPolicy,
    ResolvedSecretsConfig,
    ResolvedSpanConfig,
    SecretKind,
    SecretKindAlias,
    SecretKindOrAlias,
    Severity,
    SeverityActions,
    Span,
    SpanCheck,
    Target,
    Unit,
    Window,
)
from inguard.detectors.types import Detector, Tokenizer
from inguard.rules import RulePack

_EMPTY_RULE_PACKS: Mapping[str, RulePack] = MappingProxyType({})


@dataclass(frozen=True)
class PolicyKey:
    """Lookup coordinates `{tenant, type, composite?, channel?}` for `resolve_policy`."""

    tenant: str
    type: str
    composite: str | None = None
    channel: Channel | None = None


@dataclass(frozen=True)
class PolicyHandle:
    """Immutable loaded policy handle caching `policy_sha256 = sha256_canonical(policy_doc)`."""

    policy_doc: PolicyDoc
    policy_sha256: str


@dataclass(frozen=True)
class PolicyLookupInput:
    """Deferred `{policy_doc, key}` input accepted by `run_guard`."""

    policy_doc: PolicyDoc | PolicyHandle
    key: PolicyKey


PolicyInput = PolicyResolution | PolicyLookupInput


@dataclass(frozen=True)
class Adapters:
    """Runtime detector, tokenizer, rule-pack, and audit-context adapters for `run_guard`."""

    prefilter: Detector | None = None
    judge: Detector | None = None
    tokenizer: Tokenizer | None = None
    rule_packs: Mapping[str, RulePack] = field(default_factory=lambda: _EMPTY_RULE_PACKS)
    audit_context: AuditContext | None = None
    deadline_ms: int | None = None
    now: Callable[[], int] | None = None


@dataclass(frozen=True)
class DecideOptions:
    """Optional channel override and dropped findings passed to `decide`."""

    channel: Channel | None = None
    dropped: tuple[DroppedFinding, ...] = ()


@dataclass(frozen=True)
class BuildAuditRecordParams:
    """Structured parameters accepted by `build_audit_record` across all four stages."""

    record_kind: AuditRecordKind
    stage: AuditStage
    channel: Channel | None
    action: Action | None
    ts: str | None = None
    tenant: str | None = None
    audit_context: AuditContext | None = None
    conversation_type: str | None = None
    composite_of: str | None = None
    policy: AuditPolicyRef | None = None
    model_sha256: str | None = None
    layer: Layer | None = None
    source: str | None = None
    threshold: float | None = None
    window: int | None = None
    span: Span | None = None
    addressee: Addressee | None = None
    target: Target | None = None
    mode: Mode | None = None
    severity: Severity | None = None
    score: float | None = None
    as_said: str | None = None
    quote_sha256: str | None = None
    nonce: str | None = None
    nonce_sha256: str | None = None
    span_check: SpanCheck | None = None
    attempt: int | None = None
    error: DetectorError | None = None
    llm_call_id: str | None = None
    secret_cuts: tuple[AuditSecretCut, ...] | None = None
    tool: str | None = None
    rule_id: str | None = None
    args_sha256: str | None = None
    tool_verdict: AuditToolVerdict | None = None
    labels: tuple[AuditToolLabel, ...] | None = None
    approval: AuditApproval | None = None
    latency_ms: float | None = None


@dataclass(frozen=True)
class GuardResult:
    """Final enforcement `Decision` and text-free `AuditRecord` tuple from `run_guard`."""

    decision: Decision
    audit: tuple[AuditRecord, ...] = ()


__all__ = [
    "ACTIONS",
    "ADDRESSEES",
    "CANONICAL_SECRET_KINDS",
    "CHANNELS",
    "DROP_REASONS",
    "ERROR_CODES",
    "LAYERS",
    "MODES",
    "SEVERITIES",
    "TARGETS",
    "Action",
    "Adapters",
    "Addressee",
    "ApprovalReason",
    "AuditActor",
    "AuditApproval",
    "AuditContext",
    "AuditPolicyRef",
    "AuditRecord",
    "AuditRecordKind",
    "AuditSecretCut",
    "AuditStage",
    "AuditToolLabel",
    "AuditToolVerdict",
    "AuditSubject",
    "BuildAuditRecordParams",
    "Channel",
    "DecideOptions",
    "Decision",
    "Detector",
    "DetectorError",
    "Doc",
    "DropReason",
    "DroppedFinding",
    "ErrorCode",
    "ExtraSecretPattern",
    "Finding",
    "GuardResult",
    "Lang",
    "Layer",
    "Mode",
    "PolicyDoc",
    "PolicyHandle",
    "PolicyInput",
    "PolicyKey",
    "PolicyLookupInput",
    "PolicyProtectedFragment",
    "PolicyResolution",
    "PolicyResolutionError",
    "PolicyResolutionOk",
    "PolicyUrlConfig",
    "ResolvedAuditConfig",
    "ResolvedL0Config",
    "ResolvedL1Config",
    "ResolvedL2Config",
    "ResolvedNormalizeConfig",
    "ResolvedOutputConfig",
    "ResolvedPolicy",
    "ResolvedSecretsConfig",
    "ResolvedSpanConfig",
    "RulePack",
    "SecretKind",
    "SecretKindAlias",
    "SecretKindOrAlias",
    "Severity",
    "SeverityActions",
    "Span",
    "SpanCheck",
    "Target",
    "Tokenizer",
    "Unit",
    "Window",
]
