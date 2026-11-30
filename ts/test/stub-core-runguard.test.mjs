import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

test('TC-E2E-01 & TC-UNIT-01 (stub): runGuard A3 fail-closed and all 10 public subpaths + root barrel resolve in ESM and CJS', async () => {
  const esmCore = await import('inguard/core');
  const cjsCore = require('inguard/core');
  const esmRoot = await import('inguard');
  const cjsRoot = require('inguard');
  const schemasMod = await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href);

  assert.notStrictEqual(esmCore.runGuard, cjsCore.runGuard);
  assert.notStrictEqual(esmRoot.runGuard, cjsRoot.runGuard);

  const doc = {
    channel: 'transcript',
    units: [
      { i: 0, text: 'hello' },
      { i: 1, text: 'world' },
    ],
    lang: 'en',
  };

  for (const [label, mod] of [
    ['esm', esmCore],
    ['cjs', cjsCore],
  ]) {
    const res = await mod.runGuard(doc, { ok: false, code: 'policy_missing' }, {});
    assert.equal(res.decision.action, 'hold', label);
    assert.equal(res.decision.severity, null, label);
    assert.deepEqual(res.decision.errors, [{ source: 'core:policy', code: 'policy_missing' }], label);
    assert.equal(res.audit.length, 2, label);
    assert.deepEqual(res.audit.map((r) => r.record_kind), ['decision', 'error'], label);
    assert.equal(schemasMod.validateSchema('decision', res.decision).ok, true, label);
    for (const row of res.audit) assert.equal(schemasMod.validateSchema('audit', row).ok, true, label);
  }

  // TC-UNIT-01: Root `inguard` and all 10 subpath exports expose every ARCHITECTURE.md §5.1 symbol
  const expectedBySubpath = {
    'inguard/core': [
      'loadPolicy',
      'resolvePolicy',
      'severityOf',
      'decide',
      'runGuard',
      'buildAuditRecord',
    ],
    'inguard/normalize': ['normalize', 'mapNormSpanToRaw', 'matchView'],
    'inguard/rules': ['loadRulePack', 'scanRules', 'lintRulePack'],
    'inguard/secrets': ['redactSecrets', 'encodeVariants'],
    'inguard/fence': ['fence', 'verifyAssetPins'],
    'inguard/detectors': [
      'windows',
      'sidecarTokenizer',
      'offlineTokenizer',
      'httpDetector',
      'llmJudge',
      'detect',
    ],
    'inguard/span': ['verifySpan'],
    'inguard/output': ['checkOutput', 'decideOutput', 'sanitizeMarkdownText'],
    'inguard/tool_policy': ['toolPolicy', 'check', 'verifyApproval'],
    'inguard/eval-kit': ['wilsonInterval', 'gradeCase', 'evaluateCorpus', 'promptfooProvider'],
  };

  for (const [subpath, symbols] of Object.entries(expectedBySubpath)) {
    const subEsm = await import(subpath);
    const subCjs = require(subpath);
    for (const sym of symbols) {
      assert.ok(sym in subEsm, `ESM ${subpath} missing ${sym}`);
      assert.ok(sym in subCjs, `CJS ${subpath} missing ${sym}`);
      assert.ok(sym in esmRoot, `ESM root inguard missing ${sym}`);
      assert.ok(sym in cjsRoot, `CJS root inguard missing ${sym}`);
      assert.strictEqual(esmRoot[sym], subEsm[sym], `ESM root.${sym} matches ${subpath}`);
      assert.strictEqual(cjsRoot[sym], subCjs[sym], `CJS root.${sym} matches ${subpath}`);
    }
  }
});
