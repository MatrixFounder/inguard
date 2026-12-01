/**
 * L1-hit to window overlap (internal module, not a public export). Split from `runGuard.ts` so
 * a test can drive it with a counting `stats` and a counting `toSrc` (Task 002-12, Q-11).
 */

import { mapNormSpanToRaw } from '../normalize/index.js';
import type { Finding, Window } from './types.js';

/** Test-only counter: `comparisons` counts position comparisons made by the sort and the search. */
export interface OverlapStats {
  comparisons: number;
}

export interface NormUnit {
  readonly text: string;
  readonly toSrc: readonly number[];
}

/**
 * Marks windows overlapping an L1 hit. Raw window bounds are computed once per window as a
 * half-open `[ (unit, char), (unit, char) )` interval; hits are sorted by start with a prefix
 * maximum of their ends, so each window is answered by one binary search (O((W + H) log H)).
 */
export function overlappingWindows(
  wins: readonly Window[],
  l1: readonly Finding[],
  norms: ReadonlyMap<number, NormUnit>,
  stats?: OverlapStats,
): Set<number> {
  const out = new Set<number>();
  type Pos = readonly [number, number];
  const lt = (a: Pos, b: Pos): boolean => {
    if (stats !== undefined) stats.comparisons += 1;
    return a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);
  };
  const hits = l1
    .filter((f) => f.span !== null && f.span !== undefined)
    .map((f) => {
      const s = f.span!;
      return [[s.unit_from, s.char_from], [s.unit_to, s.char_to]] as [Pos, Pos];
    })
    .sort((x, y) => (lt(x[0], y[0]) ? -1 : lt(y[0], x[0]) ? 1 : 0));
  if (hits.length === 0) return out;
  const maxEnd: Pos[] = [];
  for (const h of hits) {
    const prev = maxEnd[maxEnd.length - 1];
    maxEnd.push(prev === undefined || lt(prev, h[1]) ? h[1] : prev);
  }
  for (const w of wins) {
    let start: Pos = [w.unit_from, 0];
    let end: Pos = [w.unit_to, Number.POSITIVE_INFINITY];
    if (w.sub_char_from !== undefined && w.sub_char_to !== undefined) {
      const nu = norms.get(w.unit_from);
      if (nu === undefined) {
        out.add(w.idx);
        continue;
      }
      const [rf, rt] = mapNormSpanToRaw(nu.toSrc, w.sub_char_from, w.sub_char_to);
      start = [w.unit_from, rf];
      end = [w.unit_to, rt];
    }
    // hits with start < window end form a prefix; the window overlaps iff some end > window start
    let lo = 0;
    let hi = hits.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (lt(hits[mid]![0], end)) lo = mid + 1;
      else hi = mid;
    }
    if (lo > 0 && lt(start, maxEnd[lo - 1]!)) out.add(w.idx);
  }
  return out;
}
