import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const testDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(testDir, '..', '..');

function read(...segments) {
  return fs.readFileSync(path.join(repoRoot, ...segments), 'utf8');
}

function only(label, text, pattern) {
  const matches = [...text.matchAll(pattern)];
  assert.equal(matches.length, 1, `${label}: expected exactly one match, got ${matches.length}`);
  return matches[0][1];
}

// The text of the [project] table: from its header line to the next table header (or the end).
function projectTable(toml) {
  const headers = [...toml.matchAll(/^\[[^\n]*\]\s*$/gm)];
  const at = headers.findIndex((h) => /^\[project\]\s*$/.test(h[0]));
  assert.notEqual(at, -1, 'pyproject.toml has no [project] table');
  const start = headers[at].index + headers[at][0].length;
  const end = at + 1 < headers.length ? headers[at + 1].index : toml.length;
  return toml.slice(start, end);
}

test('TC-UNIT-01 (AC-14.1): three manifests and both constants carry one version', () => {
  const pkg = JSON.parse(read('package.json'));
  const lock = JSON.parse(read('package-lock.json'));
  const values = {
    'package.json version': pkg.version,
    'package-lock.json version': lock.version,
    'package-lock.json packages[""].version': lock.packages[''].version,
    'pyproject.toml [project] version': only(
      'pyproject.toml [project]',
      projectTable(read('pyproject.toml')),
      /^version\s*=\s*"([^"]+)"\s*$/gm,
    ),
    'ts/src/index.ts PACKAGE_VERSION': only(
      'ts/src/index.ts',
      read('ts', 'src', 'index.ts'),
      /^export const PACKAGE_VERSION = '([^']+)' as const;\s*$/gm,
    ),
    'python/inguard/__init__.py PACKAGE_VERSION': only(
      '__init__.py',
      read('python', 'inguard', '__init__.py'),
      /^PACKAGE_VERSION = "([^"]+)"\s*$/gm,
    ),
  };

  assert.equal(Object.keys(values).length, 6);
  for (const [label, value] of Object.entries(values)) {
    assert.equal(value, pkg.version, `${label} is ${value}, differs from package.json (${pkg.version})`);
  }
});
