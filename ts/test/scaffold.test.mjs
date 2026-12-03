import assert from 'node:assert/strict';
import childProcess from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';

const testDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = fs.realpathSync(path.resolve(testDir, '..', '..'));
const require = createRequire(import.meta.url);

test('TC-E2E-01: dual ESM and CJS builds resolve distinct entrypoints and identical root', async () => {
  const esmEntry = fs.realpathSync(fileURLToPath(import.meta.resolve('inguard')));
  const cjsEntry = fs.realpathSync(require.resolve('inguard'));

  assert.equal(esmEntry, path.join(repoRoot, 'dist', 'esm', 'index.js'));
  assert.equal(cjsEntry, path.join(repoRoot, 'dist', 'cjs', 'index.js'));
  assert.equal(
    JSON.parse(fs.readFileSync(path.join(repoRoot, 'dist', 'esm', 'package.json'), 'utf8')).type,
    'module',
  );
  assert.equal(
    JSON.parse(fs.readFileSync(path.join(repoRoot, 'dist', 'cjs', 'package.json'), 'utf8')).type,
    'commonjs',
  );
  assert.equal(fs.existsSync(path.join(repoRoot, 'dist', 'esm', '_pkgRootShim.d.ts')), true);
  assert.equal(fs.existsSync(path.join(repoRoot, 'dist', 'cjs', '_pkgRootShim.d.ts')), true);

  const esmMod = await import('inguard');
  const cjsMod = require('inguard');

  assert.notStrictEqual(esmMod.getPackageRoot, cjsMod.getPackageRoot);
  assert.equal(esmMod.PACKAGE_NAME, 'inguard');
  assert.equal(cjsMod.PACKAGE_NAME, 'inguard');
  assert.equal(esmMod.PACKAGE_VERSION, '0.2.0');
  assert.equal(cjsMod.PACKAGE_VERSION, '0.2.0');
  assert.equal(fs.realpathSync(esmMod.getPackageRoot()), repoRoot);
  assert.equal(fs.realpathSync(cjsMod.getPackageRoot()), repoRoot);
});

test('TC-UNIT-01: resolvePackagePath validates directories, children, prefix edge, and escapes', async () => {
  const esmMod = await import('inguard');
  const cjsMod = require('inguard');

  for (const mod of [esmMod, cjsMod]) {
    for (const dir of ['schemas', 'assets']) {
      const resolved = mod.resolvePackagePath(dir);
      assert.equal(resolved, path.join(repoRoot, dir));
      assert.equal(fs.statSync(resolved).isDirectory(), true);
      assert.equal(
        mod.resolvePackagePath(dir, '.gitkeep'),
        path.join(repoRoot, dir, '.gitkeep'),
      );
    }
    // Valid filename starting with '..' must not be rejected as traversal
    assert.equal(
      mod.resolvePackagePath('schemas', '..notes.json'),
      path.join(repoRoot, 'schemas', '..notes.json'),
    );
    // Traversal, absolute path, null byte, and unsupported dir must fail closed
    assert.throws(() => mod.resolvePackagePath('schemas', '..', 'package.json'), /escapes/);
    assert.throws(() => mod.resolvePackagePath('schemas', '/etc/passwd'), /escapes/);
    assert.throws(() => mod.resolvePackagePath('schemas', 'a\0b'), /Null byte/);
    assert.throws(() => mod.resolvePackagePath('invalid'), /Unsupported/);
  }
});

test('TC-UNIT-01 (symlink): resolvePackagePath blocks symlink escaping resource dir (temp copy)', () => {
  // Operate on a temp copy of dist/esm + schemas so the shipped schemas/ dir is never touched.
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-pkg-'));
  const outsideTarget = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-escape-'));
  const before = fs.readdirSync(path.join(repoRoot, 'schemas')).sort();
  try {
    fs.cpSync(path.join(repoRoot, 'dist', 'esm'), path.join(tmpRoot, 'dist', 'esm'), {
      recursive: true,
    });
    fs.cpSync(path.join(repoRoot, 'schemas'), path.join(tmpRoot, 'schemas'), { recursive: true });
    fs.symlinkSync(outsideTarget, path.join(tmpRoot, 'schemas', 'escape-link'), 'dir');
    const out = childProcess.spawnSync(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        `import { resolvePackagePath } from ${JSON.stringify(
          pathToFileURL(path.join(tmpRoot, 'dist', 'esm', '_pkgRoot.js')).href,
        )};
        try { resolvePackagePath('schemas', 'escape-link', 'secret.json'); console.log('NO_THROW'); }
        catch (e) { console.log(String(e.message)); }`,
      ],
      { encoding: 'utf8' },
    );
    assert.match(out.stdout, /escapes/);
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
    fs.rmSync(outsideTarget, { recursive: true, force: true });
  }
  assert.deepEqual(fs.readdirSync(path.join(repoRoot, 'schemas')).sort(), before);
});

const RELATIVE_SPEC =
  /(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+|\brequire\s*\(\s*)(['"])(\.{1,2}(?:\/[^'"]*)?)\1/g;

function findExtensionlessRelativeImports(source) {
  const bad = [];
  for (const m of source.matchAll(RELATIVE_SPEC)) {
    const spec = m[2];
    if (!/\.(?:js|json|mjs|cjs)$/.test(spec)) {
      bad.push(spec);
    }
  }
  return bad;
}

function walkFiles(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(full, out);
    } else {
      out.push(full);
    }
  }
  return out;
}

test('fix-13: scanner flags extensionless relative specifiers (self-check)', () => {
  assert.deepEqual(findExtensionlessRelativeImports("import a from './x';"), ['./x']);
  assert.deepEqual(findExtensionlessRelativeImports("export * from '../y/index';"), ['../y/index']);
  assert.deepEqual(findExtensionlessRelativeImports("const m = await import('./z');"), ['./z']);
  assert.deepEqual(findExtensionlessRelativeImports("import a from './x.js'; import 'node:fs';"), []);
});

test('fix-13: dist/esm has no relative import/export without a .js extension', () => {
  const offenders = [];
  for (const file of walkFiles(path.join(repoRoot, 'dist', 'esm'))) {
    if (!/\.(?:js|d\.ts)$/.test(file)) {
      continue;
    }
    for (const spec of findExtensionlessRelativeImports(fs.readFileSync(file, 'utf8'))) {
      offenders.push(`${path.relative(repoRoot, file)}: ${spec}`);
    }
  }
  assert.deepEqual(offenders, []);
});

test('fix-11: dist has no source maps and the npm package ships none', () => {
  const maps = walkFiles(path.join(repoRoot, 'dist')).filter((f) => f.endsWith('.map'));
  assert.deepEqual(maps, []);
  // Pack a temp copy whose package.json has no `scripts`: npm 10 (bundled with Node 22) runs
  // `prepare` on `npm pack --dry-run` even with --ignore-scripts, and `prepare` rebuilds (and first
  // deletes) the repo's dist/ while concurrent test files import it.
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-pack-'));
  let out;
  try {
    const pkg = JSON.parse(fs.readFileSync(path.join(repoRoot, 'package.json'), 'utf8'));
    delete pkg.scripts;
    fs.writeFileSync(path.join(tmp, 'package.json'), JSON.stringify(pkg, null, 2));
    for (const d of ['dist', 'schemas', 'assets']) {
      fs.cpSync(path.join(repoRoot, d), path.join(tmp, d), { recursive: true });
    }
    out = childProcess.spawnSync('npm', ['pack', '--dry-run', '--json', '--ignore-scripts'], {
      cwd: tmp,
      encoding: 'utf8',
    });
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  assert.equal(out.status, 0, out.stderr);
  const files = JSON.parse(out.stdout)[0].files.map((f) => f.path);
  assert.deepEqual(files.filter((f) => f.endsWith('.map')), []);
  assert.ok(files.includes('dist/esm/index.js'));
  assert.ok(files.includes('dist/cjs/index.js'));
});

test('fix-11: package.json pins @types/node exactly and exports ./package.json', () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(repoRoot, 'package.json'), 'utf8'));
  const installed = JSON.parse(
    fs.readFileSync(path.join(repoRoot, 'node_modules', '@types', 'node', 'package.json'), 'utf8'),
  ).version;
  assert.equal(pkg.devDependencies['@types/node'], installed);
  assert.match(pkg.devDependencies['@types/node'], /^\d+\.\d+\.\d+$/);
  assert.equal(pkg.exports['./package.json'], './package.json');
  assert.equal(require('inguard/package.json').name, 'inguard');
});

test('fix-9: test runner wrapper fails when zero tests run', () => {
  const wrapper = path.join(repoRoot, 'ts', 'scripts', 'run-tests.mjs');
  const env = { ...process.env };
  delete env.NODE_TEST_CONTEXT;
  const emptyDir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-notests-'));
  const okDir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-onetest-'));
  const wrongGlobDir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-wrongglob-'));
  try {
    fs.writeFileSync(
      path.join(okDir, 'a.test.mjs'),
      "import test from 'node:test'; test('x', () => {});\n",
    );
    fs.writeFileSync(
      path.join(wrongGlobDir, 'a.test.js'),
      "import test from 'node:test'; test('x', () => {});\n",
    );
    const run = (dir) =>
      childProcess.spawnSync(process.execPath, [wrapper, dir], { encoding: 'utf8', env });
    assert.notEqual(run(emptyDir).status, 0, 'empty dir must fail');
    assert.notEqual(run(wrongGlobDir).status, 0, '*.test.js only must fail');
    assert.equal(run(okDir).status, 0, 'one passing test must pass');
    const failDir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-failtest-'));
    fs.writeFileSync(
      path.join(failDir, 'a.test.mjs'),
      "import test from 'node:test'; test('x', () => { throw new Error('boom'); });\n",
    );
    assert.notEqual(run(failDir).status, 0, 'failing test must fail');
    fs.rmSync(failDir, { recursive: true, force: true });
  } finally {
    for (const d of [emptyDir, okDir, wrongGlobDir]) {
      fs.rmSync(d, { recursive: true, force: true });
    }
  }
  const pkg = JSON.parse(fs.readFileSync(path.join(repoRoot, 'package.json'), 'utf8'));
  assert.match(pkg.scripts.test, /ts\/scripts\/run-tests\.mjs/);
});
