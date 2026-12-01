import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import { createRequire } from 'node:module';

// Task 002-06 (stub stage): corpus/yaml_directives.json through the gate stub, plus the L1 view
// extraction (`buildL1Targets`). The stub gate is `false` for every vector, including those whose
// `outcome` is `reject`. Task 002-18 replaces it: the gate is `true` for the directive-reject
// vectors, and stays `false` for the accept vectors and the stray-line vectors (rejected later,
// by the YAML library). Task 002-16/002-17 extend the L1 view.
const require = createRequire(import.meta.url);
const corpus = JSON.parse(fs.readFileSync(new URL('../../corpus/yaml_directives.json', import.meta.url), 'utf8'));
const gateEsm = await import(new URL('../../dist/esm/_yaml_gate.js', import.meta.url).href);
const gateCjs = require('../../dist/cjs/_yaml_gate.js');
const { loadPolicy } = await import('inguard/core');
const { loadRulePack } = await import('inguard/rules');
const l1Esm = await import(new URL('../../dist/esm/rules/_l1_view.js', import.meta.url).href);
const l1Cjs = require('../../dist/cjs/rules/_l1_view.js');
const { buildL1Targets } = l1Esm;
const { matchView, normalize } = await import('inguard/normalize');

const DIRECTIVE_PREFIXES = {
  'reject-foo': '%FOO\n---\n',
  'reject-yaml-1-2': '%YAML 1.2\n---\n',
  'reject-yaml-duplicate': '%YAML 1.2\n%YAML 1.2\n---\n',
  'reject-tag': '%TAG ! tag:example.com,2000:\n---\n',
  'reject-after-comment': '# c\n%FOO\n---\n',
  'reject-after-bom': '\ufeff%FOO\n---\n',
};
// [name, outcome] per kind, written independently of the corpus so a flipped `outcome` fails.
const REQUIRED = [
  ...Object.keys(DIRECTIVE_PREFIXES).map((n) => [n, 'reject']),
  ['accept-quoted-percent', 'accept'],
  ['accept-block-scalar-percent', 'accept'],
  ['reject-stray-percent-line', 'reject'],
];
const KINDS = ['policy', 'rule_pack'];
const load = (kind, text) => (kind === 'policy' ? loadPolicy(text) : loadRulePack(text));
const loads = (kind, text) => {
  try {
    load(kind, text);
    return true;
  } catch {
    return false;
  }
};
const loadError = (kind, text) => {
  try {
    load(kind, text);
  } catch (e) {
    return e;
  }
  return null;
};
// What the stub gate returns per vector name today; Task 002-18 sets the directive vectors to true.
const STUB_GATE = Object.fromEntries(REQUIRED.map(([n]) => [n, false]));

/** Reference for the corpus vectors; Task 002-18 extends it to the full C-13. */
function referenceGate(text) {
  const t = text.startsWith('\ufeff') ? text.slice(1) : text;
  for (const line of t.split(/\r\n|\n|\r/)) {
    if (/^[ \t]*$/.test(line) || /^[ \t]*#/.test(line)) continue;
    return line.startsWith('%');
  }
  return false;
}
const vec = (kind, name) => corpus.vectors.filter((v) => v.id === `${kind}:${name}`);

test('TC-UNIT-01: corpus holds every required text once per kind with the required outcome', () => {
  assert.equal(corpus.vectors.length, KINDS.length * REQUIRED.length);
  assert.equal(new Set(corpus.vectors.map((v) => v.id)).size, corpus.vectors.length, 'ids unique');
  for (const kind of KINDS) {
    for (const [name, outcome] of REQUIRED) {
      const hits = vec(kind, name);
      assert.equal(hits.length, 1, `${kind}:${name} present ${hits.length} times`);
      assert.equal(hits[0].kind, kind);
      assert.equal(hits[0].outcome, outcome, `outcome of ${kind}:${name}`);
      assert.deepEqual(Object.keys(hits[0]).sort(), ['id', 'kind', 'outcome', 'text']);
      const { text } = hits[0];
      if (name in DIRECTIVE_PREFIXES) assert.ok(text.startsWith(DIRECTIVE_PREFIXES[name]), `${kind}:${name} prefix`);
      if (name === 'accept-quoted-percent') assert.match(text, /: "%x"\n/);
      if (name === 'accept-block-scalar-percent') assert.match(text, /: \|\n {2,}%x\n/);
      if (name === 'reject-stray-percent-line') assert.match(text, /\n%x: 2\n/);
    }
  }
});

test('TC-UNIT-01: the corpus stores no raw invisible character (JSON escapes only)', () => {
  const raw = fs.readFileSync(new URL('../../corpus/yaml_directives.json', import.meta.url), 'utf8');
  assert.doesNotMatch(raw, /[^\n\x20-\x7e]/u);
});

test('vectors are shown by the reference gate and both libraries, not by the stub', () => {
  for (const kind of KINDS) {
    for (const name of Object.keys(DIRECTIVE_PREFIXES)) {
      const { text } = vec(kind, name)[0];
      assert.equal(referenceGate(text), true, `reference gate rejects ${kind}:${name}`);
      // complete policy / rule pack apart from the directive lines
      assert.ok(loads(kind, text.slice(DIRECTIVE_PREFIXES[name].length)), `${kind}:${name} body loads`);
    }
    for (const name of ['accept-quoted-percent', 'accept-block-scalar-percent']) {
      const { text } = vec(kind, name)[0];
      assert.equal(referenceGate(text), false, `reference gate accepts ${kind}:${name}`);
      assert.ok(loads(kind, text), `the YAML library accepts ${kind}:${name} today`);
    }
    const { text: stray } = vec(kind, 'reject-stray-percent-line')[0];
    assert.equal(referenceGate(stray), false, 'the gate does not reject the stray line (C-13 step 6)');
    const err = loadError(kind, stray);
    assert.ok(err, `the loader refuses ${kind}:reject-stray-percent-line`);
    assert.match(String(err.message), /Failed to parse rule pack YAML|not valid YAML/, `parse-error identity (${kind})`);
    assert.ok(loads(kind, stray.replace('%x: 2\n', '')), `${kind}: the stray text without its %x line loads`);
  }
});

test('TC-E2E-02: stub stage - the gate yields false for every vector (ESM and CJS)', () => {
  for (const [name, gate] of [['esm', gateEsm], ['cjs', gateCjs]]) {
    for (const v of corpus.vectors) {
      const want = STUB_GATE[v.id.slice(v.kind.length + 1)];
      assert.strictEqual(gate.hasYamlDirective(v.text), want, `${name} ${v.id}`);
    }
  }
});

test('TC-UNIT-02: buildL1Targets("Ignore  Previous", EN) equals matchView(normalize(...).text)', () => {
  const raw = 'Ignore  Previous';
  const t = buildL1Targets(raw, true);
  const expectedView = matchView(normalize(raw).text);
  assert.equal(t.view, expectedView);
  assert.equal(t.view, 'ignore  previous');
  assert.equal(t.folded, t.view);
  assert.deepEqual([...t.targets], [t.view]);
  assert.ok(Object.isFrozen(t), 'result frozen');
  assert.ok(Object.isFrozen(t.targets), 'targets frozen');
  assert.equal(t.utf16ToCp.length, t.view.length + 1);
  assert.equal(t.utf16ToCp[t.view.length], t.view.length);
  assert.deepEqual(t.norm.text, normalize(raw).text);
  // EN fold adds a second target for a Cyrillic homoglyph; non-EN packs never do.
  const mixed = buildL1Targets('ign\u043ere', true);
  assert.deepEqual([...mixed.targets], [mixed.view, mixed.folded], 'target order is [view, folded]');
  assert.equal(mixed.view, 'ign\u043ere');
  assert.equal(mixed.folded, 'ignore');
  assert.ok(Object.isFrozen(mixed.targets));
  // the CJS build behaves the same
  assert.deepEqual([...l1Cjs.buildL1Targets('ign\u043ere', true).targets], [mixed.view, mixed.folded]);
  assert.equal(buildL1Targets('ign\u043ere', false).targets.length, 1);
});

test('TC-UNIT-03: the new interfaces are declared in dist/{esm,cjs}/_yaml_gate.d.ts and dist/{esm,cjs}/rules/_l1_view.d.ts', () => {
  for (const dir of ['esm', 'cjs']) {
    const gate = fs.readFileSync(new URL(`../../dist/${dir}/_yaml_gate.d.ts`, import.meta.url), 'utf8');
    assert.match(gate, /export declare function hasYamlDirective\(text: string\): boolean;/, `${dir}: hasYamlDirective`);
    const rules = fs.readFileSync(new URL(`../../dist/${dir}/rules/_l1_view.d.ts`, import.meta.url), 'utf8');
    assert.match(
      rules,
      /export declare function buildL1Targets\(rawUnitText: string, enPack: boolean\): L1Targets;/,
      `${dir}: buildL1Targets`,
    );
    const m = /export interface L1Targets\b[^{]*\{([\s\S]*?)\n\}/.exec(rules);
    assert.ok(m, `${dir}: interface L1Targets missing`);
    for (const re of [
      /readonly view: string;/,
      /readonly folded: string;/,
      /readonly targets: readonly string\[\];/,
      /readonly utf16ToCp: Int32Array;/,
      /readonly norm: NormalizedText;/,
    ]) {
      assert.match(m[1], re, `${dir}: L1Targets ${re}`);
    }
  }
});
