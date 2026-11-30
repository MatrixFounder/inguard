import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const PF = path.join(REPO, 'eval', 'node_modules', 'promptfoo');
const SCRIPT = path.join(REPO, 'eval', 'patch-promptfoo.mjs');
const FILES = [
  'dist/src/telemetry--8qsKsFv.js',
  'dist/src/telemetry-B7F1C8eJ.js',
  'dist/src/telemetry-D1p7h2YP.js',
  'dist/src/telemetry-Dgr1hvXY.cjs',
];

const present = fs.existsSync(path.join(PF, 'package.json'));
const skip = present ? false : 'eval/node_modules/promptfoo not installed (npm ci --prefix eval)';
if (!present && process.env.CI) {
  test('promptfoo is installed in CI', () => assert.fail(skip));
}

function copyPkg() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'pf-patch-'));
  fs.copyFileSync(path.join(PF, 'package.json'), path.join(tmp, 'package.json'));
  for (const rel of FILES) {
    fs.mkdirSync(path.dirname(path.join(tmp, rel)), { recursive: true });
    fs.copyFileSync(path.join(PF, rel), path.join(tmp, rel));
  }
  return tmp;
}
const run = (root) => spawnSync(process.execPath, [SCRIPT, '--root', root], { encoding: 'utf8' });
const NEEDLE = 'feature: "telemetry disabled"';
const PING = 'this.sendEvent("feature_used", { feature: "telemetry disabled" });';
const NOOP = '/* inguard-offline: telemetry-disabled ping removed */';
const ORIGINAL = {
  'dist/src/telemetry--8qsKsFv.js': '5d0047f9a0c8a1aa9a723b4d4e40aa902e689ce9382a0a0d5a7f001f02721478',
  'dist/src/telemetry-B7F1C8eJ.js': 'b7c6130616f8aad40afadeae89848e898c9ab05a1aaf786806467a2564d2eb95',
  'dist/src/telemetry-D1p7h2YP.js': 'f301c06df9880b5b7ccf6b03611c34cfd051f97dc13f046d7ee918dabf3d29cb',
  'dist/src/telemetry-Dgr1hvXY.cjs': 'd5a9a96a7750b4f3ccc037b8801cdeee2f9699ea6ef6fe75156be55634f5a40b',
};
const sha = (b) => createHash('sha256').update(b).digest('hex');

test('patch-promptfoo removes the telemetry-disabled ping, idempotently', { skip }, () => {
  // The installed copy is either pristine or already patched; normalise to pristine via the script's own idempotency.
  const tmp = copyPkg();
  try {
    const a = run(tmp);
    assert.equal(a.status, 0, a.stderr);
    for (const rel of FILES) assert.ok(!fs.readFileSync(path.join(tmp, rel), 'utf8').includes(NEEDLE), rel);
    const before = FILES.map((r) => fs.readFileSync(path.join(tmp, r)));
    const b = run(tmp);
    assert.equal(b.status, 0, b.stderr);
    assert.match(b.stdout, /already patched/);
    FILES.forEach((r, i) => assert.deepEqual(fs.readFileSync(path.join(tmp, r)), before[i]));
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test('patch-promptfoo patches a reconstructed pristine tree and leaves no temp files', { skip }, () => {
  const tmp = copyPkg();
  try {
    // Rebuild the pristine bytes (installed copy may already be patched) and check the original hash.
    for (const rel of FILES) {
      const f = path.join(tmp, rel);
      const t = fs.readFileSync(f, 'utf8');
      fs.writeFileSync(f, t.includes(PING) ? t : t.replace(NOOP, PING));
      assert.equal(sha(fs.readFileSync(f)), ORIGINAL[rel], `pristine hash ${rel}`);
    }
    const r = run(tmp);
    assert.equal(r.status, 0, r.stderr);
    assert.equal((r.stdout.match(/^patched:/gm) ?? []).length, FILES.length);
    for (const rel of FILES) {
      const t = fs.readFileSync(path.join(tmp, rel), 'utf8');
      assert.ok(!t.includes(NEEDLE) && t.includes(NOOP), rel);
    }
    assert.deepEqual(fs.readdirSync(path.join(tmp, 'dist', 'src')).filter((n) => n.includes('inguard-tmp')), []);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test('patch-promptfoo refuses tampered files and wrong versions', { skip }, () => {
  const tmp = copyPkg();
  try {
    const f = path.join(tmp, FILES[1]);
    fs.appendFileSync(f, '\n// tampered\n');
    const snapshot = FILES.map((r) => fs.readFileSync(path.join(tmp, r)));
    const r = run(tmp);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /refusing to modify/);
    FILES.forEach((rel, i) => assert.deepEqual(fs.readFileSync(path.join(tmp, rel)), snapshot[i], 'nothing written'));

    const pkgFile = path.join(tmp, 'package.json');
    const pkg = JSON.parse(fs.readFileSync(pkgFile, 'utf8'));
    fs.writeFileSync(pkgFile, JSON.stringify({ ...pkg, version: '0.126.1' }));
    const v = run(tmp);
    assert.notEqual(v.status, 0);
    assert.match(v.stderr, /expected promptfoo 0\.126\.0/);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
