import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const SHA64 = 'ab'.repeat(32);

test('TC-UNIT-01 & TC-E2E-01 (smoke): inguard/detectors http/tokenizer/windows resolve in ESM and CJS with zero core imports', async () => {
  const esmUrl = import.meta.resolve('inguard/detectors');
  const cjsPath = require.resolve('inguard/detectors');
  assert.match(esmUrl, /\/dist\/esm\/detectors\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]detectors[\\/]index\.js$/);

  const esmMod = await import('inguard/detectors');
  const cjsMod = require('inguard/detectors');
  assert.notStrictEqual(esmMod.windows, cjsMod.windows);
  assert.notStrictEqual(esmMod.offlineTokenizer, cjsMod.offlineTokenizer);
  assert.notStrictEqual(esmMod.sidecarTokenizer, cjsMod.sidecarTokenizer);
  assert.notStrictEqual(esmMod.httpDetector, cjsMod.httpDetector);

  // Acyclicity invariant: enumerate all files under detectors/ and verify zero core imports
  const detectorsDir = path.join(REPO_ROOT, 'ts/src/detectors');
  const detectorFiles = fs.readdirSync(detectorsDir).filter((f) => f.endsWith('.ts'));
  assert.ok(detectorFiles.length >= 4, 'expected detector source files');
  const importSpecRe =
    /(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]|(?:import|require)\s*\(\s*['"]([^'"]+)['"]\s*\)/g;
  for (const file of detectorFiles) {
    const src = fs.readFileSync(path.join(detectorsDir, file), 'utf8');
    for (const m of src.matchAll(importSpecRe)) {
      const spec = m[1] ?? m[2] ?? '';
      assert.doesNotMatch(
        spec,
        /(?:^|\/)core(?:\/|$)/,
        `detectors/${file} must not import core (found ${spec})`,
      );
    }
  }

  const doc = {
    channel: 'transcript',
    units: [
      { i: 0, text: 'hello' },
      { i: 1, text: 'world' },
    ],
    lang: 'en',
  };

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    const err = new mod.TokenizerError('tokenizer_timeout');
    assert.ok(err instanceof Error, label);
    assert.equal(err.name, 'TokenizerError', label);
    assert.equal(err.code, 'tokenizer_timeout', label);
    assert.equal(err.message, 'tokenizer_timeout', label);
    assert.equal(new mod.TokenizerError('tokenizer_error', '').message, '', label);

    const offline = mod.offlineTokenizer();
    assert.deepEqual(
      await offline.countTokensBatch(['hello', 'world']),
      { counts: [3, 3], specialTokenOverhead: 2 },
      label,
    );
    assert.deepEqual(
      await offline.splitToTokenChunks('hello', 1024, 128),
      [{ text: 'hello', charFrom: 0, charTo: 5, tokens: 1 }],
      label,
    );

    const sidecar = mod.sidecarTokenizer({ url: 'http://127.0.0.1:1', timeoutMs: 1000 });
    await assert.rejects(
      sidecar.countTokensBatch(['hello']),
      (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_error',
      label,
    );

    const ws = await mod.windows(doc, { tokenizer: offline, maxTokens: 1024, overlapTokens: 128 });
    assert.deepEqual(
      ws,
      [{ idx: 0, unit_from: 0, unit_to: 1, token_count: 4, text: 'hello\nworld' }],
      label,
    );

    const server = http.createServer((req, res) => {
      const chunks = [];
      req.on('data', (c) => chunks.push(c));
      req.on('end', () => {
        const { windows: texts } = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        res.writeHead(200, { 'content-type': 'application/json' });
        res.end(
          JSON.stringify({
            scores: texts.map(() => 0.25),
            model_sha256: SHA64,
            latencies_ms: texts.map(() => 3),
          }),
        );
      });
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    try {
      const det = mod.httpDetector({
        url: `http://127.0.0.1:${server.address().port}`,
        model: 'horizon-base',
        timeoutMs: 1000,
      });
      assert.equal(det.id, 'sidecar:horizon-base', label);
      assert.equal(det.revision, 'horizon-base', label);
      assert.equal(det.maxTokens, 1024, label);
      assert.deepEqual(
        await det.run(ws),
        {
          findings: [],
          modelSha256: SHA64,
          windowMeta: [{ windowIdx: 0, score: 0.25, latencyMs: 3 }],
          errors: [],
        },
        label,
      );
    } finally {
      server.closeAllConnections();
      await new Promise((r) => server.close(r));
    }
  }
});
