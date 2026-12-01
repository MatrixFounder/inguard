/**
 * Prepared-document seam of the span verifier (rule C-14, Task 002-07). Internal leaf module: not
 * in the package `exports` map.
 *
 * STUB: `PreparedDoc` holds the raw document and `verifySpanPrepared` calls `verifySpan`, so the
 * count of unit preparations is unchanged. Task 002-32 prepares each unit once per document.
 */

import type { Doc, Finding } from '../_types.js';
import type { NormalizeOptions } from '../normalize/index.js';
import { verifySpan } from './index.js';
import type { VerifySpanOptions, VerifySpanResult } from './index.js';

/** A document prepared once per `runGuard` call. STUB: holds the raw document. */
export interface PreparedDoc {
  readonly doc: Doc;
  readonly normalizeOpts?: NormalizeOptions;
}

/**
 * Prepares a document for repeated span verification.
 *
 * @param doc Raw input document.
 * @param normalizeOpts Normalization flags used for every unit and for the quote (recorded here).
 * @returns The prepared document. STUB: wraps `doc` unchanged.
 */
export function prepareDocument(doc: Doc, normalizeOpts?: NormalizeOptions): PreparedDoc {
  return normalizeOpts === undefined ? { doc } : { doc, normalizeOpts };
}

/**
 * Verifies a finding quote against a prepared document. The normalization options come from
 * `prepared.normalizeOpts` only, for both the units and the quote (one source of truth).
 *
 * @param finding Candidate L2 finding.
 * @param prepared Result of `prepareDocument`.
 * @param opts Window bounds and `maxUnits`; a defined `normalizeOpts` key throws `TypeError`.
 * @returns The `verifySpan` result. STUB: delegates to `verifySpan`.
 */
export function verifySpanPrepared(
  finding: Finding,
  prepared: PreparedDoc,
  opts: Omit<VerifySpanOptions, 'normalizeOpts'>,
): VerifySpanResult {
  // `Omit<>` only blocks fresh object literals, so the rejection happens at runtime (Python twin: `ValueError`).
  if ((opts as VerifySpanOptions).normalizeOpts !== undefined) {
    throw new TypeError('normalizeOpts belongs to the prepared document, not to the options');
  }
  const { normalizeOpts } = prepared;
  return verifySpan(finding, prepared.doc, normalizeOpts === undefined ? opts : { ...opts, normalizeOpts });
}
