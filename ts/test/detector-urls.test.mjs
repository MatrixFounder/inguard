import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import { createRequire } from 'node:module';

// Task 002-03 (stub stage): corpus/detector_urls.json through the loopback classifier stubs and
// both client constructors. Task 002-08 flips the assertions from the stub values to `expected`.
const require = createRequire(import.meta.url);
const corpus = JSON.parse(fs.readFileSync(new URL('../../corpus/detector_urls.json', import.meta.url), 'utf8'));
const loopback = await import(new URL('../../dist/esm/_loopback.js', import.meta.url).href);
const { httpDetector, sidecarTokenizer } = await import('inguard/detectors');
const cjs = require('inguard/detectors');

// [url, allow_insecure_http, expected] per amended rule C-10 (S1..S10, step 4/5 host forms).
// Written independently of the corpus so a flipped corpus `expected` fails.
const REQUIRED_URLS = [
  ["http://localhost", false, 'allowed'],
  ["http://LOCALHOST:8080", false, 'allowed'],
  ["http://127.0.0.1:8080", false, 'allowed'],
  ["http://127.255.0.1", false, 'allowed'],
  ["http://[::1]:8080", false, 'allowed'],
  ["http://[0:0:0:0:0:0:0:1]", false, 'allowed'],
  ["HTTPS://Localhost", false, 'allowed'],
  ["http://127.1", false, 'rejected'],
  ["http://0x7f.0.0.1", false, 'rejected'],
  ["http://2130706433", false, 'rejected'],
  ["http://0177.0.0.1", false, 'rejected'],
  ["http://localhost.", false, 'rejected'],
  ["http://[::ffff:127.0.0.1]", false, 'rejected'],
  ["http://0.0.0.0", false, 'rejected'],
  ["http://127.0.0.1.evil.com", false, 'rejected'],
  ["http://127.0.0.256", false, 'rejected'],
  ["http://127.0.0.01", false, 'rejected'],
  ["http://10.0.0.5", false, 'rejected'],
  ["HTTP://10.0.0.5", false, 'rejected'],
  ["https://example.com", false, 'allowed'],
  ["ftp://127.0.0.1", false, 'rejected'],
  ["http://user@127.0.0.1", false, 'rejected'],
  ["http://127.0.0.1\\x", false, 'rejected'],
  ["http://[::1", false, 'rejected'],
  ["https:example.com", false, 'rejected'],
  ["https:/example.com", false, 'rejected'],
  ["http://127.0.0.1/\t", false, 'rejected'],
  ["https://example.com\t", false, 'rejected'],
  ["https://example.com\n", false, 'rejected'],
  ["http://LOCALHOST/\t", false, 'rejected'],
  ["https://example.com/\u3000", false, 'rejected'],
  ["https://example.com/\u00a0", false, 'rejected'],
  ["https://example.com/\u007f", false, 'rejected'],
  ["https://example.com/\ufeff", false, 'rejected'],
  ["https://", false, 'rejected'],
  ["https://:8080", false, 'rejected'],
  ["https://exa mple.com", false, 'rejected'],
  ["https://exa!mple.com", false, 'rejected'],
  ["https://ex\u00e4mple.com", false, 'rejected'],
  ["https://[::1%25eth0]", false, 'rejected'],
  ["https://[::g]", false, 'rejected'],
  ["http://127.0.0.1:99999", false, 'rejected'],
  ["http://127.0.0.1:", false, 'rejected'],
  ["http://127.0.0.1:0", false, 'rejected'],
  ["http://127.0.0.1:080", false, 'rejected'],
  ["https://example.com:65536", false, 'rejected'],
  ["https://example.com:80a", false, 'rejected'],
  ["http://127.0.0.1:65535", false, 'allowed'],
  ["https://[::1]:", false, 'rejected'],
  ["http://10.0.0.5", true, 'allowed'],
  ["ftp://10.0.0.5", true, 'rejected'],
  ["http://u@10.0.0.5", true, 'rejected'],
  ["http://10.0.0.5\\x", true, 'rejected'],
  ["http://[::1", true, 'rejected'],
  ["https://u@example.com", false, 'rejected'],
  ["https://example.com", "false", 'rejected'],
  ["https://example.com", 1, 'rejected'],
  ["http://10.0.0.5", "false", 'rejected'],
  ["http://10.0.0.5", 1, 'rejected'],
  ["http://10.0.0.5", null, 'rejected'],
  ["https://example.com", null, 'allowed'],
  ["https://10.0.0.5", false, 'allowed'],
  ["https://[2001:db8::1]", false, 'allowed'],
  ["http://LOCALHOST/x", false, 'allowed'],
  ["HTTP://10.0.0.5", true, 'allowed'],
  ["ftp://example.com", false, 'rejected'],
  ["https://user@example.com", false, 'rejected'],
  ["https://example.com/\\x", false, 'rejected'],
  ["https://exa%20mple.com", false, 'rejected'],
  ["https://127.0.0.01", false, 'rejected'],
  ["https://127.0.0.256", false, 'rejected'],
  ["https://0177.0.0.1", false, 'rejected'],
  ["https://1.2.3.4.5", false, 'rejected'],
  ["https://999999999999", false, 'rejected'],
  ["https://1.2.3.0x100", false, 'rejected'],
  ["https://xn--ls8h", false, 'rejected'],
  ["https://xn--a", false, 'rejected'],
  ["https://XN--A", false, 'rejected'],
  ["https://example.com.", false, 'rejected'],
  ["https://a..b", false, 'rejected'],
  ["https://[::1", false, 'rejected'],
  ["http://127.0.0.01", true, 'rejected'],
  ["http://127.0.0.1:65536", false, 'rejected'],
  ["http://127.0.0.1:80a", false, 'rejected'],
  ["https://[1::2::3]", false, 'rejected'],
  ["http://10.0.0.5", "true", 'rejected']

];
const REQUIRED_HOSTS = [
  ["localhost", 'loopback'],
  ["LOCALHOST", 'loopback'],
  ["127.0.0.1", 'loopback'],
  ["127.255.255.254", 'loopback'],
  ["::1", 'loopback'],
  ["0:0:0:0:0:0:0:1", 'loopback'],
  ["[::1]", 'non-loopback'],
  ["0.0.0.0", 'non-loopback'],
  ["::", 'non-loopback'],
  ["127.1", 'non-loopback'],
  ["localhost.", 'non-loopback'],
  ["", 'non-loopback'],
  ["0x7f.0.0.1", 'non-loopback'],
  ["2130706433", 'non-loopback'],
  ["0177.0.0.1", 'non-loopback'],
  ["::ffff:127.0.0.1", 'non-loopback'],
  ["127.0.0.1.evil.com", 'non-loopback'],
  ["[0:0:0:0:0:0:0:1]", 'non-loopback'],
  ["127.0.0.256", 'non-loopback'],
  ["127.0.0.01", 'non-loopback']

];

const sameOptIn = (a, b) => a === b;

test('TC-UNIT-01: detector_urls corpus holds every required form once with the pinned expected, ids unique', () => {
  assert.deepEqual(Object.keys(corpus).sort(), ['hosts', 'urls']);
  const ids = [...corpus.urls, ...corpus.hosts].map((v) => v.id);
  assert.equal(new Set(ids).size, ids.length, 'duplicate ids');
  for (const v of corpus.urls) {
    assert.deepEqual(Object.keys(v).sort(), ['allow_insecure_http', 'expected', 'id', 'url']);
    assert.ok(['allowed', 'rejected'].includes(v.expected), v.id);
    assert.ok(v.allow_insecure_http === null || ['boolean', 'string', 'number'].includes(typeof v.allow_insecure_http), v.id);
  }
  for (const v of corpus.hosts) {
    assert.deepEqual(Object.keys(v).sort(), ['expected', 'host', 'id']);
    assert.ok(['loopback', 'non-loopback'].includes(v.expected), v.id);
  }
  assert.equal(corpus.urls.length, REQUIRED_URLS.length);
  for (const [url, optIn, expected] of REQUIRED_URLS) {
    const hits = corpus.urls.filter((v) => v.url === url && sameOptIn(v.allow_insecure_http, optIn));
    assert.equal(hits.length, 1, `url form ${JSON.stringify(url)} opt-in=${JSON.stringify(optIn)} present ${hits.length} times`);
    assert.equal(hits[0].expected, expected, `expected of ${hits[0].id}`);
  }
  assert.equal(corpus.hosts.length, REQUIRED_HOSTS.length);
  for (const [host, expected] of REQUIRED_HOSTS) {
    const hits = corpus.hosts.filter((v) => v.host === host);
    assert.equal(hits.length, 1, `host form ${JSON.stringify(host)} present ${hits.length} times`);
    assert.equal(hits[0].expected, expected, `expected of ${hits[0].id}`);
  }
});

test('TC-E2E-01: stub stage - every URL vector constructs both clients; every host is non-loopback', () => {
  for (const [name, mods] of [['esm', { httpDetector, sidecarTokenizer }], ['cjs', cjs]]) {
    for (const v of corpus.urls) {
      const opts = { url: v.url, timeoutMs: 1000, allowInsecureHttp: v.allow_insecure_http === null ? undefined : v.allow_insecure_http };
      assert.doesNotThrow(() => mods.sidecarTokenizer(opts), `${name} sidecarTokenizer ${v.id}`);
      assert.doesNotThrow(() => mods.httpDetector({ ...opts, model: 'm' }), `${name} httpDetector ${v.id}`);
    }
  }
  for (const v of corpus.urls) {
    assert.equal(loopback.classifyDetectorUrl(v.url, { allowInsecureHttp: v.allow_insecure_http === null ? undefined : v.allow_insecure_http }), 'allowed', v.id);
  }
  for (const v of corpus.hosts) assert.equal(loopback.isLoopbackBindHost(v.host), false, v.id);
});

test('TC-UNIT-02: option surface is declared in the built http.d.ts (ESM and CJS) and accepted at runtime', () => {
  for (const dir of ['esm', 'cjs']) {
    const dts = fs.readFileSync(new URL(`../../dist/${dir}/detectors/http.d.ts`, import.meta.url), 'utf8');
    const block = (name) => {
      const m = new RegExp(`export interface ${name}\\b[^{]*\\{([\\s\\S]*?)\\n\\}`).exec(dts);
      assert.ok(m, `${dir}: interface ${name} missing`);
      return m[0];
    };
    const sidecar = block('SidecarTokenizerOptions');
    assert.match(sidecar, /readonly allowInsecureHttp\?: boolean;/, `${dir}: allowInsecureHttp`);
    assert.match(sidecar, /readonly expectedModelSha256\?: string;/, `${dir}: expectedModelSha256`);
    assert.match(block('HttpDetectorOptions'), /extends SidecarTokenizerOptions/, `${dir}: HttpDetectorOptions inherits`);
  }
  const opts = { url: 'http://localhost:1', timeoutMs: 1000, allowInsecureHttp: true, expectedModelSha256: 'a'.repeat(64) };
  assert.doesNotThrow(() => sidecarTokenizer(opts));
  assert.doesNotThrow(() => httpDetector({ ...opts, model: 'm' }));
});
