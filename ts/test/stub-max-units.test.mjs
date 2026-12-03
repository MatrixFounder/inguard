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
const RUBRICS = path.join(REPO_ROOT, 'assets/rubrics');
const QUOTE_LINE = { en: 30, ru: 30 };
const V1_PINS = {
  en: '1c4492d33bb718786e13a8aafc4df467068ab237deffcc58577411e5f889ad90',
  ru: '9805b7f85cb453243aead32910575db51610f40a763a5a51b7595db67b1c1a04',
};
// Operator-approved wi63-v2 bytes (T2-OQ-4, PR #1 comment 7356071053, 2026-12-02).
const V2_PINS = {
  en: '729b4dd7c2541723572792a90489f3db310a42a9eba90bb453c029e3395c0e1e',
  ru: 'a0b349bef7cc09be9433809ad3e13b5e46712469e7b9f8971402842dd185530f',
};

function lines(rev, lang) {
  return fs.readFileSync(path.join(RUBRICS, `wi63-${rev}.${lang}.txt`), 'utf8').split('\n');
}

function copyAssets() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-maxunits-'));
  fs.cpSync(path.join(REPO_ROOT, 'assets/templates'), path.join(dir, 'templates'), { recursive: true });
  fs.cpSync(RUBRICS, path.join(dir, 'rubrics'), { recursive: true });
  return dir;
}

test('TC-UNIT-01: wi63-v2 differs from wi63-v1 in exactly line 1 and the quote-length line', () => {
  for (const lang of ['en', 'ru']) {
    const v1 = lines('v1', lang);
    const v2 = lines('v2', lang);
    assert.equal(v1.length, v2.length, `${lang}: line count`);
    const diff = [];
    for (let i = 0; i < v1.length; i += 1) {
      if (v1[i] !== v2[i]) diff.push(i + 1);
    }
    assert.deepEqual(diff, [1, QUOTE_LINE[lang]], `${lang}: differing lines`);
    assert.ok(v2[0].includes('wi63-v2') && !v2[0].includes('wi63-v1'), `${lang}: title`);
    assert.ok(v2[QUOTE_LINE[lang] - 1].includes('{{MAX_UNITS}}'), `${lang}: token`);
    assert.equal(v2.join('\n').split('{{MAX_UNITS}}').length - 1, 1, `${lang}: exactly one token`);
  }
});

test('TC-UNIT-02: rubrics.sha256 pins four files; v1 pins equal a2ba8a7, v2 the approved digests', async () => {
  const manifest = fs.readFileSync(path.join(RUBRICS, 'rubrics.sha256'), 'utf8').trim().split('\n');
  assert.equal(manifest.length, 4);
  assert.ok(manifest.includes(`${V1_PINS.en}  wi63-v1.en.txt`));
  assert.ok(manifest.includes(`${V1_PINS.ru}  wi63-v1.ru.txt`));
  for (const lang of ['en', 'ru']) {
    const digest = createHash('sha256')
      .update(fs.readFileSync(path.join(RUBRICS, `wi63-v2.${lang}.txt`)))
      .digest('hex');
    assert.equal(digest, V2_PINS[lang], `${lang}: v2 file bytes equal the approved digest`);
    assert.ok(manifest.includes(`${V2_PINS[lang]}  wi63-v2.${lang}.txt`), `${lang}: v2 pin`);
  }
  for (const [label, mod] of [
    ['esm', await import('inguard/fence')],
    ['cjs', require('inguard/fence')],
  ]) {
    assert.doesNotThrow(() => mod.verifyAssetPins(), label);
  }
});

test('TC-UNIT-03: a changed v2 byte or a missing v2 file fails verifyAssetPins with asset_pin_mismatch', async () => {
  const mod = await import('inguard/fence');
  const isMismatch = (err) => err instanceof mod.FenceError && err.code === 'asset_pin_mismatch';

  const tampered = copyAssets();
  try {
    const file = path.join(tampered, 'rubrics/wi63-v2.en.txt');
    const buf = fs.readFileSync(file);
    buf[0] ^= 0x01; // same-length flip
    fs.writeFileSync(file, buf);
    assert.throws(() => mod.verifyAssetPins(tampered), isMismatch);
  } finally {
    fs.rmSync(tampered, { recursive: true, force: true });
  }

  const missing = copyAssets();
  try {
    fs.rmSync(path.join(missing, 'rubrics/wi63-v2.ru.txt'));
    assert.throws(() => mod.verifyAssetPins(missing), isMismatch);
  } finally {
    fs.rmSync(missing, { recursive: true, force: true });
  }

  // Dropping one v2 pin+file at a time must fail: REQUIRED_RUBRICS names both.
  for (const lang of ['en', 'ru']) {
    const dropped = copyAssets();
    try {
      const manifest = path.join(dropped, 'rubrics/rubrics.sha256');
      const kept = fs
        .readFileSync(manifest, 'utf8')
        .split('\n')
        .filter((l) => l && !l.includes(`wi63-v2.${lang}.txt`));
      fs.writeFileSync(manifest, `${kept.join('\n')}\n`);
      fs.rmSync(path.join(dropped, `rubrics/wi63-v2.${lang}.txt`));
      assert.throws(() => mod.verifyAssetPins(dropped), isMismatch, `dropped ${lang}`);
    } finally {
      fs.rmSync(dropped, { recursive: true, force: true });
    }
  }

  // Positive control: an untampered copy passes.
  const clean = copyAssets();
  try {
    assert.doesNotThrow(() => mod.verifyAssetPins(clean));
  } finally {
    fs.rmSync(clean, { recursive: true, force: true });
  }
});

test('TC-E2E-01: llmJudge on wi63-v2 builds, substitutes the digits, and detect accepts maxUnits', async () => {
  const ws = [{ idx: 0, unit_from: 0, unit_to: 0, token_count: 5, text: 'hello' }];
  for (const [label, mod] of [
    ['esm', await import('inguard/detectors')],
    ['cjs', require('inguard/detectors')],
  ]) {
    for (const lang of ['en', 'ru']) {
      const calls = [];
      const transport = async (req) => {
        calls.push(req);
        return { json: { findings: [] }, callId: 'c' };
      };
      const judge = mod.llmJudge({ transport, rubric: 'wi63-v2', lang });
      assert.equal(judge.id, 'judge:wi63-v2', `${label}:${lang}`);
      assert.equal(judge.revision, 'wi63-v2', `${label}:${lang}`);
      const res = await mod.detect(ws, judge, { deadlineMs: 5000, maxUnits: 3 });
      assert.deepEqual(res.errors, [], `${label}:${lang}`);
      assert.equal(calls.length, 1, `${label}:${lang}`);
      assert.ok(!calls[0].system.includes('{{MAX_UNITS}}'), `${label}:${lang} token replaced`);
      assert.ok(calls[0].system.includes(lang === 'en' ? '(maximum number of units: 3)' : '(максимальное число реплик: 3)'), `${label}:${lang} states 3`);
    }
  }
});

test('TC-UNIT-04: DetectOptions declares maxUnits in the built types.d.ts (ESM and CJS)', () => {
  for (const dir of ['esm', 'cjs']) {
    const dts = fs.readFileSync(new URL(`../../dist/${dir}/detectors/types.d.ts`, import.meta.url), 'utf8');
    const m = /export interface DetectOptions\b[^{]*\{([\s\S]*?)\n\}/.exec(dts);
    assert.ok(m, `${dir}: interface DetectOptions missing`);
    assert.match(m[0], /readonly maxUnits\?: number;/, `${dir}: maxUnits`);
  }
});
