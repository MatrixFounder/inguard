import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { createRequire } from 'node:module';

// Task 002-18: corpus/yaml_directives.json through the four C-13 gates (A raw text, B directives,
// C explicit tags, D structure) and both loaders, plus the L1 view extraction (`buildL1Targets`,
// Tasks 002-16 / 002-17). Expectations are pinned below, independent of the corpus `outcome`.
const require = createRequire(import.meta.url);
const corpus = JSON.parse(fs.readFileSync(new URL('../../corpus/yaml_directives.json', import.meta.url), 'utf8'));
const gateEsm = await import(new URL('../../dist/esm/_yaml_gate.js', import.meta.url).href);
const gateCjs = require('../../dist/cjs/_yaml_gate.js');
const { loadPolicy } = await import('inguard/core');
const { loadRulePack } = await import('inguard/rules');
const yamlPkg = await import('yaml');
const { parseDocument } = yamlPkg;
const l1Esm = await import(new URL('../../dist/esm/rules/_l1_view.js', import.meta.url).href);
const l1Cjs = require('../../dist/cjs/rules/_l1_view.js');
const { buildL1Targets } = l1Esm;
const { matchView, normalize } = await import('inguard/normalize');

// [kind, name, outcome, Gate B verdict, Gate A verdict] per vector.
const EXPECT = [
  ['policy', 'reject-foo', 'reject', true, false],
  ['policy', 'reject-yaml-1-2', 'reject', true, false],
  ['policy', 'reject-yaml-duplicate', 'reject', true, false],
  ['policy', 'reject-tag', 'reject', true, false],
  ['policy', 'reject-after-comment', 'reject', true, false],
  ['policy', 'reject-after-bom', 'reject', true, false],
  ['policy', 'accept-quoted-percent', 'accept', false, false],
  ['policy', 'reject-block-scalar-percent', 'reject', false, false],
  ['policy', 'reject-stray-percent-line', 'reject', false, false],
  ['rule_pack', 'reject-foo', 'reject', true, false],
  ['rule_pack', 'reject-yaml-1-2', 'reject', true, false],
  ['rule_pack', 'reject-yaml-duplicate', 'reject', true, false],
  ['rule_pack', 'reject-tag', 'reject', true, false],
  ['rule_pack', 'reject-after-comment', 'reject', true, false],
  ['rule_pack', 'reject-after-bom', 'reject', true, false],
  ['rule_pack', 'accept-quoted-percent', 'accept', false, false],
  ['rule_pack', 'reject-block-scalar-percent', 'reject', false, false],
  ['rule_pack', 'reject-stray-percent-line', 'reject', false, false],
  ['rule_pack', 'reject-tab-comment-directive', 'reject', true, true],
  ['rule_pack', 'reject-tab-line-directive', 'reject', true, true],
  ['rule_pack', 'reject-nel-directive', 'reject', false, true],
  ['rule_pack', 'reject-ls-directive', 'reject', false, true],
  ['rule_pack', 'reject-ps-directive', 'reject', false, true],
  ['rule_pack', 'reject-bom-mid-directive', 'reject', false, true],
  ['rule_pack', 'reject-bom-mid-blank', 'reject', false, true],
  ['rule_pack', 'reject-comment-nel-tag-directive', 'reject', false, true],
  ['rule_pack', 'reject-comment-ls-tag-directive', 'reject', false, true],
  ['rule_pack', 'reject-comment-ps-tag-directive', 'reject', false, true],
  ['rule_pack', 'reject-comment-nel-foo', 'reject', false, true],
  ['rule_pack', 'reject-doc-comment-nel-tag-directive', 'reject', false, true],
  ['rule_pack', 'reject-raw-nel-in-pattern', 'reject', false, true],
  ['rule_pack', 'reject-raw-ls-in-description', 'reject', false, true],
  ['rule_pack', 'reject-bom-bom', 'reject', false, true],
  ['rule_pack', 'accept-comment-doc-start', 'accept', false, false],
  ['rule_pack', 'accept-bom-leading', 'accept', false, false],
  ['rule_pack', 'accept-escaped-x85-in-pattern', 'accept', false, false],
  ['rule_pack', 'accept-escaped-x85-in-description', 'accept', false, false],
  ['policy', 'reject-nel-directive', 'reject', false, true],
  ['policy', 'reject-comment-nel-tag-directive', 'reject', false, true],
  ['policy', 'reject-comment-bom-directive', 'reject', false, true],
  ['policy', 'reject-doc-comment-nel-tag-directive', 'reject', false, true],
  ['rule_pack', 'reject-tag-null', 'reject', false, false],
  ['rule_pack', 'reject-tag-int', 'reject', false, false],
  ['rule_pack', 'reject-tag-bool', 'reject', false, false],
  ['rule_pack', 'reject-tag-str', 'reject', false, false],
  ['rule_pack', 'reject-tag-local', 'reject', false, false],
  ['rule_pack', 'reject-tag-non-specific', 'reject', false, false],
  ['rule_pack', 'reject-tag-verbatim', 'reject', false, false],
  ['rule_pack', 'reject-tag-anchor-str', 'reject', false, false],
  ['rule_pack', 'reject-tag-str-quoted', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-value', 'reject', false, false],
  ['rule_pack', 'reject-tag-on-key', 'reject', false, false],
  ['rule_pack', 'reject-tag-in-flow-mapping', 'reject', false, false],
  ['rule_pack', 'reject-tag-in-flow-sequence', 'reject', false, false],
  ['rule_pack', 'reject-tag-rule-entry-map', 'reject', false, false],
  ['rule_pack', 'reject-tag-rules-seq', 'reject', false, false],
  ['rule_pack', 'reject-tag-root-map', 'reject', false, false],
  ['rule_pack', 'reject-anchor-on-pack-scalar', 'reject', false, false],
  ['rule_pack', 'reject-tag-comment-then-tag', 'reject', false, false],
  ['policy', 'reject-tag-policy-id', 'reject', false, false],
  ['policy', 'reject-tag-version', 'reject', false, false],
  ['policy', 'reject-tag-defaults-map', 'reject', false, false],
  ['rule_pack', 'accept-bang-double-quoted', 'accept', false, false],
  ['policy', 'accept-bang-double-quoted', 'accept', false, false],
  ['rule_pack', 'accept-bang-plain', 'accept', false, false],
  ['policy', 'accept-bang-plain', 'accept', false, false],
  ['rule_pack', 'accept-tag-text-single-quoted', 'accept', false, false],
  ['policy', 'accept-tag-text-single-quoted', 'accept', false, false],
  ['rule_pack', 'accept-tag-text-plain', 'accept', false, false],
  ['policy', 'accept-tag-text-plain', 'accept', false, false],
  ['rule_pack', 'reject-block-scalar-tag-line', 'reject', false, false],
  ['policy', 'reject-block-scalar-tag-line', 'reject', false, false],
  ['rule_pack', 'accept-quoted-bang-mid', 'accept', false, false],
  ['policy', 'accept-quoted-bang-mid', 'accept', false, false],
  ['rule_pack', 'accept-comment-tag-text', 'accept', false, false],
  ['policy', 'accept-comment-tag-text', 'accept', false, false],
  ['rule_pack', 'accept-comment-percent-text', 'accept', false, false],
  ['policy', 'accept-comment-percent-text', 'accept', false, false],
  ['rule_pack', 'reject-tab-lead-comment-doc', 'reject', false, true],
  ['rule_pack', 'reject-tab-lead-comment-end', 'reject', false, true],
  ['rule_pack', 'reject-tab-before-colon', 'reject', false, true],
  ['rule_pack', 'reject-tab-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-tab-in-pattern', 'reject', false, true],
  ['rule_pack', 'accept-escaped-tab-in-pattern', 'accept', false, false],
  ['rule_pack', 'reject-c0-ff-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-vt-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-fs-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-us-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-nul-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-soh-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-esc-after-quote', 'reject', false, true],
  ['rule_pack', 'reject-c0-fs-in-key', 'reject', false, true],
  ['rule_pack', 'reject-c0-ff-in-pattern', 'reject', false, true],
  ['rule_pack', 'reject-del-in-description', 'reject', false, true],
  ['rule_pack', 'reject-c1-80-in-description', 'reject', false, true],
  ['rule_pack', 'reject-c1-9f-in-description', 'reject', false, true],
  ['rule_pack', 'reject-fffe-in-description', 'reject', false, true],
  ['rule_pack', 'reject-ffff-in-description', 'reject', false, true],
  ['rule_pack', 'reject-lone-high-surrogate-raw', 'reject', false, true],
  ['rule_pack', 'reject-lone-low-surrogate-raw', 'reject', false, true],
  ['rule_pack', 'accept-astral-raw', 'accept', false, false],
  ['rule_pack', 'accept-nbsp-and-zwsp-raw', 'accept', false, false],
  ['rule_pack', 'reject-bare-cr-lead', 'reject', false, true],
  ['rule_pack', 'reject-bare-cr-in-description', 'reject', false, true],
  ['rule_pack', 'reject-bare-cr-end', 'reject', false, true],
  ['rule_pack', 'reject-bare-cr-line-break', 'reject', false, true],
  ['rule_pack', 'accept-crlf-all', 'accept', false, false],
  ['rule_pack', 'accept-crlf-comment-doc-start', 'accept', false, false],
  ['rule_pack', 'reject-escaped-surrogate-pair', 'reject', false, true],
  ['rule_pack', 'reject-escaped-high-surrogate', 'reject', false, true],
  ['rule_pack', 'reject-escaped-low-surrogate-upper', 'reject', false, true],
  ['rule_pack', 'reject-escaped-surrogate-U', 'reject', false, true],
  ['rule_pack', 'reject-escaped-surrogate-in-pattern', 'reject', false, true],
  ['rule_pack', 'reject-surrogate-text-single-quoted', 'reject', false, true],
  ['rule_pack', 'reject-escaped-backslash-then-surrogate-text', 'reject', false, true],
  ['rule_pack', 'accept-escaped-astral-U', 'accept', false, false],
  ['rule_pack', 'accept-escaped-bmp-u', 'accept', false, false],
  ['rule_pack', 'reject-explicit-key-block', 'reject', false, true],
  ['rule_pack', 'reject-explicit-key-no-value', 'reject', false, true],
  ['rule_pack', 'reject-explicit-key-empty', 'reject', false, true],
  ['rule_pack', 'reject-empty-key-line', 'reject', false, true],
  ['rule_pack', 'reject-explicit-key-in-sequence-item', 'reject', false, true],
  ['rule_pack', 'reject-colon-line-after-key', 'reject', false, true],
  ['rule_pack', 'accept-question-and-colon-in-quoted', 'accept', false, false],
  ['rule_pack', 'accept-question-start-of-quoted', 'accept', false, false],
  ['rule_pack', 'accept-colon-in-quoted-description', 'accept', false, false],
  ['rule_pack', 'reject-dq-multiline-indented', 'reject', false, false],
  ['rule_pack', 'reject-sq-multiline-indented', 'reject', false, false],
  ['rule_pack', 'reject-dq-multiline-col0', 'reject', false, false],
  ['rule_pack', 'reject-dq-multiline-doc-end-col0', 'reject', false, true],
  ['rule_pack', 'reject-dq-multiline-doc-start-col0', 'reject', false, false],
  ['rule_pack', 'reject-dq-multiline-percent-col0', 'reject', false, false],
  ['rule_pack', 'reject-dq-multiline-hash-col0', 'reject', false, false],
  ['rule_pack', 'reject-sq-multiline-doc-end-col0', 'reject', false, true],
  ['rule_pack', 'reject-dq-escaped-newline-fold', 'reject', false, false],
  ['rule_pack', 'reject-dq-escaped-closing-quote', 'reject', false, false],
  ['rule_pack', 'reject-sq-doubled-closing-quote', 'reject', false, false],
  ['rule_pack', 'reject-dq-multiline-crlf', 'reject', false, false],
  ['rule_pack', 'accept-dq-escaped-quote-single-line', 'accept', false, false],
  ['rule_pack', 'accept-sq-doubled-quote-single-line', 'accept', false, false],
  ['rule_pack', 'accept-dq-escaped-newline', 'accept', false, false],
  ['rule_pack', 'reject-dq-hash-adjacent', 'reject', false, false],
  ['rule_pack', 'reject-sq-hash-adjacent', 'reject', false, false],
  ['rule_pack', 'accept-hash-after-space-comment', 'accept', false, false],
  ['rule_pack', 'accept-hash-inside-plain', 'accept', false, false],
  ['rule_pack', 'reject-flow-rules-seq', 'reject', false, false],
  ['rule_pack', 'reject-flow-rules-multiline', 'reject', false, false],
  ['rule_pack', 'reject-flow-question-key', 'reject', false, false],
  ['rule_pack', 'reject-flow-colon-start', 'reject', false, false],
  ['rule_pack', 'reject-flow-in-pattern-value', 'reject', false, false],
  ['rule_pack', 'reject-empty-flow-seq-as-key', 'reject', false, false],
  ['rule_pack', 'reject-empty-flow-map-as-key', 'reject', false, false],
  ['rule_pack', 'reject-block-literal-pattern', 'reject', false, false],
  ['rule_pack', 'reject-block-folded-strip-description', 'reject', false, false],
  ['rule_pack', 'reject-block-indent-indicator', 'reject', false, false],
  ['rule_pack', 'reject-block-literal-eof-no-newline', 'reject', false, false],
  ['rule_pack', 'reject-anchor-on-scalar', 'reject', false, false],
  ['rule_pack', 'reject-alias', 'reject', false, false],
  ['rule_pack', 'reject-anchor-name-with-hash', 'reject', false, false],
  ['rule_pack', 'accept-trailing-comment-line', 'accept', false, false],
  ['rule_pack', 'accept-plain-multiline-scalar', 'accept', false, false],
  ['rule_pack', 'accept-bom-leading-crlf', 'accept', false, false],
  ['policy', 'reject-tab-in-comment', 'reject', false, true],
  ['policy', 'reject-bare-cr', 'reject', false, true],
  ['policy', 'accept-crlf', 'accept', false, false],
  ['policy', 'reject-lone-surrogate-raw', 'reject', false, true],
  ['policy', 'reject-escaped-surrogate-pair', 'reject', false, true],
  ['policy', 'accept-escaped-astral-U', 'accept', false, false],
  ['policy', 'reject-explicit-key', 'reject', false, true],
  ['policy', 'reject-empty-key-line', 'reject', false, true],
  ['policy', 'reject-dq-multiline', 'reject', false, false],
  ['policy', 'reject-dq-multiline-col0-doc-end', 'reject', false, true],
  ['policy', 'reject-block-literal', 'reject', false, false],
  ['policy', 'reject-flow-nonempty', 'reject', false, false],
  ['policy', 'reject-flow-nonempty-map', 'reject', false, false],
  ['policy', 'reject-flow-colon-start', 'reject', false, false],
  ['policy', 'reject-dq-hash-adjacent', 'reject', false, false],
  ['policy', 'reject-empty-flow-seq-as-key', 'reject', false, false],
  ['policy', 'reject-anchor', 'reject', false, false],
  ['policy', 'accept-empty-flow-map', 'accept', false, false],
  ['rule_pack', 'reject-bare-cr-directive-comment-x-foo', 'reject', true, true],
  ['rule_pack', 'reject-bare-cr-directive-comment-x-yaml11', 'reject', true, true],
  ['rule_pack', 'reject-bare-cr-directive-comment-x-yaml12', 'reject', true, true],
  ['rule_pack', 'reject-bare-cr-directive-comment-x-tag', 'reject', true, true],
  ['rule_pack', 'reject-bare-cr-directive-comment-doc-start-foo', 'reject', true, true],
  ['rule_pack', 'reject-bare-cr-directive-comment-key-foo', 'reject', true, true],
  ['rule_pack', 'reject-after-doc-end-foo', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-yaml12', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-yaml11', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-tag', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-comment-foo', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-foo-doc-end', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-foo-comment', 'reject', false, true],
  ['rule_pack', 'reject-after-doc-end-foo-no-final-lf', 'reject', false, true],
  ['rule_pack', 'reject-doc-end-marker-only', 'reject', false, true],
  ['rule_pack', 'reject-doc-end-marker-twice', 'reject', false, true],
  ['policy', 'reject-after-doc-end-yaml12', 'reject', false, true],
  ['policy', 'reject-after-doc-end-foo', 'reject', false, true],
  ['policy', 'reject-after-doc-end-tag', 'reject', false, true],
  ['policy', 'reject-doc-end-marker-only', 'reject', false, true],
  ['rule_pack', 'reject-tag-empty-verbatim-value', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-no-value', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-after-anchor', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-before-anchor', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-rule-entry', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-rules-seq', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-doc-start', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-on-key', 'reject', false, false],
  ['rule_pack', 'reject-tag-empty-verbatim-in-flow', 'reject', false, false],
  ['rule_pack', 'accept-empty-verbatim-text-in-quoted', 'accept', false, false],
  ['rule_pack', 'accept-empty-verbatim-text-in-comment', 'accept', false, false],
  ['policy', 'reject-tag-empty-verbatim-policy-id', 'reject', false, false],
  ['policy', 'reject-tag-empty-verbatim-defaults', 'reject', false, false],
  ['policy', 'reject-tag-empty-verbatim-empty-flow', 'reject', false, false],
  ['policy', 'reject-tag-empty-verbatim-on-key', 'reject', false, false],
  ['policy', 'reject-tag-empty-verbatim-doc-start', 'reject', false, false],
  ['rule_pack', 'reject-alias-over-cap', 'reject', false, false],
  ['rule_pack', 'reject-flow-depth-400', 'reject', false, false],
  ['rule_pack', 'reject-flow-depth-1000', 'reject', false, false],
  ['rule_pack', 'reject-block-depth-65', 'reject', false, false],
  ['rule_pack', 'reject-block-depth-2000', 'reject', false, false],
  ['policy', 'reject-flow-depth-1000', 'reject', false, false],
  ['policy', 'reject-block-depth-65', 'reject', false, false],
  ['policy', 'accept-json-tab-indent', 'accept', false, true],
  ['policy', 'accept-json-surrogate-escape', 'accept', false, true],
  ['policy', 'accept-json-nonempty-flow', 'accept', false, true],
  ['policy', 'reject-key-astral-513', 'reject', false, false],
  ['policy', 'reject-key-astral-513-quoted', 'reject', false, false],
  ['policy', 'reject-key-schema-property-600', 'reject', false, false],
  ['policy', 'reject-key-ascii-513', 'reject', false, false],
  ['policy', 'reject-key-mixed-342', 'reject', false, false],
  ['policy', 'accept-key-astral-512', 'accept', false, false],
  ['policy', 'accept-key-ascii-512', 'accept', false, false],
  ['policy', 'accept-key-quoted-512', 'accept', false, false],
  ['policy', 'accept-key-mixed-256', 'accept', false, false],
  ['policy', 'reject-key-astral-512-space-colon', 'reject', false, false],
  ['policy', 'reject-key-astral-400-pad-500', 'reject', false, false],
  ['policy', 'reject-key-quoted-510-pad-5', 'reject', false, false],
  ['policy', 'reject-key-single-quoted-510-pad-5', 'reject', false, false],
  ['policy', 'accept-key-ascii-511-space-colon', 'accept', false, false],
  ['policy', 'accept-key-astral-256-pad-256', 'accept', false, false],
  ['policy', 'reject-key-ascii-500-pad-13', 'reject', false, false],
  ['policy', 'accept-key-ascii-500-pad-12', 'accept', false, false],
];
const KEY = (kind, name) => `${kind}:${name}`;
const byId = new Map(corpus.vectors.map((v) => [v.id, v]));
const load = (kind, text) => (kind === 'policy' ? loadPolicy(text) : loadRulePack(text));
const loadError = (kind, text) => {
  try {
    load(kind, text);
  } catch (e) {
    return e;
  }
  return null;
};
const loads = (kind, text) => loadError(kind, text) === null;

/** Independent reference for Gate B (rule C-13 steps 1-3; LF and CRLF only). */
function referenceGateB(text) {
  const t = text.startsWith('\ufeff') ? text.slice(1) : text;
  for (const raw of t.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw;
    if (/^[ \t]*$/.test(line) || /^[ \t]*#/.test(line)) continue;
    return line.startsWith('%');
  }
  return false;
}
/** Independent reference for Gate A (A1 to A4). */
function referenceGateA(text) {
  const t = text.startsWith('\ufeff') ? text.slice(1) : text;
  if (/[\x00-\x09\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]|\r(?!\n)/u.test(t)) return true;
  if (/(?<![\ud800-\udbff])[\udc00-\udfff]|[\ud800-\udbff](?![\udc00-\udfff])/.test(t)) return true;
  if (/\\(?:u[dD][89a-fA-F][0-9a-fA-F]{2}|U0000[dD][89a-fA-F][0-9a-fA-F]{2})/.test(text)) return true;
  return t.split('\n').some((raw) => {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw;
    return /^\.\.\.(?: |$)/.test(line) || /^ *(?:- +)*[?:](?: |$)/.test(line);
  });
}
const HAZARD = 'forbidden character, surrogate escape, key-indicator line, or document-end line';
// Expected message of the loader error, by the gate that must fire first (A, then B, then C).
// Gate D and parse errors differ per runtime and are checked by outcome only.
function expectedMessage(kind, name, gateA, gateB, text) {
  if (kind === 'policy') {
    // the policy character gate also rejects a leading BOM, ahead of Gate B
    if (gateA || text.startsWith('\ufeff')) return new RegExp(`forbidden control, TAB, or line-break character|${HAZARD}`);
    if (gateB) return /YAML % directive/;
    if (name.startsWith('reject-tag-')) return /explicit YAML tags|not valid YAML\/JSON/;
    return /./;
  }
  if (gateA) return new RegExp(HAZARD);
  if (gateB) return /YAML % directive/;
  if (name.startsWith('reject-tag-')) return /explicit YAML tag\b|Failed to parse rule pack YAML/;
  return /./;
}

test('TC-UNIT-01: corpus holds exactly the pinned vectors with the pinned outcome', () => {
  assert.equal(corpus.vectors.length, EXPECT.length);
  assert.equal(corpus.vectors.length, 243);
  assert.equal(new Set(EXPECT.map(([k, n]) => KEY(k, n))).size, EXPECT.length, 'pins unique');
  assert.equal(new Set(corpus.vectors.map((v) => v.id)).size, corpus.vectors.length, 'ids unique');
  for (const [kind, name, outcome] of EXPECT) {
    const v = byId.get(KEY(kind, name));
    assert.ok(v, `${kind}:${name} present`);
    assert.equal(v.kind, kind);
    assert.equal(v.outcome, outcome, `outcome of ${kind}:${name}`);
    assert.deepEqual(Object.keys(v).sort(), ['id', 'kind', 'outcome', 'text']);
  }
});

test('TC-UNIT-01: the corpus stores no raw invisible character (JSON escapes only)', () => {
  const raw = fs.readFileSync(new URL('../../corpus/yaml_directives.json', import.meta.url), 'utf8');
  assert.doesNotMatch(raw, /[^\n\x20-\x7e]/u);
});

test('the pinned gate verdicts match the references and the gates (ESM and CJS)', () => {
  for (const [kind, name, , gateB, gateA] of EXPECT) {
    const { text } = byId.get(KEY(kind, name));
    assert.equal(referenceGateB(text), gateB, `reference B ${kind}:${name}`);
    assert.equal(referenceGateA(text), gateA, `reference A ${kind}:${name}`);
    for (const [label, gate] of [['esm', gateEsm], ['cjs', gateCjs]]) {
      assert.strictEqual(gate.hasYamlDirective(text), gateB, `${label} Gate B ${kind}:${name}`);
      assert.strictEqual(gate.hasYamlRawHazard(text), gateA, `${label} Gate A ${kind}:${name}`);
    }
  }
});

test('TC-E2E-01: every vector loads or fails through its loader with the stated error kind', () => {
  for (const [kind, name, outcome, gateB, gateA] of EXPECT) {
    const { text } = byId.get(KEY(kind, name));
    const err = loadError(kind, text);
    if (outcome === 'accept') {
      assert.equal(err, null, `${kind}:${name} loads, got ${err?.message}`);
      continue;
    }
    assert.ok(err, `${kind}:${name} is rejected`);
    if (kind === 'policy') {
      assert.equal(err.name, 'PolicyError', `${kind}:${name}`);
      assert.equal(err.code, 'policy_invalid', `${kind}:${name}`);
    } else {
      assert.ok(err instanceof RangeError, `${kind}:${name} is a RangeError, got ${err?.constructor?.name}`);
    }
    assert.match(String(err.message), expectedMessage(kind, name, gateA, gateB, text), `${kind}:${name} message`);
  }
});

test('TC-UNIT-02 (T2-OQ-3): every %YAML directive before a valid policy is policy_invalid', () => {
  const body = byId.get('policy:accept-comment-tag-text').text.replace('# !!null\n', '');
  for (const v of ['1.1', '1.2', '1.3']) {
    const err = loadError('policy', `%YAML ${v}\n---\n${body}`);
    assert.ok(err, v);
    assert.equal(err.code, 'policy_invalid', v);
  }
  assert.ok(loads('policy', body));
});

test('TC-UNIT-01: Gate B verdicts (LF and CRLF line model)', () => {
  for (const gate of [gateEsm, gateCjs]) {
    assert.equal(gate.hasYamlDirective('%FOO'), true);
    assert.equal(gate.hasYamlDirective('# c\n%FOO\n---'), true);
    assert.equal(gate.hasYamlDirective('---\n%x: 1'), false);
    assert.equal(gate.hasYamlDirective('\ufeff%YAML 1.2'), true);
    assert.equal(gate.hasYamlDirective('\ufeff\ufeff%YAML 1.2'), false, 'only one BOM is stripped');
    assert.equal(gate.hasYamlDirective('a: 1\n%x: 2'), false);
    assert.equal(gate.hasYamlDirective('\u00a0%FOO'), false, 'NBSP is not a space');
    assert.equal(gate.hasYamlDirective('\u00a0\n%FOO'), false, 'a NBSP line is content and ends the run');
    assert.equal(gate.hasYamlDirective('\u000c\n%FOO'), false, 'a form feed line is content and ends the run');
    assert.equal(gate.hasYamlDirective(' %FOO\n---\n'), false, 'a space before % ends the run');
    assert.equal(gate.hasYamlDirective(' \n%FOO'), true, 'a spaces-only line is skipped');
    assert.equal(gate.hasYamlDirective('\t\n%FOO'), true, 'TAB-only line is skipped (defence in depth)');
    assert.equal(gate.hasYamlDirective('\t# c\n%FOO'), true);
    assert.equal(gate.hasYamlDirective('# c\r\n \t\n%FOO'), true, 'CRLF');
    assert.equal(gate.hasYamlDirective('# c\rX\n%FOO'), true, 'LF-only model: a bare CR is part of the comment line');
    assert.equal(gate.hasYamlDirective('# c\r%FOO'), false, 'LF-only model: one comment line');
    assert.equal(gate.hasYamlDirective('%'), true);
    assert.equal(gate.hasYamlDirective(''), false);
    assert.equal(gate.hasYamlDirective('\n\n  '), false);
  }
});

test('TC-UNIT-01: Gate A rejects A1 characters, A2 escapes, A3 key lines, A4 document-end lines', () => {
  const reject = [
    // A1
    'a\tb', 'a\x00b', 'a\x01b', 'a\x0bb', 'a\x0cb', 'a\x1cb', 'a\x1fb', 'a\rb', 'a\r', '\r# c\n', 'a\x7fb',
    'a\u0080b', 'a\u0085b', 'a\u009fb', 'a\u2028b', 'a\u2029b', 'a\ufffeb', 'a\uffffb', 'a\ud800b', 'a\udc00b',
    'a\ud800', '\ufeff\ufeffa: 1', 'a\ufeff',
    // A2
    'a: "\\ud83d\\ude00"', "a: '\\ud800'", 'a: "\\uDFFF"', 'a: "\\U0000D800"', '# \\ud800', 'a: "\\\\ud800"',
    // A3
    '? a\n: b', 'a: 1\n: x', 'a:\n  - ? b', '?\n', 'a: b\n  : v', '- : x', ':', '? ', '- - ? x',
    // A4
    'a: b\n...\n', '...', '... # c', 'a: b\r\n...\r\n', 'a: b\n...\n%FOO',
  ];
  const accept = [
    'a: b', 'a: b\r\nc: d\r\n', '\ufeffa: 1', 'a: "\ud83d\ude00"', 'a: "\u00a0\u200b"', 'a: "\\t"', 'a: "\\U0001F600"',
    'a: "\\u0041\\ud7ff\\ue000"', 'a: "? x"', 'a: ?x', '?x: 1', 'a:b', 'a: "a ? b : c"', 'a: b\n...x', 'a: "..."', ' ...',
    '--- # c\na: b', 'a: b\n---', 'a: "x" # c',
  ];
  for (const [label, gate] of [['esm', gateEsm], ['cjs', gateCjs]]) {
    for (const t of reject) assert.equal(gate.hasYamlRawHazard(t), true, `${label} reject ${JSON.stringify(t)}`);
    for (const t of accept) assert.equal(gate.hasYamlRawHazard(t), false, `${label} accept ${JSON.stringify(t)}`);
  }
});

test('TC-UNIT-01: Gate C reports explicit tags on the lexer tokens (the empty verbatim tag included)', () => {
  const tagged = ['a: !!str x', 'a: !foo x', 'a: ! x', 'a: !<tag:yaml.org,2002:str> x', 'a: !<> x', 'a: !<>', 'a: !!map {b: c}',
    'a: !!seq []', '!!map\na: b', 'a: [!!str b]', '{a: !!str b}', '? !!str k\n: v', 'a: &x !!str b', 'a: !!str', '- !!null ""',
    '--- !!map\na: b', 'a: !<> &x b', 'a: &x !<> b', '!<> a: b', 'a: [!<> b]', '- !<>\n  b: c'];
  const clean = ['a: "wow!"', 'a: wow!', "a: 'a !!int b'", 'a: x !!int', 'a: |\n  !!int 1', '# !!null\na: b', 'a: &x b\nc: *x',
    'a: "!!str"', 'a: x ! y', 'a: [b, "!c"]', 'a: "!<> ok"', '# !<>\na: b', 'a: b!c'];
  for (const gate of [gateEsm, gateCjs]) {
    for (const t of tagged) assert.equal(gate.hasExplicitYamlTag(t), true, t);
    for (const t of clean) assert.equal(gate.hasExplicitYamlTag(t), false, t);
  }
});

test('TC-UNIT-01: Gate D rejects D1 to D6 on the parsed tree and keeps the portable subset', () => {
  const doc = (t) => parseDocument(t, { schema: 'failsafe', uniqueKeys: true });
  const nest = (n) => `${'- '.repeat(n)}x\n`;
  const reject = {
    D1: ['a: "x\n  y"\n', "a: 'x\n  y'\n", 'a: "x"#c\n', "a: 'x'#c\n", "a: 'ok''\n", 'a: "1.0.0\\"\nb: "\n', 'a: "x\\\n\n y"\n'],
    D2: ['a: [b]\n', 'a: {b: c}\n', 'a: []#c\n', 'a: {}#c\n', 'a: [\n]\n', 'a: [?a]\n', 'a: {x}\n'],
    D3: ['[]: x\n', '{}: x\n'],
    D4: ['a: |\n  x\n', 'a: >-\n  x\n', 'a: |2\n   x\n', 'a: |\n  x'],
    D5: ['a: &x b\n', 'a: &x b\nc: *x\n', 'a: *x\n', '&x a: b\n'],
    D6: [nest(65)],
    D7: [`${'k'.repeat(513)}: x\n`, `${'\u{1F600}'.repeat(513)}: x\n`, `"${'\u{1F600}'.repeat(511)}": x\n`, `${'a\u{1F600}'.repeat(342)}: x\n`,
      `${'k'.repeat(512)} : x\n`, `${'\u{1F600}'.repeat(512)} : x\n`, `${'\u{1F600}'.repeat(400)}${' '.repeat(500)}: x\n`,
      `"${'\u{1F600}'.repeat(510)}"${' '.repeat(5)}: x\n`, `'${'\u{1F600}'.repeat(510)}'${' '.repeat(5)}: x\n`],
  };
  const accept = ['a: "x"\n', 'a: "x" # c\n', "a: 'it''s'\n", 'a: "a\\"b"\n', 'a: "a\\nb"\n', 'a: []\n', 'a: {}\n', 'a: [] # c\n',
    'a: b#c\n', 'a: ok\n  ok\n', 'a:\n  - b\n  - c\n', nest(64), `${'k'.repeat(512)}: x\n`, `${'\u{1F600}'.repeat(512)}: x\n`, `"${'\u{1F600}'.repeat(510)}": x\n`, `${'a\u{1F600}'.repeat(256)}: x\n`, `${'k'.repeat(511)} : x\n`, `${'\u{1F600}'.repeat(256)}${' '.repeat(256)}: x\n`, '---\na: b\n', '# end\na: b\n# tail\n'];
  for (const [label, gate] of [['esm', gateEsm], ['cjs', gateCjs]]) {
    for (const [rule, texts] of Object.entries(reject)) {
      for (const t of texts) assert.equal(gate.violatesYamlStructure(doc(t), t), true, `${label} ${rule} ${JSON.stringify(t)}`);
    }
    for (const t of accept) assert.equal(gate.violatesYamlStructure(doc(t), t), false, `${label} accept ${JSON.stringify(t)}`);
  }
});

test('D2: a wide flow collection is rejected', () => {
  const doc = (t) => parseDocument(t, { schema: 'failsafe' });
  const wide = `a: [${'b,'.repeat(5000)}b]\n`;
  for (const gate of [gateEsm, gateCjs]) assert.equal(gate.violatesYamlStructure(doc(wide), wide), true);
});

test('TC-UNIT-01: a rule pack loader error other than a RangeError cannot leave (toJS safety net)', () => {
  const pack = byId.get('rule_pack:accept-comment-doc-start').text;
  const proto = yamlPkg.Document.prototype;
  const original = proto.toJS;
  proto.toJS = () => {
    throw new ReferenceError('unresolved alias (planted)');
  };
  try {
    assert.throws(() => loadRulePack(pack), (e) => e instanceof RangeError && /planted/.test(e.message));
  } finally {
    proto.toJS = original;
  }
  assert.ok(loads('rule_pack', pack));
});

test('B-2: a rule pack file is decoded without stripping a BOM: one BOM loads, two are rejected', () => {
  const pack = byId.get('rule_pack:accept-comment-doc-start').text.replace('# c\n---\n', '');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-bom-'));
  try {
    const one = path.join(dir, 'one.yaml');
    const two = path.join(dir, 'two.yaml');
    fs.writeFileSync(one, Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), Buffer.from(pack, 'utf8')]));
    fs.writeFileSync(two, Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf, 0xef, 0xbb, 0xbf]), Buffer.from(pack, 'utf8')]));
    assert.equal(loadRulePack(one).rules.length, 1);
    assert.throws(() => loadRulePack(two), RangeError);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

function withTempDir(fn) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-file-'));
  try {
    return fn(dir);
  } finally {
    fs.rmSync(dir, { recursive: true });
  }
}

test('N-1: files keep every CR for Gate A: a bare CR in a rule pack file is rejected, CRLF loads', () => {
  const pack = byId.get('rule_pack:accept-comment-doc-start').text.replace('# c\n---\n', '');
  withTempDir((dir) => {
    const write = (name, text) => {
      const f = path.join(dir, name);
      fs.writeFileSync(f, Buffer.from(text, 'utf8'));
      return f;
    };
    assert.equal(loadRulePack(write('crlf.yaml', pack.replaceAll('\n', '\r\n'))).rules.length, 1);
    const bare = {
      'all-cr.yaml': pack.replaceAll('\n', '\r'),
      'trailing-cr.yaml': `${pack}\r`,
      'leading-cr.yaml': `\r# c\n${pack}`,
      'lf-cr.yaml': pack.replaceAll('\n', '\n\r'),
      'folded-cr.yaml': pack.replace('description: "ok"', 'description: ok\r      ok2'),
    };
    for (const [name, text] of Object.entries(bare)) {
      assert.throws(() => loadRulePack(write(name, text)), RangeError, name);
    }
  });
});

test('N-1: the eval-kit policy file is read strictly, keeping every CR and the BOM for the policy gates', async () => {
  const { createOfflineRunner } = await import('inguard/eval-kit');
  const policy = byId.get('policy:accept-empty-flow-map').text;
  withTempDir((dir) => {
    const write = (name, bytes) => {
      const f = path.join(dir, name);
      fs.writeFileSync(f, bytes);
      return f;
    };
    const isPolicyErr = (e) => e.name === 'PolicyError' && e.code === 'policy_invalid';
    const crlf = write('crlf.yaml', Buffer.from(policy.replaceAll('\n', '\r\n')));
    assert.equal(typeof createOfflineRunner({ policyFile: crlf }), 'function');
    const cr = write('cr.yaml', Buffer.from(policy.replaceAll('\n', '\r')));
    assert.throws(() => createOfflineRunner({ policyFile: cr }), isPolicyErr);
    const bom = write('bom.yaml', Buffer.from(`\ufeff${policy}`));
    assert.throws(() => createOfflineRunner({ policyFile: bom }), isPolicyErr);
    const bad = write('bad.yaml', Buffer.concat([Buffer.from('# '), Buffer.from([0xff]), Buffer.from(`\n${policy}`)]));
    assert.throws(() => createOfflineRunner({ policyFile: bad }), isPolicyErr);
    // the same file without the invalid byte loads, so only strict decoding rejects it
    assert.equal(typeof createOfflineRunner({ policyFile: write('ok.yaml', Buffer.from(`# x\n${policy}`)) }), 'function');
  });
});

test('N-4: a non-RangeError thrown by Gate C or Gate D becomes a RangeError', () => {
  const pack = byId.get('rule_pack:accept-comment-doc-start').text;
  const proto = yamlPkg.Lexer.prototype;
  const original = proto.lex;
  let calls = 0;
  // the first lexer run is the parse itself; the second one is Gate C reading the tokens
  proto.lex = function* planted(...args) {
    calls += 1;
    if (calls === 2) throw new TypeError('planted gate failure');
    yield* original.apply(this, args);
  };
  try {
    assert.throws(() => loadRulePack(pack), (e) => e instanceof RangeError && /planted gate failure/.test(e.message));
    assert.equal(calls, 2);
  } finally {
    proto.lex = original;
  }
  assert.ok(loads('rule_pack', pack));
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
    assert.match(gate, /export declare function hasYamlRawHazard\(text: string\): boolean;/, `${dir}: hasYamlRawHazard`);
    assert.match(gate, /export declare function hasExplicitYamlTag\(text: string\): boolean;/, `${dir}: hasExplicitYamlTag`);
    assert.match(gate, /export declare function violatesYamlStructure\(doc: Document, text: string\): boolean;/, `${dir}: violatesYamlStructure`);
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
