/**
 * Internal leaf module (not in the package `exports` map): the Unicode-version divergence list
 * (`assets/unicode/divergent-codepoints.json`), shared by `normalize/index.ts` and
 * `rules/_l1_view.ts` (rule C-15 step 3).
 *
 * @internal
 */

import fs from 'node:fs';

import { resolvePackagePath } from '../_pkgRoot.js';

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

/** True if `cp` is in the divergence list (passes through `normalize` and `matchView` unchanged). */
export function isDivergentCodePoint(cp: number): boolean {
  const set = divergentSet();
  return cp >= divergentMin && set.has(cp);
}
