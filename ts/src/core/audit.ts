/**
 * Text-free `inguard.audit/1` record builder (`inguard/core`).
 *
 * Every row is assembled from an explicit field whitelist (unknown params never reach the row),
 * `as_said` / `nonce` are reduced to SHA-256 digests, and the result is validated against
 * `schemas/audit.schema.json` before it is returned.
 */

import { sha256Utf8 } from '../_canonical.js';
import { validateSchema } from '../_schemas.js';
import type { Action, AuditRecord, BuildAuditRecordParams } from './types.js';

type Rec = Record<string, unknown>;

const TOOL_VERDICT_ACTION: Readonly<Record<string, Action>> = Object.freeze({
  allow: 'pass',
  approve: 'hold',
  deny: 'stop',
});
const NULL_SEVERITY_LAYERS: ReadonlySet<string> = new Set(['L1', 'output', 'secrets']);
// Unicode White_Space plus Cf: identical to the trimming used by `tool_policy.verifyApproval`.
const BLANK_RE = /^[\p{White_Space}\p{Cf}]*$/u;

/**
 * Typed error thrown by `buildAuditRecord` when the assembled row would violate
 * `inguard.audit/1` (bad identifier, enum, span ordering, or unhashable text).
 * Messages never echo input values.
 */
export class AuditError extends Error {
  readonly code: 'audit_invalid' = 'audit_invalid';

  /**
   * Creates an `AuditError` with code `'audit_invalid'`.
   *
   * @param message - Optional human-readable message (defaults to `'audit_invalid'`).
   */
  constructor(message?: string) {
    super(message ?? 'audit_invalid');
    this.name = 'AuditError';
  }
}

function isRecord(value: unknown): value is Rec {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function orNull<T>(value: T | undefined | null): T | null {
  return value === undefined ? null : value;
}

function digestOf(text: unknown, field: string): string | null {
  if (text === undefined || text === null) {
    return null;
  }
  if (typeof text !== 'string') {
    throw new AuditError(`${field} must be a string`);
  }
  try {
    return sha256Utf8(text);
  } catch {
    throw new AuditError(`${field} is not valid Unicode text`);
  }
}

function pickSpan(span: unknown): Rec | null {
  if (span === undefined || span === null) {
    return null;
  }
  if (!isRecord(span)) {
    throw new AuditError('span must be an object');
  }
  return {
    unit_from: span.unit_from,
    unit_to: span.unit_to,
    char_from: span.char_from,
    char_to: span.char_to,
  };
}

function pickError(error: unknown): Rec | null {
  if (error === undefined || error === null) {
    return null;
  }
  if (!isRecord(error)) {
    throw new AuditError('error must be an object');
  }
  return { source: error.source, code: error.code };
}

function pickCuts(cuts: unknown): Rec[] | null {
  if (cuts === undefined || cuts === null) {
    return null;
  }
  if (!Array.isArray(cuts)) {
    throw new AuditError('secret_cuts must be an array');
  }
  return cuts.map((cut: unknown) => {
    if (!isRecord(cut)) {
      throw new AuditError('secret_cuts entries must be objects');
    }
    return { kind: cut.kind, at: cut.at, len: cut.len };
  });
}

function pickLabels(labels: unknown): string[] | null {
  if (labels === undefined || labels === null) {
    return null;
  }
  if (!Array.isArray(labels)) {
    throw new AuditError('labels must be an array');
  }
  return [...new Set(labels as string[])].sort();
}

function pickApproval(approval: unknown): Rec | null {
  if (approval === undefined || approval === null) {
    return null;
  }
  if (!isRecord(approval)) {
    throw new AuditError('approval must be an object');
  }
  const id = approval.approver_id;
  return {
    approver_id: typeof id === 'string' && BLANK_RE.test(id) ? null : orNull(id),
    verdict: approval.verdict,
    reason: orNull(approval.reason),
  };
}

function deepFreeze<T>(value: T): T {
  if (value !== null && typeof value === 'object' && !Object.isFrozen(value)) {
    for (const item of Object.values(value as object)) {
      deepFreeze(item);
    }
    Object.freeze(value);
  }
  return value;
}

function isNonNegInt(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0;
}

/**
 * Builds a schema-valid, text-free `inguard.audit/1` `AuditRecord` for any of
 * the four stages (`guard_input`, `output`, `secrets`, `tool_call`).
 *
 * `as_said` -> `quote_sha256 = sha256(utf8(as_said))`, `nonce` -> `nonce_sha256`; neither raw
 * value is stored. `severity` is forced to `null` for layers `L1`, `output`, `secrets`. For
 * `stage: 'tool_call'` the `tool_verdict` / `labels` are recorded and the verdict decides the
 * `action` (`allow -> pass`, `approve -> hold`, `deny -> stop`). A blank approver id becomes
 * `null`. `ts` defaults to the UTC clock formatted `YYYY-MM-DDTHH:MM:SS.mmmZ`.
 *
 * @param params - Stage envelope, positions, hashes, and closed error/action codes.
 * @returns Deep-frozen schema-valid `AuditRecord`.
 * @throws {AuditError} With code `'audit_invalid'` when the row violates `inguard.audit/1`
 *   (including `unit_from > unit_to`, or `char_from > char_to` inside one unit).
 */
export function buildAuditRecord(params: BuildAuditRecordParams): AuditRecord {
  if (!isRecord(params)) {
    throw new AuditError('params must be an object');
  }
  const p = params as unknown as Rec;
  const ctx = isRecord(p.auditContext) ? p.auditContext : {};
  const subject = isRecord(ctx.subject) ? { kind: ctx.subject.kind, id: ctx.subject.id } : null;
  const actor = isRecord(ctx.actor) ? { kind: ctx.actor.kind, id: ctx.actor.id } : null;
  const policy = isRecord(p.policy)
    ? { id: p.policy.id, version: p.policy.version, sha256: p.policy.sha256 }
    : null;

  const isToolCall = p.stage === 'tool_call';
  const toolVerdict = isToolCall ? orNull(p.tool_verdict) : null;
  let action: unknown = orNull(p.action);
  if (typeof toolVerdict === 'string' && Object.prototype.hasOwnProperty.call(TOOL_VERDICT_ACTION, toolVerdict)) {
    action = TOOL_VERDICT_ACTION[toolVerdict];
  }
  const layer = orNull(p.layer);
  const severity = typeof layer === 'string' && NULL_SEVERITY_LAYERS.has(layer) ? null : orNull(p.severity);

  const asSaid = digestOf(p.as_said, 'as_said');
  const nonce = digestOf(p.nonce, 'nonce');

  const record: Rec = {
    schema: 'inguard.audit/1',
    record_kind: orNull(p.record_kind),
    ts: p.ts === undefined || p.ts === null ? new Date().toISOString() : p.ts,
    stage: orNull(p.stage),
    tenant: orNull(p.tenant),
    subject,
    actor,
    correlation_id: orNull(ctx.correlation_id),
    conversation_type: orNull(p.conversation_type),
    composite_of: orNull(p.composite_of),
    channel: orNull(p.channel),
    policy,
    model_sha256: orNull(p.model_sha256),
    layer,
    source: orNull(p.source),
    threshold: orNull(p.threshold),
    window: orNull(p.window),
    span: pickSpan(p.span),
    addressee: orNull(p.addressee),
    target: orNull(p.target),
    mode: orNull(p.mode),
    severity,
    score: orNull(p.score),
    quote_sha256: asSaid ?? orNull(p.quote_sha256),
    nonce_sha256: nonce ?? orNull(p.nonce_sha256),
    span_check: orNull(p.span_check),
    attempt: orNull(p.attempt),
    action,
    error: pickError(p.error),
    llm_call_id: orNull(p.llm_call_id),
    secret_cuts: pickCuts(p.secret_cuts),
    tool: orNull(p.tool),
    rule_id: orNull(p.rule_id),
    args_sha256: orNull(p.args_sha256),
    tool_verdict: toolVerdict,
    labels: isToolCall ? pickLabels(p.labels) : null,
    approval: pickApproval(p.approval),
    latency_ms: orNull(p.latency_ms),
  };

  const verdict = validateSchema('audit', record);
  if (!verdict.ok) {
    throw new AuditError(`audit record violates inguard.audit/1: ${verdict.errors.join('; ')}`);
  }
  const span = record.span as Rec | null;
  if (span !== null) {
    const { unit_from: uf, unit_to: ut, char_from: cf, char_to: ct } = span;
    if (isNonNegInt(uf) && isNonNegInt(ut) && isNonNegInt(cf) && isNonNegInt(ct)) {
      if (uf > ut || (uf === ut && cf > ct)) {
        throw new AuditError('span ordering violated (unit_from <= unit_to; char order within one unit)');
      }
    }
  }
  return deepFreeze(record) as unknown as AuditRecord;
}
