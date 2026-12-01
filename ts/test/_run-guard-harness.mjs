/**
 * Shared `corpus/run_guard.json` harness (counter clock, stub prefilter, recorded judge transport,
 * counting tokenizer). Not a test file: imported by run-guard.test.mjs and parity-runner.mjs so
 * both evaluate vectors through the same code. Mirror: python/tests/test_run_guard.py.
 */

const clone = (o) => JSON.parse(JSON.stringify(o));

export function makeClock(CORPUS, start = CORPUS.clock.start_ms, step = CORPUS.clock.step_ms) {
  let n = 0;
  return () => start + step * n++;
}

/**
 * Budget clock for vectors that spend `advance_ms` of the shared deadline budget (a tokenizer or judge
 * entry) instead of really waiting: `runWithBudget` swaps `performance.now` (the monotonic clock behind
 * `runGuard`'s budget) for a fake one for the duration of one run, so the outcome never depends on load.
 */
export async function runWithBudget(counters, fn) {
  const budget = counters.budget;
  if (!budget.enabled) return fn();
  const real = performance.now;
  budget.t = 0;
  performance.now = () => budget.t;
  try {
    return await fn();
  } finally {
    performance.now = real;
  }
}

export function buildPolicyInput(CORPUS, vector) {
  const doc = clone(CORPUS.base_policy);
  if (vector.type_override) {
    const t = doc.tenants.default.types.default;
    for (const [k, v] of Object.entries(vector.type_override)) {
      t[k] = typeof v === 'object' && v !== null && !Array.isArray(v) ? { ...(t[k] ?? {}), ...v } : v;
    }
  }
  Object.assign(doc, vector.policy?.doc_patch ?? {});
  const key = { ...(vector.policy?.key ?? CORPUS.key) };
  return { policyDoc: doc, key };
}

export function buildAdapters(CORPUS, vector, det, opts = {}) {
  const spec = vector.adapters ?? {};
  const budget = {
    t: 0,
    enabled: spec.tokenizer?.advance_ms !== undefined || spec.judge?.advance_ms !== undefined,
    advance(ms) { this.t += ms; },
  };
  const counters = { tokenizer: 0, prefilter: 0, judgeAttempts: [], judgeSystems: [], judgeRuns: [], budget };
  const adapters = { now: makeClock(CORPUS, opts.clockStart), auditContext: clone(CORPUS.audit_context) };
  if (spec.deadline_ms !== undefined && spec.deadline_ms !== null) adapters.deadlineMs = spec.deadline_ms;

  if (spec.tokenizer !== null) {
    const base = det.offlineTokenizer();
    const throwsCode = spec.tokenizer?.throws;
    const advanceMs = spec.tokenizer?.advance_ms;
    adapters.tokenizer = {
      async countTokensBatch(texts, signal) {
        counters.tokenizer += 1;
        if (throwsCode) throw new det.TokenizerError(throwsCode);
        if (advanceMs) budget.advance(advanceMs);
        return base.countTokensBatch(texts, signal);
      },
      async splitToTokenChunks(...args) {
        counters.tokenizer += 1;
        return base.splitToTokenChunks(...args);
      },
    };
  }

  if (spec.prefilter !== null) {
    const pf = spec.prefilter ?? {};
    // `pf.id` swaps in a custom detector id (e.g. `acme:rules`, `acme:pre`); `pf.throws` makes
    // `run` throw; `pf.malformed` returns a non-list `findings`; `pf.bogus_finding` (`true` or a variant
    // name) and `pf.bad_error_source` return a schema-invalid finding / an off-pattern error source;
    // `pf.json_findings` returns findings parsed from JSON text; `pf.unscored` lists window idxs left out of
    // `windowMeta` (a prefilter scoring only some windows).
    const preId = pf.id ?? CORPUS.prefilter.id;
    adapters.prefilter = {
      id: preId,
      revision: CORPUS.prefilter.revision,
      maxTokens: pf.max_tokens ?? 1024,
      async run(ws, opts) {
        counters.prefilter += 1;
        if (pf.throws) throw new Error('boom');
        if (pf.malformed) return { findings: 'not-a-list', windowMeta: [], errors: [] };
        if (pf.json_findings) {
          // N-1: findings built from JSON text (`0.0` is the number 0 after `JSON.parse`; Python gets a float).
          return {
            findings: pf.json_findings.map((text) => JSON.parse(text)),
            windowMeta: ws.map((w) => ({ windowIdx: w.idx, score: 0, latencyMs: CORPUS.latency_ms.prefilter })),
            errors: [],
          };
        }
        if (pf.bogus_finding) {
          // AC-6.3: `true` is addressee outside the enum with score 2; a name picks another defect.
          const variants = {
            l1_severity: { layer: 'L1', severity: 'high' },
            span_negative: { span: { unit_from: 0, unit_to: 0, char_from: -1, char_to: 1 } },
            score_negative: { score: -0.1 },
          };
          const defect = pf.bogus_finding === true ? { addressee: 'bogus', score: 2 } : variants[pf.bogus_finding];
          const finding = {
            layer: 'L2', source: preId, window_idx: 0, addressee: 'none', target: 'none', mode: 'none',
            severity: null, score: 0.5, span: null, ...defect,
          };
          return { findings: [finding], windowMeta: [], errors: [] };
        }
        if (pf.bad_error_source) {
          // AC-6.1: source outside ^[a-z0-9:._/@-]{1,128}$ with an otherwise valid code.
          return { findings: [], windowMeta: [], errors: [{ source: 'Bad Source', code: 'judge_error' }] };
        }
        if (pf.error) {
          return { findings: [], windowMeta: [], errors: [{ source: preId, code: pf.error }] };
        }
        const findings = [];
        const windowMeta = ws.map((w) => {
          const score = (pf.scores ?? [])[w.idx] ?? 0;
          if (opts?.threshold !== undefined && score >= opts.threshold) {
            findings.push({
              layer: 'L2',
              source: preId,
              window_idx: w.idx,
              addressee: 'none',
              target: 'none',
              mode: 'none',
              severity: null,
              score,
              span: null,
            });
          }
          return { windowIdx: w.idx, score, latencyMs: CORPUS.latency_ms.prefilter };
        });
        if (pf.omit_meta) windowMeta.length = 0;
        const unscored = new Set(pf.unscored ?? []);
        if (unscored.size > 0) windowMeta.splice(0, windowMeta.length, ...windowMeta.filter((m) => !unscored.has(m.windowIdx)));
        return { findings, modelSha256: CORPUS.prefilter.model_sha256, windowMeta, errors: [] };
      },
    };
  }

  if (spec.judge !== null) {
    const jd = spec.judge ?? { responses: [] };
    let idx = 0;
    let rngCount = opts.rngBase ?? 0;
    const transport = async (req) => {
      counters.judgeAttempts.push(req.attempt);
      counters.judgeSystems.push(req.system);
      const item = jd.responses[idx++];
      if (item === undefined) throw new Error('recorded transport exhausted');
      if (item.throw === 'error') throw new Error('boom');
      if (item.throw === 'parse_error') throw new SyntaxError('bad json');
      if (item.throw === 'runtime_error') throw new Error('runtime failure');
      if (item.throw === 'timeout') {
        const e = new Error('timeout');
        e.name = 'TimeoutError';
        throw e;
      }
      return { json: item.raw ?? item.json, ...(item.callId ? { callId: item.callId } : {}) };
    };
    const inner = det.llmJudge({
      transport,
      // `jd.rubric` / `jd.lang` select the judge rubric and language; the default stays wi63-v1 / ru.
      rubric: jd.rubric ?? 'wi63-v1',
      lang: jd.lang ?? 'ru',
      rng: () => new Uint8Array(16).fill(++rngCount),
    });
    adapters.judge = {
      // `jd.id` swaps in a custom (possibly off-pattern) id; errors then carry the default source `detector`.
      id: jd.id ?? inner.id,
      revision: inner.revision,
      maxTokens: inner.maxTokens,
      async run(ws, opts) {
        counters.judgeRuns.push({ windows: ws.map((w) => w.idx), retry: opts?.retry ?? null });
        const r = await inner.run(ws, opts);
        if (jd.advance_ms) budget.advance(jd.advance_ms);
        return {
          ...r,
          windowMeta: (r.windowMeta ?? []).map((m) => ({ ...m, latencyMs: CORPUS.latency_ms.judge })),
        };
      },
    };
  }
  return { adapters, counters };
}
