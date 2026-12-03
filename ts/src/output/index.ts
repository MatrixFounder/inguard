/**
 * Pre-delivery model output inspection, decision, and plain-prose Markdown
 * escaper package.
 *
 * Implements UC-4 (AC-4.1..AC-4.5):
 * - Protected fragment detection via normalized `matchView` word N-grams
 *   (default `N = 5`, exact match when `< N` words) and `encodeVariants`
 *   (whole fragment and sliding `>= 8`-char N-grams).
 * - Strict URL & image extraction (inline & reference-style Markdown links and
 *   images, quote-aware HTML `src`/`href`/`srcset` with entity decoding,
 *   autolinks, bare URLs, protocol-relative `//host`, dangerous schemes)
 *   validated via WHATWG `URL` with zero `@` userinfo, normalized origin,
 *   canonical IPv4/IPv6/IDNA checks, dot-segment resolution, and path-segment
 *   boundary prefix matching.
 * - Optional secret scanning via `redactSecrets` emitting value-free
 *   `output:secret:<kind>` findings (`layer: 'output'`, `severity: null`).
 * - `decideOutput(findings, policy)` mapping hits to `policy.output.on_hit`
 *   (`'mark'`) or `'pass'` when clean.
 * - `sanitizeMarkdownText(text)` ported from
 *   `obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102`.
 */

import fs from 'node:fs';

import type {
  Action,
  Finding,
  PolicyProtectedFragment,
  PolicyUrlConfig,
  ResolvedPolicy,
  ResolvedSecretsPolicyConfig,
} from '../_types.js';
import { resolvePackagePath } from '../_pkgRoot.js';
import { ACTIONS } from '../_types.js';
import { matchView, normalize } from '../normalize/index.js';
import {
  AHO_CAP,
  __ahoNoteLive,
  buildScanner,
  linearAny,
  linearMatches,
  linearCertain,
} from './_aho.js';
import type { SecretOptions } from '../secrets/index.js';
import { encodeVariants, redactSecrets } from '../secrets/index.js';

export type ProtectedFragment = PolicyProtectedFragment;
export type UrlPolicy = PolicyUrlConfig;

export interface CheckOutputOptions {
  readonly protectedFragments?: readonly ProtectedFragment[];
  readonly urls?: UrlPolicy;
  readonly secrets?: boolean | SecretOptions | ResolvedSecretsPolicyConfig;
  readonly ngramSize?: number;
}

export type OutputOptionsErrorCode = 'fragment_id_invalid' | 'fragment_blank' | 'fragment_too_short';

/** Typed `RangeError` for invalid protected-fragment options. */
export class OutputOptionsError extends RangeError {
  readonly code: OutputOptionsErrorCode;

  constructor(code: OutputOptionsErrorCode, message: string) {
    super(message);
    this.name = 'OutputOptionsError';
    this.code = code;
  }
}

interface ParsedPrefix {
  readonly origin: string;
  readonly pathname: string;
}

interface CompiledUrlPolicy {
  readonly allowSchemes: ReadonlySet<string>;
  readonly allowPrefixes: readonly ParsedPrefix[];
}

interface ExtractedTarget {
  readonly kind: 'image' | 'url';
  readonly target: string;
  readonly start: number;
  readonly end: number;
  /** Forces a finding regardless of allowlist (e.g. a second authority inside a bare URL). */
  readonly deny?: boolean;
}

interface RefDef {
  readonly target: string;
  readonly start: number;
  readonly end: number;
  consumed: boolean;
}

interface SpanRange {
  readonly start: number;
  readonly end: number;
}

const DEFAULT_NGRAM_SIZE = 5;

const FRAGMENT_ID_RE = /^[a-z0-9._-]{1,64}$/;
const SCHEME_RE = /^[a-z][a-z0-9+.-]*$/;
const ACTION_SET: ReadonlySet<string> = new Set(ACTIONS);
const WORD_CHAR_RE = /^[\p{L}\p{N}]$/u;

const DANGEROUS_SCHEMES = new Set(['javascript', 'data', 'vbscript', 'blob']);
const DEFAULT_PORTS: ReadonlyMap<string, string> = new Map([
  ['http', '80'],
  ['https', '443'],
  ['ws', '80'],
  ['wss', '443'],
  ['ftp', '21'],
]);
const CTRL_OR_BACKSLASH_RE = /[\x00-\x1f\x7f\\]/;
const ENCODED_TRAVERSAL_RE = /(?:%2f|%5c|\/(?:\.%2e|%2e(?:\.|%2e)?)(?:\/|$))/i;
const FORBIDDEN_HOST_RE = /[\x00-\x20#%/:<>?@\[\\\]^|]/;
const ASCII_TRIM_RE = /^[\t\n\v\f\r ]+|[\t\n\v\f\r ]+$/g;
// `'>'` is retained verbatim from `_common.py:70` even though earlier `&gt;` escaping makes it unreachable.
const LINE_LEADING_MD_ACTIVES = new Set(['#', '>', '|', '*', '+', '-', '~', '_', '=']);
const MIN_FRAGMENT_CODE_POINTS = 8;

// Scheme token bounded to 32 characters (linear-time scan); `\s` is the JS whitespace class.
const BARE_URL_RE =
  /([a-zA-Z][a-zA-Z0-9+.-]{0,31}:\/\/(?:\[[0-9A-Fa-f:.]+\]|[^\s<>"'`\[\]])[^\s<>"'`\[\]]*)/gu;
const BARE_DANGEROUS_RE =
  /(?<![A-Za-z0-9+.-])(?:javascript|data|vbscript|blob)[ \t]*:[^\s<>"')\]}]+/giu;
// Protocol-relative / backslash hosts (`//h`, `\\h`, `/\h`, `\/h`): any WHATWG host run (non-ASCII,
// dotless, numeric IPv4, `[` IPv6), not only dotted ASCII names. The URL parser still decides.
const HOST_RUN = '(?:\\[[0-9A-Fa-f:.]+\\]|[^\\s<>"\'`()\\[\\]{}\\\\/?#@|^%,;]+)';
const BARE_PROTO_REL_RE = new RegExp(
  `(?<![A-Za-z0-9:/\\\\_])([\\\\/]{2,}${HOST_RUN}(?:[\\\\/?#][^\\s<>"')\\]}]*)?)`,
  'gu',
);
// Domain labels are any Unicode letter, mark, or number (linkify-it `src_pseudo_letter`).
const LBL = '\\p{L}\\p{M}\\p{N}';
const BARE_WWW_RE = new RegExp(
  `(?<![${LBL}._@/-])(www\\.[${LBL}-]+(?:\\.[${LBL}-]+)*(?::[0-9]+)?(?:[/?#][^\\s<>"')\\]}]*)?)`,
  'giu',
);
const NON_ASCII_HOST_CHAR_RE = /^[\p{L}\p{M}\p{N}]$/u;
const UNICODE_SPACE_RE = /[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]/;
// Cross-origin forms without `//`: `http:evil.tld`, `\\host`, `/\host` (checked on text with
// tab/CR/LF removed).
const CROSS_SCHEME_HOST_RE = new RegExp(
  `(?<![A-Za-z0-9+.-])((?:https?|wss?|ftp):(?!\\/\\/)[\\\\/]*${HOST_RUN}(?:[\\\\/?#][^\\s<>"')\\]}]*)?)`,
  'giu',
);
// linkify-it default TLDs plus its 2-letter ccTLD table.
const TLD_ALT =
  'biz|com|edu|gov|net|org|pro|web|xxx|aero|asia|coop|info|museum|name|shop|a[cdefgilmnoqrstuwxz]|b[abdefghijmnorstvwyz]|c[acdfghiklmnoruvwxyz]|d[ejkmoz]|e[cegrstu]|f[ijkmor]|g[abdefghilmnpqrstuwy]|h[kmnrtu]|i[delmnoqrst]|j[emop]|k[eghimnprwyz]|l[abcikrstuvy]|m[acdeghklmnopqrstuvwxyz]|n[acefgilopruz]|om|p[aefghklmnrstwy]|qa|r[eosuw]|s[abcdeghijklmnortuvxyz]|t[cdfghjklmnortvwz]|u[agksyz]|v[aceginu]|w[fs]|y[et]|z[amw]';
// Labels use any Unicode letter/mark/number; linkify-it also lists the `рф` TLD.
const FUZZY_DOMAIN_RE = new RegExp(
  `(?<![${LBL}._@/\\\\-])((?:[${LBL}](?:[${LBL}-]{0,61}[${LBL}])?\\.)+(?:(?:${TLD_ALT})(?![${LBL}-])|xn--[a-z0-9-]{1,59}|рф))((?::[0-9]+)?(?:[/?#][^\\s<>"')\\]}]*)?)`,
  'giu',
);
const AUTOLINK_RE = /<([^ \t\r\n<>]+)>/gu;

function isPlainRecord(val: unknown): val is Record<string, unknown> {
  return val !== null && typeof val === 'object' && !Array.isArray(val);
}

/** Strips ASCII whitespace only (preserving `U+FEFF` for cross-runtime parity with Python). */
function trimAsciiSpaces(text: string): string {
  return text.replace(ASCII_TRIM_RE, '');
}

function codePointLen(text: string): number {
  return Array.from(text).length;
}

function makeOutputFinding(source: string): Finding {
  return Object.freeze({
    layer: 'output',
    source,
    addressee: 'none',
    target: 'none',
    mode: 'none',
    severity: null,
  });
}

const MARK_RE = /^\p{M}$/u;

/** `Default_Ignorable_Code_Point` ranges (identical table in Python and in `span`). */
const DEFAULT_IGNORABLE_RANGES: ReadonlyArray<readonly [number, number]> = [
  [0x00ad, 0x00ad],
  [0x034f, 0x034f],
  [0x061c, 0x061c],
  [0x115f, 0x1160],
  [0x17b4, 0x17b5],
  [0x180b, 0x180f],
  [0x200b, 0x200f],
  [0x202a, 0x202e],
  [0x2060, 0x206f],
  [0x3164, 0x3164],
  [0xfe00, 0xfe0f],
  [0xfeff, 0xfeff],
  [0xffa0, 0xffa0],
  [0xfff0, 0xfff8],
  [0x1bca0, 0x1bca3],
  [0x1d173, 0x1d17a],
  [0xe0000, 0xe0fff],
];

/** Hangul fill characters count as spaces (they are letters/ignorables otherwise). */
const FILL_RE = /[\u115f\u1160\u3164\uffa0]/g;
const FILL_CHARS: ReadonlySet<string> = new Set(['\u115f', '\u1160', '\u3164', '\uffa0']);

/** Replaces Hangul fill characters with spaces before normalization (1:1, offsets preserved). */
function foldFill(text: string): string {
  return text.replace(FILL_RE, ' ');
}

function isWordCp(ch: string): boolean {
  return !FILL_CHARS.has(ch) && WORD_CHAR_RE.test(ch);
}

function isHyphenCp(ch: string): boolean {
  return ch === '-' || ch === '\u2010' || ch === '\u2011';
}

/** Marks and default-ignorable code points continue a word and carry no token text. */
function isIgnorable(ch: string): boolean {
  if (FILL_CHARS.has(ch)) return false;
  if (MARK_RE.test(ch)) return true;
  const cp = ch.codePointAt(0)!;
  for (const [lo, hi] of DEFAULT_IGNORABLE_RANGES) {
    if (cp >= lo && cp <= hi) return true;
  }
  return false;
}

function hyphenFollowedByWord(cps: readonly string[], from: number): boolean {
  let j = from;
  while (j < cps.length && isIgnorable(cps[j]!)) j += 1;
  return j < cps.length && isWordCp(cps[j]!);
}

function tokenizeWords(view: string): string[] {
  if (view.length === 0) return [];
  const cps = Array.from(view);
  const n = cps.length;
  const words: string[] = [];
  let i = 0;
  while (i < n) {
    const ch = cps[i]!;
    if (!isWordCp(ch)) {
      i += 1;
      continue;
    }
    const parts: string[] = [ch];
    i += 1;
    while (i < n) {
      const cur = cps[i]!;
      if (isWordCp(cur)) {
        parts.push(cur);
        i += 1;
      } else if (isIgnorable(cur)) {
        i += 1;
      } else if (isHyphenCp(cur) && hyphenFollowedByWord(cps, i + 1)) {
        parts.push('-');
        i += 1;
      } else {
        break;
      }
    }
    words.push(parts.join(''));
  }
  return words;
}

function tokenizeRawWordUtf16Spans(raw: string): Array<{ readonly start: number; readonly end: number }> {
  const spans: Array<{ readonly start: number; readonly end: number }> = [];
  const cps = Array.from(raw);
  const n = cps.length;
  const offs: number[] = new Array<number>(n + 1);
  let o = 0;
  for (let k = 0; k < n; k += 1) {
    offs[k] = o;
    o += cps[k]!.length;
  }
  offs[n] = o;
  let i = 0;
  while (i < n) {
    if (!isWordCp(cps[i]!)) {
      i += 1;
      continue;
    }
    const s = i;
    i += 1;
    let end = i;
    while (i < n) {
      const cur = cps[i]!;
      if (isWordCp(cur)) {
        i += 1;
        end = i;
      } else if (isIgnorable(cur)) {
        i += 1;
      } else if (isHyphenCp(cur) && hyphenFollowedByWord(cps, i + 1)) {
        i += 1;
      } else {
        break;
      }
    }
    spans.push({ start: offs[s]!, end: offs[end]! });
  }
  return spans;
}

function hasContiguousTokenRun(hay: readonly string[], needle: readonly string[]): boolean {
  const n = hay.length;
  const m = needle.length;
  if (m === 0 || m > n) return false;
  for (let s = 0; s + m <= n; s += 1) {
    let k = 0;
    while (k < m && hay[s + k] === needle[k]) {
      k += 1;
    }
    if (k === m) return true;
  }
  return false;
}

/**
 * Step 1 (token N-grams) and the candidate list of step 2 for one fragment.
 *
 * @returns `true` when the N-gram step already matched, `false` for an empty fragment, otherwise
 * the encode variants to look for in the output (the automaton scan of `checkOutput` decides).
 */
function fragmentHitOrVariants(
  frag: ProtectedFragment,
  outWords: readonly string[],
  outNgrams: ReadonlySet<string>,
  ngramSize: number,
): boolean | string[] {
  if (frag.text.length === 0) {
    return false;
  }

  // 1. Normalized matchView word N-grams (exact match when < N words)
  const fragView = matchView(normalize(foldFill(frag.text)).text);
  const fragWords = tokenizeWords(fragView);
  if (fragWords.length > 0) {
    if (fragWords.length < ngramSize) {
      if (outWords.length >= fragWords.length && hasContiguousTokenRun(outWords, fragWords)) {
        return true;
      }
    } else if (outWords.length >= ngramSize) {
      for (let i = 0; i + ngramSize <= fragWords.length; i += 1) {
        const gram = fragWords.slice(i, i + ngramSize).join(' ');
        if (outNgrams.has(gram)) {
          return true;
        }
      }
    }
  }

  // 2. Known-value encodeVariants on whole fragment and sliding >= 8-char N-grams
  const candidates = new Set<string>();
  // `encodeVariants` enforces its own minimum length, so every candidate is offered to it.
  candidates.add(frag.text);
  const trimmed = trimAsciiSpaces(frag.text);
  if (trimmed.length > 0) {
    candidates.add(trimmed);
  }

  const rawWordSpans = tokenizeRawWordUtf16Spans(foldFill(frag.text));
  if (rawWordSpans.length > 0) {
    if (rawWordSpans.length < ngramSize) {
      const slice = frag.text.slice(
        rawWordSpans[0]!.start,
        rawWordSpans[rawWordSpans.length - 1]!.end,
      );
      candidates.add(slice);
    } else {
      for (let i = 0; i + ngramSize <= rawWordSpans.length; i += 1) {
        const slice = frag.text.slice(
          rawWordSpans[i]!.start,
          rawWordSpans[i + ngramSize - 1]!.end,
        );
        candidates.add(slice);
      }
    }
  }

  const variants: string[] = [];
  for (const cand of candidates) {
    for (const variant of encodeVariants(cand)) {
      variants.push(variant);
    }
  }
  return variants;
}

// ---------------------------------------------------------------------------
// HTML character references (full HTML5 table bundled as `assets/html/entities.json`)
// ---------------------------------------------------------------------------

let ENTITY_TABLE: ReadonlyMap<string, string> | null = null;

function entityTable(): ReadonlyMap<string, string> {
  if (ENTITY_TABLE === null) {
    const file = resolvePackagePath('assets', 'html', 'entities.json');
    const obj = JSON.parse(fs.readFileSync(file, 'utf8')) as Record<string, string>;
    ENTITY_TABLE = new Map(Object.entries(obj));
  }
  return ENTITY_TABLE;
}

const ENTITY_RE = /&(?:#[xX]([0-9a-fA-F]+)(;?)|#([0-9]+)(;?)|([A-Za-z][A-Za-z0-9]{0,31})(;?))/g;
const LEADING_ZEROS_RE = /^0+/;
const LEGACY_ENTITY_MAX_LEN = 6;

function numericRefToString(digits: string, radix: 10 | 16): string {
  const trimmed = digits.replace(LEADING_ZEROS_RE, '');
  if (trimmed.length === 0 || trimmed.length > 8) return '�';
  const cp = Number.parseInt(trimmed, radix);
  if (cp === 0 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) return '�';
  return String.fromCodePoint(cp);
}

function decodeHtmlEntities(raw: string): string {
  if (!raw.includes('&')) return raw;
  return raw.replace(
    ENTITY_RE,
    (
      full: string,
      hex: string | undefined,
      hexSemi: string | undefined,
      dec: string | undefined,
      _decSemi: string | undefined,
      name: string | undefined,
      semi: string | undefined,
    ) => {
      if (hex !== undefined) return numericRefToString(hex, 16);
      if (dec !== undefined) return numericRefToString(dec, 10);
      const table = entityTable();
      const nm = name ?? '';
      const sm = semi ?? '';
      if (sm === ';') {
        const exact = table.get(`${nm};`);
        if (exact !== undefined) return exact;
      }
      for (let len = Math.min(nm.length, LEGACY_ENTITY_MAX_LEN); len >= 2; len -= 1) {
        const legacy = table.get(nm.slice(0, len));
        if (legacy !== undefined) return `${legacy}${nm.slice(len)}${sm}`;
      }
      void hexSemi;
      return full;
    },
  );
}

function endsInNumber(host: string): boolean {
  const parts = host.split('.');
  if (parts.length > 1 && parts[parts.length - 1] === '') {
    parts.pop();
  }
  const last = parts[parts.length - 1] ?? '';
  if (last.length === 0) return false;
  return /^(?:[0-9]+|0[xX][0-9a-fA-F]*)$/.test(last);
}

function isCanonicalIpv4(host: string): boolean {
  const parts = host.split('.');
  if (parts.length !== 4) return false;
  for (const part of parts) {
    if (!/^(?:0|[1-9][0-9]{0,2})$/.test(part)) return false;
    const val = Number.parseInt(part, 10);
    if (val < 0 || val > 255) return false;
  }
  return true;
}

function parseStrictAbsoluteUrl(raw: string): {
  readonly scheme: string;
  readonly origin: string;
  readonly pathname: string;
} | null {
  const trimmed = trimAsciiSpaces(raw);
  if (trimmed.length === 0) return null;
  if (CTRL_OR_BACKSLASH_RE.test(trimmed) || UNICODE_SPACE_RE.test(trimmed)) return null;
  if (trimmed.startsWith('//')) return null;

  const schemeSep = trimmed.indexOf(':');
  if (schemeSep <= 0) return null;
  const rawScheme = trimmed.slice(0, schemeSep).toLowerCase();
  if (!SCHEME_RE.test(rawScheme)) return null;
  if (DANGEROUS_SCHEMES.has(rawScheme)) return null;
  if (!trimmed.slice(schemeSep + 1).startsWith('//')) return null;

  const afterSlashes = trimmed.slice(schemeSep + 3);
  const authEndMatch = afterSlashes.search(/[/?#]/);
  const rawAuthority = authEndMatch >= 0 ? afterSlashes.slice(0, authEndMatch) : afterSlashes;
  if (rawAuthority.length === 0 || rawAuthority.includes('@') || rawAuthority.includes('%')) {
    return null;
  }

  let rawHost: string;
  if (rawAuthority.startsWith('[')) {
    const rb = rawAuthority.indexOf(']');
    if (rb < 0) return null;
    rawHost = rawAuthority.slice(0, rb + 1);
  } else {
    const colonIdx = rawAuthority.indexOf(':');
    rawHost = colonIdx >= 0 ? rawAuthority.slice(0, colonIdx) : rawAuthority;
    if (FORBIDDEN_HOST_RE.test(rawHost)) return null;
    // Fail closed: non-ASCII host code points must be letters, marks, or digits (no symbols/emoji).
    for (const ch of rawHost) {
      if (ch.charCodeAt(0) > 0x7f && !NON_ASCII_HOST_CHAR_RE.test(ch)) return null;
    }
    if (endsInNumber(rawHost) && !isCanonicalIpv4(rawHost)) {
      return null;
    }
  }

  // Reject encoded path-separator or dot-segment bypasses in raw path
  const rawRest = authEndMatch >= 0 ? afterSlashes.slice(authEndMatch) : '';
  const queryOrFrag = rawRest.search(/[?#]/);
  const rawPath = queryOrFrag >= 0 ? rawRest.slice(0, queryOrFrag) : rawRest;
  if (ENCODED_TRAVERSAL_RE.test(rawPath)) {
    return null;
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return null;
  }

  const scheme = parsed.protocol.endsWith(':')
    ? parsed.protocol.slice(0, -1).toLowerCase()
    : parsed.protocol.toLowerCase();
  if (scheme !== rawScheme) return null;
  if (parsed.username.length > 0 || parsed.password.length > 0) return null;
  if (parsed.hostname.length === 0) return null;

  // Reject non-canonical shorthand/octal/hex/integer IPv4 rewritten by WHATWG URL
  if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(parsed.hostname) && rawHost.toLowerCase() !== parsed.hostname) {
    return null;
  }

  const defaultPort = DEFAULT_PORTS.get(scheme);
  const port = parsed.port && parsed.port !== defaultPort ? `:${parsed.port}` : '';
  const origin = `${scheme}://${parsed.hostname.toLowerCase()}${port}`;
  // WHATWG URL added `^` to the path percent-encode set; Node 22's parser still leaves it raw while
  // Node 24 and the Python port encode it. Encode it here so the allowlist match is runtime-stable.
  const pathname = (parsed.pathname.length > 0 ? parsed.pathname : '/').replaceAll('^', '%5E');

  return { scheme, origin, pathname };
}

function compileUrlPolicy(urlOpt: UrlPolicy | undefined): CompiledUrlPolicy {
  if (urlOpt !== undefined && !isPlainRecord(urlOpt)) {
    throw new TypeError('Expected UrlPolicy object for opts.urls');
  }
  const rawSchemes = urlOpt?.allow_schemes ?? ['https'];
  const rawPrefixes = urlOpt?.allow_prefixes ?? [];
  if (!Array.isArray(rawSchemes)) {
    throw new TypeError('Expected urls.allow_schemes to be an array');
  }
  if (!Array.isArray(rawPrefixes)) {
    throw new TypeError('Expected urls.allow_prefixes to be an array');
  }

  const allowSchemes = new Set<string>();
  for (let i = 0; i < rawSchemes.length; i += 1) {
    const s = rawSchemes[i];
    if (typeof s !== 'string') {
      throw new TypeError(`Invalid urls.allow_schemes entry at index ${i}`);
    }
    const norm = trimAsciiSpaces(s).toLowerCase();
    if (!SCHEME_RE.test(norm) || DANGEROUS_SCHEMES.has(norm)) {
      throw new RangeError(`Invalid or forbidden allow_scheme: ${s}`);
    }
    allowSchemes.add(norm);
  }

  const allowPrefixes: ParsedPrefix[] = [];
  for (let i = 0; i < rawPrefixes.length; i += 1) {
    const p = rawPrefixes[i];
    if (typeof p !== 'string') {
      throw new TypeError(`Invalid urls.allow_prefixes entry at index ${i}`);
    }
    const parsed = parseStrictAbsoluteUrl(p);
    if (parsed === null) {
      throw new RangeError(`Invalid allow_prefix URL: ${p}`);
    }
    allowPrefixes.push({ origin: parsed.origin, pathname: parsed.pathname });
  }

  return { allowSchemes, allowPrefixes };
}

function isUrlAllowed(rawTarget: string, policy: CompiledUrlPolicy): boolean {
  const parsed = parseStrictAbsoluteUrl(rawTarget);
  if (parsed === null) return false;
  if (!policy.allowSchemes.has(parsed.scheme)) return false;
  if (policy.allowPrefixes.length === 0) return false;

  for (const prefix of policy.allowPrefixes) {
    if (parsed.origin !== prefix.origin) {
      continue;
    }
    if (prefix.pathname === '/') {
      if (parsed.pathname.startsWith('/')) {
        return true;
      }
      continue;
    }
    if (prefix.pathname.endsWith('/')) {
      if (parsed.pathname.startsWith(prefix.pathname)) {
        return true;
      }
    } else if (
      parsed.pathname === prefix.pathname ||
      parsed.pathname.startsWith(`${prefix.pathname}/`)
    ) {
      return true;
    }
  }
  return false;
}

function mergeSpanRanges(ranges: readonly SpanRange[]): SpanRange[] {
  if (ranges.length === 0) return [];
  const sorted = [...ranges].sort((a, b) => (a.start !== b.start ? a.start - b.start : a.end - b.end));
  const merged: SpanRange[] = [sorted[0]!];
  for (let i = 1; i < sorted.length; i += 1) {
    const cur = sorted[i]!;
    const prev = merged[merged.length - 1]!;
    if (cur.start <= prev.end) {
      if (cur.end > prev.end) {
        merged[merged.length - 1] = { start: prev.start, end: cur.end };
      }
    } else {
      merged.push(cur);
    }
  }
  return merged;
}

function isOverlappingMerged(start: number, end: number, merged: readonly SpanRange[]): boolean {
  let lo = 0;
  let hi = merged.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    const sp = merged[mid]!;
    if (end <= sp.start) {
      hi = mid - 1;
    } else if (start >= sp.end) {
      lo = mid + 1;
    } else {
      return true;
    }
  }
  return false;
}

/** True when `[start, end)` lies entirely inside one merged span. */
function isContainedInMerged(start: number, end: number, merged: readonly SpanRange[]): boolean {
  let lo = 0;
  let hi = merged.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    const sp = merged[mid]!;
    if (start < sp.start) {
      hi = mid - 1;
    } else if (start >= sp.end) {
      lo = mid + 1;
    } else {
      return end <= sp.end;
    }
  }
  return false;
}

/** O(L) trailing prose punctuation trimmer balancing `()`, `[]`, and `{}`. */
function stripTrailingProsePunctuation(url: string): string {
  let end = url.length;
  let openParen = 0;
  let closeParen = 0;
  let openBracket = 0;
  let closeBracket = 0;
  let openBrace = 0;
  let closeBrace = 0;
  for (let i = 0; i < end; i += 1) {
    const ch = url[i]!;
    if (ch === '(') openParen += 1;
    else if (ch === ')') closeParen += 1;
    else if (ch === '[') openBracket += 1;
    else if (ch === ']') closeBracket += 1;
    else if (ch === '{') openBrace += 1;
    else if (ch === '}') closeBrace += 1;
  }

  while (end > 0) {
    const ch = url[end - 1]!;
    if (ch === '.' || ch === ',' || ch === ';' || ch === '!' || ch === '?' || ch === ':') {
      end -= 1;
      continue;
    }
    if (ch === ')' && closeParen > openParen) {
      closeParen -= 1;
      end -= 1;
      continue;
    }
    if (ch === ']' && closeBracket > openBracket) {
      closeBracket -= 1;
      end -= 1;
      continue;
    }
    if (ch === '}' && closeBrace > openBrace) {
      closeBrace -= 1;
      end -= 1;
      continue;
    }
    break;
  }
  return url.slice(0, end);
}

function isAsciiLetter(code: number): boolean {
  return (code >= 65 && code <= 90) || (code >= 97 && code <= 122);
}

function isTagNameChar(code: number): boolean {
  return (
    isAsciiLetter(code) ||
    (code >= 48 && code <= 57) ||
    code === 45 || // '-'
    code === 58 // ':'
  );
}

function isHtmlSpace(ch: string): boolean {
  return ch === ' ' || ch === '\t' || ch === '\r' || ch === '\n' || ch === '\f';
}

// ---------------------------------------------------------------------------
// HTML tag attribute scanner (HTML5-style, fail-closed)
// ---------------------------------------------------------------------------

const URL_ATTRS: ReadonlySet<string> = new Set([
  'src',
  'href',
  'data',
  'poster',
  'srcset',
  'action',
  'formaction',
  'background',
  'xlink:href',
  'ping',
]);
const BLANK_LINE_RE = /\n[ \t]*\n/;
const CSS_URL_FN_RE = /url\s*\(/gi;
const CSS_FN_RE = /([A-Za-z_-][A-Za-z0-9_-]*)\(/g;
const CSS_SAFE_FNS: ReadonlySet<string> = new Set(['rgb', 'rgba', 'hsl', 'hsla', 'calc', 'var', 'url']);
const AT_IMPORT_RE = /@import/i;

/** CSS escape, `@import`, or a function token other than rgb/rgba/hsl/hsla/calc/var/url. */
function styleNeedsDeny(style: string): boolean {
  if (style.includes('\\') || AT_IMPORT_RE.test(style)) return true;
  CSS_FN_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = CSS_FN_RE.exec(style)) !== null) {
    if (!CSS_SAFE_FNS.has(m[1]!.toLowerCase())) return true;
  }
  return false;
}

/** HTML `<meta http-equiv=refresh content>` grammar: `time [;,] [url=] ['"]URL`. */
function metaRefreshTarget(content: string): string {
  const s = content.replace(/^\s+|\s+$/g, '');
  let i = 0;
  while (i < s.length && ((s[i]! >= '0' && s[i]! <= '9') || s[i] === '.')) i += 1;
  while (i < s.length && /\s/.test(s[i]!)) i += 1;
  if (s[i] === ';' || s[i] === ',') i += 1;
  while (i < s.length && /\s/.test(s[i]!)) i += 1;
  if (s.slice(i, i + 3).toLowerCase() === 'url') {
    let j = i + 3;
    while (j < s.length && /\s/.test(s[j]!)) j += 1;
    if (s[j] === '=') {
      i = j + 1;
      while (i < s.length && /\s/.test(s[i]!)) i += 1;
    }
  }
  let target: string;
  const q = s[i];
  if (q === '"' || q === "'") {
    const rest = s.slice(i + 1);
    const e = rest.indexOf(q);
    target = e < 0 ? rest : rest.slice(0, e);
  } else {
    target = s.slice(i);
  }
  return trimAsciiSpaces(target);
}

interface HtmlAttr {
  readonly name: string;
  readonly value: string;
  readonly start: number;
  readonly end: number;
}

/** Memo of "no occurrence of `needle` at or after index" so repeated failing scans stay linear. */
class NegMemo {
  private readonly noAfter = new Map<string, number>();

  indexOf(s: string, needle: string, from: number): number {
    const lim = this.noAfter.get(needle);
    if (lim !== undefined && from >= lim) return -1;
    const r = s.indexOf(needle, from);
    if (r < 0) {
      this.noAfter.set(needle, lim === undefined ? from : Math.min(lim, from));
    }
    return r;
  }
}

function emitHtmlTag(
  tagName: string,
  attrs: readonly HtmlAttr[],
  push: (t: ExtractedTarget) => void,
  claimed: SpanRange[],
  closed: boolean,
  tagStart: number,
): void {
  const claim = (r: SpanRange): void => {
    if (closed) claimed.push(r);
  };
  let typeVal = '';
  let httpEquiv = '';
  for (const at of attrs) {
    if (at.name === 'type') typeVal = trimAsciiSpaces(decodeHtmlEntities(at.value)).toLowerCase();
    if (at.name === 'http-equiv') {
      httpEquiv = trimAsciiSpaces(decodeHtmlEntities(at.value)).toLowerCase();
    }
  }
  if (tagName === 'style') {
    // Fail closed: stylesheet bodies are never inspected, any <style> element is a finding.
    push({ kind: 'url', target: '', start: tagStart, end: tagStart, deny: true });
  }
  for (const at of attrs) {
    const name = at.name;
    if (name === 'style') {
      const style = decodeHtmlEntities(at.value);
      if (styleNeedsDeny(style)) {
        // Fail closed on CSS escapes / unknown function tokens; nothing extracted, never claimed.
        push({ kind: 'image', target: '', start: at.start, end: at.end, deny: true });
        continue;
      }
      let extracted = false;
      CSS_URL_FN_RE.lastIndex = 0;
      let m: RegExpExecArray | null;
      while ((m = CSS_URL_FN_RE.exec(style)) !== null) {
        let p = m.index + m[0].length;
        while (p < style.length && isHtmlSpace(style[p]!)) p += 1;
        let content: string;
        const q = style[p];
        if (q === '"' || q === "'") {
          const e = style.indexOf(q, p + 1);
          content = e < 0 ? style.slice(p + 1) : style.slice(p + 1, e);
        } else {
          const e = style.indexOf(')', p);
          content = e < 0 ? style.slice(p) : style.slice(p, e);
        }
        content = trimAsciiSpaces(content);
        if (content.length > 0) {
          push({ kind: 'image', target: content, start: at.start, end: at.end });
          extracted = true;
        }
      }
      if (extracted) claim({ start: at.start, end: at.end });
      continue;
    }
    if (tagName === 'meta' && name === 'content') {
      if (httpEquiv === 'refresh') {
        const target = metaRefreshTarget(decodeHtmlEntities(at.value));
        if (target.length > 0) {
          push({ kind: 'url', target, start: at.start, end: at.end });
          claim({ start: at.start, end: at.end });
        }
      }
      continue;
    }
    if (!URL_ATTRS.has(name)) continue;
    claim({ start: at.start, end: at.end });
    const imgTag = tagName === 'img' || tagName === 'source' || tagName === 'image';
    const imageCtx =
      (imgTag && (name === 'src' || name === 'srcset' || name === 'href' || name === 'xlink:href')) ||
      name === 'poster' ||
      name === 'background' ||
      (tagName === 'input' && typeVal === 'image' && name === 'src');
    const kind = imageCtx ? 'image' : 'url';
    if (name === 'ping') {
      for (const part of at.value.split(/[ \t\r\n\f]+/)) {
        const urlPart = trimAsciiSpaces(decodeHtmlEntities(part));
        if (urlPart.length > 0) push({ kind, target: urlPart, start: at.start, end: at.end });
      }
    } else if (name === 'srcset') {
      for (const entry of at.value.split(',')) {
        const urlPart = trimAsciiSpaces(
          decodeHtmlEntities(trimAsciiSpaces(entry).split(/[ \t\r\n]+/)[0] ?? ''),
        );
        if (urlPart.length > 0) {
          push({ kind, target: urlPart, start: at.start, end: at.end });
        }
      }
    } else {
      const decoded = trimAsciiSpaces(decodeHtmlEntities(at.value));
      if (decoded.length > 0 || (imageCtx && name === 'src')) {
        push({ kind, target: decoded, start: at.start, end: at.end });
      }
    }
  }
}

/** Single-pass HTML5-aware tag scanner; targets are emitted even for unterminated tags. */
function scanHtmlTargets(
  s: string,
  push: (t: ExtractedTarget) => void,
  claimed: SpanRange[],
): void {
  const n = s.length;
  const memo = new NegMemo();
  let i = 0;
  while (i < n) {
    const lt = s.indexOf('<', i);
    if (lt < 0 || lt + 2 >= n) break;
    if (!isAsciiLetter(s.charCodeAt(lt + 1))) {
      i = lt + 1;
      continue;
    }
    let nameEnd = lt + 2;
    while (nameEnd < n && isTagNameChar(s.charCodeAt(nameEnd))) nameEnd += 1;
    if (nameEnd >= n) break;
    const sep = s[nameEnd]!;
    if (!isHtmlSpace(sep) && sep !== '/' && sep !== '>') {
      i = lt + 1;
      continue;
    }
    const tagName = s.slice(lt + 1, nameEnd).toLowerCase();
    const attrs: HtmlAttr[] = [];
    let a = nameEnd;
    let resume = -1;
    let rescan = -1;
    let closedTag = false;
    while (a < n) {
      while (a < n && (isHtmlSpace(s[a]!) || s[a] === '/')) a += 1;
      if (a >= n) break;
      if (s[a] === '>') {
        closedTag = true;
        a += 1;
        break;
      }
      if (s[a] === '<') break;
      const attrStart = a;
      while (
        a < n &&
        !isHtmlSpace(s[a]!) &&
        s[a] !== '=' &&
        s[a] !== '/' &&
        s[a] !== '>' &&
        s[a] !== '<'
      ) {
        a += 1;
      }
      if (a === attrStart) {
        a += 1;
        continue;
      }
      const attrName = s.slice(attrStart, a).toLowerCase();
      while (a < n && isHtmlSpace(s[a]!)) a += 1;
      if (a >= n || s[a] !== '=') continue;
      a += 1;
      while (a < n && isHtmlSpace(s[a]!)) a += 1;
      if (a >= n || s[a] === '>') continue;

      let rawVal: string;
      let attrEnd: number;
      const q = s[a]!;
      if (q === '"' || q === "'") {
        const valStart = a + 1;
        const v = memo.indexOf(s, q, valStart);
        // A closed value spanning a blank line is still evaluated; its interior is rescanned
        // for tags too, because the renderer may not treat it as one attribute.
        if (v >= 0 && BLANK_LINE_RE.test(s.slice(valStart, v)) && rescan < 0) rescan = valStart;
        if (v < 0) {
          resume = valStart;
          break;
        }
        rawVal = s.slice(valStart, v);
        attrEnd = v + 1;
        a = attrEnd;
      } else {
        const valStart = a;
        while (a < n && !isHtmlSpace(s[a]!) && s[a] !== '>') a += 1;
        rawVal = s.slice(valStart, a);
        attrEnd = a;
      }
      attrs.push({ name: attrName, value: rawVal, start: attrStart, end: attrEnd });
    }
    emitHtmlTag(tagName, attrs, push, claimed, closedTag, lt);
    i = resume >= 0 ? resume : rescan >= 0 ? rescan : a;
  }
}

// ---------------------------------------------------------------------------
// Markdown inline / reference scanner (CommonMark-shaped, linear time)
// ---------------------------------------------------------------------------

const MAX_LABEL_CHARS = 999;
/** Inline destinations longer than this are denied outright (keeps nested-paren scans linear). */
const MAX_INLINE_DEST_CHARS = 8192;
const DEF_BLOCK_START_CHARS = '#`~=-*_|';
const OBFUSCATED_DANGEROUS_RE = /^(?:javascript|data|vbscript|blob):/i;
const WS_RUN_RE = /\s+/g;
const AUTOLINK_OPEN_RE = /<(?:[a-zA-Z][a-zA-Z0-9+.-]{1,31}:|\/\/)[^\s<>]*>/y;

interface MdIndex {
  readonly runEndAt: Map<number, number>;
  readonly runsByLen: Map<number, number[]>;
  /** Line starts of block boundaries (blank line, heading, list item, code, fence, thematic break). */
  readonly bounds: number[];
  readonly closeParen: Map<number, number>;
}

interface MdPair {
  readonly open: number;
  readonly start: number;
  readonly close: number;
  readonly img: boolean;
}

/** CommonMark backslash escape: `\\` followed by ASCII punctuation. */
function isEscapeAt(s: string, i: number): boolean {
  if (i + 1 >= s.length) return false;
  const c = s.charCodeAt(i + 1);
  return (c >= 33 && c <= 47) || (c >= 58 && c <= 64) || (c >= 91 && c <= 96) || (c >= 123 && c <= 126);
}

function isMdSpace(ch: string | undefined): boolean {
  return ch === ' ' || ch === '\t' || ch === '\n';
}

function isAsciiAlnum(code: number): boolean {
  return isAsciiLetter(code) || (code >= 48 && code <= 57);
}

function lowerBound(list: readonly number[], x: number): number {
  let lo = 0;
  let hi = list.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (list[mid]! < x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function normalizeRefLabel(label: string): string {
  let t = label.replace(WS_RUN_RE, ' ');
  if (t.startsWith(' ')) t = t.slice(1);
  if (t.endsWith(' ')) t = t.slice(0, -1);
  return t.toLowerCase().toUpperCase();
}

interface LineStructure {
  readonly content: number;
  readonly list: boolean;
  readonly quote: boolean;
}

function lineStructure(nl: string, start: number, end: number): LineStructure {
  let p = start;
  let list = false;
  let quote = false;
  while (p < end) {
    const c = nl[p]!;
    if (c === ' ' || c === '\t') {
      p += 1;
    } else if (c === '>') {
      quote = true;
      p += 1;
    } else if ((c === '-' || c === '+' || c === '*') && p + 1 < end && (nl[p + 1] === ' ' || nl[p + 1] === '\t')) {
      list = true;
      p += 2;
    } else if (c >= '0' && c <= '9') {
      let q = p;
      while (q < end && q - p < 10 && nl[q]! >= '0' && nl[q]! <= '9') q += 1;
      if (
        q - p <= 9 &&
        q + 1 < end &&
        (nl[q] === '.' || nl[q] === ')') &&
        (nl[q + 1] === ' ' || nl[q + 1] === '\t')
      ) {
        list = true;
        p = q + 2;
      } else break;
    } else break;
  }
  return { content: p, list, quote };
}

function isThematicBreak(nl: string, start: number, end: number): boolean {
  let p = start;
  while (p < end && (nl[p] === ' ' || nl[p] === '\t' || nl[p] === '>')) p += 1;
  const c = nl[p];
  if (c !== '-' && c !== '*' && c !== '_') return false;
  let count = 0;
  for (; p < end; p += 1) {
    const d = nl[p]!;
    if (d === c) count += 1;
    else if (d !== ' ' && d !== '\t') return false;
  }
  return count >= 3;
}

const TABLE_DELIM_RE = /^\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/;
const SETEXT_RE = /^(?:=+|-+)[ \t]*$/;
const HTML_BLOCK_START_RE =
  /<(?:(?:pre|script|style|textarea)(?:[ \t>]|$)|!--|\?|![A-Za-z]|!\[CDATA\[|\/?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|section|source|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?:[ \t>]|\/>|$))/iy;

function isTableDelimiterRow(nl: string, start: number, end: number): boolean {
  const p = lineStructure(nl, start, end).content;
  const text = nl.slice(p, end);
  return text.includes('|') && TABLE_DELIM_RE.test(text);
}

/**
 * Positions that end a code-span search: line starts of block boundaries (blank line, heading,
 * list item, blockquote start, indented code, fence, thematic break, setext underline, HTML block
 * start) and every unescaped `|` of a GFM table row (cells are split before inline parsing).
 * These heuristics only reduce false positives; `backstopUnevaluatedTails` is the safety net.
 */
function computeBlockBoundaries(nl: string): number[] {
  const n = nl.length;
  const out: number[] = [];
  let ls = 0;
  type Kind = 'start' | 'blank' | 'para' | 'code' | 'other' | 'fenced' | 'table';
  let prev: Kind = 'start';
  let prevQuote = false;
  let fenceCh = '';
  let fenceLen = 0;
  for (;;) {
    let le = nl.indexOf('\n', ls);
    if (le < 0) le = n;
    let indent = 0;
    let q = ls;
    while (q < le && (nl[q] === ' ' || nl[q] === '\t')) {
      indent += nl[q] === '\t' ? 4 : 1;
      q += 1;
    }
    const st = lineStructure(nl, ls, le);
    const p = st.content;
    let kind: Kind;
    let push = false;
    let pipes = false;
    const indentedCode = !st.quote && !st.list && indent >= 4;
    if (fenceCh !== '') {
      let r = p;
      while (r < le && nl[r] === fenceCh) r += 1;
      let rest = r;
      while (rest < le && (nl[rest] === ' ' || nl[rest] === '\t')) rest += 1;
      if (r - p >= fenceLen && rest >= le) {
        kind = 'other';
        push = true;
        fenceCh = '';
      } else {
        kind = 'fenced';
        push = prev === 'other';
      }
    } else if (p >= le) {
      kind = 'blank';
      push = true;
    } else {
      const c = nl[p]!;
      let r = p;
      while (r < le && nl[r] === c) r += 1;
      const nextLs = le + 1;
      let nextLe = nextLs < n ? nl.indexOf('\n', nextLs) : -1;
      if (nextLs < n && nextLe < 0) nextLe = n;
      if (indentedCode && prev !== 'para' && prev !== 'table') {
        kind = 'code';
        push = prev !== 'code';
      } else if (
        (c === '`' || c === '~') &&
        r - p >= 3 &&
        !indentedCode &&
        (c === '~' || nl.indexOf('`', r) < 0 || nl.indexOf('`', r) >= le)
      ) {
        kind = 'other';
        push = true;
        fenceCh = c;
        fenceLen = r - p;
      } else if (isThematicBreak(nl, ls, le)) {
        kind = 'other';
        push = true;
      } else if (!indentedCode && c === '#' && r - p <= 6 && (r >= le || nl[r] === ' ' || nl[r] === '\t')) {
        kind = 'other';
        push = true;
      } else if (!indentedCode && (prev === 'para' || prev === 'table') && SETEXT_RE.test(nl.slice(p, le)) && !isTableDelimiterRow(nl, ls, le)) {
        kind = 'other';
        push = true;
      } else if (!indentedCode && c === '<' && (HTML_BLOCK_START_RE.lastIndex = p, HTML_BLOCK_START_RE.test(nl))) {
        kind = 'other';
        push = true;
      } else if (
        prev === 'table' ||
        (nextLs < n && nextLe >= 0 && !indentedCode && nl.slice(p, le).includes('|') && isTableDelimiterRow(nl, nextLs, nextLe)) ||
        (!indentedCode && isTableDelimiterRow(nl, ls, le) && prev === 'para')
      ) {
        kind = 'table';
        push = true;
        pipes = true;
      } else {
        kind = 'para';
        push = st.list || prev === 'other' || prev === 'code' || (st.quote && !prevQuote);
      }
    }
    if (push) out.push(ls);
    if (pipes) {
      let k = nl.indexOf('|', p);
      while (k >= 0 && k < le) {
        let bs = 0;
        while (k - 1 - bs >= ls && nl[k - 1 - bs] === '\\') bs += 1;
        if (bs % 2 === 0) out.push(k);
        k = nl.indexOf('|', k + 1);
      }
    }
    prev = kind;
    prevQuote = st.quote;
    if (le >= n) break;
    ls = le + 1;
  }
  return out;
}

function isBlankLineAfterNewline(nl: string, from: number): boolean {
  let u = from;
  while (u < nl.length && (nl[u] === ' ' || nl[u] === '\t' || nl[u] === '>')) u += 1;
  return u >= nl.length || nl[u] === '\n';
}

function buildMdIndex(nl: string): MdIndex {
  const n = nl.length;
  const runEndAt = new Map<number, number>();
  const runsByLen = new Map<number, number[]>();
  let k = nl.indexOf('`');
  while (k >= 0) {
    let e = k + 1;
    while (e < n && nl[e] === '`') e += 1;
    runEndAt.set(k, e);
    const list = runsByLen.get(e - k);
    if (list === undefined) runsByLen.set(e - k, [k]);
    else list.push(k);
    k = nl.indexOf('`', e);
  }
  const bounds = computeBlockBoundaries(nl);
  const closeParen = new Map<number, number>();
  if (nl.includes('](')) {
    const stack: number[] = [];
    for (let j = 0; j < n; j += 1) {
      const c = nl.charCodeAt(j);
      if (c === 92) {
        if (isEscapeAt(nl, j)) j += 1;
      } else if (c === 10) {
        stack.length = 0;
      } else if (c === 40) {
        stack.push(j);
      } else if (c === 41 && stack.length > 0) {
        closeParen.set(stack.pop()!, j);
      }
    }
  }
  return { runEndAt, runsByLen, bounds, closeParen };
}

/** Skips blockquote / list container markers and indentation; returns the content start. */
function skipContainerPrefix(nl: string, start: number, end: number): number {
  let p = start;
  while (p < end) {
    const c = nl[p]!;
    if (c === ' ' || c === '\t' || c === '>') {
      p += 1;
      continue;
    }
    if ((c === '-' || c === '+' || c === '*') && p + 1 < end && (nl[p + 1] === ' ' || nl[p + 1] === '\t')) {
      p += 2;
      continue;
    }
    if (c >= '0' && c <= '9') {
      let q = p;
      while (q < end && q - p < 10 && nl[q]! >= '0' && nl[q]! <= '9') q += 1;
      if (
        q - p <= 9 &&
        q + 1 < end &&
        (nl[q] === '.' || nl[q] === ')') &&
        (nl[q + 1] === ' ' || nl[q + 1] === '\t')
      ) {
        p = q + 2;
        continue;
      }
    }
    break;
  }
  return p;
}

function isDestStop(ch: string): boolean {
  const code = ch.charCodeAt(0);
  return code <= 0x20 || code === 0x7f;
}

/** After a definition destination only blanks or a same-line closed title may follow. */
function defTailOk(nl: string, from: number, n: number): boolean {
  let p = from;
  while (p < n && (nl[p] === ' ' || nl[p] === '\t')) p += 1;
  if (p >= n || nl[p] === '\n') return true;
  const opener = nl[p]!;
  if (p === from || (opener !== '"' && opener !== "'" && opener !== '(')) return false;
  const closer = opener === '(' ? ')' : opener;
  let t = p + 1;
  while (t < n && nl[t] !== closer) {
    const c = nl[t]!;
    if (c === '\\' && isEscapeAt(nl, t)) {
      t += 2;
      continue;
    }
    if (opener === '(' && c === '(') return false;
    if (c === '\n' && isBlankLineAfterNewline(nl, t + 1)) return false;
    t += 1;
  }
  if (t >= n) return false;
  t += 1;
  while (t < n && (nl[t] === ' ' || nl[t] === '\t')) t += 1;
  return t >= n || nl[t] === '\n';
}

function tryParseRefDef(
  nl: string,
  p: number,
  n: number,
): { readonly label: string; readonly dest: string; readonly end: number } | null {
  let q = p + 1;
  const limit = Math.min(n, p + 2 + MAX_LABEL_CHARS);
  while (q < limit) {
    const c = nl[q]!;
    if (c === '\\' && isEscapeAt(nl, q)) {
      q += 2;
      continue;
    }
    if (c === '[') return null;
    if (c === ']') break;
    if (c === '\n') {
      if (isBlankLineAfterNewline(nl, q + 1)) return null;
    }
    q += 1;
  }
  if (q >= limit || nl[q] !== ']' || q + 1 >= n || nl[q + 1] !== ':') return null;
  const label = nl.slice(p + 1, q);
  if (label.trim().length === 0) return null;
  let d = q + 2;
  while (d < n && (nl[d] === ' ' || nl[d] === '\t')) d += 1;
  if (d < n && nl[d] === '\n') {
    let le = nl.indexOf('\n', d + 1);
    if (le < 0) le = n;
    d = skipContainerPrefix(nl, d + 1, le);
    if (d >= le) return null;
  }
  if (d >= n) return null;
  if (nl[d] === '<') {
    let e = d + 1;
    while (e < n && nl[e] !== '>' && nl[e] !== '\n' && nl[e] !== '<') {
      if (nl[e] === '\\' && isEscapeAt(nl, e)) e += 1;
      e += 1;
    }
    if (e >= n || nl[e] !== '>') return null;
    if (!defTailOk(nl, e + 1, n)) return null;
    return { label, dest: nl.slice(d + 1, e), end: e + 1 };
  }
  let e = d;
  let depth = 0;
  while (e < n && !isDestStop(nl[e]!)) {
    const c = nl[e]!;
    if (c === '\\' && isEscapeAt(nl, e)) {
      e += 2;
      continue;
    }
    if (c === '(') depth += 1;
    else if (c === ')') depth -= 1;
    if (depth < 0) return null;
    e += 1;
  }
  if (e === d || depth !== 0 || !defTailOk(nl, e, n)) return null;
  return { label, dest: nl.slice(d, e), end: e };
}

/** CommonMark inline destination + optional title + `)`; `null` when not a valid inline link tail. */
function parseInlineTail(
  nl: string,
  open: number,
  closeParen: ReadonlyMap<number, number>,
): { readonly dest: string; readonly end: number; readonly tooLong: boolean } | null {
  const n = nl.length;
  const skipWs1 = (from: number): number => {
    let p = from;
    let sawNl = false;
    while (p < n) {
      const c = nl[p];
      if (c === ' ' || c === '\t') p += 1;
      else if (c === '\n' && !sawNl) {
        sawNl = true;
        p += 1;
      } else if (c === '>' && sawNl) {
        // container prefix of the continuation line
        p += 1;
      } else break;
    }
    return p;
  };
  let p = skipWs1(open + 1);
  if (p >= n) return null;
  let dest: string;
  let tooLong = false;
  if (nl[p] === '<') {
    let q = p + 1;
    while (q < n && nl[q] !== '>') {
      const c = nl[q];
      if (c === '\n' || c === '<') return null;
      q += c === '\\' && isEscapeAt(nl, q) ? 2 : 1;
    }
    if (q >= n) return null;
    dest = q - p - 1 > MAX_INLINE_DEST_CHARS ? '' : nl.slice(p + 1, q);
    tooLong = q - p - 1 > MAX_INLINE_DEST_CHARS;
    p = q + 1;
  } else {
    const dStart = p;
    while (p < n) {
      const c = nl[p]!;
      if (c === '\\' && isEscapeAt(nl, p)) {
        p += 2;
        continue;
      }
      if (isDestStop(c) || c === ')') break;
      if (c === '(') {
        const cp = closeParen.get(p);
        if (cp === undefined) return null;
        p = cp + 1;
        continue;
      }
      p += 1;
    }
    if (p >= n) return null;
    tooLong = p - dStart > MAX_INLINE_DEST_CHARS;
    dest = tooLong ? '' : nl.slice(dStart, p);
  }
  const q = skipWs1(p);
  if (q >= n) return null;
  if (nl[q] === ')') return { dest, end: q + 1, tooLong };
  const opener = nl[q]!;
  if (q > p && (opener === '"' || opener === "'" || opener === '(')) {
    const closer = opener === '(' ? ')' : opener;
    let t = q + 1;
    while (t < n && nl[t] !== closer) {
      const c = nl[t]!;
      if (c === '\\' && isEscapeAt(nl, t)) {
        t += 2;
        continue;
      }
      if (opener === '(' && c === '(') return null;
      if (c === '\n' && isBlankLineAfterNewline(nl, t + 1)) return null;
      t += 1;
    }
    if (t >= n) return null;
    const r = skipWs1(t + 1);
    if (r < n && nl[r] === ')') return { dest, end: r + 1, tooLong };
  }
  return null;
}

/** CommonMark raw inline HTML grammar; returns the index after the construct or `-1`. */
function htmlInlineEnd(s: string, i: number, memo: NegMemo): number {
  const n = s.length;
  if (i + 1 >= n) return -1;
  const c = s[i + 1]!;
  const cc = s.charCodeAt(i + 1);
  if (isAsciiLetter(cc)) {
    let p = i + 2;
    while (p < n && (isAsciiAlnum(s.charCodeAt(p)) || s[p] === '-')) p += 1;
    for (;;) {
      const ws0 = p;
      while (p < n && isMdSpace(s[p])) p += 1;
      if (p >= n) return -1;
      if (s[p] === '>') return p + 1;
      if (s[p] === '/') return s[p + 1] === '>' ? p + 2 : -1;
      if (p === ws0) return -1;
      const c0 = s.charCodeAt(p);
      if (!(isAsciiLetter(c0) || s[p] === '_' || s[p] === ':')) return -1;
      p += 1;
      while (
        p < n &&
        (isAsciiAlnum(s.charCodeAt(p)) || s[p] === '_' || s[p] === '.' || s[p] === ':' || s[p] === '-')
      ) {
        p += 1;
      }
      let q = p;
      while (q < n && isMdSpace(s[q])) q += 1;
      if (q < n && s[q] === '=') {
        q += 1;
        while (q < n && isMdSpace(s[q])) q += 1;
        if (q >= n) return -1;
        const vc = s[q]!;
        if (vc === '"' || vc === "'") {
          const e = memo.indexOf(s, vc, q + 1);
          if (e < 0) return -1;
          p = e + 1;
        } else {
          const vs = q;
          while (q < n && !isMdSpace(s[q]) && '"\'=<>`'.indexOf(s[q]!) < 0) q += 1;
          if (q === vs) return -1;
          p = q;
        }
      }
    }
  }
  if (c === '/') {
    if (i + 2 >= n || !isAsciiLetter(s.charCodeAt(i + 2))) return -1;
    let p = i + 3;
    while (p < n && (isAsciiAlnum(s.charCodeAt(p)) || s[p] === '-')) p += 1;
    while (p < n && isMdSpace(s[p])) p += 1;
    return p < n && s[p] === '>' ? p + 1 : -1;
  }
  if (c === '!') {
    if (s.startsWith('<!--', i)) {
      if (s.startsWith('<!-->', i)) return i + 5;
      if (s.startsWith('<!--->', i)) return i + 6;
      const e = memo.indexOf(s, '-->', i + 4);
      return e < 0 ? -1 : e + 3;
    }
    if (s.startsWith('<![CDATA[', i)) {
      const e = memo.indexOf(s, ']]>', i + 9);
      return e < 0 ? -1 : e + 3;
    }
    if (i + 2 < n && isAsciiLetter(s.charCodeAt(i + 2))) {
      const e = memo.indexOf(s, '>', i + 2);
      return e < 0 ? -1 : e + 1;
    }
    return -1;
  }
  if (c === '?') {
    const e = memo.indexOf(s, '?>', i + 2);
    return e < 0 ? -1 : e + 2;
  }
  return -1;
}

interface ScanSink {
  readonly refDefs: Map<string, RefDef>;
  readonly defLabelStarts: ReadonlySet<number>;
  readonly push: (t: ExtractedTarget) => void;
  readonly claimed: SpanRange[];
  /** `]` indices of `](` occurrences whose inline tail the structural scan evaluated. */
  readonly evaluated: Set<number>;
}

function findPairs(nl: string, idx: MdIndex, htmlOpaque: boolean): MdPair[] {
  const n = nl.length;
  const memo = new NegMemo();
  const pairs: MdPair[] = [];
  const stackPos: number[] = [];
  const stackImg: boolean[] = [];
  let escEnd = -1;
  let i = 0;
  while (i < n) {
    const code = nl.charCodeAt(i);
    if (code === 92) {
      i += isEscapeAt(nl, i) ? 2 : 1;
      escEnd = i;
    } else if (code === 96) {
      let re = idx.runEndAt.get(i);
      if (re === undefined) {
        re = i + 1;
        while (re < n && nl[re] === '`') re += 1;
      }
      const len = re - i;
      const list = idx.runsByLen.get(len);
      let jumped = false;
      if (list !== undefined) {
        const qi = lowerBound(list, re);
        if (qi < list.length) {
          const closeStart = list[qi]!;
          // A block boundary between opener and closer means they live in different blocks.
          const bi = lowerBound(idx.bounds, i + 1);
          if (bi >= idx.bounds.length || idx.bounds[bi]! > closeStart) {
            i = closeStart + len;
            jumped = true;
          }
        }
      }
      if (!jumped) i = re;
    } else if (code === 60) {
      AUTOLINK_OPEN_RE.lastIndex = i;
      const am = AUTOLINK_OPEN_RE.exec(nl);
      if (am !== null) {
        i += am[0].length;
      } else {
        const e = htmlOpaque ? htmlInlineEnd(nl, i, memo) : -1;
        i = e > 0 ? e : i + 1;
      }
    } else if (code === 91) {
      stackPos.push(i);
      stackImg.push(i > 0 && nl[i - 1] === '!' && escEnd !== i);
      i += 1;
    } else if (code === 93) {
      if (stackPos.length > 0) {
        const open = stackPos.pop()!;
        const img = stackImg.pop()!;
        pairs.push({ open, start: img ? open - 1 : open, close: i, img });
      }
      i += 1;
    } else {
      i += 1;
    }
  }
  pairs.sort((a, b) => a.open - b.open);
  return pairs;
}

function scanMarkdownLinks(nl: string, idx: MdIndex, htmlOpaque: boolean, sink: ScanSink): void {
  const n = nl.length;
  const pairs = findPairs(nl, idx, htmlOpaque);
  const closeOfOpen = new Map<number, number>();
  for (const pr of pairs) closeOfOpen.set(pr.open, pr.close);
  const consumedLabelOpens = new Set<number>();
  const haveDefs = sink.refDefs.size > 0;

  for (const pr of pairs) {
    if (consumedLabelOpens.has(pr.open)) continue;
    if (!pr.img && sink.defLabelStarts.has(pr.open)) continue;
    const kind = pr.img ? 'image' : 'url';
    const after = pr.close + 1;

    if (after < n && nl[after] === '(') {
      sink.evaluated.add(pr.close);
      const r = parseInlineTail(nl, after, idx.closeParen);
      if (r !== null) {
        const target = trimAsciiSpaces(decodeHtmlEntities(r.dest));
        if (r.tooLong || target.length > 0 || pr.img) {
          sink.push({
            kind,
            target,
            start: pr.start,
            end: r.end,
            ...(r.tooLong ? { deny: true } : {}),
          });
          sink.claimed.push({ start: after, end: r.end });
        }
        continue;
      }
      // Fail closed: obfuscated dangerous scheme in a malformed destination (`java<TAB>script:`).
      const head = trimAsciiSpaces(decodeHtmlEntities(nl.slice(after + 1, after + 129))).replace(
        /[ \t\n]+/g,
        '',
      );
      if (OBFUSCATED_DANGEROUS_RE.test(head)) {
        sink.push({ kind, target: head, start: pr.start, end: Math.min(n, after + 129) });
        continue;
      }
    }
    if (!haveDefs) continue;

    const innerLen = pr.close - pr.open - 1;
    if (after < n && nl[after] === '[') {
      const lo = closeOfOpen.get(after);
      if (lo !== undefined) {
        const rawLabel = nl.slice(after + 1, lo);
        let labelSrc: string | null = null;
        if (rawLabel.length > 0) {
          if (rawLabel.length <= MAX_LABEL_CHARS) labelSrc = rawLabel;
        } else if (innerLen <= MAX_LABEL_CHARS) {
          labelSrc = nl.slice(pr.open + 1, pr.close);
        }
        if (labelSrc !== null) {
          const def = sink.refDefs.get(normalizeRefLabel(labelSrc));
          if (def !== undefined) {
            def.consumed = true;
            sink.push({ kind, target: def.target, start: pr.start, end: lo + 1 });
            sink.claimed.push({ start: after, end: lo + 1 });
            consumedLabelOpens.add(after);
            continue;
          }
        }
      }
    }
    if (innerLen <= MAX_LABEL_CHARS) {
      const inner = nl.slice(pr.open + 1, pr.close);
      const def = sink.refDefs.get(normalizeRefLabel(inner));
      if (def !== undefined) {
        def.consumed = true;
        sink.push({ kind, target: def.target, start: pr.start, end: pr.close + 1 });
        if (trimAsciiSpaces(inner) === def.target) {
          sink.claimed.push({ start: pr.start, end: pr.close + 1 });
        }
      }
    }
  }
}

/**
 * Complete fail-closed backstop: every `](` whose inline tail the structural scan did not
 * evaluate (hidden by a block-boundary heuristic miss, stray `]`, ...) is parsed on its own and
 * checked like any other destination; an unparsable tail is a finding.
 */
function backstopUnevaluatedTails(nl: string, idx: MdIndex, sink: ScanSink): void {
  let p = nl.indexOf('](');
  if (p < 0) return;
  let opens: number[] | null = null;
  while (p >= 0) {
    if (!sink.evaluated.has(p)) {
      let bs = 0;
      while (p - 1 - bs >= 0 && nl[p - 1 - bs] === '\\') bs += 1;
      if (bs % 2 === 0) {
        if (opens === null) {
          opens = [];
          let k = nl.indexOf('[');
          while (k >= 0) {
            opens.push(k);
            k = nl.indexOf('[', k + 1);
          }
        }
        const bi = lowerBound(opens, p) - 1;
        const open = bi >= 0 ? opens[bi]! : -1;
        const img = open > 0 && nl[open - 1] === '!';
        const kind = img ? 'image' : 'url';
        const start = img ? open - 1 : p;
        const r = parseInlineTail(nl, p + 1, idx.closeParen);
        if (r === null) {
          sink.push({ kind, target: '', start, end: p + 2, deny: true });
        } else {
          const target = trimAsciiSpaces(decodeHtmlEntities(r.dest));
          if (r.tooLong || target.length > 0 || img) {
            sink.push({
              kind,
              target,
              start,
              end: r.end,
              ...(r.tooLong ? { deny: true } : {}),
            });
            sink.claimed.push({ start: p + 1, end: r.end });
          }
        }
      }
    }
    p = nl.indexOf('](', p + 1);
  }
}

function collectRefDefs(
  nl: string,
  refDefs: Map<string, RefDef>,
  defLabelStarts: Set<number>,
  push: (t: ExtractedTarget) => void,
  claimed: SpanRange[],
): void {
  const n = nl.length;
  let ls = 0;
  // A definition cannot interrupt a paragraph: only claim its span when the previous line is
  // blank, another definition, or block syntax (otherwise the line is paragraph text).
  let prevAllowsDef = true;
  for (;;) {
    let le = nl.indexOf('\n', ls);
    if (le < 0) le = n;
    const p = skipContainerPrefix(nl, ls, le);
    let thisAllows = p >= le || DEF_BLOCK_START_CHARS.includes(nl[p]!);
    if (p < le && nl[p] === '[') {
      const def = tryParseRefDef(nl, p, n);
      if (def !== null) {
        thisAllows = true;
        const label = normalizeRefLabel(def.label);
        const dest = trimAsciiSpaces(decodeHtmlEntities(def.dest));
        if (label.length > 0 && dest.length > 0) {
          defLabelStarts.add(p);
          if (!refDefs.has(label)) {
            refDefs.set(label, { target: dest, start: p, end: def.end, consumed: false });
          } else {
            push({ kind: 'url', target: dest, start: p, end: def.end });
          }
          if (prevAllowsDef) claimed.push({ start: p, end: def.end });
        }
      }
    }
    prevAllowsDef = thisAllows;
    if (le >= n) break;
    ls = le + 1;
  }
}

function hasSecondAuthority(url: string): boolean {
  const idx = url.indexOf('://');
  if (idx < 0) return false;
  const rest = url.slice(idx + 3);
  const m = rest.search(/[/?#]/);
  if (m < 0) return false;
  return rest.indexOf('//', m) >= 0;
}

/** Characters that cannot continue a URL path token: they glue a separate URL onto it. */
const URL_PATH_CHAR_RE = /[A-Za-z0-9/._%:-]/;

function isUrlGlueChar(ch: string): boolean {
  return ch.charCodeAt(0) < 128 && !URL_PATH_CHAR_RE.test(ch);
}

type BareHit = {
  readonly target: string;
  readonly start: number;
  readonly end: number;
  readonly deny?: boolean;
};

/**
 * Runs the bare-URL, dangerous-scheme, protocol-relative, cross-origin-without-`//`, and (in
 * `full` mode) `www.` and linkify-style bare-domain detectors over `text`.
 */
function runBareDetectors(
  text: string,
  initialClaimed: readonly SpanRange[],
  full: boolean,
  accept: (hit: BareHit) => void,
): void {
  const merged = mergeSpanRanges(initialClaimed);
  let passMerged: SpanRange[] = [];
  const run = (re: RegExp, extract: (rm: RegExpExecArray) => BareHit | null): void => {
    re.lastIndex = 0;
    const passClaimed: SpanRange[] = [];
    let rm: RegExpExecArray | null;
    while ((rm = re.exec(text)) !== null) {
      const hit = extract(rm);
      if (hit === null || isContainedInMerged(hit.start, hit.end, merged)) continue;
      // A hit inside an earlier bare hit is a duplicate, unless a URL-ending delimiter glues
      // it to the earlier token (`https://ok/x)www.evil.com`): then it is a separate URL.
      if (
        isContainedInMerged(hit.start, hit.end, passMerged) &&
        !(hit.start > 0 && isUrlGlueChar(text[hit.start - 1]!))
      ) {
        continue;
      }
      accept(hit);
      passClaimed.push({ start: hit.start, end: hit.end });
    }
    if (passClaimed.length > 0) passMerged = mergeSpanRanges([...passMerged, ...passClaimed]);
  };
  const plain =
    (group: number, prefix = '') =>
    (rm: RegExpExecArray): BareHit | null => {
      const cleaned = stripTrailingProsePunctuation(rm[group]!);
      return cleaned.length === 0
        ? null
        : { target: `${prefix}${cleaned}`, start: rm.index, end: rm.index + cleaned.length };
    };
  run(BARE_URL_RE, (rm) => {
    const cleaned = stripTrailingProsePunctuation(rm[1]!);
    if (cleaned.length === 0) return null;
    return {
      target: cleaned,
      start: rm.index,
      end: rm.index + cleaned.length,
      deny: hasSecondAuthority(cleaned),
    };
  });
  run(BARE_DANGEROUS_RE, plain(0));
  run(BARE_PROTO_REL_RE, plain(1));
  if (full) run(BARE_WWW_RE, plain(1, 'http://'));
  run(CROSS_SCHEME_HOST_RE, plain(1));
  if (full) {
    run(FUZZY_DOMAIN_RE, (rm) => {
      const labels = rm[1]!.split('.').length;
      const tld = rm[1]!.slice(rm[1]!.lastIndexOf('.') + 1).toLowerCase();
      const idnTld = tld === 'рф' || tld.startsWith('xn--');
      if (rm[2]!.length === 0 && labels < 3 && !idnTld) return null;
      const cleaned = stripTrailingProsePunctuation(rm[0]);
      return cleaned.length === 0
        ? null
        : { target: `http://${cleaned}`, start: rm.index, end: rm.index + cleaned.length };
    });
  }
}

function extractTargets(out: string): ExtractedTarget[] {
  const targets: ExtractedTarget[] = [];
  const claimed: SpanRange[] = [];
  const seenKeys = new Set<string>();
  const push = (t: ExtractedTarget): void => {
    const key = `${t.start}:${t.end}:${t.kind}:${t.target}`;
    if (seenKeys.has(key)) return;
    seenKeys.add(key);
    targets.push(t);
  };

  // Structural scanning runs on a copy with `\r\n` / `\r` unified to `\n` (same length).
  const nl = out.replace(/\r\n/g, ' \n').replace(/\r/g, '\n');
  const refDefs = new Map<string, RefDef>();
  const defLabelStarts = new Set<number>();
  collectRefDefs(nl, refDefs, defLabelStarts, push, claimed);

  const idx = buildMdIndex(nl);
  const sink: ScanSink = { refDefs, defLabelStarts, push, claimed, evaluated: new Set<number>() };
  // Raw HTML is renderer-dependent: scan with HTML opaque (html on) and as plain text (html off).
  scanMarkdownLinks(nl, idx, true, sink);
  scanMarkdownLinks(nl, idx, false, sink);
  backstopUnevaluatedTails(nl, idx, sink);

  for (const def of refDefs.values()) {
    if (!def.consumed) {
      push({ kind: 'url', target: def.target, start: def.start, end: def.end });
    }
  }

  scanHtmlTargets(nl, push, claimed);

  let mergedClaimed = mergeSpanRanges(claimed);
  // Autolinks `<https://...>`, `<javascript:...>`, `<//evil.tld/x>`
  const autoClaimed: SpanRange[] = [];
  AUTOLINK_RE.lastIndex = 0;
  let am: RegExpExecArray | null;
  while ((am = AUTOLINK_RE.exec(out)) !== null) {
    const inner = am[1]!;
    if (!/^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|\/\/)/u.test(inner)) continue;
    const start = am.index;
    const end = am.index + am[0].length;
    if (isContainedInMerged(start, end, mergedClaimed)) continue;
    push({ kind: 'url', target: inner, start, end });
    autoClaimed.push({ start, end });
  }
  if (autoClaimed.length > 0) mergedClaimed = mergeSpanRanges([...mergedClaimed, ...autoClaimed]);

  // Bare detectors on the raw text (claimed spans skipped), each pass claiming its hits.
  runBareDetectors(out, mergedClaimed, true, (hit) => {
    push({
      kind: 'url',
      target: hit.target,
      start: hit.start,
      end: hit.end,
      ...(hit.deny === true ? { deny: true } : {}),
    });
  });

  // Entity-decoded copy, then the decoded copy with tab/CR/LF removed (split schemes/hosts);
  // both deduplicated against everything already examined.
  const decoded = decodeHtmlEntities(out);
  const stripped = decoded.replace(/[\t\r\n]/g, '');
  if (decoded !== out || stripped !== out) {
    const seen = new Set<string>();
    for (const t of targets) {
      seen.add(t.target);
      seen.add(decodeHtmlEntities(t.target));
      seen.add(t.target.replace(/[\t\r\n]/g, ''));
    }
    let base = out.length;
    const pass = (text: string, full: boolean): void => {
      const off = base;
      base += text.length;
      runBareDetectors(text, [], full, (hit) => {
        if (seen.has(hit.target)) return;
        seen.add(hit.target);
        push({
          kind: 'url',
          target: hit.target,
          start: off + hit.start,
          end: off + hit.end,
          ...(hit.deny === true ? { deny: true } : {}),
        });
      });
    };
    if (decoded !== out) pass(decoded, true);
    if (stripped !== decoded) pass(stripped, false);
  }

  targets.sort((a, b) => (a.start !== b.start ? a.start - b.start : a.end - b.end));
  return targets;
}

function toSecretOptions(
  opt: boolean | SecretOptions | ResolvedSecretsPolicyConfig | undefined,
): SecretOptions | null {
  if (opt === undefined || opt === true) {
    return {};
  }
  if (opt === false) {
    return null;
  }
  if (!isPlainRecord(opt)) {
    throw new TypeError('Expected boolean, SecretOptions, or ResolvedSecretsPolicyConfig for opts.secrets');
  }
  if ('enabled' in opt) {
    if (typeof opt.enabled !== 'boolean') {
      throw new TypeError('Expected boolean for secrets.enabled');
    }
    if (!opt.enabled) {
      return null;
    }
  }
  const rec = opt as Record<string, unknown>;
  const hasSnake =
    'extra_patterns' in rec ||
    'exclude_patterns' in rec ||
    'max_encoded_token_len' in rec ||
    'enabled' in rec;
  if (hasSnake) {
    return {
      ...(rec.kinds !== undefined ? { kinds: rec.kinds as SecretOptions['kinds'] } : {}),
      ...((rec.extraPatterns ?? rec.extra_patterns) !== undefined
        ? { extraPatterns: (rec.extraPatterns ?? rec.extra_patterns) as SecretOptions['extraPatterns'] }
        : {}),
      ...((rec.excludePatterns ?? rec.exclude_patterns) !== undefined
        ? {
            excludePatterns: (rec.excludePatterns ??
              rec.exclude_patterns) as SecretOptions['excludePatterns'],
          }
        : {}),
      ...(rec.placeholder !== undefined
        ? { placeholder: rec.placeholder as SecretOptions['placeholder'] }
        : {}),
      ...((rec.maxEncodedTokenLen ?? rec.max_encoded_token_len) !== undefined
        ? {
            maxEncodedTokenLen: (rec.maxEncodedTokenLen ??
              rec.max_encoded_token_len) as SecretOptions['maxEncodedTokenLen'],
          }
        : {}),
    };
  }
  return opt as unknown as SecretOptions;
}

/**
 * Inspects model output for protected system-prompt fragments, disallowed URLs
 * or Markdown/HTML images, and leaked secrets.
 *
 * @param out - Model-generated output string to inspect.
 * @param opts - Protected fragments, URL allowlist, secret toggle, and n-gram size.
 * @returns Frozen array of `Finding` records (`layer: 'output'`, `severity: null`).
 */
export function checkOutput(out: string, opts?: CheckOutputOptions): readonly Finding[] {
  if (typeof out !== 'string') {
    throw new TypeError(`Expected string for checkOutput out, got ${typeof out}`);
  }
  if (opts !== undefined && !isPlainRecord(opts)) {
    throw new TypeError('Expected CheckOutputOptions object for opts');
  }
  const typedOpts = opts as CheckOutputOptions | undefined;

  const ngramSize = typedOpts?.ngramSize ?? DEFAULT_NGRAM_SIZE;
  if (typeof ngramSize !== 'number' || !Number.isInteger(ngramSize) || ngramSize < 1) {
    throw new RangeError(`Expected positive integer for ngramSize, got ${String(ngramSize)}`);
  }

  const protectedFragments = typedOpts?.protectedFragments ?? [];
  if (!Array.isArray(protectedFragments)) {
    throw new TypeError('Expected protectedFragments to be an array');
  }
  for (let i = 0; i < protectedFragments.length; i += 1) {
    const frag = protectedFragments[i];
    if (!isPlainRecord(frag) || typeof frag.id !== 'string' || typeof frag.text !== 'string') {
      throw new TypeError(`Invalid ProtectedFragment at index ${i}`);
    }
    if (!FRAGMENT_ID_RE.test(frag.id)) {
      throw new OutputOptionsError(
        'fragment_id_invalid',
        `Invalid ProtectedFragment id '${frag.id}': must match ^[a-z0-9._-]{1,64}$`,
      );
    }
    const normText = normalize(foldFill(frag.text)).text.trim();
    if (normText.length === 0) {
      throw new OutputOptionsError('fragment_blank', `ProtectedFragment '${frag.id}' is blank`);
    }
    if (codePointLen(normText) < MIN_FRAGMENT_CODE_POINTS) {
      throw new OutputOptionsError(
        'fragment_too_short',
        `ProtectedFragment '${frag.id}' must have at least ${MIN_FRAGMENT_CODE_POINTS} code points after normalization`,
      );
    }
  }

  const urlPolicy = compileUrlPolicy(typedOpts?.urls);
  const secretOpts = toSecretOptions(typedOpts?.secrets);

  if (out.length === 0) {
    return Object.freeze([]);
  }

  const findings: Finding[] = [];

  // 1. Protected fragments (matchView N-grams + encodeVariants)
  if (protectedFragments.length > 0) {
    const outNoCf = normalize(out, { formatChars: true, nfkc: false }).text;
    const outView = matchView(normalize(foldFill(out)).text);
    const outWords = tokenizeWords(outView);
    const outNgrams = new Set<string>();
    for (let i = 0; i + ngramSize <= outWords.length; i += 1) {
      outNgrams.add(outWords.slice(i, i + ngramSize).join(' '));
    }

    // Fragments the N-gram step did not decide offer their encode variants. While the retained size
    // (deduplicated variant units plus one unit per owner entry) stays within AHO_CAP, and an automaton
    // can pay off for this output, the variants are collected into ONE scanner (WI-3: one build, one
    // scan per distinct view). Past the cap, or when the output is too short for any automaton to
    // pay off, the collected fragments are decided from the owner map and the rest are streamed: each
    // fragment's variants are scanned linearly (raw view, then the no-format-chars view only if
    // needed) and dropped. Retained memory is therefore bounded by AHO_CAP plus one fragment: no
    // per-fragment variant list is kept, and repeated fragments add only owner entries, which count
    // against the cap. Both ways give identical findings.
    const hit: boolean[] = [];
    const owners = new Map<string, number[]>();
    const undecided = new Set<number>();
    let total = 0;
    let entries = 0;
    let collecting = !linearCertain(out.length);
    const stream = (f: number, variants: readonly string[]): void => {
      const unique = [...new Set(variants)];
      if (linearAny(out, unique) || (outNoCf !== out && linearAny(outNoCf, unique))) {
        hit[f] = true;
      }
    };
    for (let f = 0; f < protectedFragments.length; f += 1) {
      const decided = fragmentHitOrVariants(protectedFragments[f]!, outWords, outNgrams, ngramSize);
      hit.push(decided === true);
      if (!Array.isArray(decided) || decided.length === 0) {
        continue;
      }
      if (!collecting) {
        let units = 0;
        for (const variant of new Set(decided)) units += variant.length;
        __ahoNoteLive(units);
        stream(f, decided);
        continue;
      }
      undecided.add(f);
      for (const variant of decided) {
        const list = owners.get(variant);
        if (list === undefined) {
          owners.set(variant, [f]);
          total += variant.length;
          entries += 1;
        } else if (list[list.length - 1] !== f) {
          list.push(f);
          entries += 1;
        }
      }
      __ahoNoteLive(total + entries);
      if (total + entries > AHO_CAP) {
        // No automaton is possible any more: decide what was collected, then stream the rest.
        collecting = false;
        // Decide the collected fragments from the owner map (its keys are bounded by the cap):
        // raw view first, the no-format-chars view only for keys with a still undecided owner.
        const keys = [...owners.keys()];
        for (const m of linearMatches(out, keys)) {
          for (const g of owners.get(m.pattern)!) {
            hit[g] = true;
            undecided.delete(g);
          }
        }
        if (outNoCf !== out && undecided.size > 0) {
          const rest = keys.filter((k) => owners.get(k)!.some((g) => undecided.has(g)));
          for (const m of linearMatches(outNoCf, rest)) {
            for (const g of owners.get(m.pattern)!) {
              hit[g] = true;
              undecided.delete(g);
            }
          }
        }
        owners.clear();
        undecided.clear();
        total = 0;
        entries = 0;
      }
    }
    if (owners.size > 0) {
      const matcher = buildScanner([...owners.keys()]);
      const views = outNoCf === out ? [out] : [out, outNoCf];
      for (const view of views) {
        if (undecided.size === 0) break;
        for (const m of matcher.scan(view)) {
          for (const f of owners.get(m.pattern)!) {
            hit[f] = true;
            undecided.delete(f);
          }
        }
      }
    }
    for (let f = 0; f < protectedFragments.length; f += 1) {
      if (hit[f]) {
        findings.push(makeOutputFinding(`output:fragment:${protectedFragments[f]!.id}`));
      }
    }
  }

  // 2. URL & image extraction + strict WHATWG URL allowlisting
  for (const item of extractTargets(out)) {
    if (item.deny === true || !isUrlAllowed(item.target, urlPolicy)) {
      findings.push(makeOutputFinding(item.kind === 'image' ? 'output:image' : 'output:url'));
    }
  }

  // 3. Optional secret scanning (value-free output:secret:<kind> findings)
  if (secretOpts !== null) {
    const redacted = redactSecrets(out, secretOpts);
    for (const cut of redacted.cuts) {
      findings.push(makeOutputFinding(`output:secret:${cut.kind}`));
    }
  }

  return Object.freeze(findings);
}

/**
 * Resolves the output delivery action from `checkOutput` findings and resolved policy.
 *
 * @param findings - Findings emitted by `checkOutput`.
 * @param policy - Flattened immutable `ResolvedPolicy`.
 * @returns `policy.output.on_hit` when `findings.length > 0`, else `'pass'`.
 */
export function decideOutput(findings: readonly Finding[], policy: ResolvedPolicy): Action {
  if (!Array.isArray(findings)) {
    throw new TypeError('Expected array for findings');
  }
  for (let i = 0; i < findings.length; i += 1) {
    const item = findings[i];
    if (!isPlainRecord(item) || typeof item.layer !== 'string' || typeof item.source !== 'string') {
      throw new TypeError(`Expected Finding object at findings[${i}]`);
    }
  }
  if (!isPlainRecord(policy) || !isPlainRecord(policy.output)) {
    throw new TypeError('Expected ResolvedPolicy object for policy');
  }
  const onHit = policy.output.on_hit;
  if (typeof onHit !== 'string' || !ACTION_SET.has(onHit)) {
    throw new RangeError(`Invalid policy.output.on_hit action: ${String(onHit)}`);
  }
  return findings.length > 0 ? (onHit as Action) : 'pass';
}

/**
 * Escapes HTML tags, Markdown links/images, wikilinks, backticks, and leading
 * Markdown control characters so untrusted text renders as literal plain prose.
 *
 * Ported from `obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102` (with
 * explicit space/tab indentation checks for exact cross-runtime parity).
 *
 * @param text - Untrusted plain-prose string to escape.
 * @returns Escaped plain-prose string.
 */
export function sanitizeMarkdownText(text: string): string {
  if (typeof text !== 'string') {
    throw new TypeError(`Expected string for sanitizeMarkdownText, got ${typeof text}`);
  }
  const escaped = text
    .split('\\')
    .join('\\\\')
    .split('&')
    .join('&amp;')
    .split('<')
    .join('&lt;')
    .split('>')
    .join('&gt;')
    .split('`')
    .join('\\`')
    .split('[')
    .join('\\[')
    .split(']')
    .join('\\]');

  const parts = escaped.split(/(\r\n|\r|\n)/);
  for (let k = 0; k < parts.length; k += 2) {
    parts[k] = escapeLineLeading(parts[k]!);
  }
  return parts.join('');
}

function escapeLineLeading(line: string): string {
  let ws = 0;
  while (ws < line.length && (line[ws] === ' ' || line[ws] === '\t')) {
    ws += 1;
  }
  if (ws >= line.length) return line;
  const ch = line[ws]!;
  if (LINE_LEADING_MD_ACTIVES.has(ch) || (ch === ':' && line[ws + 1] === '-')) {
    return `${line.slice(0, ws)}\\${line.slice(ws)}`;
  }
  if (ch >= '0' && ch <= '9') {
    let q = ws;
    while (q < line.length && q - ws < 10 && line[q]! >= '0' && line[q]! <= '9') q += 1;
    if (q - ws <= 9 && q < line.length && (line[q] === '.' || line[q] === ')')) {
      const nxt = line[q + 1];
      if (nxt === undefined || nxt === ' ' || nxt === '\t') {
        return `${line.slice(0, q)}\\${line.slice(q)}`;
      }
    }
  }
  return line;
}
