/**
 * Test-only counter of document-unit preparations inside the span module (rule C-14, Task 002-07).
 * Internal leaf module: not in the package `exports` map, imports nothing.
 *
 * Counted: each normalization of a document unit inside `verifySpan`, that is each miss of the
 * per-unit cache. Not counted: the normalization of the quote, the per-unit `normalize` of
 * `runGuard`, and the view built by `scanRules`.
 */

/** Snapshot returned by `__spanStats`. */
export interface SpanStats {
  readonly unitPreparations: number;
}

let unitPreparations = 0;

/** Reads the unit-preparation counter. */
export function __spanStats(): SpanStats {
  return { unitPreparations };
}

/** Clears the counter; call it at the start of each test. */
export function __resetSpanStats(): void {
  unitPreparations = 0;
}

/** Increments the counter by one unit preparation (span module only). */
export function __countSpanUnitPreparation(): void {
  unitPreparations += 1;
}
