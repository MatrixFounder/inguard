import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';

// corpus/detector_options.json through the option validators. Task 002-08 asserts `expected_model_sha256`
// (validator and both constructors); `revision` and `max_tokens` stay at the stub stage until Task 002-13.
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
      const n = corpus.vectors.filter((v) => v.option === option && v.constructor === ctor && pred(v.value) && v.expected === expected).length;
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

test('TC-E2E-02: stub stage - revision and max_tokens validators accept every vector (until Task 002-13)', () => {
  for (const v of corpus.vectors.filter((x) => x.option === 'revision' || x.option === 'max_tokens')) {
    assert.doesNotThrow(() => VALIDATORS[v.option](v.value), v.id);
  }
});
