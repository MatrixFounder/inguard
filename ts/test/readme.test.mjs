// Task 002-39 (R-15, AC-15.1 to AC-15.7): README table of contents and "How it works" figures.
// `README_UNDER_TEST` (a file path) points the checks at a mutated copy; it is for mutation runs only.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const testDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(testDir, '..', '..');
const readmePath = process.env.README_UNDER_TEST ?? path.join(repoRoot, 'README.md');
const readme = fs.readFileSync(readmePath, 'utf8');
const lines = readme.split('\n');

// Headings `##` and `###` outside fenced blocks, with their GitHub anchors.
function headings(allLines) {
  // GitHub de-duplicates over all heading levels (H1 to H6): a repeat gets -1, -2, and a suffixed
  // anchor that collides with another heading gets the next free number.
  const seen = new Map();
  const out = [];
  let fenced = false;
  for (const line of allLines) {
    if (/^\s*(```|~~~)/.test(line)) {
      fenced = !fenced;
      continue;
    }
    if (fenced) continue;
    const m = /^(#{1,6}) (.+?)\s*$/.exec(line);
    if (m === null) continue;
    const base = m[2]
      .toLowerCase()
      .replace(/[^\p{L}\p{M}\p{N}\p{Pc} -]/gu, '')
      .replace(/ /g, '-');
    let anchor = base;
    while (seen.has(anchor)) {
      seen.set(base, seen.get(base) + 1);
      anchor = `${base}-${seen.get(base)}`;
    }
    seen.set(anchor, 0);
    if (m[1].length === 2 || m[1].length === 3) out.push({ level: m[1].length, title: m[2], anchor });
  }
  return out;
}

// The table of contents: the list under the `**Contents**` line, up to the next heading. An entry may
// continue on indented lines (a long heading).
function tocEntries(allLines) {
  const at = allLines.indexOf('**Contents**');
  assert.notEqual(at, -1, 'README has no **Contents** line');
  const requirements = allLines.findIndex((l) => l.startsWith('Requirements:'));
  assert.ok(requirements !== -1 && requirements < at, 'the table of contents sits after the Requirements line');
  const raw = [];
  let end = allLines.length;
  for (let i = at + 1; i < allLines.length; i += 1) {
    const line = allLines[i];
    if (/^#{1,6} /.test(line)) {
      end = i;
      break;
    }
    if (line.trim() === '') continue;
    if (/^( {2})?- /.test(line)) raw.push(line);
    else if (/^ {4}\S/.test(line) && raw.length > 0) raw[raw.length - 1] += ` ${line.trim()}`;
    else assert.fail(`unexpected line in the table of contents: ${line}`);
  }
  assert.equal(allLines[end], '## How it works', 'How it works follows the table of contents');
  return raw.map((line) => {
    const m = /^( {2})?- \[(.+)\]\(#([^)]+)\)$/.exec(line);
    assert.ok(m !== null, `malformed table of contents entry: ${line}`);
    return { level: m[1] === undefined ? 2 : 3, title: m[2], anchor: m[3] };
  });
}

// The `## How it works` section: from its heading to the next `##` heading.
function howItWorks(allLines) {
  const start = allLines.indexOf('## How it works');
  assert.notEqual(start, -1, 'README has no "## How it works" section');
  let end = allLines.length;
  for (let i = start + 1; i < allLines.length; i += 1) {
    if (/^## /.test(allLines[i])) {
      end = i;
      break;
    }
  }
  return allLines.slice(start, end);
}

// Split the section into mermaid block bodies and the other lines (the captions, legends, explanation lines).
function splitSection(section) {
  const blocks = [];
  const prose = [];
  let cur = null;
  let fenced = false;
  for (const line of section) {
    if (cur === null && /^```mermaid\s*$/.test(line)) {
      cur = [];
      continue;
    }
    if (cur !== null) {
      if (/^```\s*$/.test(line)) {
        blocks.push(cur.join('\n'));
        cur = null;
      } else cur.push(line);
      continue;
    }
    if (/^```/.test(line)) fenced = !fenced;
    if (!fenced) prose.push(line);
  }
  return { blocks, prose };
}

// Real names: runtime exports of the package root, every module-level (column 0) def, class and
// assignment in `python/inguard`, and the vocabulary of the runtime schemas (property names and
// enum values: the actions, the error codes, the policy keys).
async function knownNames() {
  const names = new Set(Object.keys(await import('inguard')));
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name !== '__pycache__') walk(full);
      } else if (entry.name.endsWith('.py')) {
        names.add(entry.name.slice(0, -3));
        const src = fs.readFileSync(full, 'utf8');
        for (const m of src.matchAll(/^(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)/gm)) names.add(m[1]);
        for (const m of src.matchAll(/^([A-Za-z_]\w*)\s*(?::[^=\n]+)?=/gm)) names.add(m[1]);
      }
    }
  };
  walk(path.join(repoRoot, 'python', 'inguard'));
  const schemaDir = path.join(repoRoot, 'schemas');
  const visit = (node) => {
    if (Array.isArray(node)) node.forEach(visit);
    else if (node !== null && typeof node === 'object') {
      for (const [k, v] of Object.entries(node)) {
        if (k === 'properties' && v !== null && typeof v === 'object') Object.keys(v).forEach((p) => names.add(p));
        if (k === 'enum' && Array.isArray(v)) v.filter((e) => typeof e === 'string').forEach((e) => names.add(e));
        visit(v);
      }
    }
  };
  for (const f of fs.readdirSync(schemaDir)) {
    if (f.endsWith('.json')) visit(JSON.parse(fs.readFileSync(path.join(schemaDir, f), 'utf8')));
  }
  return names;
}

// Code-style names of the prose: every `...` span, split into word tokens.
function proseNames(prose) {
  const out = [];
  for (const line of prose) {
    for (const m of line.matchAll(/`([^`]+)`/g)) {
      for (const tok of m[1].split(/[^A-Za-z0-9_]+/)) if (tok !== '') out.push(tok);
    }
  }
  return out;
}

// Code-style names of a mermaid block (node and edge labels, accTitle, accDescr): camelCase and
// snake_case words, and any word written with a call mark `name()`. The settings line and the class
// definitions are skipped.
function blockNames(block) {
  const out = [];
  for (const raw of block.split('\n')) {
    if (/^\s*(%%|classDef\s|class\s|style\s)/.test(raw)) continue;
    const line = raw.replace(/^\s*acc(?:Title|Descr):/, '');
    for (const m of line.matchAll(/\b([a-z]+[A-Z]\w*|[A-Za-z]+_\w+)\b/g)) out.push(m[1]);
    for (const m of line.matchAll(/\b([A-Za-z_]\w*)\(\)/g)) out.push(m[1]);
  }
  return out;
}

test('TC-UNIT-01 (AC-15.1, AC-15.2): the table of contents equals the ## and ### headings', () => {
  const expected = headings(lines);
  const actual = tocEntries(lines);
  assert.ok(expected.length >= 10, 'the README has its headings');
  assert.deepEqual(
    actual.map((e) => [e.level, e.title, e.anchor]),
    expected.map((e) => [e.level, e.title, e.anchor]),
  );
  assert.ok(
    expected.some((e) => e.title === 'How it works'),
    'the How it works section is listed',
  );
});

test('TC-UNIT-01 (AC-15.2): the anchor rule on repeats and punctuation', () => {
  // The two Caf\u00e9 headings differ as strings (precomposed, and e + U+0301) and keep their marks.
  const sample = ['## A: `B_c`', '### Same', '## Same', '```', '## fenced', '```', '### Same', '## Über-x_y', '# Top', '## Top', '## Caf\u00e9', '## Cafe\u0301', '## a', '## a', '## a-1', '## a', '## b-1', '## b', '## b'];
  assert.deepEqual(
    headings(sample).map((h) => h.anchor),
    ['a-b_c', 'same', 'same-1', 'same-2', 'über-x_y', 'top-1', 'caf\u00e9', 'cafe\u0301', 'a', 'a-1', 'a-1-1', 'a-2', 'b-1', 'b', 'b-2'],
  );
});

test('TC-UNIT-02 (AC-15.6): every code-style name of the figures and their lines is a real name', async () => {
  const names = await knownNames();
  const { blocks, prose } = splitSection(howItWorks(lines));
  const used = [...proseNames(prose), ...blocks.flatMap(blockNames)];
  assert.ok(used.length >= 15, `the section uses code-style names (${used.length})`);
  const unknown = [...new Set(used)].filter((n) => !names.has(n));
  assert.deepEqual(unknown, [], `names that are no export of ts/src or python/inguard: ${unknown.join(', ')}`);
});

test('TC-UNIT-02 (AC-15.7): every link of the section points at an existing heading anchor', () => {
  const anchors = new Set(headings(lines).map((h) => h.anchor));
  const { prose } = splitSection(howItWorks(lines));
  const links = [...prose.join('\n').matchAll(/\]\(#([^)]+)\)/g)].map((m) => m[1]);
  assert.ok(links.length >= 10, 'the section links to the README sections');
  assert.deepEqual(
    links.filter((a) => !anchors.has(a)),
    [],
  );
});

test('TC-UNIT-03 (AC-15.3, AC-15.6): two mermaid blocks, each with accTitle and accDescr', () => {
  const { blocks } = splitSection(howItWorks(lines));
  assert.equal(blocks.length, 2);
  for (const [i, block] of blocks.entries()) {
    assert.match(block, /^\s*accTitle:\s*\S/m, `block ${i + 1} has accTitle`);
    assert.match(block, /^\s*accDescr:\s*\S/m, `block ${i + 1} has accDescr`);
  }
  assert.equal(
    lines.filter((l) => /^```mermaid\s*$/.test(l)).length,
    2,
    'the README holds no other mermaid block',
  );
});
