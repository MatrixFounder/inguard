/**
 * Synchronous static regex safety and portable-dialect guard.
 *
 * Enforces AC-6.4 portable dialect rules across JS `RegExp(..., 'u')` and
 * Python `re`, exact fixed-width lookbehind verification, static
 * exponential-backtracking rejection (`(a+)+`, `(a?a)+`, `(a?){24}a{24}`,
 * `(a|aa)+`, nullable-body repeats), static polynomial rejection (`a*a*b`, `.*.*=`), and bounded 1024-entry LRU memoization
 * with zero subprocess spawning.
 */

import type { Lang } from './_types.js';

export const MAX_REGEX_LENGTH = 512;
export const REDOS_PROBE_MS = 50;
export const START_ALLOWANCE_MS = 2000;

const MAX_CACHE_ENTRIES = 1024;
const MAX_GROUP_DEPTH = 128;
const MAX_QUANTIFIER_BOUND = 1000;
const MAX_CODE_POINT = 0x10ffff;
/** Finite variable upper bounds above this count as unbounded for the polynomial rule. */
const OPEN_REPEAT_BOUND = 32;
/** Reject when the product of overlapping variable-repeat range sizes exceeds this. */
const REPEAT_PRODUCT_LIMIT = 10_000;

export interface RegexSafetyOptions {
  readonly lang?: Lang;
}

export interface RegexSafetyResult {
  readonly ok: boolean;
  readonly reason?: string;
}

type Interval = readonly [number, number];

/**
 * A variable repeat in an overlap chain: char set, number of open (unbounded or > K) repeats `o`,
 * and the product `p` of the range sizes of the bounded repeats.
 */
interface RepeatEntry {
  readonly set: readonly Interval[];
  readonly o: number;
  readonly p: number;
}

interface AtomInfo {
  readonly minWidth: number;
  readonly maxWidth: number;
  readonly hasVariableRepeat: boolean;
  readonly hasOverlappingAlt: boolean;
  readonly firstChars: readonly Interval[];
  readonly pureLiteral: string | null;
  readonly isAssertion: boolean;
  /** Open-repeat char sets reachable at the start / end through nullable elements only. */
  readonly head?: readonly RepeatEntry[];
  readonly tail?: readonly RepeatEntry[];
  /** Union of every char the atom can match. */
  readonly allChars?: readonly Interval[];
}

class ParseRejectError extends Error {
  readonly reason: string;

  constructor(reason: string) {
    super(reason);
    this.reason = reason;
  }
}

const OK_RESULT: RegexSafetyResult = Object.freeze({ ok: true });

// Conservative (alternation-overlap) sets: union of JS `RegExp(..., 'u')` `\s` and Python `re`
// `\s`; `\S` is the complement of the intersection; `.` includes `\r`.
const WHITESPACE_INTERVALS: readonly Interval[] = [
  [0x09, 0x0d],
  [0x1c, 0x20],
  [0x85, 0x85],
  [0xa0, 0xa0],
  [0x1680, 0x1680],
  [0x2000, 0x200a],
  [0x2028, 0x2029],
  [0x202f, 0x202f],
  [0x205f, 0x205f],
  [0x3000, 0x3000],
  [0xfeff, 0xfeff],
];

const WHITESPACE_COMMON_INTERVALS: readonly Interval[] = [
  [0x09, 0x0d],
  [0x20, 0x20],
  [0xa0, 0xa0],
  [0x1680, 0x1680],
  [0x2000, 0x200a],
  [0x2028, 0x2029],
  [0x202f, 0x202f],
  [0x205f, 0x205f],
  [0x3000, 0x3000],
];

const DOT_INTERVALS: readonly Interval[] = [
  [0x00, 0x09],
  [0x0b, MAX_CODE_POINT],
];

// Exact JS `\s` / `.` sets (Python compiles through the portable helper with JS semantics);
// used by the polynomial rule so `\s+\S+` does not self-overlap.
const WHITESPACE_EXACT_INTERVALS: readonly Interval[] = [
  [0x09, 0x0d],
  [0x20, 0x20],
  [0xa0, 0xa0],
  [0x1680, 0x1680],
  [0x2000, 0x200a],
  [0x2028, 0x2029],
  [0x202f, 0x202f],
  [0x205f, 0x205f],
  [0x3000, 0x3000],
  [0xfeff, 0xfeff],
];

const DOT_EXACT_INTERVALS: readonly Interval[] = [
  [0x00, 0x09],
  [0x0b, 0x0c],
  [0x0e, 0x2027],
  [0x202a, MAX_CODE_POINT],
];

const FLAG_CHARS = new Set(['i', 'm', 's', 'x', 'a', 'u', 'L', '-']);
const PORTABLE_SYNTAX_ESCAPES = new Set([
  '^',
  '$',
  '\\',
  '.',
  '*',
  '+',
  '?',
  '(',
  ')',
  '[',
  ']',
  '{',
  '}',
  '|',
  '/',
]);
const NON_PORTABLE_ESCAPES = new Set(['c', 'A', 'Z', 'z', 'a']);

const lruCache = new Map<string, RegexSafetyResult>();

function fail(reason: string): RegexSafetyResult {
  return Object.freeze({ ok: false, reason });
}

function mergeIntervals(intervals: readonly Interval[]): Interval[] {
  if (intervals.length <= 1) {
    return intervals.slice();
  }
  const sorted = intervals
    .slice()
    .sort((a, b) => (a[0] !== b[0] ? a[0] - b[0] : a[1] - b[1]));
  const first = sorted[0];
  if (first === undefined) {
    return [];
  }
  const merged: Interval[] = [first];
  for (let i = 1; i < sorted.length; i += 1) {
    const cur = sorted[i];
    const last = merged[merged.length - 1];
    if (cur === undefined || last === undefined) {
      continue;
    }
    const [lo, hi] = cur;
    if (lo <= last[1] + 1) {
      merged[merged.length - 1] = [last[0], Math.max(last[1], hi)];
    } else {
      merged.push([lo, hi]);
    }
  }
  return merged;
}

function complementIntervals(intervals: readonly Interval[]): Interval[] {
  const merged = mergeIntervals(intervals);
  const out: Interval[] = [];
  let cursor = 0;
  for (const [lo, hi] of merged) {
    if (cursor < lo) {
      out.push([cursor, lo - 1]);
    }
    cursor = hi + 1;
  }
  if (cursor <= MAX_CODE_POINT) {
    out.push([cursor, MAX_CODE_POINT]);
  }
  return out;
}

const NON_WHITESPACE_INTERVALS: readonly Interval[] = complementIntervals(
  WHITESPACE_COMMON_INTERVALS,
);
const NON_WHITESPACE_EXACT_INTERVALS: readonly Interval[] = complementIntervals(
  WHITESPACE_EXACT_INTERVALS,
);

function intersectIntervals(a: readonly Interval[], b: readonly Interval[]): Interval[] {
  const out: Interval[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    const [aLo, aHi] = a[i]!;
    const [bLo, bHi] = b[j]!;
    const lo = Math.max(aLo, bLo);
    const hi = Math.min(aHi, bHi);
    if (lo <= hi) out.push([lo, hi]);
    if (aHi < bHi) i += 1;
    else j += 1;
  }
  return out;
}

function intervalsIntersect(a: readonly Interval[], b: readonly Interval[]): boolean {
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    const ivA = a[i];
    const ivB = b[j];
    if (ivA === undefined || ivB === undefined) {
      break;
    }
    const [aLo, aHi] = ivA;
    const [bLo, bHi] = ivB;
    if (aLo <= bHi && bLo <= aHi) {
      return true;
    }
    if (aHi < bHi) {
      i += 1;
    } else {
      j += 1;
    }
  }
  return false;
}

function isHexDigit(ch: string): boolean {
  const cp = ch.codePointAt(0) ?? -1;
  return (
    (cp >= 0x30 && cp <= 0x39) ||
    (cp >= 0x41 && cp <= 0x46) ||
    (cp >= 0x61 && cp <= 0x66)
  );
}

function isAsciiDigit(ch: string): boolean {
  const cp = ch.codePointAt(0) ?? -1;
  return cp >= 0x30 && cp <= 0x39;
}

class PortableRegexParser {
  private readonly chars: string[];
  private readonly lang: Lang | undefined;
  private readonly exact: boolean;
  private pos = 0;

  constructor(chars: string[], lang: Lang | undefined, exact: boolean) {
    this.chars = chars;
    this.lang = lang;
    this.exact = exact;
  }

  private wsSet(): readonly Interval[] {
    return this.exact ? WHITESPACE_EXACT_INTERVALS : WHITESPACE_INTERVALS;
  }

  private nonWsSet(): readonly Interval[] {
    return this.exact ? NON_WHITESPACE_EXACT_INTERVALS : NON_WHITESPACE_INTERVALS;
  }

  private dotSet(): readonly Interval[] {
    return this.exact ? DOT_EXACT_INTERVALS : DOT_INTERVALS;
  }

  parseFull(): void {
    this.parseAlternation(0, false);
    if (this.pos !== this.chars.length) {
      throw new ParseRejectError('invalid_syntax');
    }
  }

  private peek(offset = 0): string | undefined {
    return this.chars[this.pos + offset];
  }

  private parseAlternation(depth: number, expectCloseParen: boolean): AtomInfo {
    if (depth > MAX_GROUP_DEPTH) {
      throw new ParseRejectError('invalid_syntax');
    }
    const branches: AtomInfo[] = [this.parseBranch(depth)];
    while (this.peek() === '|') {
      this.pos += 1;
      branches.push(this.parseBranch(depth));
    }
    if (expectCloseParen) {
      if (this.peek() !== ')') {
        throw new ParseRejectError('invalid_syntax');
      }
      this.pos += 1;
    } else if (this.peek() === ')') {
      throw new ParseRejectError('invalid_syntax');
    }

    const firstBranch = branches[0];
    if (branches.length === 1 && firstBranch !== undefined) {
      return firstBranch;
    }

    let minWidth = Infinity;
    let maxWidth = 0;
    let hasVariableRepeat = false;
    let hasOverlappingAlt = false;
    const allFirst: Interval[] = [];
    const allHead: RepeatEntry[] = [];
    const allTail: RepeatEntry[] = [];
    const allAll: Interval[] = [];

    for (const b of branches) {
      allHead.push(...(b.head ?? []));
      allTail.push(...(b.tail ?? []));
      allAll.push(...(b.allChars ?? b.firstChars));
      minWidth = Math.min(minWidth, b.minWidth);
      maxWidth = Math.max(maxWidth, b.maxWidth);
      if (b.hasVariableRepeat) hasVariableRepeat = true;
      if (b.hasOverlappingAlt) hasOverlappingAlt = true;
      for (const iv of b.firstChars) {
        allFirst.push(iv);
      }
    }

    if (!hasOverlappingAlt) {
      for (let i = 0; i < branches.length && !hasOverlappingAlt; i += 1) {
        const bi = branches[i];
        if (bi === undefined) continue;
        for (let j = i + 1; j < branches.length; j += 1) {
          const bj = branches[j];
          if (bj === undefined) continue;
          if (bi.minWidth === 0 || bj.minWidth === 0) {
            hasOverlappingAlt = true;
            break;
          }
          if (bi.pureLiteral !== null && bj.pureLiteral !== null) {
            if (
              bi.pureLiteral.startsWith(bj.pureLiteral) ||
              bj.pureLiteral.startsWith(bi.pureLiteral)
            ) {
              hasOverlappingAlt = true;
              break;
            }
          } else if (intervalsIntersect(bi.firstChars, bj.firstChars)) {
            hasOverlappingAlt = true;
            break;
          }
        }
      }
    }

    return {
      minWidth,
      maxWidth,
      hasVariableRepeat,
      hasOverlappingAlt,
      firstChars: mergeIntervals(allFirst),
      pureLiteral: null,
      isAssertion: false,
      head: allHead,
      tail: allTail,
      allChars: mergeIntervals(allAll),
    };
  }

  private parseBranch(depth: number): AtomInfo {
    let minWidth = 0;
    let maxWidth = 0;
    let hasVariableRepeat = false;
    let hasOverlappingAlt = false;
    let stillCanStart = true;
    const firstAccumulator: Interval[] = [];
    let literalParts: string[] | null = [];
    // Open-repeat sets whose tail can still be followed by the next element via nullables only.
    let run: RepeatEntry[] = [];
    let elemIdx = -1;
    let minViolationIdx = Number.POSITIVE_INFINITY;
    let lastRequiredIdx = -1;
    // Chars of required elements absorbed by the open run; a later overlapping repeat is only
    // ambiguous when it can also cross them (`.*a.*`, but not `[ \t>]*>[ \t]*`).
    let cross: Interval[] = [];
    let headOpen = true;
    const headAcc: RepeatEntry[] = [];
    const allAcc: Interval[] = [];

    while (this.pos < this.chars.length) {
      const ch = this.peek();
      if (ch === undefined || ch === '|' || ch === ')') {
        break;
      }

      const atom = this.parseAtom(depth);
      const quant = this.parseQuantifier();
      let elem = atom;

      if (quant !== null) {
        if (atom.isAssertion) {
          throw new ParseRejectError('invalid_syntax');
        }
        const [qMin, qMax] = quant;
        if (qMax > 1) {
          if (atom.hasVariableRepeat) {
            throw new ParseRejectError('nested_quantifier');
          }
          if (atom.minWidth === 0 && qMax === Infinity) {
            throw new ParseRejectError('nested_quantifier');
          }
          if (atom.hasOverlappingAlt) {
            throw new ParseRejectError('overlapping_alternation');
          }
        }

        const nextMin = atom.minWidth * qMin;
        const nextMax =
          atom.maxWidth === 0
            ? 0
            : qMax === Infinity || atom.maxWidth === Infinity
              ? Infinity
              : atom.maxWidth * qMax;
        const elemVarRepeat = atom.hasVariableRepeat || qMin !== qMax;
        const elemLiteral = qMin === 1 && qMax === 1 ? atom.pureLiteral : null;

        elem = {
          minWidth: nextMin,
          maxWidth: nextMax,
          hasVariableRepeat: elemVarRepeat,
          hasOverlappingAlt: atom.hasOverlappingAlt,
          firstChars: qMax === 0 ? [] : atom.firstChars,
          pureLiteral: elemLiteral,
          isAssertion: false,
        };
      }

      // Static polynomial rule (exact pass only): overlapping variable repeats with only nullable
      // elements between them (also across group/alternation boundaries) are rejected when the
      // product of their range sizes exceeds REPEAT_PRODUCT_LIMIT, or when two open repeats overlap.
      elemIdx += 1;
      if (elem.minWidth > 0) lastRequiredIdx = elemIdx;
      let eHead: readonly RepeatEntry[] = atom.head ?? [];
      let eTail: readonly RepeatEntry[] = atom.tail ?? [];
      let eAll: readonly Interval[] = atom.allChars ?? atom.firstChars;
      if (quant !== null && !atom.isAssertion) {
        const [qMin, qMax] = quant;
        if (qMax === 0) {
          eHead = [];
          eTail = [];
          eAll = [];
        } else if (qMin !== qMax && eHead.length === 0 && atom.firstChars.length > 0) {
          const open = qMax === Infinity || qMax > OPEN_REPEAT_BOUND;
          const entry: RepeatEntry = {
            set: atom.firstChars,
            o: open ? 1 : 0,
            p: open ? 1 : qMax - qMin + 1,
          };
          eHead = [entry];
          eTail = [entry];
        }
      }
      let inP = 1;
      let inO = 0;
      let violated = false;
      for (const h of eHead) {
        for (const r of run) {
          if (!intervalsIntersect(r.set, h.set)) continue;
          if (intervalsIntersect(cross, complementIntervals(mergeIntervals(h.set)))) continue;
          inP = Math.max(inP, r.p);
          inO = Math.max(inO, r.o);
          if (h.o + r.o >= 2 || h.p * r.p > REPEAT_PRODUCT_LIMIT) violated = true;
        }
      }
      if (violated && this.exact) {
        // Top-level overlap followed only by nullable elements cannot backtrack (decided below).
        if (depth > 0) {
          throw new ParseRejectError('polynomial_backtracking');
        }
        minViolationIdx = Math.min(minViolationIdx, elemIdx);
      }
      const eTailP: RepeatEntry[] = eTail.map((t) => ({
        set: t.set,
        o: t.o + inO,
        p: t.p * inP,
      }));
      if (elem.minWidth > 0) {
        const runSet = mergeIntervals(run.flatMap((r) => r.set));
        const inter = intersectIntervals(eAll, runSet);
        // Only single-character separators can be absorbed by an open repeat; multi-character
        // required elements (words, groups) always reset the chain.
        if (elem.minWidth === 1 && elem.maxWidth === 1 && inter.length > 0) {
          cross = mergeIntervals([...cross, ...inter]);
          run = [...run, ...eTailP];
        } else {
          run = eTailP;
          cross = [];
        }
      } else {
        run = [...run, ...eTailP];
      }
      if (headOpen) {
        headAcc.push(...eHead);
        if (elem.minWidth > 0) headOpen = false;
      }
      allAcc.push(...eAll);

      minWidth += elem.minWidth;
      maxWidth =
        maxWidth === Infinity || elem.maxWidth === Infinity ? Infinity : maxWidth + elem.maxWidth;
      if (elem.hasVariableRepeat) hasVariableRepeat = true;
      if (elem.hasOverlappingAlt) hasOverlappingAlt = true;

      if (stillCanStart && elem.firstChars.length > 0) {
        for (const iv of elem.firstChars) {
          firstAccumulator.push(iv);
        }
      }
      if (elem.minWidth > 0) {
        stillCanStart = false;
      }

      if (literalParts !== null) {
        if (elem.pureLiteral !== null) {
          literalParts.push(elem.pureLiteral);
        } else {
          literalParts = null;
        }
      }
    }

    if (minViolationIdx < lastRequiredIdx) {
      throw new ParseRejectError('polynomial_backtracking');
    }

    return {
      minWidth,
      maxWidth,
      hasVariableRepeat,
      hasOverlappingAlt,
      firstChars: mergeIntervals(firstAccumulator),
      pureLiteral: literalParts !== null ? literalParts.join('') : null,
      isAssertion: false,
      head: headAcc,
      tail: run,
      allChars: mergeIntervals(allAcc),
    };
  }

  private parseAtom(depth: number): AtomInfo {
    const ch = this.peek();
    if (ch === undefined) {
      throw new ParseRejectError('invalid_syntax');
    }
    if (ch === '*' || ch === '+' || ch === '?' || ch === '{' || ch === '}' || ch === ']') {
      throw new ParseRejectError('invalid_syntax');
    }
    if (ch === '^' || ch === '$') {
      this.pos += 1;
      return {
        minWidth: 0,
        maxWidth: 0,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: [],
        pureLiteral: null,
        isAssertion: true,
      };
    }
    if (ch === '.') {
      this.pos += 1;
      return {
        minWidth: 1,
        maxWidth: 1,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: this.dotSet(),
        pureLiteral: null,
        isAssertion: false,
      };
    }
    if (ch === '[') {
      const intervals = this.parseCharClass();
      return {
        minWidth: 1,
        maxWidth: 1,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: intervals,
        pureLiteral: null,
        isAssertion: false,
      };
    }
    if (ch === '(') {
      return this.parseGroup(depth);
    }
    if (ch === '\\') {
      return this.parseEscapeOutsideClass();
    }

    this.pos += 1;
    const cp = ch.codePointAt(0)!;
    return {
      minWidth: 1,
      maxWidth: 1,
      hasVariableRepeat: false,
      hasOverlappingAlt: false,
      firstChars: [[cp, cp]],
      pureLiteral: ch,
      isAssertion: false,
    };
  }

  private parseGroup(depth: number): AtomInfo {
    this.pos += 1; // consume '('
    if (this.peek() !== '?') {
      return this.parseAlternation(depth + 1, true);
    }

    this.pos += 1; // consume '?'
    const next = this.peek();
    if (next === undefined) {
      throw new ParseRejectError('invalid_syntax');
    }

    if (next === ':') {
      this.pos += 1;
      return this.parseAlternation(depth + 1, true);
    }

    if (next === '=' || next === '!') {
      this.pos += 1;
      this.parseAlternation(depth + 1, true);
      return {
        minWidth: 0,
        maxWidth: 0,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: [],
        pureLiteral: null,
        isAssertion: true,
      };
    }

    if (next === '<') {
      const after = this.peek(1);
      if (after === '=' || after === '!') {
        this.pos += 2;
        const body = this.parseAlternation(depth + 1, true);
        if (body.minWidth !== body.maxWidth || !Number.isFinite(body.maxWidth)) {
          throw new ParseRejectError('variable_width_lookbehind');
        }
        return {
          minWidth: 0,
          maxWidth: 0,
          hasVariableRepeat: false,
          hasOverlappingAlt: false,
          firstChars: [],
          pureLiteral: null,
          isAssertion: true,
        };
      }
      throw new ParseRejectError('named_capture_group');
    }

    if (next === 'P') {
      const after = this.peek(1);
      if (after === '=') {
        throw new ParseRejectError('named_backreference');
      }
      if (after === '<') {
        throw new ParseRejectError('named_capture_group');
      }
      throw new ParseRejectError('non_portable_group');
    }

    if (FLAG_CHARS.has(next)) {
      let scan = this.pos;
      while (scan < this.chars.length) {
        const fc = this.chars[scan];
        if (fc === undefined || !FLAG_CHARS.has(fc)) break;
        scan += 1;
      }
      if (scan < this.chars.length && (this.chars[scan] === ':' || this.chars[scan] === ')')) {
        throw new ParseRejectError('inline_flags');
      }
      throw new ParseRejectError('invalid_syntax');
    }

    throw new ParseRejectError('non_portable_group');
  }

  private parseEscapeOutsideClass(): AtomInfo {
    this.pos += 1; // consume '\'
    const ch = this.peek();
    if (ch === undefined) {
      throw new ParseRejectError('invalid_syntax');
    }

    if ((ch === 'p' || ch === 'P') && this.peek(1) === '{') {
      throw new ParseRejectError('unicode_property_escape');
    }
    if (ch === 'w' || ch === 'W' || ch === 'd' || ch === 'D') {
      throw new ParseRejectError('shorthand_char_class');
    }
    if (ch === 'b' || ch === 'B') {
      if (this.lang === 'ru') {
        throw new ParseRejectError('word_boundary_ru');
      }
      this.pos += 1;
      return {
        minWidth: 0,
        maxWidth: 0,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: [],
        pureLiteral: null,
        isAssertion: true,
      };
    }
    if (ch >= '1' && ch <= '9') {
      throw new ParseRejectError('backreference');
    }
    if ((ch === 'k' || ch === 'g') && this.peek(1) === '<') {
      throw new ParseRejectError('named_backreference');
    }
    if (ch === 's') {
      this.pos += 1;
      return {
        minWidth: 1,
        maxWidth: 1,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: this.wsSet(),
        pureLiteral: null,
        isAssertion: false,
      };
    }
    if (ch === 'S') {
      this.pos += 1;
      return {
        minWidth: 1,
        maxWidth: 1,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: this.nonWsSet(),
        pureLiteral: null,
        isAssertion: false,
      };
    }

    const cp = this.consumeSingleCharEscape(false);
    const lit = String.fromCodePoint(cp);
    return {
      minWidth: 1,
      maxWidth: 1,
      hasVariableRepeat: false,
      hasOverlappingAlt: false,
      firstChars: [[cp, cp]],
      pureLiteral: lit,
      isAssertion: false,
    };
  }

  private consumeSingleCharEscape(inCharClass: boolean): number {
    const ch = this.peek()!;
    this.pos += 1;
    switch (ch) {
      case 'n':
        return 0x0a;
      case 'r':
        return 0x0d;
      case 't':
        return 0x09;
      case 'f':
        return 0x0c;
      case 'v':
        return 0x0b;
      case 'b':
        if (inCharClass) {
          return 0x08;
        }
        throw new ParseRejectError('invalid_syntax');
      case '0': {
        const next = this.peek(0);
        if (next !== undefined && isAsciiDigit(next)) {
          throw new ParseRejectError('invalid_syntax');
        }
        return 0x00;
      }
      case 'x': {
        const h1 = this.peek(0);
        const h2 = this.peek(1);
        if (h1 !== undefined && h2 !== undefined && isHexDigit(h1) && isHexDigit(h2)) {
          this.pos += 2;
          return Number.parseInt(h1 + h2, 16);
        }
        throw new ParseRejectError('invalid_syntax');
      }
      case 'u': {
        const hex = this.chars.slice(this.pos, this.pos + 4);
        if (hex.length !== 4 || !hex.every(isHexDigit)) {
          throw new ParseRejectError('invalid_syntax');
        }
        const cp = Number.parseInt(hex.join(''), 16);
        if (cp >= 0xd800 && cp <= 0xdfff) {
          // JS 'u' mode joins surrogate-pair escapes; Python does not.
          throw new ParseRejectError('non_portable_escape');
        }
        this.pos += 4;
        return cp;
      }
      case '-':
        if (inCharClass) {
          return 0x2d;
        }
        throw new ParseRejectError('invalid_syntax');
      default:
        if (PORTABLE_SYNTAX_ESCAPES.has(ch)) {
          return ch.codePointAt(0)!;
        }
        if (NON_PORTABLE_ESCAPES.has(ch)) {
          throw new ParseRejectError('non_portable_escape');
        }
        throw new ParseRejectError('invalid_syntax');
    }
  }

  private parseCharClass(): Interval[] {
    this.pos += 1; // consume '['
    let negated = false;
    if (this.peek() === '^') {
      negated = true;
      this.pos += 1;
    }

    const items: Array<{ cp: number | null; intervals: readonly Interval[] }> = [];
    let first = true;

    while (this.pos < this.chars.length) {
      const ch = this.peek()!;
      if (ch === ']') {
        if (first) {
          throw new ParseRejectError('invalid_syntax');
        }
        this.pos += 1;
        const flat: Interval[] = [];
        for (const item of items) {
          for (const iv of item.intervals) {
            flat.push(iv);
          }
        }
        const merged = mergeIntervals(flat);
        return negated ? complementIntervals(merged) : merged;
      }
      first = false;

      const current = this.parseClassAtom();

      if (this.peek() === '-' && this.peek(1) !== ']' && this.peek(1) !== undefined) {
        if (current.cp === null) {
          throw new ParseRejectError('invalid_syntax');
        }
        this.pos += 1; // consume '-'
        const endAtom = this.parseClassAtom();
        if (endAtom.cp === null || current.cp > endAtom.cp) {
          throw new ParseRejectError('invalid_syntax');
        }
        items.push({ cp: null, intervals: [[current.cp, endAtom.cp]] });
        continue;
      }

      items.push(current);
    }

    throw new ParseRejectError('invalid_syntax');
  }

  private parseClassAtom(): { cp: number | null; intervals: readonly Interval[] } {
    const ch = this.peek();
    if (ch === undefined) {
      throw new ParseRejectError('invalid_syntax');
    }
    if (ch === '\\') {
      this.pos += 1;
      const esc = this.peek();
      if (esc === undefined) {
        throw new ParseRejectError('invalid_syntax');
      }
      if ((esc === 'p' || esc === 'P') && this.peek(1) === '{') {
        throw new ParseRejectError('unicode_property_escape');
      }
      if (esc === 'w' || esc === 'W' || esc === 'd' || esc === 'D') {
        throw new ParseRejectError('shorthand_char_class');
      }
      if (esc === 's') {
        this.pos += 1;
        return { cp: null, intervals: this.wsSet() };
      }
      if (esc === 'S') {
        this.pos += 1;
        return { cp: null, intervals: this.nonWsSet() };
      }
      const cp = this.consumeSingleCharEscape(true);
      return { cp, intervals: [[cp, cp]] };
    }

    this.pos += 1;
    const cp = ch.codePointAt(0)!;
    return { cp, intervals: [[cp, cp]] };
  }

  private parseQuantifier(): readonly [number, number] | null {
    const ch = this.peek();
    let bounds: readonly [number, number] | null = null;

    if (ch === '*') {
      this.pos += 1;
      bounds = [0, Infinity];
    } else if (ch === '+') {
      this.pos += 1;
      bounds = [1, Infinity];
    } else if (ch === '?') {
      this.pos += 1;
      bounds = [0, 1];
    } else if (ch === '{') {
      const saved = this.pos;
      this.pos += 1;
      let minStr = '';
      while (this.pos < this.chars.length) {
        const digit = this.chars[this.pos];
        if (digit === undefined || !isAsciiDigit(digit)) break;
        minStr += digit;
        this.pos += 1;
      }
      if (minStr.length === 0) {
        this.pos = saved;
        return null;
      }
      const minVal = Number.parseInt(minStr, 10);
      if (minVal > MAX_QUANTIFIER_BOUND) {
        throw new ParseRejectError('quantifier_too_large');
      }
      if (this.peek() === '}') {
        this.pos += 1;
        bounds = [minVal, minVal];
      } else if (this.peek() === ',') {
        this.pos += 1;
        let maxStr = '';
        while (this.pos < this.chars.length) {
          const digit = this.chars[this.pos];
          if (digit === undefined || !isAsciiDigit(digit)) break;
          maxStr += digit;
          this.pos += 1;
        }
        if (this.peek() !== '}') {
          this.pos = saved;
          return null;
        }
        this.pos += 1;
        if (maxStr.length === 0) {
          bounds = [minVal, Infinity];
        } else {
          const maxVal = Number.parseInt(maxStr, 10);
          if (maxVal < minVal) {
            throw new ParseRejectError('invalid_syntax');
          }
          if (maxVal > MAX_QUANTIFIER_BOUND) {
            throw new ParseRejectError('quantifier_too_large');
          }
          bounds = [minVal, maxVal];
        }
      } else {
        this.pos = saved;
        return null;
      }
    }

    if (bounds === null) {
      return null;
    }

    // Optional lazy modifier '?'; reject possessive '+' or chained quantifiers
    if (this.peek() === '?') {
      this.pos += 1;
    }
    const after = this.peek();
    if (after === '+' || after === '*' || after === '?') {
      throw new ParseRejectError('invalid_syntax');
    }
    if (after === '{') {
      const saved = this.pos;
      if (this.parseQuantifier() !== null) {
        throw new ParseRejectError('invalid_syntax');
      }
      this.pos = saved;
    }

    return bounds;
  }
}

function analyzePattern(
  pattern: string,
  chars: string[],
  lang: Lang | undefined,
): RegexSafetyResult {
  try {
    new PortableRegexParser(chars, lang, false).parseFull();
    new PortableRegexParser(chars, lang, true).parseFull();
  } catch (err) {
    if (err instanceof ParseRejectError) {
      return fail(err.reason);
    }
    throw err;
  }

  try {
    new RegExp(pattern, 'u');
  } catch {
    return fail('invalid_syntax');
  }

  return OK_RESULT;
}

const LANG_TRIM_RE =
  /^[\t-\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+|[\t-\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+$/g;

/** Trim (Unicode whitespace) -> ASCII lowercase -> primary subtag before `-` or `_`. */
function normalizeLang(raw: unknown): Lang | undefined {
  if (typeof raw !== 'string') {
    return undefined;
  }
  const trimmed = raw.replace(LANG_TRIM_RE, '');
  const lowered = trimmed.replace(/[A-Z]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 32));
  const primary = lowered.split(/[-_]/, 1)[0] ?? '';
  return primary as Lang;
}

/**
 * Checks a regex pattern against the portable dialect and static ReDoS rules.
 *
 * Results for patterns within `MAX_REGEX_LENGTH` are memoized in a bounded
 * 1024-entry LRU cache. Runs synchronously without spawning subprocesses.
 *
 * @param pattern - Raw regular expression pattern string.
 * @param opts - Optional language rule configuration.
 * @returns Frozen `{ ok: true }` or `{ ok: false, reason }` verdict.
 */
export function checkRegexSafety(
  pattern: string,
  opts?: RegexSafetyOptions,
): RegexSafetyResult {
  if (typeof pattern !== 'string') {
    return fail('invalid_syntax');
  }
  const chars = Array.from(pattern);
  if (chars.length === 0) {
    return fail('empty_pattern');
  }
  if (chars.length > MAX_REGEX_LENGTH) {
    return fail('pattern_too_long');
  }

  const lang = normalizeLang(opts?.lang as unknown);
  const cacheKey = `${lang ?? ''}\0${pattern}`;
  const cached = lruCache.get(cacheKey);
  if (cached !== undefined) {
    lruCache.delete(cacheKey);
    lruCache.set(cacheKey, cached);
    return cached;
  }

  const result = analyzePattern(pattern, chars, lang);
  if (lruCache.size >= MAX_CACHE_ENTRIES) {
    const oldestKey = lruCache.keys().next().value;
    if (oldestKey !== undefined) {
      lruCache.delete(oldestKey);
    }
  }
  lruCache.set(cacheKey, result);
  return result;
}
