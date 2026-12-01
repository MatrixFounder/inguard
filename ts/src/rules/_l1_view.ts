/**
 * Internal L1 view builder for `scanRules` (rule C-15, AD-7). Internal leaf module: not in the
 * package `exports` map and not re-exported by `rules/index.ts`; tests import the built file
 * (`dist/{esm,cjs}/rules/_l1_view.js`). Task 002-06 extracted it from `scanRules` without a
 * behaviour change; Tasks 002-16 and 002-17 change `buildL1Targets`.
 */

import { isDivergentCodePoint } from '../normalize/_divergent.js';
import { matchView, normalize } from '../normalize/index.js';
import type { NormalizedText } from '../normalize/index.js';

/** Rule C-15 step 1: raw pre-pass (`normalize` strips these as Cc and would glue the words). */
export const L1_RAW_PREPASS: ReadonlySet<string> = new Set(['\u000b', '\u000c', '\u0085']);

/** Rule C-15 step 3: gap fold on the view. U+2028/U+2029 are not here: `normalize` maps them. */
export const L1_GAP_FOLD: ReadonlySet<string> = new Set([
  '\u00a0', '\u1680', '\u2000', '\u2001', '\u2002', '\u2003', '\u2004', '\u2005',
  '\u2006', '\u2007', '\u2008', '\u2009', '\u200a', '\u202f', '\u205f', '\u3000',
  '\u2800',
]);

const L1_SEPARATORS: ReadonlySet<string> = new Set([' ', '\t', '\n']);
const RE_MARK = /^\p{M}$/u;

const RE_PREPASS = /[\u000b\u000c\u0085]/u;
const RE_GAP_OR_MARK = /[\p{M}\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000\u2800]/u;

function rawPrepass(text: string): string {
  if (!RE_PREPASS.test(text)) return text;
  let out = '';
  for (const ch of text) out += L1_RAW_PREPASS.has(ch) ? ' ' : ch;
  return out;
}

/** Rule C-15 step 3: gap characters and marks after a separator become U+0020 (1:1 per code point). */
function gapFoldView(view: string): string {
  if (!RE_GAP_OR_MARK.test(view)) return view;
  let out = '';
  let prevSep = false;
  for (const ch of view) {
    if (L1_GAP_FOLD.has(ch)) {
      out += ' ';
      prevSep = true;
    } else if (L1_SEPARATORS.has(ch)) {
      out += ch;
      prevSep = true;
    } else if (prevSep && RE_MARK.test(ch) && !isDivergentCodePoint(ch.codePointAt(0)!)) {
      out += ' ';
    } else {
      out += ch;
      prevSep = false;
    }
  }
  return out;
}

const EN_FOLD: ReadonlyMap<string, string> = new Map([
  ['а', 'a'], ['в', 'b'], ['е', 'e'], ['к', 'k'], ['м', 'm'],
  ['н', 'h'], ['о', 'o'], ['р', 'p'], ['с', 'c'], ['т', 't'],
  ['у', 'y'], ['х', 'x'], ['і', 'i'], ['ј', 'j'], ['ѕ', 's'],
  ['һ', 'h'], ['ԁ', 'd'], ['ԛ', 'q'], ['ԝ', 'w'], ['ӏ', 'l'],
]);

function isFoldTokenChar(ch: string): boolean {
  const cp = ch.codePointAt(0)!;
  return (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || (cp >= 0x0400 && cp <= 0x052f);
}

const EN_DIGIT_FOLD: ReadonlyMap<string, string> = new Map([
  ['0', 'o'], ['1', 'i'], ['3', 'e'], ['4', 'a'], ['5', 's'], ['7', 't'],
]);
const EN_DIGIT_MIN_TOKEN = 4;

/**
 * EN folded view (1:1 per code point) of the lowercased text. Cyrillic look-alikes fold to Latin
 * in tokens that contain a Latin letter or consist only of confusables (`chаtbot`, `thе`);
 * digits fold to letters only in mixed tokens of >= 4 code points (`ign0re`, not `a1`).
 */
function foldEnView(view: string): string {
  const cps = Array.from(view);
  const out = cps.slice();
  let i = 0;
  while (i < cps.length) {
    if (!isFoldTokenChar(cps[i]!)) {
      i += 1;
      continue;
    }
    let j = i;
    let hasLatin = false;
    let hasDigit = false;
    let hasCyr = false;
    let allConfusable = true;
    while (j < cps.length && isFoldTokenChar(cps[j]!)) {
      const ch = cps[j]!;
      if (ch >= 'a' && ch <= 'z') {
        hasLatin = true;
        allConfusable = false;
      } else if (ch >= '0' && ch <= '9') {
        hasDigit = true;
        allConfusable = false;
      } else {
        hasCyr = true;
        if (!EN_FOLD.has(ch)) allConfusable = false;
      }
      j += 1;
    }
    const length = j - i;
    if (hasCyr && (hasLatin || (allConfusable && length >= 2))) {
      for (let k = i; k < j; k += 1) {
        const mapped = EN_FOLD.get(cps[k]!);
        if (mapped !== undefined) out[k] = mapped;
      }
    }
    if (hasDigit && (hasLatin || hasCyr) && length >= EN_DIGIT_MIN_TOKEN) {
      for (let k = i; k < j; k += 1) {
        const mapped = EN_DIGIT_FOLD.get(cps[k]!);
        if (mapped !== undefined) out[k] = mapped;
      }
    }
    i = j;
  }
  return out.join('');
}

function buildUtf16ToCp(text: string): Int32Array {
  const map = new Int32Array(text.length + 1);
  let cpIdx = 0;
  let u = 0;
  while (u < text.length) {
    map[u] = cpIdx;
    const code = text.charCodeAt(u);
    if (code >= 0xd800 && code <= 0xdbff && u + 1 < text.length) {
      const next = text.charCodeAt(u + 1);
      if (next >= 0xdc00 && next <= 0xdfff) {
        map[u + 1] = cpIdx;
        u += 2;
        cpIdx += 1;
        continue;
      }
    }
    u += 1;
    cpIdx += 1;
  }
  map[text.length] = cpIdx;
  return map;
}

/**
 * The L1 view of one unit: the strings `scanRules` matches and the UTF-16 to code-point map.
 *
 * @internal Not part of the public API: this leaf module is not in the package `exports` map.
 */
export interface L1Targets {
  /** `normalize(rawUnitText')` (raw pre-pass applied); its `toSrc` maps spans back to the raw unit text. */
  readonly norm: NormalizedText;
  /** `matchView(norm.text)` after the C-15 step 3 gap fold and marks on separators. */
  readonly view: string;
  /**
   * EN packs: `view` with the Cyrillic and digit fold; any other pack: `view`. Invariant: `folded`
   * has the same UTF-16 layout as `view` (every fold maps one BMP code point to one BMP code
   * point), because `utf16ToCp` is built from `view` and shared by both targets.
   */
  readonly folded: string;
  /** Scan targets in order: `[view, folded]` when they differ, otherwise `[view]`. */
  readonly targets: readonly string[];
  /** UTF-16 index (0..view.length) to code-point index of `view`. */
  readonly utf16ToCp: Int32Array;
}

/**
 * Builds the L1 view of one raw unit text (rule C-15; AD-7). Every step maps one code point to
 * one code point, so `norm.toSrc` stays valid for the returned strings.
 *
 * Steps: raw pre-pass (C-15 step 1), `normalize`, `matchView`, gap fold and marks on separators
 * (step 3), then the EN fold; Task 002-17 adds step 4 (diacritic fold). The index map is built
 * last, because step 3 can replace an astral mark by a one-unit space.
 *
 * @internal Not part of the public API: this leaf module is not in the package `exports` map.
 * @param rawUnitText Untrusted raw `Unit.text`.
 * @param enPack True for an `en` pack (adds the folded target).
 */
export function buildL1Targets(rawUnitText: string, enPack: boolean): L1Targets {
  const norm = normalize(rawPrepass(rawUnitText));
  const view = gapFoldView(matchView(norm.text));
  const folded = enPack ? foldEnView(view) : view;
  const utf16ToCp = buildUtf16ToCp(view);
  const targets = folded !== view ? [view, folded] : [view];
  return Object.freeze({ norm, view, folded, targets: Object.freeze(targets), utf16ToCp });
}
