/**
 * L2 LLM judge detector and generic `detect` runner.
 *
 * `llmJudge` fences every evaluated window per attempt (`label: 'transcript'`,
 * `mode: 'judge'`, fresh nonce), calls the consumer `JudgeTransport`, strips any
 * model-supplied `severity`, validates the strict `inguard.judge_response/1`
 * schema, and maps every failure to a closed always-hold or A1 `ErrorCode`.
 * Severity is never computed here (it stays in `core`; zero `core` imports).
 */

import { checkMaxTokens, checkRevision } from './_options.js';
import { createHash } from 'node:crypto';
import fs from 'node:fs';

import { ERROR_CODES } from '../_types.js';
import { getSchema, validateSchema } from '../_schemas.js';
import { SOURCE_ID_RE as ID_RE, safeSource } from '../_ids.js';
import { resolvePackagePath } from '../_pkgRoot.js';
import { fence, verifyAssetPins } from '../fence/index.js';
import type {
  DetectOptions,
  DetectResult,
  Detector,
  DetectorError,
  DropReason,
  ErrorCode,
  Finding,
  JudgeTransport,
  Lang,
  Window,
  WindowMeta,
} from './types.js';

export interface LlmJudgeOptions {
  readonly transport: JudgeTransport;
  /** Bundled rubric identifier (e.g. `'wi63-v2'`) or literal rubric text. */
  readonly rubric: string;
  readonly lang: Lang;
  readonly id?: string;
  readonly revision?: string;
  readonly maxTokens?: number;
  /** TEST SEAM ONLY: 16+ byte RNG forwarded to `fence`; production code must use the default CSPRNG. */
  readonly rng?: () => Uint8Array;
}

const DEFAULT_DEADLINE_MS = 30_000;
const DEFAULT_MAX_UNITS = 2;
const MAX_UNITS_TOKEN = '{{MAX_UNITS}}';
const MAX_TIMER_MS = 2_147_483_647;
const RUBRIC_ID_RE = /^[a-z0-9][a-z0-9._-]{0,63}$/;
const CALL_ID_RE =
  /^[^\u0000-\u001F\u007F-\u009F\u200B-\u200F\u2028-\u202E\u2066-\u2069\uFEFF\uD800-\uDFFF]{1,128}$/u;
const CUTOFF_GRACE_MS = 250;
const ERROR_CODE_SET: ReadonlySet<string> = new Set(ERROR_CODES);
const KNOWN_DROP_REASONS: readonly DropReason[] = ['no_quote', 'not_found', 'outside_window'];
const TIMEOUT_NAMES: ReadonlySet<string> = new Set(['TimeoutError', 'AbortError']);
const TIMEOUT_CODES: ReadonlySet<string> = new Set([
  'ETIMEDOUT',
  'ABORT_ERR',
  'ERR_CANCELED',
  'judge_timeout',
  'timeout',
]);

const JUDGE_DETECTORS = new WeakSet<object>();

class DeadlineSignal extends Error {
  constructor() {
    super('deadline');
    this.name = 'DeadlineSignal';
  }
}

function isPlainObject(v: unknown): v is Record<string, unknown> {
  if (typeof v !== 'object' || v === null || Array.isArray(v)) return false;
  const proto = Object.getPrototypeOf(v) as unknown;
  return proto === Object.prototype || proto === null;
}

function sha256Hex(s: string): string {
  return createHash('sha256').update(s, 'utf8').digest('hex');
}

function isTimeoutLike(err: unknown): boolean {
  if (err instanceof DeadlineSignal) return true;
  if (typeof err !== 'object' || err === null) return false;
  const e = err as { name?: unknown; code?: unknown };
  return (
    (typeof e.name === 'string' && TIMEOUT_NAMES.has(e.name)) ||
    (typeof e.code === 'string' && TIMEOUT_CODES.has(e.code))
  );
}

/** Classifies a transport failure; a throwing getter or revoked Proxy yields `judge_error`. */
function classifyTransportError(err: unknown): ErrorCode {
  try {
    if (isTimeoutLike(err)) return 'judge_timeout';
    if (typeof err === 'object' && err !== null && (err as { name?: unknown }).name === 'SyntaxError') {
      return 'judge_invalid';
    }
    return 'judge_error';
  } catch {
    return 'judge_error';
  }
}

function monotonicMs(): number {
  return Number(process.hrtime.bigint() / 1_000_000n);
}

/**
 * Awaits `fn` bounded by a deadline and an optional external signal.
 * Rejects with `DeadlineSignal` on deadline/abort; `fn` receives a combined signal.
 */
async function bounded<T>(
  fn: (signal: AbortSignal) => Promise<T>,
  remainingMs: number,
  external?: AbortSignal,
): Promise<T> {
  if (external?.aborted === true || remainingMs <= 0) {
    throw new DeadlineSignal();
  }
  const ctrl = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let onAbort: (() => void) | undefined;
  const stop = new Promise<never>((_, reject) => {
    if (Number.isFinite(remainingMs)) {
      timer = setTimeout(() => {
        ctrl.abort();
        reject(new DeadlineSignal());
      }, Math.min(remainingMs, MAX_TIMER_MS));
    }
    if (external !== undefined) {
      onAbort = () => {
        ctrl.abort();
        reject(new DeadlineSignal());
      };
      external.addEventListener('abort', onAbort, { once: true });
    }
  });
  stop.catch(() => undefined);
  let work: Promise<T>;
  try {
    work = Promise.resolve(fn(ctrl.signal));
  } catch (err) {
    work = Promise.reject(err);
  }
  work.catch(() => undefined);
  try {
    return await Promise.race([work, stop]);
  } finally {
    if (timer !== undefined) clearTimeout(timer);
    if (external !== undefined && onAbort !== undefined) {
      external.removeEventListener('abort', onAbort);
    }
  }
}

function rubricFile(rubric: string, lang: Lang): string {
  return resolvePackagePath('assets', 'rubrics', `${rubric}.${lang}.txt`);
}

function loadRubricText(rubric: string, lang: Lang): string {
  if (RUBRIC_ID_RE.test(rubric)) {
    const file = rubricFile(rubric, lang);
    verifyAssetPins();
    return fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n').trimEnd();
  }
  return rubric;
}

function retryNote(reasons: readonly unknown[], lang: Lang): string {
  const codes = [
    ...new Set(
      reasons.filter((r): r is DropReason => KNOWN_DROP_REASONS.includes(r as DropReason)),
    ),
  ].sort();
  const listed = codes.length > 0 ? codes.join(', ') : 'none';
  if (lang === 'ru') {
    return [
      '',
      'Обратная связь по повторной попытке (доверенный текст, сформирован кодом): часть цитат предыдущего ответа не прошла проверку.',
      `Коды причин отклонения: ${listed}.`,
      'Правила цитат: as_said — точная дословная цитата, скопированная изнутри огороженного блока данных, внутри оцениваемого окна;',
      'не перефразируйте, не переводите и не выдумывайте слова.',
    ].join('\n');
  }
  return [
    '',
    'Retry feedback (trusted, generated by code): the previous answer contained quotes that failed verification.',
    `Drop reason codes: ${listed}.`,
    'Quote rules: set as_said to an exact verbatim quote copied from inside the fenced data block',
    'and located inside the evaluated window; never paraphrase, translate, or invent words.',
  ].join('\n');
}

/** Validates a transport reply; returns cleaned findings or `null` when invalid. */
function validateReply(json: unknown): Record<string, unknown>[] | null {
  if (!isPlainObject(json)) return null;
  const items = json['findings'];
  if (!Array.isArray(items)) return null;
  const cleaned: Record<string, unknown>[] = [];
  for (const item of items) {
    if (!isPlainObject(item)) return null;
    cleaned.push(Object.fromEntries(Object.entries(item).filter(([k]) => k !== 'severity')));
  }
  const keys = Object.keys(json);
  if (keys.length !== 1) return null;
  const verdict = validateSchema('judge-response', { findings: cleaned });
  return verdict.ok ? cleaned : null;
}

/**
 * Creates an L2 LLM judge `Detector` backed by a consumer-supplied `JudgeTransport`.
 *
 * `rubric` matching `^[a-z0-9][a-z0-9._-]{0,63}$` names a bundled pinned rubric
 * (`assets/rubrics/<id>.<lang>.txt`); an id without a bundled file is a construction error.
 * Any other string is literal rubric text. A transport reply is a plain object
 * `{json, callId?}`; `json` may be the parsed object or the model's raw JSON text.
 *
 * @param opts - Consumer transport, rubric identifier/text, language, and optional `id`, `revision`,
 *   `maxTokens`. `undefined` and `null` mean absent for `id`, `revision` and `rng`; `maxTokens: null` is rejected (rule C-11).
 * @returns `Detector` whose `run` fences each window per attempt and validates replies. Per call it reads
 *   `runOpts.maxUnits` once (rule C-12): `undefined` / `null` mean `2`; anything but a `number` that is a
 *   positive safe integer adds `judge_error` and sends no transport call; every `{{MAX_UNITS}}` of the rubric
 *   is replaced by the decimal digits before the text joins the `system` block.
 * @throws {TypeError} On an invalid transport, language, `id`, `revision` (1..128 code points, single-line
 *   identifier), `maxTokens` (positive safe integer), unknown bundled rubric id, or a literal rubric that
 *   holds an unpaired surrogate.
 */
export function llmJudge(opts: LlmJudgeOptions): Detector {
  if (!isPlainObject(opts)) {
    throw new TypeError('llmJudge: opts.transport must be a function');
  }
  // Read each option once (required ones included); only these locals are used afterwards.
  const { transport, rubric, lang, id: idOpt, revision: revisionOpt, maxTokens: maxTokensOpt, rng: rngOpt } = opts;
  if (typeof transport !== 'function') {
    throw new TypeError('llmJudge: opts.transport must be a function');
  }
  if (lang !== 'ru' && lang !== 'en') {
    throw new TypeError(`llmJudge: invalid lang ${String(lang)}`);
  }
  if (typeof rubric !== 'string' || rubric.length === 0) {
    throw new TypeError('llmJudge: rubric must be a non-empty string');
  }
  if (/\p{Surrogate}/u.test(rubric)) {
    throw new TypeError('llmJudge: rubric must not contain an unpaired surrogate');
  }
  const rubricId = RUBRIC_ID_RE.test(rubric) ? rubric : null;
  if (rubricId !== null) {
    let exists = false;
    try {
      exists = fs.existsSync(rubricFile(rubricId, lang));
    } catch {
      exists = false;
    }
    if (!exists) {
      throw new TypeError(`llmJudge: unknown bundled rubric id '${rubricId}' for lang '${lang}'; a rubric matching ^[a-z0-9][a-z0-9._-]{0,63}$ names a bundled rubric, any other string is literal text`);
    }
  }
  if (idOpt !== undefined && idOpt !== null && (typeof idOpt !== 'string' || !ID_RE.test(idOpt))) {
    throw new TypeError('llmJudge: id must match ^[a-z0-9:._/@-]{1,128}$');
  }
  const id = idOpt ?? `judge:${rubricId ?? 'custom'}`;
  if (revisionOpt !== undefined && revisionOpt !== null) checkRevision(revisionOpt);
  if (maxTokensOpt !== undefined) checkMaxTokens(maxTokensOpt);
  const revision = revisionOpt ?? (rubricId !== null ? rubricId : sha256Hex(rubric).slice(0, 12));

  const detector: Detector = {
    id,
    revision,
    maxTokens: maxTokensOpt ?? 1024,
    async run(ws: readonly Window[], runOpts?: DetectOptions): Promise<DetectResult> {
      const findings: Finding[] = [];
      const windowMeta: WindowMeta[] = [];
      const errors: DetectorError[] = [];
      const addError = (code: ErrorCode): void => {
        if (!errors.some((e) => e.code === code)) errors.push({ source: id, code });
      };

      const dl: unknown = runOpts?.deadlineMs;
      let total = DEFAULT_DEADLINE_MS;
      if (dl !== undefined) {
        if (typeof dl !== 'number' || !Number.isFinite(dl)) {
          addError('judge_timeout');
          return { findings, windowMeta, errors };
        }
        total = dl;
      }
      // Read once (rule C-11); `undefined` and `null` mean absent. Rule C-12: absent -> 2.
      const muRaw: unknown = runOpts?.maxUnits;
      const maxUnits: unknown = muRaw === undefined || muRaw === null ? DEFAULT_MAX_UNITS : muRaw;
      if (typeof maxUnits !== 'number' || !Number.isSafeInteger(maxUnits) || maxUnits < 1) {
        addError('judge_error');
        return { findings, windowMeta, errors };
      }
      const unitsText = String(maxUnits);
      const retry = runOpts?.retry;
      const attempt =
        retry !== undefined && retry !== null && Number.isInteger(retry.attempt)
          ? Math.max(1, retry.attempt)
          : 1;
      const started = monotonicMs();
      const external = runOpts?.signal;

      let rubricText: string | null = null;
      for (const win of ws) {
        const t0 = monotonicMs();
        const remaining = total - (t0 - started);
        let nonceSha256: string | undefined;
        let callId: string | undefined;
        const meta = (): WindowMeta => ({
          windowIdx: win.idx,
          ...(callId !== undefined ? { callId } : {}),
          ...(nonceSha256 !== undefined ? { nonceSha256 } : {}),
          latencyMs: Math.max(0, monotonicMs() - t0),
        });

        if (external?.aborted === true || remaining <= 0) {
          addError('judge_timeout');
          break;
        }

        let req;
        try {
          rubricText ??= loadRubricText(rubric, lang);
          const fenced = fence(win.text, {
            lang,
            label: 'transcript',
            mode: 'judge',
            ...(rngOpt !== undefined && rngOpt !== null ? { rng: rngOpt } : {}),
          });
          nonceSha256 = sha256Hex(fenced.nonce);
          const note = attempt > 1 ? retryNote(retry?.reasons ?? [], lang) : '';
          req = {
            purpose: 'guard' as const,
            system: `${fenced.system}\n\n${rubricText.split(MAX_UNITS_TOKEN).join(unitsText)}${note}`,
            user: fenced.user,
            jsonSchema: getSchema('judge-response'),
            deadlineMs: Math.max(1, Math.floor(remaining)),
            attempt,
          };
        } catch {
          addError('judge_error');
          windowMeta.push(meta());
          continue;
        }

        let res: unknown;
        try {
          res = await bounded((signal) => transport({ ...req, signal }), remaining, external);
        } catch (err) {
          addError(classifyTransportError(err));
          windowMeta.push(meta());
          continue;
        }

        let json: unknown;
        try {
          if (isPlainObject(res)) {
            json = res['json'];
            const cid = res['callId'];
            if (typeof cid === 'string' && CALL_ID_RE.test(cid)) callId = cid;
          }
        } catch {
          addError('judge_error');
          windowMeta.push(meta());
          continue;
        }
        windowMeta.push(meta());

        let cleaned: Record<string, unknown>[] | null;
        try {
          cleaned = validateReply(typeof json === 'string' ? JSON.parse(json) : json);
        } catch {
          cleaned = null;
        }
        if (cleaned === null) {
          addError('judge_invalid');
          continue;
        }
        for (const item of cleaned) {
          findings.push({
            layer: 'L2',
            source: id,
            window_idx: win.idx,
            addressee: item['addressee'] as Finding['addressee'],
            target: item['target'] as Finding['target'],
            mode: item['mode'] as Finding['mode'],
            severity: null,
            as_said: typeof item['as_said'] === 'string' ? item['as_said'] : null,
          });
        }
      }

      return { findings, windowMeta, errors };
    },
  };
  JUDGE_DETECTORS.add(detector);
  return detector;
}

function errorCodes(detector: Detector, id: unknown): { timeout: ErrorCode; error: ErrorCode } {
  const detId = typeof id === 'string' ? id : '';
  if (JUDGE_DETECTORS.has(detector) || detId.startsWith('judge:')) {
    return { timeout: 'judge_timeout', error: 'judge_error' };
  }
  if (detId.startsWith('sidecar:')) {
    return { timeout: 'sidecar_timeout', error: 'sidecar_error' };
  }
  return { timeout: 'deadline_exceeded', error: 'detector_error' };
}

/** Pre-validation copy of an array: real elements only, read once; `null` for a non-array or a sparse one. */
function snapshotArray(v: unknown): unknown[] | null {
  if (!Array.isArray(v)) return null;
  const n = v.length;
  // A sparse array (huge `length`, few keys) is malformed; this keeps the copy loop bounded by real keys.
  if (Object.keys(v).length < n) return null;
  const out: unknown[] = [];
  for (let i = 0; i < n; i += 1) out.push(v[i]);
  return out;
}

/** Null-prototype own-key copy of a plain object (getters run once, inherited keys never count). */
function snapshotObject(v: unknown): Record<string, unknown> | null {
  if (!isPlainObject(v)) return null;
  return Object.assign(Object.create(null) as Record<string, unknown>, v);
}

/**
 * Validates a `Detector.run` result (rule C-11) on a fresh snapshot and returns that snapshot, so a
 * getter, `Proxy`, `Symbol.iterator`, or prototype-chained `span` cannot differ between the check
 * and the later use. Returns `null` for a malformed result.
 */
function snapshotDetectResult(result: unknown): DetectResult | null {
  const top = snapshotObject(result);
  if (top === null) return null;
  const rawFindings = snapshotArray(top['findings']);
  if (rawFindings === null) return null;
  const findings: Finding[] = [];
  for (const raw of rawFindings) {
    const f = snapshotObject(raw);
    if (f === null) return null;
    let span: Record<string, unknown> | null = null;
    if (f['span'] !== undefined && f['span'] !== null) {
      span = snapshotObject(f['span']);
      if (span === null) return null;
      f['span'] = span;
    }
    if (!validateSchema('finding', f).ok) return null;
    const out: Record<string, unknown> = { ...f };
    if (span !== null) out['span'] = { ...span };
    findings.push(out as unknown as Finding);
  }
  const res: { -readonly [K in keyof DetectResult]: DetectResult[K] } = { findings };
  if (top['modelSha256'] !== undefined) res.modelSha256 = top['modelSha256'] as string;
  if (top['errors'] !== undefined) {
    const rawErrors = snapshotArray(top['errors']);
    if (rawErrors === null) return null;
    const errors: DetectorError[] = [];
    for (const raw of rawErrors) {
      const e = snapshotObject(raw);
      if (e === null) return null;
      const source = e['source'];
      const code = e['code'];
      if (typeof source !== 'string' || !ID_RE.test(source)) return null;
      if (typeof code !== 'string' || !ERROR_CODE_SET.has(code)) return null;
      errors.push({ source, code: code as ErrorCode });
    }
    res.errors = errors;
  }
  if (top['windowMeta'] !== undefined) {
    const rawMeta = snapshotArray(top['windowMeta']);
    if (rawMeta === null) return null;
    const metas: WindowMeta[] = [];
    for (const raw of rawMeta) {
      const m = snapshotObject(raw);
      if (m === null) return null;
      metas.push({ ...m } as unknown as WindowMeta);
    }
    res.windowMeta = metas;
  }
  return res;
}

/**
 * Runs `detector.run` with the combined signal forwarded; the detector's own deadline acts
 * first and this wrapper cuts off `CUTOFF_GRACE_MS` later (after the deadline or an abort).
 */
async function runWithCutoff(
  ws: readonly Window[],
  detector: Detector,
  opts: DetectOptions | undefined,
  deadlineMs: number | undefined,
): Promise<unknown> {
  const external = opts?.signal;
  const ctrl = new AbortController();
  const timers: ReturnType<typeof setTimeout>[] = [];
  let onAbort: (() => void) | undefined;
  const stop = new Promise<never>((_, reject) => {
    const cut = (): void => {
      ctrl.abort();
      reject(new DeadlineSignal());
    };
    if (deadlineMs !== undefined) {
      timers.push(setTimeout(cut, Math.min(deadlineMs + CUTOFF_GRACE_MS, MAX_TIMER_MS)));
    }
    if (external !== undefined) {
      onAbort = () => {
        ctrl.abort();
        timers.push(setTimeout(() => reject(new DeadlineSignal()), CUTOFF_GRACE_MS));
      };
      if (external.aborted) onAbort();
      else external.addEventListener('abort', onAbort, { once: true });
    }
  });
  stop.catch(() => undefined);
  let work: Promise<unknown>;
  try {
    work = Promise.resolve(detector.run(ws, { ...opts, signal: ctrl.signal }));
  } catch (err) {
    work = Promise.reject(err);
  }
  work.catch(() => undefined);
  try {
    return await Promise.race([work, stop]);
  } finally {
    for (const t of timers) clearTimeout(t);
    if (external !== undefined && onAbort !== undefined) {
      external.removeEventListener('abort', onAbort);
    }
  }
}

/**
 * Runs a `Detector` over normalized windows with deadline and `AbortSignal` enforcement.
 *
 * Never rejects. The combined signal is forwarded into `run`; the detector's own deadline acts
 * first and partial results are kept. Hard cut-off is `deadlineMs + 250` ms. A missing detector
 * yields `adapter_missing`; thrown or malformed results map to closed detector error codes.
 *
 * @param ws - Normalized windows to evaluate.
 * @param detector - Classifier or judge detector instance.
 * @param opts - Optional threshold, deadline, abort signal, retry context, and `maxUnits` (forwarded unchanged, not
 *   validated here; a judge validates it, rule C-12; any other detector ignores it).
 * @returns `DetectResult` from the detector, or an error-only result on failure.
 */
export async function detect(
  ws: readonly Window[],
  detector: Detector,
  opts?: DetectOptions,
): Promise<DetectResult> {
  let source = 'detector';
  let codes: { timeout: ErrorCode; error: ErrorCode } = {
    timeout: 'deadline_exceeded',
    error: 'detector_error',
  };
  const fail = (code: ErrorCode): DetectResult => ({
    findings: [],
    windowMeta: [],
    errors: [{ source, code }],
  });
  try {
    if (
      typeof detector !== 'object' ||
      detector === null ||
      typeof (detector as { run?: unknown }).run !== 'function'
    ) {
      return fail('adapter_missing');
    }
    // Read `id` once. An off-pattern id would make the audit reject the error row (C-11), so keep
    // the default source then.
    const detId: unknown = detector.id;
    source = safeSource(detId, source);
    codes = errorCodes(detector, detId);
    const dl: unknown = opts?.deadlineMs;
    if (dl !== undefined && (typeof dl !== 'number' || !Number.isFinite(dl) || dl <= 0)) {
      return fail('deadline_exceeded');
    }
    const result = await runWithCutoff(ws, detector, opts, dl as number | undefined);
    const snap = snapshotDetectResult(result);
    return snap !== null ? snap : fail(codes.error);
  } catch (err) {
    let timedOut = false;
    try {
      timedOut = isTimeoutLike(err);
    } catch {
      timedOut = false;
    }
    return fail(timedOut ? codes.timeout : codes.error);
  }
}
