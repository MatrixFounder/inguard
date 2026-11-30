/**
 * Core orchestration types for `inguard/core`.
 *
 * Composes `Detector` and `Tokenizer` from `../detectors/types.js`, `RulePack`
 * from `../rules/index.js`, and re-exports all shared leaf domain entities from
 * `../_types.js`.
 */

import type {
  Action,
  Addressee,
  ApprovalReason,
  AuditActor,
  AuditApproval,
  AuditContext,
  AuditPolicyConfig,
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
  DetectorConfig,
  DetectorError,
  Doc,
  DropReason,
  DroppedFinding,
  ErrorCode,
  ExtraSecretPattern,
  Finding,
  L0Config,
  L1Config,
  L2Config,
  Lang,
  Layer,
  Mode,
  NormalizeConfig,
  OutputPolicyConfig,
  PolicyDefaults,
  PolicyDoc,
  PolicyOverride,
  PolicyProtectedFragment,
  PolicyResolution,
  PolicyUrlConfig,
  ResolvedOutputPolicyConfig,
  ResolvedPolicy,
  ResolvedSecretsPolicyConfig,
  SecretKind,
  SecretKindAlias,
  SecretKindOrAlias,
  SecretsPolicyConfig,
  Severity,
  SeverityActions,
  Span,
  SpanCheck,
  SpanConfig,
  Target,
  TenantBlock,
  Unit,
  Window,
} from '../_types.js';
import type { Detector, Tokenizer } from '../detectors/types.js';
import type { RulePack } from '../rules/index.js';

export {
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
} from '../_types.js';

export type {
  Action,
  Addressee,
  ApprovalReason,
  AuditActor,
  AuditApproval,
  AuditContext,
  AuditPolicyConfig,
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
  Detector,
  DetectorConfig,
  DetectorError,
  Doc,
  DropReason,
  DroppedFinding,
  ErrorCode,
  ExtraSecretPattern,
  Finding,
  L0Config,
  L1Config,
  L2Config,
  Lang,
  Layer,
  Mode,
  NormalizeConfig,
  OutputPolicyConfig,
  PolicyDefaults,
  PolicyDoc,
  PolicyOverride,
  PolicyProtectedFragment,
  PolicyResolution,
  PolicyUrlConfig,
  ResolvedOutputPolicyConfig,
  ResolvedPolicy,
  ResolvedSecretsPolicyConfig,
  RulePack,
  SecretKind,
  SecretKindAlias,
  SecretKindOrAlias,
  SecretsPolicyConfig,
  Severity,
  SeverityActions,
  Span,
  SpanCheck,
  SpanConfig,
  Target,
  TenantBlock,
  Tokenizer,
  Unit,
  Window,
};

export interface PolicyKey {
  readonly tenant: string;
  readonly type: string;
  readonly composite?: string | null;
  readonly channel?: Channel;
}

export interface PolicyHandle {
  readonly policyDoc: PolicyDoc;
  readonly policySha256: string;
}

export type PolicyInput =
  | PolicyResolution
  | {
      readonly policyDoc: PolicyDoc | PolicyHandle | Readonly<Record<string, unknown>>;
      readonly key: PolicyKey;
    };

export interface Adapters {
  readonly prefilter?: Detector;
  readonly judge?: Detector;
  readonly tokenizer?: Tokenizer;
  readonly rulePacks?: Readonly<Record<string, RulePack>>;
  readonly auditContext?: AuditContext;
  readonly deadlineMs?: number;
  readonly signal?: AbortSignal;
  /** Audit clock in epoch milliseconds (integer); defaults to `Date.now`. */
  readonly now?: () => number;
}

export interface DecideOptions {
  readonly channel?: Channel;
  readonly dropped?: readonly DroppedFinding[];
}

export interface BuildAuditRecordParams {
  readonly record_kind: AuditRecordKind;
  readonly stage: AuditStage;
  readonly channel: Channel | null;
  readonly action: Action | null;
  readonly ts?: string;
  readonly tenant?: string | null;
  readonly auditContext?: AuditContext | null;
  readonly conversation_type?: string | null;
  readonly composite_of?: string | null;
  readonly policy?: AuditPolicyRef | null;
  readonly model_sha256?: string | null;
  readonly layer?: Layer | null;
  readonly source?: string | null;
  readonly threshold?: number | null;
  readonly window?: number | null;
  readonly span?: Span | null;
  readonly addressee?: Addressee | null;
  readonly target?: Target | null;
  readonly mode?: Mode | null;
  readonly severity?: Severity | null;
  readonly score?: number | null;
  readonly as_said?: string | null;
  readonly quote_sha256?: string | null;
  readonly nonce?: string | null;
  readonly nonce_sha256?: string | null;
  readonly span_check?: SpanCheck | null;
  readonly attempt?: number | null;
  readonly error?: DetectorError | null;
  readonly llm_call_id?: string | null;
  readonly secret_cuts?: readonly AuditSecretCut[] | null;
  readonly tool?: string | null;
  readonly rule_id?: string | null;
  readonly args_sha256?: string | null;
  readonly tool_verdict?: AuditToolVerdict | null;
  readonly labels?: readonly AuditToolLabel[] | null;
  readonly approval?: AuditApproval | null;
  readonly latency_ms?: number | null;
}

export interface GuardResult {
  readonly decision: Decision;
  readonly audit: readonly AuditRecord[];
}
