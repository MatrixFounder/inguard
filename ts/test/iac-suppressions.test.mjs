/**
 * Suppression-reason test (Task 002-27a, TC-UNIT-01, AC-2.4). Every checkov marker (`checkov:skip=`,
 * `bridgecrew:skip=`, `cortex:skip=`, anywhere in a line) in `docker/sidecar.Dockerfile` and
 * `.github/workflows/ci.yml` and every `.trivyignore.yaml` entry must carry a non-empty reason
 * (checkov: text after the id list and a colon; Trivy: a string `statement`). Trivy inline
 * `trivy:ignore` comments in those files and a root `.checkov.yaml` / `.checkov.yml` are rejected.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';

const REPO = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const read = (rel) => fs.readFileSync(path.join(REPO, rel), 'utf8');
const TRIVY_LISTS = ['vulnerabilities', 'misconfigurations', 'secrets', 'licenses'];
const MARKER_RE = /(?:checkov|bridgecrew|cortex):skip=/g;
// checkov's own grammar (checkov/common/util/suppression.py): an id list (letters, digits, `_`, `-`,
// comma-separated ids), then an optional ":reason" that must follow the list directly.
const AFTER_MARKER_RE = /^ *([A-Za-z_\d,-]+)(:[^\n]+)?/;

/**
 * Every checkov skip marker (`checkov:skip=`, `bridgecrew:skip=`, `cortex:skip=`) anywhere in the
 * text, as checkov matches it (not only right after `#`): `{ line, id, reason }`; `id` / `reason`
 * are '' when checkov would not parse them.
 */
export function checkovSkips(text) {
  const out = [];
  text.split('\n').forEach((raw, i) => {
    for (const m of raw.matchAll(MARKER_RE)) {
      const rest = AFTER_MARKER_RE.exec(raw.slice(m.index + m[0].length));
      out.push({ line: i + 1, id: rest?.[1] ?? '', reason: (rest?.[2] ?? '').slice(1).trim() });
    }
  });
  return out;
}

/** Lines with a Trivy inline ignore (`#trivy:ignore:<id>`, `#trivy:ignore:*`); not allowed in scanned files. */
export function trivyInlineIgnores(text) {
  const out = [];
  text.split('\n').forEach((raw, i) => {
    if (/trivy:ignore/.test(raw)) out.push(i + 1);
  });
  return out;
}

/** Every Trivy ignore entry: `{ list, index, id, statement }`. */
export function trivyEntries(text) {
  const doc = YAML.parse(text) ?? {};
  assert.equal(typeof doc, 'object', '.trivyignore.yaml must be a mapping');
  const out = [];
  for (const key of Object.keys(doc)) {
    assert.ok(TRIVY_LISTS.includes(key), `unknown .trivyignore.yaml key ${key}`);
    assert.ok(Array.isArray(doc[key]), `${key} must be a list`);
    doc[key].forEach((e, index) => {
      const statement = typeof e?.statement === 'string' ? e.statement.trim() : '';
      out.push({ list: key, index, id: String(e?.id ?? ''), statement });
    });
  }
  return out;
}

/** Problems of the three sources (empty array = ok). */
export function reasonProblems({ dockerfile, workflow, trivyignore, checkovConfigs = [] }) {
  const problems = [];
  for (const [name, text] of [['docker/sidecar.Dockerfile', dockerfile], ['.github/workflows/ci.yml', workflow]]) {
    for (const s of checkovSkips(text)) {
      if (s.id === '') problems.push(`${name}:${s.line} checkov skip without a check id`);
      else if (s.reason === '') problems.push(`${name}:${s.line} checkov skip ${s.id} without a reason`);
    }
    for (const line of trivyInlineIgnores(text)) problems.push(`${name}:${line} Trivy inline ignore (suppress only in .trivyignore.yaml)`);
  }
  for (const e of trivyEntries(trivyignore)) {
    if (e.statement === '') problems.push(`.trivyignore.yaml ${e.list}[${e.index}] ${e.id} without a statement`);
  }
  for (const f of checkovConfigs) problems.push(`${f} at the repository root (a checkov config can skip checks without a reason)`);
  return problems;
}

const sources = () => ({
  dockerfile: read('docker/sidecar.Dockerfile'),
  workflow: read('.github/workflows/ci.yml'),
  trivyignore: read('.trivyignore.yaml'),
  checkovConfigs: ['.checkov.yaml', '.checkov.yml'].filter((f) => fs.existsSync(path.join(REPO, f))),
});

test('TC-UNIT-01: every checkov skip and Trivy ignore entry in the repository has a reason', () => {
  assert.deepEqual(reasonProblems(sources()), []);
});

test('TC-UNIT-01: .trivyignore.yaml exists and is an empty suppression list at Task 002-27a', () => {
  assert.deepEqual(trivyEntries(read('.trivyignore.yaml')), []);
});

test('TC-UNIT-01: a planted entry without a reason fails (checkov in both files, Trivy in every list)', () => {
  const s = sources();
  const bare = { ...s, dockerfile: `${s.dockerfile}\n#checkov:skip=CKV_DOCKER_2\n` };
  assert.equal(reasonProblems(bare).length, 1);
  const blank = { ...s, workflow: `${s.workflow}\n# checkov:skip=CKV2_GHA_1:   \n` };
  assert.equal(reasonProblems(blank).length, 1);
  const noId = { ...s, workflow: `${s.workflow}\n# checkov:skip=: only a reason\n` };
  assert.equal(reasonProblems(noId).length, 1);
  for (const list of TRIVY_LISTS) {
    assert.equal(reasonProblems({ ...s, trivyignore: `${list}:\n  - id: AVD-DS-0001\n` }).length, 1, list);
    assert.equal(reasonProblems({ ...s, trivyignore: `${list}:\n  - id: AVD-DS-0001\n    statement: "  "\n` }).length, 1, list);
  }
});

test('TC-UNIT-01: planted entries with a reason pass', () => {
  const s = sources();
  const ok = {
    dockerfile: `${s.dockerfile}\n#checkov:skip=CKV_DOCKER_2: HEALTHCHECK is set by the compose file\n`,
    workflow: `${s.workflow}\n# checkov:skip=CKV2_GHA_1: top-level permissions are read-only\n`,
    trivyignore: 'misconfigurations:\n  - id: AVD-DS-0026\n    statement: probe runs outside the image\n',
  };
  assert.deepEqual(reasonProblems(ok), []);
});

test('TC-UNIT-01: an unknown .trivyignore.yaml key or a non-list value is rejected', () => {
  assert.throws(() => trivyEntries('misconfig:\n  - id: x\n'), /unknown/);
  assert.throws(() => trivyEntries('misconfigurations: {}\n'), /list/);
});

test('TC-UNIT-01 (M-1): checkov aliases, markers anywhere in a comment, colon not after the id, empty reason', () => {
  const s = sources();
  const cases = [
    { dockerfile: `${s.dockerfile}\n#bridgecrew:skip=CKV_DOCKER_2\n` },
    { workflow: `${s.workflow}\n# cortex:skip=CKV2_GHA_1\n` },
    { dockerfile: `${s.dockerfile}\n# TODO checkov:skip=CKV_DOCKER_2\n` },
    { dockerfile: `${s.dockerfile}\n#checkov:skip=CKV_DOCKER_2:\n` },
    { dockerfile: `${s.dockerfile}\n#checkov:skip=CKV_DOCKER_2 : spaced colon is no reason for checkov\n` },
    { workflow: `${s.workflow}\nkey: value # checkov:skip=CKV2_GHA_1\n` },
  ];
  for (const c of cases) assert.equal(reasonProblems({ ...s, ...c }).length, 1, JSON.stringify(c));
  assert.deepEqual(reasonProblems({ ...s, dockerfile: `${s.dockerfile}\n# note: bridgecrew:skip=CKV_DOCKER_2:why\n` }), []);
});

test('TC-UNIT-01 (M-1): Trivy inline ignores are rejected in the scanned files', () => {
  const s = sources();
  for (const line of ['#trivy:ignore:*', '# trivy:ignore:AVD-DS-0002', 'RUN true # trivy:ignore:AVD-DS-0026']) {
    assert.equal(reasonProblems({ ...s, dockerfile: `${s.dockerfile}\n${line}\n` }).length, 1, line);
    assert.equal(reasonProblems({ ...s, workflow: `${s.workflow}\n${line}\n` }).length, 1, line);
  }
});

test('TC-UNIT-01 (M-1): a checkov config file at the repository root is rejected; none exists', () => {
  const s = sources();
  assert.deepEqual(s.checkovConfigs, []);
  assert.equal(reasonProblems({ ...s, checkovConfigs: ['.checkov.yaml'] }).length, 1);
  assert.equal(reasonProblems({ ...s, checkovConfigs: ['.checkov.yml'] }).length, 1);
});

test('TC-UNIT-01: a non-string or numeric Trivy statement counts as missing', () => {
  const s = sources();
  assert.equal(reasonProblems({ ...s, trivyignore: 'misconfigurations:\n  - id: AVD-DS-0001\n    statement: 1\n' }).length, 1);
});

test('TC-UNIT-01: checkov id lists and ids with a dash are parsed as checkov does', () => {
  assert.deepEqual(checkovSkips('#checkov:skip=CKV_A,CKV_B:why not'), [{ line: 1, id: 'CKV_A,CKV_B', reason: 'why not' }]);
  assert.deepEqual(checkovSkips('#checkov:skip=CKV-CUSTOM-1:because'), [{ line: 1, id: 'CKV-CUSTOM-1', reason: 'because' }]);
  assert.equal(checkovSkips('#checkov:skip=CKV_A,CKV_B')[0].reason, '');
  assert.equal(checkovSkips('#checkov:skip=CKV-CUSTOM-1:')[0].reason, '');
  const s = sources();
  assert.equal(reasonProblems({ ...s, dockerfile: `${s.dockerfile}\n#checkov:skip=CKV_A,CKV_B\n` }).length, 1);
  assert.deepEqual(reasonProblems({ ...s, dockerfile: `${s.dockerfile}\n#checkov:skip=CKV-CUSTOM-1:ok\n` }), []);
});
