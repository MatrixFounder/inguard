// Task 002-21 (AC-10.7, R-10): the `trim` and `ws` columns of the Unicode divergence sweep.
// Escapes only; no raw invisible characters in this file.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const PYTHON = path.resolve(REPO_ROOT, process.env.INGUARD_PYTHON ?? '.venv/bin/python');
const SCRIPT = 'ts/scripts/unicode-divergence.mjs';
const sweep = await import(new URL('../scripts/unicode-divergence.mjs', import.meta.url).href);

const IN_CI = process.env.CI === 'true' || process.env.CI === '1';
function requirePython(t) {
  if (fs.existsSync(PYTHON)) return true;
  const why = `Python interpreter ${PYTHON} not found (create .venv or set INGUARD_PYTHON)`;
  if (IN_CI) assert.fail(`${why}; the sweep must not be skipped in CI`);
  t.skip(why);
  return false;
}

// Run `--check` with a POSIX wrapper that runs the real Python and pipes stdout through sed.
function checkWithPythonSed(t, sedExpr, { root = REPO_ROOT, mode = '--check' } = {}) {
  if (process.platform === 'win32') return t.skip('POSIX shell wrapper') ?? null;
  if (!requirePython(t)) return null;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-unicode-'));
  try {
    const wrap = path.join(dir, 'py.sh');
    fs.writeFileSync(wrap, `#!/bin/sh\n"${PYTHON}" "$@" | sed ${[sedExpr].flat().map((e) => `-e '${e}'`).join(' ')}\n`, { mode: 0o755 });
    return spawnSync(process.execPath, [path.join(root, SCRIPT), mode], {
      cwd: root,
      env: { ...process.env, PYTHON: wrap },
      encoding: 'utf8',
      maxBuffer: 1 << 26,
    });
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

test('TC-E2E-01: --check exits 0 on this host', (t) => {
  if (!requirePython(t)) return;
  const r = spawnSync(process.execPath, [SCRIPT, '--check'], {
    cwd: REPO_ROOT,
    env: { ...process.env, PYTHON },
    encoding: 'utf8',
    maxBuffer: 1 << 26,
  });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /all listed/);
});

test('TC-UNIT-01 (AC-10.7): a planted difference in the trim column of U+180E fails --check', (t) => {
  // Real dump line: `180E:e1a08e:180E:f::t:` (Cf, trimmed, not JS whitespace).
  const r = checkWithPythonSed(t, 's/^180E:\\(.*\\):t:$/180E:\\1::/');
  if (r === null) return;
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stderr, /U\+180E \(trim\)/);
  assert.match(r.stderr, /cannot be listed .*literal fix in both runtimes or an architect decision/);
});

test('TC-UNIT-02 (AC-10.7): a planted difference in the ws column of U+0085 fails --check', (t) => {
  // Real dump line: `85:c285:85:::t:` (White_Space, not JS `\s`); the plant adds `s`.
  const r = checkWithPythonSed(t, 's/^85:\\(.*\\):t:$/85:\\1:t:s/');
  if (r === null) return;
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stderr, /U\+0085 \(ws\)/);
});

test('TC-UNIT-02b: the column is named even when only the ws flag of U+FEFF is dropped in Python', (t) => {
  const r = checkWithPythonSed(t, 's/^FEFF:\\(.*\\):t:s$/FEFF:\\1:t:/');
  if (r === null) return;
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stderr, /U\+FEFF \(ws\)/);
});

// Remove one code point from one column of a parsed table (both runtimes use the same parser).
const IDENTITY_FIELD = { nfkc: (cp) => Buffer.from(String.fromCodePoint(cp), 'utf8').toString('hex'), lower: (cp) => cp.toString(16).toUpperCase() };
function dropFromColumn(table, cp, k) {
  const fields = table.get(cp).split(':');
  const name = sweep.COLUMNS[k];
  fields[k] = IDENTITY_FIELD[name] ? IDENTITY_FIELD[name](cp) : '';
  const copy = new Map(table);
  copy.width = table.width;
  copy.set(cp, fields.join(':'));
  return copy;
}
function carriers(table, k) {
  const name = sweep.COLUMNS[k];
  const out = [];
  for (const [cp, v] of table) {
    const f = v.split(':')[k];
    if (IDENTITY_FIELD[name] ? f !== IDENTITY_FIELD[name](cp) : f !== '') out.push(cp);
  }
  return out;
}

test('removal mutants (AC-10.7): dropping the first or last code point from any column, in the Node table or the embedded Python table, is caught', (t) => {
  if (!requirePython(t)) return;
  const nodeTable = sweep.parseDump(sweep.dumpNode());
  const pyTable = sweep.parseDump(sweep.dumpPython());
  assert.equal(nodeTable.width, sweep.COLUMNS.length);
  assert.equal(pyTable.width, sweep.COLUMNS.length);
  for (let k = 0; k < sweep.COLUMNS.length; k += 1) {
    const name = sweep.COLUMNS[k];
    for (const [label, base, other] of [['node', nodeTable, pyTable], ['python', pyTable, nodeTable]]) {
      const cps = carriers(base, k);
      assert.ok(cps.length > 0, `${label}/${name} has carriers`);
      for (const cp of [cps[0], cps[cps.length - 1]]) {
        const mutant = dropFromColumn(base, cp, k);
        const details = sweep.divergenceDetails(label === 'node' ? [mutant, other] : [other, mutant]);
        assert.deepEqual(
          sweep.divergentFrom(label === 'node' ? [mutant, other] : [other, mutant]),
          details.map((d) => d.cp),
          'divergentFrom reports every column',
        );
        const hit = details.find((d) => d.cp === cp);
        assert.ok(hit && hit.columns.includes(name), `${label}: dropping U+${cp.toString(16)} from ${name} is caught`);
      }
    }
  }
});

test('a live table that lost columns fails --check (only --extra dumps may be narrower)', (t) => {
  // Drop the last two fields (trim, ws) of every Python row.
  const r = checkWithPythonSed(t, 's/^\\([0-9A-F]*:[^:]*:[^:]*:[^:]*:[^:]*\\):[^:]*:[^:]*$/\\1/');
  if (r === null) return;
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stderr, /live python table has 4 columns, expected 6/);
});

test('--dump-python prints a program that runs from any directory', (t) => {
  if (!requirePython(t)) return;
  const prog = spawnSync(process.execPath, [SCRIPT, '--dump-python'], { cwd: REPO_ROOT, encoding: 'utf8' }).stdout;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-unicode-cwd-'));
  try {
    const r = spawnSync(PYTHON, ['-I', '-c', prog], { cwd: dir, encoding: 'utf8', maxBuffer: 1 << 26 });
    assert.equal(r.status, 0, r.stderr);
    assert.ok(r.stdout.split('\n').some((l) => l.startsWith('180E:') && l.endsWith(':t:')));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('ws column equals the ECMA-262 \\s set and trim minus Cf equals the Unicode White_Space set (spec literals)', (t) => {
  if (!requirePython(t)) return;
  const ECMA_WS = [[0x9, 0xd], [0x20, 0x20], [0xa0, 0xa0], [0x1680, 0x1680], [0x2000, 0x200a], [0x2028, 0x2029], [0x202f, 0x202f], [0x205f, 0x205f], [0x3000, 0x3000], [0xfeff, 0xfeff]];
  const WHITE_SPACE = [[0x9, 0xd], [0x20, 0x20], [0x85, 0x85], [0xa0, 0xa0], [0x1680, 0x1680], [0x2000, 0x200a], [0x2028, 0x2029], [0x202f, 0x202f], [0x205f, 0x205f], [0x3000, 0x3000]];
  const expand = (iv) => iv.flatMap(([lo, hi]) => Array.from({ length: hi - lo + 1 }, (_, i) => lo + i));
  for (const [label, text] of [['node', sweep.dumpNode()], ['python', sweep.dumpPython()]]) {
    const table = sweep.parseDump(text);
    assert.deepEqual(carriers(table, 5), expand(ECMA_WS), `${label}: ws column`);
    const trimNonCf = [...table].filter(([, v]) => v.split(':')[4] === 't' && !v.split(':')[2].includes('f')).map(([cp]) => cp);
    assert.deepEqual(trimNonCf, expand(WHITE_SPACE), `${label}: trim column without Cf`);
    const cfNotTrim = [...table].filter(([, v]) => v.split(':')[2].includes('f') && v.split(':')[4] !== 't');
    assert.deepEqual(cfNotTrim, [], `${label}: every Cf code point is in the trim set`);
  }
});

// Parse an interval literal `[[0x09, 0x0d], ...]` or `((0x09, 0x0D), ...)` of the named table.
function sourceIntervals(file, name) {
  const src = fs.readFileSync(path.join(REPO_ROOT, file), 'utf8');
  const at = src.indexOf(name);
  assert.ok(at >= 0, `${name} in ${file}`);
  const start = src.indexOf('=', at);
  const end = src.indexOf(';\n', start) >= 0 && file.endsWith('.ts') ? src.indexOf(';\n', start) : src.indexOf(')\n\n', start);
  return [...src.slice(start, end).matchAll(/0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)/g)].map((m) => [Number.parseInt(m[1], 16), Number.parseInt(m[2], 16)]);
}

test('static literals in source equal the sweep columns', (t) => {
  if (!requirePython(t)) return;
  const expand = (iv) => iv.flatMap(([lo, hi]) => Array.from({ length: hi - lo + 1 }, (_, i) => lo + i));
  const nodeWs = carriers(sweep.parseDump(sweep.dumpNode()), 5);
  const pyWs = carriers(sweep.parseDump(sweep.dumpPython()), 5);
  const tsLiteral = sourceIntervals('ts/src/_redos.ts', 'const WHITESPACE_EXACT_INTERVALS');
  assert.ok(tsLiteral.length >= 9, 'TS literal parsed');
  assert.deepEqual(expand(tsLiteral), nodeWs, 'TS WHITESPACE_EXACT_INTERVALS equals /\\s/u');
  const pyLiteral = sourceIntervals('python/inguard/_unicode_sets.py', 'WHITESPACE_EXACT_INTERVALS: tuple');
  assert.deepEqual(expand(pyLiteral), pyWs, 'Python WHITESPACE_EXACT_INTERVALS equals the Python column');
  assert.deepEqual(expand(pyLiteral), expand(tsLiteral), 'the two literals agree');
  // TS LANG_TRIM_RE trims exactly /\s/u (every code point).
  const tsSrc = fs.readFileSync(path.join(REPO_ROOT, 'ts/src/_redos.ts'), 'utf8');
  const m = /const LANG_TRIM_RE =\s*\/(.+)\/g;/.exec(tsSrc);
  assert.ok(m, 'LANG_TRIM_RE literal');
  const langTrim = new RegExp(m[1].replace(/\$$/, '$'), 'g');
  const wsRe = /^\s$/u;
  for (let cp = 0; cp < 0x110000; cp += 1) {
    if (cp >= 0xd800 && cp <= 0xdfff) continue;
    const ch = String.fromCodePoint(cp);
    const trailing = ('x' + ch).replace(langTrim, '') === 'x';
    const leading = (ch + 'x').replace(langTrim, '') === 'x';
    if (trailing !== wsRe.test(ch) || leading !== wsRe.test(ch) || ch.replace(langTrim, '') === ch === wsRe.test(ch)) {
      assert.fail(`LANG_TRIM_RE differs from /\\s/u at U+${cp.toString(16)}`);
    }
  }
  // The library uses the shared leaf module, not a private copy.
  const redos = fs.readFileSync(path.join(REPO_ROOT, 'python/inguard/_redos.py'), 'utf8');
  assert.match(redos, /from inguard\._unicode_sets import WHITESPACE_EXACT_INTERVALS/);
  const policy = fs.readFileSync(path.join(REPO_ROOT, 'python/inguard/tool_policy/__init__.py'), 'utf8');
  assert.match(policy, /from inguard\._unicode_sets import is_trimmable as _is_trimmable/);
  // The Node trim class the sweep uses is the class of the two runtime call sites.
  const tp = fs.readFileSync(path.join(REPO_ROOT, 'ts/src/tool_policy/index.ts'), 'utf8');
  const audit = fs.readFileSync(path.join(REPO_ROOT, 'ts/src/core/audit.ts'), 'utf8');
  assert.ok(tp.includes('[\\p{White_Space}\\p{Cf}]+|[\\p{White_Space}\\p{Cf}]+$'), 'TRIM_RE class');
  assert.ok(audit.includes('/^[\\p{White_Space}\\p{Cf}]*$/u'), 'BLANK_RE class');
});

test('the Python sweep is stdlib-only (isolated, no site-packages, no inguard import)', (t) => {
  if (!requirePython(t)) return;
  const prog = spawnSync(process.execPath, [SCRIPT, '--dump-python'], { cwd: REPO_ROOT, encoding: 'utf8' }).stdout;
  assert.doesNotMatch(prog, /\bimport inguard|from inguard/);
  const r = spawnSync(PYTHON, ['-I', '-S', '-c', prog], { cwd: REPO_ROOT, encoding: 'utf8', maxBuffer: 1 << 26 });
  assert.equal(r.status, 0, r.stderr);
  assert.ok(r.stdout.split('\n').some((l) => l.startsWith('180E:') && l.endsWith(':t:')));
});

test('older dumps without the new columns stay compatible', () => {
  // 4-field (no fold), 5-field (no trim / ws) and 7-field rows.
  const full = sweep.parseDump('#new\n180E:e1a08e:180E:f::t:\n85:c285:85:::t:\n58:58:78::::');
  const five = sweep.parseDump('#five\n180E:e1a08e:180E:f:\n85:c285:85::\n58:58:78::');
  const four = sweep.parseDump('#four\n180E:e1a08e:180E:f\n85:c285:85:\n58:58:78:');
  assert.equal(full.width, 6);
  assert.equal(five.width, 4);
  assert.equal(four.width, 3);
  assert.deepEqual(sweep.divergentFrom([full, five]), [], 'old table lacks trim and ws: no divergence there');
  assert.deepEqual(sweep.divergentFrom([five, full, four]), []);
  const fullOther = sweep.parseDump('#new2\n180E:e1a08e:180E:f:::\n85:c285:85:::t:s\n58:58:78::::');
  assert.deepEqual(
    sweep.divergenceDetails([full, fullOther]),
    [{ cp: 0x85, columns: ['ws'] }, { cp: 0x180e, columns: ['trim'] }],
  );
  // A width-less table (a bare Map of rows, no `width`) falls back to the field count of its rows.
  const bare = new Map([[0x180e, 'e1a08e:180E:f:'], [0x58, '58:78:']]);
  assert.equal(bare.width, undefined);
  assert.deepEqual(sweep.divergentFrom([full, bare]), [], 'bare 4-field table: only its columns compared');
  assert.deepEqual(sweep.divergentFrom([fullOther, bare]), [], 'trim / ws differences are not seen by a table without them');
  const bareDiff = new Map([[0x180e, 'e1a08e:180E::'], [0x58, '58:78:']]);
  assert.deepEqual(sweep.divergentFrom([full, bareDiff]), [0x180e], 'a difference in a column the bare table has is found');
  assert.deepEqual(sweep.divergenceDetails([full, fullOther, five]).length, 2, 'old table does not hide new-column differences');
  const fiveDiff = sweep.parseDump('#five\n180E:e1a08e:180E:f:\n85:c285:85::\n58:58:79::');
  assert.deepEqual(sweep.divergentFrom([full, fiveDiff]), [0x58], 'a real difference in an old table is still found');
});

// A temporary package root: the script, the Python leaf and a copy of the list, so --write never
// touches the real list.
function withTempRoot(fn) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-unicode-root-')));
  try {
    for (const f of [SCRIPT, 'python/inguard/_unicode_sets.py', 'assets/unicode/divergent-codepoints.json']) {
      fs.mkdirSync(path.dirname(path.join(root, f)), { recursive: true });
      fs.copyFileSync(path.join(REPO_ROOT, f), path.join(root, f));
    }
    return fn(root);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
}
const PLANT_TRIM = 's/^180E:\\(.*\\):t:$/180E:\\1::/';
const PLANT_NFKC = 's/^FB01:6669:/FB01:6666:/';

test('N-4: a non-trim difference (NFKC at U+FB01) and a trim one are both reported in one run', (t) => {
  withTempRoot((root) => {
    const r = checkWithPythonSed(t, [PLANT_NFKC, PLANT_TRIM], { root });
    if (r === null) return;
    assert.equal(r.status, 1, r.stdout + r.stderr);
    assert.match(r.stderr, /unlisted divergences: .*U\+FB01 \(nfkc\)/);
    assert.match(r.stderr, /trim \/ ws divergences found: .*U\+180E \(trim\)/);
    assert.match(r.stderr, /U\+180E: Cf: architect decision/);
  });
});

test('N-2: a trim divergence fails --check even when its code point is in the list', (t) => {
  withTempRoot((root) => {
    const lp = path.join(root, 'assets/unicode/divergent-codepoints.json');
    const doc = JSON.parse(fs.readFileSync(lp, 'utf8'));
    doc.ranges.push(['180E', '180E']);
    fs.writeFileSync(lp, JSON.stringify(doc));
    const r = checkWithPythonSed(t, PLANT_TRIM, { root });
    if (r === null) return;
    assert.equal(r.status, 1, r.stdout + r.stderr);
    assert.match(r.stderr, /U\+180E \(trim\)/);
    assert.doesNotMatch(r.stderr, /unlisted divergences/);
  });
});

test('N-2: --write writes the listable divergences, refuses the trim / ws ones and exits 1', (t) => {
  withTempRoot((root) => {
    const r = checkWithPythonSed(t, [PLANT_NFKC, PLANT_TRIM, 's/^85:\\(.*\\):t:$/85:\\1:t:s/'], { root, mode: '--write' });
    if (r === null) return;
    assert.equal(r.status, 1, r.stdout + r.stderr);
    assert.match(r.stderr, /NOT written: U\+0085 \(ws\) U\+180E \(trim\)/);
    assert.match(r.stderr, /U\+0085: Zs \/ JS .*architect decision/);
    const written = JSON.parse(fs.readFileSync(path.join(root, 'assets/unicode/divergent-codepoints.json'), 'utf8'));
    const listed = new Set(written.ranges.flatMap(([lo, hi]) => Array.from({ length: Number.parseInt(hi, 16) - Number.parseInt(lo, 16) + 1 }, (_, i) => Number.parseInt(lo, 16) + i)));
    assert.ok(listed.has(0xfb01), 'the listable divergence is written');
    assert.ok(!listed.has(0x180e) && !listed.has(0x85), 'trim / ws code points are never written');
  });
  const real = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'assets/unicode/divergent-codepoints.json'), 'utf8'));
  assert.ok(!real.ranges.some(([lo]) => lo === 'FB01'), 'the real list is untouched');
});

test('N-7: every hand-held copy of JS \\s in the TS sources equals the shared set', () => {
  const nodeWs = [];
  for (let cp = 0; cp < 0x110000; cp += 1) if (/^\s$/u.test(String.fromCodePoint(cp))) nodeWs.push(cp);
  const read = (f) => fs.readFileSync(path.join(REPO_ROOT, f), 'utf8');
  const nums = (text) => [...text.matchAll(/0x([0-9a-fA-F]+)/g)].map((m) => Number.parseInt(m[1], 16));
  // rules/index.ts WS_SET
  const rules = /const WS_SET[^=]*= new Set\(\[([^\]]*)\]\)/.exec(read('ts/src/rules/index.ts'));
  assert.ok(rules, 'WS_SET literal');
  assert.deepEqual([...new Set(nums(rules[1]))].sort((a, b) => a - b), nodeWs, 'rules WS_SET');
  // secrets/index.ts WS_CODE_POINTS plus the 0x2000..0x200a range of isEcmaWs
  const sec = read('ts/src/secrets/index.ts');
  const secSet = /const WS_CODE_POINTS[^=]*= new Set\(\[([^\]]*)\]\)/.exec(sec);
  assert.ok(secSet, 'WS_CODE_POINTS literal');
  assert.match(sec, /cp >= 0x2000 && cp <= 0x200a/);
  const secAll = [...new Set([...nums(secSet[1]), ...Array.from({ length: 11 }, (_, i) => 0x2000 + i)])].sort((a, b) => a - b);
  assert.deepEqual(secAll, nodeWs, 'secrets WS_CODE_POINTS');
  // output/index.ts UNICODE_SPACE_RE: JS \s without the ASCII members
  const out = /const UNICODE_SPACE_RE = (\/\[.*\]\/);/.exec(read('ts/src/output/index.ts'));
  assert.ok(out, 'UNICODE_SPACE_RE literal');
  const outRe = new RegExp(out[1].slice(1, -1));
  for (let cp = 0; cp < 0x110000; cp += 1) {
    if (cp >= 0xd800 && cp <= 0xdfff) continue;
    const ch = String.fromCodePoint(cp);
    assert.equal(outRe.test(ch), /^\s$/u.test(ch) && cp >= 0x80, `output UNICODE_SPACE_RE U+${cp.toString(16)}`);
  }
});
