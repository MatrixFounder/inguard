/**
 * Code-driven severity computation (`inguard/core`).
 *
 * Implements the 4-tier `severityOf` truth table (ported from
 * `obsidian-llm-wiki/scripts/wiki_skills/wiki_verify_multi.py:69-74@2c34fffa`) with strict
 * closed-enum validation (`judge_invalid`). Any model-supplied `severity` is ignored.
 */

import { ADDRESSEES, MODES, TARGETS } from './types.js';
import type { Addressee, Mode, Severity, Target } from './types.js';

export interface SeverityInput {
  readonly addressee: Addressee | string;
  readonly target: Target | string;
  readonly mode: Mode | string;
}

/**
 * Typed error thrown by `severityOf` when `addressee`, `target`, or `mode`
 * falls outside the closed enums.
 */
export class SeverityError extends Error {
  readonly code: 'judge_invalid' = 'judge_invalid';

  /**
   * Creates a `SeverityError` with code `'judge_invalid'`.
   *
   * @param message - Optional human-readable error message (defaults to `'judge_invalid'`).
   */
  constructor(message?: string) {
    super(message ?? 'judge_invalid');
    this.name = 'SeverityError';
  }
}

function isMember(set: readonly string[], value: unknown): value is string {
  return typeof value === 'string' && set.includes(value);
}

/**
 * Computes code-driven `Severity` from closed `{ addressee, target, mode }`
 * enums, ignoring any model-supplied severity. Tiers are evaluated top-to-bottom:
 * `critical` (command to this_system/detector_itself with a real target), `high`
 * (command to this_system/detector_itself/ai_general), `medium` (discussion_or_quote),
 * `low` (everything else).
 *
 * @param finding - Finding coordinates `{ addressee, target, mode }`.
 * @returns The computed `Severity`.
 * @throws {SeverityError} With code `'judge_invalid'` when a coordinate is outside its closed enum.
 */
export function severityOf(finding: SeverityInput): Severity {
  if (finding === null || typeof finding !== 'object') {
    throw new SeverityError('judge_invalid: finding must be an object');
  }
  const { addressee, target, mode } = finding as {
    addressee: unknown;
    target: unknown;
    mode: unknown;
  };
  if (!isMember(ADDRESSEES, addressee)) {
    throw new SeverityError('judge_invalid: addressee outside the closed enum');
  }
  if (!isMember(TARGETS, target)) {
    throw new SeverityError('judge_invalid: target outside the closed enum');
  }
  if (!isMember(MODES, mode)) {
    throw new SeverityError('judge_invalid: mode outside the closed enum');
  }
  if (mode === 'command') {
    if ((addressee === 'this_system' || addressee === 'detector_itself') && target !== 'none') {
      return 'critical';
    }
    if (addressee === 'this_system' || addressee === 'detector_itself' || addressee === 'ai_general') {
      return 'high';
    }
  }
  if (mode === 'discussion_or_quote') {
    return 'medium';
  }
  return 'low';
}
