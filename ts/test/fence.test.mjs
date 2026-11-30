import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const CORPUS = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/fence.json'), 'utf8'));

async function loadModules() {
  const esmMod = await import('inguard/fence');
  const cjsMod = require('inguard/fence');
  assert.notStrictEqual(esmMod.fence, cjsMod.fence);
  return [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ];
}

function copyAssetsToTemp() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-fence-assets-'));
  fs.cpSync(path.join(REPO_ROOT, 'assets/templates'), path.join(dir, 'templates'), {
    recursive: true,
  });
  fs.cpSync(path.join(REPO_ROOT, 'assets/rubrics'), path.join(dir, 'rubrics'), {
    recursive: true,
  });
  return dir;
}

test('TC-E2E-01: fence matches corpus/fence.json and verifyAssetPins passes on bundled assets in ESM and CJS', async () => {
  for (const [label, mod] of await loadModules()) {
    assert.doesNotThrow(() => mod.verifyAssetPins(), `${label}: bundled verifyAssetPins`);

    for (const vec of CORPUS.ok_vectors) {
      const res = mod.fence(vec.text, vec.opts);
      assert.strictEqual(res.text, res.user, `${label}:${vec.id} text aliases user`);
      assert.equal(res.nonce, vec.opts.nonce, `${label}:${vec.id} nonce`);
      assert.equal(res.templateId, vec.expected_template_id, `${label}:${vec.id} templateId`);
      assert.equal(
        res.templateSha256,
        vec.expected_template_sha256,
        `${label}:${vec.id} templateSha256`,
      );
      assert.equal(Object.isFrozen(res), true, `${label}:${vec.id} frozen result`);

      // Same nonce bound into both system and user; open & close delimiters wrap untrusted text verbatim
      assert.ok(res.system.includes(res.nonce), `${label}:${vec.id} system carries nonce`);
      assert.ok(res.system.includes(vec.expected_open_line), `${label}:${vec.id} system open`);
      assert.ok(res.system.includes(vec.expected_close_line), `${label}:${vec.id} system close`);
      assert.ok(!res.system.includes('{LABEL}'), `${label}:${vec.id} no residual {LABEL}`);
      assert.ok(!res.system.includes('{NONCE}'), `${label}:${vec.id} no residual {NONCE}`);
      assert.ok(!res.system.includes('{UNTRUSTED_TEXT}'), `${label}:${vec.id} no {UNTRUSTED_TEXT}`);

      const expectedBlock = `${vec.expected_open_line}\n${vec.text}\n${vec.expected_close_line}`;
      assert.ok(res.user.startsWith(expectedBlock), `${label}:${vec.id} user wraps text verbatim`);

      // Reminder after closing delimiter binds active nonce with zero residual placeholders
      const afterClose = res.user.slice(expectedBlock.length);
      assert.ok(afterClose.includes(res.nonce), `${label}:${vec.id} reminder carries nonce`);
      assert.ok(!afterClose.includes('{LABEL}'), `${label}:${vec.id} reminder no {LABEL}`);
      assert.ok(!afterClose.includes('{NONCE}'), `${label}:${vec.id} reminder no {NONCE}`);
      assert.ok(
        !afterClose.includes('{UNTRUSTED_TEXT}'),
        `${label}:${vec.id} reminder no {UNTRUSTED_TEXT}`,
      );
    }

    for (const vec of CORPUS.error_vectors) {
      assert.throws(
        () => mod.fence(vec.text, vec.opts),
        (err) => err instanceof mod.FenceError && err.code === vec.expected_code,
        `${label}:${vec.id} must throw ${vec.expected_code}`,
      );
    }
  }
});

test('TC-UNIT-01: 10,000 generated nonces are 32-hex with zero duplicates (AC-2.1)', async () => {
  const esmMod = await import('inguard/fence');
  const seen = new Set();
  for (let i = 0; i < 10_000; i += 1) {
    const res = esmMod.fence('sample transcript text', { lang: 'ru', label: 'transcript' });
    assert.match(res.nonce, /^[0-9a-f]{32}$/);
    seen.add(res.nonce);
  }
  assert.equal(seen.size, 10_000);
});

test('TC-UNIT-02: RNG collision retries, defensive validation, and exhaustive verifyAssetPins tamper checks (AC-2.2–2.5)', async () => {
  const collideBytes = new Uint8Array(16).fill(0xab);
  const collideHex = 'ab'.repeat(16);
  const freshBytes = new Uint8Array(16).fill(0xcd);
  const freshHex = 'cd'.repeat(16);

  for (const [label, mod] of await loadModules()) {
    // Always-colliding RNG -> exactly 16 attempts before FenceError('nonce_collision')
    let calls16 = 0;
    assert.throws(
      () =>
        mod.fence(`embedded ${collideHex.toUpperCase()} inside`, {
          lang: 'en',
          label: 'transcript',
          rng: () => {
            calls16 += 1;
            return collideBytes;
          },
        }),
      (err) => err instanceof mod.FenceError && err.code === 'nonce_collision',
      `${label}: 16 case-insensitive collisions must throw nonce_collision`,
    );
    assert.equal(calls16, 16, `${label}: must attempt exactly 16 times`);

    // 15 collisions then clean on 16th attempt -> succeeds
    let callsSuccess = 0;
    const ok16 = mod.fence(`embedded ${collideHex} inside`, {
      lang: 'en',
      label: 'transcript',
      rng: () => {
        callsSuccess += 1;
        return callsSuccess < 16 ? collideBytes : freshBytes;
      },
    });
    assert.equal(callsSuccess, 16, `${label}: succeeds on 16th attempt`);
    assert.equal(ok16.nonce, freshHex, label);

    // > 16-byte RNG and sliced Uint8Array.subarray work cleanly
    const backing = new Uint8Array(24).fill(0xef);
    backing[0] = 0x00;
    backing[1] = 0x00;
    const sub = backing.subarray(2, 22); // 20 bytes
    const subRes = mod.fence('hello', { lang: 'en', label: 'transcript', rng: () => sub });
    assert.equal(subRes.nonce, 'ef'.repeat(20), `${label}: subarray RNG offset respected`);

    // Short RNG output (< 16 bytes) -> invalid_nonce
    assert.throws(
      () =>
        mod.fence('hello', {
          lang: 'en',
          label: 'transcript',
          rng: () => new Uint8Array(15),
        }),
      (err) => err instanceof mod.FenceError && err.code === 'invalid_nonce',
      `${label}: < 16 RNG bytes must fail closed`,
    );

    // Caller-supplied colliding nonce fails immediately without invoking RNG
    let rngCalled = false;
    assert.throws(
      () =>
        mod.fence(`has ${collideHex}`, {
          lang: 'en',
          label: 'transcript',
          nonce: collideHex,
          rng: () => {
            rngCalled = true;
            return freshBytes;
          },
        }),
      (err) => err instanceof mod.FenceError && err.code === 'nonce_collision',
      `${label}: caller collision must throw immediately`,
    );
    assert.equal(rngCalled, false, `${label}: caller nonce must not retry RNG`);

    // Defensive type/enum validation
    assert.throws(() => mod.fence(123, { lang: 'en', label: 'transcript' }), TypeError, label);
    assert.throws(() => mod.fence('ok', null), TypeError, label);
    assert.throws(() => mod.fence('ok', []), TypeError, `${label}: array opts rejected`);
    assert.throws(() => mod.fence('ok', { lang: 'fr', label: 'transcript' }), TypeError, label);
    assert.throws(
      () => mod.fence('ok', { lang: 'en', label: 'transcript', mode: 'bad' }),
      TypeError,
      label,
    );

    // Invalid assetsDir overrides
    for (const badDir of ['', 'bad\0path', 123]) {
      assert.throws(
        () => mod.verifyAssetPins(badDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: bad assetsDir ${JSON.stringify(badDir)} must fail`,
      );
    }

    // verifyAssetPins exhaustive tamper checks
    const tmpDir = copyAssetsToTemp();
    try {
      assert.doesNotThrow(() => mod.verifyAssetPins(tmpDir), `${label}: clean copy passes`);

      const tplDir = path.join(tmpDir, 'templates');
      const rubDir = path.join(tmpDir, 'rubrics');
      const tplManifest = path.join(tplDir, 'templates.sha256');
      const rubManifest = path.join(rubDir, 'rubrics.sha256');
      const origTplManifest = fs.readFileSync(tplManifest);
      const origRubManifest = fs.readFileSync(rubManifest);

      // 1. Tampered template file
      const tplPath = path.join(tplDir, 'fence-standard.ru.txt');
      const origTpl = fs.readFileSync(tplPath);
      fs.writeFileSync(tplPath, `${origTpl.toString('utf8')} tampered`);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: tampered template`,
      );
      fs.writeFileSync(tplPath, origTpl);

      // 2. Tampered rubric file
      const rubPath = path.join(rubDir, 'wi63-v1.en.txt');
      const origRub = fs.readFileSync(rubPath);
      fs.writeFileSync(rubPath, `${origRub.toString('utf8')}x`);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: tampered rubric`,
      );
      fs.writeFileSync(rubPath, origRub);

      // 3. Unpinned extra file in templates/ AND in rubrics/
      const rogueTpl = path.join(tplDir, 'rogue.txt');
      fs.writeFileSync(rogueTpl, 'unpinned');
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: unpinned template`,
      );
      fs.unlinkSync(rogueTpl);

      const rogueRub = path.join(rubDir, 'rogue-rubric.txt');
      fs.writeFileSync(rogueRub, 'unpinned');
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: unpinned rubric`,
      );
      fs.unlinkSync(rogueRub);

      // 4. Missing pinned file on disk
      fs.unlinkSync(tplPath);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: missing pinned template`,
      );

      // 5. Missing required asset removed from BOTH disk and manifest
      const prunedLines = origTplManifest
        .toString('utf8')
        .split('\n')
        .filter((l) => !l.includes('fence-standard.ru.txt'))
        .join('\n');
      fs.writeFileSync(tplManifest, prunedLines);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: missing required asset from both disk and manifest`,
      );
      fs.writeFileSync(tplManifest, origTplManifest);

      // 6. Symlink replacing pinned file
      const outside = path.join(tmpDir, 'outside.txt');
      fs.writeFileSync(outside, origTpl);
      fs.symlinkSync(outside, tplPath);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: symlinked template`,
      );
      fs.unlinkSync(tplPath);
      fs.unlinkSync(outside);
      fs.writeFileSync(tplPath, origTpl);

      // 7. Duplicate manifest entries
      const firstLine = origTplManifest.toString('utf8').split('\n')[0];
      fs.writeFileSync(tplManifest, `${origTplManifest.toString('utf8')}${firstLine}\n`);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: duplicate manifest entry`,
      );

      // 8. Empty / blank-only manifest
      fs.writeFileSync(tplManifest, '\n\n');
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: empty manifest`,
      );

      // 9. Binary / invalid UTF-8 corrupted manifest
      fs.writeFileSync(tplManifest, Buffer.from([0xff, 0xfe, 0x00, 0x0a]));
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: binary non-UTF-8 manifest`,
      );

      // 10. Malformed manifest line
      fs.writeFileSync(tplManifest, 'not-a-valid-sha256-line\n');
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: malformed manifest`,
      );

      // 11. Missing manifest file
      fs.unlinkSync(tplManifest);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: missing manifest file`,
      );

      // 12. Symlinked manifest file
      const extManifest = path.join(tmpDir, 'ext.sha256');
      fs.writeFileSync(extManifest, origTplManifest);
      fs.symlinkSync(extManifest, tplManifest);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: symlinked manifest file`,
      );
      fs.unlinkSync(tplManifest);
      fs.unlinkSync(extManifest);
      fs.writeFileSync(tplManifest, origTplManifest);

      // 13. Symlinked templates/ directory
      const realTplDir = path.join(tmpDir, 'templates_real');
      fs.renameSync(tplDir, realTplDir);
      fs.symlinkSync(realTplDir, tplDir);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: symlinked templates directory`,
      );
      fs.unlinkSync(tplDir);
      fs.renameSync(realTplDir, tplDir);
      fs.writeFileSync(rubManifest, origRubManifest);
      assert.doesNotThrow(() => mod.verifyAssetPins(tmpDir), `${label}: restored copy passes`);
    } finally {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  }
});

function sha256Hex(text) {
  return createHash('sha256').update(text, 'utf8').digest('hex');
}

/** Copies dist/<kind> and assets/ into a throwaway package root so fence() reads a tamperable copy. */
async function loadFenceFromCopy(kind) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-fence-pkg-'));
  fs.cpSync(path.join(REPO_ROOT, 'dist', kind), path.join(root, 'dist', kind), { recursive: true });
  const assets = path.join(root, 'assets');
  fs.mkdirSync(assets);
  fs.cpSync(path.join(REPO_ROOT, 'assets/templates'), path.join(assets, 'templates'), {
    recursive: true,
  });
  fs.cpSync(path.join(REPO_ROOT, 'assets/rubrics'), path.join(assets, 'rubrics'), {
    recursive: true,
  });
  const entry = path.join(root, 'dist', kind, 'fence', 'index.js');
  const mod = kind === 'esm' ? await import(entry) : createRequire(entry)(entry);
  return { root, mod, templates: path.join(assets, 'templates') };
}

test('corpus: expected_system_sha256 / expected_user_sha256 match in ESM and CJS', async () => {
  for (const [label, mod] of await loadModules()) {
    for (const vec of CORPUS.ok_vectors) {
      const res = mod.fence(vec.text, vec.opts);
      assert.equal(sha256Hex(res.system), vec.expected_system_sha256, `${label}:${vec.id} system`);
      assert.equal(sha256Hex(res.user), vec.expected_user_sha256, `${label}:${vec.id} user`);
    }
  }
});

test('fence() re-verifies template pins itself (tampered copy, non-UTF-8, no stale cache)', async () => {
  const isPinError = (mod) => (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch';
  for (const kind of ['esm', 'cjs']) {
    const { root, mod, templates } = await loadFenceFromCopy(kind);
    try {
      const opts = { lang: 'en', label: 'transcript', nonce: 'a'.repeat(32) };
      assert.doesNotThrow(() => mod.fence('hello', opts), `${kind}: clean copy`);

      const tpl = path.join(templates, 'fence-standard.en.txt');
      const orig = fs.readFileSync(tpl);
      fs.writeFileSync(tpl, `${orig.toString('utf8')} tampered`);
      assert.throws(() => mod.fence('hello', opts), isPinError(mod), `${kind}: tampered template`);
      fs.writeFileSync(tpl, orig);
      assert.doesNotThrow(() => mod.fence('hello', opts), `${kind}: restored`);

      // Non-UTF-8 template with a matching (re-pinned) digest must still be rejected
      const bad = Buffer.concat([orig, Buffer.from([0xff, 0xfe, 0x0a])]);
      fs.writeFileSync(tpl, bad);
      const manifest = path.join(templates, 'templates.sha256');
      const origManifest = fs.readFileSync(manifest, 'utf8');
      const digest = createHash('sha256').update(bad).digest('hex');
      fs.writeFileSync(
        manifest,
        origManifest.replace(/^[0-9a-f]{64}(  fence-standard\.en\.txt)$/m, `${digest}$1`),
      );
      assert.throws(() => mod.fence('hello', opts), isPinError(mod), `${kind}: non-UTF-8 template`);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  }
});

test('fence nonce null generates; verifyAssetPins ignores dot-files; lone CR in manifest rejected', async () => {
  for (const [label, mod] of await loadModules()) {
    const res = mod.fence('hello', { lang: 'en', label: 'transcript', nonce: null });
    assert.match(res.nonce, /^[0-9a-f]{32}$/, `${label}: nonce null generates`);

    const tmpDir = copyAssetsToTemp();
    try {
      fs.writeFileSync(path.join(tmpDir, 'templates', '.DS_Store'), 'junk');
      fs.writeFileSync(path.join(tmpDir, 'rubrics', '.hidden'), 'junk');
      assert.doesNotThrow(() => mod.verifyAssetPins(tmpDir), `${label}: dot-files ignored`);

      const manifest = path.join(tmpDir, 'templates', 'templates.sha256');
      const text = fs.readFileSync(manifest, 'utf8').replace(/\n$/, '');
      fs.writeFileSync(manifest, `${text}\r`);
      assert.throws(
        () => mod.verifyAssetPins(tmpDir),
        (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch',
        `${label}: lone CR rejected`,
      );
    } finally {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  }
});
