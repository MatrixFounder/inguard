import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { cpuMs, minCpuMsWithin } from './_timing.mjs';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const CORPUS = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/tool_policy.json'), 'utf8'));

async function loadModules() {
  const esmMod = await import('inguard/tool_policy');
  const cjsMod = require('inguard/tool_policy');
  const canonical = await import(new URL('../../dist/esm/_canonical.js', import.meta.url).href);
  assert.notStrictEqual(esmMod.check, cjsMod.check);
  assert.notStrictEqual(esmMod.verifyApproval, cjsMod.verifyApproval);
  return {
    modules: [
      ['esm', esmMod],
      ['cjs', cjsMod],
    ],
    sha256Canonical: canonical.sha256Canonical,
  };
}

function decodeNonFinite(value) {
  if (Array.isArray(value)) return value.map(decodeNonFinite);
  if (value !== null && typeof value === 'object') {
    const keys = Object.keys(value);
    if (keys.length === 1 && keys[0] === '$nonfinite') {
      return { NaN: Number.NaN, Infinity: Number.POSITIVE_INFINITY, '-Infinity': Number.NEGATIVE_INFINITY }[
        value.$nonfinite
      ];
    }
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, decodeNonFinite(v)]));
  }
  return value;
}

function resolvePolicy(ref) {
  if (ref === null) return null;
  if (ref === '__empty__') return {};
  return CORPUS.policies[ref];
}

test('TC-E2E-01: check and verifyApproval match all corpus/tool_policy.json vectors in ESM and CJS', async () => {
  const { modules, sha256Canonical } = await loadModules();

  for (const [label, mod] of modules) {
    for (const vec of CORPUS.check_vectors.filter((v) => !v.runtimes || v.runtimes.includes('ts'))) {
      const policy = resolvePolicy(vec.policy_ref);
      const call = { tool: vec.call.tool, args: decodeNonFinite(vec.call.args) };
      const res = mod.check(call, policy, vec.session_labels === null ? null : { labels: vec.session_labels });
      assert.equal(Object.isFrozen(res), true, `${label}:${vec.id} frozen`);
      assert.deepEqual(
        res,
        {
          verdict: vec.expected.verdict,
          ruleId: vec.expected.rule_id,
          argsSha256: vec.expected.args_sha256,
        },
        `${label}:${vec.id}`,
      );
      if (vec.expected.args_sha256 !== null) {
        assert.equal(
          res.argsSha256,
          sha256Canonical({ tool: vec.call.tool, args: vec.call.args }),
          `${label}:${vec.id} canonical sha256`,
        );
      }
    }

    for (const vec of CORPUS.schema_vectors) {
      const rule = { id: 'sv', match: 'sv.run', verdict: 'allow', labels: ['B'] };
      if (vec.slot === 'args_schema') rule.args_schema = vec.schema;
      else rule.deny_if = { args_schema_not: vec.schema };
      const policy = { schema: 'inguard.tool_policy/1', on_policy_missing: 'deny', tools: [rule] };
      const res = mod.check({ tool: 'sv.run', args: vec.args }, policy, { labels: [] });
      const expected =
        vec.expected === 'policy_invalid' || vec.expected === 'invalid_args'
          ? { verdict: 'deny', ruleId: vec.expected }
          : { verdict: vec.expected, ruleId: 'sv' };
      assert.deepEqual({ verdict: res.verdict, ruleId: res.ruleId }, expected, `${label}:schema:${vec.id}`);
    }

    for (const vec of CORPUS.approval_vectors.filter((v) => !v.runtimes || v.runtimes.includes('ts'))) {
      const res = mod.verifyApproval(vec.call, {
        argsSha256: vec.approval.args_sha256,
        approverId: vec.approval.approver_id,
        agentActorId: vec.approval.agent_actor_id,
      });
      assert.equal(Object.isFrozen(res), true, `${label}:${vec.id} frozen`);
      const expected =
        vec.expected.reason === null
          ? { verdict: vec.expected.verdict }
          : { verdict: vec.expected.verdict, reason: vec.expected.reason };
      assert.deepEqual(res, expected, `${label}:${vec.id}`);
    }
  }
});

test('TC-UNIT-01: Q10(g)-adapted policy, deny_if matches/equals/args_schema_not, and glob anchoring (AC-5.2, AC-5.4, AC-5.5)', async () => {
  const { modules } = await loadModules();
  const q10 = CORPUS.policies.q10_admin;

  for (const [label, mod] of modules) {
    // Escaped anchored globs: literal `.` never matches arbitrary chars; `*` does not cross `.`; `**` crosses `.`
    assert.equal(
      mod.check({ tool: 'adminXtokensXmint', args: {} }, q10).ruleId,
      'unlisted_tool',
      `${label}: dot is literal`,
    );
    assert.equal(
      mod.check({ tool: 'admin.tokens.sub.mint', args: {} }, q10).ruleId,
      'unlisted_tool',
      `${label}: single * does not cross dot`,
    );
    assert.equal(
      mod.check({ tool: 'admin.llm_configs.a.b.c', args: {} }, q10).ruleId,
      'deny-llm-configs',
      `${label}: ** crosses multiple dots`,
    );
    assert.equal(
      mod.check({ tool: 'admin.llm_configs.', args: {} }, q10).ruleId,
      'unlisted_tool',
      `${label}: ** requires at least one char`,
    );

    // Non-array steps or explicit null steps deny even with when_missing: 'ignore'
    assert.equal(
      mod.check({ tool: 'admin.conversation_types.patch', args: { id: 1, steps: null } }, q10).verdict,
      'deny',
      `${label}: explicit null steps denies`,
    );
    assert.equal(
      mod.check({ tool: 'admin.conversation_types.patch', args: { id: 1, steps: { a: 'guard_input' } } }, q10).verdict,
      'deny',
      `${label}: object steps denies`,
    );

    // deny_if matches (portable regex without inline flags), equals (strict type), and args_schema_not
    const customPolicy = {
      schema: 'inguard.tool_policy/1',
      on_policy_missing: 'deny',
      tools: [
        {
          id: 'r-search',
          match: 'search.run',
          verdict: 'allow',
          labels: ['B'],
          deny_if: [
            { path: '$.q', op: 'matches', value: '[Dd][Rr][Oo][Pp][ \t]+[Tt][Aa][Bb][Ll][Ee]' },
            { path: '$.flag', op: 'equals', value: true, when_missing: 'ignore' },
            { path: '$.count', op: 'equals', value: 1, when_missing: 'ignore' },
            {
              args_schema_not: {
                type: 'object',
                required: ['q'],
                properties: { q: { type: 'string', minLength: 1 } },
              },
            },
          ],
        },
      ],
    };
    assert.equal(mod.check({ tool: 'search.run', args: { q: 'ok' } }, customPolicy).verdict, 'allow', label);
    assert.equal(mod.check({ tool: 'search.run', args: { q: 'DROP TABLE users' } }, customPolicy).verdict, 'deny', label);
    assert.equal(mod.check({ tool: 'search.run', args: { q: '' } }, customPolicy).verdict, 'deny', `${label}: args_schema_not`);
    // Type-exact equals: 1 !== true and true !== 1
    assert.equal(
      mod.check({ tool: 'search.run', args: { q: 'ok', flag: 1, count: true } }, customPolicy).verdict,
      'allow',
      `${label}: 1 !== true and true !== 1 in equals`,
    );
    assert.equal(
      mod.check({ tool: 'search.run', args: { q: 'ok', flag: true } }, customPolicy).verdict,
      'deny',
      `${label}: exact true hits equals`,
    );
    assert.equal(
      mod.check({ tool: 'search.run', args: { q: 'ok', count: 1 } }, customPolicy).verdict,
      'deny',
      `${label}: exact 1 hits equals`,
    );

    // SessionLabels passed as ReadonlySet<ToolLabel>
    const setLabels = { labels: new Set(['A']) };
    assert.equal(
      mod.check({ tool: 'billing.charge', args: { amount: 50 } }, CORPUS.policies.precedence_and_schema, setLabels).verdict,
      'approve',
      `${label}: Set sessionLabels works`,
    );
  }
});

test('TC-UNIT-02: NaN/Infinity invalid_args, prototype-pollution paths, unsafe schemas, and verifyApproval edge cases (AC-5.1, AC-5.3, AC-5.6)', async () => {
  const { modules } = await loadModules();
  const policy = CORPUS.policies.precedence_and_schema;

  for (const [label, mod] of modules) {
    // Non-JCS NaN / Infinity / -Infinity / cyclic args -> invalid_args with argsSha256: null
    for (const badArgs of [{ n: Number.NaN }, { n: Number.POSITIVE_INFINITY }, { n: Number.NEGATIVE_INFINITY }]) {
      assert.deepEqual(
        mod.check({ tool: 'notes.read', args: badArgs }, policy),
        { verdict: 'deny', ruleId: 'invalid_args', argsSha256: null },
        `${label}: non-JCS args`,
      );
    }
    const cyclic = {};
    cyclic.self = cyclic;
    assert.deepEqual(
      mod.check({ tool: 'notes.read', args: cyclic }, policy),
      { verdict: 'deny', ruleId: 'invalid_args', argsSha256: null },
      `${label}: cyclic args`,
    );

    // Prototype pollution segments banned in deny_if.path -> policy_invalid (and never reads Object.prototype)
    for (const badPath of ['$.__proto__.polluted', '$.constructor.name', '$.a.prototype.x']) {
      const badPolicy = {
        schema: 'inguard.tool_policy/1',
        on_policy_missing: 'deny',
        tools: [
          {
            id: 'proto-rule',
            match: 'notes.read',
            verdict: 'allow',
            deny_if: { path: badPath, op: 'equals', value: 'x', when_missing: 'ignore' },
          },
        ],
      };
      const res = mod.check({ tool: 'notes.read', args: { id: '1' } }, badPolicy);
      assert.equal(res.verdict, 'deny', `${label}: ${badPath}`);
      assert.equal(res.ruleId, 'policy_invalid', `${label}: ${badPath}`);
    }

    // Inherited Object.prototype keys like `toString` are NOT own properties of args
    const toStringPolicy = {
      schema: 'inguard.tool_policy/1',
      on_policy_missing: 'deny',
      tools: [
        {
          id: 'own-prop-check',
          match: 'notes.read',
          verdict: 'allow',
          labels: ['B'],
          deny_if: { path: '$.toString', op: 'missing_item', value: 'x', when_missing: 'ignore' },
        },
      ],
    };
    assert.equal(
      mod.check({ tool: 'notes.read', args: { id: '1' } }, toStringPolicy).verdict,
      'allow',
      `${label}: Object.prototype.toString treated as missing own property`,
    );

    // Inline flag `(?i)` in `deny_if.matches` is banned by _redos.checkRegexSafety -> policy_invalid
    const inlineFlagPolicy = {
      schema: 'inguard.tool_policy/1',
      on_policy_missing: 'deny',
      tools: [
        {
          id: 'bad-inline-flag',
          match: 'notes.read',
          verdict: 'allow',
          deny_if: { path: '$.id', op: 'matches', value: '(?i)abc' },
        },
      ],
    };
    assert.equal(
      mod.check({ tool: 'notes.read', args: { id: '1' } }, inlineFlagPolicy).ruleId,
      'policy_invalid',
      `${label}: inline flag rejected by _redos`,
    );

    // Invalid JSON Schema, dangling local $ref, external $ref, and unsafe pattern in args_schema -> policy_invalid
    for (const badSchema of [
      { type: 12345 },
      { $ref: '#/$defs/missing' },
      { $ref: 'https://evil.tld/schema.json' },
      { type: 'object', properties: { q: { type: 'string', pattern: '(a+)+$' } } },
    ]) {
      const badArgsSchemaPolicy = {
        schema: 'inguard.tool_policy/1',
        on_policy_missing: 'deny',
        tools: [
          {
            id: 'bad-schema',
            match: 'notes.read',
            verdict: 'allow',
            args_schema: badSchema,
          },
        ],
      };
      assert.equal(
        mod.check({ tool: 'notes.read', args: { id: '1' } }, badArgsSchemaPolicy).ruleId,
        'policy_invalid',
        `${label}: bad args_schema -> policy_invalid`,
      );
    }

    // Exponential diamond DAG fails closed to invalid_args in bounded time
    let dag = { v: 1 };
    for (let d = 0; d < 20; d += 1) {
      dag = { a: dag, b: dag };
    }
    assert.deepEqual(
      mod.check({ tool: 'notes.read', args: dag }, policy),
      { verdict: 'deny', ruleId: 'invalid_args', argsSha256: null },
      `${label}: diamond DAG fails closed`,
    );

    // Portable ECMA \s inside args_schema pattern matches U+1680 identically to Python
    const wsSchemaPolicy = {
      schema: 'inguard.tool_policy/1',
      on_policy_missing: 'deny',
      tools: [
        {
          id: 'ws-pat',
          match: 'notes.read',
          verdict: 'allow',
          labels: ['B'],
          args_schema: {
            type: 'object',
            required: ['s'],
            properties: { s: { type: 'string', pattern: '^a\\sb$' } },
          },
        },
      ],
    };
    assert.equal(
      mod.check({ tool: 'notes.read', args: { s: 'a\u1680b' } }, wsSchemaPolicy).verdict,
      'allow',
      `${label}: ECMA \\s matches U+1680`,
    );

    // verifyApproval rejects NaN call args and uppercase/short hashes
    assert.deepEqual(
      mod.verifyApproval(
        { tool: 'notes.read', args: { n: Number.NaN } },
        { argsSha256: '0'.repeat(64), approverId: 'admin', agentActorId: 'agent' },
      ),
      { verdict: 'deny', reason: 'args_sha256_mismatch' },
      `${label}: verifyApproval NaN args`,
    );
    assert.deepEqual(
      mod.verifyApproval(
        { tool: 'notes.read', args: { id: 'n-1' } },
        {
          argsSha256: '1958F51EEB4D0279A5983ACF27649DA476630A3828ECC00D7037EED23581EAAC',
          approverId: 'admin',
          agentActorId: 'agent',
        },
      ),
      { verdict: 'deny', reason: 'args_sha256_mismatch' },
      `${label}: verifyApproval rejects uppercase hex`,
    );
  }
});

const ALLOW_ALL = {
  schema: 'inguard.tool_policy/1',
  on_policy_missing: 'deny',
  tools: [{ id: 'any', match: '**', verdict: 'allow', labels: ['B'] }],
};
const INVALID_ARGS = { verdict: 'deny', ruleId: 'invalid_args', argsSha256: null };
const CLEAN = { labels: [] };

function nestedArgs(hops) {
  let node = {};
  for (let i = 0; i < hops; i += 1) node = { a: node };
  return node;
}

test('B2: tool name bound (256 code points, no line breaks) and glob DoS', async () => {
  const { modules } = await loadModules();
  for (const [label, mod] of modules) {
    assert.equal(mod.check({ tool: 'a'.repeat(256), args: {} }, ALLOW_ALL, CLEAN).verdict, 'allow', `${label}: 256 ok`);
    assert.deepEqual(mod.check({ tool: 'a'.repeat(257), args: {} }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: 257 denied`);
    assert.equal(mod.check({ tool: '\u{1F600}'.repeat(256), args: {} }, ALLOW_ALL, CLEAN).verdict, 'allow', `${label}: 256 astral code points ok`);
    assert.deepEqual(mod.check({ tool: '\u{1F600}'.repeat(257), args: {} }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: 257 astral denied`);
    const hugeMs = minCpuMsWithin(
      () => assert.deepEqual(mod.check({ tool: 'a'.repeat(5_000_000), args: {} }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: huge`),
      2000,
    );
    assert.ok(hugeMs < 2000, `${label}: huge tool name rejected quickly (${hugeMs}ms cpu)`);
    for (const brk of ['\n', '\r', '\u2028', '\u2029', '\u0085']) {
      assert.deepEqual(mod.check({ tool: `a${brk}b`, args: {} }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: line break U+${brk.charCodeAt(0).toString(16)}`);
    }
    // Empty tool name stays an unlisted tool, not invalid_args.
    assert.equal(mod.check({ tool: '', args: {} }, ALLOW_ALL, CLEAN).ruleId, 'unlisted_tool', label);
    // Worst-case glob rules at the 256 boundary stay fast.
    const heavy = {
      schema: 'inguard.tool_policy/1',
      on_policy_missing: 'deny',
      tools: Array.from({ length: 200 }, (_, i) => ({ id: `h${i}`, match: `${'*a'.repeat(20)}**b`, verdict: 'allow', labels: ['B'] })),
    };
    const heavyMs = minCpuMsWithin(
      () => assert.equal(mod.check({ tool: 'a'.repeat(256), args: {} }, heavy, CLEAN).ruleId, 'unlisted_tool', label),
      2000,
    );
    assert.ok(heavyMs < 2000, `${label}: heavy glob policy fast (${heavyMs}ms cpu)`);
  }
});

test('M4: depth 64 / 100_000 node boundaries for args and policy document', async () => {
  const { modules } = await loadModules();
  for (const [label, mod] of modules) {
    assert.equal(mod.check({ tool: 'x', args: nestedArgs(64) }, ALLOW_ALL, CLEAN).verdict, 'allow', `${label}: depth 64 ok`);
    assert.deepEqual(mod.check({ tool: 'x', args: nestedArgs(65) }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: depth 65`);
    assert.deepEqual(mod.check({ tool: 'x', args: nestedArgs(20000) }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: depth 20000`);
    // root + array + n scalars
    assert.equal(mod.check({ tool: 'x', args: { a: new Array(99_998).fill(0) } }, ALLOW_ALL, CLEAN).verdict, 'allow', `${label}: 100000 nodes ok`);
    assert.deepEqual(mod.check({ tool: 'x', args: { a: new Array(99_999).fill(0) } }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: 100001 nodes`);

    // Policy document depth: tools(1) > rule(2) > args_schema(3) > k nested `not`
    const policyWithNots = (k) => {
      let schema = {};
      for (let i = 0; i < k; i += 1) schema = { not: schema };
      return {
        schema: 'inguard.tool_policy/1',
        on_policy_missing: 'deny',
        tools: [{ id: 'deep', match: 'x', verdict: 'allow', labels: ['B'], args_schema: schema }],
      };
    };
    assert.equal(mod.check({ tool: 'x', args: {} }, policyWithNots(61), CLEAN).ruleId, 'deep', `${label}: policy depth 64 compiles`);
    assert.equal(mod.check({ tool: 'x', args: {} }, policyWithNots(62), CLEAN).ruleId, 'policy_invalid', `${label}: policy depth 65`);
    assert.equal(mod.check({ tool: 'x', args: {} }, policyWithNots(70), CLEAN).ruleId, 'policy_invalid', `${label}: policy depth 73`);
    let deepSchema = {};
    for (let i = 0; i < 20000; i += 1) deepSchema = { not: deepSchema };
    const hugePolicy = { ...ALLOW_ALL, tools: [{ id: 'deep', match: 'x', verdict: 'allow', args_schema: deepSchema }] };
    assert.equal(mod.check({ tool: 'x', args: {} }, hugePolicy, CLEAN).ruleId, 'policy_invalid', `${label}: policy depth 20000`);
    const bigPolicy = {
      ...ALLOW_ALL,
      tools: [{ id: 'big', match: 'x', verdict: 'allow', args_schema: { enum: new Array(100_000).fill(0) } }],
    };
    assert.equal(mod.check({ tool: 'x', args: {} }, bigPolicy, CLEAN).ruleId, 'policy_invalid', `${label}: policy node limit`);
  }
});

test('M6: hostile args never throw and are snapshotted once', async () => {
  const { modules } = await loadModules();
  for (const [label, mod] of modules) {
    const thrower = {};
    Object.defineProperty(thrower, 'x', { enumerable: true, get() { throw new Error('boom'); } });
    assert.deepEqual(mod.check({ tool: 'x', args: thrower }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: throwing getter`);
    assert.deepEqual(mod.check({ tool: 'x', args: { nested: [thrower] } }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: nested throwing getter`);

    const proxy = new Proxy({}, { ownKeys() { throw new Error('ownKeys'); } });
    assert.deepEqual(mod.check({ tool: 'x', args: proxy }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: proxy ownKeys`);
    const protoProxy = new Proxy({}, { getPrototypeOf() { throw new Error('proto'); } });
    assert.deepEqual(mod.check({ tool: 'x', args: protoProxy }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: proxy getPrototypeOf`);
    const callProxy = new Proxy({ tool: 'x', args: {} }, { get() { throw new Error('call'); } });
    assert.deepEqual(mod.check(callProxy, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: call proxy`);
    assert.deepEqual(
      mod.verifyApproval(callProxy, { argsSha256: '0'.repeat(64), approverId: 'a', agentActorId: 'b' }),
      { verdict: 'deny', reason: 'args_sha256_mismatch' },
      `${label}: verifyApproval hostile call`,
    );
    for (const bad of [undefined, null, 5, 'str', [], () => 1]) {
      assert.deepEqual(mod.check({ tool: 'x', args: bad }, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: args ${String(bad)}`);
    }
    assert.deepEqual(mod.check(null, ALLOW_ALL, CLEAN), INVALID_ARGS, `${label}: null call`);
    const policyProxy = new Proxy({ a: 1 }, { ownKeys() { throw new Error('policy'); } });
    assert.equal(mod.check({ tool: 'x', args: {} }, policyProxy, CLEAN).ruleId, 'policy_invalid', `${label}: hostile policy`);

    // The value that is hashed is the value that is evaluated: a getter is read exactly once.
    let reads = 0;
    const flip = {};
    Object.defineProperty(flip, 'mode', { enumerable: true, get() { reads += 1; return reads === 1 ? 'safe' : 'evil'; } });
    const policy = {
      ...ALLOW_ALL,
      tools: [{ id: 'flip', match: 'x', verdict: 'allow', labels: ['B'], deny_if: { path: '$.mode', op: 'equals', value: 'evil' } }],
    };
    const res = mod.check({ tool: 'x', args: flip }, policy, CLEAN);
    assert.equal(reads, 1, `${label}: getter read once`);
    assert.equal(res.verdict, 'allow', `${label}: evaluated value equals hashed value`);
  }
});

test('M3: sessionLabels omitted/null is tainted {A}; invalid values raise typed errors', async () => {
  const { modules } = await loadModules();
  const policy = {
    ...ALLOW_ALL,
    tools: [{ id: 'c', match: 'x', verdict: 'allow', labels: ['C'] }],
  };
  for (const [label, mod] of modules) {
    assert.equal(mod.check({ tool: 'x', args: {} }, policy).verdict, 'approve', `${label}: omitted`);
    assert.equal(mod.check({ tool: 'x', args: {} }, policy, null).verdict, 'approve', `${label}: null`);
    assert.equal(mod.check({ tool: 'x', args: {} }, policy, undefined).verdict, 'approve', `${label}: undefined`);
    assert.equal(mod.check({ tool: 'x', args: {} }, policy, { labels: [] }).verdict, 'allow', `${label}: empty`);
    assert.equal(mod.check({ tool: 'x', args: {} }, policy, { labels: new Set(['B']) }).verdict, 'allow', `${label}: B only`);
    assert.throws(() => mod.check({ tool: 'x', args: {} }, policy, { labels: ['X'] }), RangeError, label);
    assert.throws(() => mod.check({ tool: 'x', args: {} }, policy, { labels: 'A' }), TypeError, label);
    assert.throws(() => mod.check({ tool: 'x', args: {} }, policy, { labels: null }), TypeError, label);
    assert.throws(() => mod.check({ tool: 'x', args: {} }, policy, {}), TypeError, label);
    assert.throws(() => mod.check({ tool: 'x', args: {} }, policy, ['A']), TypeError, label);
    assert.throws(() => mod.check({ tool: 'x', args: {} }, policy, 'A'), TypeError, label);
  }
});

test('m2: allow-listed schemas reach ajv and compile silently (no console output)', async () => {
  const { modules } = await loadModules();
  const originals = {};
  const logged = [];
  for (const m of ['log', 'warn', 'error', 'info', 'debug']) {
    originals[m] = console[m];
    console[m] = (...a) => logged.push([m, ...a]);
  }
  const verdicts = [];
  try {
    for (const [, mod] of modules) {
      // Each of these would warn under ajv strict mode (missing type, union types, tuples).
      for (const [schema, args, expected] of [
        [{ type: 'object', properties: { q: { minLength: 1 } }, required: ['q'] }, { q: 'x' }, 'allow'],
        [{ type: 'object', properties: { q: { type: ['string', 'number'] } } }, { q: 1 }, 'allow'],
        [{ type: 'object', properties: { q: { prefixItems: [{ type: 'string' }] } } }, { q: [1] }, 'deny'],
      ]) {
        const policy = { ...ALLOW_ALL, tools: [{ id: 'f', match: 'x', verdict: 'allow', args_schema: schema }] };
        const res = mod.check({ tool: 'x', args }, policy, CLEAN);
        verdicts.push([res.ruleId, res.verdict, expected]);
      }
    }
  } finally {
    Object.assign(console, originals);
  }
  for (const [ruleId, verdict, expected] of verdicts) {
    assert.equal(ruleId, 'f', 'schema reached ajv and was evaluated');
    assert.equal(verdict, expected);
  }
  assert.deepEqual(logged, []);
});

test('m3: glob DP early exit makes dead rules far cheaper than live ones', async () => {
  const { modules } = await loadModules();
  const policyFor = (match) => ({
    schema: 'inguard.tool_policy/1',
    on_policy_missing: 'deny',
    tools: Array.from({ length: 3000 }, (_, i) => ({ id: `r${i}`, match, verdict: 'allow', labels: ['B'] })),
  });
  const dead = policyFor(`b${'*a'.repeat(127)}`); // dies on the first token
  const live = policyFor(`${'*a'.repeat(127)}b`); // every row stays alive until the last token
  for (const [label, mod] of modules) {
    const run = (policy) => () => {
      const res = mod.check({ tool: 'a'.repeat(256), args: {} }, policy, CLEAN);
      assert.equal(res.ruleId, 'unlisted_tool', label);
    };
    run(dead)();
    // CPU time, interleaved dead/live minima (load-robust).
    let deadMs = Infinity;
    let liveMs = Infinity;
    for (let i = 0; i < 4 && !(deadMs * 4 < liveMs); i += 1) {
      deadMs = Math.min(deadMs, cpuMs(run(dead)));
      liveMs = Math.min(liveMs, cpuMs(run(live)));
    }
    assert.ok(deadMs * 4 < liveMs, `${label}: dead ${deadMs}ms should be much cheaper than live ${liveMs}ms`);
  }
});

test('m4: verifyApproval trims Unicode White_Space and Cf before the empty check', async () => {
  const { modules, sha256Canonical } = await loadModules();
  const call = { tool: 'x', args: { id: 1 } };
  const sha = sha256Canonical(call);
  for (const [label, mod] of modules) {
    for (const ch of ['\u200b', '\u00a0', '\u3000', '\ufeff', '\u2028', '\u00ad', '\u0085', ' \u200b\u00a0\t']) {
      assert.deepEqual(
        mod.verifyApproval(call, { argsSha256: sha, approverId: ch, agentActorId: 'agent' }),
        { verdict: 'deny', reason: 'empty_approver_id' },
        `${label}: approver ${JSON.stringify(ch)}`,
      );
      assert.deepEqual(
        mod.verifyApproval(call, { argsSha256: sha, approverId: 'human', agentActorId: ch }),
        { verdict: 'deny', reason: 'self_approval_forbidden' },
        `${label}: actor ${JSON.stringify(ch)}`,
      );
    }
    assert.deepEqual(mod.verifyApproval(call, { argsSha256: sha, approverId: ' human\u200b', agentActorId: 'agent' }), { verdict: 'allow' }, label);
    // Exact (case-sensitive, no normalization) identity comparison.
    assert.deepEqual(mod.verifyApproval(call, { argsSha256: sha, approverId: 'Agent', agentActorId: 'agent' }), { verdict: 'allow' }, label);
    assert.deepEqual(mod.verifyApproval(call, { argsSha256: sha, approverId: 'agent', agentActorId: 'agent' }), { verdict: 'deny', reason: 'self_approval_forbidden' }, label);
  }
});

test('B1: schema validation uses portable ECMAScript regexes for property keywords', async () => {
  const { modules } = await loadModules();
  for (const [label, mod] of modules) {
    const policy = (schema) => ({ ...ALLOW_ALL, tools: [{ id: 'p', match: 'x', verdict: 'allow', labels: ['B'], args_schema: schema }] });
    const cases = [
      [{ type: 'object', patternProperties: { '^a$': { type: 'integer' } }, additionalProperties: false }, { 'a\n': 'str' }],
      [{ type: 'object', patternProperties: { '^x.y$': { type: 'integer' } }, additionalProperties: false }, { 'x\ry': 1 }],
      [{ type: 'object', patternProperties: { '^a\\sb$': { type: 'integer' } }, additionalProperties: false }, { 'a\u001cb': 1 }],
      [{ type: 'object', propertyNames: { pattern: '^a$' } }, { 'a\n': 1 }],
    ];
    for (const [schema, args] of cases) {
      assert.equal(mod.check({ tool: 'x', args }, policy(schema), CLEAN).verdict, 'deny', `${label}: ${JSON.stringify(schema)}`);
    }
  }
});

test('m5/m8: duplicate rule ids invalid; compiled schemas are cached safely', async () => {
  const { modules } = await loadModules();
  for (const [label, mod] of modules) {
    const dup = {
      ...ALLOW_ALL,
      tools: [
        { id: 'same', match: 'a', verdict: 'allow', labels: ['B'] },
        { id: 'same', match: 'b', verdict: 'allow', labels: ['B'] },
      ],
    };
    assert.equal(mod.check({ tool: 'a', args: {} }, dup, CLEAN).ruleId, 'policy_invalid', label);
    for (let i = 0; i < 300; i += 1) {
      const policy = { ...ALLOW_ALL, tools: [{ id: 'r', match: 'x', verdict: 'allow', labels: ['B'], args_schema: { type: 'object', maxProperties: i + 1 } }] };
      assert.equal(mod.check({ tool: 'x', args: {} }, policy, CLEAN).verdict, 'allow', `${label}: schema ${i}`);
    }
  }
});

// --------------------------------------------------------------------------------------
// Task 002-31 (rule C-14; operator decision 2026-12-02: the compiled-policy cache is Python-only).
// TS compiles on every call, as before. These tests pin that behaviour and the verdicts that a
// cache keyed on part of the policy would get wrong (counted work only, no wall-clock).
// --------------------------------------------------------------------------------------

async function loadCounted() {
  const { modules } = await loadModules();
  const stats = {
    esm: await import(new URL('../../dist/esm/tool_policy/_stats.js', import.meta.url).href),
    cjs: require('../../dist/cjs/tool_policy/_stats.js'),
  };
  return modules.map(([label, mod]) => {
    stats[label].__resetToolPolicyStats();
    return {
      label,
      mod,
      stats: stats[label],
      count: () => stats[label].__toolPolicyStats().compileCount,
    };
  });
}

const cachePolicy = (id, verdict = 'allow') => ({
  schema: 'inguard.tool_policy/1',
  on_policy_missing: 'deny',
  tools: [{ id, match: 'x', verdict, labels: ['B'] }],
});
const callX = { tool: 'x', args: {} };

test('002-31 TS compiles on every call: the counter grows by one per call', async () => {
  for (const rt of await loadCounted()) {
    const policy = cachePolicy('r');
    for (let i = 1; i <= 20; i += 1) {
      assert.equal(rt.mod.check(callX, policy, CLEAN).verdict, 'allow', rt.label);
      assert.equal(rt.count(), i, `${rt.label}: call ${i}`);
    }
    policy.tools[0].verdict = 'deny';
    assert.equal(rt.mod.check(callX, policy, CLEAN).verdict, 'deny', `${rt.label}: mutation applies`);
    assert.equal(rt.count(), 21, rt.label);
    // A throwing getter, a proxy and a cycle never compile and never throw.
    const getter = cachePolicy('r');
    Object.defineProperty(getter, 'on_policy_missing', {
      enumerable: true,
      get() {
        throw new Error('boom');
      },
    });
    const cyc = cachePolicy('r');
    cyc.self = cyc;
    for (const bad of [getter, cyc, new Proxy(cachePolicy('r'), { ownKeys() { throw new Error('trap'); } })]) {
      const v = rt.mod.check(callX, bad, CLEAN);
      assert.deepEqual([v.verdict, v.ruleId], ['deny', 'policy_invalid'], rt.label);
    }
    assert.equal(rt.count(), 21, `${rt.label}: hostile policies do not compile`);
  }
});

test('002-31 each policy gets its own verdict: rule_of_two and schema are part of the compiled input', async () => {
  for (const rt of await loadCounted()) {
    const tools = [{ id: 'c', match: 'x', verdict: 'approve', labels: ['C'] }];
    const off = { schema: 'inguard.tool_policy/1', on_policy_missing: 'deny', rule_of_two: { enabled: false, downgrade_action: 'approve' }, tools };
    const on = { schema: 'inguard.tool_policy/1', on_policy_missing: 'deny', rule_of_two: { enabled: true, downgrade_action: 'deny' }, tools };
    const tainted = { labels: ['A'] };
    for (const order of [[off, on], [on, off]]) {
      rt.stats.__resetToolPolicyStats();
      const got = order.map((p) => rt.mod.check(callX, p, tainted).verdict);
      const want = order.map((p) => (p === off ? 'approve' : 'deny'));
      assert.deepEqual(got, want, `${rt.label}: rule_of_two`);
      assert.equal(rt.count(), 2, `${rt.label}: separate compiles`);
    }
    const good = cachePolicy('r');
    const bogus = { ...cachePolicy('r'), schema: 'bogus/9' };
    for (const order of [[good, bogus], [bogus, good]]) {
      const got = order.map((p) => rt.mod.check(callX, p, CLEAN).ruleId);
      assert.deepEqual(got, order.map((p) => (p === good ? 'r' : 'policy_invalid')), `${rt.label}: schema const`);
    }
  }
});

test('002-31 lone surrogates in deny_fields / deny_if values compile and apply (HEAD verdicts)', async () => {
  for (const rt of await loadCounted()) {
    const shapes = [
      { deny_fields: ['\uD800'] },
      { deny_if: { path: '$.a', op: 'equals', value: '\uDC00', when_missing: 'ignore' } },
      { deny_if: { path: '$.a', op: 'missing_item', value: '\uD83D', when_missing: 'ignore' } },
    ];
    for (const extra of shapes) {
      const policy = cachePolicy('r');
      Object.assign(policy.tools[0], extra);
      const v = rt.mod.check(callX, policy, CLEAN);
      assert.deepEqual([v.verdict, v.ruleId], ['allow', 'r'], `${rt.label}: ${JSON.stringify(extra)}`);
    }
  }
});

function reachableFrom(root) {
  const seen = new Set();
  const stack = [root];
  while (stack.length > 0) {
    const node = stack.pop();
    if ((typeof node !== 'object' && typeof node !== 'function') || node === null || seen.has(node)) continue;
    seen.add(node);
    if (node instanceof Map) for (const [k, v] of node) stack.push(k, v);
    else if (node instanceof Set) for (const v of node) stack.push(v);
    for (const key of Reflect.ownKeys(node)) {
      const d = Object.getOwnPropertyDescriptor(node, key);
      if (d && 'value' in d) stack.push(d.value);
    }
  }
  return seen;
}

test('002-31 m2: a failing validation leaves no args key name reachable from the schema cache', async () => {
  for (const rt of await loadCounted()) {
    const MARK = 'ARGS-KEY-MARKER-31';
    const policy = cachePolicy('r');
    policy.tools[0].args_schema = { type: 'object', additionalProperties: false, properties: { ok: { type: 'string' } } };
    policy.tools[0].deny_if = [{ args_schema_not: { type: 'object', required: ['ok'], additionalProperties: false, properties: { ok: { type: 'string' } } } }];
    const v = rt.mod.check({ tool: 'x', args: { [MARK]: 1 } }, policy, CLEAN);
    assert.equal(v.verdict, 'deny', rt.label);
    const cached = rt.stats.__toolPolicySchemaCacheValues();
    assert.ok(cached.length >= 2, `${rt.label}: the probe sees the cached validators`);
    for (const fn of cached) assert.equal(fn.errors, null, `${rt.label}: errors reset`);
    for (const node of reachableFrom(cached)) {
      for (const key of Reflect.ownKeys(node)) {
        const d = Object.getOwnPropertyDescriptor(node, key);
        assert.ok(!String(key).includes(MARK), `${rt.label}: key name retained`);
        if (d && typeof d.value === 'string') assert.ok(!d.value.includes(MARK), `${rt.label}: value retained`);
      }
    }
  }
});

test('002-31 m2: recursive $ref sub-validators and the args_schema site keep no args key name', async () => {
  for (const rt of await loadCounted()) {
    const node = {
      $defs: { n: { type: 'object', additionalProperties: false, properties: { child: { $ref: '#/$defs/n' }, v: { type: 'string' } } } },
      $ref: '#/$defs/n',
    };
    const cases = [
      [{ args_schema: node }, { child: { child: { 'MARK-REC-A-31': 1 } } }],
      [{ deny_if: [{ args_schema_not: node }] }, { child: { 'MARK-REC-N-31': 1 } }],
      [
        { args_schema: { type: 'object', additionalProperties: false, properties: { ok: { type: 'string' } } } },
        { 'MARK-SITE-31': 1 },
      ],
    ];
    for (const [extra, args] of cases) {
      const policy = cachePolicy('r');
      Object.assign(policy.tools[0], extra);
      // args_schema_not denies when the args fail the schema; these args fail it, so the recursive
      // validator runs a failing pass at both sites.
      const verdict = rt.mod.check({ tool: 'x', args }, policy, CLEAN).verdict;
      assert.equal(verdict, 'deny', `${rt.label}: ${JSON.stringify(Object.keys(extra))}`);
    }
    const cached = rt.stats.__toolPolicySchemaCacheValues();
    assert.ok(cached.length >= 3, `${rt.label}: probe sees the validators`);
    for (const obj of reachableFrom(cached)) {
      for (const key of Reflect.ownKeys(obj)) {
        const d = Object.getOwnPropertyDescriptor(obj, key);
        assert.ok(!String(key).includes('MARK-'), `${rt.label}: key name retained: ${String(key)}`);
        if (d && typeof d.value === 'string') assert.ok(!d.value.includes('MARK-'), `${rt.label}: value retained`);
      }
    }
  }
});
