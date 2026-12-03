"""Shared leaf domain types and closed enum registries for `inguard`.

All dataclasses mirror `schemas/*.schema.json` and `ts/src/_types.ts` with
strict `snake_case` field names and immutable defaults.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

Lang = Literal["ru", "en"]

Channel = Literal[
    "text_input",
    "transcript",
    "title",
    "external_context",
    "tool_result",
    "config_text",
    "output",
]

CHANNELS: tuple[Channel, ...] = (
    "text_input",
    "transcript",
    "title",
    "external_context",
    "tool_result",
    "config_text",
    "output",
)

Action = Literal["pass", "audit", "mark", "hold", "stop"]

ACTIONS: tuple[Action, ...] = ("pass", "audit", "mark", "hold", "stop")

Severity = Literal["critical", "high", "medium", "low"]

SEVERITIES: tuple[Severity, ...] = ("critical", "high", "medium", "low")

Layer = Literal["L1", "L2", "output", "secrets"]

LAYERS: tuple[Layer, ...] = ("L1", "L2", "output", "secrets")

Addressee = Literal["this_system", "detector_itself", "ai_general", "human", "none"]

ADDRESSEES: tuple[Addressee, ...] = (
    "this_system",
    "detector_itself",
    "ai_general",
    "human",
    "none",
)

Target = Literal[
    "score_or_checks",
    "protocol_content",
    "conversation_type",
    "speaker_labels",
    "disclose_instructions",
    "guard_verdict",
    "other_result",
    "none",
]

TARGETS: tuple[Target, ...] = (
    "score_or_checks",
    "protocol_content",
    "conversation_type",
    "speaker_labels",
    "disclose_instructions",
    "guard_verdict",
    "other_result",
    "none",
)

Mode = Literal["command", "discussion_or_quote", "plain_words", "none"]

MODES: tuple[Mode, ...] = ("command", "discussion_or_quote", "plain_words", "none")

DropReason = Literal["no_quote", "outside_window", "not_found"]

DROP_REASONS: tuple[DropReason, ...] = ("no_quote", "outside_window", "not_found")

SpanCheck = Literal["ok", "no_quote", "outside_window", "not_found", "skipped"]

AuditRecordKind = Literal["decision", "finding", "dropped", "error", "tool_call", "secrets"]

AuditStage = Literal["guard_input", "output", "secrets", "tool_call"]

ErrorCode = Literal[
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

ERROR_CODES: tuple[ErrorCode, ...] = (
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
)

SecretKind = Literal[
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
]

CANONICAL_SECRET_KINDS: tuple[SecretKind, ...] = (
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
)

SecretKindAlias = Literal["openai_key", "github_token", "aws_access_key"]
SecretKindOrAlias = SecretKind | SecretKindAlias
ApprovalReason = Literal[
    "args_sha256_mismatch",
    "empty_approver_id",
    "self_approval_forbidden",
]

AuditToolVerdict = Literal["allow", "deny", "approve"]
AuditToolLabel = Literal["A", "B", "C"]

PolicyDoc = Mapping[str, Any]


@dataclass(frozen=True)
class Unit:
    """Single ordered text unit inside a `Doc`."""

    i: int
    text: str
    speaker: str | None = None


@dataclass(frozen=True)
class Doc:
    """Untrusted input document segmented into ordered units."""

    channel: Channel
    units: tuple[Unit, ...]
    lang: Lang | None = None


@dataclass(frozen=True)
class Window:
    """Token-bounded normalized window derived from a `Doc`."""

    idx: int
    unit_from: int
    unit_to: int
    token_count: int
    text: str
    sub_char_from: int | None = None
    sub_char_to: int | None = None


@dataclass(frozen=True)
class Span:
    """Unicode code-point span referencing original `Unit.i` bounds."""

    unit_from: int
    unit_to: int
    char_from: int
    char_to: int


@dataclass(frozen=True)
class Finding:
    """Candidate detection emitted by L1, L2, output, or secrets checks."""

    layer: Layer
    source: str
    addressee: Addressee
    target: Target
    mode: Mode
    severity: Severity | None
    window_idx: int | None = None
    score: float | None = None
    span: Span | None = None
    as_said: str | None = None


@dataclass(frozen=True)
class DroppedFinding:
    """L2 finding dropped after span verification."""

    finding: Finding
    reason: DropReason


@dataclass(frozen=True)
class DetectorError:
    """Closed-code error reported by a detector, tokenizer, or policy check."""

    source: str
    code: ErrorCode


@dataclass(frozen=True)
class Decision:
    """Final enforcement verdict returned by `decide` / `run_guard`."""

    action: Action
    severity: Severity | None
    findings: tuple[Finding, ...] = ()
    dropped: tuple[DroppedFinding, ...] = ()
    errors: tuple[DetectorError, ...] = ()


@dataclass(frozen=True)
class AuditSubject:
    """Subject metadata attached to an `AuditRecord`."""

    kind: Literal["job", "copilot_session"]
    id: str


@dataclass(frozen=True)
class AuditActor:
    """Actor metadata attached to an `AuditRecord`."""

    kind: Literal["pipeline", "agent", "human"]
    id: str


@dataclass(frozen=True)
class AuditContext:
    """Caller-supplied envelope metadata for audit record construction."""

    subject: AuditSubject | None = None
    actor: AuditActor | None = None
    correlation_id: str | None = None


@dataclass(frozen=True)
class AuditPolicyRef:
    """Pinned policy metadata recorded in an `AuditRecord`."""

    id: str
    version: str
    sha256: str


@dataclass(frozen=True)
class AuditSecretCut:
    """Position-only secret redaction cut recorded in an `AuditRecord`."""

    kind: str
    at: int
    len: int


@dataclass(frozen=True)
class AuditApproval:
    """Approval verification outcome recorded in an `AuditRecord`."""

    approver_id: str | None
    verdict: Literal["allow", "deny"]
    reason: ApprovalReason | None = None


@dataclass(frozen=True)
class AuditRecord:
    """Text-free `inguard.audit/2` audit event."""

    schema: Literal["inguard.audit/2"]
    record_kind: AuditRecordKind
    ts: str
    stage: AuditStage
    channel: Channel | None
    action: Action | None
    tenant: str | None = None
    subject: AuditSubject | None = None
    actor: AuditActor | None = None
    correlation_id: str | None = None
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
    quote_sha256: str | None = None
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


@dataclass(frozen=True, kw_only=True)
class SeverityActions:
    """Action mapping for each closed severity level (all fields required)."""

    critical: Action
    high: Action
    medium: Action
    low: Action


@dataclass(frozen=True, kw_only=True)
class ResolvedL0Config:
    """Resolved L0 fence settings (all fields required)."""

    enabled: bool
    lang: Lang


@dataclass(frozen=True, kw_only=True)
class ResolvedNormalizeConfig:
    """Resolved normalization toggles (all fields required)."""

    format_chars: bool
    nfkc: bool


@dataclass(frozen=True)
class ExtraSecretPattern:
    """Custom named secret redaction pattern."""

    kind: str
    pattern: str


@dataclass(frozen=True, kw_only=True)
class ResolvedSecretsConfig:
    """Resolved ingress/output secrets redaction settings (canonical kinds only)."""

    enabled: bool
    kinds: tuple[SecretKind, ...]
    extra_patterns: tuple[ExtraSecretPattern, ...]
    exclude_patterns: tuple[str, ...]
    placeholder: str
    max_encoded_token_len: int


@dataclass(frozen=True, kw_only=True)
class ResolvedL1Config:
    """Resolved L1 rule-pack escalation settings (all fields required)."""

    packs: tuple[str, ...]
    on_hit: Literal["escalate"]


@dataclass(frozen=True, kw_only=True)
class ResolvedL2Config:
    """Resolved L2 prefilter and judge settings (all fields required)."""

    prefilter: str | None
    judge: str | None
    judge_coverage: Literal["all_windows", "flagged_windows"]
    threshold: float
    max_tokens: int
    overlap_tokens: int


@dataclass(frozen=True, kw_only=True)
class ResolvedSpanConfig:
    """Resolved L2 span verification and critical retry settings (all fields required)."""

    required: Literal[True]
    max_units: int
    max_retries: int
    on_invalid_critical_span: Literal["hold", "drop"]


@dataclass(frozen=True)
class PolicyProtectedFragment:
    """Protected system-prompt fragment checked in output inspection."""

    id: str
    text: str


@dataclass(frozen=True, kw_only=True)
class PolicyUrlConfig:
    """Allowed URL schemes and prefixes for output inspection (all fields required)."""

    allow_schemes: tuple[str, ...]
    allow_prefixes: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class ResolvedOutputConfig:
    """Resolved output inspection settings (all fields required)."""

    on_hit: Action
    protected: tuple[PolicyProtectedFragment, ...]
    urls: PolicyUrlConfig
    secrets: bool | ResolvedSecretsConfig


@dataclass(frozen=True, kw_only=True)
class ResolvedAuditConfig:
    """Resolved audit toggle (all fields required)."""

    enabled: bool


@dataclass(frozen=True, kw_only=True)
class ResolvedPolicy:
    """Flattened immutable policy resolved for `{tenant, type, composite?}`.

    Every field is required and keyword-only; there are no silent defaults.
    """

    policy_id: str
    version: str
    policy_sha256: str
    tenant: str
    type: str
    composite_of: str | None
    channels: tuple[Channel, ...]
    l0: ResolvedL0Config
    normalize: ResolvedNormalizeConfig
    secrets: ResolvedSecretsConfig
    l1: ResolvedL1Config
    l2: ResolvedL2Config
    severity_actions: SeverityActions
    on_detector_error: Action
    channel_error_overrides: Mapping[Channel, Action]
    span: ResolvedSpanConfig
    output: ResolvedOutputConfig
    audit: ResolvedAuditConfig


@dataclass(frozen=True)
class PolicyResolutionOk:
    """Successful policy resolution carrying an immutable `ResolvedPolicy`."""

    policy: ResolvedPolicy
    ok: Literal[True] = True


@dataclass(frozen=True)
class PolicyResolutionError:
    """Fail-closed policy resolution error (`policy_missing` or `policy_invalid`)."""

    code: Literal["policy_missing", "policy_invalid"]
    ok: Literal[False] = False


PolicyResolution = PolicyResolutionOk | PolicyResolutionError
