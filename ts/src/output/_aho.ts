/**
 * Multi-pattern scan seam of `checkOutput` (rule C-14, Task 002-07). Internal leaf module: not in
 * the package `exports` map, imports nothing.
 *
 * `linearScan` is the retained reference implementation (the encode-variant scan of `checkOutput`,
 * moved here unchanged). STUB: `buildMatcher` delegates to it; Task 002-33 builds the automaton and
 * proves it equal to `linearScan`.
 */

/**
 * One pattern occurrence: the pattern and the index of its first occurrence in the text. In TS the
 * index is a UTF-16 code-unit offset; the Python twin reports a code-point offset.
 */
export interface Match {
  readonly pattern: string;
  readonly index: number;
}

/**
 * Reference scan: every pattern that occurs in `text`, in pattern order.
 *
 * @param text Text to search.
 * @param patterns Patterns to look for.
 * @returns One `Match` per occurring pattern (first occurrence).
 */
export function linearScan(text: string, patterns: readonly string[]): Match[] {
  const out: Match[] = [];
  for (const pattern of patterns) {
    const index = text.indexOf(pattern);
    if (index >= 0) {
      out.push({ pattern, index });
    }
  }
  return out;
}

/**
 * Builds a reusable matcher for `patterns`.
 *
 * @param patterns Patterns to look for.
 * @returns An object whose `scan` equals `linearScan(text, patterns)`. STUB: delegates to it.
 */
export function buildMatcher(patterns: readonly string[]): { scan(text: string): Match[] } {
  const copy = [...patterns];
  return { scan: (text: string): Match[] => linearScan(text, copy) };
}
