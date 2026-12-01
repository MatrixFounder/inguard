/**
 * Loopback classifier shared by the detector clients and the sidecar `--host` guard
 * (rule C-10, AD-1). Internal leaf module: not in the package `exports` map, imports nothing.
 *
 * STUB (Task 002-03): both functions return fixed values. Task 002-08 implements the grammar below.
 *
 * One raw grammar decides every static defect and the host, in both runtimes; no DNS lookup and
 * no library `is_loopback`. The runtime parser only confirms loopback (step 7).
 *
 * `URL_BAD_CHARS` (named once, reused by the per-call `resolveEndpoint`): U+0000..U+0020,
 * U+007F..U+00A0, U+1680, U+2000..U+200A, U+2028, U+2029, U+202F, U+205F, U+3000, U+FEFF.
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
 * The opt-in is read strictly: boolean `true` waives S10; `undefined`/`false` mean off; any other
 * value (`"false"`, `1`) is a construction error.
 */

/** Verdict of {@link classifyDetectorUrl}: `rejected` means a construction error. */
export type UrlVerdict = 'allowed' | 'rejected';

/**
 * Classifies a detector client URL by the rule C-10 grammar (see module docs).
 *
 * @param _url - Client URL (untrusted text).
 * @param _opts - `allowInsecureHttp` is `unknown` so a non-boolean reaches the strict check; only `true` waives, and only S10 (remote `http:`).
 * @returns `'allowed'` or `'rejected'`. STUB: always `'allowed'`.
 */
export function classifyDetectorUrl(_url: string, _opts: { allowInsecureHttp: unknown }): UrlVerdict {
  return 'allowed';
}

/**
 * Tells whether a sidecar `--host` value is loopback by rule C-10 steps 4 and 5
 * (`localhost`, `127.x.x.x`, bare `::1` / `0:0:0:0:0:0:0:1`; brackets are non-loopback).
 *
 * @param _host - Bind host as given on the command line.
 * @returns `true` for loopback. STUB: always `false`.
 */
export function isLoopbackBindHost(_host: string): boolean {
  return false;
}
