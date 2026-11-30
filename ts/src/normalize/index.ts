/**
 * Unicode code-point normalization, exact `toSrc` span mapping, and 1:1 `matchView`.
 *
 * Ported from `whip-insight/skills/default/call-analysis/lib/normalize.js` and
 * `agentic-development/.agent/skills/security-audit/scripts/audit/helpers.py`:
 * - Replaces lone UTF-16 surrogates (`U+D800..U+DFFF`) with `U+FFFD` so
 *   stripping invisible characters between lone surrogates can never synthesize
 *   post-filter surrogate pairs (`U+E0041`, `U+E0100`, etc.).
 * - Normalizes `\r\n` and `\r` to `\n` (mapped to `\r`'s raw code-point index)
 *   and maps `Zl` (`U+2028`) and `Zp` (`U+2029`) to `\n`.
 * - Preserves `\n` and `\t` while stripping remaining `Cc`, all `Cf`, and every
 *   `Default_Ignorable_Code_Point` (static range table shared with Python) when
 *   `formatChars !== false`.
 * - Keeps at most `MAX_MARKS_PER_CLUSTER` (30) combining marks per cluster (excess counted in
 *   `removed`), keeping per-cluster NFKC linear.
 * - Applies per-cluster NFKC when `nfkc !== false`, then (when `formatChars !== false`) strips `Mn` marks
 *   left on a Latin or Cyrillic base letter, emitting Unicode code-point
 *   `toSrc` (`length === codePointLen(text) + 1`, end sentinel `codePointLen(raw)`).
 * - Code points listed in `assets/unicode/divergent-codepoints.json` (Unicode-version
 *   divergence between runtimes) pass through `normalize` and `matchView` unchanged. Divergent
 *   marks are therefore NOT stripped (trade-off of the parity rule).
 * - Provides 1:1 per-code-point `matchView` (never sent to LLMs) with explicit
 *   `U+0130 -> 'i'`, `ё -> е`, and guarded Latin-to-Cyrillic folding on mixed tokens.
 */

import fs from 'node:fs';

import { resolvePackagePath } from '../_pkgRoot.js';

export interface NormalizeOptions {
  readonly formatChars?: boolean;
  readonly nfkc?: boolean;
}

export interface NormalizedText {
  readonly text: string;
  readonly toSrc: readonly number[];
  readonly removed: number;
}

const RE_CF = /^\p{Cf}$/u;
const RE_COMBINING = /^\p{M}$/u;
const RE_MN = /^\p{Mn}$/u;

/** Maximum combining marks kept per cluster; the excess is removed and counted. */
export const MAX_MARKS_PER_CLUSTER = 30;

type Range = readonly [number, number];

// Default_Ignorable_Code_Point (Unicode 15-17 identical); shared verbatim with Python.
const DEFAULT_IGNORABLE: readonly Range[] = [
  [0x00ad, 0x00ad],
  [0x034f, 0x034f],
  [0x061c, 0x061c],
  [0x115f, 0x1160],
  [0x17b4, 0x17b5],
  [0x180b, 0x180f],
  [0x200b, 0x200f],
  [0x202a, 0x202e],
  [0x2060, 0x206f],
  [0x3164, 0x3164],
  [0xfe00, 0xfe0f],
  [0xfeff, 0xfeff],
  [0xffa0, 0xffa0],
  [0xfff0, 0xfff8],
  [0x1bca0, 0x1bca3],
  [0x1d173, 0x1d17a],
  [0xe0000, 0xe0fff],
];

// Static Latin / Cyrillic base-letter ranges (no runtime Unicode tables).
const LATIN_BASE: readonly Range[] = [
  [0x41, 0x5a],
  [0x61, 0x7a],
  [0xaa, 0xaa],
  [0xba, 0xba],
  [0xc0, 0xd6],
  [0xd8, 0xf6],
  [0xf8, 0x2af],
  [0x1d00, 0x1dbf],
  [0x1e00, 0x1eff],
  [0x2c60, 0x2c7f],
  [0xa720, 0xa7ff],
  [0xab30, 0xab6f],
  [0xff21, 0xff3a],
  [0xff41, 0xff5a],
];
const CYRILLIC_BASE: readonly Range[] = [
  [0x0400, 0x0481],
  [0x048a, 0x052f],
  [0x1c80, 0x1c8f],
  [0x1d2b, 0x1d2b],
  [0x1d78, 0x1d78],
  [0xa640, 0xa66e],
  [0xa680, 0xa69b],
];

function inRanges(cp: number, table: readonly Range[]): boolean {
  for (const [lo, hi] of table) {
    if (cp < lo) return false;
    if (cp <= hi) return true;
  }
  return false;
}

let divergent: ReadonlySet<number> | null = null;
let divergentMin = Number.POSITIVE_INFINITY;

function divergentSet(): ReadonlySet<number> {
  if (divergent === null) {
    const file = resolvePackagePath('assets', 'unicode', 'divergent-codepoints.json');
    const doc = JSON.parse(fs.readFileSync(file, 'utf8')) as { ranges: [string, string][] };
    const set = new Set<number>();
    for (const [lo, hi] of doc.ranges) {
      for (let cp = Number.parseInt(lo, 16); cp <= Number.parseInt(hi, 16); cp += 1) {
        set.add(cp);
      }
    }
    divergentMin = set.size === 0 ? Number.POSITIVE_INFINITY : Math.min(...set);
    divergent = set;
  }
  return divergent;
}

function isDivergent(cp: number): boolean {
  const set = divergentSet();
  return cp >= divergentMin && set.has(cp);
}

const CONFUSABLE: ReadonlyMap<string, string> = new Map([
  ['a', 'а'],
  ['b', 'в'],
  ['c', 'с'],
  ['e', 'е'],
  ['h', 'н'],
  ['k', 'к'],
  ['m', 'м'],
  ['o', 'о'],
  ['p', 'р'],
  ['t', 'т'],
  ['x', 'х'],
  ['y', 'у'],
]);

function isLoneSurrogate(cp: number): boolean {
  return cp >= 0xd800 && cp <= 0xdfff;
}

function isVariationSelector(cp: number): boolean {
  return (cp >= 0xfe00 && cp <= 0xfe0f) || (cp >= 0xe0100 && cp <= 0xe01ef);
}

function isControlCc(cp: number): boolean {
  return (cp >= 0x00 && cp <= 0x1f) || (cp >= 0x7f && cp <= 0x9f);
}

function isStrippedFormatOrControl(ch: string, cp: number): boolean {
  return (
    isControlCc(cp) ||
    isVariationSelector(cp) ||
    inRanges(cp, DEFAULT_IGNORABLE) ||
    (cp >= 0xad && RE_CF.test(ch))
  );
}

function isLatinOrCyrillicBase(cp: number): boolean {
  return inRanges(cp, LATIN_BASE) || inRanges(cp, CYRILLIC_BASE);
}

function readBooleanOption(value: unknown, name: string): boolean {
  if (value === undefined) {
    return true;
  }
  if (typeof value !== 'boolean') {
    throw new TypeError(`normalize option ${name} must be a boolean, got ${typeof value}`);
  }
  return value;
}

function isAsciiLowerLatin(cp: number): boolean {
  return cp >= 0x61 && cp <= 0x7a;
}

function isCyrillicLetter(cp: number): boolean {
  // Exclude U+0482 (So thousands sign) and U+0483..U+0489 (Mn/Me combining marks)
  return (cp >= 0x0400 && cp <= 0x0481) || (cp >= 0x048a && cp <= 0x04ff);
}

/**
 * Strips invisible/control characters and applies per-cluster NFKC with a
 * Unicode code-point `toSrc` offset map.
 *
 * @param text - Raw input string.
 * @param opts - Optional normalization toggles (both default `true`).
 * @returns Normalized string, code-point `toSrc` array (with end sentinel), and stripped count.
 */
export function normalize(text: string, opts?: NormalizeOptions): NormalizedText {
  if (typeof text !== 'string') {
    throw new TypeError(`Expected string for normalize, got ${typeof text}`);
  }
  if (opts !== undefined && opts !== null && typeof opts !== 'object') {
    throw new TypeError(`Expected options object for normalize, got ${typeof opts}`);
  }
  const stripFormat = readBooleanOption(opts?.formatChars, 'formatChars');
  const applyNfkc = readBooleanOption(opts?.nfkc, 'nfkc');

  const rawCps = Array.from(text);
  const rawLen = rawCps.length;

  // Stage 1: Lone-surrogate replacement, line-ending normalization & Cc/Cf/VS stripping
  const filteredChars: string[] = [];
  const filteredIdx: number[] = [];
  let removed = 0;

  let i = 0;
  while (i < rawLen) {
    const ch = rawCps[i]!;
    const cp = ch.codePointAt(0)!;

    if (isLoneSurrogate(cp)) {
      filteredChars.push('\ufffd');
      filteredIdx.push(i);
      i += 1;
      continue;
    }

    if (isDivergent(cp)) {
      filteredChars.push(ch);
      filteredIdx.push(i);
      i += 1;
      continue;
    }

    if (ch === '\r') {
      filteredChars.push('\n');
      filteredIdx.push(i);
      if (i + 1 < rawLen && rawCps[i + 1] === '\n') {
        i += 2;
      } else {
        i += 1;
      }
      continue;
    }

    if (ch === '\n' || ch === '\t') {
      filteredChars.push(ch);
      filteredIdx.push(i);
      i += 1;
      continue;
    }

    if (cp === 0x2028 || cp === 0x2029) {
      filteredChars.push('\n');
      filteredIdx.push(i);
      i += 1;
      continue;
    }

    if (stripFormat && isStrippedFormatOrControl(ch, cp)) {
      removed += 1;
      i += 1;
      continue;
    }

    filteredChars.push(ch);
    filteredIdx.push(i);
    i += 1;
  }

  // Stage 2: Cluster formation (base + <= 30 marks), optional per-cluster NFKC, Mn strip
  const outParts: string[] = [];
  const toSrc: number[] = [];

  let j = 0;
  while (j < filteredChars.length) {
    const baseCh = filteredChars[j]!;
    const baseCp = baseCh.codePointAt(0)!;
    const baseIdx = filteredIdx[j]!;
    let end = j + 1;
    let keepEnd = end; // exclusive end of the base + first 30 marks

    // Group trailing combining marks with any non-Cc, non-divergent base (or orphaned mark run)
    if (!isControlCc(baseCp) && !isDivergent(baseCp)) {
      while (end < filteredChars.length) {
        const markCh = filteredChars[end]!;
        if (!RE_COMBINING.test(markCh) || isDivergent(markCh.codePointAt(0)!)) break;
        end += 1;
        if (end - j - 1 <= MAX_MARKS_PER_CLUSTER) {
          keepEnd = end;
        }
      }
    }
    removed += end - keepEnd;

    if (!applyNfkc) {
      for (let k = j; k < keepEnd; k += 1) {
        outParts.push(filteredChars[k]!);
        toSrc.push(filteredIdx[k]!);
      }
      j = end;
      continue;
    }

    if (keepEnd === j + 1 && (baseCp < 0x80 || isDivergent(baseCp))) {
      outParts.push(baseCh);
      toSrc.push(baseIdx);
      j = end;
      continue;
    }

    const cluster = keepEnd === j + 1 ? baseCh : filteredChars.slice(j, keepEnd).join('');
    const normalizedCluster = cluster.normalize('NFKC');
    const unchanged = normalizedCluster === cluster;

    // Strip Mn marks left on a Latin/Cyrillic base letter (after NFKC)
    let baseLetter = false;
    let outPos = 0;
    for (const outCh of normalizedCluster) {
      const outCp = outCh.codePointAt(0)!;
      if (stripFormat && baseLetter && RE_MN.test(outCh) && !isDivergent(outCp)) {
        removed += 1;
        outPos += 1;
        continue;
      }
      if (!RE_MN.test(outCh) || isDivergent(outCp)) {
        baseLetter = isLatinOrCyrillicBase(outCp);
      }
      outParts.push(outCh);
      toSrc.push(unchanged ? filteredIdx[j + outPos]! : baseIdx);
      outPos += 1;
    }

    j = end;
  }

  toSrc.push(rawLen);
  return Object.freeze({
    text: outParts.join(''),
    toSrc: Object.freeze(toSrc),
    removed,
  });
}

/**
 * Maps a half-open normalized code-point slice `[a, b)` back to raw code-point offsets.
 *
 * Advances `end` to the next distinct raw boundary whenever `a < b && toSrc[b] === toSrc[b - 1]`
 * so spans starting or ending inside NFKC-expanded/reordered clusters (`'ﬁ' -> 'fi'`,
 * `'система\u0340'`) never drop the contributing raw character.
 *
 * @param toSrc - Code-point offset map emitted by `normalize`.
 * @param a - Inclusive normalized start code-point index.
 * @param b - Exclusive normalized end code-point index.
 * @returns Frozen raw half-open code-point span `[charFrom, charTo]`.
 */
export function mapNormSpanToRaw(
  toSrc: readonly number[],
  a: number,
  b: number,
): readonly [number, number] {
  if (!Array.isArray(toSrc)) {
    throw new TypeError(`Expected toSrc array for mapNormSpanToRaw, got ${typeof toSrc}`);
  }
  if (
    toSrc.length === 0 ||
    !Number.isInteger(a) ||
    !Number.isInteger(b) ||
    a < 0 ||
    b < a ||
    b >= toSrc.length
  ) {
    throw new RangeError(
      `Invalid normalized span [${String(a)}, ${String(b)}) for toSrc of length ${toSrc.length}`,
    );
  }

  const start = toSrc[a]!;
  let end = toSrc[b]!;
  if (a < b) {
    const lastSrc = toSrc[b - 1]!;
    if (end === lastSrc) {
      let k = b + 1;
      while (k < toSrc.length && toSrc[k] === lastSrc) {
        k += 1;
      }
      if (k < toSrc.length) {
        end = toSrc[k]!;
      }
    }
  }

  return Object.freeze([start, end] as const);
}

/**
 * Builds a deterministic 1:1 per-code-point matching view (never sent to LLMs).
 *
 * Applies simple per-code-point lowercase (`U+0130 -> 'i'`, preserving `'ß'` as
 * 1 code point), folds `'ё' -> 'е'`, and folds confusable Latin letters to
 * Cyrillic ONLY within contiguous letter runs containing at least one Cyrillic
 * letter and zero non-confusable Latin letters.
 *
 * @param normalized - Normalized string from `normalize().text`.
 * @returns Matching view string with identical Unicode code-point length.
 */
export function matchView(normalized: string): string {
  if (typeof normalized !== 'string') {
    throw new TypeError(`Expected string for matchView, got ${typeof normalized}`);
  }
  const cps = Array.from(normalized);
  const lowered: string[] = new Array(cps.length);

  for (let i = 0; i < cps.length; i += 1) {
    const ch = cps[i]!;
    if (isDivergent(ch.codePointAt(0)!)) {
      lowered[i] = ch;
      continue;
    }
    if (ch === '\u0130') {
      lowered[i] = 'i';
      continue;
    }
    const lo = ch.toLowerCase();
    if (lo === 'ё') {
      lowered[i] = 'е';
    } else if (lo.length === 1 || (lo.length === 2 && (lo.codePointAt(0) ?? 0) > 0xffff)) {
      lowered[i] = lo;
    } else {
      // Defensive 1:1 code-point invariant guard for any future multi-cp lowercase
      lowered[i] = String.fromCodePoint(lo.codePointAt(0)!);
    }
  }

  let i = 0;
  while (i < lowered.length) {
    const cp = lowered[i]!.codePointAt(0)!;
    if (!isAsciiLowerLatin(cp) && !isCyrillicLetter(cp)) {
      i += 1;
      continue;
    }

    const runStart = i;
    let hasCyrillic = false;
    let hasLatin = false;
    let allLatinConfusable = true;

    while (i < lowered.length) {
      const ch = lowered[i]!;
      const c = ch.codePointAt(0)!;
      if (isCyrillicLetter(c)) {
        hasCyrillic = true;
        i += 1;
      } else if (isAsciiLowerLatin(c)) {
        hasLatin = true;
        if (!CONFUSABLE.has(ch)) {
          allLatinConfusable = false;
        }
        i += 1;
      } else {
        break;
      }
    }

    if (hasCyrillic && hasLatin && allLatinConfusable) {
      for (let k = runStart; k < i; k += 1) {
        const mapped = CONFUSABLE.get(lowered[k]!);
        if (mapped !== undefined) {
          lowered[k] = mapped;
        }
      }
    }
  }

  return lowered.join('');
}
