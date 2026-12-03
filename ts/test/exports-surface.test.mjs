import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import { createRequire } from 'node:module';

// Task 002-06 (review M-1): pins the runtime export surface of the root `inguard` entry and of
// every public subpath in the `exports` map, in ESM and CJS. A new or removed runtime export
// fails here, so an internal helper cannot become public API unnoticed (types are not runtime
// keys; `.d.ts` shapes are pinned in the tests of the interfaces themselves).
// Written out by hand: update this table in the same commit as any intended API change.
const require = createRequire(import.meta.url);
const pkg = JSON.parse(fs.readFileSync(new URL('../../package.json', import.meta.url), 'utf8'));

const SURFACE = {
  '.': [
    'ACTIONS',
    'ADDRESSEES',
    'AuditError',
    'BASELINE_SCHEMA',
    'CANONICAL_SECRET_KINDS',
    'CHANNELS',
    'DEFAULT_WILSON_Z',
    'DROP_REASONS',
    'ERROR_CODES',
    'EVAL_GENERATOR_NAME',
    'EVAL_GENERATOR_VERSION',
    'FENCE_LABELS',
    'FenceError',
    'LAYERS',
    'MAX_MARKS_PER_CLUSTER',
    'MODES',
    'OutputOptionsError',
    'PACKAGE_NAME',
    'PACKAGE_VERSION',
    'PolicyError',
    'SEVERITIES',
    'SeverityError',
    'SpanInputError',
    'TARGETS',
    'TOOL_LABELS',
    'TokenizerError',
    'buildAuditRecord',
    'buildBaseline',
    'check',
    'checkOutput',
    'createOfflineRunner',
    'decide',
    'decideOutput',
    'detect',
    'encodeVariants',
    'evaluateCorpus',
    'fence',
    'getPackageRoot',
    'gradeCase',
    'httpDetector',
    'lintRulePack',
    'llmJudge',
    'loadBaseline',
    'loadCorpus',
    'loadPolicy',
    'loadRulePack',
    'mapNormSpanToRaw',
    'matchView',
    'normalize',
    'offlineTokenizer',
    'promptfooProvider',
    'redactSecrets',
    'resolvePackagePath',
    'resolvePolicy',
    'runGuard',
    'sanitizeMarkdownText',
    'scanRules',
    'severityOf',
    'sidecarTokenizer',
    'toolPolicy',
    'verifyApproval',
    'verifyAssetPins',
    'verifySpan',
    'wilsonInterval',
    'windows',
  ],
  './core': [
    'ACTIONS',
    'ADDRESSEES',
    'AuditError',
    'CANONICAL_SECRET_KINDS',
    'CHANNELS',
    'DROP_REASONS',
    'ERROR_CODES',
    'LAYERS',
    'MODES',
    'PolicyError',
    'SEVERITIES',
    'SeverityError',
    'TARGETS',
    'buildAuditRecord',
    'decide',
    'loadPolicy',
    'resolvePolicy',
    'runGuard',
    'severityOf',
  ],
  './normalize': [
    'MAX_MARKS_PER_CLUSTER',
    'mapNormSpanToRaw',
    'matchView',
    'normalize',
  ],
  './rules': [
    'lintRulePack',
    'loadRulePack',
    'scanRules',
  ],
  './secrets': [
    'CANONICAL_SECRET_KINDS',
    'encodeVariants',
    'redactSecrets',
  ],
  './fence': [
    'FENCE_LABELS',
    'FenceError',
    'fence',
    'verifyAssetPins',
  ],
  './detectors': [
    'TokenizerError',
    'detect',
    'httpDetector',
    'llmJudge',
    'offlineTokenizer',
    'sidecarTokenizer',
    'windows',
  ],
  './span': [
    'SpanInputError',
    'verifySpan',
  ],
  './output': [
    'OutputOptionsError',
    'checkOutput',
    'decideOutput',
    'sanitizeMarkdownText',
  ],
  './tool_policy': [
    'TOOL_LABELS',
    'check',
    'toolPolicy',
    'verifyApproval',
  ],
  './eval-kit': [
    'BASELINE_SCHEMA',
    'DEFAULT_WILSON_Z',
    'EVAL_GENERATOR_NAME',
    'EVAL_GENERATOR_VERSION',
    'buildBaseline',
    'createOfflineRunner',
    'evaluateCorpus',
    'gradeCase',
    'loadBaseline',
    'loadCorpus',
    'promptfooProvider',
    'wilsonInterval',
  ],
};

test('the exports map lists exactly the pinned public subpaths (plus ./package.json)', () => {
  assert.deepEqual(Object.keys(pkg.exports).filter((k) => k !== './package.json').sort(), Object.keys(SURFACE).sort());
  assert.equal(pkg.exports['./package.json'], './package.json');
});

for (const [subpath, expected] of Object.entries(SURFACE)) {
  const spec = subpath === '.' ? 'inguard' : `inguard/${subpath.slice(2)}`;
  test(`export surface of ${spec} (ESM and CJS) is exactly the pinned list`, async () => {
    const esm = Object.keys(await import(spec)).filter((k) => k !== 'default').sort();
    const cjs = Object.keys(require(spec)).sort();
    assert.deepEqual(esm, [...expected].sort(), `${spec} ESM`);
    assert.deepEqual(cjs, [...expected].sort(), `${spec} CJS`);
  });
}

test('internal leaf modules are not importable through the package', async () => {
  for (const spec of [
    'inguard/rules/_l1_view',
    'inguard/rules/_probes',
    'inguard/normalize/_divergent',
    'inguard/_yaml_gate',
    'inguard/_loopback',
    'inguard/span/_prepared',
    'inguard/span/_stats',
    'inguard/tool_policy/_stats',
    'inguard/output/_aho',
  ]) {
    await assert.rejects(import(spec), `${spec} must not resolve`);
    assert.throws(() => require(spec), `${spec} must not resolve (CJS)`);
  }
});

test('the internal L1 view types never appear in the public .d.ts files', () => {
  for (const dir of ['esm', 'cjs']) {
    for (const rel of ['index.d.ts', 'rules/index.d.ts']) {
      const dts = fs.readFileSync(new URL(`../../dist/${dir}/${rel}`, import.meta.url), 'utf8');
      assert.doesNotMatch(dts, /L1Targets|buildL1Targets/, `${dir}/${rel}`);
    }
  }
});

test('the Task 002-07 internal names never appear in the public .d.ts files', () => {
  for (const dir of ['esm', 'cjs']) {
    for (const rel of ['index.d.ts', 'span/index.d.ts', 'tool_policy/index.d.ts', 'output/index.d.ts', 'core/index.d.ts']) {
      const dts = fs.readFileSync(new URL(`../../dist/${dir}/${rel}`, import.meta.url), 'utf8');
      assert.doesNotMatch(
        dts,
        /__spanStats|__toolPolicyStats|__resetSpanStats|__resetToolPolicyStats|__count\w*|\bMatch\b|PreparedDoc|SpanStats|ToolPolicyStats|prepareDocument|verifySpanPrepared|buildMatcher|linearScan|TOOL_POLICY_CACHE_MAX_ENTRIES|__setToolPolicySchemaCacheProbe|__toolPolicySchemaCacheValues/,
        `${dir}/${rel}`,
      );
    }
  }
});
