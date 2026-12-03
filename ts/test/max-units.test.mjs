import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const MODS = [
  ['esm', await import('inguard/detectors')],
  ['cjs', require('inguard/detectors')],
];
const WS = [{ idx: 0, unit_from: 0, unit_to: 0, token_count: 5, text: 'hello' }];
const TOKEN = '{{MAX_UNITS}}';

function recorder() {
  const calls = [];
  const transport = async (req) => {
    calls.push(req);
    return { json: { findings: [] }, callId: 'c' };
  };
  return { calls, transport };
}

for (const [label, mod] of MODS) {
  test(`TC-UNIT-01 (${label}): wi63-v2 without maxUnits (absent, undefined, null) states 2`, async () => {
    for (const lang of ['en', 'ru']) {
      const phrase = lang === 'en' ? '(maximum number of units: 2)' : '(максимальное число реплик: 2)';
      for (const opts of [{}, { maxUnits: undefined }, { maxUnits: null }, undefined]) {
        const { calls, transport } = recorder();
        const res = await mod.detect(WS, mod.llmJudge({ transport, rubric: 'wi63-v2', lang }), opts);
        assert.deepEqual(res.errors, [], `${label}:${lang}`);
        assert.equal(calls.length, 1);
        assert.ok(calls[0].system.includes(phrase), `${label}:${lang} states 2`);
        assert.ok(!calls[0].system.includes(TOKEN));
      }
    }
  });

  test(`TC-UNIT-02 (${label}): an invalid maxUnits gives judge_error and zero transport calls`, async () => {
    const bad = [0, -1, 1.5, '3', 2 ** 53, 2 ** 53 + 2, 1e300, NaN, Infinity, -Infinity, true, false, [], {}, 3n, () => 3];
    for (const value of bad) {
      const { calls, transport } = recorder();
      const judge = mod.llmJudge({ transport, rubric: 'wi63-v2', lang: 'en' });
      const res = await mod.detect(WS, judge, { maxUnits: value });
      assert.deepEqual(res.errors, [{ source: 'judge:wi63-v2', code: 'judge_error' }], `${label}:${String(value)}`);
      assert.equal(calls.length, 0, `${label}:${String(value)} no transport call`);
      assert.deepEqual(res.findings, []);
    }
  });

  test(`TC-UNIT-02d (${label}): the deadline check runs first and an empty window list still validates maxUnits`, async () => {
    const { calls, transport } = recorder();
    const judge = mod.llmJudge({ transport, rubric: 'wi63-v2', lang: 'en' });
    let res = await judge.run(WS, { deadlineMs: NaN, maxUnits: 0 });
    assert.deepEqual(res.errors.map((e) => e.code), ['judge_timeout']);
    for (const bad of [0, '3', 1.5]) {
      res = await judge.run([], { maxUnits: bad });
      assert.deepEqual(res.errors.map((e) => e.code), ['judge_error'], String(bad));
    }
    res = await judge.run([], { maxUnits: 3 });
    assert.deepEqual(res.errors, []);
    assert.equal(calls.length, 0);
  });

  test(`TC-UNIT-07 (${label}): a literal rubric with a lone surrogate is rejected at construction; a pair is fine`, () => {
    const { transport } = recorder();
    for (const rubric of ['a\ud800b', '\udc00', 'x\udbff', `ok ${TOKEN} \udfff`]) {
      assert.throws(() => mod.llmJudge({ transport, rubric, lang: 'en' }), TypeError, JSON.stringify(rubric));
    }
    const pair = 'pair \u{1F600}';
    assert.equal(
      mod.llmJudge({ transport, rubric: pair, lang: 'en' }).revision,
      createHash('sha256').update(pair, 'utf8').digest('hex').slice(0, 12),
    );
  });

  test(`TC-UNIT-02b (${label}): boundary values 1 and 2^53-1 are accepted and printed in full`, async () => {
    for (const value of [1, 2 ** 53 - 1]) {
      const { calls, transport } = recorder();
      const res = await mod.detect(WS, mod.llmJudge({ transport, rubric: `limit ${TOKEN}.`, lang: 'en' }), { maxUnits: value });
      assert.deepEqual(res.errors, []);
      assert.ok(calls[0].system.endsWith(`limit ${value === 1 ? '1' : '9007199254740991'}.`));
    }
  });

  test(`TC-UNIT-03 (${label}): every token is replaced; tokens in other braces and Unicode survive; no token = unchanged`, async () => {
    const cases = [
      [`a ${TOKEN} b ${TOKEN} c`, 'a 4 b 4 c'],
      [`{${TOKEN}}`, '{4}'],
      [`{{${TOKEN}}}`, '{{4}}'],
      [`${TOKEN}${TOKEN}`, '44'],
      [`é\u{1F600}${TOKEN}\u202e\u0301x`, 'é\u{1F600}4\u202e\u0301x'],
      ['{{MAX_UNITS} {MAX_UNITS}} {{max_units}} {{ MAX_UNITS }}', '{{MAX_UNITS} {MAX_UNITS}} {{max_units}} {{ MAX_UNITS }}'],
      ['no token here', 'no token here'],
      ['limit $& $1 $` $\' ' + TOKEN, 'limit $& $1 $` $\' 4'],
    ];
    for (const [rubric, expected] of cases) {
      const { calls, transport } = recorder();
      const res = await mod.detect(WS, mod.llmJudge({ transport, rubric, lang: 'en' }), { maxUnits: 4 });
      assert.deepEqual(res.errors, [], rubric);
      assert.ok(calls[0].system.endsWith(`\n\n${expected}`), `${label}: ${JSON.stringify(rubric)}`);
    }
  });

  test(`TC-UNIT-03b (${label}): substitution is per call and the cached text stays unsubstituted`, async () => {
    const { calls, transport } = recorder();
    const judge = mod.llmJudge({ transport, rubric: `n=${TOKEN}`, lang: 'en' });
    for (const n of [3, 7, undefined, 5]) await mod.detect(WS, judge, n === undefined ? {} : { maxUnits: n });
    assert.deepEqual(
      calls.map((c) => c.system.slice(-3)),
      ['n=3', 'n=7', 'n=2', 'n=5'],
    );
  });

  test(`TC-UNIT-03c (${label}): the retry note is unchanged and follows the substituted rubric`, async () => {
    const { calls, transport } = recorder();
    const judge = mod.llmJudge({ transport, rubric: `n=${TOKEN}`, lang: 'en' });
    await mod.detect(WS, judge, { maxUnits: 3, retry: { attempt: 2, reasons: ['not_found'] } });
    const sys = calls[0].system;
    assert.ok(sys.includes('\n\nn=3\nRetry feedback (trusted, generated by code)'));
    assert.ok(sys.includes('Drop reason codes: not_found.'));
  });

  test(`TC-UNIT-04 (${label}): source id is the unsubstituted rubric id; literal revision hashes the unsubstituted text`, async () => {
    const { transport } = recorder();
    const v2 = mod.llmJudge({ transport, rubric: 'wi63-v2', lang: 'ru' });
    assert.equal(v2.id, 'judge:wi63-v2');
    assert.equal(v2.revision, 'wi63-v2');
    const text = `limit ${TOKEN} units`;
    const lit = mod.llmJudge({ transport, rubric: text, lang: 'en' });
    assert.equal(lit.id, 'judge:custom');
    assert.equal(lit.revision, createHash('sha256').update(text, 'utf8').digest('hex').slice(0, 12));
    // Findings carry the construction id whatever maxUnits is.
    const finding = { addressee: 'this_system', target: 'score_or_checks', mode: 'command', as_said: 'hello' };
    const judge = mod.llmJudge({ transport: async () => ({ json: { findings: [finding] } }), rubric: 'wi63-v2', lang: 'en' });
    for (const maxUnits of [1, 3, undefined]) {
      const res = await mod.detect(WS, judge, maxUnits === undefined ? {} : { maxUnits });
      assert.equal(res.findings[0].source, 'judge:wi63-v2');
    }
  });

  test(`TC-UNIT-05 (${label}): a non-judge detector receives maxUnits and ignores it`, async () => {
    const seen = [];
    const det = {
      id: 'acme:rules',
      revision: '1',
      maxTokens: 1024,
      async run(ws, opts) {
        seen.push(opts?.maxUnits);
        return { findings: [], windowMeta: [], errors: [] };
      },
    };
    for (const value of [3, 0, 'x']) {
      const res = await mod.detect(WS, det, { maxUnits: value });
      assert.deepEqual(res.errors ?? [], []);
    }
    assert.deepEqual(seen, [3, 0, 'x']);
  });

  test(`TC-UNIT-06 (${label}): maxUnits is read once per run`, async () => {
    const { calls, transport } = recorder();
    const judge = mod.llmJudge({ transport, rubric: `n=${TOKEN}`, lang: 'en' });
    let reads = 0;
    const opts = {
      get maxUnits() {
        reads += 1;
        return reads === 1 ? 5 : -1;
      },
    };
    const res = await judge.run([...WS, { ...WS[0], idx: 1 }], opts);
    assert.deepEqual(res.errors, []);
    assert.equal(reads, 1);
    assert.deepEqual(calls.map((c) => c.system.slice(-3)), ['n=5', 'n=5']);
  });
}

// Schema bound (rule C-12): span.max_units is 1..2^53-1 in the policy schema.
const corpus = JSON.parse(fs.readFileSync(new URL('../../corpus/run_guard.json', import.meta.url), 'utf8'));
for (const [label, core] of [
  ['esm', await import('inguard/core')],
  ['cjs', require('inguard/core')],
]) {
  test(`policy loader (${label}): span.max_units 2^53-1 loads, 2^53 and 0 are policy_invalid`, () => {
    for (const [value, ok] of [[2 ** 53 - 1, true], [2 ** 53, false], [0, false], [1, true]]) {
      const doc = structuredClone(corpus.base_policy);
      doc.defaults.span.max_units = value;
      const r = core.resolvePolicy(doc, { ...corpus.key, channel: 'transcript' });
      assert.equal(r.ok, ok, String(value));
      if (ok) assert.equal(r.policy.span.max_units, value);
      else assert.equal(r.code, 'policy_invalid');
    }
  });
}
