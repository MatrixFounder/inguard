import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

test('TC-UNIT-01 & TC-E2E-01: inguard/tool_policy resolves distinct ESM/CJS modules and contracts', async () => {
  const esmUrl = import.meta.resolve('inguard/tool_policy');
  const cjsPath = require.resolve('inguard/tool_policy');
  assert.match(esmUrl, /\/dist\/esm\/tool_policy\/index\.js$/);
  assert.match(cjsPath, /[\\/]dist[\\/]cjs[\\/]tool_policy[\\/]index\.js$/);

  const esmMod = await import('inguard/tool_policy');
  const cjsMod = require('inguard/tool_policy');
  assert.notStrictEqual(esmMod.check, cjsMod.check);
  assert.notStrictEqual(esmMod.verifyApproval, cjsMod.verifyApproval);
  assert.notStrictEqual(esmMod.toolPolicy, cjsMod.toolPolicy);

  const call = { tool: 'admin.tokens.mint', args: { scope: 'all' } };
  const expectedSha = '8a0c23b8e1d1348d0cc9cb2767c89c3796824437cc2b7d7de2a37e79c70d8a82';
  const policy = { schema: 'inguard.tool_policy/1', on_policy_missing: 'deny', tools: [] };
  const approval = {
    argsSha256: expectedSha,
    approverId: 'admin-1',
    agentActorId: 'agent-1',
  };

  for (const [label, mod] of [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ]) {
    assert.equal(Object.isFrozen(mod.TOOL_LABELS), true, label);
    assert.deepEqual(mod.TOOL_LABELS, ['A', 'B', 'C'], label);
    assert.equal(Object.isFrozen(mod.toolPolicy), true, label);
    assert.strictEqual(mod.toolPolicy.check, mod.check, label);
    assert.strictEqual(mod.toolPolicy.verifyApproval, mod.verifyApproval, label);

    assert.deepEqual(
      mod.toolPolicy.check(call, null),
      { verdict: 'deny', ruleId: 'policy_missing', argsSha256: expectedSha },
      label,
    );
    assert.deepEqual(
      mod.toolPolicy.check(call, policy, { labels: ['A'] }),
      { verdict: 'deny', ruleId: 'unlisted_tool', argsSha256: expectedSha },
      label,
    );
    assert.deepEqual(
      mod.toolPolicy.verifyApproval(call, approval),
      { verdict: 'allow' },
      label,
    );
  }
});
