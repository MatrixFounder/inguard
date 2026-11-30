/**
 * Emits dual-format package markers and runtime-specific `_pkgRootShim` files
 * into `dist/esm/` and `dist/cjs/` so ESM (`import.meta.url`) and CJS
 * (`__dirname`) builds resolve bundled `schemas/` and `assets/` identically
 * without triggering TS1343. Pass `--clean` to remove stale `dist/` before `tsc`.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(scriptDir, '..', '..');
const distDir = path.join(repoRoot, 'dist');

if (process.argv.includes('--clean')) {
  fs.rmSync(distDir, { recursive: true, force: true });
  process.exit(0);
}

const esmDir = path.join(distDir, 'esm');
const cjsDir = path.join(distDir, 'cjs');
const dtsContent = fs.readFileSync(
  path.join(repoRoot, 'ts', 'src', '_pkgRootShim.d.ts'),
  'utf8',
);

const esmShim = [
  "import path from 'node:path';",
  "import { fileURLToPath } from 'node:url';",
  '',
  'const dir = path.dirname(fileURLToPath(import.meta.url));',
  "const pkgRoot = path.resolve(dir, '..', '..');",
  '',
  'export function getPackageRoot() {',
  '  return pkgRoot;',
  '}',
  '',
].join('\n');

const cjsShim = [
  "'use strict';",
  "const path = require('node:path');",
  '',
  "const pkgRoot = path.resolve(__dirname, '..', '..');",
  '',
  'function getPackageRoot() {',
  '  return pkgRoot;',
  '}',
  '',
  'module.exports = { getPackageRoot };',
  '',
].join('\n');

fs.mkdirSync(esmDir, { recursive: true });
fs.mkdirSync(cjsDir, { recursive: true });

fs.writeFileSync(path.join(esmDir, 'package.json'), '{"type":"module"}\n', 'utf8');
fs.writeFileSync(path.join(cjsDir, 'package.json'), '{"type":"commonjs"}\n', 'utf8');

fs.writeFileSync(path.join(esmDir, '_pkgRootShim.js'), esmShim, 'utf8');
fs.writeFileSync(path.join(cjsDir, '_pkgRootShim.js'), cjsShim, 'utf8');

fs.writeFileSync(path.join(esmDir, '_pkgRootShim.d.ts'), dtsContent, 'utf8');
fs.writeFileSync(path.join(cjsDir, '_pkgRootShim.d.ts'), dtsContent, 'utf8');
