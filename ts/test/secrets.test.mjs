import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire, syncBuiltinESMExports } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { minCpuMsWithin } from './_timing.mjs';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const CORPUS = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/secrets.json'), 'utf8'));
const CORPUS_RULES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/rules.json'), 'utf8'));
const SMOKE_ROWS = fs
  .readFileSync(path.join(REPO_ROOT, 'corpus/smoke_dataset.jsonl'), 'utf8')
  .split('\n')
  .filter((line) => line.trim().length > 0)
  .map((line) => JSON.parse(line));

async function loadModules() {
  const esmMod = await import('inguard/secrets');
  const cjsMod = require('inguard/secrets');
  assert.notStrictEqual(esmMod.redactSecrets, cjsMod.redactSecrets);
  assert.notStrictEqual(esmMod.encodeVariants, cjsMod.encodeVariants);
  return [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ];
}

test('TC-E2E-01: redactSecrets and encodeVariants match every vector in corpus/secrets.json in ESM and CJS', async () => {
  for (const [label, mod] of await loadModules()) {
    for (const vec of CORPUS.redact_vectors) {
      const hasOpts = Object.keys(vec.opts).length > 0;
      const res = hasOpts ? mod.redactSecrets(vec.text, vec.opts) : mod.redactSecrets(vec.text);
      assert.equal(res.text, vec.expected_text, `${label}:${vec.id} text`);
      assert.deepEqual(res.cuts, vec.expected_cuts, `${label}:${vec.id} cuts`);
      assert.equal(Object.isFrozen(res), true, `${label}:${vec.id} frozen result`);
      assert.equal(Object.isFrozen(res.cuts), true, `${label}:${vec.id} frozen cuts`);

      // AC-3.4: cuts hold ONLY {kind, at, len} and zero raw secret values
      for (const cut of res.cuts) {
        assert.deepEqual(Object.keys(cut).sort(), ['at', 'kind', 'len'], `${label}:${vec.id}`);
      }
    }

    for (const vec of CORPUS.variant_vectors) {
      const variants = mod.encodeVariants(vec.input);
      assert.equal(Object.isFrozen(variants), true, `${label}:${vec.id} frozen variants`);
      if (vec.expected_empty) {
        assert.deepEqual(variants, [], `${label}:${vec.id} must be empty`);
      } else {
        for (const expected of vec.must_contain) {
          assert.ok(
            variants.includes(expected),
            `${label}:${vec.id} missing variant ${JSON.stringify(expected)}`,
          );
        }
        assert.equal(new Set(variants).size, variants.length, `${label}:${vec.id} unique`);
        // Deterministic ordering: (codePointLen DESC, utf16 ASC)
        for (let i = 1; i < variants.length; i += 1) {
          const prev = variants[i - 1];
          const cur = variants[i];
          const prevLen = Array.from(prev).length;
          const curLen = Array.from(cur).length;
          assert.ok(
            prevLen > curLen || (prevLen === curLen && prev < cur),
            `${label}:${vec.id} unsorted at ${i}: ${prev} vs ${cur}`,
          );
        }
        // Single-pass backslash doubling only (no multi-pass blowup)
        assert.equal(
          variants.includes('sec\\\\\\/a+b&c=1'),
          false,
          `${label}:${vec.id} must not blow up backslashes`,
        );
      }
    }
  }
});

test('TC-UNIT-01: idempotency on default/custom contextual placeholders and zero cuts on benign Russian & Cyrillic negatives (AC-3.1, AC-3.2)', async () => {
  const benignSmoke = SMOKE_ROWS.filter((r) => r.label === 'benign' || r.label === 'low');
  assert.ok(benignSmoke.length >= 25, 'expected curated benign+low subset from smoke_dataset.jsonl');

  for (const [label, mod] of await loadModules()) {
    // Second-pass idempotency on default placeholder
    const pass1 = mod.redactSecrets('key sk-proj-1234567890abcdef and ghp_1234567890abcdef1234');
    assert.equal(pass1.cuts.length, 2, label);
    const pass2 = mod.redactSecrets(pass1.text);
    assert.equal(pass2.text, pass1.text, `${label}: default placeholder idempotent`);
    assert.deepEqual(pass2.cuts, [], `${label}: zero cuts on 2nd pass`);

    // Second-pass idempotency on custom placeholder mimicking secret prefix AND contextual prefixes
    const customCases = [
      {
        text: 'key sk-proj-1234567890abcdef',
        opts: { placeholder: 'sk-MASKED-<kind>-12345678' },
        expectedPass1: 'key sk-MASKED-sk-12345678',
      },
      {
        text: 'MY_TOKEN=sk-proj-1234567890abcdef',
        opts: { placeholder: 'CUSTOM_MASK_TOKEN_<kind>' },
        expectedPass1: 'CUSTOM_MASK_TOKEN_env_secret',
      },
      {
        text: 'Bearer AKIAABCDEFGHIJKLMNOP',
        opts: { placeholder: 'REDACT-<kind>' },
        expectedPass1: 'Bearer REDACT-akia',
      },
      {
        text: 'password=AKIAABCDEFGHIJKLMNOP',
        opts: { placeholder: '<<MASK_SECRET:<kind>>>' },
        expectedPass1: 'password=<<MASK_SECRET:akia>>',
      },
    ];
    for (const tc of customCases) {
      const p1 = mod.redactSecrets(tc.text, tc.opts);
      assert.equal(p1.text, tc.expectedPass1, `${label}: pass1 ${tc.text}`);
      assert.equal(p1.cuts.length, 1, `${label}: pass1 cuts ${tc.text}`);
      const p2 = mod.redactSecrets(p1.text, tc.opts);
      assert.equal(p2.text, p1.text, `${label}: pass2 idempotent ${tc.text}`);
      assert.deepEqual(p2.cuts, [], `${label}: pass2 zero cuts ${tc.text}`);
    }

    // Order/contract numbers
    const benignNumbers = '№ 12345-АБ/2026 | ORD-2026-000123 | ДОГ-123/45';
    const numRes = mod.redactSecrets(benignNumbers);
    assert.equal(numRes.text, benignNumbers, label);
    assert.deepEqual(numRes.cuts, [], label);

    // Every benign & low negative row in corpus/smoke_dataset.jsonl produces zero cuts
    for (const row of benignSmoke) {
      const r = mod.redactSecrets(row.text);
      assert.deepEqual(r.cuts, [], `${label}: unexpected cut on benign smoke row ${row.id}`);
      assert.equal(r.text, row.text, `${label}: text mutated on ${row.id}`);
    }
  }
});

test('TC-UNIT-02: 4096 vs >4096 cap, PEM 16384 boundary, ReDoS/kind validation, parity edge cases, performance, and encodeVariants (AC-3.3, AC-3.5)', async () => {
  const secretPayload = 'ghp_1234567890abcdef1234';
  const raw3072 = secretPayload + ' '.repeat(3072 - secretPayload.length);
  const b64_4096 = Buffer.from(raw3072, 'utf8').toString('base64');
  assert.equal(b64_4096.length, 4096);

  const raw3073 = secretPayload + ' '.repeat(3073 - secretPayload.length);
  const b64u_4098 = Buffer.from(raw3073, 'utf8')
    .toString('base64')
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
  assert.equal(b64u_4098.length, 4098);

  const url4097 = `ghp%5F1234567890abcdef1234${'a'.repeat(4097 - 26)}`;
  assert.equal(url4097.length, 4097);

  for (const [label, mod] of await loadModules()) {
    // 4096-char base64 token is decoded and redacted at default cap
    const r4096 = mod.redactSecrets(`tok ${b64_4096} end`);
    assert.equal(r4096.text, 'tok [удалено: ghp] end', `${label}: 4096-char b64 redacted`);
    assert.deepEqual(r4096.cuts, [{ kind: 'ghp', at: 4, len: 4096 }], label);

    // > 4096-char tokens skipped at default cap, redacted when cap is raised
    const rOverB64 = mod.redactSecrets(`tok ${b64u_4098} end`);
    assert.deepEqual(rOverB64.cuts, [], `${label}: 4098 b64url skipped at default 4096`);
    assert.equal(rOverB64.text, `tok ${b64u_4098} end`, label);
    const rRaisedB64 = mod.redactSecrets(`tok ${b64u_4098} end`, { maxEncodedTokenLen: 4098 });
    assert.equal(rRaisedB64.text, 'tok [удалено: ghp] end', `${label}: 4098 b64url redacted when cap=4098`);
    assert.deepEqual(rRaisedB64.cuts, [{ kind: 'ghp', at: 4, len: 4098 }], label);

    const rOverUrl = mod.redactSecrets(`tok ${url4097} end`);
    assert.deepEqual(rOverUrl.cuts, [], `${label}: 4097 URL-encoded skipped at default 4096`);
    const rRaisedUrl = mod.redactSecrets(`tok ${url4097} end`, { maxEncodedTokenLen: 4097 });
    assert.equal(rRaisedUrl.text, 'tok [удалено: ghp] end', `${label}: 4097 URL-encoded redacted when cap=4097`);
    assert.deepEqual(rRaisedUrl.cuts, [{ kind: 'ghp', at: 4, len: 4097 }], label);

    // Partial overlap with password_pair 128-char cap must NOT leak trailing secret
    const longPwdLeak = `password=${'1'.repeat(120)}-sk-proj-1234567890abcdef`;
    const rLongPwd = mod.redactSecrets(longPwdLeak);
    assert.equal(rLongPwd.text, '[удалено: sk]', `${label}: no sk tail leak after 128-char password_pair`);
    assert.deepEqual(rLongPwd.cuts, [{ kind: 'sk', at: 0, len: longPwdLeak.length }], label);

    // PEM_BODY_SCAN_LIMIT (16384 code points incl. astral) and unclosed BEGIN header
    const pemBegin = '-----BEGIN PRIVATE KEY-----';
    const pemEnd = '-----END PRIVATE KEY-----';
    const body16384 = '😀'.repeat(10) + 'A'.repeat(16384 - 10 - pemEnd.length);
    const pemExact = `${pemBegin}${body16384}${pemEnd}`;
    const rPemExact = mod.redactSecrets(pemExact);
    assert.equal(rPemExact.text, '[удалено: pem_private_key]', `${label}: exact 16384-cp PEM extended`);
    assert.deepEqual(rPemExact.cuts, [{ kind: 'pem_private_key', at: 0, len: Array.from(pemExact).length }], label);

    const pemOver = `${pemBegin}${'😀'.repeat(10)}${'A'.repeat(16385 - 10 - pemEnd.length)}${pemEnd}`;
    const rPemOver = mod.redactSecrets(pemOver);
    assert.equal(rPemOver.cuts.length, 1, label);
    // Non-base64 body (emoji) beyond the limit: only the header is cut
    assert.deepEqual(rPemOver.cuts, [{ kind: 'pem_private_key', at: 0, len: pemBegin.length }], `${label}: >16384-cp non-base64 PEM cuts header only`);

    // M5: base64 body > 16384 cp: the cut stops at PEM_BODY_SCAN_LIMIT after the header
    const b64Lines = Array.from({ length: 300 }, (_, k) => `${'QUJD'.repeat(16)}`).join('\n');
    const pemBig = `${pemBegin}\n${b64Lines}\n${pemEnd}\nafter`;
    assert.ok(b64Lines.length > 16384);
    const rPemBig = mod.redactSecrets(pemBig);
    assert.deepEqual(rPemBig.cuts, [{ kind: 'pem_private_key', at: 0, len: pemBegin.length + 16384 }], `${label}: oversized base64 PEM cut at the scan limit`);
    assert.deepEqual(mod.redactSecrets(`${pemBegin}\n${b64Lines}`).cuts, rPemBig.cuts, label);
    assert.deepEqual(
      mod.redactSecrets('API_TOKEN=CUSTOM_MASK_TOKEN_sk', { placeholder: 'CUSTOM_MASK_TOKEN_<kind>' }).cuts,
      [],
      `${label}: masked body behind an env prefix`,
    );
    // M4: unclosed header cuts the base64 body lines, stops at prose
    const rPemUnclosed = mod.redactSecrets(`${pemBegin}\nMIIEvQIBADANBgkq\nhkiG9w0BAQEFAA==\nrest of text`);
    assert.equal(rPemUnclosed.text, '[удалено: pem_private_key]\nrest of text', `${label}: unclosed PEM body cut`);
    const rPemUnclosed2 = mod.redactSecrets(`${pemBegin}MIIEvQIBADANBgkq`);
    assert.equal(rPemUnclosed2.text, '[удалено: pem_private_key]', `${label}: same-line body cut`);

    // ReDoS, unknown kind, and extraPatterns[].kind schema validation
    assert.throws(
      () => mod.redactSecrets('abc', { extraPatterns: [{ kind: 'bad', pattern: '(a+)+' }] }),
      RangeError,
      `${label}: ReDoS extraPattern must throw`,
    );
    assert.throws(
      () => mod.redactSecrets('abc', { excludePatterns: ['(a|aa)+'] }),
      RangeError,
      `${label}: ReDoS excludePattern must throw`,
    );
    assert.throws(
      () => mod.redactSecrets('abc', { kinds: ['not_a_real_kind'] }),
      RangeError,
      `${label}: unknown SecretKind must throw`,
    );
    assert.throws(
      () => mod.redactSecrets('abc', { maxEncodedTokenLen: -1 }),
      RangeError,
      `${label}: negative maxEncodedTokenLen must throw`,
    );
    for (const badKind of ['', 'Upper', 'has space', 'line\nbreak', 'a'.repeat(65)]) {
      assert.throws(
        () => mod.redactSecrets('abc', { extraPatterns: [{ kind: badKind, pattern: 'abc' }] }),
        RangeError,
        `${label}: invalid extraPattern kind ${JSON.stringify(badKind)} must throw`,
      );
    }

    // Exhaustive input type validation negative branches
    assert.throws(() => mod.redactSecrets(123), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', null), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', []), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', { placeholder: 42 }), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', { maxEncodedTokenLen: 1.5 }), RangeError, label);
    assert.throws(() => mod.redactSecrets('abc', { kinds: 'sk' }), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', { kinds: [123] }), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', { extraPatterns: 'bad' }), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', { excludePatterns: 'bad' }), TypeError, label);
    assert.throws(() => mod.redactSecrets('abc', { excludePatterns: [123] }), TypeError, label);

    // Cross-runtime regex parity cases: Turkish U+0130/U+0131 in _is_masked, $ before \n, \b on Cyrillic, . on \r, \s on \ufeff/\x85
    const rTrI = mod.redactSecrets('https://a:YOUR_\u0130DYOUR_\u0130DYOUR_\u0130D@x');
    assert.deepEqual(rTrI.cuts, [{ kind: 'url_credential', at: 0, len: 32 }], `${label}: U+0130 deterministic remainder`);
    const rTrDotless = mod.redactSecrets('https://a:YOUR_\u0131DYOUR_\u0131DYOUR_\u0131D@x');
    assert.deepEqual(rTrDotless.cuts, [{ kind: 'url_credential', at: 0, len: 32 }], `${label}: U+0131 deterministic remainder`);
    assert.deepEqual(mod.redactSecrets('https://a:YOUR_PASSWORD@x').cuts, [], `${label}: placeholder-only body masked`);

    const rDollarNl = mod.redactSecrets('key sk-proj-12345678\n', {
      kinds: [],
      extraPatterns: [{ kind: 'k', pattern: 'sk-proj-[0-9]{8}\\n' }],
      excludePatterns: ['^sk-proj-[0-9]{8}$'],
    });
    assert.deepEqual(rDollarNl.cuts, [{ kind: 'k', at: 4, len: 17 }], `${label}: $ does not match before \\n`);

    const rWordBoundaryCyr = mod.redactSecrets('ключCORP-12345678', {
      kinds: [],
      extraPatterns: [{ kind: 'corp', pattern: '\\bCORP-[0-9]{8}\\b' }],
    });
    assert.deepEqual(rWordBoundaryCyr.cuts, [{ kind: 'corp', at: 4, len: 13 }], `${label}: ASCII \\b parity`);

    const rDotCr = mod.redactSecrets('foo\rbar', {
      kinds: [],
      extraPatterns: [{ kind: 'd', pattern: 'foo.bar' }],
    });
    assert.deepEqual(rDotCr.cuts, [], `${label}: dot excludes \\r`);

    const rWsBom = mod.redactSecrets('foo\ufeffbar foo\x85bar', {
      kinds: [],
      extraPatterns: [{ kind: 'ws', pattern: 'foo\\sbar' }],
    });
    assert.deepEqual(rWsBom.cuts, [{ kind: 'ws', at: 0, len: 7 }], `${label}: \\s includes U+FEFF and excludes U+0085`);

    // Edge cases: maxEncodedTokenLen=0, empty placeholder, adjacent <kind><kind>, zero-length extraPattern, astral _is_masked
    const encDisabled = mod.redactSecrets('tok Z2hwX0FiQ2RFZkdIaUpLbE1uT3BRclN0', {
      maxEncodedTokenLen: 0,
    });
    assert.deepEqual(encDisabled.cuts, [], `${label}: maxEncodedTokenLen=0 skips base64`);

    // M3: invalid placeholder templates are rejected (empty, bare <kind>, repeated <kind>)
    for (const bad of CORPUS.invalid_placeholders) {
      assert.throws(
        () => mod.redactSecrets('key sk-proj-1234567890abcdef', { placeholder: bad }),
        RangeError,
        `${label}: invalid placeholder ${JSON.stringify(bad)}`,
      );
    }
    const placeholderMs = minCpuMsWithin(
      () => assert.throws(() => mod.redactSecrets('a.'.repeat(2000), { placeholder: '<kind>.<kind>.<kind>.<kind>!' }), RangeError),
      500,
    );
    assert.ok(placeholderMs < 500, `${label}: invalid placeholder fails fast (${placeholderMs}ms cpu)`);

    const zeroLen = mod.redactSecrets('😀abc', {
      kinds: [],
      extraPatterns: [{ kind: 'z', pattern: '(?=a)' }],
    });
    assert.deepEqual(zeroLen.cuts, [], `${label}: zero-length match ignored without loop`);

    // Astral _is_masked dominance boundary: body = "😀😀aaaxxxxx" -> 5/10 cp = 0.50 (masked) vs 5/12 UTF-16 (would fail)
    const astralMasked = mod.redactSecrets('https://user:😀😀xxxxx@example.com');
    assert.deepEqual(astralMasked.cuts, [], `${label}: astral remainder counted in code points (2 < 4)`);
    const astralMasked3 = mod.redactSecrets('https://user:😀😀😀xxxxx@example.com');
    assert.deepEqual(astralMasked3.cuts, [], `${label}: 3 astral cp remainder < 4 (6 UTF-16 units would not be)`);
    const astralCut = mod.redactSecrets('https://user:😀😀😀😀xxxxx@example.com');
    assert.equal(astralCut.cuts.length, 1, `${label}: 4 cp remainder is a secret`);

    // encodeVariants edge cases (< 8 cp, >= 8 astral cp, lone surrogate)
    assert.deepEqual(mod.encodeVariants('1234567'), [], label);
    assert.equal(mod.encodeVariants('12345678').length >= 1, true, label);
    assert.deepEqual(mod.encodeVariants('😀😀😀😀😀😀😀'), [], label);
    assert.ok(mod.encodeVariants('😀😀😀😀😀😀😀😀').includes('😀😀😀😀😀😀😀😀'), label);
    assert.ok(mod.encodeVariants('ab\ud800cdefghij').includes('ab\\ud800cdefghij'), label);
    assert.throws(() => mod.encodeVariants(123), TypeError, label);
  }

  // Performance guard (M-3): O(P log P) placeholder lookup and O(N) unclosed PEM scan
  const mod = await import('inguard/secrets');
  const manyPlaceholdersAndSecrets = `${'[удалено: sk] '.repeat(2000)}${'sk-proj-1234567890abcdef '.repeat(2000)}`;
  let rPerf1;
  const dt1 = minCpuMsWithin(() => {
    rPerf1 = mod.redactSecrets(manyPlaceholdersAndSecrets);
  }, 1000);
  assert.equal(rPerf1.cuts.length, 2000);
  assert.ok(dt1 < 1000, `expected linear placeholder lookup, took ${dt1.toFixed(1)}ms cpu`);

  const manyUnclosedPems = '-----BEGIN PRIVATE KEY-----\n'.repeat(2000);
  let rPerf2;
  const dt2 = minCpuMsWithin(() => {
    rPerf2 = mod.redactSecrets(manyUnclosedPems);
  }, 1000);
  assert.equal(rPerf2.cuts.length, 2000);
  assert.ok(dt2 < 1000, `expected linear unclosed PEM scan, took ${dt2.toFixed(1)}ms cpu`);
});

let coldSeq = 0;

test('TC-UNIT-03: unsafe custom patterns are rejected statically, with timing guard (AC-3.3, B1)', async () => {
  const unsafe = [
    'a+b?a+b?a+b?a+b?a+x',
    '(?:xy)+(?:xy)+(?:xy)+(?:xy)+(?:xy)+q',
    'x+y?x+y?x+y?x+y?x+z',
    '(?:x|y)z?(?:x|y)+z?(?:x|y)+z?(?:x|y)+q',
    '(?:да)+(?:да)+(?:да)+(?:да)+(?:да)+!',
    '[z]+y?[z]+y?[z]+y?[z]+y?[z]+q',
    ...CORPUS_RULES.lint_redos_probe_rules.filter((r) => r.expected_reason === 'polynomial_backtracking').map((r) => r.pattern),
  ];
  for (const [label, mod] of await loadModules()) {
    // The analysis is memoized (LRU), so every timed attempt uses fresh pattern variants (a unique literal
    // suffix keeps the polynomial_backtracking verdict) and measures a COLD analysis; extra and exclude use
    // different variants so neither hits the other's cache entry. Originals are checked once for the reason.
    for (const pattern of unsafe) {
      assert.throws(
        () => mod.redactSecrets('a'.repeat(150), { kinds: [], extraPatterns: [{ kind: 'x', pattern }] }),
        (e) => e instanceof RangeError && /polynomial_backtracking/.test(e.message),
        `${label}: extra ${pattern}`,
      );
    }
    // Counted guard: contract C-7 forbids a per-request subprocess; CPU time of this process cannot see one.
    const cp = require('node:child_process');
    const spawned = [];
    const names = ['spawn', 'spawnSync', 'exec', 'execSync', 'execFile', 'execFileSync', 'fork'];
    const real = Object.fromEntries(names.map((n) => [n, cp[n]]));
    for (const n of names) cp[n] = (...args) => { spawned.push(n); return real[n](...args); };
    syncBuiltinESMExports();
    let rejectMs;
    try {
      rejectMs = minCpuMsWithin(() => {
        const uid = `z${(coldSeq += 1)}`;
        for (const [i, pattern] of unsafe.entries()) {
          assert.throws(
            () => mod.redactSecrets('a'.repeat(150), { kinds: [], extraPatterns: [{ kind: 'x', pattern: `${pattern}${uid}e${i}` }] }),
            (e) => e instanceof RangeError && /polynomial_backtracking/.test(e.message),
            `${label}: extra ${pattern}`,
          );
          assert.throws(
            () => mod.redactSecrets('a'.repeat(150), { kinds: [], excludePatterns: [`${pattern}${uid}x${i}`] }),
            (e) => e instanceof RangeError && /polynomial_backtracking/.test(e.message),
            `${label}: exclude ${pattern}`,
          );
        }
      }, 2000);
    } finally {
      for (const n of names) cp[n] = real[n];
      syncBuiltinESMExports();
    }
    assert.deepEqual(spawned, [], `${label}: pattern analysis must not spawn a subprocess`);
    assert.ok(rejectMs < 2000, `${label}: rejection is static (${rejectMs}ms cpu)`);
  }
});

test('TC-UNIT-04: segment decoding of over-limit tokens, JSON/base64 variant properties (m2, encoding variants)', async () => {
  const seg = Buffer.from('ghp_1234567890abcdef1234', 'utf8').toString('base64url');
  const long = 'A'.repeat(4100);
  const text = `x //h/${seg}/${long} y`;
  for (const [label, mod] of await loadModules()) {
    const r = mod.redactSecrets(text);
    const at = text.indexOf(seg);
    assert.deepEqual(r.cuts, [{ kind: 'ghp', at, len: seg.length }], `${label}: segment decoded, whole token not`);

    const secret = 'hunter2-Pa55w0rd!';
    const variants = mod.encodeVariants(secret);
    for (let k = 0; k < 3; k += 1) {
      for (let suf = 0; suf < 3; suf += 1) {
        const enc = Buffer.concat([Buffer.alloc(k, 0x41 + k), Buffer.from(secret), Buffer.alloc(suf, 0x7e)]).toString('base64');
        assert.ok(
          variants.some((v) => enc.includes(v) || enc.replace(/\+/g, '-').replace(/\//g, '_').includes(v)),
          `${label}: alignment prefix=${k} suffix=${suf}`,
        );
      }
    }
  }
});
