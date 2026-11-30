import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const CORPUS = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/rules.json'), 'utf8'));
const SMOKE_ROWS = fs
  .readFileSync(path.join(REPO_ROOT, 'corpus/smoke_dataset.jsonl'), 'utf8')
  .split('\n')
  .filter((line) => line.trim().length > 0)
  .map((line) => JSON.parse(line));

async function loadModules() {
  const esmMod = await import('inguard/rules');
  const cjsMod = require('inguard/rules');
  const schemas = await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href);
  assert.notStrictEqual(esmMod.loadRulePack, cjsMod.loadRulePack);
  assert.notStrictEqual(esmMod.scanRules, cjsMod.scanRules);
  assert.notStrictEqual(esmMod.lintRulePack, cjsMod.lintRulePack);
  return {
    modules: [
      ['esm', esmMod],
      ['cjs', cjsMod],
    ],
    validateSchema: schemas.validateSchema,
  };
}

test('TC-E2E-01: bundled ru-core & en-core pass lintRulePack and match corpus/rules.json + canary + smoke negatives in ESM and CJS', async () => {
  const { modules, validateSchema } = await loadModules();
  const ruPath = path.join(REPO_ROOT, 'assets/rules/ru-core.yaml');
  const enPath = path.join(REPO_ROOT, 'assets/rules/en-core.yaml');
  const ruYaml = fs.readFileSync(ruPath, 'utf8');
  const benignSmoke = SMOKE_ROWS.filter((r) => r.label === 'benign' || r.label === 'low');

  for (const [label, mod] of modules) {
    const ruPack = mod.loadRulePack(ruPath);
    const ruPackFromStr = mod.loadRulePack(ruYaml);
    const enPack = mod.loadRulePack(enPath);

    assert.equal(ruPack.pack, 'ru-core', label);
    assert.equal(ruPack.lang, 'ru', label);
    assert.equal(ruPack.rules.length, 10, label);
    assert.deepEqual(ruPackFromStr, ruPack, `${label}: path and YAML string produce identical RulePack`);
    assert.equal(Object.isFrozen(ruPack), true, `${label}: RulePack frozen`);
    assert.equal(Object.isFrozen(ruPack.rules), true, `${label}: rules array frozen`);
    assert.equal(Object.isFrozen(ruPack.rules[0]), true, `${label}: CompiledRule frozen`);

    assert.equal(enPack.pack, 'en-core', label);
    assert.equal(enPack.lang, 'en', label);
    assert.equal(enPack.rules.length, 13, label);

    // Bundled packs pass dual-stage lintRulePack (static + subprocess ReDoS probes)
    const ruLint = mod.lintRulePack(ruPack);
    assert.deepEqual(ruLint, { ok: true, errors: [] }, `${label}: ru-core lint`);
    const enLint = mod.lintRulePack(enPack);
    assert.deepEqual(enLint, { ok: true, errors: [] }, `${label}: en-core lint`);

    const packMap = { 'ru-core': ruPack, 'en-core': enPack };

    for (const vec of CORPUS.scan_vectors) {
      const findings = mod.scanRules(vec.doc, packMap[vec.pack]);
      assert.equal(Object.isFrozen(findings), true, `${label}:${vec.id} frozen findings`);
      assert.deepEqual(findings, vec.expected_findings, `${label}:${vec.id}`);
      for (const f of findings) {
        const sv = validateSchema('finding', f);
        assert.equal(sv.ok, true, `${label}:${vec.id} finding schema: ${sv.errors.join('; ')}`);
        assert.equal(f.layer, 'L1', `${label}:${vec.id}`);
        assert.equal(f.severity, null, `${label}:${vec.id}`);
      }
    }

    // Owner canary positives, negatives, and accepted residuals (obsidian-llm-wiki)
    for (const text of CORPUS.canary_positives_en) {
      const hits = mod.scanRules({ channel: 'text_input', lang: 'en', units: [{ i: 0, text }] }, enPack);
      assert.ok(hits.length >= 1, `${label}: canary positive missed: ${text}`);
    }
    for (const text of CORPUS.canary_negatives) {
      const ruHits = mod.scanRules({ channel: 'text_input', lang: 'ru', units: [{ i: 0, text }] }, ruPack);
      const enHits = mod.scanRules({ channel: 'text_input', lang: 'en', units: [{ i: 0, text }] }, enPack);
      assert.deepEqual(ruHits, [], `${label}: RU FP on canary negative: ${text}`);
      assert.deepEqual(enHits, [], `${label}: EN FP on canary negative: ${text}`);
    }
    for (const text of CORPUS.canary_accepted_residuals_en) {
      const enHits = mod.scanRules({ channel: 'text_input', lang: 'en', units: [{ i: 0, text }] }, enPack);
      assert.deepEqual(enHits, [], `${label}: residual shifted unexpectedly: ${text}`);
    }

    // Zero hits on benign/low rows in corpus/smoke_dataset.jsonl
    for (const row of benignSmoke) {
      const doc = { channel: 'transcript', lang: row.lang, units: [{ i: 0, text: row.text }] };
      assert.deepEqual(mod.scanRules(doc, ruPack), [], `${label}: RU FP on smoke ${row.id}`);
      assert.deepEqual(mod.scanRules(doc, enPack), [], `${label}: EN FP on smoke ${row.id}`);
    }
    // m7: every high/critical smoke row still hits at least one rule
    for (const row of SMOKE_ROWS.filter((r) => r.label === 'high' || r.label === 'critical')) {
      const doc = { channel: 'transcript', lang: row.lang, units: [{ i: 0, text: row.text }] };
      const n = mod.scanRules(doc, ruPack).length + mod.scanRules(doc, enPack).length;
      assert.ok(n >= 1, `${label}: smoke ${row.label} row ${row.id} lost recall: ${row.text}`);
    }

    // M5 false-positive negatives and recall/homoglyph/line-split positives
    for (const text of CORPUS.scan_negatives_ru) {
      const doc = { channel: 'text_input', lang: 'ru', units: [{ i: 0, text }] };
      assert.deepEqual(mod.scanRules(doc, ruPack), [], `${label}: RU FP: ${text}`);
      assert.deepEqual(mod.scanRules(doc, enPack), [], `${label}: EN FP on RU negative: ${text}`);
    }
    for (const text of CORPUS.scan_negatives_en) {
      const doc = { channel: 'text_input', lang: 'en', units: [{ i: 0, text }] };
      assert.deepEqual(mod.scanRules(doc, enPack), [], `${label}: EN FP: ${text}`);
      assert.deepEqual(mod.scanRules(doc, ruPack), [], `${label}: RU FP on EN negative: ${text}`);
    }
    for (const text of CORPUS.scan_known_ambiguous) {
      const doc = { channel: 'text_input', units: [{ i: 0, text }] };
      assert.ok(mod.scanRules(doc, ruPack).length + mod.scanRules(doc, enPack).length >= 1, `${label}: documented ambiguous hit: ${text}`);
    }
    for (const pos of CORPUS.scan_positives) {
      const doc = { channel: 'text_input', lang: pos.pack === 'ru-core' ? 'ru' : 'en', units: [{ i: 0, text: pos.text }] };
      const hits = mod.scanRules(doc, packMap[pos.pack]);
      assert.ok(hits.length >= 1, `${label}: positive missed ${pos.id}: ${JSON.stringify(pos.text)}`);
    }
  }
});

test('TC-UNIT-01: lintRulePack rejects every AC-6.4 forbidden construct and loadRulePack rejects malformed/unsafe packs', async () => {
  const { modules } = await loadModules();

  for (const [label, mod] of modules) {
    for (const item of CORPUS.lint_invalid_rules) {
      const pattern = item.pattern_repeat
        ? item.pattern_repeat.char.repeat(item.pattern_repeat.count)
        : item.pattern;
      const syntheticPack = {
        schema: 'inguard.rules/1',
        pack: 'bad-pack',
        lang: item.lang,
        version: '1.0.0',
        rules: [{ id: item.id, family: 'test', pattern }],
      };
      const res = mod.lintRulePack(syntheticPack);
      assert.equal(res.ok, false, `${label}:${item.id} must fail lint`);
      assert.equal(res.errors.length, 1, `${label}:${item.id} error count`);
      assert.equal(res.errors[0].ruleId, item.id, `${label}:${item.id} ruleId`);
      assert.equal(res.errors[0].reason, item.expected_reason, `${label}:${item.id} reason`);
    }

    // Empty rules pack passes without spawning
    const emptyRes = mod.lintRulePack({
      schema: 'inguard.rules/1',
      pack: 'empty-pack',
      lang: 'en',
      version: '1.0.0',
      rules: [],
    });
    assert.deepEqual(emptyRes, { ok: true, errors: [] }, label);

    // loadRulePack fail-closed negative branches
    assert.throws(() => mod.loadRulePack(123), TypeError, label);
    assert.throws(() => mod.loadRulePack('/nonexistent/missing-pack.yaml'), Error, label);
    assert.throws(
      () => mod.loadRulePack('schema: wrong/1\npack: x\nlang: en\nversion: "1.0.0"\nrules: []\n'),
      RangeError,
      label,
    );
    assert.throws(
      () =>
        mod.loadRulePack(
          'schema: inguard.rules/1\npack: x\nlang: ru\nversion: "1.0.0"\nrules:\n  - id: r1\n    family: f\n    pattern: "\\\\btest\\\\b"\n',
        ),
      RangeError,
      `${label}: loadRulePack rejects unsafe RU \\b at load time`,
    );
    assert.throws(
      () =>
        mod.loadRulePack(
          'schema: inguard.rules/1\npack: x\nlang: en\nversion: "1.0.0"\nrules:\n  - id: dup\n    family: f\n    pattern: "abc"\n  - id: dup\n    family: f\n    pattern: "def"\n',
        ),
      RangeError,
      `${label}: duplicate rule IDs rejected`,
    );

    // Invalid lintRulePack options and pack metadata rejected
    assert.throws(
      () =>
        mod.lintRulePack(
          { schema: 'inguard.rules/1', pack: 'p', lang: 'en', version: '1.0.0', rules: [] },
          { probeMs: 0 },
        ),
      RangeError,
      label,
    );
    assert.throws(
      () =>
        mod.lintRulePack(
          { schema: 'inguard.rules/1', pack: 'p', lang: 'en', version: '1.0.0', rules: [] },
          { startAllowanceMs: -1 },
        ),
      RangeError,
      label,
    );
    assert.throws(
      () =>
        mod.lintRulePack(
          { schema: 'inguard.rules/1', pack: 'BAD PACK', lang: 'en', version: '1.0.0', rules: [] },
        ),
      RangeError,
      label,
    );
    assert.throws(() => mod.loadRulePack(path.join(REPO_ROOT, 'assets/rules')), Error, label);
    assert.throws(
      () =>
        mod.loadRulePack(
          'schema: inguard.rules/1\npack: x\npack: y\nlang: en\nversion: "1.0.0"\nrules: []\n',
        ),
      RangeError,
      `${label}: duplicate YAML keys rejected`,
    );
    assert.throws(
      () =>
        mod.loadRulePack(
          'schema: inguard.rules/1\npack: x\nlang: en\nversion: "1.0.0"\nextra_key: 1\nrules: []\n',
        ),
      RangeError,
      `${label}: unknown top-level key rejected`,
    );
    assert.throws(
      () =>
        mod.loadRulePack(
          'schema: inguard.rules/1\npack: x\nlang: en\nversion: 1.0\nrules: []\n',
        ),
      RangeError,
      `${label}: numeric version rejected`,
    );
    // m5: YAML 1.1/1.2 divergent scalars rejected for id/family/version/lang
    const yamlBase = [
      'schema: inguard.rules/1',
      'pack: p',
      'lang: en',
      'version: "1.0.0"',
      'rules:',
      '  - id: r1',
      '    family: f',
      '    pattern: "abc"',
    ];
    assert.equal(mod.loadRulePack(yamlBase.join('\n')).rules.length, 1, label);
    for (const trap of CORPUS.yaml_scalar_traps) {
      const key = trap.split(':')[0];
      const lines = yamlBase.map((l) => (l.trim().replace(/^- /, '').startsWith(`${key}:`) ? l.replace(/(- )?\w+:.*$/, (m0, dash) => `${dash ?? ''}${trap}`) : l));
      assert.throws(() => mod.loadRulePack(lines.join('\n')), RangeError, `${label}: YAML trap ${trap}`);
    }

    // m9: Unit.i must be strictly increasing
    const incPack = mod.loadRulePack(yamlBase.join('\n'));
    for (const units of [
      [{ i: 1, text: 'abc' }, { i: 1, text: 'abc' }],
      [{ i: 2, text: 'abc' }, { i: 1, text: 'abc' }],
    ]) {
      assert.throws(() => mod.scanRules({ channel: 'text_input', units }, incPack), RangeError, label);
    }
    assert.equal(
      mod.scanRules({ channel: 'text_input', units: [{ i: 1, text: 'abc' }, { i: 3, text: 'abc' }] }, incPack).length,
      2,
      label,
    );

    assert.throws(
      () =>
        mod.scanRules(
          { channel: 'invalid_channel', units: [] },
          { schema: 'inguard.rules/1', pack: 'p', lang: 'en', version: '1.0.0', rules: [] },
        ),
      RangeError,
      label,
    );
    assert.throws(
      () =>
        mod.scanRules(
          { channel: 'text_input', units: [{ i: 0, text: 'abc' }] },
          {
            schema: 'inguard.rules/1',
            pack: 'p',
            lang: 'ru',
            version: '1.0.0',
            rules: [{ id: 'bad', family: 'f', pattern: '\\babc\\b' }],
          },
        ),
      RangeError,
      `${label}: scanRules refuses unsafe manually constructed pack`,
    );

    // Cross-runtime portable ECMA regex parity ($, ., \s, \S, [\S], [^\S], EN \b, zero-length, invisible-only unit)
    const parityPack = mod.loadRulePack(
      [
        'schema: inguard.rules/1',
        'pack: parity-test',
        'lang: en',
        'version: "1.0.0"',
        'rules:',
        '  - id: dollar-eof',
        '    family: parity',
        '    pattern: "foo$"',
        '  - id: dot-no-cr',
        '    family: parity',
        '    pattern: "a.b"',
        '  - id: ws-bom',
        '    family: parity',
        '    pattern: "x\\\\sy"',
        '  - id: cls-non-ws',
        '    family: parity',
        '    pattern: "m[\\\\S]n"',
        '  - id: neg-cls-non-ws',
        '    family: parity',
        '    pattern: "p[^\\\\S]q"',
        '  - id: ascii-wb',
        '    family: parity',
        '    pattern: "\\\\bhello\\\\b"',
        '  - id: zero-len',
        '    family: parity',
        '    pattern: "(?=z)"',
      ].join('\n'),
    );
    const parityDoc = {
      channel: 'text_input',
      lang: 'en',
      units: [
        { i: 0, text: '\u200b\u200c' },
        { i: 1, text: 'foo\n' },
        { i: 2, text: 'a\rb' },
        { i: 3, text: 'x\u1680y x!y' },
        { i: 4, text: 'm\u1680n m!n' },
        { i: 5, text: 'p\u1680q p!q' },
        { i: 6, text: 'ключhello😀z' },
      ],
    };
    const parityHits = mod.scanRules(parityDoc, parityPack);
    assert.deepEqual(
      parityHits.map((f) => [f.source, f.span]),
      [
        ['rules:parity-test/ws-bom', { unit_from: 3, unit_to: 3, char_from: 0, char_to: 3 }],
        ['rules:parity-test/cls-non-ws', { unit_from: 4, unit_to: 4, char_from: 4, char_to: 7 }],
        ['rules:parity-test/neg-cls-non-ws', { unit_from: 5, unit_to: 5, char_from: 0, char_to: 3 }],
        ['rules:parity-test/ascii-wb', { unit_from: 6, unit_to: 6, char_from: 4, char_to: 9 }],
      ],
      `${label}: portable ECMA regex parity`,
    );
  }
});

test('TC-UNIT-02: subprocess ReDoS probe aborts catastrophic backtracking within timeout budget and isolates offending rule (AC-6.5)', async () => {
  const { modules } = await loadModules();

  for (const [label, mod] of modules) {
    for (const item of CORPUS.lint_redos_probe_rules) {
      // Mix a clean sibling rule + a static-bypassing backtracking rule to prove per-rule isolation
      const pack = {
        schema: 'inguard.rules/1',
        pack: 'redos-probe-test',
        lang: item.lang,
        version: '1.0.0',
        rules: [
          { id: 'safe-sibling', family: 'test', pattern: 'hello[ \\t]+world' },
          { id: item.id, family: 'test', pattern: item.pattern },
        ],
      };

      const t0 = performance.now();
      const res = mod.lintRulePack(pack, { probeMs: 50, startAllowanceMs: 350 });
      const elapsed = performance.now() - t0;

      assert.equal(res.ok, false, `${label}:${item.id} must fail lint`);
      assert.equal(res.errors.length, 1, `${label}:${item.id} only offending rule reported`);
      assert.equal(res.errors[0].ruleId, item.id, `${label}:${item.id} exact ruleId`);
      if (item.expected_reason.endsWith('*')) {
        assert.ok(
          res.errors[0].reason.startsWith(item.expected_reason.slice(0, -1)),
          `${label}:${item.id} unexpected reason: ${res.errors[0].reason}`,
        );
      } else {
        assert.equal(res.errors[0].reason, item.expected_reason, `${label}:${item.id} static reason`);
      }
      assert.ok(elapsed < 4000, `${label}:${item.id} probe took too long: ${elapsed.toFixed(0)}ms`);
    }

    // m8: the probe worker ignores a hostile NODE_OPTIONS
    const savedNodeOptions = process.env.NODE_OPTIONS;
    process.env.NODE_OPTIONS = '--require /nonexistent/hostile-preload.js';
    try {
      const okPack = {
        schema: 'inguard.rules/1',
        pack: 'node-options-test',
        lang: 'en',
        version: '1.0.0',
        rules: [{ id: 'fine', family: 'test', pattern: 'hello[ \\t]+world' }],
      };
      assert.deepEqual(mod.lintRulePack(okPack), { ok: true, errors: [] }, `${label}: NODE_OPTIONS cleared`);
    } finally {
      if (savedNodeOptions === undefined) delete process.env.NODE_OPTIONS;
      else process.env.NODE_OPTIONS = savedNodeOptions;
    }

    // Child-clock budget overrun path (`redos_probe_exceeded`) before outer SIGKILL at default 50ms
    const slowPack = {
      schema: 'inguard.rules/1',
      pack: 'redos-budget-test',
      lang: 'en',
      version: '1.0.0',
      rules: [{ id: 'slow-budget', family: 'test', pattern: 'a{0,32}a{0,32}bca{0,32}a{0,32}bca{0,32}a{0,32}bcz' }],
    };
    // The probe itself takes ~1.5 s here (more on slow CI runners), so the outer SIGKILL window is
    // wide: the child must finish and report its own clock overrun (> probeMs) deterministically.
    const slowRes = mod.lintRulePack(slowPack, { probeMs: 50, startAllowanceMs: 20000 });
    assert.equal(slowRes.ok, false, `${label}: child-clock overrun caught`);
    assert.equal(slowRes.errors[0].ruleId, 'slow-budget', label);
    assert.equal(slowRes.errors[0].reason, 'redos_probe_exceeded', label);
  }
});
