/**
 * Option validators of the detector clients and `llmJudge` (rules C-10 and C-11). Internal
 * module: not in the package `exports` map.
 *
 * `checkExpectedModelSha256` is implemented (Task 002-08). STUB (Task 002-03): `checkRevision` and
 * `checkMaxTokens` return without throwing; Task 002-13 implements them.
 */

/**
 * `revision` must be a string of 1..128 code points from the identifier pattern: no line
 * terminator (`\n`, `U+2028`, `\u001c`, ...), no invisible or format character (C-11).
 *
 * @param _value - Candidate option value.
 * @throws {TypeError} For a bad value (once implemented). STUB: never throws.
 */
export function checkRevision(_value: unknown): void {}

/**
 * `maxTokens` must be a positive safe integer number (not a boolean, string, fractional, or above 2^53-1).
 *
 * @param _value - Candidate option value.
 * @throws {TypeError} For a bad value (once implemented). STUB: never throws.
 */
export function checkMaxTokens(_value: unknown): void {}

const SHA256_RE = /^[0-9a-f]{64}$/;

/**
 * `expectedModelSha256` must be a string of exactly 64 lowercase hex characters, no trimming (C-10).
 * `undefined` and `null` (JSON-loaded configuration) mean the option is absent. The anchored pattern has no `m` flag, so `$` never
 * matches before a trailing line feed.
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a value that is not a 64-lowercase-hex string.
 */
export function checkExpectedModelSha256(value: unknown): void {
  if (value === undefined || value === null) {
    return;
  }
  if (typeof value !== 'string' || !SHA256_RE.test(value)) {
    throw new TypeError('expectedModelSha256 must be 64 lowercase hex characters');
  }
}
