/**
 * Option validators of the detector clients and `llmJudge` (rules C-10 and C-11). Internal
 * module: not in the package `exports` map.
 *
 * `checkExpectedModelSha256` (Task 002-08), `checkRevision` and `checkMaxTokens` (Task 002-13) are
 * implemented.
 */

/** The largest delay a Node timer honours; Python applies the same bound to `timeout_ms`. */
const MAX_TIMEOUT_MS = 2 ** 31 - 1;

/** Single-line identifier pattern of ARCHITECTURE section 4.1 (the `u` flag makes the surrogate class match lone surrogates only). */
const IDENT_FORBIDDEN_RE =
  /[\u0000-\u001F\u007F-\u009F\u200B-\u200F\u2028-\u202E\u2066-\u2069\uFEFF\uD800-\uDFFF]/u;

/**
 * `revision` must be a string of 1..128 code points from the identifier pattern: no line
 * terminator (`\n`, `U+2028`, `\u001c`, ...), no invisible or format character (C-11).
 * Code points are counted, not UTF-16 units. The value is read once.
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a bad value.
 */
export function checkRevision(value: unknown): void {
  checkIdentifier('revision', value);
}

/**
 * `model` of `httpDetector` follows the `revision` rule (it is the default `revision` and part of the id; C-11).
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a bad value.
 */
export function checkModel(value: unknown): void {
  checkIdentifier('model', value);
}

function checkIdentifier(name: string, value: unknown): void {
  const msg = `${name} must be a single-line identifier of 1..128 code points`;
  if (typeof value !== 'string' || value.length === 0 || IDENT_FORBIDDEN_RE.test(value)) {
    throw new TypeError(msg);
  }
  // At most 128 units are at most 128 code points (accept); more than 256 units are more than 128 code points (reject).
  if (value.length <= 128) return;
  if (value.length > 256) {
    throw new TypeError(msg);
  }
  let points = 0;
  for (const _ of value) {
    points += 1;
    if (points > 128) break;
  }
  if (points > 128) {
    throw new TypeError(msg);
  }
}

/**
 * `maxTokens` must be a positive safe integer number (not a boolean, string, fractional, or above 2^53-1).
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a bad value.
 */
export function checkMaxTokens(value: unknown): void {
  checkPositiveSafeInteger('maxTokens', value);
}

/**
 * `timeoutMs` of the sidecar clients must be a positive integer number of at most `2^31 - 1` (rule C-11); `undefined`
 * (absent, default 5000) is decided by the caller, `null` is rejected.
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a bad value.
 */
export function checkTimeoutMs(value: unknown): void {
  checkPositiveSafeInteger('timeoutMs', value, MAX_TIMEOUT_MS);
}

/**
 * `maxBatch` must be a positive safe integer number (rule C-11).
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a bad value.
 */
export function checkMaxBatch(value: unknown): void {
  checkPositiveSafeInteger('maxBatch', value);
}

/**
 * `maxBodyBytes` must be a positive safe integer number (rule C-11).
 *
 * @param value - Candidate option value.
 * @throws {TypeError} For a bad value.
 */
export function checkMaxBodyBytes(value: unknown): void {
  checkPositiveSafeInteger('maxBodyBytes', value);
}

function checkPositiveSafeInteger(name: string, value: unknown, upper: number = Number.MAX_SAFE_INTEGER): void {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value <= 0 || value > upper) {
    throw new TypeError(`${name} must be a positive safe integer${upper === Number.MAX_SAFE_INTEGER ? '' : ` of at most ${upper}`}`);
  }
}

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
