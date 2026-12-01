/**
 * Shared `corpus/run_guard.json` harness (counter clock, stub prefilter, recorded judge transport,
 * counting tokenizer). Not a test file: imported by run-guard.test.mjs and parity-runner.mjs so
 * both evaluate vectors through the same code. Mirror: python/tests/test_run_guard.py.
 */

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clone = (o) => JSON.parse(JSON.stringify(o));

export function makeClock(CORPUS, start = CORPUS.clock.start_ms, step = CORPUS.clock.step_ms) {
  let n = 0;
  return () => start + step * n++;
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
  const counters = { tokenizer: 0, prefilter: 0, judgeAttempts: [], judgeRuns: [] };
  const adapters = { now: makeClock(CORPUS, opts.clockStart), auditContext: clone(CORPUS.audit_context) };
  if (spec.deadline_ms !== undefined && spec.deadline_ms !== null) adapters.deadlineMs = spec.deadline_ms;

  if (spec.tokenizer !== null) {
    const base = det.offlineTokenizer();
    const throwsCode = spec.tokenizer?.throws;
    const sleepMs = spec.tokenizer?.sleep_ms;
    adapters.tokenizer = {
      async countTokensBatch(texts, signal) {
        counters.tokenizer += 1;
        if (throwsCode) throw new det.TokenizerError(throwsCode);
        if (sleepMs) await sleep(sleepMs);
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
    // `run` throw; `pf.malformed` returns a non-list `findings`; `pf.unscored` lists window idxs
    // left out of `windowMeta` (a prefilter scoring only some windows).
    const preId = pf.id ?? CORPUS.prefilter.id;
    adapters.prefilter = {
      id: preId,
      revision: CORPUS.prefilter.revision,
      maxTokens: pf.max_tokens ?? 1024,
      async run(ws, opts) {
        counters.prefilter += 1;
        if (pf.throws) throw new Error('boom');
        if (pf.malformed) return { findings: 'not-a-list', windowMeta: [], errors: [] };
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
      const item = jd.responses[idx++];
      if (item === undefined) throw new Error('recorded transport exhausted');
      if (item.throw === 'error') throw new Error('boom');
      if (item.throw === 'timeout') {
        const e = new Error('timeout');
        e.name = 'TimeoutError';
        throw e;
      }
      return { json: item.raw ?? item.json, ...(item.callId ? { callId: item.callId } : {}) };
    };
    const inner = det.llmJudge({
      transport,
      rubric: 'wi63-v1',
      lang: 'ru',
      rng: () => new Uint8Array(16).fill(++rngCount),
    });
    adapters.judge = {
      id: inner.id,
      revision: inner.revision,
      maxTokens: inner.maxTokens,
      async run(ws, opts) {
        counters.judgeRuns.push({ windows: ws.map((w) => w.idx), retry: opts?.retry ?? null });
        const r = await inner.run(ws, opts);
        if (jd.delay_ms) await sleep(jd.delay_ms);
        return {
          ...r,
          windowMeta: (r.windowMeta ?? []).map((m) => ({ ...m, latencyMs: CORPUS.latency_ms.judge })),
        };
      },
    };
  }
  return { adapters, counters };
}
