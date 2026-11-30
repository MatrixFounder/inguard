import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const RU_STD_SHA256 = '6e84da2511fa375d00519317ad47ab614913dc4a9f509476eff958ce15137c5f';

test('TC-UNIT-01 & TC-E2E-01: inguard/fence resolves distinct ESM/CJS modules and contracts', async () => {
  const esmUrl = import.meta.resolve('inguard/fence');
  const cjsPath = require.resolve('inguard/fence');
  assert.match(esmUrl, /\/dist\/esm\/fence\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]fence[\\/]index\.js$/);

  const esmMod = await import('inguard/fence');
  const cjsMod = require('inguard/fence');
  assert.notStrictEqual(esmMod.fence, cjsMod.fence);
  assert.notStrictEqual(esmMod.verifyAssetPins, cjsMod.verifyAssetPins);

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    assert.equal(Object.isFrozen(mod.FENCE_LABELS), true, label);
    assert.deepEqual(mod.FENCE_LABELS, ['transcript', 'title', 'context', 'tool_result'], label);

    const res = mod.fence('Hello world', { lang: 'ru', label: 'transcript' });
    assert.match(res.nonce, /^[0-9a-f]{32}$/, label);
    assert.equal(res.templateId, 'fence-standard.ru', label);
    assert.equal(res.templateSha256, RU_STD_SHA256, label);
    assert.strictEqual(res.text, res.user, label);
    assert.ok(res.system.includes(res.nonce), label);
    assert.ok(res.user.includes(`<<<DATA transcript ${res.nonce}>>>\nHello world\n<<<END DATA transcript ${res.nonce}>>>`), label);

    assert.equal(mod.verifyAssetPins(), undefined, label);
    assert.throws(
      () => mod.verifyAssetPins('/nonexistent/inguard-assets'),
      (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
      label,
    );

    const err = new mod.FenceError('asset_pin_mismatch');
    assert.ok(err instanceof Error, label);
    assert.equal(err.code, 'asset_pin_mismatch', label);
    assert.equal(err.message, 'asset_pin_mismatch', label);
    assert.equal(new mod.FenceError('invalid_nonce', '').message, '', label);
  }
});
