/**
 * Detector, tokenizer, and `JudgeTransport` interfaces for `inguard/detectors`.
 *
 * Imports leaf domain types strictly from `../_types.js` (zero `core` imports)
 * to preserve an acyclic `core -> detectors` module graph.
 */

import type {
  DetectorError,
  Doc,
  DropReason,
  ErrorCode,
  Finding,
  Lang,
  Unit,
  Window,
} from '../_types.js';

export type { DetectorError, Doc, DropReason, ErrorCode, Finding, Lang, Unit, Window };

/**
 * Closed `ErrorCode` subset a `Tokenizer` may raise.
 */
export type TokenizerErrorCode =
  | 'tokenizer_error'
  | 'tokenizer_timeout'
  | 'sidecar_401'
  | 'sidecar_413'
  | 'sidecar_5xx'
  | 'window_exceeds_max_tokens';

/**
 * Typed error thrown by `Tokenizer` implementations carrying a closed `ErrorCode`.
 *
 * Callers match by `err.name === 'TokenizerError'` / `err.code`, never `instanceof`
 * (the ESM and CJS builds ship distinct classes).
 */
export class TokenizerError extends Error {
  readonly code: TokenizerErrorCode;

  /**
   * Creates a `TokenizerError` with a closed error code.
   *
   * @param code - One of `tokenizer_error`, `tokenizer_timeout`, `sidecar_401`,
   *   `sidecar_413`, `sidecar_5xx`, `window_exceeds_max_tokens`.
   * @param message - Optional human-readable message (defaults to `code`).
   */
  constructor(code: TokenizerErrorCode, message?: string) {
    super(message ?? code);
    this.name = 'TokenizerError';
    this.code = code;
  }
}

export interface TokenCountBatchResult {
  readonly counts: readonly number[];
  readonly specialTokenOverhead: number;
}

export interface TokenChunk {
  readonly text: string;
  readonly charFrom: number;
  readonly charTo: number;
  readonly tokens: number;
}

export interface Tokenizer {
  countTokensBatch(
    texts: readonly string[],
    signal?: AbortSignal,
  ): Promise<TokenCountBatchResult>;
  splitToTokenChunks(
    text: string,
    maxTokens: number,
    overlapTokens: number,
    signal?: AbortSignal,
  ): Promise<readonly TokenChunk[]>;
}

export interface WindowMeta {
  readonly windowIdx: number;
  readonly score?: number;
  readonly latencyMs?: number;
  readonly callId?: string;
  readonly nonceSha256?: string;
}

export interface DetectRetryContext {
  readonly attempt: number;
  readonly reasons: readonly DropReason[];
}

export interface DetectOptions {
  readonly threshold?: number;
  readonly deadlineMs?: number;
  readonly signal?: AbortSignal;
  readonly retry?: DetectRetryContext;
  /** Max consecutive units a judge quote may span (`{{MAX_UNITS}}` of `wi63-v2`); wired by Task 002-14. */
  readonly maxUnits?: number;
}

export interface DetectResult {
  readonly findings: readonly Finding[];
  readonly modelSha256?: string;
  readonly windowMeta?: readonly WindowMeta[];
  readonly errors?: readonly DetectorError[];
}

export interface Detector {
  readonly id: string;
  readonly revision: string;
  readonly maxTokens: number;
  run(ws: readonly Window[], opts?: DetectOptions): Promise<DetectResult>;
}

export interface JudgeRequest {
  readonly purpose: 'guard';
  readonly system: string;
  readonly user: string;
  readonly jsonSchema: Readonly<Record<string, unknown>>;
  readonly deadlineMs: number;
  readonly attempt: number;
  readonly signal?: AbortSignal;
}

export interface JudgeResponse {
  readonly json: unknown;
  readonly callId?: string;
}

export type JudgeTransport = (req: JudgeRequest) => Promise<JudgeResponse>;
