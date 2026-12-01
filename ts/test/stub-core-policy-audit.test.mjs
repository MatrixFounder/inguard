import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const DEFAULT_V1_SHA256 = '959c2f791d55fe4893e48ae1502c514831a30edc4fd47beef6dc735c17ef4af0';

test('TC-E2E-01 (contract): inguard/core policy, severity, decide, and audit resolve and run in ESM and CJS', async () => {
  const esmUrl = import.meta.resolve('inguard/core');
  const cjsPath = require.resolve('inguard/core');
  assert.match(esmUrl, /\/dist\/esm\/core\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]core[\\/]index\.js$/);

  const esmMod = await import('inguard/core');
  const cjsMod = require('inguard/core');
  const rootMod = await import('inguard');
  const schemasMod = await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href);

  assert.notStrictEqual(esmMod.loadPolicy, cjsMod.loadPolicy);
  assert.notStrictEqual(esmMod.resolvePolicy, cjsMod.resolvePolicy);
  assert.notStrictEqual(esmMod.severityOf, cjsMod.severityOf);
  assert.notStrictEqual(esmMod.decide, cjsMod.decide);
  assert.notStrictEqual(esmMod.buildAuditRecord, cjsMod.buildAuditRecord);

  const defaultYaml = fs.readFileSync(
    rootMod.resolvePackagePath('assets', 'policies', 'default-v1.yaml'),
    'utf8',
  );

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    const handle = mod.loadPolicy(defaultYaml);
    assert.equal(handle.policySha256, DEFAULT_V1_SHA256, label);
    assert.equal(handle.policyDoc.schema, 'inguard.policy/1', label);

    const resolved = mod.resolvePolicy(handle, { tenant: 'default', type: 'default' });
    assert.equal(resolved.ok, true, label);
    assert.equal(resolved.policy.policy_sha256, DEFAULT_V1_SHA256, label);
    assert.deepEqual(
      mod.resolvePolicy(handle, { tenant: 'missing', type: 'default' }),
      { ok: false, code: 'policy_missing' },
      label,
    );

    assert.equal(
      mod.severityOf({ addressee: 'this_system', target: 'score_or_checks', mode: 'command' }),
      'critical',
      label,
    );
    const sevErr = new mod.SeverityError();
    assert.ok(sevErr instanceof Error, label);
    assert.equal(sevErr.code, 'judge_invalid', label);
    assert.equal(new mod.SeverityError('').message, '', label);

    const decision = mod.decide([], resolved.policy, []);
    assert.deepEqual(
      decision,
      { action: 'pass', severity: null, findings: [], dropped: [], errors: [] },
      label,
    );
    const holdDecision = mod.decide([], resolved.policy, [
      { source: 'core:policy', code: 'policy_missing' },
    ]);
    assert.equal(holdDecision.action, 'hold', label);
    assert.equal(schemasMod.validateSchema('decision', decision).ok, true, `${label}:decisionSchema`);

    const auditRow = mod.buildAuditRecord({
      record_kind: 'decision',
      stage: 'guard_input',
      channel: 'transcript',
      action: 'hold',
      ts: '2026-01-02T03:04:05.678Z',
    });
    assert.equal(auditRow.schema, 'inguard.audit/2', label);
    assert.equal(auditRow.action, 'hold', label);
    assert.equal(auditRow.ts, '2026-01-02T03:04:05.678Z', label);
    assert.equal(schemasMod.validateSchema('audit', auditRow).ok, true, `${label}:auditSchema`);
  }
});
