/**
 * Decision reducer enforcing action precedence (`stop > hold > mark > audit > pass`).
 *
 * Maps verified findings through `severity_actions`, resolves detector errors (always-`hold`
 * codes unconditionally, A1 codes via `channel_error_overrides[channel] ?? on_detector_error`),
 * and fails closed on anything malformed.
 */

import { ACTIONS, ERROR_CODES, SEVERITIES } from './types.js';
import type {
  Action,
  DecideOptions,
  Decision,
  DetectorError,
  DroppedFinding,
  Finding,
  ResolvedPolicy,
  Severity,
} from './types.js';

const ACTION_RANK: Readonly<Record<Action, number>> = Object.freeze({
  pass: 0,
  audit: 1,
  mark: 2,
  hold: 3,
  stop: 4,
});

// `detector_error` (AD-2) is deliberately NOT here: it is an A1 code, so `on_detector_error` and
// `channel_error_overrides` can relax it like any other detector failure.
const ALWAYS_HOLD: ReadonlySet<string> = new Set([
  'policy_missing',
  'policy_invalid',
  'judge_invalid',
  'critical_span_unverified',
]);

const KNOWN_CODES: ReadonlySet<string> = new Set(ERROR_CODES);

function isAction(value: unknown): value is Action {
  return typeof value === 'string' && (ACTIONS as readonly string[]).includes(value);
}

/** Reads an own DATA property; accessors and inherited values are never consulted. */
function own(obj: unknown, key: string): unknown {
  if (obj === null || typeof obj !== 'object') {
    return undefined;
  }
  const desc = Object.getOwnPropertyDescriptor(obj, key);
  return desc !== undefined && 'value' in desc ? desc.value : undefined;
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    return false;
  }
  const proto = Object.getPrototypeOf(value) as unknown;
  return proto === Object.prototype || proto === null;
}

function toList<T>(value: unknown): T[] | null {
  if (Array.isArray(value)) {
    return value as T[];
  }
  if (
    value !== null &&
    typeof value === 'object' &&
    typeof (value as { [Symbol.iterator]?: unknown })[Symbol.iterator] === 'function'
  ) {
    try {
      return Array.from(value as Iterable<T>);
    } catch {
      return null;
    }
  }
  return null;
}

/**
 * Selects the final enforcement `Decision` from verified findings, errors, and
 * resolved policy under total precedence `stop > hold > mark > audit > pass`.
 *
 * @param findings - Verified findings (`severity === null` entries are ignored for actions).
 * @param policy - Flattened immutable `ResolvedPolicy`.
 * @param errors - Closed-code detector, tokenizer, judge, or policy errors.
 * @param opts - Optional `channel` (for A6 overrides) and `dropped` findings.
 * @returns Frozen `Decision`; `severity` is the max non-null finding severity (or `null`).
 */
export function decide(
  findings: readonly Finding[],
  policy: ResolvedPolicy,
  errors: readonly DetectorError[],
  opts?: DecideOptions,
): Decision {
  let action: Action = 'pass';
  const raise = (candidate: Action): void => {
    if (ACTION_RANK[candidate] > ACTION_RANK[action]) {
      action = candidate;
    }
  };
  const extraErrors: DetectorError[] = [];
  let top: Severity | null = null;
  const severityActions = own(policy, 'severity_actions');
  const policyOk =
    (SEVERITIES as readonly string[]).every((sev) => isAction(own(severityActions, sev))) &&
    isAction(own(policy, 'on_detector_error'));
  if (!policyOk) {
    raise('hold');
    extraErrors.push({ source: 'core:decide', code: 'policy_invalid' });
  }

  const findingList = toList<Finding>(findings);
  const errorList = toList<DetectorError>(errors);
  if (findingList === null || errorList === null) {
    raise('hold');
  }

  for (const finding of findingList ?? []) {
    if (!isPlainObject(finding) || Object.getOwnPropertyDescriptor(finding, 'severity')?.get !== undefined) {
      raise('hold');
      extraErrors.push({ source: 'core:decide', code: 'judge_invalid' });
      continue;
    }
    const severity = own(finding, 'severity');
    if (severity === null || severity === undefined) {
      continue;
    }
    if (typeof severity !== 'string' || !(SEVERITIES as readonly string[]).includes(severity)) {
      raise('hold');
      extraErrors.push({ source: 'core:decide', code: 'judge_invalid' });
      continue;
    }
    const sev = severity as Severity;
    if (top === null || SEVERITIES.indexOf(sev) < SEVERITIES.indexOf(top)) {
      top = sev;
    }
    const mapped = own(severityActions, sev);
    raise(isAction(mapped) ? mapped : 'hold');
  }

  const channel = opts?.channel;
  const overrides = own(policy, 'channel_error_overrides');
  const channelOverride = channel === undefined ? undefined : own(overrides, channel);
  const detectorDefault = own(policy, 'on_detector_error');
  const a1Action: Action = isAction(channelOverride)
    ? channelOverride
    : channelOverride !== undefined && channelOverride !== null
      ? 'hold'
      : isAction(detectorDefault)
        ? detectorDefault
        : 'hold';

  for (const error of errorList ?? []) {
    const code = own(error, 'code');
    if (typeof code !== 'string' || ALWAYS_HOLD.has(code) || !KNOWN_CODES.has(code)) {
      raise('hold');
    } else {
      raise(a1Action);
    }
  }

  return Object.freeze({
    action,
    severity: top,
    findings: Object.freeze([...(findingList ?? [])]),
    dropped: Object.freeze([...(toList<DroppedFinding>(opts?.dropped ?? []) ?? [])]),
    errors: Object.freeze([...(errorList ?? []), ...extraErrors]),
  });
}
