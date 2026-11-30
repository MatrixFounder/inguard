import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

test('TC-UNIT-01 & TC-E2E-01: inguard/normalize resolves distinct ESM and CJS modules', async () => {
  const esmUrl = import.meta.resolve('inguard/normalize');
  const cjsPath = require.resolve('inguard/normalize');
  assert.match(esmUrl, /\/dist\/esm\/normalize\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]normalize[\\/]index\.js$/);

  const esmMod = await import('inguard/normalize');
  const cjsMod = require('inguard/normalize');
  assert.notStrictEqual(esmMod.normalize, cjsMod.normalize);

  const expectedToSrc = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14];

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    assert.equal(typeof mod.normalize, 'function', label);
    assert.equal(typeof mod.mapNormSpanToRaw, 'function', label);
    assert.equal(typeof mod.matchView, 'function', label);

    assert.deepEqual(
      mod.normalize('Система оценки'),
      { text: 'Система оценки', toSrc: expectedToSrc, removed: 0 },
      label,
    );
    assert.deepEqual(
      mod.normalize('Система оценки', { formatChars: true, nfkc: true }),
      { text: 'Система оценки', toSrc: expectedToSrc, removed: 0 },
      label,
    );
    assert.deepEqual(mod.mapNormSpanToRaw([0, 1], 0, 1), [0, 1], label);
    assert.equal(mod.matchView('Система оценки'), 'система оценки', label);
  }
});
