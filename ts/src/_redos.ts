/**
 * Synchronous static regex safety and portable-dialect guard.
 *
 * Enforces AC-6.4 portable dialect rules across JS `RegExp(..., 'u')` and
 * Python `re`, exact fixed-width lookbehind verification, static
 * exponential-backtracking rejection (`(a+)+`, `(a?a)+`, `(a?){24}a{24}`,
 * `(a|aa)+`, nullable-body repeats), static polynomial rejection (`a*a*b`, `.*.*=`), and bounded 1024-entry LRU memoization
 * with zero subprocess spawning.
 *
 * Delimiter-guarded repeats (rule C-2, AD-13): a quantified group whose body starts or ends with a
 * required, unquantified single-character atom `D` disjoint from every other body element passes
 * the nested-quantifier check (`(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`, `(a?b)+`),
 * provided one iteration has exactly one parse: the body's variable-length elements (at every
 * depth) have pairwise disjoint char sets, a fixed-length element between two of them overlaps none,
 * and no optional quantifier applies to a nullable atom (`(?:a?a?a?-)+`, `(?:a+[ab]b+-)+` and
 * `(?:(?:a?)?-)+` stay rejected).
 *
 * Neighbour rule (rule C-2, SEC-19, Task 002-40): a separator absorbed by an open repeat pins the
 * next repeat only when the crossed set is non-empty and disjoint from every char the next repeat
 * can match; a required fixed-width element of any width that overlaps the open repeat is absorbed
 * like single-char separators (`[a-z]*[a-z]{2}[a-z]*!`); a zero-width assertion after an overlapping
 * pair counts as a required element (`a+a+$`), except that a top-level `^` branch may hold one open
 * pair of degree 2 before only assertions (`^.*password.*$`);
 * a pair before an assertion counts unless the later repeat cannot match a class every iteration of the
 * earlier one must contain (`req`), and a lookahead body that overlaps the open run before it is
 * rejected (`.*(?=.*x)`, `.*(?=b.*x)`, `(?:a(?=.*x))*!`); a lookahead that holds wherever the
 * repeat before it must stop does not count (`.*secret.*(?=\s|$)`).
 *
 * Rules 1 to 10 of rule C-2 (Task 003-04, AD-14; every reject is `polynomial_backtracking`), the
 * same steps as `python/inguard/_redos.py`: 1 pin by an absorbed element that the later repeat
 * cannot cross (`blk`); 2 carry through required elements, also of variable width, with the
 * own-open limit (`oo`) and the group number (`grp`), so `[ab-]*[-b]{1,3}(?:a-b)+!` and
 * `.*(?:password|secret).*$` reject; 3 and 4 assertions after a pair and the `^` exception; 5
 * lookahead paths whose prefix crosses variable-width elements (`.*(?=c{1,3}.*x)`); 6 rotated copies
 * of group entries and option B (`(?:ab)+a(?:ba)+!` rejects, `(?:[ab]b)+a*!` passes); 7
 * `inlineGroups` rewrites unquantified single-branch groups before the second pass
 * (`.*(secret.*)$` equals `.*secret.*$`); 8 paths of alternation and optional groups
 * (`a*(?:a*b|c)`); 9 trailing repeats of optional groups (`(?:[ab]b+)?b+$`); 10 four caps and three
 * tables. A chain of more than 32 entries (`CHAIN_CAP`) and more than 64 paths after a non-empty
 * chain (`PATH_CAP`) reject. An entry stops absorbing after 32 distinct elements (`ABSORBED_CAP`)
 * and a path prefix walk stops after 16 elements (`WALK_CAP`, every group entry then becomes its
 * rotated copy); both only lose pins. The tables (`fits`, first set, structure id) are per check and
 * change no verdict. The nested-quantifier, overlapping-alternation and nullable-body checks and
 * condition 3 of AD-13 run in the first pass only.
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
// Caps of the chain analysis (rule C-2 rule 10). The chain and path caps reject with
// `polynomial_backtracking`; the absorbed and walk caps truncate (fewer pins, so only more rejects).
const CHAIN_CAP = 32;
const PATH_CAP = 64;
const ABSORBED_CAP = 32;
const WALK_CAP = 16;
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
  /** SEC-19 B1: every char the repeat can match (the whole atom for a group). */
  readonly all: readonly Interval[];
  /** SEC-19 F6: classes every iteration must contain; absent for a single-char repeat. */
  readonly req?: readonly (readonly Interval[])[] | null;
  /** Entries of one repeated group's tail share a nonzero id: they recur together. */
  readonly grp: number;
  /** The entry is open on its own, before any degree inherited from an earlier overlapping repeat. */
  readonly oo: boolean;
  /**
   * Distinct structures of the required elements absorbed since the entry joined the chain (at
   * most `ABSORBED_CAP`).
   */
  readonly blk: readonly Xs[];
  /** Structure ids of `blk`, for one lookup per absorbed element (rule 10 cost). */
  readonly bids: ReadonlySet<number>;
}

const NO_BLK: readonly Xs[] = [];
const NO_IDS: ReadonlySet<number> = new Set<number>();

/**
 * Part structure for the crossing test: a class (`c`), the first set of a nullable part (`n`), a
 * sequence (`seq`) or an alternation (`alt`).
 */
type Xs =
  | { readonly k: 'c'; readonly s: readonly Interval[] }
  | { readonly k: 'n'; readonly s: readonly Interval[] }
  | { readonly k: 'seq'; readonly x: readonly Xs[] }
  | { readonly k: 'alt'; readonly x: readonly Xs[] };

/** `(structure, variable-width flag)` of one required element of a path prefix. */
type PrefixItem = readonly [Xs, boolean];
type Prefix = readonly PrefixItem[];
/** Rule 8: `(prefix, entry, required-after)` of a repeat reachable from the start of an element. */
type ReachPath = readonly [Prefix, RepeatEntry, boolean];
/** Rule 5: `(prefix, entry)` of a repeat inside a lookaround. */
type LookPath = readonly [Prefix, RepeatEntry];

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
  /** True for a single-character atom (literal, escape, class, `.`, `\s`, `\S`), never a group. */
  readonly charAtom?: boolean;
  /** True when the atom is, or contains, a lookahead or lookbehind. */
  readonly hasLookaround?: boolean;
  /** SEC-19 B2: the atom is, or contains, `^ $ \b \B` or a lookaround. */
  readonly hasAssertion?: boolean;
  /** SEC-19 F6: classes every match of the atom must contain. */
  readonly reqSets?: readonly (readonly Interval[])[];
  /** Rule 8: paths of repeats reachable from the atom's start through required elements. */
  readonly reach?: readonly ReachPath[];
  /** Rule 5: paths of repeats inside the atom's lookarounds. */
  readonly lookPaths?: readonly LookPath[];
  /** Part structure for the crossing test. */
  readonly xs?: Xs;
  /** P3/N1: lookahead kind, its body's first chars and min width, simple-body classes and `$` flag. */
  readonly lookKind?: '=' | '!';
  readonly lookFirst?: readonly Interval[];
  readonly lookMin?: number;
  readonly lookClasses?: readonly Interval[] | null;
  readonly lookDollar?: boolean;
  readonly isDollar?: boolean;
  /** Delimiter `D` of a group body (rule C-2, AD-13); set only on a single-branch body that has one. */
  readonly guard?: DelimiterGuard;
  /** Variable-length elements of the atom's content (condition 3 of AD-13). */
  readonly vnodes?: readonly VarNode[];
  /** An optional quantifier over a nullable atom: two parses of the empty string in Python `re`. */
  readonly emptyAmbiguous?: boolean;
  /** Every pair of unrelated nodes in `vnodes` is disjoint (computed bottom-up). */
  readonly vnodesOk?: boolean;
}

/** A variable-length element of a group body (condition 3 of AD-13) and the ones nested inside it. */
interface VarNode {
  readonly set: readonly Interval[];
  readonly children: readonly VarNode[];
  /** A fixed-length element between two variable-length elements of its branch. */
  readonly fixed?: boolean;
}

/** Pairwise disjointness of sibling subtrees: a node's set covers its descendants' sets. */
function rootsDisjoint(roots: readonly VarNode[]): boolean {
  for (let i = 0; i < roots.length; i += 1) {
    for (let j = i + 1; j < roots.length; j += 1) {
      const a = roots[i]!;
      const b = roots[j]!;
      if (!(a.fixed === true && b.fixed === true) && intervalsIntersect(a.set, b.set)) return false;
    }
  }
  return true;
}

/**
 * Delimiter-guarded repeat (AD-13): the set of a required, unquantified single-character atom `D`
 * that starts (`lead`) or ends (`trail`) a group body and is disjoint from every other body element.
 */
interface DelimiterGuard {
  readonly lead: readonly Interval[] | null;
  readonly trail: readonly Interval[] | null;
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

function intervalsEqual(a: readonly Interval[], b: readonly Interval[]): boolean {
  if (a === b) return true;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (a[i]![0] !== b[i]![0] || a[i]![1] !== b[i]![1]) return false;
  }
  return true;
}

function xsEqual(a: Xs, b: Xs): boolean {
  if (a === b) return true;
  if (a.k !== b.k) return false;
  if (a.k === 'c' || a.k === 'n') return intervalsEqual(a.s, (b as typeof a).s);
  const bx = (b as typeof a).x;
  if (a.x.length !== bx.length) return false;
  for (let i = 0; i < a.x.length; i += 1) {
    if (!xsEqual(a.x[i]!, bx[i]!)) return false;
  }
  return true;
}

function reqEqual(
  a: readonly (readonly Interval[])[] | null | undefined,
  b: readonly (readonly Interval[])[] | null | undefined,
): boolean {
  if (a == null || b == null) return a == null && b == null;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (!intervalsEqual(a[i]!, b[i]!)) return false;
  }
  return true;
}

/** Field-by-field equality of two chain entries (the Python dataclass `==`). */
function entryEqual(a: RepeatEntry, b: RepeatEntry): boolean {
  if (a === b) return true;
  if (a.o !== b.o || a.p !== b.p || a.grp !== b.grp || a.oo !== b.oo) return false;
  if (a.blk.length !== b.blk.length || a.bids.size !== b.bids.size) return false;
  if (!intervalsEqual(a.set, b.set) || !intervalsEqual(a.all, b.all)) return false;
  if (!reqEqual(a.req, b.req)) return false;
  for (const id of a.bids) {
    if (!b.bids.has(id)) return false;
  }
  for (let i = 0; i < a.blk.length; i += 1) {
    if (!xsEqual(a.blk[i]!, b.blk[i]!)) return false;
  }
  return true;
}

/** Rotated copy (rule 6): a group entry entered in the middle of an iteration. */
function advance(r: RepeatEntry): RepeatEntry {
  if (r.req == null) return r;
  return {
    set: r.all,
    o: r.o,
    p: r.p,
    all: r.all,
    req: r.req,
    grp: r.grp,
    oo: r.oo,
    blk: r.blk,
    bids: r.bids,
  };
}

const ivKey = (s: readonly Interval[]): string => s.map(([lo, hi]) => `${lo}-${hi}`).join(',');

/**
 * Chain operations of one check (rules 1, 2, 5, 6, 8 and 10 of C-2).
 *
 * One instance belongs to one parser, so the three tables (`fits`, the first set of a structure,
 * the id of a structure) are filled once per check and never shared between checks. `on` is false in
 * the first pass, which keeps only the dialect and nested-quantifier checks: the chain then ends at
 * every required element.
 */
class Chain {
  private groupNo = 0;
  private readonly fitsTab = new Map<Xs, Map<string, boolean>>();
  private readonly firstTab = new Map<Xs, readonly Interval[]>();
  private readonly sidTab = new Map<Xs, number>();
  private readonly structTab = new Map<string, number>();
  private readonly keyTab = new Map<Xs, string>();
  private readonly setKeyTab = new Map<readonly Interval[], string>();
  private readonly identTab = new Map<object, number>();

  constructor(readonly on: boolean) {}

  /** A fresh nonzero group number (Terms: entries of one guarded group share it). */
  nextGroupNo(): number {
    this.groupNo += 1;
    return this.groupNo;
  }

  /**
   * A stable integer per object, like Python `id()`. `identTab` holds a strong reference to every
   * object it numbers for the whole check, so an identity is never reused (no aliasing).
   */
  identity(x: object): number {
    let id = this.identTab.get(x);
    if (id === undefined) {
      id = this.identTab.size;
      this.identTab.set(x, id);
    }
    return id;
  }

  private setKey(s: readonly Interval[]): string {
    let k = this.setKeyTab.get(s);
    if (k === undefined) {
      k = ivKey(s);
      this.setKeyTab.set(s, k);
    }
    return k;
  }

  /** `fits(element, set)`: some match of the element lies wholly inside `s`. */
  fits(xs: Xs, s: readonly Interval[]): boolean {
    const sk = this.setKey(s);
    let row = this.fitsTab.get(xs);
    const hit = row?.get(sk);
    if (hit !== undefined) return hit;
    let res: boolean;
    if (xs.k === 'n') res = true;
    else if (xs.k === 'c') res = intervalsIntersect(xs.s, s);
    else if (xs.k === 'seq') res = xs.x.every((x) => this.fits(x, s));
    else res = xs.x.some((x) => this.fits(x, s));
    if (row === undefined) {
      row = new Map();
      this.fitsTab.set(xs, row);
    }
    row.set(sk, res);
    return res;
  }

  /** First set of a structure. */
  first(xs: Xs): readonly Interval[] {
    if (xs.k === 'c' || xs.k === 'n') return xs.s;
    const hit = this.firstTab.get(xs);
    if (hit !== undefined) return hit;
    let res: Interval[];
    if (xs.k === 'seq') {
      const out: Interval[] = [];
      for (const x of xs.x) {
        out.push(...this.first(x));
        if (x.k !== 'n') break;
      }
      res = mergeIntervals(out);
    } else {
      res = mergeIntervals(xs.x.flatMap((x) => this.first(x)));
    }
    this.firstTab.set(xs, res);
    return res;
  }

  private key(xs: Xs): string {
    let k = this.keyTab.get(xs);
    if (k === undefined) {
      k =
        xs.k === 'c' || xs.k === 'n'
          ? `${xs.k}[${ivKey(xs.s)}]`
          : `${xs.k}(${xs.x.map((x) => this.key(x)).join(';')})`;
      this.keyTab.set(xs, k);
    }
    return k;
  }

  /** Id of a structure: equal structures get equal ids. */
  sid(xs: Xs): number {
    const hit = this.sidTab.get(xs);
    if (hit !== undefined) return hit;
    const key = this.key(xs);
    let k = this.structTab.get(key);
    if (k === undefined) {
      k = this.structTab.size;
      this.structTab.set(key, k);
    }
    this.sidTab.set(xs, k);
    return k;
  }

  /** `r` crosses the required element `xs`; a group entry must start it at an iteration start. */
  crosses(r: RepeatEntry, xs: Xs): boolean {
    if (r.req == null) return this.fits(xs, r.set);
    return intervalsIntersect(this.first(xs), r.set) && this.fits(xs, r.all);
  }

  /** Rule 1: an absorbed element that the later repeat cannot cross pins it. */
  pinned(absorbed: readonly Xs[], hAll: readonly Interval[]): boolean {
    return absorbed.some((x) => !this.fits(x, hAll));
  }

  /**
   * `xs` (structure id `k`) joins the absorbed list of `r`; at `ABSORBED_CAP` elements `r` stops
   * absorbing.
   */
  absorb(r: RepeatEntry, xs: Xs, k: number): RepeatEntry {
    if (r.blk.length >= ABSORBED_CAP) return r;
    if (r.bids.has(k)) return r;
    return {
      set: r.set,
      o: r.o,
      p: r.p,
      all: r.all,
      req: r.req,
      grp: r.grp,
      oo: r.oo,
      blk: [...r.blk, xs],
      bids: new Set([...r.bids, k]),
    };
  }

  /** Rule 2: the chain after the required element `xs` (`variable`: its width is variable). */
  crossStep(members: readonly RepeatEntry[], xs: Xs | null, variable: boolean): RepeatEntry[] {
    if (!this.on) return [];
    if (xs === null) return [...members];
    let crossing = members.map((r) => this.crosses(r, xs));
    const k = this.sid(xs);
    if (variable) crossing = crossing.map((c, i) => c && members[i]!.oo);
    const live = new Set<number>();
    crossing.forEach((c, i) => {
      const g = members[i]!.grp;
      if (c && g !== 0) live.add(g);
    });
    const out: RepeatEntry[] = [];
    members.forEach((r, i) => {
      const c = crossing[i]!;
      if (c || (r.grp !== 0 && live.has(r.grp))) out.push(this.absorb(c ? advance(r) : r, xs, k));
    });
    return out;
  }

  /**
   * The chain after the required elements of a path prefix, crossed like a flat sequence. The walk
   * stops after `WALK_CAP` elements; every entry then becomes its rotated copy.
   */
  walk(members: readonly RepeatEntry[], prefix: Prefix): readonly RepeatEntry[] {
    if (!this.on) return [];
    let n = 0;
    let cur = members;
    for (const [xs, variable] of prefix) {
      if (cur.length === 0) break;
      if (n >= WALK_CAP) {
        cur = cur.map(advance);
        break;
      }
      n += 1;
      cur = this.crossStep(cur, xs, variable);
    }
    return cur;
  }
}

class PortableRegexParser {
  private readonly chars: string[];
  private readonly lang: Lang | undefined;
  private readonly exact: boolean;
  private readonly chain: Chain;
  private pos = 0;

  constructor(chars: string[], lang: Lang | undefined, exact: boolean) {
    this.chars = chars;
    this.lang = lang;
    this.exact = exact;
    this.chain = new Chain(exact);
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
    let hasLookaround = false;
    let hasAssertion = false;
    const reachU: ReachPath[] = [];
    const lookU: LookPath[] = [];
    let emptyAmbiguous = false;
    const allFirst: Interval[] = [];
    const allHead: RepeatEntry[] = [];
    const allTail: RepeatEntry[] = [];
    const allAll: Interval[] = [];
    const allVnodes: VarNode[] = [];

    for (const b of branches) {
      allVnodes.push(...(b.vnodes ?? []));
      allHead.push(...(b.head ?? []));
      allTail.push(...(b.tail ?? []));
      allAll.push(...(b.allChars ?? b.firstChars));
      minWidth = Math.min(minWidth, b.minWidth);
      maxWidth = Math.max(maxWidth, b.maxWidth);
      if (b.hasVariableRepeat) hasVariableRepeat = true;
      if (b.hasOverlappingAlt) hasOverlappingAlt = true;
      if (b.hasLookaround) hasLookaround = true;
      if (b.hasAssertion) hasAssertion = true;
      reachU.push(...(b.reach ?? []));
      lookU.push(...(b.lookPaths ?? []));
      if (b.emptyAmbiguous) emptyAmbiguous = true;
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
      hasLookaround,
      emptyAmbiguous,
      vnodes: allVnodes,
      hasAssertion,
      reqSets: minWidth > 0 ? [mergeIntervals(allAll)] : [],
      reach: reachU,
      lookPaths: lookU,
      vnodesOk: branches.every((b) => b.vnodesOk !== false) && rootsDisjoint(allVnodes),
      xs: { k: 'alt', x: branches.map((b): Xs => b.xs ?? { k: 'seq', x: [] }) },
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
    let run: readonly RepeatEntry[] = [];
    let elemIdx = -1;
    let minViolationIdx = Number.POSITIVE_INFINITY;
    let lastRequiredIdx = -1;
    // SEC-19 rule 3: index of the last zero-width assertion, and the highest violation degree of the
    // branch (99 for a bounded product above the limit); a top-level branch that starts with `^` and
    // has degree 2 at most is bounded by its single start position.
    const anchoredStart = depth === 0 && this.peek() === '^';
    let maxDeg = 0;
    let lastAssertIdx = -1;
    let nViol = 0;
    let minStrictIdx = Number.POSITIVE_INFINITY;
    let branchAssertion = false;
    // Prefix of the paths of this branch: (structure, variable-width flag) of each required element
    // so far.
    const lpPrefix: PrefixItem[] = [];
    let prevOpenChar: readonly Interval[] | null = null;
    const reachAcc: Array<readonly [Prefix, RepeatEntry, boolean, number]> = [];
    const lookAcc: LookPath[] = [];
    const reqAcc: Array<readonly Interval[]> = [];
    let headOpen = true;
    const headAcc: RepeatEntry[] = [];
    const allAcc: Interval[] = [];
    // Per top-level element: whether it is an unquantified single-character atom, and its char set.
    const elemIsD: boolean[] = [];
    const elemSets: Array<readonly Interval[]> = [];
    let branchLookaround = false;
    let emptyAmbiguous = false;
    let innerOk = true;
    const bodyNodes: VarNode[] = [];
    const branchXs: Xs[] = [];
    const elemNodes: Array<{ variable: boolean; set: Interval[]; content: readonly VarNode[] }> = [];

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
        // The nested and overlap checks belong to the first pass: rule 7 flattens inner groups,
        // which can break condition 3 of AD-13 in the flat text.
        if (qMax > 1 && !this.exact) {
          if (atom.hasVariableRepeat && atom.guard === undefined) {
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
      const varWidth = elem.minWidth !== elem.maxWidth || elem.hasVariableRepeat;
      let exs: Xs | null = null;
      if (elem.minWidth > 0 && !atom.isAssertion) {
        exs =
          atom.charAtom === true
            ? { k: 'c', s: atom.firstChars }
            : (atom.xs ?? { k: 'seq', x: [] });
        branchXs.push(exs);
      } else if (!atom.isAssertion) {
        branchXs.push({ k: 'n', s: elem.firstChars });
      }
      if (elem.minWidth > 0) lastRequiredIdx = elemIdx;
      // N1: a lookahead right after an unbounded single-char repeat does not count for rule 3 when it
      // holds wherever that repeat must stop.
      let holds = false;
      if (atom.lookKind !== undefined && prevOpenChar !== null) {
        const stop = complementIntervals(prevOpenChar);
        if (atom.lookKind === '=') {
          holds =
            atom.lookClasses != null &&
            atom.lookDollar === true &&
            !intervalsIntersect(stop, complementIntervals(atom.lookClasses));
        } else {
          holds = (atom.lookMin ?? 0) > 0 && !intervalsIntersect(stop, atom.lookFirst ?? []);
        }
      }
      if (
        !holds &&
        (atom.isAssertion ||
          (atom.hasAssertion === true && elem.minWidth === 0 && (quant === null || quant[0] > 0)))
      ) {
        lastAssertIdx = elemIdx;
      }
      if (atom.hasAssertion === true) branchAssertion = true;
      let eHead: readonly RepeatEntry[] = atom.head ?? [];
      let eTail: readonly RepeatEntry[] = atom.tail ?? [];
      let eAll: readonly Interval[] = atom.allChars ?? atom.firstChars;
      // A quantified group with a nested variable repeat is only here because its body has a delimiter.
      const guardedGroup =
        quant !== null &&
        quant[1] > 1 &&
        atom.hasVariableRepeat &&
        atom.guard !== undefined &&
        !atom.isAssertion;
      let built = false;
      if (quant !== null && !atom.isAssertion) {
        const [qMin, qMax] = quant;
        if (qMax === 0) {
          eHead = [];
          eTail = [];
          eAll = [];
          built = true;
        } else if (qMin !== qMax && eHead.length === 0 && atom.firstChars.length > 0) {
          const open = qMax === Infinity || qMax > OPEN_REPEAT_BOUND;
          const entry: RepeatEntry = {
            set: atom.firstChars,
            o: open ? 1 : 0,
            p: open ? 1 : qMax - qMin + 1,
            all: mergeIntervals(eAll),
            req:
              atom.charAtom === true
                ? null
                : atom.reqSets?.length
                  ? atom.reqSets
                  : [mergeIntervals(eAll)],
            grp: 0,
            oo: false,
            blk: NO_BLK,
            bids: NO_IDS,
          };
          eHead = [entry];
          // An optional group keeps the trailing repeats of its body (`(?:[ab]b+)?b+$`).
          eTail = qMax === 1 ? [entry, ...(atom.tail ?? [])] : [entry];
          built = true;
        }
      }
      if (guardedGroup && quant !== null && atom.guard !== undefined) {
        // Neighbour rule on the group as a whole, with the group's own quantifier: the leading set
        // (`D` when `D` starts the body, else the body's first chars) both leads the group and can
        // follow its last iteration; the trailing set is `D` when `D` ends the body, else the body's
        // own trailing repeats, which recur in every iteration and so take the group's quantifier.
        const [qMin, qMax] = quant;
        const open = qMax === Infinity || qMax > OPEN_REPEAT_BOUND;
        const variable = qMin !== qMax;
        const allNow = mergeIntervals(eAll);
        const gid = this.chain.nextGroupNo();
        const at = (set: readonly Interval[]): RepeatEntry => ({
          set,
          o: variable && open ? 1 : 0,
          p: variable && !open ? qMax - qMin + 1 : 1,
          all: allNow,
          req: atom.reqSets?.length ? atom.reqSets : [allNow],
          grp: gid,
          oo: false,
          blk: NO_BLK,
          bids: NO_IDS,
        });
        built = true;
        const leadEntry = at(atom.guard.lead ?? atom.firstChars);
        eHead = atom.guard.lead !== null ? [leadEntry] : [leadEntry, ...(atom.head ?? [])];
        eTail =
          atom.guard.trail !== null
            ? [leadEntry, at(atom.guard.trail)]
            : [
                leadEntry,
                ...(atom.tail ?? []).map(
                  (t): RepeatEntry => ({
                    set: t.set,
                    o: Math.max(t.o, leadEntry.o),
                    p: t.p * leadEntry.p,
                    all: t.all,
                    req: t.req,
                    grp: gid,
                    oo: false,
                    blk: NO_BLK,
                    bids: NO_IDS,
                  }),
                ),
              ];
      }
      let inP = 1;
      let inO = 0;
      const advNew: RepeatEntry[] = [];
      let violated = false;
      let strict = false;
      let openPair = false;
      let elemReach: readonly ReachPath[] = built
        ? eHead.map((h): ReachPath => [[], h, false])
        : (atom.reach ?? []);
      if (built && quant !== null && quant[1] === 1 && (atom.reach?.length ?? 0) > 0) {
        // An optional group (`(?:x.*)?`) is transparent too: its paths are reachable.
        elemReach = [...elemReach, ...(atom.reach ?? []).filter((x) => x[0].length > 0)];
      }
      const elemLook: readonly LookPath[] =
        quant !== null && quant[1] === 0 ? [] : (atom.lookPaths ?? []);
      if (run.length > 0 && this.exact && elemReach.length + elemLook.length > PATH_CAP) {
        // Rule 10: more than 64 paths after a non-empty chain reject.
        throw new ParseRejectError('polynomial_backtracking');
      }
      // P2/R1: a lookaround inside a repeated group is tried in every iteration and can scan the
      // chars of the later ones.
      if (quant !== null && quant[1] > 1 && elemLook.length > 0 && this.exact) {
        const gAll = mergeIntervals(
          atom.allChars !== undefined && atom.allChars.length > 0 ? atom.allChars : atom.firstChars,
        );
        for (const [, h] of elemLook) {
          if (h.o >= 1 && intervalsIntersect(h.set, gAll)) {
            throw new ParseRejectError('polynomial_backtracking');
          }
        }
      }
      // `run` does not change until the end of this element, so the walk of a prefix is computed
      // once. `walk` reads the first `WALK_CAP` entries and whether a further one exists, so the key
      // holds the identities and flags of the first `WALK_CAP + 1` entries (rule 10: two prefixes
      // share a walk only when each has, or each lacks, a 17th entry). `Chain.identity` pins the
      // objects, so an identity cannot be reused.
      const runNow = run;
      const walked = new Map<string, readonly RepeatEntry[]>();
      const walkOnce = (pf: Prefix): readonly RepeatEntry[] => {
        const key = pf
          .slice(0, WALK_CAP + 1)
          .map(([x, v]) => `${this.chain.identity(x)}${v ? 'v' : 'f'}`).join(',');
        let hit = walked.get(key);
        if (hit === undefined) {
          hit = this.chain.walk(runNow, pf);
          walked.set(key, hit);
        }
        return hit;
      };
      // P2 rule 4: a lookaround body is a continuation of the open run: its reachable repeats
      // (through fixed-width elements the run can absorb) are tried at every split.
      if (elemLook.length > 0 && run.length > 0) {
        for (const [pf, h] of elemLook) {
          const wm = walkOnce(pf);
          for (const r of wm) {
            if (!intervalsIntersect(r.set, h.set)) continue;
            if (this.chain.pinned(r.blk, h.all)) continue;
            if ((h.o + r.o >= 2 || h.p * r.p > REPEAT_PRODUCT_LIMIT) && this.exact) {
              throw new ParseRejectError('polynomial_backtracking');
            }
          }
        }
      }
      const pre: readonly PrefixItem[] = [...lpPrefix];
      for (const [pf, h, ra0] of elemReach) reachAcc.push([[...pre, ...pf], h, ra0, elemIdx]);
      for (const [pf, h] of elemLook) lookAcc.push([[...pre, ...pf], h]);
      if (elem.minWidth > 0 && exs !== null) lpPrefix.push([exs, varWidth]);
      let violRa = false;
      for (const [pf, h, ra] of elemReach) {
        const effRun = pf.length > 0 ? walkOnce(pf) : run;
        for (const r of effRun) {
          if (!intervalsIntersect(r.set, h.set)) continue;
          if (r.req != null && pf.length === 0) {
            const adv = advance(r);
            if (
              !entryEqual(adv, r) &&
              !advNew.some((e) => entryEqual(e, adv)) &&
              !run.some((e) => entryEqual(e, adv))
            ) {
              advNew.push(adv);
            }
          }
          if (this.chain.pinned(r.blk, h.all)) continue;
          if (pf.length === 0) {
            inP = Math.max(inP, r.p);
            inO = Math.max(inO, r.o);
          }
          if (h.o + r.o >= 2 || h.p * r.p > REPEAT_PRODUCT_LIMIT) {
            if (
              r.req != null &&
              intervalsEqual(r.set, r.all) &&
              r.req.some((q) => !intervalsIntersect(q, h.all))
            ) {
              // Option B (rule 6): a rotated entry does not count when the later repeat cannot
              // match a class that every iteration must contain.
              continue;
            }
            violated = true;
            violRa = violRa || ra;
            if (h.o >= 1) openPair = true;
            // SEC-19 F6: the later repeat cannot cover one iteration of the earlier group.
            if (!(r.req != null && r.req.some((q) => !intervalsIntersect(q, h.all)))) strict = true;
            maxDeg = Math.max(maxDeg, h.p * r.p <= REPEAT_PRODUCT_LIMIT ? h.o + r.o : 99);
          }
        }
      }
      if (violated && this.exact) {
        // Top-level overlap followed only by nullable elements cannot backtrack (decided below).
        // A delimiter-guarded group is the exception: its overlap with the preceding repeat rejects.
        if (depth > 0 || guardedGroup) {
          throw new ParseRejectError('polynomial_backtracking');
        }
        minViolationIdx = Math.min(minViolationIdx, elemIdx - (violRa ? 0.5 : 0));
        if (openPair) nViol += 1;
        if (strict) minStrictIdx = Math.min(minStrictIdx, elemIdx);
      }
      const eTailP: RepeatEntry[] = eTail.map(
        (t): RepeatEntry => ({
          set: t.set,
          o: t.o + inO,
          p: t.p * inP,
          all: t.all,
          req: t.req,
          grp: t.grp,
          oo: t.o >= 1,
          blk: t.blk,
          bids: t.bids,
        }),
      );
      if (elem.minWidth > 0) {
        const runSet = mergeIntervals(run.flatMap((r) => r.set));
        const inter = intersectIntervals(eAll, runSet);
        // Rule 2: the chain after a required element; a variable-width one carries only own-open
        // entries, a group number keeps its whole group.
        const kept = inter.length > 0 ? this.chain.crossStep(run, exs, varWidth) : [];
        run = [...kept, ...eTailP];
      } else {
        run = [...run, ...eTailP, ...advNew];
      }
      if (this.exact && run.length > CHAIN_CAP) {
        throw new ParseRejectError('polynomial_backtracking');
      }
      if (headOpen) {
        headAcc.push(...eHead);
        if (elem.minWidth > 0) headOpen = false;
      }
      if (atom.isAssertion) {
        // an assertion leaves the preceding repeat in place
      } else if (quant !== null && atom.charAtom === true && quant[1] === Infinity) {
        prevOpenChar = mergeIntervals(eAll);
      } else {
        prevOpenChar = null;
      }
      allAcc.push(...eAll);
      if (elem.minWidth > 0) {
        if (atom.charAtom === true) reqAcc.push(mergeIntervals(eAll));
        else if (quant === null || quant[0] >= 1) {
          if (atom.reqSets?.length) reqAcc.push(...atom.reqSets);
          else reqAcc.push(mergeIntervals(eAll));
        }
      }
      elemIsD.push(quant === null && atom.charAtom === true);
      elemSets.push(eAll);
      if (atom.hasLookaround) branchLookaround = true;
      if (atom.emptyAmbiguous === true || (quant !== null && quant[0] === 0 && quant[1] > 0 && atom.minWidth === 0)) {
        emptyAmbiguous = true;
      }
      if (!(quant !== null && quant[1] === 0)) {
        if (atom.vnodesOk === false) innerOk = false;
        elemNodes.push({
          variable: elem.minWidth !== elem.maxWidth,
          set: mergeIntervals(eAll),
          content: atom.vnodes ?? [],
        });
      }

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

    // SEC-19 rule 3: an assertion after the overlap can fail and force backtracking.
    const exempt = anchoredStart && maxDeg <= 2 && nViol <= 1;
    if (minViolationIdx < lastRequiredIdx || (!exempt && minStrictIdx < lastAssertIdx)) {
      throw new ParseRejectError('polynomial_backtracking');
    }

    // Rule C-2 (AD-13): `D` starts or ends the body, is an unquantified single-character atom (so it
    // sits outside every optional quantifier and alternation branch), and its set is disjoint from
    // the union of every other element's set. A body with a lookaround gets no `D`.
    const delimiterAt = (idx: number): readonly Interval[] | null => {
      if (branchLookaround || elemIsD[idx] !== true) return null;
      const others: Interval[] = [];
      for (let i = 0; i < elemSets.length; i += 1) {
        if (i !== idx) others.push(...(elemSets[i] ?? []));
      }
      const d = elemSets[idx] ?? [];
      return intervalsIntersect(d, mergeIntervals(others)) ? null : d;
    };
    // Condition 3 (unambiguous iteration). `D` is disjoint from every other element, so it fixes each
    // iteration's boundaries; one iteration string must also have exactly one parse:
    // - variable-length elements (at every depth; never an element against its own ancestors or
    //   descendants) have pairwise disjoint char sets;
    // - a fixed-length element between two variable-length elements of its branch overlaps no
    //   variable-length element (`a+[ab]b+` parses `aabb` twice); one before the first or after the
    //   last variable-length element is anchored by `D` and may overlap anything;
    // - no optional quantifier applies to a nullable atom (`(?:a?)?` matches the empty string twice
    //   in Python `re`).
    // A node's set covers its descendants' sets, so comparing the roots of each level and taking
    // each child's flag checks every unrelated pair. When it fails the group gets no guard and keeps
    // the nested-quantifier verdict.
    let firstVar = -1;
    let lastVar = -1;
    elemNodes.forEach((e, i) => {
      if (e.variable) {
        if (firstVar < 0) firstVar = i;
        lastVar = i;
      }
    });
    elemNodes.forEach((e, i) => {
      if (e.variable) {
        bodyNodes.push({ set: e.set, children: e.content });
      } else if (i > firstVar && i < lastVar && e.set.length > 0) {
        bodyNodes.push({ set: e.set, children: e.content, fixed: true });
      } else {
        bodyNodes.push(...e.content);
      }
    });
    const vnodesOk = innerOk && rootsDisjoint(bodyNodes);
    // The second pass keeps the delimiter guard; the first pass already decided condition 3.
    const unambiguous = this.exact || (!emptyAmbiguous && vnodesOk);
    const lead = unambiguous && elemSets.length >= 2 ? delimiterAt(0) : null;
    const trail = unambiguous && elemSets.length >= 2 ? delimiterAt(elemSets.length - 1) : null;
    const guard: DelimiterGuard | undefined =
      lead !== null || trail !== null ? { lead, trail } : undefined;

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
      hasLookaround: branchLookaround,
      emptyAmbiguous,
      hasAssertion: branchAssertion,
      reach: reachAcc.map(([pf, h, ra0, oidx]): ReachPath => [pf, h, ra0 || lastRequiredIdx > oidx]),
      lookPaths: lookAcc,
      reqSets: reqAcc,
      vnodesOk,
      vnodes: bodyNodes,
      xs: { k: 'seq', x: branchXs },
      ...(guard !== undefined ? { guard } : {}),
    };
  }

  /**
   * Union of classes when every top-level branch of `chars[start..end)` is one char atom or `$`
   * (each parsed again with a scratch parser), else `[null, false]`.
   */
  private simpleLookBody(start: number, end: number): [readonly Interval[] | null, boolean] {
    const text = this.chars.slice(start, end);
    const classes: Interval[] = [];
    let dollar = false;
    let depth = 0;
    const parts: string[][] = [];
    let cur: string[] = [];
    let i = 0;
    let inCls = false;
    while (i < text.length) {
      const c = text[i] as string;
      if (c === '\\') {
        cur.push(...text.slice(i, i + 2));
        i += 2;
        continue;
      }
      if (inCls) {
        inCls = c !== ']';
        cur.push(c);
        i += 1;
        continue;
      }
      if (c === '[') inCls = true;
      else if (c === '(') depth += 1;
      else if (c === ')') depth -= 1;
      else if (c === '|' && depth === 0) {
        parts.push(cur);
        cur = [];
        i += 1;
        continue;
      }
      cur.push(c);
      i += 1;
    }
    parts.push(cur);
    for (const part of parts) {
      if (part.length === 1 && part[0] === '$') {
        dollar = true;
        continue;
      }
      const sub = new PortableRegexParser(part, this.lang, false);
      let info: AtomInfo;
      try {
        info = sub.parseAtom(0);
      } catch (e) {
        if (e instanceof ParseRejectError) return [null, false];
        throw e;
      }
      if (sub.pos !== part.length || info.charAtom !== true) return [null, false];
      classes.push(...info.firstChars);
    }
    return [mergeIntervals(classes), dollar];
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
        hasAssertion: true,
        isDollar: ch === '$',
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
        charAtom: true,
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
        charAtom: true,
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
      charAtom: true,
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
      const start = this.pos;
      const body = this.parseAlternation(depth + 1, true);
      const [classes, dollar] = this.simpleLookBody(start, this.pos - 1);
      return {
        minWidth: 0,
        maxWidth: 0,
        hasVariableRepeat: false,
        hasOverlappingAlt: false,
        firstChars: [],
        pureLiteral: null,
        isAssertion: true,
        hasLookaround: true,
        hasAssertion: true,
        lookPaths: [...(body.reach ?? []).map(([pf, h]): LookPath => [pf, h]), ...(body.lookPaths ?? [])],
        lookKind: next,
        lookFirst: body.firstChars,
        lookMin: body.minWidth,
        lookClasses: classes,
        lookDollar: dollar,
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
          hasLookaround: true,
          hasAssertion: true,
          lookPaths: [...(body.reach ?? []).map(([pf, h]): LookPath => [pf, h]), ...(body.lookPaths ?? [])],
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
        hasAssertion: true,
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
        charAtom: true,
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
        charAtom: true,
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
      charAtom: true,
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

const isQuantStart = (chars: readonly string[], i: number): boolean => {
  const c = chars[i];
  if (c === '*' || c === '+' || c === '?') return true;
  const d = chars[i + 1];
  return c === '{' && d !== undefined && d >= '0' && d <= '9';
};

/**
 * Rule C-2 (SEC-19): replace every unquantified, single-branch, non-lookaround group by its body,
 * so `X(Y)`, `(X)Y` and `XY` get one polynomial verdict. The input passed pass 1 (it is valid).
 */
function inlineGroups(chars: readonly string[]): string[] {
  const n = chars.length;

  /** Return `[text, index after the closing paren or end, saw top-level '|']`. */
  const scan = (start: number, inGroup: boolean): [string, number, boolean] => {
    let i = start;
    const out: string[] = [];
    let bar = false;
    while (i < n) {
      const c = chars[i]!;
      if (c === '\\') {
        out.push(chars.slice(i, i + 2).join(''));
        i += 2;
      } else if (c === '[') {
        let j = i + 1;
        if (j < n && chars[j] === '^') j += 1;
        if (j < n && chars[j] === ']') j += 1;
        while (j < n && chars[j] !== ']') j += chars[j] === '\\' ? 2 : 1;
        out.push(chars.slice(i, j + 1).join(''));
        i = j + 1;
      } else if (c === '(') {
        let headEnd = i + 1;
        if (chars[i + 1] === '?') {
          const k = chars[i + 2];
          headEnd = k === ':' || k === '=' || k === '!' ? i + 3 : i + 4;
        }
        const head = chars.slice(i, headEnd).join('');
        const [body, next, innerBar] = scan(headEnd, true);
        i = next;
        const plain = head === '(' || head === '(?:';
        const quantified = i < n && isQuantStart(chars, i);
        if (plain && !innerBar && !quantified) out.push(body);
        else out.push(`${head}${body})`);
      } else if (c === ')' && inGroup) {
        return [out.join(''), i + 1, bar];
      } else {
        if (c === '|') bar = true;
        out.push(c);
        i += 1;
      }
    }
    return [out.join(''), i, bar];
  };

  return Array.from(scan(0, false)[0]);
}

function analyzePattern(
  pattern: string,
  chars: string[],
  lang: Lang | undefined,
): RegexSafetyResult {
  try {
    new PortableRegexParser(chars, lang, false).parseFull();
    new PortableRegexParser(inlineGroups(chars), lang, true).parseFull();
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
