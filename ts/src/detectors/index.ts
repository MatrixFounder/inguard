/**
 * Public `inguard/detectors` subpath barrel.
 *
 * Re-exports windowing, tokenizers, HTTP classifier, LLM judge, `detect`, and
 * all detector interfaces without importing `core`.
 */

export type {
  DetectOptions,
  DetectResult,
  DetectRetryContext,
  Detector,
  DetectorError,
  Doc,
  DropReason,
  ErrorCode,
  Finding,
  JudgeRequest,
  JudgeResponse,
  JudgeTransport,
  Lang,
  TokenChunk,
  TokenCountBatchResult,
  Tokenizer,
  TokenizerErrorCode,
  Unit,
  Window,
  WindowMeta,
} from './types.js';
export { TokenizerError } from './types.js';

export type {
  HttpDetectorOptions,
  SidecarTokenizerOptions,
  WindowsOptions,
} from './http.js';
export { httpDetector, offlineTokenizer, sidecarTokenizer, windows } from './http.js';

export type { LlmJudgeOptions } from './judge.js';
export { detect, llmJudge } from './judge.js';
