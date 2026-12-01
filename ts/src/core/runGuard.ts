/**
 * UC-1 `runGuard` pipeline orchestrator (`inguard/core`).
 *
 * Composes policy resolution, normalization, L1 rules, windowing, classifier prefilter, LLM judge,
 * code-driven severity, multi-unit span verification, bounded A5 critical retries, the decision
 * reducer, and text-free audit emission. Never throws: every failure ends in a fail-closed
 * `Decision` plus audit rows.
 */

import { resolvePackagePath } from '../_pkgRoot.js';
import { CHANNELS, ERROR_CODES } from '../_types.js';
import { detect, windows } from '../detectors/index.js';
import type { DetectResult, WindowMeta } from '../detectors/index.js';
import { mapNormSpanToRaw, normalize } from '../normalize/index.js';
import { loadRulePack, scanRules } from '../rules/index.js';
import { prepareDocument, verifySpanPrepared } from '../span/_prepared.js';
import { buildAuditRecord } from './audit.js';
import { decide } from './decide.js';
import { resolvePolicy } from './policy.js';
import { severityOf } from './severity.js';
import type {
  Adapters,
  AuditContext,
  AuditRecord,
  BuildAuditRecordParams,
  Channel,
  Decision,
  DetectorError,
  Doc,
  DropReason,
  DroppedFinding,
  ErrorCode,
  Finding,
  GuardResult,
  PolicyInput,
  PolicyResolution,
  ResolvedPolicy,
  RulePack,
  Severity,
  Window,
} from './types.js';

const BUNDLED_PACKS: readonly string[] = ['ru-core', 'en-core'];
const bundledCache = new Map<string, RulePack>();
// Years 1..9999 (valid audit timestamps in both runtimes).
const MIN_MS = -62_135_596_800_000;
const MAX_MS = 253_402_300_799_999;
const ERROR_CODE_SET: ReadonlySet<string> = new Set(ERROR_CODES);

interface FindingInfo {
  readonly finding: Finding;
  readonly meta?: WindowMeta;
  readonly modelSha256?: string;
  readonly threshold?: number;
  readonly spanCheck: 'ok' | 'skipped';
}

interface DropInfo {
  readonly dropped: DroppedFinding;
  readonly meta?: WindowMeta;
  readonly attempt: number;
}

function loadBundled(name: string): RulePack {
  let pack = bundledCache.get(name);
  if (pack === undefined) {
    pack = loadRulePack(resolvePackagePath('assets', 'rules', `${name}.yaml`));
    bundledCache.set(name, pack);
  }
  return pack;
}

function readNow(adapters: Adapters): number {
  try {
    const v = adapters.now !== undefined ? adapters.now() : Date.now();
    if (typeof v === 'number' && Number.isFinite(v) && v >= MIN_MS && v <= MAX_MS) {
      return Math.trunc(v);
    }
  } catch {
    // fall through to the system clock
  }
  return Date.now();
}

function formatTs(ms: number): string {
  try {
    return new Date(ms).toISOString();
  } catch {
    return new Date().toISOString();
  }
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return v !== null && typeof v === 'object';
}

/**
 * Doc-shape check run before any detector (ARCHITECTURE §5.1: `core:runguard`/`policy_invalid`
 * covers non-increasing `Unit.i`). Mirrors the `scanRules` unit check so the rule holds whether
 * or not the policy enables an L1 pack.
 */
function unitsValid(units: unknown): boolean {
  if (!Array.isArray(units)) return false;
  let prevI = -1;
  for (const unit of units) {
    if (
      !isRecord(unit) ||
      Array.isArray(unit) ||
      typeof unit.i !== 'number' ||
      !Number.isSafeInteger(unit.i) ||
      unit.i < 0 ||
      unit.i <= prevI ||
      typeof unit.text !== 'string'
    ) {
      return false;
    }
    prevI = unit.i;
  }
  return true;
}

/** Copies a detector finding into the canonical 10-key shape. */
function shape(f: Finding, over: Partial<Finding> = {}): Finding {
  const span = f.span ?? null;
  return {
    layer: f.layer,
    source: f.source,
    window_idx: f.window_idx ?? null,
    addressee: f.addressee,
    target: f.target,
    mode: f.mode,
    severity: f.severity ?? null,
    score: f.score ?? null,
    span:
      span === null
        ? null
        : {
            unit_from: span.unit_from,
            unit_to: span.unit_to,
            char_from: span.char_from,
            char_to: span.char_to,
          },
    as_said: f.as_said ?? null,
    ...over,
  };
}

function errKey(e: DetectorError): string {
  return `${e.source}|${e.code}`;
}

function addError(list: DetectorError[], source: string, code: ErrorCode): void {
  if (!list.some((e) => e.source === source && e.code === code)) {
    list.push({ source, code });
  }
}

function spanKey(f: Finding): string {
  return JSON.stringify([f.window_idx, f.span, f.addressee, f.target, f.mode]);
}

interface Ctx {
  readonly doc: Doc;
  readonly policy: ResolvedPolicy | null;
  readonly adapters: Adapters;
  readonly ts: string;
  readonly auditContext: AuditContext | null;
}

function baseRow(ctx: Ctx, kind: BuildAuditRecordParams['record_kind'], action: Decision['action']): BuildAuditRecordParams {
  const channel: Channel | null = (CHANNELS as readonly string[]).includes(ctx.doc?.channel as string)
    ? ctx.doc.channel
    : null;
  const p = ctx.policy;
  return {
    record_kind: kind,
    stage: 'guard_input',
    channel,
    action,
    ts: ctx.ts,
    auditContext: ctx.auditContext,
    ...(p !== null
      ? {
          tenant: p.tenant,
          conversation_type: p.type,
          composite_of: p.composite_of,
          policy: { id: p.policy_id, version: p.version, sha256: p.policy_sha256 },
        }
      : {}),
  };
}

/** Minimal fail-closed result: `decision` row plus one `error` row per error. */
function failClosed(
  ctx: Ctx,
  errors: readonly DetectorError[],
  latency: number | null,
  policy: ResolvedPolicy | null,
  findings: readonly Finding[] = [],
  dropped: readonly DroppedFinding[] = [],
): GuardResult {
  const decision: Decision = Object.freeze({
    action: 'hold' as const,
    severity: null,
    findings: Object.freeze([...findings]),
    dropped: Object.freeze([...dropped]),
    errors: Object.freeze([...errors]),
  });
  const c: Ctx = { ...ctx, policy };
  let audit: AuditRecord[] = [];
  try {
    audit = [
      buildAuditRecord({ ...baseRow(c, 'decision', 'hold'), latency_ms: latency }),
      ...errors.map((e) => buildAuditRecord({ ...baseRow(c, 'error', 'hold'), error: e })),
    ];
  } catch {
    audit = [];
  }
  return { decision, audit };
}

/** Returns `auditContext` when it builds a valid audit row, else `null` (rows are still emitted). */
function safeAuditContext(ctx: AuditContext | null | undefined): AuditContext | null {
  if (ctx === null || ctx === undefined) return null;
  try {
    buildAuditRecord({
      record_kind: 'decision',
      stage: 'guard_input',
      channel: null,
      action: 'pass',
      auditContext: ctx,
    });
    return ctx;
  } catch {
    return null;
  }
}

function resolveInput(doc: Doc, input: PolicyInput): PolicyResolution {
  if (!isRecord(input)) {
    return { ok: false, code: 'policy_missing' };
  }
  const rec = input as Record<string, unknown>;
  if (typeof rec.ok === 'boolean') {
    return input as PolicyResolution;
  }
  if ('policyDoc' in rec && isRecord(rec.key)) {
    const key = rec.key as { tenant: string; type: string; composite?: string | null };
    return resolvePolicy(rec.policyDoc as never, { ...key, channel: doc.channel });
  }
  return { ok: false, code: 'policy_missing' };
}

interface NormUnit {
  readonly text: string;
  readonly toSrc: readonly number[];
}

/**
 * Marks windows overlapping an L1 hit. Raw window bounds are computed once per window as a
 * half-open `[ (unit, char), (unit, char) )` interval; hits are sorted by start with a prefix
 * maximum of their ends, so each window is answered by one binary search (O((W + H) log H)).
 */
function overlappingWindows(
  wins: readonly Window[],
  l1: readonly Finding[],
  norms: ReadonlyMap<number, NormUnit>,
): Set<number> {
  const out = new Set<number>();
  type Pos = readonly [number, number];
  const lt = (a: Pos, b: Pos): boolean => a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);
  const hits = l1
    .filter((f) => f.span !== null && f.span !== undefined)
    .map((f) => {
      const s = f.span!;
      return [[s.unit_from, s.char_from], [s.unit_to, s.char_to]] as [Pos, Pos];
    })
    .sort((x, y) => (lt(x[0], y[0]) ? -1 : lt(y[0], x[0]) ? 1 : 0));
  if (hits.length === 0) return out;
  const maxEnd: Pos[] = [];
  for (const h of hits) {
    const prev = maxEnd[maxEnd.length - 1];
    maxEnd.push(prev === undefined || lt(prev, h[1]) ? h[1] : prev);
  }
  for (const w of wins) {
    let start: Pos = [w.unit_from, 0];
    let end: Pos = [w.unit_to, Number.POSITIVE_INFINITY];
    if (w.sub_char_from !== undefined && w.sub_char_to !== undefined) {
      const nu = norms.get(w.unit_from);
      if (nu === undefined) {
        out.add(w.idx);
        continue;
      }
      const [rf, rt] = mapNormSpanToRaw(nu.toSrc, w.sub_char_from, w.sub_char_to);
      start = [w.unit_from, rf];
      end = [w.unit_to, rt];
    }
    // hits with start < window end form a prefix; the window overlaps iff some end > window start
    let lo = 0;
    let hi = hits.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (lt(hits[mid]![0], end)) lo = mid + 1;
      else hi = mid;
    }
    if (lo > 0 && lt(start, maxEnd[lo - 1]!)) out.add(w.idx);
  }
  return out;
}

/**
 * Inspects an untrusted external `Doc` before an LLM step and returns the final
 * `Decision` plus text-free `AuditRecord[]` rows. Never throws.
 *
 * @param doc - Untrusted input document segmented into ordered units.
 * @param policyInput - Resolved `PolicyResolution` or `{ policyDoc, key }` lookup.
 * @param adapters - Optional detectors, tokenizer, rule packs, audit context, clock, and deadline.
 * @returns `GuardResult` with the enforcement `Decision` and audit rows.
 */
export async function runGuard(
  doc: Doc,
  policyInput: PolicyInput,
  adapters?: Adapters,
): Promise<GuardResult> {
  const ad: Adapters = isRecord(adapters) ? adapters : {};
  const startMs = readNow(ad);
  const ctx: Ctx = {
    doc,
    policy: null,
    adapters: ad,
    ts: formatTs(startMs),
    auditContext: safeAuditContext(ad.auditContext),
  };
  const t0 = performance.now();
  const latency = (): number => Math.max(0, readNow(ad) - startMs);
  let policy: ResolvedPolicy | null = null;
  try {
    const resolution = resolveInput(doc, policyInput);
    if (!resolution.ok) {
      return failClosed(ctx, [{ source: 'core:policy', code: resolution.code }], latency(), null);
    }
    policy = resolution.policy;
    if (!(policy.channels as readonly string[]).includes(doc.channel)) {
      return failClosed(ctx, [{ source: 'core:policy', code: 'policy_missing' }], latency(), policy);
    }
    if (!unitsValid(doc.units)) {
      return failClosed(ctx, [{ source: 'core:runguard', code: 'policy_invalid' }], latency(), policy);
    }
    return await pipeline(doc, policy, ad, ctx, t0, startMs);
  } catch {
    return failClosed(ctx, [{ source: 'core:runguard', code: 'policy_invalid' }], latency(), policy);
  }
}

async function pipeline(
  doc: Doc,
  policy: ResolvedPolicy,
  ad: Adapters,
  baseCtx: Ctx,
  t0: number,
  startMs: number,
): Promise<GuardResult> {
  const ctx: Ctx = { ...baseCtx, policy };
  const channel = doc.channel;
  const endLatency = (): number => Math.max(0, readNow(ad) - startMs);
  const prefilter = ad.prefilter ?? undefined;
  const judge = ad.judge ?? undefined;
  const tokenizer = ad.tokenizer ?? undefined;

  // A8: nothing to inspect.
  if (doc.units.length === 0) {
    const decision = decide([], policy, [], { channel, dropped: [] });
    return finish(ctx, decision, [], [], [], endLatency());
  }

  // Policy validation (always-hold, early exit).
  const packs: RulePack[] = [];
  for (const name of policy.l1.packs) {
    const custom = ad.rulePacks?.[name];
    if (custom !== undefined && custom !== null) {
      packs.push(custom);
    } else if (BUNDLED_PACKS.includes(name)) {
      packs.push(loadBundled(name));
    } else {
      return failClosed(ctx, [{ source: 'core:policy', code: 'policy_invalid' }], endLatency(), policy);
    }
  }
  const prefilterOn = policy.l2.prefilter !== null;
  const judgeOn = policy.l2.judge !== null;
  if (prefilterOn && prefilter !== undefined && policy.l2.max_tokens > prefilter.maxTokens) {
    return failClosed(ctx, [{ source: 'core:policy', code: 'policy_invalid' }], endLatency(), policy);
  }

  const errors: DetectorError[] = [];
  let l2 = prefilterOn || judgeOn;
  if ((prefilterOn && prefilter === undefined) || (judgeOn && judge === undefined) || (l2 && tokenizer === undefined)) {
    addError(errors, 'core:adapters', 'adapter_missing');
    l2 = false;
  }

  // One monotonic budget: absent / +Infinity = unbounded; NaN, -Infinity, non-numbers, <= 0 = exhausted.
  const budget: unknown = ad.deadlineMs;
  const remaining = (): number | undefined => {
    if (budget === undefined || budget === null || budget === Number.POSITIVE_INFINITY) return undefined;
    if (typeof budget !== 'number' || Number.isNaN(budget)) return -1;
    return Math.floor(budget - (performance.now() - t0));
  };
  const deadlineOpt = (rem: number | undefined): { deadlineMs?: number } => (rem === undefined ? {} : { deadlineMs: rem });
  const signalOpt = ad.signal !== undefined && ad.signal !== null ? { signal: ad.signal } : {};

  const normOpts = { formatChars: policy.normalize.format_chars, nfkc: policy.normalize.nfkc };
  const prepared = prepareDocument(doc, normOpts);
  const norms = new Map<number, NormUnit>();
  const normDoc: Doc = {
    channel: doc.channel,
    ...(doc.lang !== undefined ? { lang: doc.lang } : {}),
    units: doc.units.map((u) => {
      const n = normalize(u.text, normOpts);
      norms.set(u.i, { text: n.text, toSrc: n.toSrc });
      return { i: u.i, text: n.text };
    }),
  };

  const infos: FindingInfo[] = [];
  const l1: Finding[] = [];
  for (const pack of packs) {
    for (const f of scanRules(doc, pack)) {
      const shaped = shape(f, { severity: null });
      l1.push(shaped);
      infos.push({ finding: shaped, spanCheck: 'skipped' });
    }
  }

  const drops1: DropInfo[] = [];
  const retryNonCrit: DropInfo[] = [];
  let finalDrops: DropInfo[] = [];
  const intermediate: DropInfo[] = [];
  const judgeSource = judge?.id ?? 'core:deadline';
  const timeoutError = (): void =>
    addError(errors, judgeOn ? judgeSource : 'core:deadline', judgeOn ? 'judge_timeout' : 'deadline_exceeded');

  if (l2) {
    const rem0 = remaining();
    if (rem0 !== undefined && rem0 <= 0) {
      timeoutError();
      l2 = false;
    }
  }

  if (l2) {
    // Windows: the tokenizer stage is bounded by the remaining budget (+250 ms cut-off).
    let wins: readonly Window[] = [];
    const ctrl = new AbortController();
    const timers: ReturnType<typeof setTimeout>[] = [];
    const rem = remaining();
    const onAbort = (): void => ctrl.abort();
    let cut: Promise<never> | undefined;
    if (rem !== undefined) {
      timers.push(setTimeout(() => ctrl.abort(), Math.min(rem, 2_147_483_647)));
      cut = new Promise<never>((_, reject) => {
        timers.push(
          setTimeout(
            () => reject(Object.assign(new Error('tokenizer_timeout'), { name: 'TokenizerError', code: 'tokenizer_timeout' })),
            Math.min(rem + 250, 2_147_483_647),
          ),
        );
      });
      cut.catch(() => undefined);
    }
    if (ad.signal !== undefined && ad.signal !== null) {
      if (ad.signal.aborted) ctrl.abort();
      else ad.signal.addEventListener('abort', onAbort, { once: true });
    }
    try {
      const work = windows(normDoc, {
        tokenizer: tokenizer!,
        maxTokens: policy.l2.max_tokens,
        overlapTokens: policy.l2.overlap_tokens,
        signal: ctrl.signal,
      });
      work.catch(() => undefined);
      wins = await (cut === undefined ? work : Promise.race([work, cut]));
      const left = remaining();
      if (ctrl.signal.aborted || (left !== undefined && left <= 0)) {
        // the tokenizer returned late (ignoring the abort): the stage still timed out
        throw Object.assign(new Error('tokenizer_timeout'), { name: 'TokenizerError', code: 'tokenizer_timeout' });
      }
    } catch (e) {
      const code = (e as { code?: unknown } | null)?.code;
      const name = (e as { name?: unknown } | null)?.name;
      const known = name === 'TokenizerError' && typeof code === 'string' && ERROR_CODE_SET.has(code);
      addError(errors, 'core:tokenizer', known ? (code as ErrorCode) : 'tokenizer_error');
      wins = [];
    } finally {
      for (const t of timers) clearTimeout(t);
      ad.signal?.removeEventListener('abort', onAbort);
    }

    if (wins.length > 0) {
      const flagged = overlappingWindows(wins, l1, norms);
      if (prefilterOn) {
        const pre = prefilter!;
        const res = await detect(wins, pre, {
          threshold: policy.l2.threshold,
          ...deadlineOpt(remaining()),
          ...signalOpt,
        });
        const resErrors = res.errors ?? [];
        for (const e of resErrors) addError(errors, e.source, e.code);
        const metaPre = new Map<number, WindowMeta>();
        const scored = new Set<number>();
        for (const m of res.windowMeta ?? []) {
          metaPre.set(m.windowIdx, m);
          if (typeof m.score === 'number' && Number.isFinite(m.score)) {
            scored.add(m.windowIdx);
            if (m.score >= policy.l2.threshold) flagged.add(m.windowIdx);
          }
        }
        for (const f of res.findings) {
          const shaped = shape(f, { severity: null });
          if (typeof shaped.window_idx === 'number') flagged.add(shaped.window_idx);
          const meta = typeof shaped.window_idx === 'number' ? metaPre.get(shaped.window_idx) : undefined;
          infos.push({
            finding: shaped,
            ...(meta !== undefined ? { meta } : {}),
            ...(res.modelSha256 !== undefined ? { modelSha256: res.modelSha256 } : {}),
            threshold: policy.l2.threshold,
            spanCheck: 'skipped',
          });
        }
        if (resErrors.length > 0) {
          for (const w of wins) flagged.add(w.idx);
        } else {
          let missing = false;
          for (const w of wins) {
            if (!scored.has(w.idx)) {
              flagged.add(w.idx);
              missing = true;
            }
          }
          if (missing) {
            const isSidecar = typeof pre.id === 'string' && pre.id.startsWith('sidecar:');
            addError(errors, pre.id, isSidecar ? 'sidecar_error' : 'detector_error');
          }
        }
      }

      if (judgeOn) {
        const jd = judge!;
        const selected =
          policy.l2.judge_coverage === 'all_windows' ? [...wins] : wins.filter((w) => flagged.has(w.idx));
        const maxUnits = policy.span.max_units;
        const evaluate = (
          res: DetectResult,
          sent: readonly Window[],
          attempt: number,
        ): { verified: FindingInfo[]; drops: DropInfo[]; errors: DetectorError[] } => {
          const sentByIdx = new Map(sent.map((w) => [w.idx, w]));
          const metas = new Map<number, WindowMeta>();
          for (const m of res.windowMeta ?? []) metas.set(m.windowIdx, m);
          const out = { verified: [] as FindingInfo[], drops: [] as DropInfo[], errors: [] as DetectorError[] };
          const seen = new Set<string>();
          for (const f of res.findings) {
            const idx = f.window_idx;
            const win = typeof idx === 'number' ? sentByIdx.get(idx) : undefined;
            let sev: Severity;
            try {
              sev = severityOf(f);
            } catch {
              addError(out.errors, jd.id, 'judge_invalid');
              continue;
            }
            if (win === undefined) {
              addError(out.errors, jd.id, 'judge_invalid');
              continue;
            }
            const base = shape(f, { severity: sev });
            const vr = verifySpanPrepared(base, prepared, { maxUnits, window: win });
            const meta = metas.get(win.idx);
            if (vr.ok) {
              const finding = { ...base, span: { ...vr.span } };
              const k = spanKey(finding);
              if (seen.has(k)) continue;
              seen.add(k);
              out.verified.push({ finding, ...(meta !== undefined ? { meta } : {}), spanCheck: 'ok' });
            } else {
              out.drops.push({
                dropped: { finding: base, reason: vr.reason },
                ...(meta !== undefined ? { meta } : {}),
                attempt,
              });
            }
          }
          return out;
        };

        const judgeVerified: FindingInfo[] = [];
        const seenVerified = new Set<string>();
        const addVerified = (list: readonly FindingInfo[]): void => {
          for (const v of list) {
            const k = spanKey(v.finding);
            if (!seenVerified.has(k)) {
              seenVerified.add(k);
              judgeVerified.push(v);
            }
          }
        };
        if (selected.length > 0) {
          const rem1 = remaining();
          if (rem1 !== undefined && rem1 <= 0) {
            addError(errors, jd.id, 'judge_timeout');
          } else {
            const res = await detect(selected, jd, { ...deadlineOpt(rem1), ...signalOpt });
            for (const e of res.errors ?? []) addError(errors, e.source, e.code);
            const ev = evaluate(res, selected, 1);
            for (const e of ev.errors) addError(errors, e.source, e.code);
            addVerified(ev.verified);
            drops1.push(...ev.drops);
          }
        }

        // A5: a pending unverified critical of window w is resolved only by a verified critical of w.
        const isCrit = (d: DropInfo): boolean => d.dropped.finding.severity === 'critical';
        const pending = new Map<number, DropInfo[]>();
        for (const d of drops1) {
          if (isCrit(d)) {
            const k = d.dropped.finding.window_idx as number;
            pending.set(k, [...(pending.get(k) ?? []), d]);
          }
        }
        const stopped = new Set<number>();
        let retryFailed = false;
        let aborted = false;
        for (let retryNo = 1; retryNo <= policy.span.max_retries && !aborted; retryNo += 1) {
          const attemptNo = retryNo + 1;
          const todo = [...pending.keys()].filter((k) => !stopped.has(k)).sort((a, b) => a - b);
          if (todo.length === 0) break;
          for (const widx of todo) {
            const rem = remaining();
            if (rem !== undefined && rem <= 0) {
              addError(errors, jd.id, 'judge_timeout');
              retryFailed = true;
              aborted = true;
              break;
            }
            const prev = pending.get(widx) as DropInfo[];
            const reasons = [...new Set(prev.map((d) => d.dropped.reason))].sort() as DropReason[];
            const sent = [windowAt(wins, widx)];
            const res = await detect(sent, jd, {
              ...deadlineOpt(rem),
              ...signalOpt,
              retry: { attempt: attemptNo, reasons },
            });
            if ((res.errors ?? []).length > 0) {
              for (const e of res.errors ?? []) addError(errors, e.source, e.code);
              retryFailed = true;
              stopped.add(widx);
              continue;
            }
            const ev = evaluate(res, sent, attemptNo);
            if (ev.errors.length > 0) {
              for (const e of ev.errors) addError(errors, e.source, e.code);
              retryFailed = true;
              stopped.add(widx);
              continue;
            }
            addVerified(ev.verified);
            const newCrit = ev.drops.filter(isCrit);
            retryNonCrit.push(...ev.drops.filter((d) => !isCrit(d)));
            const resolved = ev.verified.some((v) => v.finding.severity === 'critical' && v.finding.window_idx === widx);
            if (resolved) {
              intermediate.push(...prev, ...newCrit);
              pending.delete(widx);
            } else if (newCrit.length > 0) {
              intermediate.push(...prev);
              pending.set(widx, newCrit);
            }
          }
        }
        const critFinal = [...pending.values()].flat();
        const seenDrop = new Set<string>();
        finalDrops = [
          ...drops1.filter((d) => !isCrit(d) || critFinal.includes(d)),
          ...retryNonCrit,
          ...critFinal.filter((d) => d.attempt > 1),
        ].filter((d) => {
          const k = JSON.stringify([spanKey(d.dropped.finding), d.dropped.reason]);
          if (seenDrop.has(k)) return false;
          seenDrop.add(k);
          return true;
        });
        if (critFinal.length > 0 && (policy.span.on_invalid_critical_span === 'hold' || retryFailed)) {
          addError(errors, 'core:span', 'critical_span_unverified');
        }
        infos.push(...judgeVerified);
      }
    }
  }

  const findings = infos.map((i) => i.finding);
  const decision = decide(findings, policy, errors, {
    channel,
    dropped: finalDrops.map((d) => d.dropped),
  });
  return finish(ctx, decision, infos, finalDrops, intermediate, endLatency());
}

function windowAt(wins: readonly Window[], idx: number): Window {
  return wins.find((w) => w.idx === idx) as Window;
}

function finish(
  ctx: Ctx,
  decision: Decision,
  infos: readonly FindingInfo[],
  finalDrops: readonly DropInfo[],
  intermediate: readonly DropInfo[],
  latency: number,
): GuardResult {
  try {
    const action = decision.action;
    const rows: AuditRecord[] = [
      buildAuditRecord({ ...baseRow(ctx, 'decision', action), severity: decision.severity, latency_ms: latency }),
    ];
    for (const i of infos) {
      const f = i.finding;
      rows.push(
        buildAuditRecord({
          ...baseRow(ctx, 'finding', action),
          layer: f.layer,
          source: f.source,
          threshold: i.threshold ?? null,
          window: f.window_idx ?? null,
          span: f.span ?? null,
          addressee: f.addressee,
          target: f.target,
          mode: f.mode,
          severity: f.severity,
          score: f.score ?? null,
          as_said: f.as_said ?? null,
          model_sha256: i.modelSha256 ?? null,
          nonce_sha256: i.meta?.nonceSha256 ?? null,
          span_check: i.spanCheck,
          llm_call_id: i.meta?.callId ?? null,
          latency_ms: i.meta?.latencyMs ?? null,
        }),
      );
    }
    const dropRow = (d: DropInfo, attempt: number | null): AuditRecord => {
      const f = d.dropped.finding;
      return buildAuditRecord({
        ...baseRow(ctx, 'dropped', action),
        layer: f.layer,
        source: f.source,
        window: f.window_idx ?? null,
        addressee: f.addressee,
        target: f.target,
        mode: f.mode,
        severity: f.severity,
        as_said: f.as_said ?? null,
        nonce_sha256: d.meta?.nonceSha256 ?? null,
        span_check: d.dropped.reason,
        attempt,
        llm_call_id: d.meta?.callId ?? null,
        latency_ms: d.meta?.latencyMs ?? null,
      });
    };
    for (const d of finalDrops) rows.push(dropRow(d, d.attempt > 1 ? d.attempt : null));
    for (const e of decision.errors) {
      rows.push(buildAuditRecord({ ...baseRow(ctx, 'error', action), error: e }));
    }
    for (const d of intermediate) rows.push(dropRow(d, d.attempt));
    return { decision, audit: rows };
  } catch {
    const errors = [...decision.errors, { source: 'core:audit', code: 'policy_invalid' as const }];
    const held = decide(decision.findings, ctx.policy as ResolvedPolicy, errors, {
      channel: ctx.doc.channel,
      dropped: decision.dropped,
    });
    return failClosed(ctx, held.errors, latency, ctx.policy, held.findings, held.dropped);
  }
}
