/**
 * Internal L1 view builder for `scanRules` (rule C-15, AD-7). Internal leaf module: not in the
 * package `exports` map and not re-exported by `rules/index.ts`; tests import the built file
 * (`dist/{esm,cjs}/rules/_l1_view.js`). Task 002-06 extracted it from `scanRules` without a
 * behaviour change; Tasks 002-16 and 002-17 change `buildL1Targets`.
 */

import { matchView, normalize } from '../normalize/index.js';
import type { NormalizedText } from '../normalize/index.js';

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
  /** `normalize(rawUnitText)`; its `toSrc` maps spans back to the raw unit text. */
  readonly norm: NormalizedText;
  /** `matchView(norm.text)`. */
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
 * Today this is `normalize`, then `matchView`, then the EN fold. Task 002-16 adds C-15 steps 1
 * and 3 (raw pre-pass, gap fold, marks on separators); Task 002-17 adds step 4 (diacritic fold).
 * The index map is built last, because step 3 can replace an astral mark by a one-unit space.
 *
 * @internal Not part of the public API: this leaf module is not in the package `exports` map.
 * @param rawUnitText Untrusted raw `Unit.text`.
 * @param enPack True for an `en` pack (adds the folded target).
 */
export function buildL1Targets(rawUnitText: string, enPack: boolean): L1Targets {
  const norm = normalize(rawUnitText);
  const view = matchView(norm.text);
  const folded = enPack ? foldEnView(view) : view;
  const utf16ToCp = buildUtf16ToCp(view);
  const targets = folded !== view ? [view, folded] : [view];
  return Object.freeze({ norm, view, folded, targets: Object.freeze(targets), utf16ToCp });
}
