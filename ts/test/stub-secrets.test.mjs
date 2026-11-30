import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

test('TC-UNIT-01 & TC-E2E-01: inguard/secrets resolves distinct ESM/CJS modules and contracts', async () => {
  const esmUrl = import.meta.resolve('inguard/secrets');
  const cjsPath = require.resolve('inguard/secrets');
  assert.match(esmUrl, /\/dist\/esm\/secrets\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]secrets[\\/]index\.js$/);

  const esmMod = await import('inguard/secrets');
  const cjsMod = require('inguard/secrets');
  assert.notStrictEqual(esmMod.redactSecrets, cjsMod.redactSecrets);
  assert.notStrictEqual(esmMod.encodeVariants, cjsMod.encodeVariants);

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    assert.equal(Object.isFrozen(mod.CANONICAL_SECRET_KINDS), true, label);
    assert.equal(mod.CANONICAL_SECRET_KINDS.length, 19, label);

    assert.deepEqual(
      mod.redactSecrets('sk-proj-1234567890abcdef'),
      { text: '[удалено: sk]', cuts: [{ kind: 'sk', at: 0, len: 24 }] },
      label,
    );
    assert.deepEqual(
      mod.redactSecrets('sk-proj-1234567890abcdef', { kinds: ['sk'], placeholder: '[удалено: <kind>]' }),
      { text: '[удалено: sk]', cuts: [{ kind: 'sk', at: 0, len: 24 }] },
      label,
    );
    const variants = mod.encodeVariants('secret-value-1234');
    assert.ok(variants.includes('secret-value-1234'), label);
    assert.ok(variants.includes('c2VjcmV0LXZhbHVlLTEyMzQ='), label);
  }
});
