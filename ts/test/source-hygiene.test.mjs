/**
 * Repository-wide source hygiene: no raw invisible, bidi-control or format characters in
 * source, tests, corpora, scripts or docs (Trojan-Source class, CVE-2021-42574).
 *
 * Test data that must exercise such characters writes them as `\uXXXX` escapes. The only
 * exemption is corpus/smoke_dataset.jsonl, a byte-identical copy of the research probe dataset.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

// U+00AD, U+200B–U+200F, U+202A–U+202E, U+2060, U+2066–U+2069, U+FEFF.
const FORBIDDEN = /[\u00AD\u200B-\u200F\u202A-\u202E\u2060\u2066-\u2069\uFEFF]/u;

const ROOTS = ['ts', 'python', 'corpus', 'schemas', 'assets', 'scripts', 'docker', 'eval', 'docs', '.github'];
const ROOT_FILES = ['README.md', 'package.json', 'pyproject.toml'];
const SKIP_DIRS = new Set(['node_modules', '__pycache__', '.pytest_cache', 'dist']);
const SKIP_FILES = new Set([path.join('corpus', 'smoke_dataset.jsonl')]);
const TEXT_EXT = /\.(?:ts|mts|cts|js|mjs|cjs|py|json|jsonl|ya?ml|md|txt|sh|toml|lock|sha256)$|Dockerfile$/;

function* walk(dir) {
  if (!fs.existsSync(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (!SKIP_DIRS.has(entry.name)) yield* walk(path.join(dir, entry.name));
    } else if (entry.isFile() && TEXT_EXT.test(entry.name)) {
      yield path.join(dir, entry.name);
    }
  }
}

test('no raw invisible, bidi-control or format characters in repository text files', () => {
  const offenders = [];
  const files = [
    ...ROOTS.flatMap((r) => [...walk(path.join(REPO, r))]),
    ...ROOT_FILES.map((f) => path.join(REPO, f)).filter((f) => fs.existsSync(f)),
  ];
  assert.ok(files.length > 50, `expected to scan the repository, scanned ${files.length} files`);
  for (const file of files) {
    const rel = path.relative(REPO, file);
    if (SKIP_FILES.has(rel)) continue;
    const lines = fs.readFileSync(file, 'utf8').split('\n');
    lines.forEach((line, i) => {
      const m = FORBIDDEN.exec(line);
      if (m) {
        const cp = m[0].codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
        offenders.push(`${rel}:${i + 1} U+${cp}`);
      }
    });
  }
  assert.deepEqual(offenders, [], `raw invisible/bidi characters found:\n${offenders.join('\n')}`);
});
