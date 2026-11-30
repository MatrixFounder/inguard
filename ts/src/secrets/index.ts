/**
 * Configurable 19-kind credential redaction, bounded single-pass encoded
 * ingress decoding, and known-value `encodeVariants` package.
 *
 * Ported from `agentic-development/.agent/skills/run-feedback/scripts/feedback_lib/body.py`
 * and `whip-insight/env-test/skills-executor/llm-log.js`:
 * - 19 deduplicated canonical `SecretKind` matchers (zero generic entropy heuristics).
 * - Legacy aliases `openai_key -> sk`, `github_token -> ghp`, `aws_access_key -> akia`.
 * - Synchronous memoized `_redos.checkRegexSafety` on `extraPatterns`/`excludePatterns`
 *   plus schema-aligned `^[a-z0-9._-]{1,64}$` validation on `extraPatterns[].kind`.
 * - Idempotent `_is_masked` dominance check (covering built-in mask tokens and the
 *   active custom placeholder after stripping contextual prefixes) plus O(log P)
 *   placeholder-span containment guard.
 * - Single-pass (`depth = 1`) bounded URL/base64/`base64url` decoding (`maxEncodedTokenLen = 4096`).
 * - Deterministic leftmost-longest overlap resolution `(at ASC, len DESC, priority ASC)`
 *   with transitive partial-overlap merging so active secret tails never leak,
 *   returning Unicode code-point `{kind, at, len}` cuts carrying zero raw secret values.
 */

import { checkRegexSafety } from '../_redos.js';
import type {
  ExtraSecretPattern,
  SecretKind,
  SecretKindAlias,
  SecretKindOrAlias,
} from '../_types.js';
import { CANONICAL_SECRET_KINDS } from '../_types.js';

export type { ExtraSecretPattern, SecretKind, SecretKindAlias, SecretKindOrAlias };
export { CANONICAL_SECRET_KINDS };

export interface SecretOptions {
  readonly kinds?: readonly SecretKindOrAlias[];
  readonly extraPatterns?: readonly ExtraSecretPattern[];
  readonly excludePatterns?: readonly string[];
  readonly placeholder?: string;
  readonly maxEncodedTokenLen?: number;
}

export interface SecretCut {
  readonly kind: string;
  readonly at: number;
  readonly len: number;
}

export interface RedactResult {
  readonly text: string;
  readonly cuts: readonly SecretCut[];
}

interface CompiledMatcher {
  readonly kind: string;
  readonly priority: number;
  readonly regex: RegExp;
  readonly builtIn: boolean;
  readonly postFilter?: (matched: string) => boolean;
  readonly extendPem?: boolean;
}

interface CandidateMatch {
  startUtf16: number;
  endUtf16: number;
  at: number;
  len: number;
  kind: string;
  priority: number;
}

interface SpanUtf16 {
  readonly start: number;
  readonly end: number;
}

interface PercentDecoded {
  readonly text: string;
  readonly srcStartCp: Int32Array;
  readonly srcEndCp: Int32Array;
  readonly fromPercent: Uint8Array;
}

const DEFAULT_PLACEHOLDER = '[удалено: <kind>]';
const DEFAULT_MAX_ENCODED_TOKEN_LEN = 4096;
const PEM_BODY_SCAN_LIMIT = 16384;
const MASK_DOMINANCE = 0.5;
const MIN_VARIANT_CODE_POINTS = 8;

const MIN_BODY_LEN: Readonly<Record<SecretKind, number>> = {
  pem_private_key: 1,
  stripe_live_key: 8,
  stripe_webhook: 16,
  github_pat: 20,
  ghp: 16,
  gitlab_token: 16,
  google_api_key: 35,
  slack_app_token: 8,
  slack_token: 8,
  npm_token: 30,
  sendgrid_key: 33,
  akia: 16,
  sk: 20,
  kst: 8,
  jwt: 20,
  url_credential: 4,
  env_secret: 6,
  bearer_token: 8,
  password_pair: 6,
};

const WS_CODE_POINTS: ReadonlySet<number> = new Set([
  0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x20, 0xa0, 0x1680, 0x2028, 0x2029, 0x202f, 0x205f, 0x3000, 0xfeff,
]);

function isEcmaWs(cp: number): boolean {
  return WS_CODE_POINTS.has(cp) || (cp >= 0x2000 && cp <= 0x200a);
}

const CANONICAL_KIND_SET: ReadonlySet<string> = new Set(CANONICAL_SECRET_KINDS);
const EXTRA_KIND_RE = /^[a-z0-9._-]{1,64}$/;

const ALIAS_MAP: ReadonlyMap<string, SecretKind> = new Map([
  ['openai_key', 'sk'],
  ['github_token', 'ghp'],
  ['aws_access_key', 'akia'],
]);

const HAS_DIGIT_OR_TOKEN_SYMBOL_RE = /[0-9._+/=-]/;
const HAS_PASSWORD_SIGNAL_RE = /[0-9!@#$%^&*_+=./?-]/;
const PEM_END_RE = /-----END (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----/gu;

const MASK_PREFIX_RE =
  /^(?:AKIA|sk-|(?:sk|rk)_live_|whsec_|gh[pousr]_|github_pat_|glpat-|AIza|xox[baprs]-|xapp-|npm_|SG\.|eyJ|kst_|[a-zA-Z][a-zA-Z0-9+.-]{1,15}:\/\/[^ \t\r\n:/@?#]+:|[Bb][Ee][Aa][Rr][Ee][Rr][ \t\u00a0]+|(?:"(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])"|'(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])'|(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь]))[ \t]*[:=][ \t]*|(?:[A-Z][A-Z0-9_]{0,40})?(?:SECRET|TOKEN|PASSWORD|PASSWD|APIKEY|API_KEY|CREDENTIAL|PRIVATE_KEY)[A-Z0-9_]{0,40}[ \t]*=[ \t]*)/u;

// Case-sensitive lowercase regex matched against 1:1 ASCII+Cyrillic lowercased body
// to avoid JS `/i` vs Python `re.IGNORECASE` Unicode divergences (e.g. U+0130/U+0131).
const MASKED_TOKEN_RE =
  /\[?(?:redacted|masked|placeholder|example|your(?:[_-][a-z]+)*|x{4,}|\*{4,}|\.{3}|…)\]?/gu;

const URL_ENCODED_TOKEN_RE = /[^ \t\r\n"'<>()[\]{},;&?]+/gu;
const HAS_PERCENT_HEX_RE = /%[0-9A-Fa-f]{2}/u;
const B64_TOKEN_RE = /(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{12,}={0,2}(?![A-Za-z0-9+/_=-])/gu;
const B64_HAS_STD_RE = /[+/]/;
const B64_HAS_URL_RE = /[-_]/;

const UTF8_FATAL_DECODER = new TextDecoder('utf-8', { fatal: true });

interface BuiltInSpec {
  readonly kind: SecretKind;
  readonly priority: number;
  readonly pattern: string;
  readonly postFilter?: (matched: string) => boolean;
  readonly extendPem?: boolean;
}

const BUILTIN_SPECS: readonly BuiltInSpec[] = [
  {
    kind: 'pem_private_key',
    priority: 0,
    pattern: '-----BEGIN (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----',
    extendPem: true,
  },
  {
    kind: 'stripe_live_key',
    priority: 1,
    pattern: '(?<![A-Za-z0-9_])(?:sk|rk)_live_[A-Za-z0-9]{8,}',
  },
  {
    kind: 'stripe_webhook',
    priority: 2,
    pattern: '(?<![A-Za-z0-9_])whsec_[A-Za-z0-9]{16,}',
  },
  {
    kind: 'github_pat',
    priority: 3,
    pattern: '(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}',
  },
  {
    kind: 'ghp',
    priority: 4,
    pattern: '(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{16,}',
  },
  {
    kind: 'gitlab_token',
    priority: 5,
    pattern: '(?<![A-Za-z0-9_])glpat-[A-Za-z0-9_-]{16,}',
  },
  {
    kind: 'google_api_key',
    priority: 6,
    pattern: '(?<![A-Za-z0-9_])AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_])',
  },
  {
    kind: 'slack_app_token',
    priority: 7,
    pattern: '(?<![A-Za-z0-9_])xapp-[A-Za-z0-9-]{8,}',
  },
  {
    kind: 'slack_token',
    priority: 8,
    pattern: '(?<![A-Za-z0-9_])xox[baprs]-[A-Za-z0-9-]{8,}',
  },
  {
    kind: 'npm_token',
    priority: 9,
    pattern: '(?<![A-Za-z0-9_])npm_[A-Za-z0-9]{30,}',
  },
  {
    kind: 'sendgrid_key',
    priority: 10,
    pattern: '(?<![A-Za-z0-9_])SG\\.[A-Za-z0-9_-]{16,}\\.[A-Za-z0-9_-]{16,}',
  },
  {
    kind: 'akia',
    priority: 11,
    pattern: '(?<![A-Za-z0-9_])AKIA[0-9A-Z]{16}(?![A-Za-z0-9_])',
  },
  {
    kind: 'sk',
    priority: 12,
    pattern: '(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}',
    // `sk-learn-models`, `sk-1234-5678-90`: a key body has >= 20 chars with a digit and a letter
    postFilter: (matched: string): boolean => /[0-9]/.test(matched) && /[A-Za-z]/.test(matched.slice(3)),
  },
  {
    kind: 'kst',
    priority: 13,
    pattern: '(?<![A-Za-z0-9_])kst_[A-Za-z0-9_-]{8,}',
  },
  {
    kind: 'jwt',
    priority: 14,
    pattern:
      '(?<![A-Za-z0-9_])eyJ[A-Za-z0-9_-]{8,}\\.eyJ[A-Za-z0-9_-]{8,}(?:\\.[A-Za-z0-9_-]{8,})?',
  },
  {
    kind: 'url_credential',
    priority: 15,
    pattern:
      '(?<![A-Za-z0-9_])[a-zA-Z][a-zA-Z0-9+.-]{1,15}://[^ \\t\\r\\n:/@?#]+:[^ \\t\\r\\n:/?#]{4,}@',
  },
  {
    kind: 'env_secret',
    priority: 16,
    pattern:
      '(?<![A-Za-z0-9_])(?:[A-Z][A-Z0-9_]{0,40})?(?:SECRET|TOKEN|PASSWORD|PASSWD|APIKEY|API_KEY|CREDENTIAL|PRIVATE_KEY)[A-Z0-9_]{0,40}[ \\t]*=[ \\t]*(?:"[A-Za-z0-9+/=_-]{20,}"|\'[A-Za-z0-9+/=_-]{20,}\'|[A-Za-z0-9+/=_-]{20,}|[^ \\t\\r\\n,;\'"()\\[\\]{}]{6,127})',
    postFilter: (matched: string): boolean => {
      const eq = matched.indexOf('=');
      if (eq < 0) return false;
      const name = matched.slice(0, eq);
      let val = matched.slice(eq + 1).trim();
      if (
        val.length >= 2 &&
        ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'")))
      ) {
        val = val.slice(1, -1);
      }
      if (/^[A-Za-z0-9+/=_-]{20,}$/.test(val)) return true;
      if (!/PASSWORD|PASSWD/.test(name) || val.length < 6) return false;
      for (let i = 0; i < val.length; i += 1) {
        const c = val.charCodeAt(i);
        if (c < 0x21 || c > 0x7e) return false;
      }
      return HAS_PASSWORD_SIGNAL_RE.test(val);
    },
  },
  {
    kind: 'bearer_token',
    priority: 17,
    pattern: '(?<![A-Za-z0-9_])[Bb][Ee][Aa][Rr][Ee][Rr][ \\t\\u00a0]+[A-Za-z0-9._+/=-]{7,}[A-Za-z0-9_+/=-]',
    postFilter: (matched: string): boolean => {
      const token = matched.slice(6).replace(/^[ \t\u00a0]+/, '');
      return HAS_DIGIT_OR_TOKEN_SYMBOL_RE.test(token);
    },
  },
  {
    kind: 'password_pair',
    priority: 18,
    pattern:
      '(?<![A-Za-zА-Яа-яЁё0-9_])(?:"(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])"|\'(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь])\'|(?:[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Пп][Аа][Рр][Оо][Лл][Ьь]))[ \\t]*[:=][ \\t]*(?:"[^" \\t\\r\\n]{6,128}"|\'[^\' \\t\\r\\n]{6,128}\'|[^ \\t\\r\\n,;\'"()\\[\\]{}]{5,127}[^ \\t\\r\\n,;\'"()\\[\\]{}.])',
    postFilter: (matched: string): boolean => {
      const sepIdx = matched.search(/[:=]/);
      if (sepIdx < 0) return false;
      let val = matched.slice(sepIdx + 1).trim();
      if (
        (val.startsWith('"') && val.endsWith('"')) ||
        (val.startsWith("'") && val.endsWith("'"))
      ) {
        val = val.slice(1, -1);
      }
      if (val.length < 6) return false;
      // Intentional zero-FP contract for Russian prose: require ASCII printable
      // password tokens with at least one digit or symbol.
      for (let i = 0; i < val.length; i += 1) {
        const c = val.charCodeAt(i);
        if (c < 0x21 || c > 0x7e) return false;
      }
      return HAS_PASSWORD_SIGNAL_RE.test(val);
    },
  },
];

const BUILTIN_MATCHER_BY_KIND: ReadonlyMap<SecretKind, CompiledMatcher> = new Map(
  BUILTIN_SPECS.map((spec) => [
    spec.kind,
    Object.freeze({
      kind: spec.kind,
      priority: spec.priority,
      regex: new RegExp(spec.pattern, 'gu'),
      builtIn: true,
      ...(spec.postFilter !== undefined ? { postFilter: spec.postFilter } : {}),
      ...(spec.extendPem ? { extendPem: true } : {}),
    }),
  ]),
);

function buildUtf16ToCp(text: string): Int32Array {
  const map = new Int32Array(text.length + 1);
  let cpIdx = 0;
  let u = 0;
  while (u < text.length) {
    map[u] = cpIdx;
    const code = text.charCodeAt(u);
    if (code >= 0xd800 && code <= 0xdbff && u + 1 < text.length) {
      const next = text.charCodeAt(u + 1);
      if (next >= 0xdc00 && next <= 0xdfff) {
        map[u + 1] = cpIdx;
        u += 2;
        cpIdx += 1;
        continue;
      }
    }
    u += 1;
    cpIdx += 1;
  }
  map[text.length] = cpIdx;
  return map;
}

function buildCpToUtf16(text: string, totalCp: number): Int32Array {
  const map = new Int32Array(totalCp + 1);
  let cpIdx = 0;
  let u = 0;
  while (u < text.length) {
    map[cpIdx] = u;
    const code = text.charCodeAt(u);
    if (code >= 0xd800 && code <= 0xdbff && u + 1 < text.length) {
      const next = text.charCodeAt(u + 1);
      if (next >= 0xdc00 && next <= 0xdfff) {
        u += 2;
        cpIdx += 1;
        continue;
      }
    }
    u += 1;
    cpIdx += 1;
  }
  map[cpIdx] = text.length;
  return map;
}

function asciiAndCyrillicLower(text: string): string {
  let out = '';
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    if (c >= 0x41 && c <= 0x5a) {
      out += String.fromCharCode(c + 0x20);
    } else if (c >= 0x0410 && c <= 0x042f) {
      out += String.fromCharCode(c + 0x20);
    } else if (c === 0x0401) {
      out += '\u0451';
    } else {
      out += text.charAt(i);
    }
  }
  return out;
}

function escapeRegexLiteral(literal: string): string {
  return literal.replace(/[\\^$.*+?()[\]{}|]/g, '\\$&');
}

/**
 * Validates a placeholder template (C-7): exactly one `<kind>` and a literal part of
 * at least 3 non-space characters. Throws `RangeError` otherwise.
 */
function validatePlaceholder(template: string): readonly [string, string] {
  const parts = template.split('<kind>');
  if (parts.length !== 2) {
    throw new RangeError('Invalid placeholder: must contain "<kind>" exactly once');
  }
  let literal = 0;
  for (const ch of parts[0]! + parts[1]!) {
    if (!isEcmaWs(ch.codePointAt(0)!)) literal += 1;
  }
  if (literal < 3) {
    throw new RangeError('Invalid placeholder: literal part must hold >= 3 non-space characters');
  }
  return [parts[0]!, parts[1]!];
}

const PLACEHOLDER_KINDS = new WeakMap<RegExp, ReadonlySet<string>>();

/**
 * Builds the placeholder matcher. The `<kind>` slot is matched as `[a-z0-9._-]{1,64}` and
 * the captured name is checked against the canonical/configured kind set in code, so the
 * pattern length is independent of the number and length of configured kinds.
 */
function buildPlaceholderRegex(template: string, kindNames: readonly string[]): RegExp {
  const [prefix, suffix] = validatePlaceholder(template);
  const source = `${escapeRegexLiteral(prefix)}([a-z0-9._-]{1,64})${escapeRegexLiteral(suffix)}`;
  const safety = checkRegexSafety(source);
  if (!safety.ok) {
    throw new RangeError(`Unsafe placeholder matcher: ${safety.reason ?? 'invalid_syntax'}`);
  }
  const re = new RegExp(source, 'gu');
  PLACEHOLDER_KINDS.set(re, new Set(kindNames));
  return re;
}

/** Calls `cb(start, end)` for every placeholder-shaped span whose kind slot is a real kind. */
function forEachPlaceholder(
  text: string,
  re: RegExp,
  cb: (start: number, end: number) => void,
): void {
  const kinds = PLACEHOLDER_KINDS.get(re);
  re.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    if (m[0].length === 0) {
      re.lastIndex += (text.codePointAt(re.lastIndex) ?? 0) > 0xffff ? 2 : 1;
      continue;
    }
    if (kinds !== undefined && kinds.has(m[1]!)) {
      cb(m.index, m.index + m[0].length);
    } else {
      re.lastIndex = m.index + 1;
    }
  }
}

function normalizeSpans(spans: SpanUtf16[]): SpanUtf16[] {
  if (spans.length <= 1) {
    return spans;
  }
  spans.sort((a, b) => (a.start !== b.start ? a.start - b.start : b.end - a.end));
  const out: SpanUtf16[] = [];
  let maxEnd = -1;
  for (const sp of spans) {
    if (sp.end > maxEnd) {
      out.push(sp);
      maxEnd = sp.end;
    }
  }
  return out;
}

function collectPlaceholderSpans(text: string, placeholderRegexes: readonly RegExp[]): SpanUtf16[] {
  const spans: SpanUtf16[] = [];
  for (const re of placeholderRegexes) {
    forEachPlaceholder(text, re, (start, end) => spans.push({ start, end }));
  }
  return normalizeSpans(spans);
}

function buildPlaceholderRegexes(activePlaceholder: string, kindNames: readonly string[]): RegExp[] {
  const out: RegExp[] = [buildPlaceholderRegex(DEFAULT_PLACEHOLDER, kindNames)];
  if (activePlaceholder !== DEFAULT_PLACEHOLDER) {
    out.push(buildPlaceholderRegex(activePlaceholder, kindNames));
  }
  return out;
}

function isContainedInAny(start: number, end: number, spans: readonly SpanUtf16[]): boolean {
  if (spans.length === 0) {
    return false;
  }
  let lo = 0;
  let hi = spans.length - 1;
  let idx = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    if (spans[mid]!.start <= start) {
      idx = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return idx >= 0 && end <= spans[idx]!.end;
}

function isMaskedMatch(
  matchText: string,
  kind: string,
  placeholderRegexes: readonly RegExp[],
): boolean {
  let body = matchText.replace(MASK_PREFIX_RE, '');
  if (kind === 'url_credential' && body.endsWith('@')) {
    body = body.slice(0, -1);
  }
  if (
    body.length >= 2 &&
    ((body.startsWith('"') && body.endsWith('"')) || (body.startsWith("'") && body.endsWith("'")))
  ) {
    body = body.slice(1, -1);
  }

  const bodyMap = buildUtf16ToCp(body);
  const totalCp = bodyMap[body.length]!;
  const minBody = MIN_BODY_LEN[kind as SecretKind] ?? 1;

  const intervals: Array<[number, number]> = [];
  const lowered = asciiAndCyrillicLower(body);

  MASKED_TOKEN_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = MASKED_TOKEN_RE.exec(lowered)) !== null) {
    if (m[0].length === 0) {
      MASKED_TOKEN_RE.lastIndex +=
        (lowered.codePointAt(MASKED_TOKEN_RE.lastIndex) ?? 0) > 0xffff ? 2 : 1;
      continue;
    }
    intervals.push([bodyMap[m.index]!, bodyMap[m.index + m[0].length]!]);
  }

  for (const re of placeholderRegexes) {
    forEachPlaceholder(body, re, (start, end) => intervals.push([bodyMap[start]!, bodyMap[end]!]));
  }

  let covered = 0;
  if (intervals.length > 0) {
    intervals.sort((x, y) => (x[0] !== y[0] ? x[0] - y[0] : x[1] - y[1]));
    let curStart = intervals[0]![0];
    let curEnd = intervals[0]![1];
    for (let i = 1; i < intervals.length; i += 1) {
      const [st, en] = intervals[i]!;
      if (st <= curEnd) {
        if (en > curEnd) curEnd = en;
      } else {
        covered += curEnd - curStart;
        curStart = st;
        curEnd = en;
      }
    }
    covered += curEnd - curStart;
  }

  // Masked only when the unmasked remainder is shorter than the format's minimum body.
  return totalCp - covered < minBody;
}

function matchesAnyExclude(candidate: string, excludes: readonly RegExp[]): boolean {
  for (const re of excludes) {
    re.lastIndex = 0;
    if (re.test(candidate)) {
      return true;
    }
  }
  return false;
}

function resolveActiveKinds(kindsOpt: readonly SecretKindOrAlias[] | undefined): SecretKind[] {
  if (kindsOpt === undefined) {
    return [...CANONICAL_SECRET_KINDS];
  }
  if (!Array.isArray(kindsOpt)) {
    throw new TypeError('Expected kinds to be an array of SecretKind names');
  }
  const seen = new Set<SecretKind>();
  const resolved: SecretKind[] = [];
  for (const rawKind of kindsOpt) {
    if (typeof rawKind !== 'string') {
      throw new TypeError(`Invalid secret kind: ${String(rawKind)}`);
    }
    const mapped = ALIAS_MAP.get(rawKind) ?? rawKind;
    if (!CANONICAL_KIND_SET.has(mapped)) {
      throw new RangeError(`Unknown secret kind: ${rawKind}`);
    }
    const canonical = mapped as SecretKind;
    if (!seen.has(canonical)) {
      seen.add(canonical);
      resolved.push(canonical);
    }
  }
  return resolved;
}

function compileExtraPatterns(extraOpt: readonly ExtraSecretPattern[] | undefined): CompiledMatcher[] {
  if (extraOpt === undefined) {
    return [];
  }
  if (!Array.isArray(extraOpt)) {
    throw new TypeError('Expected extraPatterns to be an array');
  }
  const out: CompiledMatcher[] = [];
  for (let i = 0; i < extraOpt.length; i += 1) {
    const item = extraOpt[i];
    if (
      item === null ||
      item === undefined ||
      typeof item !== 'object' ||
      typeof item.kind !== 'string' ||
      typeof item.pattern !== 'string'
    ) {
      throw new TypeError(`Invalid extraPatterns entry at index ${i}`);
    }
    if (!EXTRA_KIND_RE.test(item.kind)) {
      throw new RangeError(
        `Invalid secret extraPattern kind '${item.kind}': must match ^[a-z0-9._-]{1,64}$`,
      );
    }
    const safety = checkRegexSafety(item.pattern);
    if (!safety.ok) {
      throw new RangeError(
        `Unsafe secret extraPattern for '${item.kind}': ${safety.reason ?? 'invalid_syntax'}`,
      );
    }
    out.push({
      kind: item.kind,
      priority: 100 + i,
      regex: new RegExp(item.pattern, 'gu'),
      builtIn: false,
    });
  }
  return out;
}

function compileExcludePatterns(excludeOpt: readonly string[] | undefined): RegExp[] {
  if (excludeOpt === undefined) {
    return [];
  }
  if (!Array.isArray(excludeOpt)) {
    throw new TypeError('Expected excludePatterns to be an array');
  }
  const out: RegExp[] = [];
  for (let i = 0; i < excludeOpt.length; i += 1) {
    const pattern = excludeOpt[i];
    if (typeof pattern !== 'string') {
      throw new TypeError(`Invalid excludePatterns entry at index ${i}`);
    }
    const safety = checkRegexSafety(pattern);
    if (!safety.ok) {
      throw new RangeError(
        `Unsafe secret excludePattern at index ${i}: ${safety.reason ?? 'invalid_syntax'}`,
      );
    }
    out.push(new RegExp(pattern, 'u'));
  }
  return out;
}

function isB64Char(code: number): boolean {
  return (
    (code >= 0x30 && code <= 0x39) ||
    (code >= 0x41 && code <= 0x5a) ||
    (code >= 0x61 && code <= 0x7a) ||
    code === 0x2b ||
    code === 0x2f ||
    code === 0x3d
  );
}

const PEM_MIN_RUN = 16;

/**
 * Extends a PEM header cut over following base64 runs of >= 16 characters separated by line
 * breaks, literal `\n`/`\r` escapes, spaces, tabs, or indentation (same line included), up
 * to `PEM_BODY_SCAN_LIMIT` code points. Stops at the first shorter run (prose, short words).
 */
function pemBase64BodyEnd(text: string, from: number): number {
  const n = text.length;
  const cap = from + PEM_BODY_SCAN_LIMIT;
  let end = from;
  let pos = from;
  for (;;) {
    let p = pos;
    while (p < n) {
      const c = text.charCodeAt(p);
      if (c === 0x20 || c === 0x09 || c === 0x0a || c === 0x0d) {
        p += 1;
      } else if (c === 0x5c && p + 1 < n && (text.charCodeAt(p + 1) === 0x6e || text.charCodeAt(p + 1) === 0x72)) {
        p += 2;
      } else {
        break;
      }
    }
    let q = p;
    while (q < n && isB64Char(text.charCodeAt(q))) q += 1;
    if (q - p < PEM_MIN_RUN) return end;
    if (q > cap) return cap > p ? cap : end;
    end = q;
    pos = q;
  }
}

function scanPlainMatches(
  text: string,
  utf16ToCp: Int32Array,
  matchers: readonly CompiledMatcher[],
  excludes: readonly RegExp[],
  placeholderSpans: readonly SpanUtf16[],
  placeholderRegexes: readonly RegExp[],
): CandidateMatch[] {
  const candidates: CandidateMatch[] = [];

  for (const matcher of matchers) {
    const re = matcher.regex;
    re.lastIndex = 0;

    // Monotonic O(N) cache for PEM footer lookup across unclosed BEGIN headers
    let noMorePemEnd = false;
    let cachedEndStart = -1;
    let cachedEndEnd = -1;

    let m: RegExpExecArray | null;
    while ((m = re.exec(text)) !== null) {
      if (m[0].length === 0) {
        re.lastIndex += (text.codePointAt(re.lastIndex) ?? 0) > 0xffff ? 2 : 1;
        continue;
      }
      const startUtf16 = m.index;
      let endUtf16 = m.index + m[0].length;
      let matchedText = m[0];

      if (matcher.extendPem && !noMorePemEnd) {
        if (cachedEndStart >= 0 && cachedEndStart < endUtf16) {
          cachedEndStart = -1;
          cachedEndEnd = -1;
        }
        if (cachedEndStart < 0) {
          PEM_END_RE.lastIndex = endUtf16;
          const endMatch = PEM_END_RE.exec(text);
          if (endMatch === null) {
            noMorePemEnd = true;
          } else {
            cachedEndStart = endMatch.index;
            cachedEndEnd = endMatch.index + endMatch[0].length;
          }
        }
        if (
          !noMorePemEnd &&
          cachedEndStart >= endUtf16 &&
          utf16ToCp[cachedEndEnd]! - utf16ToCp[endUtf16]! <= PEM_BODY_SCAN_LIMIT
        ) {
          endUtf16 = cachedEndEnd;
          cachedEndStart = -1;
          cachedEndEnd = -1;
        } else {
          endUtf16 = pemBase64BodyEnd(text, endUtf16);
        }
      } else if (matcher.extendPem) {
        endUtf16 = pemBase64BodyEnd(text, endUtf16);
      }
      if (matcher.extendPem) {
        matchedText = text.slice(startUtf16, endUtf16);
        re.lastIndex = endUtf16;
      }

      if (matcher.postFilter !== undefined && !matcher.postFilter(matchedText)) {
        continue;
      }
      if (isContainedInAny(startUtf16, endUtf16, placeholderSpans)) {
        continue;
      }
      if (matcher.builtIn && isMaskedMatch(matchedText, matcher.kind, placeholderRegexes)) {
        continue;
      }
      if (matchesAnyExclude(matchedText, excludes)) {
        continue;
      }

      const at = utf16ToCp[startUtf16]!;
      const len = utf16ToCp[endUtf16]! - at;
      candidates.push({
        startUtf16,
        endUtf16,
        at,
        len,
        kind: matcher.kind,
        priority: matcher.priority,
      });
    }
  }

  return candidates;
}

function hexVal(code: number): number {
  if (code >= 0x30 && code <= 0x39) return code - 0x30;
  if (code >= 0x41 && code <= 0x46) return code - 0x41 + 10;
  if (code >= 0x61 && code <= 0x66) return code - 0x61 + 10;
  return -1;
}

function pushUtf8Bytes(
  cp: number,
  bytes: number[],
  srcStarts: number[],
  srcEnds: number[],
  fromPct: number[],
  sStart: number,
  sEnd: number,
): void {
  const safeCp = cp >= 0xd800 && cp <= 0xdfff ? 0xfffd : cp;
  if (safeCp <= 0x7f) {
    bytes.push(safeCp);
    srcStarts.push(sStart);
    srcEnds.push(sEnd);
    fromPct.push(0);
  } else if (safeCp <= 0x7ff) {
    bytes.push(0xc0 | (safeCp >> 6), 0x80 | (safeCp & 0x3f));
    srcStarts.push(sStart, sStart);
    srcEnds.push(sEnd, sEnd);
    fromPct.push(0, 0);
  } else if (safeCp <= 0xffff) {
    bytes.push(
      0xe0 | (safeCp >> 12),
      0x80 | ((safeCp >> 6) & 0x3f),
      0x80 | (safeCp & 0x3f),
    );
    srcStarts.push(sStart, sStart, sStart);
    srcEnds.push(sEnd, sEnd, sEnd);
    fromPct.push(0, 0, 0);
  } else {
    bytes.push(
      0xf0 | (safeCp >> 18),
      0x80 | ((safeCp >> 12) & 0x3f),
      0x80 | ((safeCp >> 6) & 0x3f),
      0x80 | (safeCp & 0x3f),
    );
    srcStarts.push(sStart, sStart, sStart, sStart);
    srcEnds.push(sEnd, sEnd, sEnd, sEnd);
    fromPct.push(0, 0, 0, 0);
  }
}

/**
 * Single-pass RFC 3986 percent-decoder returning UTF-8 decoded text plus
 * per-code-point origin spans `[srcStartCp, srcEndCp)` and `%XX` flags.
 * Uses WHATWG maximal-subpart U+FFFD replacement identically to Python.
 */
function percentDecodeWithMap(token: string): PercentDecoded {
  const bytes: number[] = [];
  const bStarts: number[] = [];
  const bEnds: number[] = [];
  const bPct: number[] = [];

  let u = 0;
  let cpIdx = 0;
  while (u < token.length) {
    const c0 = token.charCodeAt(u);
    if (c0 === 0x25 && u + 2 < token.length) {
      const hi = hexVal(token.charCodeAt(u + 1));
      const lo = hexVal(token.charCodeAt(u + 2));
      if (hi >= 0 && lo >= 0) {
        bytes.push((hi << 4) | lo);
        bStarts.push(cpIdx);
        bEnds.push(cpIdx + 3);
        bPct.push(1);
        u += 3;
        cpIdx += 3;
        continue;
      }
    }
    if (c0 >= 0xd800 && c0 <= 0xdbff && u + 1 < token.length) {
      const c1 = token.charCodeAt(u + 1);
      if (c1 >= 0xdc00 && c1 <= 0xdfff) {
        const cp = ((c0 - 0xd800) << 10) + (c1 - 0xdc00) + 0x10000;
        pushUtf8Bytes(cp, bytes, bStarts, bEnds, bPct, cpIdx, cpIdx + 1);
        u += 2;
        cpIdx += 1;
        continue;
      }
    }
    pushUtf8Bytes(c0, bytes, bStarts, bEnds, bPct, cpIdx, cpIdx + 1);
    u += 1;
    cpIdx += 1;
  }

  const outChars: string[] = [];
  const outStarts: number[] = [];
  const outEnds: number[] = [];
  const outPct: number[] = [];

  let i = 0;
  const n = bytes.length;
  while (i < n) {
    const b0 = bytes[i]!;
    let cp = 0xfffd;
    let width = 1;

    if (b0 <= 0x7f) {
      cp = b0;
      width = 1;
    } else if (b0 >= 0xc2 && b0 <= 0xdf) {
      if (i + 1 < n) {
        const b1 = bytes[i + 1]!;
        if ((b1 & 0xc0) === 0x80) {
          cp = ((b0 & 0x1f) << 6) | (b1 & 0x3f);
          width = 2;
        }
      }
    } else if (b0 >= 0xe0 && b0 <= 0xef) {
      const lo1 = b0 === 0xe0 ? 0xa0 : 0x80;
      const hi1 = b0 === 0xed ? 0x9f : 0xbf;
      if (i + 1 < n) {
        const b1 = bytes[i + 1]!;
        if (b1 >= lo1 && b1 <= hi1) {
          if (i + 2 < n && (bytes[i + 2]! & 0xc0) === 0x80) {
            cp = ((b0 & 0x0f) << 12) | ((b1 & 0x3f) << 6) | (bytes[i + 2]! & 0x3f);
            width = 3;
          } else {
            width = 2;
          }
        }
      }
    } else if (b0 >= 0xf0 && b0 <= 0xf4) {
      const lo1 = b0 === 0xf0 ? 0x90 : 0x80;
      const hi1 = b0 === 0xf4 ? 0x8f : 0xbf;
      if (i + 1 < n) {
        const b1 = bytes[i + 1]!;
        if (b1 >= lo1 && b1 <= hi1) {
          if (i + 2 < n && (bytes[i + 2]! & 0xc0) === 0x80) {
            if (i + 3 < n && (bytes[i + 3]! & 0xc0) === 0x80) {
              cp =
                ((b0 & 0x07) << 18) |
                ((b1 & 0x3f) << 12) |
                ((bytes[i + 2]! & 0x3f) << 6) |
                (bytes[i + 3]! & 0x3f);
              width = 4;
            } else {
              width = 3;
            }
          } else {
            width = 2;
          }
        }
      }
    }

    let minStart = bStarts[i]!;
    let maxEnd = bEnds[i]!;
    let pctFlag = bPct[i]!;
    for (let k = i + 1; k < i + width; k += 1) {
      if (bStarts[k]! < minStart) minStart = bStarts[k]!;
      if (bEnds[k]! > maxEnd) maxEnd = bEnds[k]!;
      if (bPct[k]!) pctFlag = 1;
    }

    outChars.push(String.fromCodePoint(cp));
    outStarts.push(minStart);
    outEnds.push(maxEnd);
    outPct.push(pctFlag);
    i += width;
  }

  return {
    text: outChars.join(''),
    srcStartCp: Int32Array.from(outStarts),
    srcEndCp: Int32Array.from(outEnds),
    fromPercent: Uint8Array.from(outPct),
  };
}

function decodeBase64StrictUtf8(token: string): string | null {
  const hasStd = B64_HAS_STD_RE.test(token);
  const hasUrl = B64_HAS_URL_RE.test(token);
  if (hasStd && hasUrl) {
    return null;
  }
  const hasPad = token.endsWith('=');
  if (hasPad && token.length % 4 !== 0) {
    return null;
  }
  const unpadded = token.replace(/=+$/, '');
  if (unpadded.length < 12 || unpadded.length % 4 === 1) {
    return null;
  }
  const padLen = (4 - (unpadded.length % 4)) % 4;
  const stdPadded = unpadded.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat(padLen);
  const rawBytes = Buffer.from(stdPadded, 'base64');
  if (rawBytes.length === 0 || rawBytes.toString('base64') !== stdPadded) {
    return null;
  }
  try {
    return UTF8_FATAL_DECODER.decode(rawBytes);
  } catch {
    return null;
  }
}

function pickHighestPriorityDecodedMatch(
  decoded: string,
  matchers: readonly CompiledMatcher[],
  excludes: readonly RegExp[],
  placeholderRegexes: readonly RegExp[],
): { readonly kind: string; readonly priority: number } | null {
  const decMap = buildUtf16ToCp(decoded);
  const decPlaceholders = collectPlaceholderSpans(decoded, placeholderRegexes);
  const hits = scanPlainMatches(
    decoded,
    decMap,
    matchers,
    excludes,
    decPlaceholders,
    placeholderRegexes,
  );
  if (hits.length === 0) {
    return null;
  }
  hits.sort((a, b) => {
    if (a.priority !== b.priority) return a.priority - b.priority;
    if (a.at !== b.at) return a.at - b.at;
    if (a.len !== b.len) return b.len - a.len;
    return a.kind < b.kind ? -1 : a.kind > b.kind ? 1 : 0;
  });
  const best = hits[0]!;
  return { kind: best.kind, priority: best.priority };
}

function scanEncodedCandidates(
  text: string,
  utf16ToCp: Int32Array,
  cpToUtf16: Int32Array,
  matchers: readonly CompiledMatcher[],
  excludes: readonly RegExp[],
  placeholderSpans: readonly SpanUtf16[],
  placeholderRegexes: readonly RegExp[],
  maxEncodedTokenLen: number,
): CandidateMatch[] {
  if (maxEncodedTokenLen <= 0 || matchers.length === 0) {
    return [];
  }

  const candidates: CandidateMatch[] = [];

  // 1. Single-pass URL-encoded tokens (mapping each decoded hit back to its exact
  //    raw sub-span and requiring at least one `%XX`-originated code point so plain
  //    secrets next to unrelated `%20` path escapes are not over-redacted)
  URL_ENCODED_TOKEN_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = URL_ENCODED_TOKEN_RE.exec(text)) !== null) {
    const tok = m[0];
    if (!HAS_PERCENT_HEX_RE.test(tok)) {
      continue;
    }
    const tokStartUtf16 = m.index;
    const tokEndUtf16 = m.index + tok.length;
    const tokAt = utf16ToCp[tokStartUtf16]!;
    const tokCpLen = utf16ToCp[tokEndUtf16]! - tokAt;
    if (tokCpLen > maxEncodedTokenLen) {
      continue;
    }
    if (isContainedInAny(tokStartUtf16, tokEndUtf16, placeholderSpans)) {
      continue;
    }
    if (matchesAnyExclude(tok, excludes)) {
      continue;
    }

    const decodedInfo = percentDecodeWithMap(tok);
    if (decodedInfo.text === tok) {
      continue;
    }
    const decMap = buildUtf16ToCp(decodedInfo.text);
    const decPlaceholders = collectPlaceholderSpans(decodedInfo.text, placeholderRegexes);
    const hits = scanPlainMatches(
      decodedInfo.text,
      decMap,
      matchers,
      excludes,
      decPlaceholders,
      placeholderRegexes,
    );
    for (const hit of hits) {
      let hasPct = false;
      for (let k = hit.at; k < hit.at + hit.len; k += 1) {
        if (decodedInfo.fromPercent[k]) {
          hasPct = true;
          break;
        }
      }
      if (!hasPct) {
        continue;
      }
      const rawAt = tokAt + decodedInfo.srcStartCp[hit.at]!;
      const rawEnd = tokAt + decodedInfo.srcEndCp[hit.at + hit.len - 1]!;
      const rawStartUtf16 = cpToUtf16[rawAt]!;
      const rawEndUtf16 = cpToUtf16[rawEnd]!;
      if (isContainedInAny(rawStartUtf16, rawEndUtf16, placeholderSpans)) {
        continue;
      }
      if (matchesAnyExclude(text.slice(rawStartUtf16, rawEndUtf16), excludes)) {
        continue;
      }
      candidates.push({
        startUtf16: rawStartUtf16,
        endUtf16: rawEndUtf16,
        at: rawAt,
        len: rawEnd - rawAt,
        kind: hit.kind,
        priority: hit.priority,
      });
    }
  }

  // 2. Single-pass base64 and unpadded base64url tokens (with `/`-segment fallback
  //    for base64url secrets embedded inside URL paths)
  B64_TOKEN_RE.lastIndex = 0;
  while ((m = B64_TOKEN_RE.exec(text)) !== null) {
    const tok = m[0];
    const startUtf16 = m.index;
    const endUtf16 = m.index + tok.length;
    const at = utf16ToCp[startUtf16]!;
    const cpLen = utf16ToCp[endUtf16]! - at;

    let matchedFull = false;
    if (
      cpLen <= maxEncodedTokenLen &&
      !isContainedInAny(startUtf16, endUtf16, placeholderSpans) &&
      !matchesAnyExclude(tok, excludes)
    ) {
      const decoded = decodeBase64StrictUtf8(tok);
      if (decoded !== null && decoded !== tok) {
        const hit = pickHighestPriorityDecodedMatch(
          decoded,
          matchers,
          excludes,
          placeholderRegexes,
        );
        if (hit !== null) {
          candidates.push({
            startUtf16,
            endUtf16,
            at,
            len: cpLen,
            kind: hit.kind,
            priority: hit.priority,
          });
          matchedFull = true;
        }
      }
    }

    if (!matchedFull && tok.includes('/')) {
      let segStart = 0;
      while (segStart < tok.length) {
        const slashIdx = tok.indexOf('/', segStart);
        const segEnd = slashIdx >= 0 ? slashIdx : tok.length;
        const seg = tok.slice(segStart, segEnd);
        if (seg.length >= 12 && seg.length <= maxEncodedTokenLen) {
          const sUtf16 = startUtf16 + segStart;
          const eUtf16 = startUtf16 + segEnd;
          if (
            !isContainedInAny(sUtf16, eUtf16, placeholderSpans) &&
            !matchesAnyExclude(seg, excludes)
          ) {
            const decodedSeg = decodeBase64StrictUtf8(seg);
            if (decodedSeg !== null && decodedSeg !== seg) {
              const hit = pickHighestPriorityDecodedMatch(
                decodedSeg,
                matchers,
                excludes,
                placeholderRegexes,
              );
              if (hit !== null) {
                const segAt = utf16ToCp[sUtf16]!;
                candidates.push({
                  startUtf16: sUtf16,
                  endUtf16: eUtf16,
                  at: segAt,
                  len: utf16ToCp[eUtf16]! - segAt,
                  kind: hit.kind,
                  priority: hit.priority,
                });
              }
            }
          }
        }
        if (slashIdx < 0) break;
        segStart = slashIdx + 1;
      }
    }
  }

  return candidates;
}

function renderPlaceholder(template: string, kind: string): string {
  return template.split('<kind>').join(kind);
}

/**
 * Redacts configured credential formats (plain and bounded single-pass encoded)
 * and returns original-text Unicode code-point cut positions without raw values.
 *
 * @param text - Input text to redact.
 * @param opts - Optional secret kinds, custom patterns, exclusions, and placeholder.
 * @returns Frozen `RedactResult` containing redacted `text` and value-free `cuts`.
 */
export function redactSecrets(text: string, opts?: SecretOptions): RedactResult {
  if (typeof text !== 'string') {
    throw new TypeError(`Expected string for redactSecrets, got ${typeof text}`);
  }
  if (opts !== undefined && (opts === null || typeof opts !== 'object' || Array.isArray(opts))) {
    throw new TypeError('Expected SecretOptions object for opts');
  }

  const placeholder = opts?.placeholder ?? DEFAULT_PLACEHOLDER;
  if (typeof placeholder !== 'string') {
    throw new TypeError('Expected string for placeholder');
  }

  const maxEncodedTokenLen = opts?.maxEncodedTokenLen ?? DEFAULT_MAX_ENCODED_TOKEN_LEN;
  if (
    typeof maxEncodedTokenLen !== 'number' ||
    !Number.isInteger(maxEncodedTokenLen) ||
    maxEncodedTokenLen < 0
  ) {
    throw new RangeError(
      `Expected non-negative integer for maxEncodedTokenLen, got ${String(maxEncodedTokenLen)}`,
    );
  }

  const activeKinds = resolveActiveKinds(opts?.kinds);
  const extraMatchers = compileExtraPatterns(opts?.extraPatterns);
  const excludes = compileExcludePatterns(opts?.excludePatterns);

  const matchers: CompiledMatcher[] = [];
  for (const kind of activeKinds) {
    const m = BUILTIN_MATCHER_BY_KIND.get(kind);
    if (m !== undefined) {
      matchers.push(m);
    }
  }
  for (const em of extraMatchers) {
    matchers.push(em);
  }

  const kindNames = [...CANONICAL_SECRET_KINDS, ...extraMatchers.map((em) => em.kind)];
  const placeholderRegexes = buildPlaceholderRegexes(placeholder, kindNames);

  if (text.length === 0 || matchers.length === 0) {
    return Object.freeze({ text, cuts: Object.freeze([]) });
  }

  const utf16ToCp = buildUtf16ToCp(text);
  const cpToUtf16 = buildCpToUtf16(text, utf16ToCp[text.length]!);
  const placeholderSpans = collectPlaceholderSpans(text, placeholderRegexes);

  const plainCandidates = scanPlainMatches(
    text,
    utf16ToCp,
    matchers,
    excludes,
    placeholderSpans,
    placeholderRegexes,
  );
  const encodedCandidates = scanEncodedCandidates(
    text,
    utf16ToCp,
    cpToUtf16,
    matchers,
    excludes,
    placeholderSpans,
    placeholderRegexes,
    maxEncodedTokenLen,
  );

  const all = plainCandidates.concat(encodedCandidates);
  if (all.length === 0) {
    return Object.freeze({ text, cuts: Object.freeze([]) });
  }

  // Deterministic leftmost-longest resolution: (at ASC, len DESC, priority ASC, kind ASC)
  // Nested spans are dropped; partial overlaps extending past the active end are merged
  // transitively (adopting higher-priority kind) so active secret tails never leak.
  all.sort((a, b) => {
    if (a.at !== b.at) return a.at - b.at;
    if (a.len !== b.len) return b.len - a.len;
    if (a.priority !== b.priority) return a.priority - b.priority;
    return a.kind < b.kind ? -1 : a.kind > b.kind ? 1 : 0;
  });

  const selected: CandidateMatch[] = [];
  for (const cand of all) {
    const prev = selected.length > 0 ? selected[selected.length - 1]! : undefined;
    if (prev === undefined || cand.at >= prev.at + prev.len) {
      selected.push({ ...cand });
    } else {
      const prevEnd = prev.at + prev.len;
      const candEnd = cand.at + cand.len;
      if (candEnd > prevEnd) {
        prev.endUtf16 = cand.endUtf16;
        prev.len = candEnd - prev.at;
        if (
          cand.priority < prev.priority ||
          (cand.priority === prev.priority && cand.kind < prev.kind)
        ) {
          prev.kind = cand.kind;
          prev.priority = cand.priority;
        }
      }
    }
  }

  const outParts: string[] = [];
  const cuts: SecretCut[] = [];
  let lastUtf16 = 0;

  for (const cut of selected) {
    outParts.push(text.slice(lastUtf16, cut.startUtf16));
    outParts.push(renderPlaceholder(placeholder, cut.kind));
    lastUtf16 = cut.endUtf16;
    cuts.push(Object.freeze({ kind: cut.kind, at: cut.at, len: cut.len }));
  }
  outParts.push(text.slice(lastUtf16));

  return Object.freeze({
    text: outParts.join(''),
    cuts: Object.freeze(cuts),
  });
}

function codePointLen(text: string): number {
  return Array.from(text).length;
}

function hasLoneSurrogate(text: string): boolean {
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      const next = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
      if (next >= 0xdc00 && next <= 0xdfff) {
        i += 1;
      } else {
        return true;
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      return true;
    }
  }
  return false;
}

function jsonEscapeBody(text: string): string {
  let out = '';
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    if (code === 0x22) out += '\\"';
    else if (code === 0x5c) out += '\\\\';
    else if (code === 0x08) out += '\\b';
    else if (code === 0x09) out += '\\t';
    else if (code === 0x0a) out += '\\n';
    else if (code === 0x0c) out += '\\f';
    else if (code === 0x0d) out += '\\r';
    else if (code < 0x20) out += `\\u00${code.toString(16).padStart(2, '0')}`;
    else if (code >= 0xd800 && code <= 0xdbff) {
      const next = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
      if (next >= 0xdc00 && next <= 0xdfff) {
        out += text.slice(i, i + 2);
        i += 1;
      } else {
        out += `\\u${code.toString(16).padStart(4, '0')}`;
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      out += `\\u${code.toString(16).padStart(4, '0')}`;
    } else {
      out += text.charAt(i);
    }
  }
  return out;
}

function uEscapeMatch(text: string, predicate: (codeUnit: number) => boolean, upper: boolean): string {
  let out = '';
  for (let i = 0; i < text.length; i += 1) {
    const cu = text.charCodeAt(i);
    if (predicate(cu)) {
      const hex = cu.toString(16).padStart(4, '0');
      out += `\\u${upper ? hex.toUpperCase() : hex}`;
    } else {
      out += text.charAt(i);
    }
  }
  return out;
}

function isNonAsciiAlnum(cu: number): boolean {
  const isDigit = cu >= 0x30 && cu <= 0x39;
  const isUpper = cu >= 0x41 && cu <= 0x5a;
  const isLower = cu >= 0x61 && cu <= 0x7a;
  return !(isDigit || isUpper || isLower);
}

const HTML_ESCAPE_SET: ReadonlySet<number> = new Set([0x2b, 0x3c, 0x3e, 0x26, 0x27, 0x60]);

/**
 * Generates known-value encoding variants (raw, JSON-escaped, URL-encoded,
 * `\u00XX`-escaped, and base64/base64url) for secrets of length `>= 8` code points.
 *
 * Doubles backslashes at most once (`O(n)`) and returns a frozen deduplicated
 * array sorted deterministically by `(codePointLen DESC, utf16 ASC)`.
 *
 * @param knownSecret - Known secret value to expand.
 * @returns Frozen array of variants (`[]` when shorter than 8 code points).
 */
export function encodeVariants(knownSecret: string): readonly string[] {
  if (typeof knownSecret !== 'string') {
    throw new TypeError(`Expected string for encodeVariants, got ${typeof knownSecret}`);
  }
  if (codePointLen(knownSecret) < MIN_VARIANT_CODE_POINTS) {
    return Object.freeze([]);
  }

  const variants = new Set<string>();
  variants.add(knownSecret);

  const jsonBody = jsonEscapeBody(knownSecret);
  variants.add(jsonBody);
  variants.add(jsonBody.split('/').join('\\/'));

  const validUtf8 = !hasLoneSurrogate(knownSecret);
  if (validUtf8) {
    const pct = encodeURIComponent(knownSecret);
    variants.add(pct);
    variants.add(pct.replace(/%[0-9A-F]{2}/g, (m) => m.toLowerCase()));

    const b64 = Buffer.from(knownSecret, 'utf8').toString('base64');
    variants.add(b64);
    variants.add(b64.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''));
    variants.add(b64.replace(/=+$/, ''));
    const secretBytes = Buffer.from(knownSecret, 'utf8');
    for (let k = 0; k < 3; k += 1) {
      const enc = Buffer.concat([Buffer.alloc(k), secretBytes]).toString('base64').replace(/=+$/, '');
      const head = [0, 2, 3][k]!;
      const tail = Math.floor((4 * (k + secretBytes.length)) / 3);
      const aligned = enc.slice(head, tail);
      variants.add(aligned);
      variants.add(aligned.replace(/\+/g, '-').replace(/\//g, '_'));
    }
  }

  const asciiJson = (upper: boolean): string => {
    let out = '';
    for (let i = 0; i < jsonBody.length; i += 1) {
      const cu = jsonBody.charCodeAt(i);
      if (cu > 0x7f) {
        const hex = cu.toString(16).padStart(4, '0');
        out += `\\u${upper ? hex.toUpperCase() : hex}`;
      } else {
        out += jsonBody.charAt(i);
      }
    }
    return out;
  };
  variants.add(asciiJson(false));
  variants.add(asciiJson(true));

  // \u00XX escapes (all non-alnum, HTML-safe subset, slash-only) in both hex cases
  variants.add(uEscapeMatch(knownSecret, isNonAsciiAlnum, false));
  variants.add(uEscapeMatch(knownSecret, isNonAsciiAlnum, true));
  variants.add(uEscapeMatch(knownSecret, (cu) => HTML_ESCAPE_SET.has(cu), false));
  variants.add(uEscapeMatch(knownSecret, (cu) => HTML_ESCAPE_SET.has(cu), true));
  variants.add(knownSecret.split('/').join('\\u002f'));
  variants.add(knownSecret.split('/').join('\\u002F'));

  // Single-pass backslash doubling (O(n), never exponential)
  for (const form of [...variants]) {
    if (form.includes('\\')) {
      variants.add(form.split('\\').join('\\\\'));
    }
  }

  const sorted = [...variants]
    .filter((v) => codePointLen(v) >= MIN_VARIANT_CODE_POINTS)
    .sort((a, b) => {
      const lenDiff = codePointLen(b) - codePointLen(a);
      if (lenDiff !== 0) return lenDiff;
      return a < b ? -1 : a > b ? 1 : 0;
    });

  return Object.freeze(sorted);
}
