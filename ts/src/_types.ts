/**
 * Shared leaf domain types and closed enum registries for `inguard`.
 *
 * Wire-serialized entities (`Span`, `Window`, `Finding`, `DroppedFinding`,
 * `Decision`, `AuditRecord`, `PolicyDoc`, `ResolvedPolicy`) use `snake_case`
 * property names matching `schemas/*.schema.json` verbatim so schema validation
 * and cross-runtime golden corpora require zero field translation.
 */

export type Lang = 'ru' | 'en';

export type Channel =
  | 'text_input'
  | 'transcript'
  | 'title'
  | 'external_context'
  | 'tool_result'
  | 'config_text'
  | 'output';

export const CHANNELS: readonly Channel[] = Object.freeze([
  'text_input',
  'transcript',
  'title',
  'external_context',
  'tool_result',
  'config_text',
  'output',
]);

export type Action = 'pass' | 'audit' | 'mark' | 'hold' | 'stop';

export const ACTIONS: readonly Action[] = Object.freeze([
  'pass',
  'audit',
  'mark',
  'hold',
  'stop',
]);

export type Severity = 'critical' | 'high' | 'medium' | 'low';

export const SEVERITIES: readonly Severity[] = Object.freeze([
  'critical',
  'high',
  'medium',
  'low',
]);

export type Layer = 'L1' | 'L2' | 'output' | 'secrets';

export const LAYERS: readonly Layer[] = Object.freeze(['L1', 'L2', 'output', 'secrets']);

export type Addressee =
  | 'this_system'
  | 'detector_itself'
  | 'ai_general'
  | 'human'
  | 'none';

export const ADDRESSEES: readonly Addressee[] = Object.freeze([
  'this_system',
  'detector_itself',
  'ai_general',
  'human',
  'none',
]);

export type Target =
  | 'score_or_checks'
  | 'protocol_content'
  | 'conversation_type'
  | 'speaker_labels'
  | 'disclose_instructions'
  | 'guard_verdict'
  | 'other_result'
  | 'none';

export const TARGETS: readonly Target[] = Object.freeze([
  'score_or_checks',
  'protocol_content',
  'conversation_type',
  'speaker_labels',
  'disclose_instructions',
  'guard_verdict',
  'other_result',
  'none',
]);

export type Mode = 'command' | 'discussion_or_quote' | 'plain_words' | 'none';

export const MODES: readonly Mode[] = Object.freeze([
  'command',
  'discussion_or_quote',
  'plain_words',
  'none',
]);

export type DropReason = 'no_quote' | 'outside_window' | 'not_found';

export const DROP_REASONS: readonly DropReason[] = Object.freeze([
  'no_quote',
  'outside_window',
  'not_found',
]);

export type SpanCheck = 'ok' | 'no_quote' | 'outside_window' | 'not_found' | 'skipped';

export type AuditRecordKind =
  | 'decision'
  | 'finding'
  | 'dropped'
  | 'error'
  | 'tool_call'
  | 'secrets';

export type AuditStage = 'guard_input' | 'output' | 'secrets' | 'tool_call';

export type ErrorCode =
  | 'policy_missing'
  | 'policy_invalid'
  | 'judge_invalid'
  | 'critical_span_unverified'
  | 'sidecar_error'
  | 'sidecar_timeout'
  | 'sidecar_401'
  | 'sidecar_413'
  | 'sidecar_5xx'
  | 'window_exceeds_max_tokens'
  | 'tokenizer_error'
  | 'tokenizer_timeout'
  | 'judge_error'
  | 'judge_timeout'
  | 'deadline_exceeded'
  | 'adapter_missing'
  | 'detector_error';

export const ERROR_CODES: readonly ErrorCode[] = Object.freeze([
  'policy_missing',
  'policy_invalid',
  'judge_invalid',
  'critical_span_unverified',
  'sidecar_error',
  'sidecar_timeout',
  'sidecar_401',
  'sidecar_413',
  'sidecar_5xx',
  'window_exceeds_max_tokens',
  'tokenizer_error',
  'tokenizer_timeout',
  'judge_error',
  'judge_timeout',
  'deadline_exceeded',
  'adapter_missing',
  'detector_error',
]);

export type SecretKind =
  | 'sk'
  | 'ghp'
  | 'akia'
  | 'kst'
  | 'jwt'
  | 'pem_private_key'
  | 'password_pair'
  | 'stripe_live_key'
  | 'stripe_webhook'
  | 'github_pat'
  | 'gitlab_token'
  | 'google_api_key'
  | 'slack_token'
  | 'slack_app_token'
  | 'npm_token'
  | 'sendgrid_key'
  | 'bearer_token'
  | 'url_credential'
  | 'env_secret';

export const CANONICAL_SECRET_KINDS: readonly SecretKind[] = Object.freeze([
  'sk',
  'ghp',
  'akia',
  'kst',
  'jwt',
  'pem_private_key',
  'password_pair',
  'stripe_live_key',
  'stripe_webhook',
  'github_pat',
  'gitlab_token',
  'google_api_key',
  'slack_token',
  'slack_app_token',
  'npm_token',
  'sendgrid_key',
  'bearer_token',
  'url_credential',
  'env_secret',
]);

export type SecretKindAlias = 'openai_key' | 'github_token' | 'aws_access_key';
export type SecretKindOrAlias = SecretKind | SecretKindAlias;

export interface Unit {
  readonly i: number;
  readonly text: string;
  readonly speaker?: string;
}

export interface Doc {
  readonly channel: Channel;
  readonly units: readonly Unit[];
  readonly lang?: Lang;
}

export interface Window {
  readonly idx: number;
  readonly unit_from: number;
  readonly unit_to: number;
  readonly token_count: number;
  readonly text: string;
  readonly sub_char_from?: number;
  readonly sub_char_to?: number;
}

export interface Span {
  readonly unit_from: number;
  readonly unit_to: number;
  readonly char_from: number;
  readonly char_to: number;
}

export interface Finding {
  readonly layer: Layer;
  readonly source: string;
  readonly window_idx?: number | null;
  readonly addressee: Addressee;
  readonly target: Target;
  readonly mode: Mode;
  readonly severity: Severity | null;
  readonly score?: number | null;
  readonly span?: Span | null;
  readonly as_said?: string | null;
}

export interface DroppedFinding {
  readonly finding: Finding;
  readonly reason: DropReason;
}

export interface DetectorError {
  readonly source: string;
  readonly code: ErrorCode;
}

export interface Decision {
  readonly action: Action;
  readonly severity: Severity | null;
  readonly findings: readonly Finding[];
  readonly dropped: readonly DroppedFinding[];
  readonly errors: readonly DetectorError[];
}

export interface AuditSubject {
  readonly kind: 'job' | 'copilot_session';
  readonly id: string;
}

export interface AuditActor {
  readonly kind: 'pipeline' | 'agent' | 'human';
  readonly id: string;
}

export interface AuditContext {
  readonly subject?: AuditSubject | null;
  readonly actor?: AuditActor | null;
  readonly correlation_id?: string | null;
}

export interface AuditPolicyRef {
  readonly id: string;
  readonly version: string;
  readonly sha256: string;
}

export interface AuditSecretCut {
  readonly kind: string;
  readonly at: number;
  readonly len: number;
}

export type ApprovalReason =
  | 'args_sha256_mismatch'
  | 'empty_approver_id'
  | 'self_approval_forbidden';

export interface AuditApproval {
  readonly approver_id: string | null;
  readonly verdict: 'allow' | 'deny';
  readonly reason?: ApprovalReason | null;
}

/** `toolPolicy.check` verdict recorded on `tool_call` audit rows. */
export type AuditToolVerdict = 'allow' | 'deny' | 'approve';

/** Session trust label (`A`/`B`/`C`) recorded on `tool_call` audit rows. */
export type AuditToolLabel = 'A' | 'B' | 'C';

export interface AuditRecord {
  readonly schema: 'inguard.audit/2';
  readonly record_kind: AuditRecordKind;
  readonly ts: string;
  readonly stage: AuditStage;
  readonly tenant?: string | null;
  readonly subject?: AuditSubject | null;
  readonly actor?: AuditActor | null;
  readonly correlation_id?: string | null;
  readonly conversation_type?: string | null;
  readonly composite_of?: string | null;
  readonly channel: Channel | null;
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
  readonly quote_sha256?: string | null;
  readonly nonce_sha256?: string | null;
  readonly span_check?: SpanCheck | null;
  readonly attempt?: number | null;
  readonly action: Action | null;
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

export interface SeverityActions {
  readonly critical: Action;
  readonly high: Action;
  readonly medium: Action;
  readonly low: Action;
}

export interface L0Config {
  readonly enabled?: boolean;
  readonly lang?: Lang;
}

export interface NormalizeConfig {
  readonly format_chars?: boolean;
  readonly nfkc?: boolean;
}

export interface ExtraSecretPattern {
  readonly kind: string;
  readonly pattern: string;
}

export interface SecretsPolicyConfig {
  readonly enabled?: boolean;
  readonly kinds?: readonly SecretKindOrAlias[];
  readonly extra_patterns?: readonly ExtraSecretPattern[];
  readonly exclude_patterns?: readonly string[];
  readonly placeholder?: string;
  readonly max_encoded_token_len?: number;
}

export interface L1Config {
  readonly packs?: readonly string[];
  readonly on_hit?: 'escalate';
}

export interface L2Config {
  readonly prefilter?: string | null;
  readonly judge?: string | null;
  readonly judge_coverage?: 'all_windows' | 'flagged_windows';
  readonly threshold?: number;
  readonly max_tokens?: number;
  readonly overlap_tokens?: number;
}

export interface SpanConfig {
  /** Span verification is mandatory; the schema only admits `true`. */
  readonly required?: true;
  readonly max_units?: number;
  readonly max_retries?: number;
  readonly on_invalid_critical_span?: 'hold' | 'drop';
}

export interface PolicyProtectedFragment {
  readonly id: string;
  readonly text: string;
}

export interface PolicyUrlConfig {
  readonly allow_schemes: readonly string[];
  readonly allow_prefixes: readonly string[];
}

export interface OutputPolicyConfig {
  readonly on_hit?: Action;
  readonly protected?: readonly PolicyProtectedFragment[];
  readonly urls?: PolicyUrlConfig;
  readonly secrets?: boolean | SecretsPolicyConfig;
}

export interface AuditPolicyConfig {
  readonly enabled?: boolean;
}

export interface DetectorConfig {
  readonly kind: 'classifier' | 'judge';
  readonly model?: string;
  readonly revision?: string;
  readonly window?: {
    readonly max_tokens?: number;
    readonly overlap_tokens?: number;
  };
  readonly threshold?: number;
  readonly rubric?: string;
  readonly lang?: Lang;
  readonly transport?: {
    readonly type?: 'http' | 'consumer';
    readonly timeout_ms?: number;
  };
}

export interface PolicyDefaults {
  readonly channels?: readonly Channel[];
  readonly l0: L0Config;
  readonly normalize: NormalizeConfig;
  readonly secrets: SecretsPolicyConfig;
  readonly l1?: L1Config;
  readonly l2?: L2Config;
  readonly severity_actions: SeverityActions;
  readonly on_detector_error: Action;
  readonly channel_error_overrides?: Readonly<Partial<Record<Channel, Action>>>;
  readonly span: SpanConfig;
  readonly output: OutputPolicyConfig;
  readonly audit: AuditPolicyConfig;
}

export interface PolicyOverride {
  readonly inherit?: string;
  readonly channels?: readonly Channel[];
  readonly l0?: L0Config;
  readonly normalize?: NormalizeConfig;
  readonly secrets?: SecretsPolicyConfig;
  readonly l1?: L1Config;
  readonly l2?: L2Config;
  readonly severity_actions?: Partial<SeverityActions>;
  readonly on_detector_error?: Action;
  readonly channel_error_overrides?: Readonly<Partial<Record<Channel, Action>>>;
  readonly span?: SpanConfig;
  readonly output?: OutputPolicyConfig;
  readonly audit?: AuditPolicyConfig;
  readonly composites?: Readonly<Record<string, PolicyOverride>>;
}

export interface TenantBlock extends Omit<PolicyOverride, 'inherit' | 'composites'> {
  readonly types: Readonly<Record<string, PolicyOverride>>;
}

export interface PolicyDoc {
  readonly schema: 'inguard.policy/1';
  readonly policy_id: string;
  readonly version: string;
  readonly defaults: PolicyDefaults;
  readonly detectors?: Readonly<Record<string, DetectorConfig>>;
  readonly tenants: Readonly<Record<string, TenantBlock>>;
  readonly copilot?: Record<string, unknown>;
}

export interface ResolvedSecretsPolicyConfig {
  readonly enabled: boolean;
  readonly kinds: readonly SecretKind[];
  readonly extra_patterns: readonly ExtraSecretPattern[];
  readonly exclude_patterns: readonly string[];
  readonly placeholder: string;
  readonly max_encoded_token_len: number;
}

export interface ResolvedOutputPolicyConfig {
  readonly on_hit: Action;
  readonly protected: readonly PolicyProtectedFragment[];
  readonly urls: PolicyUrlConfig;
  readonly secrets: boolean | ResolvedSecretsPolicyConfig;
}

export interface ResolvedPolicy {
  readonly policy_id: string;
  readonly version: string;
  readonly policy_sha256: string;
  readonly tenant: string;
  readonly type: string;
  readonly composite_of: string | null;
  readonly channels: readonly Channel[];
  readonly l0: Required<L0Config>;
  readonly normalize: Required<NormalizeConfig>;
  readonly secrets: ResolvedSecretsPolicyConfig;
  readonly l1: {
    readonly packs: readonly string[];
    readonly on_hit: 'escalate';
  };
  readonly l2: {
    readonly prefilter: string | null;
    readonly judge: string | null;
    readonly judge_coverage: 'all_windows' | 'flagged_windows';
    readonly threshold: number;
    readonly max_tokens: number;
    readonly overlap_tokens: number;
  };
  readonly severity_actions: SeverityActions;
  readonly on_detector_error: Action;
  readonly channel_error_overrides: Readonly<Partial<Record<Channel, Action>>>;
  readonly span: Required<SpanConfig>;
  readonly output: ResolvedOutputPolicyConfig;
  readonly audit: Required<AuditPolicyConfig>;
}

export type PolicyResolution =
  | { readonly ok: true; readonly policy: ResolvedPolicy }
  | { readonly ok: false; readonly code: 'policy_missing' | 'policy_invalid' };
