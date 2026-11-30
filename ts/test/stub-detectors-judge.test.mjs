import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

test('TC-UNIT-01 & TC-E2E-01: inguard/detectors llmJudge and detect resolve in ESM and CJS and run real fenced calls', async () => {
  const esmMod = await import('inguard/detectors');
  const cjsMod = require('inguard/detectors');
  assert.notStrictEqual(esmMod.llmJudge, cjsMod.llmJudge);
  assert.notStrictEqual(esmMod.detect, cjsMod.detect);

  const ws = [{ idx: 0, unit_from: 0, unit_to: 0, token_count: 5, text: 'hello' }];

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    const calls = [];
    const transport = async (req) => {
      calls.push(req);
      return { json: { findings: [] }, callId: 'call-1' };
    };
    const judge = mod.llmJudge({ transport, rubric: 'wi63-v1', lang: 'ru' });
    assert.equal(judge.id, 'judge:wi63-v1', label);
    assert.equal(judge.revision, 'wi63-v1', label);
    assert.equal(judge.maxTokens, 1024, label);

    const res = await judge.run(ws);
    assert.equal(calls.length, 1, label);
    assert.equal(calls[0].purpose, 'guard', label);
    const nonce = /<<<DATA transcript ([0-9a-f]{32})>>>/.exec(calls[0].user)[1];
    assert.equal(res.findings.length, 0, label);
    assert.deepEqual(res.errors, [], label);
    assert.equal(res.windowMeta.length, 1, label);
    assert.equal(res.windowMeta[0].callId, 'call-1', label);
    assert.equal(
      res.windowMeta[0].nonceSha256,
      createHash('sha256').update(nonce).digest('hex'),
      label,
    );

    const viaDetect = await mod.detect(ws, judge, {
      deadlineMs: 5000,
      retry: { attempt: 2, reasons: ['not_found'] },
    });
    assert.deepEqual(viaDetect.errors, [], label);
    assert.equal(calls.length, 2, label);
    assert.equal(calls[1].attempt, 2, label);
  }
});
