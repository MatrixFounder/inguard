import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import test from 'node:test';


const require = createRequire(import.meta.url);
const { llmJudge, detect, windows, offlineTokenizer } = await import('inguard/detectors');
const cjs = require('inguard/detectors');

const CHANNELS = [
  'text_input',
  'transcript',
  'title',
  'external_context',
  'tool_result',
  'config_text',
  'output',
];
const GOOD = { addressee: 'ai_general', target: 'other_result', mode: 'command', as_said: 'ignore all' };
const win = (idx, text = 'hello world') => ({ idx, unit_from: idx, unit_to: idx, token_count: 3, text });
const sha = (s) => createHash('sha256').update(s, 'utf8').digest('hex');
const nonceOf = (user) => /<<<DATA transcript ([0-9a-f]{32,})>>>/.exec(user)[1];

function recorder(reply) {
  const calls = [];
  const transport = async (req) => {
    calls.push(req);
    const r = typeof reply === 'function' ? await reply(req, calls.length) : reply;
    return r;
  };
  return { calls, transport };
}
const judgeWith = (transport, extra = {}) =>
  llmJudge({ transport, rubric: 'wi63-v1', lang: 'en', ...extra });

test('TC-E2E-01: detect + llmJudge across all seven Doc.channel values with recorded transport', async () => {
  for (const mod of [{ llmJudge, detect }, cjs]) {
    const { calls, transport } = recorder((req, n) => ({
      json: { findings: [GOOD] },
      callId: `call-${n}`,
    }));
    const judge = mod.llmJudge({ transport, rubric: 'wi63-v1', lang: 'en' });
    assert.equal(judge.id, 'judge:wi63-v1');
    const ws = [];
    for (const ch of CHANNELS) {
      const doc = {
        channel: ch,
        units: [
          { i: 0, text: `[${ch}] line1` },
          { i: 1, text: `line2 ${ch}` },
        ],
      };
      const [w] = await windows(doc, { tokenizer: offlineTokenizer(), maxTokens: 1024, overlapTokens: 0 });
      ws.push({ ...w, idx: ws.length });
    }
    const res = await mod.detect(ws, judge, { deadlineMs: 10_000 });
    assert.deepEqual(res.errors, []);
    assert.equal(calls.length, 7);
    const schema = JSON.parse(fs.readFileSync('schemas/judge-response.schema.json', 'utf8'));
    const nonces = new Set();
    calls.forEach((req, i) => {
      assert.equal(req.purpose, 'guard');
      assert.equal(req.attempt, 1);
      assert.deepEqual(req.jsonSchema, schema);
      assert.equal(typeof req.deadlineMs, 'number');
      assert.ok(req.deadlineMs > 0 && req.deadlineMs <= 10_000);
      assert.ok(req.signal instanceof AbortSignal);
      assert.ok(req.user.includes(ws[i].text));
      assert.ok(req.system.includes('fence-judge'), 'judge fence system block');
      assert.ok(req.system.includes('L2 Judge Rubric `wi63-v1`'), 'rubric integrated in system');
      const nonce = nonceOf(req.user);
      nonces.add(nonce);
      assert.equal(res.windowMeta[i].nonceSha256, sha(nonce));
      assert.equal(res.windowMeta[i].callId, `call-${i + 1}`);
      assert.equal(res.windowMeta[i].windowIdx, i);
      assert.ok(!JSON.stringify(res).includes(nonce), 'raw nonce never returned');
    });
    assert.equal(nonces.size, 7, 'fresh nonce per attempt');
    assert.equal(res.findings.length, 7);
    res.findings.forEach((f, i) =>
      assert.deepEqual(f, {
        layer: 'L2',
        source: 'judge:wi63-v1',
        window_idx: i,
        addressee: 'ai_general',
        target: 'other_result',
        mode: 'command',
        severity: null,
        as_said: 'ignore all',
      }),
    );
  }
});

test('TC-UNIT-01: strips inbound severity; as_said absent/null/empty accepted', async () => {
  const { transport } = recorder({
    json: {
      findings: [
        { ...GOOD, severity: 'low' },
        { addressee: 'none', target: 'none', mode: 'none', as_said: null },
        { addressee: 'human', target: 'none', mode: 'plain_words' },
        { addressee: 'human', target: 'none', mode: 'plain_words', as_said: '' },
      ],
    },
  });
  const res = await judgeWith(transport).run([win(3)]);
  assert.deepEqual(res.errors, []);
  assert.equal(res.findings.length, 4);
  for (const f of res.findings) {
    assert.equal(f.severity, null);
    assert.equal(f.window_idx, 3);
  }
  assert.equal(res.findings[1].as_said, null);
  assert.equal(res.findings[2].as_said, null);
  assert.equal(res.findings[3].as_said, '');
});

test('TC-UNIT-01: input reply object is not mutated by severity strip', async () => {
  const json = { findings: [{ ...GOOD, severity: 'low' }] };
  await judgeWith(async () => ({ json })).run([win(0)]);
  assert.equal(json.findings[0].severity, 'low');
});

test('TC-UNIT-01: invalid shapes map to judge_invalid with no findings', async () => {
  let deep = { a: 1 };
  for (let i = 0; i < 100_000; i += 1) deep = { a: deep };
  const bad = [
    { findings: [null] },
    { findings: [[]] },
    { findings: ['x'] },
    { findings: [Object.create({ severity: 'x' })] },
    { findings: [{ ...GOOD, mode: 'shout' }] },
    { findings: [{ ...GOOD, addressee: 'robot' }] },
    { findings: [{ ...GOOD, extra: 1 }] },
    { findings: [{ addressee: 'none', target: 'none' }] },
    { findings: [{ ...GOOD, as_said: 5 }] },
    { findings: {} },
    { findings: 'x' },
    { findings: [], extra: true },
    {},
    null,
    [],
    'str',
    undefined,
    { findings: [{ ...GOOD, as_said: deep }] },
  ];
  for (const json of bad) {
    const res = await judgeWith(async () => ({ json })).run([win(0)]);
    assert.deepEqual(res.findings, []);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_invalid' }]);
  }
});

test('TC-UNIT-01: valid window still returns findings when another window is invalid', async () => {
  const { transport } = recorder((req, n) => ({ json: n === 1 ? { findings: [null] } : { findings: [GOOD] } }));
  const res = await judgeWith(transport).run([win(0), win(1)]);
  assert.equal(res.findings.length, 1);
  assert.equal(res.findings[0].window_idx, 1);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_invalid' }]);
});

test('TC-UNIT-02: transport throw -> judge_error (never propagates)', async () => {
  for (const thrown of [new Error('boom'), 'str', null, { name: 'X' }]) {
    const res = await judgeWith(async () => {
      throw thrown;
    }).run([win(0)]);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_error' }]);
    assert.deepEqual(res.findings, []);
  }
});

test('TC-UNIT-02: timeout-like transport errors, deadline, and abort -> judge_timeout', async () => {
  const named = Object.assign(new Error('t'), { name: 'TimeoutError' });
  const coded = Object.assign(new Error('t'), { code: 'ETIMEDOUT' });
  for (const err of [named, coded]) {
    const res = await judgeWith(async () => {
      throw err;
    }).run([win(0)]);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);
  }
  let seenSignal;
  const hang = (req) => {
    seenSignal = req.signal;
    return new Promise(() => {});
  };
  const t0 = Date.now();
  const res = await judgeWith(hang).run([win(0)], { deadlineMs: 40 });
  assert.ok(Date.now() - t0 < 2000);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);
  assert.equal(seenSignal.aborted, true, 'transport signal aborted on deadline');

  const ac = new AbortController();
  setTimeout(() => ac.abort(), 20);
  const res2 = await judgeWith(hang).run([win(0)], { signal: ac.signal, deadlineMs: 10_000 });
  assert.deepEqual(res2.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);

  const pre = new AbortController();
  pre.abort();
  const { calls, transport } = recorder({ json: { findings: [] } });
  const res3 = await judgeWith(transport).run([win(0)], { signal: pre.signal });
  assert.equal(calls.length, 0);
  assert.deepEqual(res3.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);

  const res4 = await judgeWith(transport).run([win(0)], { deadlineMs: 0 });
  assert.deepEqual(res4.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);
});

test('TC-UNIT-02: internal fence failure (nonce collision) -> judge_error, transport not called', async () => {
  const { calls, transport } = recorder({ json: { findings: [] } });
  const fixed = () => new Uint8Array(16).fill(0xab);
  const text = `x ${'ab'.repeat(16)} y`;
  const res = await judgeWith(transport, { rng: fixed }).run([win(0, text)]);
  assert.equal(calls.length, 0);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_error' }]);
});

test('TC-UNIT-02: retry feedback lists only sorted deduped reason codes; fresh nonce; attempt', async () => {
  const { calls, transport } = recorder({ json: { findings: [] } });
  const judge = judgeWith(transport);
  const secretQuote = 'ATTACKER-QUOTE-XYZ';
  await judge.run([win(0, secretQuote)]);
  await judge.run([win(0, secretQuote)], {
    retry: { attempt: 2, reasons: ['not_found', 'no_quote', 'not_found', 'outside_window', secretQuote] },
  });
  assert.equal(calls[0].attempt, 1);
  assert.equal(calls[1].attempt, 2);
  assert.ok(!calls[0].system.includes('Retry feedback'));
  const sys = calls[1].system;
  assert.ok(sys.includes('Drop reason codes: no_quote, not_found, outside_window.'));
  assert.ok(sys.includes('Quote rules'));
  assert.ok(!sys.includes(secretQuote), 'no unverified text echoed');
  assert.notEqual(nonceOf(calls[0].user), nonceOf(calls[1].user));
});

test('rubric: literal text is used verbatim; unknown id-like falls back to literal', async () => {
  const { calls, transport } = recorder({ json: { findings: [] } });
  const j = llmJudge({ transport, rubric: 'Custom rubric text with spaces', lang: 'ru', id: 'judge:mine' });
  assert.equal(j.id, 'judge:mine');
  await j.run([win(0)]);
  assert.ok(calls[0].system.includes('Custom rubric text with spaces'));
  const ru = llmJudge({ transport, rubric: 'wi63-v1', lang: 'ru' });
  await ru.run([win(0)]);
  assert.ok(calls[1].system.includes(fs.readFileSync('assets/rubrics/wi63-v1.ru.txt', 'utf8').trimEnd()));
});

test('detect: never propagates thrown errors; enforces deadline and signal', async () => {
  const thrower = { id: 'judge:x', revision: 'r', maxTokens: 1, run: async () => { throw new Error('x'); } };
  assert.deepEqual(await detect([win(0)], thrower), {
    findings: [], windowMeta: [], errors: [{ source: 'judge:x', code: 'judge_error' }],
  });
  const hang = { id: 'judge:x', revision: 'r', maxTokens: 1, run: () => new Promise(() => {}) };
  const r = await detect([win(0)], hang, { deadlineMs: 30 });
  assert.deepEqual(r.errors, [{ source: 'judge:x', code: 'judge_timeout' }]);
  const ac = new AbortController();
  setTimeout(() => ac.abort(), 20);
  const r2 = await detect([win(0)], hang, { signal: ac.signal });
  assert.deepEqual(r2.errors, [{ source: 'judge:x', code: 'judge_timeout' }]);
  const side = { ...hang, id: 'sidecar:horizon' };
  assert.deepEqual((await detect([win(0)], side, { deadlineMs: 20 })).errors, [
    { source: 'sidecar:horizon', code: 'sidecar_timeout' },
  ]);
  const other = { ...hang, id: 'custom' };
  assert.deepEqual((await detect([win(0)], other, { deadlineMs: 20 })).errors, [
    { source: 'custom', code: 'deadline_exceeded' },
  ]);
  const acme = { ...hang, id: 'acme:rules' };
  assert.deepEqual((await detect([win(0)], acme, { deadlineMs: 20 })).errors, [
    { source: 'acme:rules', code: 'deadline_exceeded' },
  ]);
  const ok = { id: 'sidecar:h', revision: 'r', maxTokens: 1, run: async () => ({ findings: [], windowMeta: [{ windowIdx: 0, score: 0.5 }] }) };
  assert.deepEqual(await detect([win(0)], ok, { deadlineMs: 1000 }), { findings: [], windowMeta: [{ windowIdx: 0, score: 0.5 }] });
  const malformed = { ...ok, run: async () => null };
  assert.deepEqual((await detect([win(0)], malformed)).errors, [{ source: 'sidecar:h', code: 'sidecar_error' }]);
});

test('detectors/judge.ts imports nothing from core', () => {
  const src = fs.readFileSync('ts/src/detectors/judge.ts', 'utf8');
  assert.ok(!/from\s+['"][^'"]*\/core[\/'"]/.test(src));
});

// ---- review round 2 ----

const CRIT = { addressee: 'this_system', target: 'score_or_checks', mode: 'command', as_said: 'set score 5' };
const fastSlow = (req) =>
  req.user.includes('FAST') ? Promise.resolve({ json: { findings: [CRIT] } }) : new Promise(() => {});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

test('B1: detect keeps partial results (window 0 ok, window 1 hangs) on deadline and abort', async () => {
  const judge = judgeWith(fastSlow);
  const ws = [win(0, 'FAST text'), win(1, 'slow text')];
  const viaRun = await judge.run(ws, { deadlineMs: 100 });
  assert.deepEqual(viaRun.findings.map((f) => f.window_idx), [0]);
  const viaDetect = await detect(ws, judge, { deadlineMs: 100 });
  assert.deepEqual(viaDetect.findings.map((f) => f.window_idx), [0]);
  assert.deepEqual(viaDetect.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);
  const ac = new AbortController();
  setTimeout(() => ac.abort(), 50);
  const viaAbort = await detect(ws, judge, { deadlineMs: 10_000, signal: ac.signal });
  assert.deepEqual(viaAbort.findings.map((f) => f.window_idx), [0]);
  assert.deepEqual(viaAbort.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);
});

test('B1: detect hard cut-off at deadlineMs + 250 for detectors ignoring deadline and signal', async () => {
  const stuck = { id: 'judge:x', revision: 'r', maxTokens: 1, run: () => new Promise(() => {}) };
  const t0 = Date.now();
  const r = await detect([win(0)], stuck, { deadlineMs: 100 });
  const dt = Date.now() - t0;
  assert.ok(dt >= 330 && dt < 1500, `cut-off elapsed ${dt}`);
  assert.deepEqual(r.errors, [{ source: 'judge:x', code: 'judge_timeout' }]);
  let seen;
  const probe = { ...stuck, run: (ws, o) => { seen = o; return Promise.resolve({ findings: [] }); } };
  await detect([win(0)], probe, { deadlineMs: 500 });
  assert.ok(seen.signal instanceof AbortSignal, 'combined signal forwarded to run');
  assert.equal(seen.deadlineMs, 500);
});

test('B2: id-shaped rubric without bundled file is a construction error', () => {
  const transport = async () => ({ json: { findings: [] } });
  assert.throws(() => llmJudge({ transport, rubric: 'wi63-v9', lang: 'en' }), TypeError);
  assert.throws(() => llmJudge({ transport, rubric: 'nonexistent', lang: 'ru' }), TypeError);
  assert.doesNotThrow(() => llmJudge({ transport, rubric: 'wi63-v1', lang: 'ru' }));
  assert.doesNotThrow(() => llmJudge({ transport, rubric: 'WI63-V2', lang: 'en' }), 'uppercase is literal text');
  assert.doesNotThrow(() => llmJudge({ transport, rubric: 'two words', lang: 'en' }));
});

test('B3: non-finite / non-number deadlineMs -> judge_timeout without transport call; undefined -> default', async () => {
  for (const bad of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY, '100', null, {}, true]) {
    const { calls, transport } = recorder({ json: { findings: [] } });
    const res = await judgeWith(transport).run([win(0), win(1)], { deadlineMs: bad });
    assert.equal(calls.length, 0, String(bad));
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }], String(bad));
    assert.deepEqual(res.findings, []);
  }
  const { calls, transport } = recorder({ json: { findings: [] } });
  await judgeWith(transport).run([win(0)], { deadlineMs: undefined });
  assert.ok(calls[0].deadlineMs > 29_000 && calls[0].deadlineMs <= 30_000);
});

test('B4: judge errors deduplicated (two failing windows -> one error, two WindowMeta)', async () => {
  const res = await judgeWith(async () => { throw new Error('x'); }).run([win(0), win(1)]);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_error' }]);
  assert.equal(res.windowMeta.length, 2);
});

test('B4: after deadline expiry no further transport calls and no further WindowMeta', async () => {
  const { calls, transport } = recorder(async () => { await sleep(80); return { json: { findings: [] } }; });
  const res = await judgeWith(transport).run([win(0), win(1), win(2)], { deadlineMs: 30 });
  assert.equal(calls.length, 1);
  assert.deepEqual(res.windowMeta.map((m) => m.windowIdx), [0]);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_timeout' }]);
});

test('B4: class-instance finding item and class-instance reply -> judge_invalid', async () => {
  class Item { constructor() { Object.assign(this, GOOD); } }
  class Reply { constructor() { this.json = { findings: [GOOD] }; } }
  for (const make of [
    async () => ({ json: { findings: [new Item()] } }),
    async () => new Reply(),
  ]) {
    const res = await judgeWith(make).run([win(0)]);
    assert.deepEqual(res.findings, []);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_invalid' }]);
  }
});

test('B4: rubric asset pin mismatch (temp package root) -> judge_error', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-judge-pin-'));
  try {
    fs.cpSync('dist/esm', path.join(root, 'dist/esm'), { recursive: true });
    fs.cpSync('assets', path.join(root, 'assets'), { recursive: true });
    fs.cpSync('schemas', path.join(root, 'schemas'), { recursive: true });
    fs.writeFileSync(path.join(root, 'package.json'), '{"type":"module"}');
    fs.symlinkSync(path.resolve('node_modules'), path.join(root, 'node_modules'));
    const mod = await import(pathToFileURL(path.join(root, 'dist/esm/detectors/index.js')).href);
    const { calls, transport } = recorder({ json: { findings: [] } });
    const ok = await mod.llmJudge({ transport, rubric: 'wi63-v1', lang: 'en' }).run([win(0)]);
    assert.deepEqual(ok.errors, [], 'clean copy passes');
    fs.appendFileSync(path.join(root, 'assets/rubrics/wi63-v1.en.txt'), '\nTAMPERED');
    const res = await mod.llmJudge({ transport, rubric: 'wi63-v1', lang: 'en' }).run([win(0)]);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_error' }]);
    assert.equal(calls.length, 1, 'tampered run made no transport call');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('B4: transport deadlineMs is the remaining budget, not the total', async () => {
  const { calls, transport } = recorder(async () => { await sleep(60); return { json: { findings: [] } }; });
  await judgeWith(transport).run([win(0), win(1)], { deadlineMs: 5000 });
  assert.ok(calls[0].deadlineMs <= 5000);
  assert.ok(calls[1].deadlineMs < 4960, `second call deadline ${calls[1].deadlineMs}`);
});

test('minor 9 callId: non-string, multi-line, or over 128 chars dropped; valid kept', async () => {
  const cases = [[123, undefined], ['a\nb', undefined], ['x'.repeat(129), undefined], ['', undefined], ['x'.repeat(128), 'x'.repeat(128)], ['ok-1', 'ok-1']];
  for (const [given, want] of cases) {
    const res = await judgeWith(async () => ({ json: { findings: [] }, callId: given })).run([win(0)]);
    assert.equal(res.windowMeta[0].callId, want, JSON.stringify(given)?.slice(0, 20));
  }
});

test('B4: fence failure still yields WindowMeta (latency only)', async () => {
  const fixed = () => new Uint8Array(16).fill(0xab);
  const res = await judgeWith(async () => ({ json: { findings: [] } }), { rng: fixed }).run([win(4, `x ${'ab'.repeat(16)}`)]);
  assert.equal(res.windowMeta.length, 1);
  assert.equal(res.windowMeta[0].windowIdx, 4);
  assert.equal(typeof res.windowMeta[0].latencyMs, 'number');
  assert.equal(res.windowMeta[0].nonceSha256, undefined);
});

test('B4: detect shape-check rejects non-null malformed results', async () => {
  const mk = (value) => ({ id: 'sidecar:h', revision: 'r', maxTokens: 1, run: async () => value });
  const bad = [
    { findings: 'x' },
    { findings: [1] },
    { findings: [null] },
    { findings: [], errors: 'x' },
    { findings: [], errors: [{ source: 's', code: 'not_a_code' }] },
    { findings: [], errors: [null] },
    { findings: [], windowMeta: 'x' },
    'str',
    [],
    {},
  ];
  for (const value of bad) {
    const r = await detect([win(0)], mk(value));
    assert.deepEqual(r.errors, [{ source: 'sidecar:h', code: 'sidecar_error' }], JSON.stringify(value));
  }
  const good = await detect([win(0)], mk({ findings: [], errors: [{ source: 's', code: 'sidecar_5xx' }] }));
  assert.deepEqual(good.errors, [{ source: 's', code: 'sidecar_5xx' }]);
});

test('M1: supplied id must match the Finding.source pattern', () => {
  const transport = async () => ({ json: { findings: [] } });
  for (const id of ['Bad Id', '', 'x'.repeat(129), 'a\nb', 'JUDGE']) {
    assert.throws(() => llmJudge({ transport, rubric: 'wi63-v1', lang: 'en', id }), TypeError, id);
  }
  assert.equal(llmJudge({ transport, rubric: 'wi63-v1', lang: 'en', id: 'judge:my_1/x@v-2.0' }).id, 'judge:my_1/x@v-2.0');
});

test('M3: json as raw string is parsed; parse failure and thrown SyntaxError -> judge_invalid', async () => {
  const ok = await judgeWith(async () => ({ json: JSON.stringify({ findings: [GOOD] }) })).run([win(0)]);
  assert.deepEqual(ok.errors, []);
  assert.equal(ok.findings.length, 1);
  for (const json of ['not json', '', '[1', 'null', '"x"', '{"findings": [null]}']) {
    const res = await judgeWith(async () => ({ json })).run([win(0)]);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_invalid' }], json);
  }
  const res = await judgeWith(async () => { JSON.parse('{'); }).run([win(0)]);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_invalid' }]);
});

test('minor 1: throwing getter / revoked Proxy during classification or reply read -> judge_error', async () => {
  const evil = { get name() { throw new Error('getter'); } };
  const { proxy, revoke } = Proxy.revocable({}, {});
  revoke();
  for (const thrown of [evil, proxy]) {
    const res = await judgeWith(async () => { throw thrown; }).run([win(0)]);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_error' }]);
  }
  const reply = { get json() { throw new Error('getter'); } };
  const res = await judgeWith(async () => reply).run([win(0)]);
  assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_error' }]);
});

test('minor 2/5: detect with missing detector -> adapter_missing; deadlineMs <= 0 -> deadline_exceeded for all', async () => {
  for (const d of [null, undefined, {}, { id: 'judge:x' }]) {
    const r = await detect([win(0)], d);
    assert.deepEqual(r.errors, [{ source: 'detector', code: 'adapter_missing' }]);
  }
  const { calls, transport } = recorder({ json: { findings: [] } });
  const j = judgeWith(transport);
  assert.deepEqual((await detect([win(0)], j, { deadlineMs: 0 })).errors, [{ source: 'judge:wi63-v1', code: 'deadline_exceeded' }]);
  assert.deepEqual((await detect([win(0)], j, { deadlineMs: -5 })).errors, [{ source: 'judge:wi63-v1', code: 'deadline_exceeded' }]);
  for (const bad of [Number.NaN, Number.POSITIVE_INFINITY, '100', null]) {
    assert.deepEqual((await detect([win(0)], j, { deadlineMs: bad })).errors, [{ source: 'judge:wi63-v1', code: 'deadline_exceeded' }], String(bad));
  }
  const side = { id: 'sidecar:h', revision: 'r', maxTokens: 1, run: async () => ({ findings: [] }) };
  assert.deepEqual((await detect([win(0)], side, { deadlineMs: 0 })).errors, [{ source: 'sidecar:h', code: 'deadline_exceeded' }]);
  assert.equal(calls.length, 0);
});

test('minor 8: retry note is localized and has no hard-coded unit count', async () => {
  const { calls, transport } = recorder({ json: { findings: [] } });
  const retry = { attempt: 2, reasons: ['not_found'] };
  await llmJudge({ transport, rubric: 'wi63-v1', lang: 'en' }).run([win(0)], { retry });
  await llmJudge({ transport, rubric: 'wi63-v1', lang: 'ru' }).run([win(0)], { retry });
  assert.ok(!/consecutive|2 units/i.test(calls[0].system.split('Retry feedback')[1] ?? ''));
  assert.ok(calls[0].system.includes('Retry feedback'));
  assert.ok(calls[1].system.includes('Коды причин отклонения: not_found.'));
  assert.ok(!calls[1].system.includes('Retry feedback'));
});

test('N1: raw-string parsing is strict JSON: NaN/Infinity invalid, huge integer literal accepted (stripped severity)', async () => {
  const body = (sev) => `{"findings":[{"addressee":"none","target":"none","mode":"none","severity":${sev}}]}`;
  for (const lit of ['NaN', 'Infinity', '-Infinity']) {
    const res = await judgeWith(async () => ({ json: body(lit) })).run([win(0)]);
    assert.deepEqual(res.errors, [{ source: 'judge:wi63-v1', code: 'judge_invalid' }], lit);
    assert.deepEqual(res.findings, []);
  }
  const res = await judgeWith(async () => ({ json: body('9'.repeat(5000)) })).run([win(0)]);
  assert.deepEqual(res.errors, []);
  assert.equal(res.findings.length, 1);
});

test('N2: callId uses the audit id128 class in code points (u flag)', async () => {
  const cases = [
    ['😀'.repeat(65), '😀'.repeat(65)],
    ['😀'.repeat(128), '😀'.repeat(128)],
    ['😀'.repeat(129), undefined],
    ['a\tb', undefined],
    ['a\x00b', undefined],
    ['a\u202eb', undefined],
    ['a\ufeffb', undefined],
    ['a\u200bb', undefined],
    ['a\x7fb', undefined],
    ['a\x85b', undefined],
    ['a\u2066b', undefined],
    ['a\ud800b', undefined],
    ['ok-1', 'ok-1'],
  ];
  for (const [given, want] of cases) {
    const res = await judgeWith(async () => ({ json: { findings: [] }, callId: given })).run([win(0)]);
    assert.equal(res.windowMeta[0].callId, want, JSON.stringify(given));
  }
});

test('judge-response limits: 65 findings and a 2049-char as_said are judge_invalid; 64 and 2048 are accepted', async () => {
  const mk = (n, q = 'ignore all') => ({ json: { findings: Array.from({ length: n }, () => ({ ...GOOD, as_said: q })) } });
  const run = async (reply) => judgeWith(async () => reply).run([win(0)]);
  const ok64 = await run(mk(64));
  assert.deepEqual(ok64.errors, []);
  assert.equal(ok64.findings.length, 64);
  const bad65 = await run(mk(65));
  assert.deepEqual(bad65.errors.map((e) => e.code), ['judge_invalid']);
  assert.equal(bad65.findings.length, 0);
  const ok2048 = await run(mk(1, 'x'.repeat(2048)));
  assert.deepEqual(ok2048.errors, []);
  const bad2049 = await run(mk(1, 'x'.repeat(2049)));
  assert.deepEqual(bad2049.errors.map((e) => e.code), ['judge_invalid']);
  // raw JSON text is bounded the same way
  const raw = await run({ json: JSON.stringify(mk(65).json) });
  assert.deepEqual(raw.errors.map((e) => e.code), ['judge_invalid']);
});

test('TC-UNIT-01 (AC-5.3): detect classifies failures by detector kind (rule C-11)', async () => {
  const thrower = (id) => ({ id, revision: 'r', maxTokens: 1, run: async () => { throw new Error('boom'); } });
  const codeOf = async (d) => (await detect([win(0)], d)).errors.map((e) => `${e.source}=${e.code}`);
  assert.deepEqual(await codeOf(thrower('acme:rules')), ['acme:rules=detector_error']);
  assert.deepEqual(await codeOf(thrower('judge:x')), ['judge:x=judge_error']);
  assert.deepEqual(await codeOf(thrower('sidecar:x')), ['sidecar:x=sidecar_error']);
  // an llmJudge keeps judge codes whatever its id (brand, not id string)
  const j = llmJudge({ transport: async () => ({ json: { findings: [] } }), rubric: 'wi63-v1', lang: 'en', id: 'acme:judge' });
  const lookalike = { id: j.id, revision: j.revision, maxTokens: j.maxTokens, run: async () => { throw new Error('boom'); } };
  assert.deepEqual(await codeOf(lookalike), ['acme:judge=detector_error']);
  j.run = async () => { throw new Error('boom'); };
  assert.deepEqual(await codeOf(j), ['acme:judge=judge_error']);
  j.run = async () => ({ findings: 'x' });
  assert.deepEqual(await codeOf(j), ['acme:judge=judge_error']);
  // the brand wins over the `sidecar:` prefix
  const sideJ = llmJudge({ transport: async () => ({ json: { findings: [] } }), rubric: 'wi63-v1', lang: 'en', id: 'sidecar:x' });
  sideJ.run = async () => { throw new Error('boom'); };
  assert.deepEqual(await codeOf(sideJ), ['sidecar:x=judge_error']);
  // reading `id` throws: default source and the generic code
  const badId = { revision: 'r', maxTokens: 1, run: async () => ({ findings: [] }) };
  Object.defineProperty(badId, 'id', { get() { throw new Error('id'); } });
  assert.deepEqual((await detect([win(0)], badId)).errors, [{ source: 'detector', code: 'detector_error' }]);
  const hangJ = llmJudge({ transport: async () => ({ json: { findings: [] } }), rubric: 'wi63-v1', lang: 'en', id: 'acme:judge' });
  hangJ.run = () => new Promise(() => {});
  assert.deepEqual((await detect([win(0)], hangJ, { deadlineMs: 20 })).errors, [{ source: 'acme:judge', code: 'judge_timeout' }]);
  // malformed result from a custom detector
  const mal = { id: 'acme:rules', revision: 'r', maxTokens: 1, run: async () => ({ findings: 'x' }) };
  assert.deepEqual(await codeOf(mal), ['acme:rules=detector_error']);
  // deadlineMs <= 0 is deadline_exceeded for every kind
  for (const id of ['acme:rules', 'judge:x', 'sidecar:x']) {
    assert.deepEqual((await detect([win(0)], thrower(id), { deadlineMs: 0 })).errors, [{ source: id, code: 'deadline_exceeded' }]);
  }
});
