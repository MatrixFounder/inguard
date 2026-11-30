import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const EXPECTED_OBJ_SHA256 = 'bbd142b69e5d209152d2618b70f78c7350776a12ff03d8649962008ecc4e6b26';
const EXPECTED_STR_SHA256 = 'e58f1e8c55fa105bdd3f40e5037eb0b039b5998d52c05e6cd98878dd2da5cab2';
const LEGACY_SECRET_ALIASES = new Set(['openai_key', 'github_token', 'aws_access_key']);

async function loadModules() {
  const esmCanonical = await import(new URL('../../dist/esm/_canonical.js', import.meta.url).href);
  const cjsCanonical = require('../../dist/cjs/_canonical.js');
  const esmRedos = await import(new URL('../../dist/esm/_redos.js', import.meta.url).href);
  const cjsRedos = require('../../dist/cjs/_redos.js');
  const esmTypes = await import(new URL('../../dist/esm/_types.js', import.meta.url).href);
  const cjsTypes = require('../../dist/cjs/_types.js');
  const esmSchemas = await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href);
  const cjsSchemas = require('../../dist/cjs/_schemas.js');

  assert.notStrictEqual(esmCanonical.canonicalJson, cjsCanonical.canonicalJson);
  assert.notStrictEqual(esmRedos.checkRegexSafety, cjsRedos.checkRegexSafety);
  assert.notStrictEqual(esmTypes.ERROR_CODES, cjsTypes.ERROR_CODES);

  return [
    ['esm', esmCanonical, esmRedos, esmTypes, esmSchemas],
    ['cjs', cjsCanonical, cjsRedos, cjsTypes, cjsSchemas],
  ];
}

test('TC-E2E-01: _canonical, _redos, and all 10 _types closed-enum registries match contracts in ESM and CJS', async () => {
  for (const [label, canonicalMod, redosMod, typesMod, schemasMod] of await loadModules()) {
    assert.equal(canonicalMod.canonicalJson({ b: 1, a: 'привет' }), '{"a":"привет","b":1}', label);
    assert.equal(canonicalMod.sha256Canonical({ b: 1, a: 'привет' }), EXPECTED_OBJ_SHA256, label);
    assert.equal(canonicalMod.sha256Utf8('привет'), EXPECTED_STR_SHA256, label);

    const err = new canonicalMod.CanonicalError('non_canonical_number');
    assert.ok(err instanceof Error, label);
    assert.equal(err.code, 'non_canonical_number', label);
    assert.equal(err.message, 'non_canonical_number', label);

    const emptyMsgErr = new canonicalMod.CanonicalError('non_canonical_number', '');
    assert.equal(emptyMsgErr.message, '', label);

    assert.equal(redosMod.MAX_REGEX_LENGTH, 512, label);
    assert.equal(redosMod.REDOS_PROBE_MS, 50, label);
    assert.equal(redosMod.START_ALLOWANCE_MS, 2000, label);
    assert.deepEqual(redosMod.checkRegexSafety('abc'), { ok: true }, label);
    assert.deepEqual(redosMod.checkRegexSafety('abc', { lang: 'ru' }), { ok: true }, label);
    assert.deepEqual(
      redosMod.checkRegexSafety('\\bбот', { lang: 'ru' }),
      { ok: false, reason: 'word_boundary_ru' },
      label,
    );
    assert.deepEqual(
      redosMod.checkRegexSafety('(a+)+'),
      { ok: false, reason: 'nested_quantifier' },
      label,
    );

    // Cross-check ALL 10 frozen closed-enum registries against schemas/*.schema.json verbatim
    const policySchema = schemasMod.getSchema('policy');
    const findingSchema = schemasMod.getSchema('finding');
    const decisionSchema = schemasMod.getSchema('decision');

    const canonicalSecretsFromSchema = policySchema.$defs.secret_kind_or_alias.enum.filter(
      (k) => !LEGACY_SECRET_ALIASES.has(k),
    );
    const severitiesFromSchema = findingSchema.properties.severity.enum.filter((v) => v !== null);

    const checks = [
      ['CHANNELS', typesMod.CHANNELS, policySchema.$defs.channel.enum],
      ['ACTIONS', typesMod.ACTIONS, policySchema.$defs.action.enum],
      ['SEVERITIES', typesMod.SEVERITIES, severitiesFromSchema],
      ['LAYERS', typesMod.LAYERS, findingSchema.properties.layer.enum],
      ['ADDRESSEES', typesMod.ADDRESSEES, findingSchema.properties.addressee.enum],
      ['TARGETS', typesMod.TARGETS, findingSchema.properties.target.enum],
      ['MODES', typesMod.MODES, findingSchema.properties.mode.enum],
      ['DROP_REASONS', typesMod.DROP_REASONS, decisionSchema.properties.dropped.items.properties.reason.enum],
      ['ERROR_CODES', typesMod.ERROR_CODES, decisionSchema.$defs.error_code.enum],
      ['CANONICAL_SECRET_KINDS', typesMod.CANONICAL_SECRET_KINDS, canonicalSecretsFromSchema],
    ];

    for (const [name, actual, expected] of checks) {
      assert.equal(Object.isFrozen(actual), true, `${label}:${name} must be frozen`);
      assert.deepEqual(actual, expected, `${label}:${name} must match schema enum verbatim`);
    }
  }
});
