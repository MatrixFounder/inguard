// Task 002-01: detector_error code set, archived /1 schemas, stored-document migration, decide A1.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import Ajv2020 from 'ajv/dist/2020.js';

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const readJson = (rel) => JSON.parse(fs.readFileSync(path.join(ROOT, rel), 'utf8'));

// sha256 of `git show a2ba8a7:schemas/<name>` (the shipped inguard.*/1 schemas).
const ARCHIVE_SHA256 = {
  'decision.schema.json': 'fb93e56186a9b8bd1004b433b936e9947bde09bd397b8dc5323f4770f187e01a',
  'audit.schema.json': '082e9cdc74ff72e3409b47b5b917a92782e65daffba52021e09f801a258f9547',
};

test('TC-UNIT-01: ERROR_CODES (TS) equals both schema enums, 17 members incl. detector_error', async () => {
  const esm = await import(new URL('../../dist/esm/_types.js', import.meta.url).href);
  const cjs = require('../../dist/cjs/_types.js');
  const decision = readJson('schemas/decision.schema.json').$defs.error_code.enum;
  const audit = readJson('schemas/audit.schema.json').$defs.error_code.enum;
  assert.equal(decision.length, 17);
  assert.ok(decision.includes('detector_error'));
  assert.deepEqual([...esm.ERROR_CODES], decision);
  assert.deepEqual([...cjs.ERROR_CODES], decision);
  assert.deepEqual(audit, decision);
});

test('TC-UNIT-02: archived /1 schemas are byte-identical to a2ba8a7', () => {
  const dir = path.join(ROOT, 'schemas', 'archive');
  assert.deepEqual(fs.readdirSync(dir).sort(), Object.keys(ARCHIVE_SHA256).sort());
  for (const [name, digest] of Object.entries(ARCHIVE_SHA256)) {
    const got = createHash('sha256').update(fs.readFileSync(path.join(dir, name))).digest('hex');
    assert.equal(got, digest, name);
  }
  assert.equal(readJson('schemas/archive/decision.schema.json').$id, 'inguard.decision/1');
  assert.equal(readJson('schemas/archive/audit.schema.json').$id, 'inguard.audit/1');
});

// Identical content in python/tests/test_schema_migration.py.
const STORED_DECISION_V1 = {
  action: 'hold',
  severity: null,
  findings: [],
  dropped: [],
  errors: [{ source: 'sidecar:horizon', code: 'sidecar_timeout' }],
};
const STORED_AUDIT_V1 = {
  schema: 'inguard.audit/1',
  record_kind: 'error',
  ts: '2026-11-28T22:00:00Z',
  stage: 'guard_input',
  channel: 'transcript',
  action: 'hold',
  error: { source: 'sidecar:horizon', code: 'sidecar_timeout' },
};

test('TC-UNIT-03: stored /1 documents keep a validator', async () => {
  for (const mod of [
    await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href),
    require('../../dist/cjs/_schemas.js'),
  ]) {
    assert.equal(mod.validateSchema('decision', STORED_DECISION_V1).ok, true);
    // The runtime audit validator is /2: a stored /1 row must not pass it.
    assert.equal(mod.validateSchema('audit', STORED_AUDIT_V1).ok, false);
  }
  const ajv = new Ajv2020({ strict: false, allErrors: true });
  const validate = ajv.compile(readJson('schemas/archive/audit.schema.json'));
  assert.equal(validate(STORED_AUDIT_V1), true, JSON.stringify(validate.errors));
});

test('TC-UNIT-04: decide treats detector_error as an overridable A1 code', async () => {
  const text = fs.readFileSync(path.join(ROOT, 'assets', 'policies', 'default-v1.yaml'), 'utf8');
  const esm = await import('inguard/core');
  for (const [label, core] of [['esm', esm], ['cjs', require('inguard/core')]]) {
    const res = core.resolvePolicy(core.loadPolicy(text), { tenant: 'default', type: 'default' });
    assert.equal(res.ok, true, label);
    const errors = [{ source: 'acme:rules', code: 'detector_error' }];
    const base = { ...res.policy, on_detector_error: 'hold', channel_error_overrides: {} };
    assert.equal(core.decide([], base, errors).action, 'hold', label);
    // No channel override: on_detector_error decides (separates A1 from always-hold).
    assert.equal(core.decide([], { ...base, on_detector_error: 'pass' }, errors).action, 'pass', label);
    assert.equal(core.decide([], { ...base, on_detector_error: 'mark' }, errors).action, 'mark', label);
    const over = { ...base, channel_error_overrides: { transcript: 'audit' } };
    assert.equal(core.decide([], over, errors, { channel: 'transcript' }).action, 'audit', label);
  }
});
