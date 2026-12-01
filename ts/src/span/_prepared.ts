/**
 * Prepared-document engine of the span verifier (rule C-14, Task 002-32). Internal leaf module:
 * not in the package `exports` map. Holds the whole verification engine; `index.ts` keeps the
 * public `verifySpan` contract on top of it.
 *
 * `prepareDocument` records the document and the normalization options and returns a frozen
 * `{ doc, normalizeOpts }`. The per-document cache of prepared units (`normalize` + `matchView`
 * tokens + `toSrc`) and the structural-check flag sit in a module-level `WeakMap` keyed by the
 * identity of that object. It is not a cross-document cache: an entry is reachable only through its
 * own prepared object and dies with it, so a spread copy or a hand-built object (another `doc`, other
 * options) gets its own entry. A unit is prepared on first use and at most once per `PreparedDoc`
 * (`seedPreparedUnit` lets `runGuard` hand over the normalization it already did), so one `runGuard`
 * call normalizes each unit once however many findings or retries verify against it. The document
 * must not be mutated while a `PreparedDoc` of it is in use.
 */

import type { Doc, Finding, Unit } from '../_types.js';
import { CHANNELS } from '../_types.js';
import type { NormalizeOptions, NormalizedText } from '../normalize/index.js';
import { mapNormSpanToRaw, matchView, normalize } from '../normalize/index.js';
import { __countSpanUnitPreparation } from './_stats.js';
import type { VerifySpanOptions, VerifySpanResult } from './index.js';

/** One folded whole token of a `matchView` string, offsets in code points. */
export interface FoldedToken {
  readonly text: string;
  readonly startCp: number;
  readonly endCp: number;
  readonly allDigits: boolean;
}

interface PositionedToken {
  readonly text: string;
  readonly startCp: number;
  readonly endCp: number;
  readonly unitArrayIdx: number;
  readonly unitId: number;
}

/** A document unit normalized and tokenized once. */
export interface PreparedUnit {
  readonly arrayIdx: number;
  readonly unit: Unit;
  readonly norm: NormalizedText;
  readonly tokens: readonly FoldedToken[];
}

/** A document prepared once per `runGuard` call (frozen; its cache is in `STATE`, by identity). */
export interface PreparedDoc {
  readonly doc: Doc;
  readonly normalizeOpts?: NormalizeOptions;
}

interface PreparedState {
  /** Prepared units by array index, filled on first use. */
  readonly units: Map<number, PreparedUnit>;
  /**
   * Normalizations done by the caller for the same options (`seedPreparedUnit`), by array index,
   * each with the exact source text it was made from.
   */
  readonly seeded: Map<number, { readonly text: string; readonly norm: NormalizedText }>;
  /** Set once the document passed the structural checks. */
  docChecked: boolean;
  /** Identities the state was built for; a hand-built mutable object that is reassigned gets a fresh state. */
  readonly doc: Doc;
  readonly normalizeOpts: NormalizeOptions | undefined;
}

const STATE = new WeakMap<PreparedDoc, PreparedState>();

function stateOf(prepared: PreparedDoc): PreparedState {
  let st = STATE.get(prepared);
  if (st === undefined || st.doc !== prepared.doc || st.normalizeOpts !== prepared.normalizeOpts) {
    st = {
      units: new Map(),
      seeded: new Map(),
      docChecked: false,
      doc: prepared.doc,
      normalizeOpts: prepared.normalizeOpts,
    };
    STATE.set(prepared, st);
  }
  return st;
}

const CHANNEL_SET: ReadonlySet<string> = new Set(CHANNELS);
const WORD_CHAR_RE = /^[\p{L}\p{N}]$/u;
const NUMBER_CHAR_RE = /^\p{N}$/u;
const MARK_CHAR_RE = /^\p{M}$/u;
const DIGIT_JOINERS = new Set(['.', ',', ':']);

/** Error codes for rejected `verifySpan` trusted inputs. */
export type SpanInputErrorCode = 'unit_index_not_increasing' | 'split_window_multi_unit';

/** Typed `RangeError` for violated trusted-input invariants (`Unit.i` order, split windows). */
export class SpanInputError extends RangeError {
  readonly code: SpanInputErrorCode;

  constructor(code: SpanInputErrorCode, message: string) {
    super(message);
    this.name = 'SpanInputError';
    this.code = code;
  }
}

/** Marks (`\p{M}`) continue a word and carry no token text. */
function isIgnorable(ch: string): boolean {
  return MARK_CHAR_RE.test(ch);
}

function isHyphenJoiner(ch: string): boolean {
  return ch === '-' || ch === '\u2010' || ch === '\u2011';
}

function isPlainRecord(val: unknown): val is Record<string, unknown> {
  return val !== null && typeof val === 'object' && !Array.isArray(val);
}

function isNonNegInt(val: unknown): val is number {
  return typeof val === 'number' && Number.isInteger(val) && val >= 0;
}

/**
 * Tokenizes a `matchView` string into folded whole tokens with Unicode
 * code-point offsets `[startCp, endCp)`.
 */
function tokenizeFolded(view: string): FoldedToken[] {
  if (view.length === 0) {
    return [];
  }
  const cps = Array.from(view);
  const n = cps.length;
  const rawTokens: FoldedToken[] = [];

  let i = 0;
  while (i < n) {
    const ch = cps[i]!;
    if (!WORD_CHAR_RE.test(ch)) {
      i += 1;
      continue;
    }
    const startCp = i;
    let allDigits = NUMBER_CHAR_RE.test(ch);
    const parts: string[] = [ch];
    i += 1;

    while (i < n) {
      const cur = cps[i]!;
      if (WORD_CHAR_RE.test(cur)) {
        if (allDigits && !NUMBER_CHAR_RE.test(cur)) {
          allDigits = false;
        }
        parts.push(cur);
        i += 1;
      } else if (isIgnorable(cur)) {
        i += 1;
      } else if (isHyphenJoiner(cur) && hyphenFollowedByWord(cps, i + 1)) {
        allDigits = false;
        parts.push('-');
        i += 1;
      } else {
        break;
      }
    }

    rawTokens.push({
      text: parts.join(''),
      startCp,
      endCp: i,
      allDigits,
    });
  }

  // Join contiguous digit tokens separated by '.', ',', or ':' (grounding.js parity)
  const merged: FoldedToken[] = [];
  for (const tok of rawTokens) {
    const prev = merged.length > 0 ? merged[merged.length - 1] : undefined;
    if (
      prev !== undefined &&
      prev.allDigits &&
      tok.allDigits &&
      tok.startCp === prev.endCp + 1 &&
      DIGIT_JOINERS.has(cps[prev.endCp]!)
    ) {
      merged[merged.length - 1] = {
        text: `${prev.text}${cps[prev.endCp]!}${tok.text}`,
        startCp: prev.startCp,
        endCp: tok.endCp,
        allDigits: true,
      };
    } else {
      merged.push(tok);
    }
  }

  return merged;
}

function hyphenFollowedByWord(cps: readonly string[], from: number): boolean {
  let j = from;
  while (j < cps.length && isIgnorable(cps[j]!)) j += 1;
  return j < cps.length && WORD_CHAR_RE.test(cps[j]!);
}

function buildKmpPrefix(needle: readonly string[]): Int32Array {
  const m = needle.length;
  const pi = new Int32Array(m);
  let k = 0;
  for (let i = 1; i < m; i += 1) {
    while (k > 0 && needle[k] !== needle[i]) {
      k = pi[k - 1]!;
    }
    if (needle[k] === needle[i]) {
      k += 1;
    }
    pi[i] = k;
  }
  return pi;
}

/**
 * Finds the first leftmost whole-token run in `hay` matching `needle` whose
 * underlying `doc.units` span does not exceed `maxUnits` (`O(H + N)` via KMP).
 */
function findFirstMatchingRun(
  hay: readonly PositionedToken[],
  needle: readonly string[],
  prefix: Int32Array,
  maxUnits: number,
): { readonly first: PositionedToken; readonly last: PositionedToken } | null {
  const n = hay.length;
  const m = needle.length;
  if (m === 0 || m > n) {
    return null;
  }

  let j = 0;
  for (let i = 0; i < n; i += 1) {
    const tokText = hay[i]!.text;
    while (j > 0 && needle[j] !== tokText) {
      j = prefix[j - 1]!;
    }
    if (needle[j] === tokText) {
      j += 1;
      if (j === m) {
        const startIdx = i - m + 1;
        const first = hay[startIdx]!;
        const last = hay[i]!;
        if (last.unitArrayIdx - first.unitArrayIdx + 1 <= maxUnits) {
          return { first, last };
        }
        j = prefix[j - 1]!;
      }
    }
  }
  return null;
}

/**
 * Prepares a document for repeated span verification. No `normalize` call happens here: each unit
 * is prepared on its first use by `verifySpanPrepared` and kept for the life of the result.
 *
 * @param doc Raw input document (validated on the first `verifySpanPrepared` call).
 * @param normalizeOpts Normalization flags used for every unit and for the quote.
 * @returns The prepared document.
 */
export function prepareDocument(doc: Doc, normalizeOpts?: NormalizeOptions): PreparedDoc {
  const prepared: PreparedDoc = Object.freeze(
    normalizeOpts === undefined ? { doc } : { doc, normalizeOpts },
  );
  stateOf(prepared);
  return prepared;
}

/**
 * Hands over a normalization the caller already did for unit `arrayIdx` with the SAME function and
 * options as `prepared.normalizeOpts` (`runGuard` normalizes every unit for its windows), so the
 * unit is not normalized a second time. The unit is still tokenized on first use. The seed carries
 * its source text and is used only when `prepared.doc.units[arrayIdx].text` is that exact string
 * (`===`); a misaligned seed is ignored and the unit is normalized normally.
 *
 * @param prepared Result of `prepareDocument`.
 * @param arrayIdx Index into `prepared.doc.units`.
 * @param text The unit text `norm` was made from.
 * @param norm `normalize(text, prepared.normalizeOpts)`.
 */
export function seedPreparedUnit(
  prepared: PreparedDoc,
  arrayIdx: number,
  text: string,
  norm: NormalizedText,
): void {
  stateOf(prepared).seeded.set(arrayIdx, { text, norm });
}

function checkFinding(finding: Finding): void {
  if (!isPlainRecord(finding)) {
    throw new TypeError('Expected Finding object for finding');
  }
  if (finding.as_said !== undefined && finding.as_said !== null && typeof finding.as_said !== 'string') {
    throw new TypeError(`Expected string, null, or undefined for finding.as_said, got ${typeof finding.as_said}`);
  }
}

function checkDoc(doc: Doc): void {
  if (!isPlainRecord(doc)) {
    throw new TypeError('Expected Doc object for doc');
  }
  if (typeof doc.channel !== 'string' || !CHANNEL_SET.has(doc.channel)) {
    throw new RangeError(`Invalid doc channel: ${String(doc.channel)}`);
  }
  if (!Array.isArray(doc.units)) {
    throw new TypeError('Expected doc.units to be an array');
  }
  for (let i = 0; i < doc.units.length; i += 1) {
    const u = doc.units[i];
    if (!isPlainRecord(u) || !isNonNegInt(u.i) || typeof u.text !== 'string') {
      throw new TypeError(`Invalid Unit at index ${i}`);
    }
    if (i > 0 && u.i <= doc.units[i - 1]!.i) {
      throw new SpanInputError(
        'unit_index_not_increasing',
        `doc.units[].i must be strictly increasing (index ${i}: ${u.i} after ${doc.units[i - 1]!.i})`,
      );
    }
  }
}

/** Validates `opts` and its window; returns the split bounds (both `null` when not split). */
function checkOpts(opts: VerifySpanOptions): { subFrom: number | null; subTo: number | null } {
  if (!isPlainRecord(opts)) {
    throw new TypeError('Expected VerifySpanOptions object for opts');
  }
  if (!isNonNegInt(opts.maxUnits) || opts.maxUnits < 1) {
    throw new RangeError(`Expected positive integer for maxUnits, got ${String(opts.maxUnits)}`);
  }
  if (!isPlainRecord(opts.window)) {
    throw new TypeError('Expected Window object for opts.window');
  }

  const win = opts.window;
  if (!isNonNegInt(win.unit_from) || !isNonNegInt(win.unit_to) || win.unit_from > win.unit_to) {
    throw new RangeError(
      `Invalid window unit bounds [${String(win.unit_from)}, ${String(win.unit_to)}]`,
    );
  }

  const hasSubFrom = win.sub_char_from !== undefined && win.sub_char_from !== null;
  const hasSubTo = win.sub_char_to !== undefined && win.sub_char_to !== null;
  if (hasSubFrom !== hasSubTo) {
    throw new RangeError('Window sub_char_from and sub_char_to must either both be set or both omitted');
  }
  let subFrom: number | null = null;
  let subTo: number | null = null;
  if (hasSubFrom && hasSubTo) {
    if (!isNonNegInt(win.sub_char_from) || !isNonNegInt(win.sub_char_to)) {
      throw new RangeError('Window sub_char_from and sub_char_to must be non-negative integers');
    }
    if (win.sub_char_from > win.sub_char_to) {
      throw new RangeError(
        `Invalid window sub_char bounds [${win.sub_char_from}, ${win.sub_char_to})`,
      );
    }
    if (win.unit_from !== win.unit_to) {
      throw new SpanInputError(
        'split_window_multi_unit',
        'Split sub_char bounds require window.unit_from === window.unit_to',
      );
    }
    subFrom = win.sub_char_from;
    subTo = win.sub_char_to;
  }
  return { subFrom, subTo };
}

/**
 * Two-pass search (rule C-5) on prepared data. The caller has validated finding, document and
 * options. `prepared.normalizeOpts` is the only source of normalization flags.
 */
function search(
  finding: Finding,
  prepared: PreparedDoc,
  st: PreparedState,
  opts: Pick<VerifySpanOptions, 'maxUnits' | 'window'>,
  subFrom: number | null,
  subTo: number | null,
): VerifySpanResult {
  const doc = prepared.doc;
  const win = opts.window;
  const normOpts = prepared.normalizeOpts;

  // Validate quote before scanning units; missing/blank/zero-token quote -> no_quote
  const rawQuote = finding.as_said;
  if (rawQuote === undefined || rawQuote === null || rawQuote.length === 0) {
    return Object.freeze({ ok: false, reason: 'no_quote' });
  }
  const quoteNorm = normalize(rawQuote, normOpts);
  const quoteTokens = tokenizeFolded(matchView(quoteNorm.text));
  if (quoteTokens.length === 0) {
    return Object.freeze({ ok: false, reason: 'no_quote' });
  }

  const needle = quoteTokens.map((t) => t.text);
  const kmpPrefix = buildKmpPrefix(needle);

  const getPreparedUnit = (arrayIdx: number): PreparedUnit => {
    const cached = st.units.get(arrayIdx);
    if (cached !== undefined) {
      return cached;
    }
    __countSpanUnitPreparation();
    const unit = doc.units[arrayIdx]!;
    const seed = st.seeded.get(arrayIdx);
    const norm = seed !== undefined && seed.text === unit.text ? seed.norm : normalize(unit.text, normOpts);
    const tokens = tokenizeFolded(matchView(norm.text));
    const entry: PreparedUnit = { arrayIdx, unit, norm, tokens };
    st.units.set(arrayIdx, entry);
    return entry;
  };

  // Pass 1: search contiguous in-window segments (`[unit_from, unit_to]` + optional `sub_char`)
  // so an out-of-window unit sitting between two in-window units can never be skipped across.
  let hit1: { readonly first: PositionedToken; readonly last: PositionedToken } | null = null;
  let segmentTokens: PositionedToken[] = [];

  for (let idx = 0; idx < doc.units.length; idx += 1) {
    const u = doc.units[idx]!;
    if (u.i < win.unit_from || u.i > win.unit_to) {
      if (segmentTokens.length > 0) {
        hit1 = findFirstMatchingRun(segmentTokens, needle, kmpPrefix, opts.maxUnits);
        segmentTokens = [];
        if (hit1 !== null) break;
      }
      continue;
    }
    const prep = getPreparedUnit(idx);
    for (const tok of prep.tokens) {
      if (subFrom !== null && subTo !== null) {
        if (tok.startCp < subFrom || tok.endCp > subTo) {
          continue;
        }
      }
      segmentTokens.push({
        text: tok.text,
        startCp: tok.startCp,
        endCp: tok.endCp,
        unitArrayIdx: idx,
        unitId: u.i,
      });
    }
  }
  if (hit1 === null && segmentTokens.length > 0) {
    hit1 = findFirstMatchingRun(segmentTokens, needle, kmpPrefix, opts.maxUnits);
  }

  if (hit1 !== null) {
    const { first, last } = hit1;
    const startPrep = getPreparedUnit(first.unitArrayIdx);
    const endPrep = getPreparedUnit(last.unitArrayIdx);
    let charFrom: number;
    let charTo: number;
    if (first.unitArrayIdx === last.unitArrayIdx) {
      [charFrom, charTo] = mapNormSpanToRaw(
        startPrep.norm.toSrc,
        first.startCp,
        last.endCp,
      );
    } else {
      [charFrom] = mapNormSpanToRaw(
        startPrep.norm.toSrc,
        first.startCp,
        first.endCp,
      );
      [, charTo] = mapNormSpanToRaw(
        endPrep.norm.toSrc,
        last.startCp,
        last.endCp,
      );
    }
    return Object.freeze({
      ok: true,
      span: Object.freeze({
        unit_from: first.unitId,
        unit_to: last.unitId,
        char_from: charFrom,
        char_to: charTo,
      }),
    });
  }

  // Pass 2: search across all `doc.units` (unrestricted) -> `outside_window` if found, else `not_found`
  const pass2Tokens: PositionedToken[] = [];
  for (let idx = 0; idx < doc.units.length; idx += 1) {
    const prep = getPreparedUnit(idx);
    for (const tok of prep.tokens) {
      pass2Tokens.push({
        text: tok.text,
        startCp: tok.startCp,
        endCp: tok.endCp,
        unitArrayIdx: idx,
        unitId: prep.unit.i,
      });
    }
  }

  const hit2 = findFirstMatchingRun(pass2Tokens, needle, kmpPrefix, opts.maxUnits);
  if (hit2 !== null) {
    return Object.freeze({ ok: false, reason: 'outside_window' });
  }
  return Object.freeze({ ok: false, reason: 'not_found' });
}

/**
 * Verifies a finding quote against a prepared document. The normalization options come from
 * `prepared.normalizeOpts` only, for both the units and the quote (one source of truth).
 *
 * @param finding Candidate L2 finding.
 * @param prepared Result of `prepareDocument`.
 * @param opts Window bounds and `maxUnits`; a defined `normalizeOpts` key throws `TypeError`.
 * @returns The same result `verifySpan(finding, prepared.doc, ...)` gives.
 */
export function verifySpanPrepared(
  finding: Finding,
  prepared: PreparedDoc,
  opts: Omit<VerifySpanOptions, 'normalizeOpts'>,
): VerifySpanResult {
  // `Omit<>` only blocks fresh object literals, so the rejection happens at runtime (Python twin: `ValueError`).
  if ((opts as VerifySpanOptions | null)?.normalizeOpts !== undefined) {
    throw new TypeError('normalizeOpts belongs to the prepared document, not to the options');
  }
  checkFinding(finding);
  const st = stateOf(prepared);
  if (!st.docChecked) {
    checkDoc(prepared.doc);
    st.docChecked = true;
  }
  const { subFrom, subTo } = checkOpts(opts as VerifySpanOptions);
  return search(finding, prepared, st, opts, subFrom, subTo);
}

/**
 * Backs the public `verifySpan`: validates in the historical order (finding, document, options),
 * prepares the one document with `opts.normalizeOpts`, then searches.
 */
export function verifySpanOnDoc(finding: Finding, doc: Doc, opts: VerifySpanOptions): VerifySpanResult {
  checkFinding(finding);
  checkDoc(doc);
  const { subFrom, subTo } = checkOpts(opts);
  const prepared = prepareDocument(doc, opts.normalizeOpts);
  const st = stateOf(prepared);
  st.docChecked = true;
  return search(finding, prepared, st, opts, subFrom, subTo);
}
