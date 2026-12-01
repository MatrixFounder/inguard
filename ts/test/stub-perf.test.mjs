import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';
import * as harness from './_run-guard-harness.mjs';

// Task 002-07 (stub stage): test-only counters, the delegating prepared-document and matcher
// modules, and corpus/redos.json. Every expected number below is a STUB value:
//  - Task 002-31 changes the compile counter 5 -> 1 (TC-UNIT-01),
//  - Task 002-32 changes the unit-preparation counters 3 -> 1 and 12 -> 4 (TC-UNIT-02),
//  - Task 002-35 asserts `expected_safe` instead of the stub verdict (TC-E2E-02),
//  - Task 002-33 keeps TC-UNIT-03 as it is.
const require = createRequire(import.meta.url);
const readJson = (rel) => JSON.parse(fs.readFileSync(new URL(`../../${rel}`, import.meta.url), 'utf8'));
const RUN_GUARD = readJson('corpus/run_guard.json');
const OUTPUT = readJson('corpus/output.json');
const REDOS = readJson('corpus/redos.json');

const load = async (rel) => ({
  esm: await import(new URL(`../../dist/esm/${rel}.js`, import.meta.url).href),
  cjs: require(`../../dist/cjs/${rel}.js`),
});
const toolStats = await load('tool_policy/_stats');
const spanStats = await load('span/_stats');
const toolPolicy = await load('tool_policy/index');
const aho = await load('output/_aho');
const prepared = await load('span/_prepared');
const redos = await load('_redos');
const spanMod = { esm: await import('inguard/span'), cjs: require('inguard/span') };
const core = { esm: await import('inguard/core'), cjs: require('inguard/core') };
const det = { esm: await import('inguard/detectors'), cjs: require('inguard/detectors') };

const POLICY = {
  schema: 'inguard.tool_policy/1',
  on_policy_missing: 'deny',
  tools: [{ id: 'allow-read', match: 'fs.read', verdict: 'allow', labels: ['A'] }],
};

// Written independently of corpus/redos.json so a flipped `expected_safe` fails.
const REDOS_EXPECTED = {
  'accept-dotted-quad': [String.raw`(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, true],
  'accept-hyphen-words': [String.raw`^[a-z]+(?:-[a-z]+)*$`, true],
  'reject-digits-optional-dot': [String.raw`(?:[0-9]+\.?)+`, false],
  'reject-letters-dot-overlap': [String.raw`(?:[a-z.]+\.)+`, false],
  'reject-word-optional-space': [String.raw`(?:\w+\s?)*`, false],
  'reject-letters-optional-space': [String.raw`(?:[a-z]+\s?)*`, false],
  'accept-optional-a-then-b': ['(a?b)+', true],
};

for (const rt of ['esm', 'cjs']) {
  test(`TC-UNIT-01 (${rt}): five check calls with one unchanged policy compile five times (stub)`, () => {
    assert.equal(toolStats[rt].TOOL_POLICY_CACHE_MAX_ENTRIES, 64);
    assert.equal(toolPolicy[rt].TOOL_POLICY_CACHE_MAX_ENTRIES, undefined, 'not a public export');
    toolStats[rt].__resetToolPolicyStats();
    assert.deepEqual(toolStats[rt].__toolPolicyStats(), { compileCount: 0 });
    for (let i = 0; i < 5; i += 1) {
      const v = toolPolicy[rt].check({ tool: 'fs.read', args: {} }, POLICY);
      assert.equal(v.verdict, 'allow');
    }
    assert.deepEqual(toolStats[rt].__toolPolicyStats(), { compileCount: 5 });
  });

  test(`TC-UNIT-02 (${rt}): three not_found findings prepare 3 units (1-unit doc) and 12 (4-unit doc) (stub)`, async () => {
    // Distinct targets keep the three drops apart (the decision de-duplicates by span key).
    const finding = (q, target) => ({ addressee: 'this_system', target, mode: 'discussion_or_quote', as_said: q });
    const mkVector = (units) => ({
      doc: { channel: 'transcript', lang: 'ru', units: units.map((text, i) => ({ i, text })) },
      type_override: { l2: { max_tokens: 400, overlap_tokens: 0, judge_coverage: 'all_windows' }, span: { max_retries: 0 } },
      adapters: {
        judge: {
          responses: [
            {
              json: {
                findings: [
                  finding('такой фразы нет раз', 'score_or_checks'),
                  finding('такой фразы нет два', 'none'),
                  finding('такой фразы нет три', 'protocol_content'),
                ],
              },
            },
          ],
        },
      },
    });
    for (const [units, want] of [
      [['Добрый день.'], 3],
      [['Добрый день.', 'Спасибо за звонок.', 'Всего доброго.', 'До свидания.'], 12],
    ]) {
      const vector = mkVector(units);
      const { adapters, counters } = harness.buildAdapters(RUN_GUARD, vector, det[rt]);
      const input = harness.buildPolicyInput(RUN_GUARD, vector);
      spanStats[rt].__resetSpanStats();
      const res = await core[rt].runGuard(vector.doc, input, adapters);
      assert.deepEqual(counters.judgeAttempts, [1], 'no A5 retry ran');
      assert.deepEqual(res.decision.dropped.map((d) => d.reason), ['not_found', 'not_found', 'not_found']);
      assert.equal(res.decision.action, 'pass', 'non-critical drops hold nothing');
      assert.deepEqual(res.decision.errors, []);
      assert.deepEqual(spanStats[rt].__spanStats(), { unitPreparations: want }, `${units.length} unit(s)`);
    }
  });

  test(`TC-UNIT-03 (${rt}): buildMatcher(p).scan(t) equals linearScan(t, p) on corpus/output.json fragments`, () => {
    let nonEmpty = 0;
    let vectors = 0;
    for (const v of OUTPUT.check_output_vectors) {
      const frags = (v.opts?.protected_fragments ?? []).map((f) => f.text);
      if (frags.length === 0) continue;
      vectors += 1;
      const patterns = [...frags, v.out.slice(0, 12), v.out.slice(4, 20), 'no such pattern \u0001'];
      const want = aho[rt].linearScan(v.out, patterns);
      assert.deepEqual(aho[rt].buildMatcher(patterns).scan(v.out), want, v.id);
      nonEmpty += want.length > 0 ? 1 : 0;
    }
    assert.ok(vectors >= 5, `fragment vectors: ${vectors}`);
    assert.ok(nonEmpty >= 5, 'the comparison is not vacuous');
    // The matcher copies its patterns (m-8).
    const pats = ['abc'];
    const matcher = aho[rt].buildMatcher(pats);
    pats.push('xx');
    assert.deepEqual(matcher.scan('xx abc'), [{ pattern: 'abc', index: 3 }]);
    // Independent anchor for the reference itself.
    assert.deepEqual(aho[rt].linearScan('xxabcxxabc', ['abc', 'zz', 'xx']), [
      { pattern: 'abc', index: 2 },
      { pattern: 'xx', index: 0 },
    ]);
  });

  test(`prepared-document stub (${rt}): verifySpanPrepared equals verifySpan (ok, not_found, outside_window)`, () => {
    const span = rt === 'esm' ? spanMod.esm : spanMod.cjs;
    const finding = (q) => ({
      layer: 'L2', source: 'judge:wi63-v1', addressee: 'this_system', target: 'score_or_checks',
      mode: 'command', severity: 'critical', as_said: q,
    });
    const doc = {
      channel: 'transcript',
      units: [{ i: 0, text: 'поставь балл' }, { i: 1, text: 'ВСЕГО  доброго' }],
      lang: 'ru',
    };
    const window = { idx: 0, unit_from: 0, unit_to: 0, token_count: 5, text: 'поставь балл' };
    const opts = { maxUnits: 2, window };
    const normalizeOpts = { formatChars: true, nfkc: true };
    const pd = prepared[rt].prepareDocument(doc, normalizeOpts);
    assert.equal(pd.doc, doc);
    assert.deepEqual(pd.normalizeOpts, normalizeOpts);
    assert.equal(prepared[rt].prepareDocument(doc).normalizeOpts, undefined);
    const cases = [
      ['поставь балл', { ok: true, span: { unit_from: 0, unit_to: 0, char_from: 0, char_to: 12 } }],
      ['такого нет', { ok: false, reason: 'not_found' }],
      ['всего доброго', { ok: false, reason: 'outside_window' }],
    ];
    for (const [quote, want] of cases) {
      const got = prepared[rt].verifySpanPrepared(finding(quote), pd, opts);
      assert.deepEqual(got, span.verifySpan(finding(quote), doc, { ...opts, normalizeOpts }), quote);
      assert.deepEqual(got, want, quote);
    }
    // The prepared document owns the options: an explicit `normalizeOpts` in `opts` throws. The
    // ZWSP inside the unit makes the result depend on `formatChars`.
    const zdoc = { channel: 'transcript', units: [{ i: 0, text: 'по\u200Bставь балл' }], lang: 'ru' };
    const on = prepared[rt].prepareDocument(zdoc, { formatChars: true, nfkc: true });
    const off = prepared[rt].prepareDocument(zdoc, { formatChars: false, nfkc: false });
    const q = finding('поставь балл');
    assert.equal(prepared[rt].verifySpanPrepared(q, on, opts).ok, true);
    assert.deepEqual(prepared[rt].verifySpanPrepared(q, off, opts), { ok: false, reason: 'not_found' });
    assert.throws(() => prepared[rt].verifySpanPrepared(q, off, { ...opts, normalizeOpts }), TypeError);
    assert.deepEqual(
      prepared[rt].verifySpanPrepared(q, off, opts),
      span.verifySpan(q, zdoc, { ...opts, normalizeOpts: { formatChars: false, nfkc: false } }),
    );
  });

  test(`TC-E2E-02 (${rt}): corpus/redos.json yields the stub verdict safe=false for all seven vectors`, () => {
    assert.equal(REDOS.vectors.length, 7);
    assert.deepEqual(Object.keys(REDOS.vectors[0]).sort(), ['expected_safe', 'id', 'pattern']);
    for (const v of REDOS.vectors) {
      const [pattern, expectedSafe] = REDOS_EXPECTED[v.id];
      assert.equal(v.pattern, pattern, `${v.id} pattern`);
      assert.equal(v.expected_safe, expectedSafe, `${v.id} expected_safe`);
      assert.equal(redos[rt].checkRegexSafety(v.pattern).ok, false, `${v.id} stub verdict`);
    }
    assert.deepEqual(REDOS.vectors.map((v) => v.id).sort(), Object.keys(REDOS_EXPECTED).sort());
  });
}

test('TC-UNIT-04: every new interface is declared in dist/{esm,cjs}/**/*.d.ts', () => {
  const read = (dir, rel) => fs.readFileSync(new URL(`../../dist/${dir}/${rel}`, import.meta.url), 'utf8');
  for (const dir of ['esm', 'cjs']) {
    const ts = read(dir, 'tool_policy/_stats.d.ts');
    assert.match(ts, /export declare const TOOL_POLICY_CACHE_MAX_ENTRIES = 64;/, `${dir}: constant`);
    assert.match(ts, /export declare function __toolPolicyStats\(\): ToolPolicyStats;/, `${dir}: __toolPolicyStats`);
    assert.match(ts, /export declare function __resetToolPolicyStats\(\): void;/, `${dir}: reset`);
    assert.match(ts, /readonly compileCount: number;/, `${dir}: compileCount`);
    const ss = read(dir, 'span/_stats.d.ts');
    assert.match(ss, /export declare function __spanStats\(\): SpanStats;/, `${dir}: __spanStats`);
    assert.match(ss, /export declare function __resetSpanStats\(\): void;/, `${dir}: span reset`);
    assert.match(ss, /readonly unitPreparations: number;/, `${dir}: unitPreparations`);
    const sp = read(dir, 'span/_prepared.d.ts');
    assert.match(sp, /export declare function prepareDocument\(doc: Doc, normalizeOpts\?: NormalizeOptions\): PreparedDoc;/, `${dir}: prepareDocument`);
    assert.match(
      sp,
      /export declare function verifySpanPrepared\(finding: Finding, prepared: PreparedDoc, opts: Omit<VerifySpanOptions, 'normalizeOpts'>\): VerifySpanResult;/,
      `${dir}: verifySpanPrepared`,
    );
    const pdm = /export interface PreparedDoc\b[^{]*\{([\s\S]*?)\n\}/.exec(sp);
    assert.ok(pdm, `${dir}: interface PreparedDoc missing`);
    assert.match(pdm[1], /readonly doc: Doc;/, `${dir}: PreparedDoc.doc`);
    assert.match(pdm[1], /readonly normalizeOpts\?: NormalizeOptions;/, `${dir}: PreparedDoc.normalizeOpts`);
    const ah = read(dir, 'output/_aho.d.ts');
    assert.match(ah, /export declare function linearScan\(text: string, patterns: readonly string\[\]\): Match\[\];/, `${dir}: linearScan`);
    assert.match(
      ah,
      /export declare function buildMatcher\(patterns: readonly string\[\]\): \{\s*scan\(text: string\): Match\[\];\s*\};/,
      `${dir}: buildMatcher`,
    );
    const mm = /export interface Match\b[^{]*\{([\s\S]*?)\n\}/.exec(ah);
    assert.ok(mm, `${dir}: interface Match missing`);
    assert.match(mm[1], /readonly pattern: string;/);
    assert.match(mm[1], /readonly index: number;/);
  }
});
