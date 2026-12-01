/**
 * Loopback classifier shared by the detector clients and the sidecar `--host` guard
 * (rule C-10, AD-1). Internal leaf module: not in the package `exports` map, imports nothing.
 *
 * One raw grammar decides every static defect and the host, in both runtimes; no DNS lookup and
 * no library `is_loopback`. The runtime parser only confirms loopback (step 7).
 *
 * `URL_BAD_CHARS` (named once, reused by the per-call `resolveEndpoint`): U+0000..U+0020,
 * U+007F..U+00A0, U+1680, U+2000..U+200A, U+2028, U+2029, U+202F, U+205F, U+3000, U+FEFF and every lone surrogate U+D800..U+DFFF.
 *
 * Static defects (construction errors; `TypeError` in TS):
 *  - S1 scheme (ASCII-lowercased text before the first `:`) is not `http`/`https`;
 *  - S2 the remainder does not start with `//`;
 *  - S3 `@` in the authority (text after `//` up to the first `/`, `?`, `#`);
 *  - S4 a `\` anywhere in the URL;
 *  - S5 a `URL_BAD_CHARS` code point anywhere in the URL;
 *  - S6 empty host;
 *  - S7 host defect, never waived by the opt-in: unbracketed `[A-Za-z0-9._-]+` with no empty label
 *    (no leading, double or trailing dot) and no `xn--` label (ASCII case-insensitive); when the
 *    last label starts with a digit or is `0x`/`0X...`, the whole host must be a canonical dotted
 *    quad (four decimal octets 0..255, no leading zero), so `127.0.0.01`, `127.0.0.256`,
 *    `0177.0.0.1`, `127.1`, `0x7f.0.0.1`, `2130706433`, `1.2.3.4.5`, `1.2.3.0x100` and
 *    `localhost.` are defects; a bracketed host closes with `]` and matches `[0-9A-Fa-f:.]+`
 *    (no zone id), an unterminated `[` is S7;
 *  - S8 port not absent or `:` + `[1-9][0-9]{0,4}` with value <= 65535;
 *  - S9 the runtime parser throws after S1..S8 passed (only malformed IPv6 reaches it, e.g. `[1::2::3]`);
 *  - S11 URL length above 2048 code points (`[...url].length`), checked before everything else;
 *  - S10 `http:` with a non-loopback host: the only defect `allowInsecureHttp === true` waives.
 *
 * Loopback hosts (step 4): `localhost` (ASCII case-insensitive, no trailing dot); a dotted quad of
 * four decimal octets in 0..255 without leading zeros whose first octet is `127`; `[::1]` or
 * `[0:0:0:0:0:0:0:1]` (hex case-insensitive). For `--host` the IPv6 forms are bare and brackets
 * make the host non-loopback. Everything else that passed S7 is non-loopback (`0.0.0.0`, `10.0.0.5`,
 * `127.0.0.1.evil.com`, `[::ffff:127.0.0.1]`). The `--host` guard has no S7: there `127.1`,
 * `0x7f.0.0.1`, `2130706433`, `0177.0.0.1`, `127.0.0.01`, `127.0.0.256`, `localhost.`, `[::1]`,
 * `::ffff:127.0.0.1`, `0.0.0.0`, `::` and the empty string are simply non-loopback.
 *
 * Step 7 parser agreement: a host called loopback counts only if `new URL(url).hostname`,
 * compared on the lowercased parser host, is `localhost`, a `127.x.x.x` quad, or `[::1]`.
 *
 * The opt-in is read strictly: boolean `true` waives S10; `undefined`/`null`/`false` mean off; any other
 * value (`"false"`, `1`) is a construction error.
 *
 * S11 (checked first, step 0): a URL above `MAX_DETECTOR_URL_CODE_POINTS` (2048) code points is a static defect.
 */

/**
 * The bad-character class `URL_BAD_CHARS` (rule C-10 S5), named once. The `u` flag makes a valid
 * surrogate pair one code point (not in the class) and leaves a lone surrogate to match.
 */
// eslint-disable-next-line no-control-regex
export const URL_BAD_CHARS =
  /[\u0000-\u0020\u007f-\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\ud800-\udfff]/u;

/** S11: longest accepted URL, in code points (a lone surrogate counts as one). */
export const MAX_DETECTOR_URL_CODE_POINTS = 2048;

/** Verdict of {@link classifyDetectorUrl}: `rejected` means a construction error. */
export type UrlVerdict = 'allowed' | 'rejected';

const SCHEME_RE = /^[Hh][Tt][Tt][Pp]([Ss]?)$/;
const HOST_CHARS_RE = /^[A-Za-z0-9._-]+$/;
const IPV6_CHARS_RE = /^[0-9A-Fa-f:.]+$/;
const OCTET_RE = /^(?:0|[1-9][0-9]{0,2})$/;
const PORT_RE = /^:([1-9][0-9]{0,4})$/;
const LOCALHOST_RE = /^[Ll][Oo][Cc][Aa][Ll][Hh][Oo][Ss][Tt]$/;

function isCanonicalQuad(host: string): boolean {
  const parts = host.split('.');
  return parts.length === 4 && parts.every((p) => OCTET_RE.test(p) && Number(p) <= 255);
}

/** S7 for an unbracketed host (already known non-empty). */
function unbracketedHostOk(host: string): boolean {
  if (!HOST_CHARS_RE.test(host)) return false;
  const labels = host.split('.');
  for (const label of labels) {
    if (label === '' || label.slice(0, 4).toLowerCase() === 'xn--') return false;
  }
  const last = labels[labels.length - 1] as string;
  if (/^[0-9]/.test(last)) return isCanonicalQuad(host);
  return true;
}

/**
 * Rule C-10 step 7 on the lowercased `new URL(..).hostname`: `localhost`, a `127.x.x.x` quad, or `[::1]`.
 *
 * @param parserHost - Host as the runtime parser reports it (brackets kept for IPv6).
 * @returns `true` when the parser agrees the host is loopback.
 */
export function parserHostIsLoopback(parserHost: string): boolean {
  const h = parserHost.toLowerCase();
  return h === 'localhost' || h === '[::1]' || (/^127\.[0-9]+\.[0-9]+\.[0-9]+$/.test(h) && isCanonicalQuad(h));
}

/**
 * Classifies a detector client URL by the rule C-10 grammar (see module docs).
 *
 * @param url - Client URL (untrusted text).
 * @param opts - `allowInsecureHttp` is `unknown` so a non-boolean reaches the strict check; only `true` waives, and only S10 (remote `http:`).
 * @returns `'allowed'` or `'rejected'`.
 */
export function classifyDetectorUrl(url: string, opts: { allowInsecureHttp: unknown }): UrlVerdict {
  const optIn = opts.allowInsecureHttp;
  if (optIn !== undefined && optIn !== null && typeof optIn !== 'boolean') return 'rejected';
  if (typeof url !== 'string') return 'rejected';
  // S11 (step 0): code points, not UTF-16 units; the unit count bounds the work before any array is built
  if (url.length > 2 * MAX_DETECTOR_URL_CODE_POINTS || [...url].length > MAX_DETECTOR_URL_CODE_POINTS) return 'rejected';
  // S4, S5
  if (url.includes('\\') || URL_BAD_CHARS.test(url)) return 'rejected';
  // S1, S2
  const colon = url.indexOf(':');
  if (colon < 0) return 'rejected';
  const scheme = SCHEME_RE.exec(url.slice(0, colon));
  if (scheme === null) return 'rejected';
  const isHttp = scheme[1] === '';
  const rest = url.slice(colon + 1);
  if (!rest.startsWith('//')) return 'rejected';
  // authority, S3
  const afterSlashes = rest.slice(2);
  const end = afterSlashes.search(/[/?#]/);
  const authority = end < 0 ? afterSlashes : afterSlashes.slice(0, end);
  if (authority.includes('@')) return 'rejected';
  // host and port, S6, S7, S8
  let host: string;
  let portText: string;
  let bracketed = false;
  if (authority.startsWith('[')) {
    const close = authority.indexOf(']');
    if (close < 0) return 'rejected';
    host = authority.slice(0, close + 1);
    portText = authority.slice(close + 1);
    if (!IPV6_CHARS_RE.test(host.slice(1, -1))) return 'rejected';
    bracketed = true;
  } else {
    const c = authority.indexOf(':');
    host = c < 0 ? authority : authority.slice(0, c);
    portText = c < 0 ? '' : authority.slice(c);
    if (host === '' || !unbracketedHostOk(host)) return 'rejected';
  }
  if (portText !== '') {
    const m = PORT_RE.exec(portText);
    if (m === null || Number(m[1]) > 65535) return 'rejected';
  }
  // S9
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return 'rejected';
  }
  // step 4 and step 7
  const lower = host.toLowerCase();
  const candidate =
    bracketed
      ? lower === '[::1]' || lower === '[0:0:0:0:0:0:0:1]'
      : LOCALHOST_RE.test(host) || (isCanonicalQuad(host) && host.startsWith('127.'));
  const loopback = candidate && parserHostIsLoopback(parsed.hostname);
  // S10
  if (isHttp && !loopback && optIn !== true) return 'rejected';
  return 'allowed';
}

/**
 * Tells whether a sidecar `--host` value is loopback by rule C-10 steps 4 and 5
 * (`localhost`, `127.x.x.x`, bare `::1` / `0:0:0:0:0:0:0:1`; brackets are non-loopback).
 *
 * @param host - Bind host as given on the command line.
 * @returns `true` for loopback.
 */
export function isLoopbackBindHost(host: string): boolean {
  if (typeof host !== 'string') return false;
  return (
    LOCALHOST_RE.test(host) ||
    host === '::1' ||
    host === '0:0:0:0:0:0:0:1' ||
    (host.startsWith('127.') && isCanonicalQuad(host))
  );
}
