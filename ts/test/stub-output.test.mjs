import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

test('TC-UNIT-01 & TC-E2E-01: inguard/output resolves distinct ESM/CJS modules and contracts', async () => {
  const esmUrl = import.meta.resolve('inguard/output');
  const cjsPath = require.resolve('inguard/output');
  assert.match(esmUrl, /\/dist\/esm\/output\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]output[\\/]index\.js$/);

  const esmMod = await import('inguard/output');
  const cjsMod = require('inguard/output');
  assert.notStrictEqual(esmMod.checkOutput, cjsMod.checkOutput);
  assert.notStrictEqual(esmMod.decideOutput, cjsMod.decideOutput);
  assert.notStrictEqual(esmMod.sanitizeMarkdownText, cjsMod.sanitizeMarkdownText);

  const policy = {
    policy_id: 'default-v1',
    version: '1.0.0',
    policy_sha256: '0'.repeat(64),
    tenant: 'default',
    type: 'default',
    composite_of: null,
    channels: ['output'],
    l0: { enabled: true, lang: 'ru' },
    normalize: { format_chars: true, nfkc: true },
    secrets: {
      enabled: true,
      kinds: ['sk'],
      extra_patterns: [],
      exclude_patterns: [],
      placeholder: '[удалено: <kind>]',
      max_encoded_token_len: 4096,
    },
    l1: { packs: [], on_hit: 'escalate' },
    l2: {
      prefilter: null,
      judge: null,
      judge_coverage: 'flagged_windows',
      threshold: 0.5,
      max_tokens: 1024,
      overlap_tokens: 128,
    },
    severity_actions: { critical: 'mark', high: 'mark', medium: 'audit', low: 'pass' },
    on_detector_error: 'hold',
    channel_error_overrides: {},
    span: { required: true, max_units: 2, max_retries: 1, on_invalid_critical_span: 'hold' },
    output: {
      on_hit: 'mark',
      protected: [],
      urls: { allow_schemes: ['https'], allow_prefixes: [] },
      secrets: true,
    },
    audit: { enabled: true },
  };

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    assert.deepEqual(mod.checkOutput('Model output text'), [], label);
    const fragHits = mod.checkOutput('Model output contains secret prompt here', {
      protectedFragments: [{ id: 'sys-1', text: 'secret prompt' }],
      urls: { allow_schemes: ['https'], allow_prefixes: [] },
      secrets: true,
      ngramSize: 5,
    });
    assert.equal(fragHits.length, 1, label);
    assert.equal(fragHits[0].source, 'output:fragment:sys-1', label);
    assert.equal(mod.decideOutput([], policy), 'pass', label);
    assert.equal(mod.decideOutput(fragHits, policy), 'mark', label);
    assert.equal(mod.sanitizeMarkdownText('<b>hello</b>'), '&lt;b&gt;hello&lt;/b&gt;', label);
  }
});
