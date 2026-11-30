#!/usr/bin/env node
/**
 * Offline patch for promptfoo 0.126.0 (Task 001-22). Node built-ins only.
 *
 * promptfoo 0.126.0 POSTs a `feature_used "telemetry disabled"` event to r.promptfoo.app even when
 * PROMPTFOO_DISABLE_TELEMETRY=1 (recordTelemetryDisabled -> sendEvent). This script replaces that
 * single call with a no-op comment in each dist file that implements it. It is an explicit CI step
 * (CI installs with --ignore-scripts): `npm ci --prefix eval && npm --prefix eval run patch`.
 *
 * Every file is verified against the exact sha256 of the pristine file (or of the already patched
 * file, which makes the script idempotent). Any other hash, version, or missing file fails hard
 * (exit 1) and nothing is written.
 *
 * Usage: node eval/patch-promptfoo.mjs [--root <path to promptfoo package dir>]
 */
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const VERSION = '0.126.0';
const NEEDLE = 'this.sendEvent("feature_used", { feature: "telemetry disabled" });';
const REPLACEMENT = '/* inguard-offline: telemetry-disabled ping removed */';

/** file (relative to the package dir) -> { original, patched } sha256 */
const FILES = {
  'dist/src/telemetry--8qsKsFv.js': {
    original: '5d0047f9a0c8a1aa9a723b4d4e40aa902e689ce9382a0a0d5a7f001f02721478',
    patched: 'c699d929fe715672b208ea406544667b00057fd3a3d77eec4a571151f5b868ab',
  },
  'dist/src/telemetry-B7F1C8eJ.js': {
    original: 'b7c6130616f8aad40afadeae89848e898c9ab05a1aaf786806467a2564d2eb95',
    patched: '91f2be847a84c438c6d4f98998be3c6c5cf7bce3707f5c0561e96a0938512355',
  },
  'dist/src/telemetry-D1p7h2YP.js': {
    original: 'f301c06df9880b5b7ccf6b03611c34cfd051f97dc13f046d7ee918dabf3d29cb',
    patched: 'f24b216b309afaa9d49deae349bdbf88df75a819c13907a574c9058866bb829d',
  },
  'dist/src/telemetry-Dgr1hvXY.cjs': {
    original: 'd5a9a96a7750b4f3ccc037b8801cdeee2f9699ea6ef6fe75156be55634f5a40b',
    patched: 'ee707da8b69a3257ee9f542e82413ac4ec70f64056e4391743d528c0d31e65c7',
  },
};

const sha = (buf) => createHash('sha256').update(buf).digest('hex');
const fail = (msg) => {
  process.stderr.write(`patch-promptfoo: ${msg}\n`);
  process.exit(1);
};

const argv = process.argv.slice(2);
let root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'node_modules', 'promptfoo');
if (argv[0] === '--root' && argv[1]) root = path.resolve(argv[1]);
else if (argv.length > 0) fail('usage: patch-promptfoo.mjs [--root <promptfoo dir>]');

let pkg;
try {
  pkg = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8'));
} catch {
  fail(`cannot read ${path.join(root, 'package.json')}; run npm ci --prefix eval first`);
}
if (pkg.name !== 'promptfoo' || pkg.version !== VERSION) {
  fail(`expected promptfoo ${VERSION}, found ${pkg.name}@${pkg.version}`);
}

const plan = [];
for (const [rel, h] of Object.entries(FILES)) {
  const file = path.join(root, rel);
  let buf;
  try {
    buf = fs.readFileSync(file);
  } catch {
    fail(`missing file ${rel}`);
  }
  const got = sha(buf);
  if (got === h.patched) {
    plan.push({ rel, file, action: 'already' });
  } else if (got === h.original) {
    const text = buf.toString('utf8');
    if (text.split(NEEDLE).length !== 2) fail(`${rel}: expected exactly one telemetry ping call`);
    const out = Buffer.from(text.replace(NEEDLE, REPLACEMENT), 'utf8');
    if (sha(out) !== h.patched) fail(`${rel}: patched hash mismatch (${sha(out)})`);
    plan.push({ rel, file, action: 'patch', out });
  } else {
    fail(`${rel}: sha256 ${got} matches neither the pristine nor the patched file; refusing to modify`);
  }
}
for (const p of plan) {
  if (p.action === 'patch') {
    // Atomic: write a sibling temp file with the original mode, then rename over the target.
    const tmp = `${p.file}.inguard-tmp-${process.pid}`;
    fs.writeFileSync(tmp, p.out, { mode: fs.statSync(p.file).mode });
    fs.renameSync(tmp, p.file);
  }
  process.stdout.write(`${p.action === 'patch' ? 'patched' : 'already patched'}: ${p.rel}\n`);
}
