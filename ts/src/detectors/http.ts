/**
 * Token-bounded windowing, offline/sidecar tokenizers, and the HTTP classifier client.
 *
 * `windows` packs `"\n"`-joined units up to `maxTokens` with strict forward progress, splits
 * giant units through `Tokenizer.splitToTokenChunks` (reserving `specialTokenOverhead`, cutting
 * only at code-point boundaries) and recounts every assembled window. The HTTP clients allow only
 * `http:`/`https:`, reject URLs with userinfo at construction (rule C-10 S3), block redirects, and treat every non-`200` as an error.
 * Imports nothing from `core`.
 */

import { URL_BAD_CHARS, classifyDetectorUrl } from '../_loopback.js';
import { validateSchema } from '../_schemas.js';
import {
  checkExpectedModelSha256,
  checkMaxBatch,
  checkMaxBodyBytes,
  checkMaxTokens,
  checkModel,
  checkRevision,
  checkTimeoutMs,
} from './_options.js';
import { TokenizerError } from './types.js';
import type {
  DetectOptions,
  DetectResult,
  Detector,
  DetectorError,
  Doc,
  ErrorCode,
  Finding,
  TokenChunk,
  TokenCountBatchResult,
  Tokenizer,
  TokenizerErrorCode,
  Window,
  WindowMeta,
} from './types.js';

export interface WindowsOptions {
  readonly tokenizer: Tokenizer;
  readonly maxTokens: number;
  readonly overlapTokens: number;
  readonly signal?: AbortSignal;
}

export interface SidecarTokenizerOptions {
  readonly url: string;
  /** Request timeout in milliseconds: a positive integer of at most `2^31 - 1`; `undefined` means the default `5000`, `null` is rejected (rule C-11). */
  readonly timeoutMs?: number;
  readonly authToken?: string;
  readonly maxBatch?: number;
  readonly maxBodyBytes?: number;
  /** Opt-in for a remote `http:` URL (rule C-10); only the boolean `true` waives it, any non-boolean value other than `undefined`/`null` is a `TypeError`. */
  readonly allowInsecureHttp?: boolean;
  /** Expected 64-lowercase-hex model digest (rule C-10); a response with another `model_sha256` is an error. */
  readonly expectedModelSha256?: string;
}

export interface HttpDetectorOptions extends SidecarTokenizerOptions {
  readonly model: string;
  readonly revision?: string;
  readonly maxTokens?: number;
}

const DEFAULT_TIMEOUT_MS = 5000;
const DEFAULT_TOKENIZE_BATCH = 256;
const DEFAULT_SCORE_BATCH = 128;
const DEFAULT_MAX_TOKENS = 1024;
const OFFLINE_OVERHEAD = 2;
const MAX_SHRINK_ITERATIONS = 256;
const DEFAULT_MAX_BODY_BYTES = 2_000_000;
const BODY_SLACK = 64;
const RECOUNT_SLICE = 32;

type Offset = readonly [number, number];

// ---------------------------------------------------------------------------
// Code-point helpers
// ---------------------------------------------------------------------------

interface CpText {
  readonly length: number;
  slice(from: number, to: number): string;
}

/** Maps code-point indices of `text` to UTF-16 slices (lone surrogates count as one code point). */
function cpText(text: string): CpText {
  const starts: number[] = [];
  for (let i = 0; i < text.length; ) {
    starts.push(i);
    i += (text.codePointAt(i) as number) > 0xffff ? 2 : 1;
  }
  starts.push(text.length);
  return {
    length: starts.length - 1,
    slice: (from, to) => text.slice(starts[from], starts[to]),
  };
}

// ---------------------------------------------------------------------------
// Token chunking from content-token offsets
// ---------------------------------------------------------------------------

/**
 * Splits `text` into chunks of at most `maxTokens` content tokens with `overlapTokens` overlap.
 *
 * Tokens whose code-point offsets overlap (byte-level BPE: one emoji -> several tokens with the
 * same `[cp, cp+1]`) are merged into indivisible atoms, so cuts land only on code-point
 * boundaries. Chunks tile the text (gap characters belong to the preceding chunk), never drop
 * characters, duplicate only through the intended overlap, and start/end strictly after the
 * previous chunk. An atom larger than `maxTokens` forms its own oversized chunk.
 */
function chunkByOffsets(
  text: string,
  offsets: readonly Offset[],
  maxTokens: number,
  overlapTokens: number,
): TokenChunk[] {
  const ct = cpText(text);
  const length = ct.length;
  if (length === 0) {
    return [];
  }
  if (!Number.isInteger(maxTokens) || maxTokens < 1) {
    throw new TokenizerError('tokenizer_error', 'maxTokens must be a positive integer');
  }
  if (!Number.isInteger(overlapTokens) || overlapTokens < 0) {
    throw new TokenizerError('tokenizer_error', 'overlapTokens must be a non-negative integer');
  }
  const budget = maxTokens;
  const overlap = Math.min(overlapTokens, budget - 1);

  const from: number[] = [];
  const to: number[] = [];
  const count: number[] = [];
  let pending = 0;
  for (const [f, t] of offsets) {
    const j = from.length - 1;
    if (j >= 0 && (f < (to[j] as number) || t <= f)) {
      from[j] = Math.min(from[j] as number, f);
      to[j] = Math.max(to[j] as number, t);
      count[j] = (count[j] as number) + 1;
    } else if (t <= f) {
      pending += 1;
    } else {
      from.push(f);
      to.push(t);
      count.push(1 + pending);
      pending = 0;
    }
  }
  const atoms = from.length;
  if (atoms === 0) {
    return [{ text, charFrom: 0, charTo: length, tokens: offsets.length }];
  }
  const prefix: number[] = [0];
  for (let k = 0; k < atoms; k += 1) {
    prefix.push((prefix[k] as number) + (count[k] as number));
  }
  const sum = (a: number, b: number): number => (prefix[b + 1] as number) - (prefix[a] as number);

  const chunks: TokenChunk[] = [];
  let p = 0;
  for (;;) {
    let q = p;
    while (q + 1 < atoms && sum(p, q + 1) <= budget) {
      q += 1;
    }
    const charFrom = chunks.length === 0 ? 0 : (from[p] as number);
    const charTo = q === atoms - 1 ? length : (from[q + 1] as number);
    chunks.push({
      text: ct.slice(charFrom, charTo),
      charFrom,
      charTo,
      tokens: sum(p, q),
    });
    if (q === atoms - 1) {
      return chunks;
    }
    let next = q + 1;
    for (let c = p + 1; c <= q; c += 1) {
      if (sum(c, q) <= overlap && sum(c, q + 1) <= budget) {
        next = c;
        break;
      }
    }
    p = next;
  }
}

// ---------------------------------------------------------------------------
// Offline tokenizer
// ---------------------------------------------------------------------------

// Static code-point range tables shared verbatim with the Python implementation (no Unicode
// property lookups, so classes are identical across Unicode versions).
const WORD_RANGES: readonly (readonly [number, number])[] = [
  [0x30, 0x39], [0x41, 0x5a], [0x5f, 0x5f], [0x61, 0x7a], [0xaa, 0xaa], [0xb5, 0xb5],
  [0xba, 0xba], [0xc0, 0xd6], [0xd8, 0xf6], [0xf8, 0x2c1], [0x300, 0x36f], [0x370, 0x3ff],
  [0x400, 0x52f], [0x531, 0x556], [0x561, 0x587], [0x5d0, 0x5ea], [0x620, 0x64a],
  [0x64b, 0x669], [0x671, 0x6d3], [0x900, 0x97f], [0xe01, 0xe3a], [0xe40, 0xe4e],
  [0x1e00, 0x1fff], [0x3041, 0x3096], [0x30a1, 0x30fa], [0x3400, 0x4dbf], [0x4e00, 0x9fff],
  [0xac00, 0xd7a3], [0xff10, 0xff19], [0xff21, 0xff3a], [0xff41, 0xff5a],
];
const SPACE_RANGES: readonly (readonly [number, number])[] = [
  [0x09, 0x0d], [0x20, 0x20], [0xa0, 0xa0], [0x1680, 0x1680], [0x2000, 0x200a],
  [0x2028, 0x2029], [0x202f, 0x202f], [0x205f, 0x205f], [0x3000, 0x3000],
];

function inRanges(cp: number, ranges: readonly (readonly [number, number])[]): boolean {
  let lo = 0;
  let hi = ranges.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const [from, to] = ranges[mid] as readonly [number, number];
    if (cp < from) hi = mid - 1;
    else if (cp > to) lo = mid + 1;
    else return true;
  }
  return false;
}

/** Word-character runs plus one token per other non-space code point; code-point offsets. */
function offlineOffsets(text: string): Offset[] {
  const out: Offset[] = [];
  let cp = 0;
  let start = -1;
  for (const ch of text) {
    const code = ch.codePointAt(0) as number;
    if (inRanges(code, WORD_RANGES)) {
      if (start < 0) {
        start = cp;
      }
    } else {
      if (start >= 0) {
        out.push([start, cp]);
        start = -1;
      }
      if (!inRanges(code, SPACE_RANGES)) {
        out.push([cp, cp + 1]);
      }
    }
    cp += 1;
  }
  if (start >= 0) {
    out.push([start, cp]);
  }
  return out;
}

/**
 * Creates a deterministic offline Unicode-word `Tokenizer` for tests and golden corpora.
 *
 * Tokens are maximal runs of word characters plus one token per other non-space code point;
 * word and space classes come from a static range table identical to the Python
 * implementation. `specialTokenOverhead` is `2`; `splitToTokenChunks` budgets content tokens.
 *
 * @returns Deterministic `Tokenizer` with no I/O.
 */
export function offlineTokenizer(): Tokenizer {
  return {
    async countTokensBatch(
      texts: readonly string[],
      signal?: AbortSignal,
    ): Promise<TokenCountBatchResult> {
      void signal;
      return {
        counts: texts.map((t) => offlineOffsets(t).length + OFFLINE_OVERHEAD),
        specialTokenOverhead: OFFLINE_OVERHEAD,
      };
    },
    async splitToTokenChunks(
      text: string,
      maxTokens: number,
      overlapTokens: number,
      signal?: AbortSignal,
    ): Promise<readonly TokenChunk[]> {
      void signal;
      return chunkByOffsets(text, offlineOffsets(text), maxTokens, overlapTokens);
    },
  };
}

// ---------------------------------------------------------------------------
// HTTP plumbing (shared by sidecarTokenizer and httpDetector)
// ---------------------------------------------------------------------------

const URL_RE = /^(https?):\/\/(?:[^/?#\\@]*@)?([^/?#\\@]+)(?:[/?#].*)?$/is;
const B64TOKEN_RE = /^[A-Za-z0-9\-._~+/]+=*$/;

/**
 * Returns the endpoint URL (userinfo/query/hash stripped) or `null` for unsafe/invalid URLs:
 * non-http(s), backslashes, whitespace/control characters, an empty host, or a leftover `@`.
 */
function resolveEndpoint(base: unknown, path: string): string | null {
  if (typeof base !== 'string' || URL_BAD_CHARS.test(base) || base.includes('\\') || !URL_RE.test(base)) {
    return null;
  }
  let u: URL;
  try {
    u = new URL(base);
  } catch {
    return null;
  }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') {
    return null;
  }
  u.username = '';
  u.password = '';
  u.search = '';
  u.hash = '';
  u.pathname = u.pathname.replace(/\/+$/, '') + path;
  return u.toString();
}

/**
 * Construction-time URL rule (C-10): a static defect, or a remote `http:` URL without the opt-in
 * `true`, throws `TypeError`. Returns the per-call endpoint, which therefore is never `null`.
 */
function checkClientUrl(url: unknown, allowInsecureHttp: unknown, path: string): string {
  if (typeof url !== 'string' || classifyDetectorUrl(url, { allowInsecureHttp }) === 'rejected') {
    throw new TypeError('url is not an allowed detector URL (rule C-10)');
  }
  const endpoint = resolveEndpoint(url, path);
  if (endpoint === null) {
    throw new TypeError('url is not an allowed detector URL (rule C-10)');
  }
  return endpoint;
}

/** An absent (`undefined`) option takes `fallback`; any other value must pass `check` (rule C-11). */
function optionOr(value: unknown, check: (v: unknown) => void, fallback: number): number {
  if (value === undefined) {
    return fallback;
  }
  check(value);
  return value as number;
}

function checkAuthToken(token: unknown): string | undefined {
  if (token === undefined || token === null || token === '') {
    return undefined;
  }
  if (typeof token !== 'string' || !B64TOKEN_RE.test(token)) {
    throw new TypeError('authToken must match RFC 6750 b64token');
  }
  return token;
}

type HttpFailure =
  | { readonly kind: 'timeout' }
  | { readonly kind: 'network' }
  | { readonly kind: 'body' }
  | { readonly kind: 'status'; readonly status: number; readonly error?: string };

type HttpResult =
  | { readonly ok: true; readonly body: unknown }
  | { readonly ok: false; readonly failure: HttpFailure };

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

function itemSize(text: string): number {
  return Buffer.byteLength(JSON.stringify(text), 'utf8') + 1;
}

/** Index ranges bounded by count and serialized UTF-8 body size; `'oversize'` if one item cannot fit. */
function planBatches(
  items: readonly string[],
  maxBatch: number,
  maxBodyBytes: number,
): [number, number][] | 'oversize' | 'encode' {
  const ranges: [number, number][] = [];
  let start = 0;
  let size = BODY_SLACK;
  for (let i = 0; i < items.length; i += 1) {
    const item = items[i];
    if (typeof item !== 'string') {
      return 'encode';
    }
    const sz = itemSize(item);
    if (BODY_SLACK + sz > maxBodyBytes) {
      return 'oversize';
    }
    if (i > start && (i - start >= maxBatch || size + sz > maxBodyBytes)) {
      ranges.push([start, i]);
      start = i;
      size = BODY_SLACK;
    }
    size += sz;
  }
  if (items.length > 0) {
    ranges.push([start, items.length]);
  }
  return ranges;
}

async function postJson(
  href: string,
  payload: unknown,
  timeoutMs: unknown,
  authToken: string | undefined,
  signal: AbortSignal | undefined,
): Promise<HttpResult> {
  if (typeof timeoutMs !== 'number' || !Number.isFinite(timeoutMs)) {
    return { ok: false, failure: { kind: 'timeout' } };
  }
  let sig: AbortSignal;
  try {
    const timeout = AbortSignal.timeout(Math.min(Math.max(1, Math.floor(timeoutMs)), 2 ** 31 - 1));
    sig = signal ? AbortSignal.any([signal, timeout]) : timeout;
  } catch {
    return { ok: false, failure: { kind: 'timeout' } };
  }
  const headers: Record<string, string> = { 'content-type': 'application/json' };
  if (authToken !== undefined && authToken !== '') {
    headers['authorization'] = `Bearer ${authToken}`;
  }
  try {
    const res = await fetch(href, {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      redirect: 'error',
      signal: sig,
    });
    if (res.status !== 200) {
      let error: string | undefined;
      if (res.status === 400) {
        try {
          const parsed: unknown = JSON.parse(await res.text());
          if (isRecord(parsed) && typeof parsed['error'] === 'string') {
            error = parsed['error'];
          }
        } catch (err) {
          if (sig.aborted) {
            throw err;
          }
        }
      } else {
        await res.body?.cancel().catch(() => undefined);
      }
      return { ok: false, failure: { kind: 'status', status: res.status, ...(error ? { error } : {}) } };
    }
    const text = await res.text();
    try {
      return { ok: true, body: JSON.parse(text) as unknown };
    } catch {
      return { ok: false, failure: { kind: 'body' } };
    }
  } catch {
    return { ok: false, failure: { kind: sig.aborted ? 'timeout' : 'network' } };
  }
}

/** Shared status mapping; `other` is the code for unclassified 4xx / unexpected statuses. */
function mapStatus<C extends ErrorCode>(
  status: number,
  error: string | undefined,
  other: C,
): C | 'sidecar_401' | 'sidecar_413' | 'sidecar_5xx' | 'window_exceeds_max_tokens' {
  if (status === 401) return 'sidecar_401';
  if (status === 413) return 'sidecar_413';
  if (status >= 500) return 'sidecar_5xx';
  if (status === 400 && error === 'window_exceeds_max_tokens') return 'window_exceeds_max_tokens';
  return other;
}

function requireNonNegInt(v: unknown): v is number {
  return typeof v === 'number' && Number.isInteger(v) && v >= 0;
}

// ---------------------------------------------------------------------------
// Sidecar tokenizer
// ---------------------------------------------------------------------------

interface TokenizeCall {
  readonly counts: number[];
  readonly overhead: number;
  readonly offsets?: Offset[][];
}

/**
 * Creates an HTTP `Tokenizer` calling `POST /v1/tokenize` on `inguard.sidecar`.
 *
 * Failures throw `TokenizerError` (`tokenizer_error`, `tokenizer_timeout`, `sidecar_401`,
 * `sidecar_413`, `sidecar_5xx`, `window_exceeds_max_tokens`). A static URL defect, or a remote
 * `http:` URL without `allowInsecureHttp: true`, throws `TypeError` at construction (rule C-10);
 * a response whose `model_sha256` differs from `expectedModelSha256` raises `tokenizer_error`.
 *
 * @param opts - Sidecar URL, optional timeout (positive integer ms up to `2^31 - 1`, default 5000), bearer token, and batch cap (`256`).
 * @returns `Tokenizer` backed by the sidecar.
 * @throws {TypeError} At construction, for a URL rejected by rule C-10, a non-boolean `allowInsecureHttp`
 *   (other than `undefined`/`null`), an `expectedModelSha256` that is not 64 lowercase hex, an
 *   invalid `authToken`, a `timeoutMs` that is not a positive integer of at most `2^31 - 1` (`undefined`
 *   means 5000; `null` is rejected), or a `maxBatch` / `maxBodyBytes` that is not a positive safe integer
 *   (`null` is rejected). `undefined` and `null` mean absent for `authToken`.
 */
export function sidecarTokenizer(opts: SidecarTokenizerOptions): Tokenizer {
  // Read each validated option once; only these locals are used afterwards (a caller object or getter can change later).
  const { url, allowInsecureHttp, expectedModelSha256 } = opts;
  const endpoint: string | null = checkClientUrl(url, allowInsecureHttp, '/v1/tokenize');
  checkExpectedModelSha256(expectedModelSha256);
  const expectedSha = expectedModelSha256 ?? undefined;
  const timeoutOpt = opts.timeoutMs;
  if (timeoutOpt !== undefined) checkTimeoutMs(timeoutOpt);
  const timeoutMs = timeoutOpt ?? DEFAULT_TIMEOUT_MS;
  const maxBatch = optionOr(opts.maxBatch, checkMaxBatch, DEFAULT_TOKENIZE_BATCH);
  const maxBodyBytes = optionOr(opts.maxBodyBytes, checkMaxBodyBytes, DEFAULT_MAX_BODY_BYTES);
  const authToken = checkAuthToken(opts.authToken);

  function plan(texts: readonly string[]): [number, number][] {
    const p = planBatches(texts, maxBatch, maxBodyBytes);
    if (p === 'oversize') {
      throw new TokenizerError('sidecar_413', 'text exceeds maxBodyBytes');
    }
    if (p === 'encode') {
      throw new TokenizerError('tokenizer_error', 'texts must be strings');
    }
    return p;
  }

  async function call(
    texts: readonly string[],
    wantOffsets: boolean,
    signal: AbortSignal | undefined,
    pin: { sha?: string },
  ): Promise<TokenizeCall> {
    if (endpoint === null) {
      throw new TokenizerError('tokenizer_error', 'sidecar url must be a valid http(s) URL');
    }
    if (signal?.aborted) {
      throw new TokenizerError('tokenizer_timeout');
    }
    const payload = wantOffsets ? { texts, return_offsets: true } : { texts };
    const r = await postJson(endpoint, payload, timeoutMs, authToken, signal);
    if (!r.ok) {
      const f = r.failure;
      if (f.kind === 'timeout') throw new TokenizerError('tokenizer_timeout');
      if (f.kind === 'status') {
        throw new TokenizerError(mapStatus<TokenizerErrorCode>(f.status, f.error, 'tokenizer_error'));
      }
      throw new TokenizerError('tokenizer_error', `sidecar ${f.kind} failure`);
    }
    const bad = (why: string): TokenizerError =>
      new TokenizerError('tokenizer_error', `invalid tokenize response: ${why}`);
    if (!validateSchema('sidecar-score', r.body, 'tokenize_response').ok) {
      throw bad('schema');
    }
    const body = r.body as {
      counts: number[];
      special_token_overhead: number;
      offsets?: number[][][];
      model_sha256: string;
    };
    if (body.counts.length !== texts.length) {
      throw bad('counts length');
    }
    if (expectedSha !== undefined && expectedSha !== body.model_sha256) {
      throw bad('model_sha256 differs from expectedModelSha256');
    }
    if (pin.sha !== undefined && pin.sha !== body.model_sha256) {
      throw bad('model_sha256 changed');
    }
    pin.sha = body.model_sha256;
    const overhead = body.special_token_overhead;
    if (!wantOffsets) {
      return { counts: body.counts, overhead };
    }
    const offsets = body.offsets;
    if (offsets === undefined || offsets.length !== texts.length) {
      throw bad('offsets length');
    }
    for (let i = 0; i < texts.length; i += 1) {
      const per = offsets[i] as number[][];
      if (per.length !== (body.counts[i] as number) - overhead) {
        throw bad('offsets/count mismatch');
      }
      const len = cpText(texts[i] as string).length;
      for (const pair of per) {
        const [f, t] = pair as [number, number];
        if (!requireNonNegInt(f) || !requireNonNegInt(t) || f > t || t > len) {
          throw bad('offset out of range');
        }
      }
    }
    return { counts: body.counts, overhead, offsets: offsets as unknown as Offset[][] };
  }

  return {
    async countTokensBatch(
      texts: readonly string[],
      signal?: AbortSignal,
    ): Promise<TokenCountBatchResult> {
      const counts: number[] = [];
      let overhead: number | undefined;
      const ranges = plan(texts);
      if (ranges.length === 0) {
        ranges.push([0, 0]); // learn the overhead only
      }
      const pin: { sha?: string } = {};
      for (const [lo, hi] of ranges) {
        const batch = texts.length === 0 ? [''] : texts.slice(lo, hi);
        const res = await call(batch, false, signal, pin);
        if (overhead !== undefined && overhead !== res.overhead) {
          throw new TokenizerError('tokenizer_error', 'special_token_overhead changed');
        }
        overhead = res.overhead;
        if (texts.length > 0) {
          counts.push(...res.counts);
        }
      }
      return { counts, specialTokenOverhead: overhead as number };
    },
    async splitToTokenChunks(
      text: string,
      maxTokens: number,
      overlapTokens: number,
      signal?: AbortSignal,
    ): Promise<readonly TokenChunk[]> {
      if (!Number.isInteger(maxTokens) || maxTokens < 1) {
        throw new TokenizerError('tokenizer_error', 'maxTokens must be a positive integer');
      }
      plan([text]);
      const res = await call([text], true, signal, {});
      return chunkByOffsets(text, (res.offsets as Offset[][])[0] as Offset[], maxTokens, overlapTokens);
    },
  };
}

// ---------------------------------------------------------------------------
// windows()
// ---------------------------------------------------------------------------

function checkAbort(signal: AbortSignal | undefined): void {
  if (signal?.aborted) {
    throw new TokenizerError('tokenizer_timeout');
  }
}

function isTokenizerError(e: unknown): e is TokenizerError {
  return e instanceof Error && e.name === 'TokenizerError' && typeof (e as TokenizerError).code === 'string';
}

function wrapForeign(e: unknown, signal: AbortSignal | undefined): TokenizerError {
  if (isTokenizerError(e)) {
    return e;
  }
  if (signal?.aborted) {
    return new TokenizerError('tokenizer_timeout');
  }
  return new TokenizerError('tokenizer_error', `tokenizer failed: ${e instanceof Error ? e.name : typeof e}`);
}

async function countChecked(
  tokenizer: Tokenizer,
  texts: readonly string[],
  signal: AbortSignal | undefined,
): Promise<{ counts: readonly number[]; overhead: number }> {
  checkAbort(signal);
  let res: TokenCountBatchResult;
  try {
    res = await tokenizer.countTokensBatch(texts, signal);
  } catch (e) {
    throw wrapForeign(e, signal);
  }
  if (
    !res ||
    !Array.isArray(res.counts) ||
    res.counts.length !== texts.length ||
    !res.counts.every(requireNonNegInt) ||
    !requireNonNegInt(res.specialTokenOverhead)
  ) {
    throw new TokenizerError('tokenizer_error', 'tokenizer returned invalid counts');
  }
  return { counts: res.counts, overhead: res.specialTokenOverhead };
}

function validateChunks(text: string, chunks: unknown): asserts chunks is readonly TokenChunk[] {
  const ct = cpText(text);
  const bad = (why: string): TokenizerError =>
    new TokenizerError('tokenizer_error', `invalid token chunks: ${why}`);
  if (!Array.isArray(chunks) || chunks.length === 0) {
    throw bad('empty');
  }
  let prev: TokenChunk | undefined;
  for (const c of chunks as unknown[]) {
    if (!isRecord(c) || typeof c['text'] !== 'string') {
      throw bad('malformed chunk');
    }
    const chunk = c as unknown as TokenChunk;
    if (
      !requireNonNegInt(chunk.charFrom) ||
      !requireNonNegInt(chunk.charTo) ||
      chunk.charFrom >= chunk.charTo ||
      chunk.charTo > ct.length
    ) {
      throw bad('range');
    }
    if (chunk.text !== ct.slice(chunk.charFrom, chunk.charTo)) {
      throw bad('text does not match offsets');
    }
    if (prev === undefined) {
      if (chunk.charFrom !== 0) throw bad('first chunk must start at 0');
    } else if (
      chunk.charFrom <= prev.charFrom ||
      chunk.charFrom > prev.charTo ||
      chunk.charTo <= prev.charTo
    ) {
      throw bad('chunks must advance without gaps');
    }
    prev = chunk;
  }
  if ((prev as TokenChunk).charTo !== ct.length) {
    throw bad('last chunk must end at text end');
  }
}

/**
 * Slices a normalized `Doc` into token-bounded `Window[]` with overlap.
 *
 * Units are joined with `"\n"` (speaker omitted). Whole units are packed up to `maxTokens`
 * (counts include special tokens) with strict forward progress; overlap is whole units
 * totalling at most `overlapTokens`, and every window adds at least one unit not covered by the
 * previous one. A unit above `maxTokens` is split alone via `splitToTokenChunks` (budget
 * `maxTokens - specialTokenOverhead`) and is never packed with other units (`unit_from ==
 * unit_to`, `sub_char_from`/`sub_char_to` set). Every assembled window is recounted (in bounded
 * slices) with special tokens; on growth beyond `maxTokens` the window shrinks by one unit
 * (giant chunks: by the observed excess, at least one token, bounded at 256 iterations) and is
 * recounted.
 *
 * @param doc - Normalized input document.
 * @param opts - Tokenizer, `maxTokens`, `overlapTokens`, and optional `AbortSignal`.
 * @returns Windows ordered by `idx`, each with `token_count <= maxTokens`.
 * @throws {TokenizerError} Only: tokenizer failure, abort (`tokenizer_timeout`), foreign tokenizer
 *   errors and invalid chunks/options (`tokenizer_error`).
 */
export async function windows(doc: Doc, opts: WindowsOptions): Promise<readonly Window[]> {
  try {
    return await windowsImpl(doc, opts);
  } catch (e) {
    throw wrapForeign(e, opts?.signal);
  }
}

async function windowsImpl(doc: Doc, opts: WindowsOptions): Promise<readonly Window[]> {
  const { tokenizer, signal } = opts;
  const maxTokens = opts.maxTokens;
  const overlap = opts.overlapTokens;
  if (!Number.isInteger(maxTokens) || maxTokens < 1) {
    throw new TokenizerError('tokenizer_error', 'maxTokens must be a positive integer');
  }
  if (!Number.isInteger(overlap) || overlap < 0) {
    throw new TokenizerError('tokenizer_error', 'overlapTokens must be a non-negative integer');
  }
  const units = doc.units;
  const n = units.length;
  if (n === 0) {
    return [];
  }

  const first = await countChecked(
    tokenizer,
    units.map((u) => u.text),
    signal,
  );
  const overhead = first.overhead;
  const giant = first.counts.map((c) => c > maxTokens);
  const prefix: number[] = [0];
  for (let i = 0; i < n; i += 1) {
    prefix.push((prefix[i] as number) + Math.max(0, (first.counts[i] as number) - overhead));
  }
  let sepCost = 0; // calibrated extra tokens per "\n" separator (BPE tokenizers)
  const contentSum = (a: number, b: number): number =>
    (prefix[b + 1] as number) - (prefix[a] as number);
  const estimate = (a: number, b: number): number =>
    overhead + contentSum(a, b) + (b - a) * sepCost;

  const out: Window[] = [];
  const push = (w: Omit<Window, 'idx'>): void => {
    out.push({ idx: out.length, ...w });
  };

  const greedyEnd = (s: number, cap: number | undefined): number => {
    const limit = cap === undefined ? n - 1 : Math.min(cap, n - 1);
    let e = s;
    while (e + 1 <= limit && !giant[e + 1] && estimate(s, e + 1) <= maxTokens) {
      e += 1;
    }
    return e;
  };

  const nextStart = (a: number, b: number): number => {
    let s = b + 1;
    if (b + 1 >= n || giant[b + 1]) {
      return s;
    }
    for (let c = a + 1; c <= b; c += 1) {
      if (contentSum(c, b) + (b - c) * sepCost <= overlap && estimate(c, b + 1) <= maxTokens) {
        s = c;
        break;
      }
    }
    return s;
  };

  const splitGiant = async (i: number): Promise<void> => {
    const unit = units[i] as (typeof units)[number];
    let budget = maxTokens - overhead;
    for (let iter = 0; iter < MAX_SHRINK_ITERATIONS; iter += 1) {
      if (budget < 1) {
        throw new TokenizerError('tokenizer_error', 'maxTokens leaves no room for content tokens');
      }
      checkAbort(signal);
      let chunks: readonly TokenChunk[];
      try {
        chunks = await tokenizer.splitToTokenChunks(
          unit.text,
          budget,
          Math.min(overlap, budget - 1),
          signal,
        );
      } catch (e) {
        throw wrapForeign(e, signal);
      }
      validateChunks(unit.text, chunks);
      const recount = await countChecked(
        tokenizer,
        chunks.map((c) => c.text),
        signal,
      );
      const worst = Math.max(...recount.counts);
      if (worst <= maxTokens) {
        chunks.forEach((c, k) => {
          push({
            unit_from: unit.i,
            unit_to: unit.i,
            token_count: recount.counts[k] as number,
            text: c.text,
            sub_char_from: c.charFrom,
            sub_char_to: c.charTo,
          });
        });
        return;
      }
      budget -= Math.max(1, worst - maxTokens);
    }
    throw new TokenizerError('tokenizer_error', 'giant unit split did not converge');
  };

  let pos = 0;
  let lastEnd = -1;
  let forcedEnd: number | undefined;
  let rounds = 0;
  const maxRounds = n * n + 8 * n + 64;
  while (pos < n) {
    rounds += 1;
    if (rounds > maxRounds) {
      throw new TokenizerError('tokenizer_error', 'window packing did not converge');
    }
    if (giant[pos]) {
      await splitGiant(pos);
      lastEnd = pos;
      pos += 1;
      continue;
    }
    const plan: { a: number; b: number; next: number }[] = [];
    let s = pos;
    let cap = forcedEnd;
    forcedEnd = undefined;
    let prevEnd = lastEnd;
    for (;;) {
      let e = greedyEnd(s, cap);
      while (e <= prevEnd && s <= prevEnd) {
        s += 1; // every window must add a new unit: trim the overlap
        e = greedyEnd(s, cap);
      }
      cap = undefined;
      if (e >= n - 1 || giant[e + 1]) {
        plan.push({ a: s, b: e, next: e + 1 });
        break;
      }
      const next = nextStart(s, e);
      plan.push({ a: s, b: e, next });
      prevEnd = e;
      s = next;
      if (plan.length >= RECOUNT_SLICE) {
        break;
      }
    }
    const texts = plan.map((w) =>
      units
        .slice(w.a, w.b + 1)
        .map((u) => u.text)
        .join('\n'),
    );
    const recount = await countChecked(tokenizer, texts, signal);
    for (let k = 0; k < plan.length; k += 1) {
      const { a, b, next } = plan[k] as { a: number; b: number; next: number };
      const count = recount.counts[k] as number;
      if (count <= maxTokens) {
        push({
          unit_from: (units[a] as (typeof units)[number]).i,
          unit_to: (units[b] as (typeof units)[number]).i,
          token_count: count,
          text: texts[k] as string,
        });
        lastEnd = b;
        pos = next;
        continue;
      }
      if (b === a) {
        throw new TokenizerError('tokenizer_error', 'single unit recount exceeds maxTokens');
      }
      const extra = count - (overhead + contentSum(a, b));
      sepCost = Math.max(sepCost, Math.ceil(extra / (b - a)));
      if (b - 1 > lastEnd) {
        pos = a;
        forcedEnd = b - 1;
      } else {
        pos = a + 1; // shrinking from the back would leave no new unit: trim overlap instead
        forcedEnd = b;
      }
      break;
    }
  }
  return out;
}

// ---------------------------------------------------------------------------
// HTTP classifier detector
// ---------------------------------------------------------------------------

function sanitizeId(model: string): string {
  const cleaned = Array.from(String(model).toLowerCase().replace(/[^a-z0-9:._/@-]/gu, '-'))
    .slice(0, 100)
    .join('');
  return `sidecar:${cleaned || 'model'}`;
}

/**
 * Creates an HTTP classifier `Detector` calling `POST /v1/score` on `inguard.sidecar`.
 *
 * `run` never throws: transport problems return closed `ErrorCode` values in `errors`
 * (`sidecar_error`, `sidecar_timeout`, `sidecar_401`, `sidecar_413`, `sidecar_5xx`,
 * `window_exceeds_max_tokens`, `deadline_exceeded`). Results of chunks scored before a failure
 * are kept; scoring stops at the first failing chunk. Batches are bounded by `maxBatch` windows
 * and `maxBodyBytes` of serialized UTF-8; a single window over the byte budget yields
 * `sidecar_413` without a request. A non-finite `deadlineMs` yields
 * `sidecar_timeout`; `deadlineMs <= 0` yields `deadline_exceeded`.
 *
 * @param opts - Sidecar URL, model name, optional timeout (default 5000 ms), bearer token, and batch caps.
 * @returns `Detector` with id `sidecar:<model>`.
 * @throws {TypeError} At construction, for a URL rejected by rule C-10 (static defect, or remote
 *   `http:` without `allowInsecureHttp: true`), a non-boolean `allowInsecureHttp`, an
 *   `expectedModelSha256` that is not 64 lowercase hex, an `authToken` that is not an RFC 6750
 *   `b64token`, a `revision` that is not a 1..128 code-point single-line identifier, a `maxTokens` that
 *   is not a positive safe integer, a `model` that is not a 1..128 code-point single-line identifier (it is
 *   the default `revision` and part of the id), a `timeoutMs` that is not a positive integer of at most
 *   `2^31 - 1` (`undefined` means 5000; `null` is rejected), or a `maxBatch` / `maxBodyBytes` that is not a
 *   positive safe integer. `undefined` and
 *   `null` mean absent for `authToken`, `revision`, `allowInsecureHttp` and `expectedModelSha256`; `null`
 *   `maxTokens` / `timeoutMs` / `maxBatch` / `maxBodyBytes` is rejected (rule C-11). A response
 *   whose `model_sha256` differs from `expectedModelSha256` yields `sidecar_error` and no findings.
 */
export function httpDetector(opts: HttpDetectorOptions): Detector {
  // Read each validated option once; only these locals are used afterwards (a caller object or getter can change later).
  const { url, allowInsecureHttp, expectedModelSha256, model } = opts;
  const endpoint: string | null = checkClientUrl(url, allowInsecureHttp, '/v1/score');
  checkExpectedModelSha256(expectedModelSha256);
  const expectedSha = expectedModelSha256 ?? undefined;
  const timeoutOpt = opts.timeoutMs;
  if (timeoutOpt !== undefined) checkTimeoutMs(timeoutOpt);
  const baseTimeoutMs: number = timeoutOpt ?? DEFAULT_TIMEOUT_MS;
  const maxBatch = optionOr(opts.maxBatch, checkMaxBatch, DEFAULT_SCORE_BATCH);
  const maxBodyBytes = optionOr(opts.maxBodyBytes, checkMaxBodyBytes, DEFAULT_MAX_BODY_BYTES);
  const maxTokensOpt = opts.maxTokens;
  if (maxTokensOpt !== undefined) checkMaxTokens(maxTokensOpt);
  const maxTokens = maxTokensOpt ?? DEFAULT_MAX_TOKENS;
  const revisionOpt = opts.revision;
  if (revisionOpt !== undefined && revisionOpt !== null) checkRevision(revisionOpt);
  const authToken = checkAuthToken(opts.authToken);
  checkModel(model);
  const id = sanitizeId(model);
  return {
    id,
    revision: revisionOpt ?? model,
    maxTokens,
    async run(ws: readonly Window[], runOpts?: DetectOptions): Promise<DetectResult> {
      const findings: Finding[] = [];
      const windowMeta: WindowMeta[] = [];
      let modelSha256: string | undefined;
      const result = (code?: ErrorCode): DetectResult => {
        const errors: DetectorError[] = code === undefined ? [] : [{ source: id, code }];
        return {
          findings,
          ...(modelSha256 !== undefined ? { modelSha256 } : {}),
          windowMeta,
          errors,
        };
      };
      try {
        if (ws.length === 0) {
          return result();
        }
        if (endpoint === null) {
          return result('sidecar_error');
        }
        const deadline = runOpts?.deadlineMs;
        if (deadline !== undefined) {
          if (typeof deadline === 'number' && deadline <= 0) {
            return result('deadline_exceeded');
          }
          if (typeof deadline !== 'number' || !Number.isFinite(deadline)) {
            return result('sidecar_timeout');
          }
        }
        const threshold = runOpts?.threshold;
        const plan = planBatches(
          ws.map((w) => w.text),
          maxBatch,
          maxBodyBytes,
        );
        if (plan === 'oversize') {
          return result('sidecar_413');
        }
        if (plan === 'encode') {
          return result('sidecar_error');
        }
        const started = Date.now();
        for (const [lo, hi] of plan) {
          let timeoutMs: unknown = baseTimeoutMs;
          if (deadline !== undefined && typeof timeoutMs === 'number' && Number.isFinite(timeoutMs)) {
            const remaining = deadline - (Date.now() - started);
            if (remaining <= 0) {
              return result('deadline_exceeded');
            }
            timeoutMs = Math.min(timeoutMs, remaining);
          }
          const batch = ws.slice(lo, hi);
          const r = await postJson(
            endpoint,
            { windows: batch.map((w) => w.text) },
            timeoutMs,
            authToken,
            runOpts?.signal,
          );
          if (!r.ok) {
            const f = r.failure;
            if (f.kind === 'timeout') return result('sidecar_timeout');
            if (f.kind === 'status') return result(mapStatus<ErrorCode>(f.status, f.error, 'sidecar_error'));
            return result('sidecar_error');
          }
          if (!validateSchema('sidecar-score', r.body, 'score_response').ok) {
            return result('sidecar_error');
          }
          const body = r.body as { scores: number[]; model_sha256: string; latencies_ms: number[] };
          if (expectedSha !== undefined && expectedSha !== body.model_sha256) {
            findings.length = 0;
            windowMeta.length = 0;
            return result('sidecar_error');
          }
          if (
            body.scores.length !== batch.length ||
            body.latencies_ms.length !== batch.length ||
            (modelSha256 !== undefined && modelSha256 !== body.model_sha256)
          ) {
            return result('sidecar_error');
          }
          modelSha256 = body.model_sha256;
          batch.forEach((w, k) => {
            const score = body.scores[k] as number;
            windowMeta.push({ windowIdx: w.idx, score, latencyMs: body.latencies_ms[k] as number });
            if (threshold !== undefined && score >= threshold) {
              findings.push({
                layer: 'L2',
                source: id,
                window_idx: w.idx,
                addressee: 'none',
                target: 'none',
                mode: 'none',
                severity: null,
                score,
                span: null,
              });
            }
          });
        }
        return result();
      } catch {
        return result('sidecar_error');
      }
    },
  };
}
