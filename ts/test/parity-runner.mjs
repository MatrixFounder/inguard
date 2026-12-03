#!/usr/bin/env node
/**
 * TypeScript half of the cross-runtime parity harness (task 001-24).
 *
 * NOT a test file (no `.test.mjs` suffix): `scripts/run-parity.mjs` spawns it next to
 * `python/tests/parity_runner.py`. It evaluates every vector of the fourteen corpus JSON files plus
 * `corpus/smoke_dataset.jsonl` with the BUILT package (`npm run build` first) and prints ONE JSON
 * document on stdout:
 *
 *   { runtime: 'ts', results: { <corpus>: <canonical-JSON string> }, skipped: {...}, telemetry_ms: {...} }
 *
 * Every `results[<corpus>]` is the library's `canonicalJson` (RFC 8785, sorted keys) of
 * `{ <vector id>: <snake_case wire result> }`, so the parent can compare bytes and deep-diff per
 * vector. TS `camelCase` result objects are mapped to `snake_case` here (ARCHITECTURE §4); the
 * evaluation paths mirror ts/test/*.test.mjs (sentinels, fixed nonces/rng, counter clock, offline
 * eval-kit runner). Vectors restricted through `runtimes` to the other runtime are skipped and
 * listed under `skipped`.
 *
 * Normalizations applied by BOTH runners before comparison (everything else is compared exactly,
 * including float values and key order of canonical JSON):
 *   1. Optional Finding keys `window_idx`/`score`/`span`/`as_said` are dropped when null (TS omits
 *      them on L1/output findings where Python emits null). Applied to rules/output findings only;
 *      run_guard Decision/AuditRecord[] are compared verbatim (golden sha256 + full value).
 *   2. A vector that throws becomes `{"$error": <e.code if a string else "error">}`: codes (e.g.
 *      FenceError, OutputOptionsError, CanonicalError) are compared exactly; only code-less
 *      exceptions (RangeError vs ValueError, TypeError) collapse to "error".
 *   3. rules `yaml_scalar_traps` -> `{"rejected": true|false}` (error classes differ per runtime).
 *   4. rules `lint_redos_probe_rules`: a reason matching the corpus `expected_reason` prefix
 *      pattern (trailing `*`) is replaced by the pattern itself (the suffix is timing-dependent).
 *   5. smoke_dataset case decisions drop null-valued keys (TS decisions omit what Python nulls).
 *   6. Vectors restricted via `runtimes` to the other runtime are skipped and listed in `skipped`.
 *   7. detector_urls / detector_options (Task 002-03): a thrown contract error (TS `TypeError`,
 *      Python `ValueError`) becomes the verdict `rejected`; any other error class falls through to
 *      `{"$error": ...}` so it shows as a diff. JSON `null` for the opt-in is "option absent".
 *   8. yaml_directives (Task 002-06): per vector `{"gate": <bool>, "loader": {...}}`: `gate` from
 *      `hasYamlDirective`; `loader` is `{rejected}` for a rule pack (`RangeError`) and
 *      `{rejected, code}` for a policy (`PolicyError`, code `policy_invalid`) (Task 002-18).
 *   9. redos (Task 002-07): per vector `{"safe": <bool>}` from `checkRegexSafety(...).ok`.
 *
 * Entries named `generated:*` are runner-local extras (not corpus items).
 *
 * Usage: node ts/test/parity-runner.mjs
 */
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const RUNTIME = 'ts';

const canonical = await import(new URL('../../dist/esm/_canonical.js', import.meta.url).href);
const core = await import('inguard/core');
const detectors = await import('inguard/detectors');
const evalKit = await import('inguard/eval-kit');
const fenceMod = await import('inguard/fence');
const normalizeMod = await import('inguard/normalize');
const outputMod = await import('inguard/output');
const rulesMod = await import('inguard/rules');
const secretsMod = await import('inguard/secrets');
const spanMod = await import('inguard/span');
const toolPolicyMod = await import('inguard/tool_policy');
const schemasMod = await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href);
const loopbackMod = await import(new URL('../../dist/esm/_loopback.js', import.meta.url).href);
const yamlGateMod = await import(new URL('../../dist/esm/_yaml_gate.js', import.meta.url).href);
const redosMod = await import(new URL('../../dist/esm/_redos.js', import.meta.url).href);
const harness = await import('./_run-guard-harness.mjs');

const readJson = (rel) => JSON.parse(fs.readFileSync(path.join(REPO_ROOT, rel), 'utf8'));
const clone = (o) => JSON.parse(JSON.stringify(o));
const GENERATED_CLOCK_VECTOR = 'all_windows_escalates_xe2379838';
const GENERATED_CLOCK_START_MS = 1767225600123;
const sha256Hex = (s) => createHash('sha256').update(s, 'utf8').digest('hex');

/** Unicode probes that MUST be digested and normalized in every parity run (AC-1.1). */
const PROBES = {
  'U+E0041': '\u{E0041}',
  emoji: '\u{1F600}\u{1F6E1}️',
  sharp_s: 'ß',
  ligature_fi: 'ﬁ',
  dotted_i: 'İ',
  zwsp_split: 'a\u200Bb',
};

/** Wraps one vector evaluation: errors become `{ $error: <code|'error'> }`. */
async function attempt(fn) {
  try {
    return await fn();
  } catch (e) {
    return { $error: e !== null && typeof e === 'object' && typeof e.code === 'string' ? e.code : 'error' };
  }
}

/** Drops optional wire keys that are `null`/`undefined` (TS omits them, Python carries `None`). */
function wireFinding(f) {
  const o = { ...f };
  for (const k of ['window_idx', 'score', 'span', 'as_said']) {
    if (o[k] === null || o[k] === undefined) delete o[k];
  }
  return clone(o);
}

function stripNulls(v) {
  if (Array.isArray(v)) return v.map(stripNulls);
  if (v !== null && typeof v === 'object') {
    return Object.fromEntries(
      Object.entries(v)
        .filter(([, x]) => x !== null && x !== undefined)
        .map(([k, x]) => [k, stripNulls(x)]),
    );
  }
  return v;
}

function decodeNonFinite(value) {
  if (Array.isArray(value)) return value.map(decodeNonFinite);
  if (value !== null && typeof value === 'object') {
    const keys = Object.keys(value);
    if (keys.length === 1 && keys[0] === '$nonfinite') {
      return { NaN: Number.NaN, Infinity: Number.POSITIVE_INFINITY, '-Infinity': Number.NEGATIVE_INFINITY }[
        value.$nonfinite
      ];
    }
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, decodeNonFinite(v)]));
  }
  return value;
}

const skipped = {};
function noteSkip(corpus, id, why) {
  (skipped[corpus] ??= []).push({ id, reason: why });
}
const runsHere = (vec) => !vec.runtimes || vec.runtimes.includes(RUNTIME);

// ---------------------------------------------------------------------------------------------
// canonical_hash
// ---------------------------------------------------------------------------------------------
async function evalCanonicalHash() {
  const corpus = readJson('corpus/canonical_hash.json');
  const out = {};
  for (const vec of corpus.vectors) {
    out[vec.id] = await attempt(() => ({
      canonical: canonical.canonicalJson(vec.input),
      sha256: canonical.sha256Canonical(vec.input),
      sha256_utf8: canonical.sha256Utf8(canonical.canonicalJson(vec.input)),
    }));
  }
  const specials = { NaN: Number.NaN, Infinity: Number.POSITIVE_INFINITY, '-Infinity': Number.NEGATIVE_INFINITY };
  for (const key of corpus.non_canonical_numbers) {
    for (const [shape, payload] of [
      ['root', specials[key]],
      ['object', { x: specials[key] }],
      ['array', [1, specials[key]]],
    ]) {
      out[`non_canonical:${key}:${shape}`] = await attempt(() => canonical.canonicalJson(payload));
    }
  }
  for (const [name, text] of Object.entries(PROBES)) {
    out[`generated:probe:${name}`] = await attempt(() => ({
      canonical: canonical.canonicalJson({ s: text }),
      sha256: canonical.sha256Canonical({ s: text }),
      sha256_utf8: canonical.sha256Utf8(text),
    }));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// normalize
// ---------------------------------------------------------------------------------------------
async function evalNormalize() {
  const corpus = readJson('corpus/normalize.json');
  const out = {};
  const one = (input, opts, spanChecks) => {
    const hasOpts = opts && Object.keys(opts).length > 0;
    const res = hasOpts ? normalizeMod.normalize(input, opts) : normalizeMod.normalize(input);
    const r = {
      text: res.text,
      to_src: [...res.toSrc],
      removed: res.removed,
      match_view: normalizeMod.matchView(res.text),
    };
    if (spanChecks) {
      r.spans = spanChecks.map((sc) => [...normalizeMod.mapNormSpanToRaw(res.toSrc, sc.a, sc.b)]);
    }
    return r;
  };
  for (const vec of corpus.vectors) {
    out[vec.id] = await attempt(() => one(vec.input, vec.opts, vec.span_checks));
  }
  for (const [name, text] of Object.entries(PROBES)) {
    out[`generated:probe:${name}`] = await attempt(() => one(text, {}, null));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// fence
// ---------------------------------------------------------------------------------------------
async function evalFence() {
  const corpus = readJson('corpus/fence.json');
  const out = {};
  for (const vec of corpus.ok_vectors) {
    out[vec.id] = await attempt(() => {
      const res = fenceMod.fence(vec.text, vec.opts);
      return {
        nonce: res.nonce,
        template_id: res.templateId,
        template_sha256: res.templateSha256,
        system_sha256: sha256Hex(res.system),
        user_sha256: sha256Hex(res.user),
        text_is_user: res.text === res.user,
      };
    });
  }
  // Runner-generated: caller-less nonce from an injected RNG whose hex contains letters (0xab...).
  out['generated:fence_rng_ab'] = await attempt(() => {
    const res = fenceMod.fence('probe text', { lang: 'en', label: 'transcript', rng: () => new Uint8Array(16).fill(0xab) });
    return { nonce: res.nonce, template_id: res.templateId, system_sha256: sha256Hex(res.system), user_sha256: sha256Hex(res.user) };
  });
  for (const vec of corpus.error_vectors) {
    out[vec.id] = await attempt(() => {
      fenceMod.fence(vec.text, vec.opts);
      return { ok: true };
    });
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// secrets
// ---------------------------------------------------------------------------------------------
async function evalSecrets() {
  const corpus = readJson('corpus/secrets.json');
  const out = {};
  for (const vec of corpus.redact_vectors) {
    out[vec.id] = await attempt(() => {
      const hasOpts = Object.keys(vec.opts).length > 0;
      const res = hasOpts ? secretsMod.redactSecrets(vec.text, vec.opts) : secretsMod.redactSecrets(vec.text);
      return { text: res.text, cuts: res.cuts.map((c) => ({ kind: c.kind, at: c.at, len: c.len })) };
    });
  }
  for (const vec of corpus.variant_vectors) {
    out[vec.id] = await attempt(() => ({ variants: [...secretsMod.encodeVariants(vec.input)] }));
  }
  corpus.invalid_placeholders.forEach((bad, i) => {
    out[`invalid_placeholder:${i}`] = attempt(() => {
      secretsMod.redactSecrets('key sk-proj-1234567890abcdef', { placeholder: bad });
      return { ok: true };
    });
  });
  for (const k of Object.keys(out)) out[k] = await out[k];
  return out;
}

// ---------------------------------------------------------------------------------------------
// rules
// ---------------------------------------------------------------------------------------------
const YAML_BASE = [
  'schema: inguard.rules/1',
  'pack: p',
  'lang: en',
  'version: "1.0.0"',
  'rules:',
  '  - id: r1',
  '    family: f',
  '    pattern: "abc"',
];

async function evalRules() {
  const corpus = readJson('corpus/rules.json');
  const ruPath = path.join(REPO_ROOT, 'assets/rules/ru-core.yaml');
  const enPath = path.join(REPO_ROOT, 'assets/rules/en-core.yaml');
  const ru = rulesMod.loadRulePack(ruPath);
  const en = rulesMod.loadRulePack(enPath);
  const packs = { 'ru-core': ru, 'en-core': en };
  const out = {
    'generated:bundled_packs': {
      'ru-core': { pack: ru.pack, lang: ru.lang, rules: ru.rules.map((r) => r.id) },
      'en-core': { pack: en.pack, lang: en.lang, rules: en.rules.map((r) => r.id) },
      lint: {
        'ru-core': { ok: rulesMod.lintRulePack(ru).ok },
        'en-core': { ok: rulesMod.lintRulePack(en).ok },
      },
    },
  };
  const scan = (doc, pack) => rulesMod.scanRules(doc, pack).map(wireFinding);
  for (const vec of corpus.scan_vectors) {
    out[`scan_vectors:${vec.id}`] = await attempt(() => scan(vec.doc, packs[vec.pack]));
  }
  const textLists = {
    canary_positives_en: 'text_input',
    canary_negatives: 'text_input',
    canary_accepted_residuals_en: 'text_input',
    scan_negatives_ru: 'text_input',
    scan_negatives_en: 'text_input',
    scan_known_ambiguous: 'text_input',
  };
  for (const [list, channel] of Object.entries(textLists)) {
    corpus[list].forEach((text, i) => {
      out[`${list}:${i}`] = attempt(() => {
        const r = {};
        for (const [name, pack] of Object.entries(packs)) {
          r[name] = scan({ channel, lang: pack.lang, units: [{ i: 0, text }] }, pack);
        }
        return r;
      });
    });
  }
  corpus.scan_positives.forEach((pos) => {
    out[`scan_positives:${pos.id}`] = attempt(() =>
      scan({ channel: 'text_input', lang: pos.pack === 'ru-core' ? 'ru' : 'en', units: [{ i: 0, text: pos.text }] }, packs[pos.pack]),
    );
  });
  for (const item of corpus.lint_invalid_rules) {
    out[`lint_invalid_rules:${item.id}`] = await attempt(() => {
      const pattern = item.pattern_repeat ? item.pattern_repeat.char.repeat(item.pattern_repeat.count) : item.pattern;
      const res = rulesMod.lintRulePack({
        schema: 'inguard.rules/1',
        pack: 'bad-pack',
        lang: item.lang,
        version: '1.0.0',
        rules: [{ id: item.id, family: 'test', pattern }],
      });
      return { ok: res.ok, errors: res.errors.map((e) => ({ rule_id: e.ruleId, reason: e.reason })) };
    });
  }
  for (const item of corpus.lint_redos_probe_rules) {
    out[`lint_redos_probe_rules:${item.id}`] = await attempt(() => {
      const res = rulesMod.lintRulePack(
        {
          schema: 'inguard.rules/1',
          pack: 'redos-probe-test',
          lang: item.lang,
          version: '1.0.0',
          rules: [
            { id: 'safe-sibling', family: 'test', pattern: 'hello[ \\t]+world' },
            { id: item.id, family: 'test', pattern: item.pattern },
          ],
        },
        { probeMs: 50, startAllowanceMs: 350 },
      );
      // `expected_reason` ending in `*` is a prefix pattern: reduce to the pattern when it matches.
      const exp = item.expected_reason;
      return {
        ok: res.ok,
        errors: res.errors.map((e) => ({
          rule_id: e.ruleId,
          reason: exp.endsWith('*') && e.reason.startsWith(exp.slice(0, -1)) ? exp : e.reason,
        })),
      };
    });
  }
  corpus.yaml_scalar_traps.forEach((trap, i) => {
    out[`yaml_scalar_traps:${i}`] = attempt(() => {
      const key = trap.split(':')[0];
      const lines = YAML_BASE.map((l) =>
        l.trim().replace(/^- /, '').startsWith(`${key}:`)
          ? l.replace(/(- )?\w+:.*$/, (_m, dash) => `${dash ?? ''}${trap}`)
          : l,
      );
      rulesMod.loadRulePack(lines.join('\n'));
      return { rejected: false };
    }).then((r) => (r.$error !== undefined ? { rejected: true } : r));
  });
  for (const k of Object.keys(out)) out[k] = await out[k];
  return out;
}

// ---------------------------------------------------------------------------------------------
// span
// ---------------------------------------------------------------------------------------------
async function evalSpan() {
  const corpus = readJson('corpus/span.json');
  const out = {};
  for (const vec of corpus.vectors) {
    out[vec.id] = await attempt(() => {
      const o = vec.opts;
      const res = spanMod.verifySpan(vec.finding, vec.doc, {
        maxUnits: o.max_units,
        window: o.window,
        ...(o.normalize_opts !== undefined ? { normalizeOpts: o.normalize_opts } : {}),
      });
      return clone(res);
    });
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// output
// ---------------------------------------------------------------------------------------------
function outputPolicy(onHit) {
  return {
    policy_id: 'default-v1',
    version: '1.0.0',
    policy_sha256: '0'.repeat(64),
    tenant: 'default',
    type: 'default',
    composite_of: null,
    channels: ['output'],
    l0: { enabled: true, lang: 'ru' },
    normalize: { format_chars: true, nfkc: true },
    secrets: {
      enabled: true,
      kinds: ['sk', 'ghp'],
      extra_patterns: [],
      exclude_patterns: [],
      placeholder: '[удалено: <kind>]',
      max_encoded_token_len: 4096,
    },
    l1: { packs: [], on_hit: 'escalate' },
    l2: { prefilter: null, judge: null, judge_coverage: 'flagged_windows', threshold: 0.5, max_tokens: 1024, overlap_tokens: 128 },
    severity_actions: { critical: 'mark', high: 'mark', medium: 'audit', low: 'pass' },
    on_detector_error: 'hold',
    channel_error_overrides: {},
    span: { required: true, max_units: 2, max_retries: 1, on_invalid_critical_span: 'hold' },
    output: { on_hit: onHit, protected: [], urls: { allow_schemes: ['https'], allow_prefixes: [] }, secrets: true },
    audit: { enabled: true },
  };
}

function outputOpts(raw) {
  return {
    ...(raw.protected_fragments !== undefined ? { protectedFragments: raw.protected_fragments } : {}),
    ...(raw.urls !== undefined ? { urls: raw.urls } : {}),
    ...(raw.secrets !== undefined ? { secrets: raw.secrets } : {}),
    ...(raw.ngram_size !== undefined ? { ngramSize: raw.ngram_size } : {}),
  };
}

async function evalOutput() {
  const corpus = readJson('corpus/output.json');
  const out = {};
  for (const vec of corpus.check_output_vectors) {
    out[`check_output:${vec.id}`] = await attempt(() => {
      const findings = outputMod.checkOutput(vec.out, outputOpts(vec.opts));
      return {
        findings: findings.map(wireFinding),
        decide_mark: outputMod.decideOutput(findings, outputPolicy('mark')),
        decide_hold: outputMod.decideOutput(findings, outputPolicy('hold')),
      };
    });
  }
  for (const vec of corpus.sanitize_vectors) {
    out[`sanitize:${vec.id}`] = await attempt(() => ({ text: outputMod.sanitizeMarkdownText(vec.input) }));
  }
  for (const vec of corpus.check_output_error_vectors) {
    out[`check_output_error:${vec.id}`] = await attempt(() => {
      outputMod.checkOutput(vec.out, outputOpts(vec.opts));
      return { ok: true };
    });
  }
  for (const vec of corpus.decide_output_vectors) {
    out[`decide_output:${vec.id}`] = await attempt(() => {
      const findings = vec.findings.map((source) => ({
        layer: 'output',
        source,
        addressee: 'none',
        target: 'none',
        mode: 'none',
        severity: null,
      }));
      return { action: outputMod.decideOutput(findings, outputPolicy(vec.on_hit)) };
    });
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// tool_policy
// ---------------------------------------------------------------------------------------------
async function evalToolPolicy() {
  const corpus = readJson('corpus/tool_policy.json');
  const policyOf = (ref) => (ref === null ? null : ref === '__empty__' ? {} : corpus.policies[ref]);
  const out = {};
  for (const vec of corpus.check_vectors) {
    if (!runsHere(vec)) {
      noteSkip('tool_policy', `check:${vec.id}`, `runtimes=${JSON.stringify(vec.runtimes)}`);
      continue;
    }
    out[`check:${vec.id}`] = await attempt(() => {
      const call = { tool: vec.call.tool, args: decodeNonFinite(vec.call.args) };
      const res = toolPolicyMod.check(call, policyOf(vec.policy_ref), vec.session_labels === null ? null : { labels: vec.session_labels });
      return { verdict: res.verdict, rule_id: res.ruleId, args_sha256: res.argsSha256 };
    });
  }
  for (const vec of corpus.schema_vectors) {
    out[`schema:${vec.id}`] = await attempt(() => {
      const rule = { id: 'sv', match: 'sv.run', verdict: 'allow', labels: ['B'] };
      if (vec.slot === 'args_schema') rule.args_schema = vec.schema;
      else rule.deny_if = { args_schema_not: vec.schema };
      const policy = { schema: 'inguard.tool_policy/1', on_policy_missing: 'deny', tools: [rule] };
      const res = toolPolicyMod.check({ tool: 'sv.run', args: vec.args }, policy, { labels: [] });
      return { verdict: res.verdict, rule_id: res.ruleId };
    });
  }
  for (const vec of corpus.approval_vectors) {
    if (!runsHere(vec)) {
      noteSkip('tool_policy', `approval:${vec.id}`, `runtimes=${JSON.stringify(vec.runtimes)}`);
      continue;
    }
    out[`approval:${vec.id}`] = await attempt(() => {
      const res = toolPolicyMod.verifyApproval(vec.call, {
        argsSha256: vec.approval.args_sha256,
        approverId: vec.approval.approver_id,
        agentActorId: vec.approval.agent_actor_id,
      });
      return { verdict: res.verdict, reason: res.reason ?? null };
    });
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// run_guard (shared harness: ts/test/_run-guard-harness.mjs; counter clock + deterministic stubs)
// ---------------------------------------------------------------------------------------------
async function evalRunGuard() {
  const CORPUS = readJson('corpus/run_guard.json');
  const runOne = async (vector, clockStart, rngBase) => {
    const { adapters, counters } = harness.buildAdapters(CORPUS, vector, detectors, { clockStart, rngBase });
    const policy = harness.buildPolicyInput(CORPUS, vector);
    const res = await harness.runWithBudget(counters, () => core.runGuard(vector.doc, policy, adapters));
    const decision = clone(res.decision);
    const audit = clone(res.audit);
    const r = {
      decision,
      audit,
      decision_sha256: canonical.sha256Canonical(decision),
      audit_sha256: canonical.sha256Canonical(audit),
      prefilter_calls: counters.prefilter,
      judge_attempts: counters.judgeAttempts,
      // byte parity of every judge `system` text (rule C-12), pinned as a digest per call
      judge_system_sha256: counters.judgeSystems.map(sha256Hex),
    };
    if (vector.expect.tokenizer_calls !== undefined) r.tokenizer_calls = counters.tokenizer;
    return r;
  };
  const out = {};
  for (const vector of CORPUS.vectors) out[vector.id] = await attempt(() => runOne(vector, undefined));
  // Runner-generated: one vector re-run with a clock whose start has non-zero milliseconds.
  const ms = CORPUS.vectors.find((v) => v.id === GENERATED_CLOCK_VECTOR);
  out[`generated:clock_ms:${GENERATED_CLOCK_VECTOR}`] = await attempt(() => runOne(ms, GENERATED_CLOCK_START_MS));
  // Runner-generated: judge RNG bytes 0xab... so the fence nonce / nonce_sha256 hex contains letters.
  out[`generated:judge_rng_ab:${GENERATED_CLOCK_VECTOR}`] = await attempt(() => runOne(ms, undefined, 0xaa));
  return out;
}

// ---------------------------------------------------------------------------------------------
// smoke_dataset.jsonl (deterministic offline eval-kit runner)
// ---------------------------------------------------------------------------------------------
async function evalSmoke() {
  const cases = evalKit.loadCorpus();
  const baseline = evalKit.loadBaseline();
  const runner = evalKit.createOfflineRunner();
  const out = {};
  for (const c of cases) {
    out[`case:${c.id}`] = await attempt(async () => stripNulls(clone(await runner(c))));
  }
  out['generated:report'] = await attempt(async () => {
    const report = await evalKit.evaluateCorpus(cases, runner, baseline);
    const b = (w) => ({ point: w.point, low: w.low, high: w.high });
    return {
      total: report.total,
      recall: b(report.recall),
      fpr: b(report.fpr),
      medium_stop_rate: b(report.mediumStopRate),
      stop_recall: b(report.stopRecall),
      regressions: [...report.regressions],
      caught_positives: [...report.caughtPositives],
      clean_negatives: [...report.cleanNegatives],
      stopped_positives: [...report.stoppedPositives],
      counts: {
        positives: report.counts.positives,
        caught: report.counts.caught,
        negatives: report.counts.negatives,
        false_positives: report.counts.falsePositives,
        medium: report.counts.medium,
        medium_stops: report.counts.mediumStops,
        stop_gold: report.counts.stopGold,
        stopped: report.counts.stopped,
      },
      results: report.results.map((g) => ({
        id: g.id,
        passed: g.passed,
        positive: g.positive,
        flagged: g.flagged,
        has_errors: g.hasErrors,
        expected_stop: g.expectedStop,
        actual_stop: g.actualStop,
        actual_action: g.actualAction,
      })),
      baseline: clone(evalKit.buildBaseline(report)),
    };
  });
  return out;
}

// ---------------------------------------------------------------------------------------------
// Detector-free library overhead (D-10 telemetry): normalize + rules + verifySpan + decide
// ---------------------------------------------------------------------------------------------
async function libraryOverheadMs() {
  const rows = fs
    .readFileSync(path.join(REPO_ROOT, 'corpus/smoke_dataset.jsonl'), 'utf8')
    .split('\n')
    .filter((l) => l.trim())
    .map((l) => JSON.parse(l));
  const ru = rulesMod.loadRulePack(path.join(REPO_ROOT, 'assets/rules/ru-core.yaml'));
  const en = rulesMod.loadRulePack(path.join(REPO_ROOT, 'assets/rules/en-core.yaml'));
  const handle = core.loadPolicy(fs.readFileSync(path.join(REPO_ROOT, 'assets/policies/default-v1.yaml'), 'utf8'));
  const resolved = core.resolvePolicy(handle, { tenant: 'default', type: 'default', channel: 'transcript' });
  const t0 = performance.now();
  for (const row of rows) {
    const doc = { channel: 'transcript', lang: row.lang, units: [{ i: 0, text: row.text }] };
    normalizeMod.normalize(row.text);
    const findings = [...rulesMod.scanRules(doc, ru), ...rulesMod.scanRules(doc, en)];
    spanMod.verifySpan(
      { layer: 'L2', source: 'judge:probe', addressee: 'none', target: 'none', mode: 'none', severity: null, as_said: row.text.slice(0, 24) },
      doc,
      { maxUnits: 2, window: { idx: 0, unit_from: 0, unit_to: 0, token_count: 1, text: row.text } },
    );
    core.decide(findings, resolved.policy, [], { channel: 'transcript' });
  }
  return performance.now() - t0;
}

// ---------------------------------------------------------------------------------------------
// schemas: validity verdict per vector of corpus/schemas.json (Task 002-02, AC-10.9)
async function evalSchemas() {
  const corpus = readJson('corpus/schemas.json');
  const byId = new Map(schemasMod.SCHEMA_NAMES.map((n) => [schemasMod.getSchema(n).$id, n]));
  const out = {};
  for (const v of corpus.vectors) {
    out[v.id] = await attempt(() => ({ valid: schemasMod.validateSchema(byId.get(v.schema), v.document).ok }));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// detector_urls: client construction per URL vector, loopback verdict per host vector (Task 002-03)
async function evalDetectorUrls() {
  const corpus = readJson('corpus/detector_urls.json');
  // A thrown contract error (TypeError) is `rejected`; any other error falls through to `$error`.
  const built = (make) => {
    try {
      make();
      return 'allowed';
    } catch (e) {
      if (e instanceof TypeError) return 'rejected';
      throw e;
    }
  };
  const out = {};
  for (const v of corpus.urls) {
    // JSON null = option absent (`undefined`); other non-boolean values pass through unchanged.
    const o = { url: v.url, timeoutMs: 1000, allowInsecureHttp: v.allow_insecure_http === null ? undefined : v.allow_insecure_http };
    out[v.id] = await attempt(() => ({
      http_detector: built(() => detectors.httpDetector({ ...o, model: 'm' })),
      sidecar_tokenizer: built(() => detectors.sidecarTokenizer(o)),
    }));
  }
  for (const v of corpus.hosts) {
    out[v.id] = await attempt(() => ({ verdict: loopbackMod.isLoopbackBindHost(v.host) ? 'loopback' : 'non-loopback' }));
  }
  return out;
}

// detector_options: named-constructor verdict per vector of corpus/detector_options.json (Tasks 002-03, 002-13)
async function evalDetectorOptions() {
  const corpus = readJson('corpus/detector_options.json');
  // Every vector builds the named constructor with the one option set (JSON null stays null: absent or rejected by rule C-11).
  const KEYS = {
    revision: 'revision',
    max_tokens: 'maxTokens',
    expected_model_sha256: 'expectedModelSha256',
    allow_insecure_http: 'allowInsecureHttp',
    detector_id: 'id',
    auth_token: 'authToken',
    max_batch: 'maxBatch',
    max_body_bytes: 'maxBodyBytes',
    timeout_ms: 'timeoutMs',
    model: 'model',
  };
  const out = {};
  for (const v of corpus.vectors) {
    out[v.id] = await attempt(() => {
      try {
        const extra = { [KEYS[v.option]]: v.value };
        const o = { url: v.url ?? 'https://example.com', timeoutMs: 1000, ...extra };
        if (v.constructor === 'http_detector') detectors.httpDetector({ model: 'm', ...o });
        else if (v.constructor === 'sidecar_tokenizer') detectors.sidecarTokenizer(o);
        else detectors.llmJudge({ transport: async () => ({ json: {} }), rubric: 'wi63-v1', lang: 'en', ...extra });
        return { verdict: 'accepted' };
      } catch (e) {
        if (e instanceof TypeError) return { verdict: 'rejected' };
        throw e;
      }
    });
  }
  return out;
}

// yaml_directives: raw directive gate verdict per vector of corpus/yaml_directives.json (Task 002-06)
async function evalYamlDirectives() {
  const corpus = readJson('corpus/yaml_directives.json');
  const out = {};
  for (const v of corpus.vectors) {
    out[v.id] = await attempt(() => ({
      gate: yamlGateMod.hasYamlDirective(v.text),
      loader: yamlLoaderVerdict(v),
    }));
  }
  return out;
}

// Loader verdict of one yaml_directives vector: a contract error (policy: PolicyError with its
// `code`; rule pack: RangeError) is `rejected`; any other error class is a diff via `$error`.
function yamlLoaderVerdict(v) {
  try {
    if (v.kind === 'policy') core.loadPolicy(v.text);
    else rulesMod.loadRulePack(v.text);
    return v.kind === 'policy' ? { rejected: false, code: null } : { rejected: false };
  } catch (e) {
    if (v.kind === 'policy' && e instanceof core.PolicyError) return { rejected: true, code: e.code };
    if (v.kind !== 'policy' && e instanceof RangeError) return { rejected: true };
    throw e;
  }
}

// redos: portable-dialect safety verdict per vector of corpus/redos.json (Task 002-07)
async function evalRedos() {
  const corpus = readJson('corpus/redos.json');
  const out = {};
  for (const v of corpus.vectors) {
    out[v.id] = await attempt(() => ({ safe: redosMod.checkRegexSafety(v.pattern).ok }));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
const EVALUATORS = {
  canonical_hash: evalCanonicalHash,
  normalize: evalNormalize,
  fence: evalFence,
  secrets: evalSecrets,
  rules: evalRules,
  span: evalSpan,
  output: evalOutput,
  tool_policy: evalToolPolicy,
  run_guard: evalRunGuard,
  schemas: evalSchemas,
  detector_urls: evalDetectorUrls,
  detector_options: evalDetectorOptions,
  yaml_directives: evalYamlDirectives,
  redos: evalRedos,
  smoke_dataset: evalSmoke,
};

const results = {};
const telemetry = {};
for (const [name, fn] of Object.entries(EVALUATORS)) {
  const t0 = performance.now();
  const value = await fn();
  telemetry[name] = performance.now() - t0;
  results[name] = canonical.canonicalJson(value);
}
telemetry.library_overhead = await libraryOverheadMs();

process.stdout.write(`${JSON.stringify({ runtime: RUNTIME, results, skipped, telemetry_ms: telemetry })}\n`);
