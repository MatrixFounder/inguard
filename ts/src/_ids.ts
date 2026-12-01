/**
 * Internal single-line identifier rules shared by `detectors` and `core` (not a public export).
 *
 * `SOURCE_ID_RE` is the `inguard.finding/1` / audit `source` pattern (section 4.1). `safeSource`
 * maps any detector id that does not match it to the default source `detector`, so an error row
 * built from a hostile id never makes the audit reject the whole record (rule C-11).
 */

export const SOURCE_ID_RE = /^[a-z0-9:._/@-]{1,128}$/;

/** Default error source for a detector whose id is missing, unreadable, or off-pattern. */
export const DEFAULT_SOURCE = 'detector';

/**
 * @param id - Untrusted detector id.
 * @param fallback - Source used when `id` is not a string matching `SOURCE_ID_RE`.
 * @returns `id` when valid, else `fallback`.
 */
export function safeSource(id: unknown, fallback: string = DEFAULT_SOURCE): string {
  return typeof id === 'string' && SOURCE_ID_RE.test(id) ? id : fallback;
}
