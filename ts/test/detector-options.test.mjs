import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';

// corpus/detector_options.json through the option validators. Task 002-08 asserts `expected_model_sha256`
// (validator and both constructors); Task 002-13 asserts `revision` and `max_tokens`.
const corpus = JSON.parse(fs.readFileSync(new URL('../../corpus/detector_options.json', import.meta.url), 'utf8'));
const opts = await import(new URL('../../dist/esm/detectors/_options.js', import.meta.url).href);
const { httpDetector, sidecarTokenizer } = await import('inguard/detectors');

const VALIDATORS = {
  revision: opts.checkRevision,
  max_tokens: opts.checkMaxTokens,
  expected_model_sha256: opts.checkExpectedModelSha256,
};
const CONSTRUCTORS = {
  revision: ['llm_judge', 'http_detector'],
  max_tokens: ['llm_judge', 'http_detector'],
  expected_model_sha256: ['http_detector', 'sidecar_tokenizer'],
  allow_insecure_http: ['http_detector', 'sidecar_tokenizer'],
  detector_id: ['llm_judge'],
  auth_token: ['http_detector', 'sidecar_tokenizer'],
  max_batch: ['http_detector', 'sidecar_tokenizer'],
  max_body_bytes: ['http_detector', 'sidecar_tokenizer'],
  model: ['http_detector'],
  timeout_ms: ['http_detector', 'sidecar_tokenizer'],
};
const HEX = '0123456789abcdef'.repeat(4);
const cp = (s) => [...s].length;
// [option, label, predicate on value, expected]
const FORMS = [
  ['revision', 'plain', (v) => v === 'r1', 'accepted'],
  ['revision', '128 cp astral', (v) => typeof v === 'string' && cp(v) === 128 && v.length > 128 && !/[\n\u2028\u001c\u200b]/.test(v), 'accepted'],
  ['revision', 'empty', (v) => v === '', 'rejected'],
  ['revision', '129 cp', (v) => typeof v === 'string' && cp(v) === 129 && !/[\n\u2028\u001c\u200b]/.test(v), 'rejected'],
  ['revision', 'U+2028', (v) => v === 'a\u2028b', 'rejected'],
  ['revision', 'U+001C', (v) => v === 'a\u001cb', 'rejected'],
  ['revision', 'LF', (v) => v === 'a\nb', 'rejected'],
  ['revision', 'U+200B', (v) => v === 'a\u200bb', 'rejected'],
  ['revision', 'trailing LF', (v) => v === 'r1\n', 'rejected'],
  ['revision', 'null (absent)', (v) => v === null, 'accepted'],
  ['max_tokens', 'null (rejected)', (v) => v === null, 'rejected'],
  ['detector_id', 'null (absent)', (v) => v === null, 'accepted'],
  ['auth_token', 'null (absent)', (v) => v === null, 'accepted'],
  ['max_batch', 'null (rejected)', (v) => v === null, 'rejected'],
  ['max_body_bytes', 'null (rejected)', (v) => v === null, 'rejected'],
  ['timeout_ms', 'null', (v) => v === null, 'rejected'],
  ['timeout_ms', '0', (v) => v === 0, 'rejected'],
  ['timeout_ms', '-1', (v) => v === -1, 'rejected'],
  ['timeout_ms', '1.5', (v) => v === 1.5, 'rejected'],
  ['timeout_ms', 'unsafe integer 2^53', (v) => v === 9007199254740992, 'rejected'],
  ['timeout_ms', 'true', (v) => v === true, 'rejected'],
  ['timeout_ms', '"5000"', (v) => v === '5000', 'rejected'],
  ['timeout_ms', '1', (v) => v === 1, 'accepted'],
  ['timeout_ms', 'max safe integer (above 2^31-1)', (v) => v === 9007199254740991, 'rejected'],
  ['timeout_ms', '2^31-1', (v) => v === 2147483647, 'accepted'],
  ['timeout_ms', '2^31', (v) => v === 2147483648, 'rejected'],
  ...['max_batch', 'max_body_bytes'].flatMap((o) => [
    [o, '1e300', (v) => v === 1e300, 'rejected'],
    [o, '2^53', (v, id) => v === 2 ** 53 && id.endsWith(':2^53'), 'rejected'],
    [o, '2^53+1 integer literal', (v, id) => id.endsWith(':2^53+1'), 'rejected'],
    [o, '2^53-1', (v) => v === 2 ** 53 - 1, 'accepted'],
  ]),
  ['model', 'trailing LF', (v) => v === 'm\n', 'rejected'],
  ['auth_token', 'trailing LF', (v) => v === 'tok\n', 'rejected'],
  ['auth_token', 'plain', (v) => v === 'tok123', 'accepted'],
  ['detector_id', 'trailing LF', (v) => v === 'judge:x\n', 'rejected'],
  ['detector_id', 'plain', (v) => v === 'judge:x', 'accepted'],
  ['model', 'plain', (v) => v === 'm', 'accepted'],
  ['model', 'null', (v) => v === null, 'rejected'],
  ['model', 'number', (v) => v === 5, 'rejected'],
  ['model', 'empty', (v) => v === '', 'rejected'],
  ['model', 'newline', (v) => v === 'a\nb', 'rejected'],
  ['model', '128 cp astral', (v) => typeof v === 'string' && cp(v) === 128 && v.length === 256, 'accepted'],
  ['model', '129 cp astral', (v) => typeof v === 'string' && cp(v) === 129 && v.length === 258, 'rejected'],
  ['model', 'astral', (v) => v === 'a\ud83d\ude00b', 'accepted'],
  ['max_tokens', '1024', (v) => v === 1024, 'accepted'],
  ['max_tokens', 'max safe integer', (v) => v === 9007199254740991, 'accepted'],
  ['max_tokens', '0', (v) => v === 0, 'rejected'],
  ['max_tokens', '-1', (v) => v === -1, 'rejected'],
  ['max_tokens', '1.5', (v) => v === 1.5, 'rejected'],
  ['max_tokens', 'true', (v) => v === true, 'rejected'],
  ['max_tokens', '"5"', (v) => v === '5', 'rejected'],
  ['max_tokens', 'unsafe integer 2^53', (v) => v === 9007199254740992, 'rejected'],
  ['expected_model_sha256', 'lowercase 64', (v) => v === HEX, 'accepted'],
  ['expected_model_sha256', 'uppercase 64', (v) => v === HEX.toUpperCase(), 'rejected'],
  ['expected_model_sha256', 'leading space', (v) => v === ` ${HEX}`, 'rejected'],
  ['expected_model_sha256', '63 hex', (v) => v === HEX.slice(0, 63), 'rejected'],
  ['expected_model_sha256', 'number 123', (v) => v === 123, 'rejected'],
  ['expected_model_sha256', 'trailing LF', (v) => v === `${HEX}\n`, 'rejected'],
  ['expected_model_sha256', '65 hex', (v) => v === `${HEX}0`, 'rejected'],
  ['expected_model_sha256', 'JSON null (absent)', (v) => v === null, 'accepted'],
];
// constructor-only vectors: [option, label, predicate on the whole vector, expected]
const CTOR_ONLY = [
  ['allow_insecure_http', 'null + https', (v) => v.value === null && v.url === 'https://example.com', 'accepted'],
  ['allow_insecure_http', 'null + remote http (S10, off)', (v) => v.value === null && v.url === 'http://10.0.0.5', 'rejected'],
];

test('TC-UNIT-01: detector_options corpus holds every required form once per constructor', () => {
  assert.deepEqual(Object.keys(corpus), ['vectors']);
  const ids = corpus.vectors.map((v) => v.id);
  assert.equal(new Set(ids).size, ids.length, 'duplicate ids');
  for (const v of corpus.vectors) {
    // `url` is present exactly on the constructor-only `allow_insecure_http` vectors
    const keys = v.option === 'allow_insecure_http' ? ['constructor', 'expected', 'id', 'option', 'url', 'value'] : ['constructor', 'expected', 'id', 'option', 'value'];
    assert.deepEqual(Object.keys(v).sort(), keys, v.id);
    assert.ok(['llm_judge', 'http_detector', 'sidecar_tokenizer'].includes(v.constructor), v.id);
    assert.ok(Object.keys(CONSTRUCTORS).includes(v.option), v.id);
    assert.ok(['accepted', 'rejected'].includes(v.expected), v.id);
    assert.ok(CONSTRUCTORS[v.option].includes(v.constructor), `${v.id}: option ${v.option} not on ${v.constructor}`);
  }
  let total = 0;
  for (const [option, label, pred, expected] of FORMS) {
    for (const ctor of CONSTRUCTORS[option]) {
      const n = corpus.vectors.filter((v) => v.option === option && v.constructor === ctor && pred(v.value, v.id) && v.expected === expected).length;
      assert.equal(n, 1, `${ctor}/${option}/${label} present ${n} times`);
      total += 1;
    }
  }
  for (const [option, label, pred, expected] of CTOR_ONLY) {
    for (const ctor of CONSTRUCTORS[option]) {
      const n = corpus.vectors.filter((v) => v.option === option && v.constructor === ctor && pred(v) && v.expected === expected).length;
      assert.equal(n, 1, `${ctor}/${option}/${label} present ${n} times`);
      total += 1;
    }
  }
  assert.equal(corpus.vectors.length, total);
});

const verdictOf = (fn) => {
  try {
    fn();
    return 'accepted';
  } catch (e) {
    assert.ok(e instanceof TypeError, String(e));
    return 'rejected';
  }
};

test('TC-UNIT-02: expected_model_sha256 vectors - validator and the named client both equal expected', () => {
  let n = 0;
  for (const v of corpus.vectors.filter((x) => x.option === 'expected_model_sha256')) {
    assert.equal(verdictOf(() => opts.checkExpectedModelSha256(v.value)), v.expected, `${v.id} validator`);
    const base = { url: 'https://example.com', timeoutMs: 1000, expectedModelSha256: v.value };
    const make = v.constructor === 'http_detector' ? () => httpDetector({ ...base, model: 'm' }) : () => sidecarTokenizer(base);
    assert.equal(verdictOf(make), v.expected, `${v.id} constructor`);
    n += 1;
  }
  assert.equal(n, 16);
  assert.doesNotThrow(() => opts.checkExpectedModelSha256(undefined));
  assert.doesNotThrow(() => opts.checkExpectedModelSha256(null));
  for (const bad of ['', true, {}, [], HEX.toUpperCase(), `${HEX}\n`, `\n${HEX}`]) {
    assert.throws(() => opts.checkExpectedModelSha256(bad), TypeError, JSON.stringify(bad));
  }
});

test('JSON null allowInsecureHttp means absent: constructors build the vector url and equal expected (https allowed, remote http S10)', () => {
  let n = 0;
  for (const v of corpus.vectors.filter((x) => x.option === 'allow_insecure_http')) {
    const base = { url: v.url, timeoutMs: 1000, allowInsecureHttp: v.value };
    const make = v.constructor === 'http_detector' ? () => httpDetector({ ...base, model: 'm' }) : () => sidecarTokenizer(base);
    assert.equal(verdictOf(make), v.expected, v.id);
    n += 1;
  }
  assert.equal(n, 4);
});

const { llmJudge } = await import('inguard/detectors');
const makeJudge = (extra) => llmJudge({ transport: async () => ({ json: { findings: [] } }), rubric: 'wi63-v1', lang: 'ru', ...extra });
const NAMES = { revision: 'revision', max_tokens: 'maxTokens' };

test('TC-E2E-01 (AC-6.7): revision and max_tokens vectors - validator and the named constructor both equal expected', () => {
  let n = 0;
  for (const v of corpus.vectors.filter((x) => x.option === 'revision' || x.option === 'max_tokens')) {
    // JSON null is handled by the constructor (absent or rejected, rule C-11); the bare validator always rejects it.
    if (v.value !== null) assert.equal(verdictOf(() => VALIDATORS[v.option](v.value)), v.expected, `${v.id} validator`);
    const extra = { [NAMES[v.option]]: v.value };
    const make = v.constructor === 'llm_judge' ? () => makeJudge(extra) : () => httpDetector({ url: 'https://example.com', model: 'm', ...extra });
    assert.equal(verdictOf(make), v.expected, `${v.id} constructor`);
    n += 1;
  }
  assert.equal(n, 38);
});

const OPT_KEYS = { detector_id: 'id', auth_token: 'authToken', max_batch: 'maxBatch', max_body_bytes: 'maxBodyBytes', revision: 'revision', max_tokens: 'maxTokens', timeout_ms: 'timeoutMs' };

test('C-11 null rule: JSON null is absent for id / revision / authToken and rejected for maxTokens / maxBatch / maxBodyBytes, per named constructor', () => {
  let n = 0;
  for (const v of corpus.vectors.filter((x) => x.value === null && OPT_KEYS[x.option] !== undefined)) {
    const extra = { [OPT_KEYS[v.option]]: null };
    const make =
      v.constructor === 'llm_judge'
        ? () => makeJudge(extra)
        : v.constructor === 'http_detector'
          ? () => httpDetector({ url: 'https://example.com', model: 'm', ...extra })
          : () => sidecarTokenizer({ url: 'https://example.com', timeoutMs: 1000, ...extra });
    assert.equal(verdictOf(make), v.expected, v.id);
    n += 1;
  }
  assert.equal(n, 13);
  // an absent revision falls back to the default, not to the string 'null'
  assert.equal(makeJudge({ revision: null }).revision, 'wi63-v1');
  assert.equal(httpDetector({ url: 'https://example.com', model: 'm', revision: null }).revision, 'm');
  assert.equal(makeJudge({ id: null }).id, 'judge:wi63-v1');
  assert.doesNotThrow(() => makeJudge({ rng: null }));
});

test('checkRevision accepts a one-unit and a 128-unit value (length shortcut bounds)', () => {
  assert.doesNotThrow(() => opts.checkRevision('a'));
  assert.doesNotThrow(() => opts.checkRevision('a'.repeat(128)));
  assert.doesNotThrow(() => opts.checkRevision('\ud83d\ude00'.repeat(128))); // 256 units, 128 code points
  assert.throws(() => opts.checkRevision('a'.repeat(129)), TypeError);
  assert.throws(() => opts.checkRevision('\ud83d\ude00'.repeat(129)), TypeError);
  assert.throws(() => opts.checkRevision('a'.repeat(257)), TypeError);
});

test('TC-UNIT-01 (AC-6.7): revision a U+001C b is rejected (JS splitlines-free regexes must still refuse it)', () => {
  for (const bad of ['a\u001cb', 'a\u001db', 'a\u001eb', 'a\u001fb', 'a\u0085b', 'a\u2028b', 'a\u2029b', 'a\rb', 'a\nb', 'a\u007fb', 'a\u200eb', 'a\u202eb', 'a\u2066b', 'a\ufeffb', 'a\ud800b', 'a\udc00', '\ud83d']) {
    assert.throws(() => opts.checkRevision(bad), TypeError, JSON.stringify(bad));
    assert.throws(() => makeJudge({ revision: bad }), TypeError, `judge ${JSON.stringify(bad)}`);
    assert.throws(() => httpDetector({ url: 'https://example.com', model: 'm', revision: bad }), TypeError, `http ${JSON.stringify(bad)}`);
  }
  // astral characters are single code points; a well-formed pair is not a lone surrogate
  assert.doesNotThrow(() => opts.checkRevision('😀'));
});

test('revision and maxTokens: non-string / non-number and special number values are rejected', () => {
  for (const bad of [undefined, null, 1, true, {}, [], new String('r1'), Symbol('r')]) {
    assert.throws(() => opts.checkRevision(bad), TypeError);
  }
  for (const bad of [undefined, null, NaN, Infinity, -Infinity, -0, 0, 2 ** 53, 1.5, true, false, '5', 5n, {}, [], new Number(5)]) {
    assert.throws(() => opts.checkMaxTokens(bad), TypeError, String(typeof bad === 'bigint' ? bad : JSON.stringify(bad) ?? bad));
  }
  assert.doesNotThrow(() => opts.checkMaxTokens(1));
  assert.doesNotThrow(() => opts.checkMaxTokens(2 ** 53 - 1));
  // constructors: absent is allowed, an explicit bad value is not (also for the JSON-loaded null)
  assert.doesNotThrow(() => makeJudge({}));
  assert.doesNotThrow(() => makeJudge({ revision: undefined, maxTokens: undefined }));
  assert.throws(() => makeJudge({ maxTokens: null }), TypeError);
  assert.throws(() => httpDetector({ url: 'https://example.com', model: 'm', maxTokens: 2 ** 53 }), TypeError);
});

test('each option is read once: a getter that changes value after the first read cannot bypass the check', () => {
  for (const [name, good, bad] of [['revision', 'r1', 'a\nb'], ['maxTokens', 5, -1]]) {
    const reads = { judge: 0, http: 0 };
    const getter = (key) => ({
      enumerable: true,
      get() {
        reads[key] += 1;
        return reads[key] === 1 ? good : bad;
      },
    });
    const judge = llmJudge(
      Object.defineProperty({ transport: async () => ({ json: {} }), rubric: 'wi63-v1', lang: 'ru' }, name, getter('judge')),
    );
    assert.equal(judge[name], good, `judge ${name}`);
    assert.equal(reads.judge, 1, `judge ${name} read once`);
    const http = httpDetector(Object.defineProperty({ url: 'https://example.com', model: 'm' }, name, getter('http')));
    assert.equal(http[name], good, `http ${name}`);
    assert.equal(reads.http, 1, `http ${name} read once`);
  }
});

test('TC-UNIT-03 (AC-6.6): llmJudge with a literal lowercase single-word rubric without a bundled file names the id rule', () => {
  assert.throws(
    () => makeJudge({ rubric: 'custom' }),
    (e) => e instanceof TypeError && e.message.includes('^[a-z0-9][a-z0-9._-]{0,63}$') && e.message.includes("'custom'"),
  );
});

test('timeout_ms vectors: the named client equals expected; the absent option defaults to 5000 ms (C-11)', async () => {
  let n = 0;
  for (const v of corpus.vectors.filter((x) => x.option === 'timeout_ms')) {
    const base = { url: 'https://example.com', timeoutMs: v.value };
    const make = v.constructor === 'http_detector' ? () => httpDetector({ ...base, model: 'm' }) : () => sidecarTokenizer(base);
    assert.equal(verdictOf(make), v.expected, v.id);
    n += 1;
  }
  assert.equal(n, 22);
  // the option is optional in the type; absence gives 5000 (observed through AbortSignal.timeout, no waiting)
  const http = await import('node:http');
  const server = http.createServer((req, res) => {
    req.resume();
    req.on('end', () => {
      res.setHeader('content-type', 'application/json');
      res.end(req.url === '/v1/score' ? JSON.stringify({ scores: [0.1], model_sha256: null }) : JSON.stringify({ counts: [1] }));
    });
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${server.address().port}`;
  const real = AbortSignal.timeout;
  const seen = [];
  AbortSignal.timeout = (ms) => {
    seen.push(ms);
    return real.call(AbortSignal, ms);
  };
  try {
    const win = { idx: 0, unit_from: 0, unit_to: 0, token_count: 1, text: 'hello' };
    await httpDetector({ url, model: 'm', allowInsecureHttp: true }).run([win]);
    await sidecarTokenizer({ url, allowInsecureHttp: true }).countTokensBatch(['a']).catch(() => {}); // only the requested timeout is observed
    await httpDetector({ url, model: 'm', allowInsecureHttp: true, timeoutMs: 1234 }).run([win]);
    await sidecarTokenizer({ url, allowInsecureHttp: true, timeoutMs: 1234 }).countTokensBatch(['a']).catch(() => {}); // only the requested timeout is observed
  } finally {
    AbortSignal.timeout = real;
    await new Promise((r) => server.close(r));
  }
  assert.deepEqual(seen, [5000, 5000, 1234, 1234]);
});

test('R2: max_batch / max_body_bytes / model vectors - the named client equals expected', () => {
  const KEY = { max_batch: 'maxBatch', max_body_bytes: 'maxBodyBytes', model: 'model', auth_token: 'authToken', detector_id: 'id' };
  let n = 0;
  for (const v of corpus.vectors.filter((x) => KEY[x.option] !== undefined && x.value !== null)) {
    const o = { url: 'https://example.com', timeoutMs: 1000, ...(v.option === 'model' ? {} : { model: 'm' }), [KEY[v.option]]: v.value };
    const make =
      v.constructor === 'llm_judge'
        ? () => makeJudge({ [KEY[v.option]]: v.value })
        : v.constructor === 'http_detector'
          ? () => httpDetector(o)
          : () => sidecarTokenizer(o);
    assert.equal(verdictOf(make), v.expected, v.id);
    n += 1;
  }
  assert.equal(n, 30); // 16 batch/body + 8 model + 4 auth_token + 2 detector_id non-null vectors (JSON null ones are covered above)
  // model: absent and non-strings never construct `sidecar:undefined` / `sidecar:null`
  assert.throws(() => httpDetector({ url: 'https://example.com' }), TypeError);
  assert.throws(() => httpDetector({ url: 'https://example.com', model: null }), TypeError);
  assert.throws(() => httpDetector({ url: 'https://example.com', model: 5 }), TypeError);
  assert.equal(httpDetector({ url: 'https://example.com', model: 'M1' }).revision, 'M1');
});

test('R2: required options (transport, model) are read once, like the optional ones', () => {
  let reads = 0;
  const flipping = (good, bad) => ({ enumerable: true, get: () => (++reads === 1 ? good : bad) });
  const j = llmJudge(Object.defineProperty({ rubric: 'wi63-v1', lang: 'en' }, 'transport', flipping(async () => ({ json: {} }), null)));
  assert.equal(reads, 1);
  assert.equal(j.id, 'judge:wi63-v1');
  reads = 0;
  const h = httpDetector(Object.defineProperty({ url: 'https://example.com' }, 'model', flipping('good-model', 'bad\nmodel')));
  assert.equal(reads, 1);
  assert.equal(h.id, 'sidecar:good-model');
  assert.equal(h.revision, 'good-model');
  reads = 0;
  assert.throws(() => httpDetector(Object.defineProperty({ url: 'https://example.com' }, 'model', flipping('bad\nmodel', 'good'))), TypeError);
  assert.equal(reads, 1);
});
