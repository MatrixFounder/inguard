/**
 * Multi-unit L2 judge quote span verifier package.
 *
 * Ported from `whip-insight/skills/default/call-analysis/lib/grounding.js` and
 * `tokenize.js`, extended to `1..maxUnits` consecutive `doc.units`, split giant
 * windows (`sub_char_from`/`sub_char_to`), and raw Unicode code-point offsets:
 * - Returns `{ ok: false, reason: 'no_quote' }` when `finding.as_said` is missing,
 *   `null`, empty, or yields zero folded tokens.
 * - Tokenizes `matchView(normalize(text, normalizeOpts).text)` into whole Unicode
 *   word/number tokens (`[\p{L}\p{N}]+(?:-[\p{L}\p{N}]+)*`; `\p{M}` marks continue a word without contributing text; U+2010/U+2011 join like `-`) with contiguous
 *   numeric joiners (`'.'`, `','`, `':'`) so `"25"` never matches `"25,5"`.
 * - Two-pass KMP search (`O(H + N)`):
 *   1. Pass 1 inside `window` (`[unit_from, unit_to]` + `[sub_char_from, sub_char_to]`
 *      if split) -> `{ ok: true, span }` mapped via `mapNormSpanToRaw`.
 *   2. Pass 2 across all `doc.units` -> `{ ok: false, reason: 'outside_window' }`
 *      if found outside `window`, else `{ ok: false, reason: 'not_found' }`.
 */

import type { Doc, DropReason, Finding, Span, Window } from '../_types.js';
import type { NormalizeOptions } from '../normalize/index.js';
import { verifySpanOnDoc } from './_prepared.js';

export type { Doc, DropReason, Finding, NormalizeOptions, Span, Window };
export { SpanInputError } from './_prepared.js';
export type { SpanInputErrorCode } from './_prepared.js';

export interface VerifySpanOptions {
  readonly maxUnits: number;
  readonly window: Window;
  readonly normalizeOpts?: NormalizeOptions;
}

export type VerifySpanResult =
  | { readonly ok: true; readonly span: Span }
  | { readonly ok: false; readonly reason: DropReason };

/**
 * Verifies that an L2 judge finding quote (`as_said`) occurs as whole folded
 * tokens inside its evaluated window (spanning up to `maxUnits` consecutive
 * `doc.units`), mapped back to raw code-point offsets. Prepares `doc` once and
 * searches it (`runGuard` prepares its document once per call internally).
 *
 * @param finding - Candidate L2 finding carrying `as_said`.
 * @param doc - Original raw input document.
 * @param opts - Window bounds, `maxUnits`, and optional normalization flags.
 * @returns Frozen `{ ok: true, span }` or `{ ok: false, reason }`.
 */
export function verifySpan(
  finding: Finding,
  doc: Doc,
  opts: VerifySpanOptions,
): VerifySpanResult {
  return verifySpanOnDoc(finding, doc, opts);
}
