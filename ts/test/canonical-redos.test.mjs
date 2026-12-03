import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const CORPUS = JSON.parse(
  fs.readFileSync(path.join(REPO_ROOT, 'corpus/canonical_hash.json'), 'utf8'),
);

const WB_L = '(?<![А-Яа-яЁёA-Za-z0-9_])';
const WB_R = '(?![А-Яа-яЁёA-Za-z0-9_])';
const GAP = '(?:[ \\t]*\\n[ \\t]*|[ \\t]+)';

const SPECIAL_NUMBERS = {
  NaN: Number.NaN,
  Infinity: Number.POSITIVE_INFINITY,
  '-Infinity': Number.NEGATIVE_INFINITY,
};

function makeNestedArray(depth) {
  let node = 0;
  for (let i = 0; i < depth; i += 1) {
    node = [node];
  }
  return node;
}

async function loadModules() {
  const esmCanonical = await import(new URL('../../dist/esm/_canonical.js', import.meta.url).href);
  const cjsCanonical = require('../../dist/cjs/_canonical.js');
  const esmRedos = await import(new URL('../../dist/esm/_redos.js', import.meta.url).href);
  const cjsRedos = require('../../dist/cjs/_redos.js');

  assert.notStrictEqual(esmCanonical.canonicalJson, cjsCanonical.canonicalJson);
  assert.notStrictEqual(esmRedos.checkRegexSafety, cjsRedos.checkRegexSafety);

  return [
    ['esm', esmCanonical, esmRedos],
    ['cjs', cjsCanonical, cjsRedos],
  ];
}

test('TC-E2E-01: _canonical matches every vector in corpus/canonical_hash.json in ESM and CJS', async () => {
  for (const [label, mod] of await loadModules()) {
    for (const vec of CORPUS.vectors) {
      const actualJson = mod.canonicalJson(vec.input);
      assert.equal(actualJson, vec.expected_canonical, `${label}:${vec.id} canonical JSON`);
      const actualHash = mod.sha256Canonical(vec.input);
      assert.equal(actualHash, vec.expected_sha256, `${label}:${vec.id} sha256Canonical`);
      assert.equal(
        mod.sha256Utf8(actualJson),
        vec.expected_sha256,
        `${label}:${vec.id} sha256Utf8`,
      );
    }

    // Raw UTF-8 check: Cyrillic and emoji must NOT be \uXXXX-escaped
    const ru = mod.canonicalJson({ ключ: 'Привет 😀' });
    assert.equal(ru, '{"ключ":"Привет 😀"}', label);
    assert.ok(!ru.includes('\\u'), `${label}: non-ASCII must remain raw UTF-8`);

    // Non-canonical numbers rejected at root, inside objects, and inside arrays
    for (const key of CORPUS.non_canonical_numbers) {
      const bad = SPECIAL_NUMBERS[key];
      for (const payload of [bad, { x: bad }, [1, bad]]) {
        assert.throws(
          () => mod.canonicalJson(payload),
          (err) => err instanceof mod.CanonicalError && err.code === 'non_canonical_number',
          `${label}: canonicalJson must reject ${key}`,
        );
        assert.throws(
          () => mod.sha256Canonical(payload),
          (err) => err instanceof mod.CanonicalError && err.code === 'non_canonical_number',
          `${label}: sha256Canonical must reject ${key}`,
        );
      }
    }

    // Lone UTF-16 surrogates rejected identically in canonicalJson (values & keys) and sha256Utf8
    for (const lone of ['\uD800', '\uDFFF', 'ok\uD800tail']) {
      assert.throws(() => mod.canonicalJson(lone), TypeError, `${label}: lone surrogate value`);
      assert.throws(
        () => mod.canonicalJson({ [lone]: 1 }),
        TypeError,
        `${label}: lone surrogate key`,
      );
      assert.throws(() => mod.sha256Utf8(lone), TypeError, `${label}: sha256Utf8 lone surrogate`);
    }

    // Depth guard: 256 accepted, 257 rejected
    assert.equal(typeof mod.canonicalJson(makeNestedArray(256)), 'string', `${label}: depth 256`);
    assert.throws(() => mod.canonicalJson(makeNestedArray(257)), TypeError, `${label}: depth 257`);

    // Undefined object properties omitted (JSON.stringify parity); single getter read
    let getterReads = 0;
    const withGetter = {
      get a() {
        getterReads += 1;
        return 42;
      },
      b: undefined,
    };
    assert.equal(mod.canonicalJson(withGetter), '{"a":42}', label);
    assert.equal(getterReads, 1, `${label}: object property should only be read once`);

    // Non-JSON types rejected: bigint, root/array undefined, Date, Map, cyclic object
    assert.throws(
      () => mod.canonicalJson(1n),
      (err) => err instanceof mod.CanonicalError && err.code === 'non_canonical_number',
      `${label}: bigint must throw non_canonical_number`,
    );
    assert.throws(() => mod.canonicalJson(undefined), TypeError, `${label}: root undefined`);
    assert.throws(() => mod.canonicalJson([undefined]), TypeError, `${label}: array undefined`);
    assert.throws(() => mod.canonicalJson(new Date(0)), TypeError, `${label}: Date rejected`);
    assert.throws(() => mod.canonicalJson(new Map()), TypeError, `${label}: Map rejected`);

    const shared = { k: 1 };
    assert.equal(mod.canonicalJson([shared, shared]), '[{"k":1},{"k":1}]', `${label}: acyclic DAG`);

    const cyclic = {};
    cyclic.self = cyclic;
    assert.throws(() => mod.canonicalJson(cyclic), TypeError, `${label}: cyclic object`);
  }
});

test('TC-UNIT-01: astral-plane object key U+10000 precedes U+E000 by UTF-16 code units', async () => {
  for (const [label, mod] of await loadModules()) {
    const obj = { '\uE000': 'pua', '\u{10000}': 'astral' };
    assert.equal(
      mod.canonicalJson(obj),
      '{"\u{10000}":"astral","\uE000":"pua"}',
      `${label}: U+10000 (0xD800) must precede U+E000 (0xE000)`,
    );
  }
});

test('TC-UNIT-02: checkRegexSafety rejects AC-6.4 forbidden constructs, ReDoS bypasses, and enforces bounded LRU', async () => {
  const rejectedCases = [
    ['', undefined, 'empty_pattern'],
    ['a'.repeat(513), undefined, 'pattern_too_long'],
    ['😀'.repeat(513), undefined, 'pattern_too_long'],
    ['\\bбот\\b', { lang: 'ru' }, 'word_boundary_ru'],
    ['\\Bбот', { lang: 'ru' }, 'word_boundary_ru'],
    ['\\p{L}+', undefined, 'unicode_property_escape'],
    ['\\P{L}+', undefined, 'unicode_property_escape'],
    ['[\\p{Nd}]+', undefined, 'unicode_property_escape'],
    ['\\w+', undefined, 'shorthand_char_class'],
    ['\\W+', undefined, 'shorthand_char_class'],
    ['\\d+', undefined, 'shorthand_char_class'],
    ['\\D+', undefined, 'shorthand_char_class'],
    ['[\\w-]+', undefined, 'shorthand_char_class'],
    ['[\\d]+', undefined, 'shorthand_char_class'],
    ['(?i)abc', undefined, 'inline_flags'],
    ['(?m)^abc', undefined, 'inline_flags'],
    ['(?i:abc)', undefined, 'inline_flags'],
    ['(?-i:abc)', undefined, 'inline_flags'],
    ['(a)\\1', undefined, 'backreference'],
    ['(a)(b)\\2', undefined, 'backreference'],
    ['(a)\\k<name>', undefined, 'named_backreference'],
    ['(?P=name)', undefined, 'named_backreference'],
    ['(?<name>abc)', undefined, 'named_capture_group'],
    ['(?P<name>abc)', undefined, 'named_capture_group'],
    ['(?<=a+)b', undefined, 'variable_width_lookbehind'],
    ['(?<!a*)b', undefined, 'variable_width_lookbehind'],
    ['(?<=a?)b', undefined, 'variable_width_lookbehind'],
    ['(?<=a{1,3})b', undefined, 'variable_width_lookbehind'],
    ['(?<=(?:ab)+)c', undefined, 'variable_width_lookbehind'],
    ['(?<=a|bb)c', undefined, 'variable_width_lookbehind'],
    ['(a+)+', undefined, 'nested_quantifier'],
    ['(a*)+', undefined, 'nested_quantifier'],
    ['(a+)*', undefined, 'nested_quantifier'],
    ['(a{1,5})+', undefined, 'nested_quantifier'],
    ['([a-z]+)+', undefined, 'nested_quantifier'],
    ['((a+))+', undefined, 'nested_quantifier'],
    ['(a+){2,}', undefined, 'nested_quantifier'],
    ['(a?)+', undefined, 'nested_quantifier'],
    ['(?:a?b?)+', undefined, 'nested_quantifier'],
    // B-1 regressions: optional atoms inside repeated groups / finite repeats
    ['(a?a)+$', undefined, 'nested_quantifier'],
    ['(a?a?a)+$', undefined, 'nested_quantifier'],
    ['([a-z]?[a-z])+$', undefined, 'nested_quantifier'],
    ['((?:a|b)?a)+$', undefined, 'nested_quantifier'],
    ['(a?){24}a{24}', undefined, 'nested_quantifier'],
    ['(a?){2,24}a{24}', undefined, 'nested_quantifier'],
    // Overlapping alternations + M-1 regressions (Python `\r` in `.`, Unicode `\s`)
    ['(a|aa)+', undefined, 'overlapping_alternation'],
    ['((a|aa))+', undefined, 'overlapping_alternation'],
    ['(?:x|(a|aa))+', undefined, 'overlapping_alternation'],
    ['(a|ab)*', undefined, 'overlapping_alternation'],
    ['(ab|a){2,}', undefined, 'overlapping_alternation'],
    ['([a-z]|[a-c])+', undefined, 'overlapping_alternation'],
    ['(a|.)+', undefined, 'overlapping_alternation'],
    ['^(\\r|.)+x$', undefined, 'overlapping_alternation'],
    ['^(\\s|\u3000)+x$', undefined, 'overlapping_alternation'],
    ['(\\s|\u0085)+', undefined, 'overlapping_alternation'],
    ['(\\S|\u0085)+', undefined, 'overlapping_alternation'],
    // B-2 regressions: `{,n}`, non-portable escapes, unescaped `{`/`}`/`]`, `[\s-a]`, `[]a]`
    ['(a{,3})+$', undefined, 'invalid_syntax'],
    ['(?<=a{,3})b', undefined, 'invalid_syntax'],
    ['a{,999999}', undefined, 'invalid_syntax'],
    ['a{b}', undefined, 'invalid_syntax'],
    ['a]b', undefined, 'invalid_syntax'],
    ['[[a]]', undefined, 'invalid_syntax'],
    ['[]a]', undefined, 'invalid_syntax'],
    ['[^]a]', undefined, 'invalid_syntax'],
    ['[\\s-a]', undefined, 'invalid_syntax'],
    ['\\q', undefined, 'invalid_syntax'],
    ['\\00', undefined, 'invalid_syntax'],
    ['[\\1]', undefined, 'invalid_syntax'],
    ['[\\B]', undefined, 'invalid_syntax'],
    ['\\-', undefined, 'invalid_syntax'],
    ['\\a', undefined, 'non_portable_escape'],
    ['\\z', undefined, 'non_portable_escape'],
    ['\\ud83d\\ude00', undefined, 'non_portable_escape'],
    ['\\u00', undefined, 'invalid_syntax'],
    // M2: static polynomial rule
    ['a*a*a*a*a*a*b', undefined, 'polynomial_backtracking'],
    ['.*.*.*.*.*=', undefined, 'polynomial_backtracking'],
    ['[a-z]*[a-z]*[a-z]*[a-z]*[a-z]*!', undefined, 'polynomial_backtracking'],
    ['a+a+b', undefined, 'polynomial_backtracking'],
    ['a*b?a*c', undefined, 'polynomial_backtracking'],
    ['[a-z]+\\s*[a-z]+x', undefined, 'polynomial_backtracking'],
    ['x.*\\s*y', undefined, 'polynomial_backtracking'],
    // R1: repeats hidden in groups/alternations, absorbable separators, large bounded repeats
    ['(a*)(a*)(a*)(a*)(a*)(a*)b', undefined, 'polynomial_backtracking'],
    ['.*a.*a.*a.*a.*a.*b', undefined, 'polynomial_backtracking'],
    ['a{0,999}a{0,999}a{0,999}a{0,999}a{0,999}b', undefined, 'polynomial_backtracking'],
    ['(?:a*|x)(?:a*|y)(?:a*|z)(?:a*|w)(?:a*|v)!', undefined, 'polynomial_backtracking'],
    ['(?:x|a+)(?:y|a+)(?:z|a+)(?:w|a+)(?:v|a+)!', undefined, 'polynomial_backtracking'],
    ['(?:a+b?)(?:a+b?)(?:a+b?)(?:a+b?)!', undefined, 'polynomial_backtracking'],
    // X1: chains of bounded repeats (product of range sizes > 10^4)
    ['a?'.repeat(14) + 'a'.repeat(14), undefined, 'polynomial_backtracking'],
    ['a?'.repeat(28) + 'a'.repeat(28), undefined, 'polynomial_backtracking'],
    ['a{0,32}'.repeat(6) + 'b', undefined, 'polynomial_backtracking'],
    ['a{1,32}'.repeat(6) + 'b', undefined, 'polynomial_backtracking'],
    ['.{0,32}'.repeat(5) + '=', undefined, 'polynomial_backtracking'],
    ['a{0,30}b?'.repeat(5) + 'x', undefined, 'polynomial_backtracking'],
    ['(?:x|a{0,32})'.repeat(5) + '!', undefined, 'polynomial_backtracking'],
    ['a{1,32}b?a{1,32}b?a{1,32}b?a{1,32}x', undefined, 'polynomial_backtracking'],
    // X2: trailing overlap is not counted, but a required tail after it still rejects
    ['\\S+@\\S+\\.\\S+', undefined, 'polynomial_backtracking'],
    // X3: partially overlapping separators are absorbed
    ['a*[ab]a*[ab]a*[ab]a*[ab]a*[ab]a*c', undefined, 'polynomial_backtracking'],
    ['[a-c]*[a-z][a-c]*[a-z][a-c]*[a-z][a-c]*[a-z][a-c]*!', undefined, 'polynomial_backtracking'],
    ['a+b?a+b?a+b?a+b?a+x', undefined, 'polynomial_backtracking'],
    ['(?:xy)+(?:xy)+(?:xy)+(?:xy)+(?:xy)+q', undefined, 'polynomial_backtracking'],
    ['(?:x|y)z?(?:x|y)+z?(?:x|y)+z?(?:x|y)+q', undefined, 'polynomial_backtracking'],
    ['(?:да)+(?:да)+(?:да)+(?:да)+(?:да)+!', undefined, 'polynomial_backtracking'],
    ['\\Afoo\\Z', undefined, 'non_portable_escape'],
    ['a{1001}', undefined, 'quantifier_too_large'],
    ['a+??', undefined, 'invalid_syntax'],
    ['a+{2}', undefined, 'invalid_syntax'],
    ['[unterminated', undefined, 'invalid_syntax'],
    ['(unclosed', undefined, 'invalid_syntax'],
    ['trailing\\', undefined, 'invalid_syntax'],
  ];

  const acceptedCases = [
    ['a'.repeat(512), undefined],
    ['😀'.repeat(512), undefined],
    ['\\\\bбот', { lang: 'ru' }], // escaped backslash + literal b, NOT word boundary
    ['\\bhello\\b', { lang: 'en' }],
    ['(?<![А-Яа-яЁёA-Za-z0-9_])бот', { lang: 'ru' }],
    ['(?<=abc)d', undefined],
    ['(?<=ab|cd)e', undefined],
    ['(?<=a{3})b', undefined],
    ['(a+)?', undefined],
    ['(a?)?', undefined],
    ['(a|aa)?', undefined],
    ['(?:a{2})+', undefined],
    ['(a|b)+', undefined],
    ['(foo|bar)+', undefined],
    ['(foo|faz)+', undefined],
    ['(a|[^a])+', undefined],
    ['[a\\-z]+', undefined],
    ['[😀-🙏]+', undefined],
    ['\\u0041', undefined],
    // R2: exact JS \\s / \\S sets must not overlap
    ['Bearer\\s+\\S+', undefined],
    ['token\\s*[:=]\\s*\\S+', undefined],
    ['\\S+\\s+\\S+', undefined],
    ['[A-Za-z0-9_]+\\s*=\\s*\\S+', undefined],
    ['a{3}a{3}a{40}b', undefined],
    // X1/X2 realistic accepts
    ['a?a?a?a?a?aaaaa', undefined],
    ['a{0,5}a{0,5}b', undefined],
    ['.*secret.*', undefined],
    ['^.*password.*$', undefined],
    ['[^@\\s]+@[^@\\s]+\\.[^@\\s]+', undefined],
    ['(?:api|secret)[_-]?key\\s*[:=]\\s*\\S{16,64}', undefined],
    ['^https://[a-z0-9.-]+/', undefined],
    ['[\\u0430-\\u044f]+x', undefined],
    ['a*b+a*', undefined],
    ['a+ba+', undefined],
    ['a*\\s+a*', undefined],
    ['\\s*foo\\s*bar', undefined],
    ['[+*?()\\b]+', { lang: 'ru' }], // literal quantifier chars and backspace inside [...]
  ];

  for (const [label, , redosMod] of await loadModules()) {
    assert.equal(redosMod.MAX_REGEX_LENGTH, 512, `${label}: pin MAX_REGEX_LENGTH`);

    for (const [pattern, opts, expectedReason] of rejectedCases) {
      const res = redosMod.checkRegexSafety(pattern, opts);
      assert.equal(res.ok, false, `${label}: expected reject for ${JSON.stringify(pattern)}`);
      assert.equal(
        res.reason,
        expectedReason,
        `${label}: wrong reason for ${JSON.stringify(pattern)}`,
      );
      assert.equal(Object.isFrozen(res), true, `${label}: result must be frozen`);
    }

    for (const [pattern, opts] of acceptedCases) {
      const res = redosMod.checkRegexSafety(pattern, opts);
      assert.deepEqual(
        res,
        { ok: true },
        `${label}: expected accept for ${JSON.stringify(pattern)}, got ${JSON.stringify(res)}`,
      );
      assert.equal(Object.isFrozen(res), true, `${label}: result must be frozen`);
      // Every accepted pattern must compile cleanly in JS `'gu'` mode
      assert.doesNotThrow(() => new RegExp(pattern, 'gu'), `${label}: JS 'gu' compile ${pattern}`);
    }

    // Cache key separation by `lang`
    assert.deepEqual(
      redosMod.checkRegexSafety('\\bcache_lang_sep', { lang: 'en' }),
      { ok: true },
      `${label}: en allows \\b`,
    );
    assert.deepEqual(
      redosMod.checkRegexSafety('\\bcache_lang_sep', { lang: 'ru' }),
      { ok: false, reason: 'word_boundary_ru' },
      `${label}: ru rejects \\b even after en cached`,
    );

    // All 16 shipped rules from ru-core.yaml and en-core.yaml (expanded) must pass
    for (const rel of ['assets/rules/ru-core.yaml', 'assets/rules/en-core.yaml']) {
      const doc = YAML.parse(fs.readFileSync(path.join(REPO_ROOT, rel), 'utf8'));
      for (const rule of doc.rules) {
        const expanded = rule.pattern
          .replaceAll('{{WB_L}}', WB_L)
          .replaceAll('{{WB_R}}', WB_R)
          .replaceAll('{{GAP}}', GAP);
        const res = redosMod.checkRegexSafety(expanded, { lang: doc.lang });
        assert.deepEqual(
          res,
          { ok: true },
          `${label}:${rel}:${rule.id} must pass checkRegexSafety, got ${JSON.stringify(res)}`,
        );
      }
    }

    // Prove bounded 1024-entry LRU behavior (cache hit identity, LRU refresh vs FIFO, eviction, oversized non-pollution)
    const hot = redosMod.checkRegexSafety('(a+)+lru_hot');
    const cold = redosMod.checkRegexSafety('(a+)+lru_cold');
    assert.strictEqual(
      redosMod.checkRegexSafety('(a+)+lru_hot'),
      hot,
      `${label}: cache hit must return identical cached frozen object`,
    );
    // Insert 1022 filler entries (total 1024 with hot+cold), then refresh `hot` so `cold` is oldest
    for (let i = 0; i < 1022; i += 1) {
      redosMod.checkRegexSafety(`lru_fill_a_${i}`);
    }
    assert.strictEqual(
      redosMod.checkRegexSafety('(a+)+lru_hot'),
      hot,
      `${label}: hot still cached before eviction`,
    );
    // Insert 1 more entry -> evicts `cold` (oldest), keeping `hot` (refreshed by LRU!)
    redosMod.checkRegexSafety('lru_evictor_1');
    assert.strictEqual(
      redosMod.checkRegexSafety('(a+)+lru_hot'),
      hot,
      `${label}: LRU refresh must retain hot entry over older cold entry`,
    );
    const coldAfterEviction = redosMod.checkRegexSafety('(a+)+lru_cold');
    assert.notStrictEqual(
      coldAfterEviction,
      cold,
      `${label}: cold entry must be evicted once cache exceeds 1024 entries`,
    );

    // Oversized (> 512) patterns must NOT pollute or evict cached entries
    for (let i = 0; i < 1100; i += 1) {
      const over = redosMod.checkRegexSafety(`${'a'.repeat(513)}${i}`);
      assert.equal(over.ok, false);
      assert.equal(over.reason, 'pattern_too_long');
    }
    assert.strictEqual(
      redosMod.checkRegexSafety('(a+)+lru_hot'),
      hot,
      `${label}: oversized patterns must not evict valid LRU cache entries`,
    );
  }

  // Zero subprocess spawning: _redos.ts must not import child_process
  const src = fs.readFileSync(path.join(REPO_ROOT, 'ts/src/_redos.ts'), 'utf8');
  assert.ok(!src.includes('child_process'), '_redos.ts must not reference child_process');
});

test('M2: lang is case-insensitive', async () => {
  for (const [label, , redosMod] of await loadModules()) {
    assert.deepEqual(
      redosMod.checkRegexSafety('\\bfoo', { lang: 'RU' }),
      { ok: false, reason: 'word_boundary_ru' },
      label,
    );
  }
});

test('Minor 2: lang is trimmed, lowercased and reduced to its primary subtag', async () => {
  for (const [label, , redosMod] of await loadModules()) {
    for (const lang of [' ru', 'ru-RU', 'RU_ru', '\tRu\n', '\u00a0ru', '\u3000RU\ufeff']) {
      assert.deepEqual(
        redosMod.checkRegexSafety('\\bfoo', { lang }),
        { ok: false, reason: 'word_boundary_ru' },
        `${label}: ${JSON.stringify(lang)}`,
      );
    }
    assert.deepEqual(redosMod.checkRegexSafety('\\bfoo', { lang: 'en-US' }), { ok: true }, label);
  }
});

// Task 002-35 (AD-13, rule C-2): delimiter-guarded repeats. The table is written independently of
// `corpus/redos.json`: [pattern, reason], where `null` means accepted. `D` is an unquantified
// single-character atom at the start or end of the body, outside every optional quantifier and
// alternation branch, with a set disjoint from every other body element.
const DELIMITER_CASES = [
  // AC-13.1 accepts (TC-E2E-01)
  [String.raw`(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, null],
  [String.raw`^[a-z]+(?:-[a-z]+)*$`, null],
  ['(a?b)+', null],
  // TC-UNIT-02: the group's leading set is D, not the union of the body sets. A required `!`
  // after the group makes a union leading set overlap the preceding `[a-z]+` and reject.
  ['^[a-z]+(?:-[a-z]+)*!', null],
  // condition 3: variable-length elements pairwise disjoint; a fixed-length element may overlap
  // anything only before the first or after the last variable-length element
  [String.raw`(?:[a-z]+[0-9]+-)+`, null],
  [String.raw`(?:a[a-z]+-)+`, null],
  [String.raw`(?:[a-z]+a-)+`, null],
  [String.raw`(?:a?b?-)+`, null],
  // accepted by the rule: negated class, groups around the body, leading D, class and escape D
  [String.raw`(?:[^.]+\.)+`, null],
  ['(?:([a-z]+)-)+', null],
  ['(?:(?:[a-z]+)-)+', null],
  ['(?:-[a-z]+)+', null],
  ['(?:[a-z]+[-_])+', null],
  [String.raw`(?:[a-z]+\s)+`, null],
  [String.raw`(?:[a-z]+\.)+`, null],
  [String.raw`(?:\n+.)+`, null],
  ['(?:-[a-z]+_)+', null],
  ['(?:[a-z]*-)+', null],
  ['(?:[a-z]+-)*', null],
  ['(?:[a-z]+-){2,}', null],
  // only the last (first) character of `ab` is the single-character atom `D`; `a` is another element
  ['(?:[0-9]+ab)+', null],
  ['(?:ab[0-9]+)+', null],
  // no flag handling: sets are case-sensitive (inline flags are rejected; callers compile with `u`/`gu`)
  ['(?:[a-z]+A)+', null],
  // neighbour rule: the group trails with `D` and with its leading set (another iteration can follow)
  ['(?:[a-z]+-)+[a-z]+', null],
  ['(?:[a-z]+-){0,2}[a-z]+', null],
  ['(?:[a-z]+-)+[a-z]*x', 'polynomial_backtracking'],
  // AC-13.3 rejects through this rule
  [String.raw`(?:[0-9]+\.?)+`, 'nested_quantifier'],
  [String.raw`(?:[a-z.]+\.)+`, 'nested_quantifier'],
  [String.raw`(?:[a-z]+\s?)*`, 'nested_quantifier'],
  [String.raw`(?:\w+\s?)*`, 'shorthand_char_class'],
  // D overlaps another element
  ['(?:[a-z]+ab)+', 'nested_quantifier'],
  [String.raw`(?:.+\.)+`, 'nested_quantifier'],
  ['(?:[a-z]+.)+', 'nested_quantifier'],
  // D is not required, or not a single unquantified atom
  ['(?:[a-z]+(?:-|_))+', 'nested_quantifier'],
  ['(?:-|[a-z]+)+', 'nested_quantifier'],
  ['(?:[a-z]+-?)+', 'nested_quantifier'],
  ['(?:[a-z]+-{1,2})+', 'nested_quantifier'],
  ['(?:[a-z]+-+)+', 'nested_quantifier'],
  ['(?:[a-z]+-{1})+', 'nested_quantifier'],
  ['(?:(?:[a-z]+-))+', 'nested_quantifier'],
  ['(?:(?:[a-z]+)+-)+', 'nested_quantifier'],
  // condition 3 fails: ambiguous iteration (exponential on a failing input)
  [String.raw`(?:a?a?a?-)+`, 'nested_quantifier'],
  [String.raw`(?:[a-z]+[a-z]?-)+`, 'nested_quantifier'],
  [String.raw`(?:[a-z]+[0-9]?[a-z]+-)+`, 'nested_quantifier'],
  [String.raw`(?:(?:a?a?)-)+`, 'nested_quantifier'],
  [String.raw`(?:[a-z]?x[a-z]?-)+`, 'nested_quantifier'],
  [String.raw`(?:a?[ab]?-)+`, 'nested_quantifier'],
  [String.raw`(?:[0-9]{1,3}[0-9]{1,2}\.)+`, 'nested_quantifier'],
  // D at both ends: the other end overlaps D
  ['(?:-[a-z]+-)+', 'nested_quantifier'],
  // lookarounds in the body: no `D` (the check did not accept these before)
  ['(?:(?=a)[a-z]+-)+', 'nested_quantifier'],
  ['(?:-[a-z]+(?=x))+', 'nested_quantifier'],
  ['(?:[a-z]+(?=x)-)+', 'nested_quantifier'],
  ['(?:[a-z]+-(?!x))+', 'nested_quantifier'],
  ['(?:(?<![0-9])-[a-z]+)+', 'nested_quantifier'],
  // review round 1: fixed element between variable ones, optional over nullable, consecutive groups
  [String.raw`(?:a+[ab]b+-)+`, 'nested_quantifier'],
  [String.raw`^(?:[a-z]+[a-z0-9][0-9]+-)+$`, 'nested_quantifier'],
  [String.raw`(?:-a+[ab]b+)+`, 'nested_quantifier'],
  [String.raw`(?:(?:a?)?-)+`, 'nested_quantifier'],
  [String.raw`(?:[a-z]+-)+(?:[a-z]+-)+!`, 'polynomial_backtracking'],
  [String.raw`(?:-[a-z]+)+(?:-[a-z]+)+!`, 'polynomial_backtracking'],
  [String.raw`(?:x{1,2}0)+(?:x{1,2}0)+!`, 'polynomial_backtracking'],
  [String.raw`(?:[a-z]+-)+[a-z]+-[a-z-]*!`, 'polynomial_backtracking'],
  [String.raw`[a-z-]*-(?:[a-z]+-)+$`, 'polynomial_backtracking'],
  [String.raw`\S+[^a](?:[0-9]+[x-])+!`, 'polynomial_backtracking'],
  [String.raw`(?:(?:a+)?-)+`, null],
  [String.raw`(?:[a-z]+-)+(?:[0-9]+_)+!`, null],
  // the trailing set is `D` plus the leading set `a`, not the union of the body sets; `[0-9]*`
  // overlaps neither (kills the trailing-union mutant)
  ['(?:a+[0-9]+-)+[0-9]*x', null],
  // B-4: a body ending in a bounded repeat recurs at every iteration boundary
  [String.raw`(?:-a?)+(?:a-+)+!`, 'polynomial_backtracking'],
  [String.raw`(?:\s[ab]?)+(?:a\n+)+!`, 'polynomial_backtracking'],
  [String.raw`(?:-[a-z]{0,3})+(?:ab-+)+!`, 'polynomial_backtracking'],
  [String.raw`(?:-a?)+a-+!`, null],
  // other rules keep their reason codes
  ['(?:(a)\\1-)+', 'backreference'],
  [String.raw`(?:[a-z]+\-)+`, 'invalid_syntax'],
  [String.raw`(?:\w+\s)+`, 'shorthand_char_class'],
  [String.raw`(?:[a-z]+\p{Zs})+`, 'unicode_property_escape'],
  ['(?:a*a*-)+', 'nested_quantifier'],
  // neighbour overlap on the group as a whole
  ['[a-z-]+(?:-[a-z]+)*', 'polynomial_backtracking'],
  ['[a-z-]+(?:-[a-z]+)*x', 'polynomial_backtracking'],
  ['[a-z-]+(?:-[a-z]+)*$', 'polynomial_backtracking'],
  ['[a-z]*(?:[a-z]+-)+', 'polynomial_backtracking'],
  ['(?:[a-z]+-)+-*x', 'polynomial_backtracking'],
];

test('TC-UNIT-01 (002-35): delimiter-guarded repeats accept only the AD-13 shape, with stable reason codes', async () => {
  for (const [label, , redosMod] of await loadModules()) {
    for (const [pattern, reason] of DELIMITER_CASES) {
      const res = redosMod.checkRegexSafety(pattern);
      assert.deepEqual(
        res,
        reason === null ? { ok: true } : { ok: false, reason },
        `${label}: ${pattern}`,
      );
    }
  }
});

test('TC-E2E-01 (002-35): every vector of corpus/redos.json yields expected_safe in both builds', async () => {
  const corpus = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/redos.json'), 'utf8'));
  const ids = corpus.vectors.map((v) => v.id);
  assert.equal(new Set(ids).size, ids.length, 'vector ids are unique');
  for (const [label, , redosMod] of await loadModules()) {
    for (const v of corpus.vectors) {
      assert.equal(typeof v.expected_safe, 'boolean', `${v.id}: expected_safe`);
      assert.equal(redosMod.checkRegexSafety(v.pattern).ok, v.expected_safe, `${label}: ${v.id}`);
    }
  }
  // the three AC-13.1 accepts and the AC-13.3 rejects are present
  const byPattern = new Map(corpus.vectors.map((v) => [v.pattern, v.expected_safe]));
  for (const p of [String.raw`(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, '^[a-z]+(?:-[a-z]+)*$', '(a?b)+']) {
    assert.equal(byPattern.get(p), true, p);
  }
  for (const p of [String.raw`(?:[0-9]+\.?)+`, String.raw`(?:[a-z.]+\.)+`, String.raw`(?:[a-z]+\s?)*`, String.raw`(?:\w+\s?)*`]) {
    assert.equal(byPattern.get(p), false, p);
  }
});

// Task 002-40 (SEC-19): the sound crossing test, fixed-width absorption and assertions as required
// elements. Pinned independently of the corpus; `[pattern, reason]` as in DELIMITER_CASES.
const SEC19_CASES = [
  // gap 2: a fixed-width element of width 2 overlapping the open repeat is absorbed
  ['[a-z]*[a-z]{2}[a-z]*!', 'polynomial_backtracking'],
  ['[a-z]*(?:ab)[a-z]*!', 'polynomial_backtracking'],
  // gap 3: an assertion after an overlapping pair is a required element
  ['a+a+$', 'polynomial_backtracking'],
  ['a+a+\\b', 'polynomial_backtracking'],
  ['a+a+(?=x)', 'polynomial_backtracking'],
  ['[a-z-]*-(?:a-)+$', 'polynomial_backtracking'],
  ['^a*a*a*$', 'polynomial_backtracking'],
  ['(?:a*-)+-+$', 'polynomial_backtracking'],
  ['(?:b*a)+a+$', 'polynomial_backtracking'],
  // gap 1: the crossed set must be disjoint from every character the next repeat can match
  ['\\S+[^a][0-9]+!', 'polynomial_backtracking'],
  ['\\S+[^a](?:1x)+!', 'polynomial_backtracking'],
  ['[ab-]*[a-]-*!', 'polynomial_backtracking'],
  ['(?:[ab]{0,2}-)+[a-]-*!', 'polynomial_backtracking'],
  // accepted side
  ['[a-z]+-[0-9]+', null],
  ['\\S+ [0-9]+', null],
  ['^.*password.*$', null],
  ['.*secret.*', null],
  ['[ \\t>]*>[ \\t]*x', null],
  ['(?:[a-z]+-)+[a-z]+', null],
  ['[a-z-]*-((?:a-)+)$', 'polynomial_backtracking'],
  ['[ab-]*-(?:(?:a-)+)!', 'polynomial_backtracking'],
  ['a+a+(?:x|$)', 'polynomial_backtracking'],
  ['.*secret.*(?:$)', 'polynomial_backtracking'],
  ['^a*a*b*b*$', 'polynomial_backtracking'],
  ['^.*.*(?=.*x)', 'polynomial_backtracking'],
  ['.*(?=.*x)', 'polynomial_backtracking'],
  ['a*(?=a*x)', 'polynomial_backtracking'],
  ['.*secret.*$', 'polynomial_backtracking'],
  ['^\\s*(.*?)\\s*$', 'polynomial_backtracking'],
  ['\\S+@\\S+$', 'polynomial_backtracking'],
  ['.*token=.*$', 'polynomial_backtracking'],
  ['[ab]+[ab]+(?<=a)', 'polynomial_backtracking'],
  ['^a*a*(?=.*x)', 'polynomial_backtracking'],
  // the fixed prefix before a lookahead's repeat must be absorbable by the open run
  ['a*(?=b.*x)', null],
  ['a*(?:b(?=.*x))', null],
  ['.*(?:b(?=.*x))', 'polynomial_backtracking'],
  ['(?:[a-z0-9]+\\.)+[a-z]{2,}$', null],
  ['(?:[a-z0-9-]+\\.)+[a-z]{2,}\\b', null],
  ['[a-z0-9._%+-]+@(?:[a-z0-9-]+\\.)+[a-z]{2,}\\b', null],
  ['(?:[a-z]+\\s)+[a-z]+$', null],
  ['(?:[a-z]+-)+[a-z]+\\b', null],
  ['^(?=.*[0-9])(?=.*[a-z]).{8,}$', null],
  ['(?=.*password).*', null],
  ['[a-z]+(?=-[0-9]+)', null],
  ['\\S+(?=\\s|$)', null],
  ['secret.*$', null],
  ['token=.*$', null],
  ['^(?:[a-z0-9-]+\\.)+[a-z]{2,}$', null],
  ['.*(?=b.*x)', 'polynomial_backtracking'],
  ['.*(?:(?=.*x))', 'polynomial_backtracking'],
  ['.*(?:y|(?=.*x))', 'polynomial_backtracking'],
  ['.*(?=(?=.*x))', 'polynomial_backtracking'],
  ['a*(?<=(?=a*x)a)', 'polynomial_backtracking'],
  ['^a*a*(?=(?=.*x))', 'polynomial_backtracking'],
  ['^a*a*(?<=(?=.*x)a)', 'polynomial_backtracking'],
  ['(?:a(?=.*x))*!', 'polynomial_backtracking'],
  ['^a*a*(?=b*x)', null],
  ['^a*a*(?=[^a]*x)', null],
  ['^(?=.*[0-9]).*password.*$', null],
  ['.*secret.*(?=\\s|$)', null],
  ['.*secret.*(?![a-z0-9])', null],
  ['password\\s*[:=]\\s*.+(?=\\s|$)', null],
  ['[^\\s@]+@[^\\s@]+\\.[^\\s@]+(?![a-z0-9])', null],
  ['^a*a*', null],
  ['[a-z]+-[0-9]+$', null],
  ['a+a+', null],
];

// 36 x `[a-z]*[a-z]{2}` + `[a-z]*!` (511 characters): degree 37, 14 s on 80 characters in V8 at 945f9d7.
const SEC19_GROUPS_36 = `${'[a-z]*[a-z]{2}'.repeat(36)}[a-z]*!`;

test('TC-UNIT-01 (002-40): SEC-19 crossing test, fixed-width absorption and assertions as required elements', async () => {
  assert.equal(SEC19_GROUPS_36.length, 511);
  for (const [label, , redosMod] of await loadModules()) {
    for (const [pattern, reason] of SEC19_CASES) {
      assert.deepEqual(
        redosMod.checkRegexSafety(pattern),
        reason === null ? { ok: true } : { ok: false, reason },
        `${label}: ${pattern}`,
      );
    }
    assert.deepEqual(
      redosMod.checkRegexSafety(SEC19_GROUPS_36),
      { ok: false, reason: 'polynomial_backtracking' },
      `${label}: 36-group pattern`,
    );
  }
});

// Task 003-03 and 003-04 (AD-14, rule C-2 rules 1 to 10): the vectors of AC-4.3, pinned independently
// of `corpus/redos.json`, the same content as the Python `T3_CASES`. `[id, pattern, reason]`, where
// `null` means accepted. The tests below carry EXPECTED_FAIL_REASON in the red run: the library at
// `0efbcf9` gives the opposite verdict for 37 rows.
const PB = 'polynomial_backtracking';

// 32 and 33 distinct literal characters (rule 10 vectors).
const L32 = '0123456789ABCDEFGHIJKLMNOPQRSTUV';
const L33 = `${L32}W`;
const LET = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ';

/** `n` optional groups `(?:xy*)?` with distinct letters. */
function groupsN(n) {
  let s = '';
  for (let i = 0; i < n; i += 1) s += `(?:${LET[2 * i]}${LET[2 * i + 1]}*)?`;
  return s;
}

const T3_CASES = [
  ['reject-t3-sec19-gap4-class-bounded-group', '[ab-]*[-b]{1,3}(?:a-b)+!', PB],
  ['reject-t3-sec19-gap4-group-bounded-group', '(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!', PB],
  ['reject-t3-sec19-gap4-groups-bounded-run', '(?:-a*){2,}a{1,3}(?:--*a){2,}!', PB],
  ['reject-t3-sec19-gap4-dot-star-alternation', '.*(?:password|secret).*$', PB],
  ['reject-t3-sec19-gap6-rotation', '(?:ab)+a(?:ba)+!', PB],
  ['reject-t3-sec19-gap6-rotation-dollar', '(?:a-)+a*(?:-a)*$', PB],
  ['reject-t3-sec19-res7-dot-star-group-dollar', '.*(secret.*)$', PB],
  ['reject-t3-sec19-res7-dot-star-group-x', '.*(b.*)x', PB],
  ['reject-t3-sec19-res7-nonspace-group-dollar', '\\S+(@\\S+)$', PB],
  ['reject-t3-sec19-res7-class-group-bang', '[a-z]*([a-z]{2}[a-z]*)!', PB],
  ['reject-t3-sec19-res8-letter-group', 'a*(a*b)', PB],
  ['reject-t3-sec19-res8-dot-star-group', '.*(.*x)', PB],
  ['reject-t3-sec19-res8-nonspace-group', '\\S+(\\S+@)', PB],
  ['reject-t3-sec19-res9-lookahead-bounded', '.*(?=c{1,3}.*x)', PB],
  ['reject-t3-sec19-res9-group-lookahead', '.*(?:c{1,3}(?=.*x))', PB],
  ['reject-t3-sec19-res9-lookahead-alternation', '.*(?=(?:password|secret).*x)', PB],
  ['reject-t3-sec19-d13-absorbed-before-pair', '.*x[a]*[a]*!', PB],
  ['reject-t3-sec19-d13-alternation-group', 'a*(?:a*b|c)', PB],
  ['reject-t3-sec19-d13-optional-group', '.*(?:secret.*)?$', PB],
  ['reject-t3-sec19-d13-optional-trailing-repeat', '(?:[ab]b+)?b+$', PB],
  ['reject-t3-sec19-d13-rotation-by-two', '(?:abc)+ab(?:cab)+!', PB],
  ['reject-t3-sec19-rule9-optional-trailing-bang', '(?:[ab-]b+)?b+!', PB],
  ['reject-t3-sec19-n1-nullable-branch-rotation', '(?:ba)+(?:b?a|z)(?:ba)+!', PB],
  ['reject-t3-sec19-n1-nullable-branch-carry', 'a*(?:ab?|z)a*!', PB],
  ['reject-t3-sec19-walkstop-group', '(?:-xa*){2,}(?:' + 'a'.repeat(16) + '-(?:xa*-)+y|z)!', PB],
  ['reject-t3-sec19-walkstop-lookahead', '(?:-xa*){2,}(?=' + 'a'.repeat(16) + '-(?:xa*-)+y)!', PB],
  ['reject-t3-sec1-false-rule6-reading', '(?:-a*){1,3}a{1,3}-(?:-*a)+!', PB],
  ['reject-t3-sec1-false-quadratic-optional', '(?:xb+)?b+$', PB],
  ['reject-t3-sec1-false-chain-33', [...L33].map((c) => `${c}?`).join(''), PB],
  ['reject-t3-sec1-false-groups-17', groupsN(17), PB],
  ['reject-t3-sec1-false-paths-65', 'a*(?:' + Array(65).fill('b*c').join('|') + ')', PB],
  ['reject-t3-sec1-false-walk-17th', '.*(?:' + 'a'.repeat(16) + '-a*x|z)!', PB],
  ['reject-t3-guard-group-wrapped-head', '(.*secret).*$', PB],
  ['reject-t3-guard-noncapture-wrapped-head', '(?:.*secret).*$', PB],
  ['reject-t3-guard-whole-set-pin', '[ab]*b(?:ab)+!', PB],
  ['reject-t3-guard-trailing-count', 'a*(?:a?b{0,5}|z)b+!', PB],
  ['reject-t3-guard-absorbed-cap-33rd', '.*' + L32 + 'Z[0-9A-V]*!', PB],
  ['reject-t3-guard-b1-inner-group-trailing', '(?:-(?:a+a)b+)+b+!', PB],
  ['accept-t3-ac14-disjoint-bounded-separator', '[a-z]+[0-9]{1,3}[a-z]+!', null],
  ['accept-t3-ac14-end-guard-lookahead', '.*(?:password|secret).*(?=\\s|$)', null],
  ['accept-t3-ac14-anchored-pair', '^.*(?:password|secret).*$', null],
  ['accept-t3-ac34-anchor-in-leading-group', '(^.*)(?:password|secret).*$', null],
  ['accept-t3-b1-guard-inner-group', '(?:-(?:a+a)b+)+', null],
  ['accept-t3-b1-guard-inner-groups-dollar', '(?:(?:[ab]*a)c+(?:c)-)+$', null],
  ['accept-t3-ac14-lookahead-no-open-repeat', '.*(?=c{1,3}x)', null],
  ['accept-t3-ac22-separator-outside-group', '(?:ab)+c(?:ba)+!', null],
  ['accept-t3-ac22-separator-not-iteration-start', '(?:ab)+b(?:ba)+!', null],
  ['accept-t3-ac33-pinned-group', '[a-z]+(-[0-9]+)', null],
  ['accept-t3-ac33-literal-group', '.*(secret)', null],
  ['accept-t3-ac33-open-end-group', '.*(.*)', null],
  ['accept-t3-ac33-group-then-x', '(.*b)x', null],
  ['accept-t3-near-inlined-separator', 'a+(?:-a)[ab]*x!', null],
  ['accept-t3-near-pinned-bounded-dot', '[^\\n]{0,60}?five[ \\t]+of[ \\t]+six', null],
  ['accept-t3-near-chain-emptied', '[ab-]*[-b]{1,3}x(?:a-b)+!', null],
  ['accept-t3-near-bounded-word-run', '[ \\t]*[^\\n]{0,30}(?:word|words)[^\\n]*!', null],
  ['accept-t3-path-branch-group', '(?:ab)+(?:b(?:ab)+|q)!', null],
  ['accept-t3-path-flat', '(?:ab)+b(?:ab)+!', null],
  ['accept-t3-path-lookahead', '(?:ab)+(?=b(?:ab)+!)', null],
  ['accept-t3-optb-bounded-group', '(?:ab){1,40}[a-][-b]*!', null],
  ['accept-t3-optb-quadratic-guard', '(?:a-)*a?-{0,40}!', null],
  ['accept-t3-n4-req-class-b', '(?:[ab]b)+a*!', null],
  ['accept-t3-n4-req-class-x', '(?:.x)+y*!', null],
  ['accept-t3-cap-chain-32', [...L32].map((c) => `${c}?`).join(''), null],
  ['accept-t3-cap-groups-16', groupsN(16), null],
  ['accept-t3-cap-paths-64', 'a*(?:' + Array(64).fill('b*c').join('|') + ')', null],
  ['accept-t3-cap-absorbed-32-literals', '.*' + L32, null],
  ['accept-t3-cap-absorbed-33-literals', '.*' + L33, null],
  ['accept-t3-cap-absorbed-32nd-pin', '.*' + L32.slice(0, 31) + 'Z[0-9A-U]*!', null],
  ['accept-t3-cap-walk-15', '.*(?:' + 'a'.repeat(15) + '-a*x|z)!', null],
];

// Every pattern that the Rejected and Accepted lists and the traces of C-2 rules 1 to 10 name, with
// the verdict of the text. A pattern that `T3_CASES` holds is left out.
const C2_EXAMPLES = [
  // rule 1
  ['\\S+[^a][0-9]+!', PB],
  ['[ab-]*[a-]-*!', PB],
  ['[a-z-]*-((?:a-)+)$', PB],
  ['[a-z]+-[0-9]+', null],
  ['[ \\t>]*>[ \\t]*x', null],
  // rule 2 (neighbour)
  ['^[ab-]*[-b]{1,3}(?:a-b)+!', PB],
  // rule 3
  ['a*a*b', PB],
  ['a+a+$', PB],
  ['a+a+(?:x|$)', PB],
  ['(?:[a-z0-9-]+\\.)+[a-z]{2,}$', null],
  ['[^\\s@]+@[^\\s@]+\\.[^\\s@]+(?![a-z0-9])', null],
  // rule 4
  ['^.*password.*$', null],
  ['^a*a*(?=b*x)', null],
  ['^a*a*a*$', PB],
  ['^a*a*b*b*$', PB],
  ['^a*a*(?=.*x)', PB],
  ['^(?:ab)+a(?:ba)+!', PB],
  ['.*secret.*', null],
  ['(?:[a-z]+-)+[a-z]+', null],
  ['(?:a*a*|z)', PB],
  ['x(?=.*.*)', PB],
  // rule 5
  ['a*(?=a*x)', PB],
  ['.*(?=b.*x)', PB],
  ['.*(?:(?=.*x))', PB],
  ['(?:a(?=.*x))*!', PB],
  ['(?=.*password).*', null],
  ['^(?=.*[0-9])(?=.*[a-z]).{8,}$', null],
  ['a*(?=c{1,3}a*x)', null],
  // rule 6
  ['(?:ab)+a?(?:ba)+!', PB],
  ['(?:abc)+b(?:cab)+!', null],
  ['(?:[0-9]{1,3}\\.){3}[0-9]{1,3}', null],
  ['^[a-z]+(?:-[a-z]+)*$', null],
  // rule 7 (trace)
  ['.*secret', null],
  // rule 8
  ['.*(?:secret.*|zzz)$', PB],
  ['.*(?:b.*x|y)x', PB],
  ['\\S+(?:@\\S+|zzz)$', PB],
  ['[a-z]*(?:[a-z]{2}[a-z]*|9)!', PB],
  ['a*(?:b|c)', null],
  ['.*(?:secret|x)$', null],
  ['^[a-z]+(?:-[a-z]+)?$', null],
  // rule 9
  ['(?:a-)?[a-z]+$', null],
];

// The top-level elements of the 26 literal patterns of AC-1.1, AC-1.2, AC-1.4, AC-2.1, AC-2.2,
// AC-3.1, AC-3.2 and AC-3.3.
const WRAP_ELEMENTS = {
  '[ab-]*[-b]{1,3}(?:a-b)+!': ['[ab-]*', '[-b]{1,3}', '(?:a-b)+', '!'],
  '(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!': ['(?:-*[ab])*', '[-b]{1,3}', '(?:a[ab]*-)*', '!'],
  '(?:-a*){2,}a{1,3}(?:--*a){2,}!': ['(?:-a*){2,}', 'a{1,3}', '(?:--*a){2,}', '!'],
  '.*(?:password|secret).*$': ['.*', '(?:password|secret)', '.*', '$'],
  '(?:ab)+a(?:ba)+!': ['(?:ab)+', 'a', '(?:ba)+', '!'],
  '(?:a-)+a*(?:-a)*$': ['(?:a-)+', 'a*', '(?:-a)*', '$'],
  '.*(secret.*)$': ['.*', '(secret.*)', '$'],
  '.*(b.*)x': ['.*', '(b.*)', 'x'],
  '\\S+(@\\S+)$': ['\\S+', '(@\\S+)', '$'],
  '[a-z]*([a-z]{2}[a-z]*)!': ['[a-z]*', '([a-z]{2}[a-z]*)', '!'],
  'a*(a*b)': ['a*', '(a*b)'],
  '.*(.*x)': ['.*', '(.*x)'],
  '\\S+(\\S+@)': ['\\S+', '(\\S+@)'],
  '.*(?=c{1,3}.*x)': ['.*', '(?=c{1,3}.*x)'],
  '.*(?:c{1,3}(?=.*x))': ['.*', '(?:c{1,3}(?=.*x))'],
  '.*(?=(?:password|secret).*x)': ['.*', '(?=(?:password|secret).*x)'],
  '[a-z]+[0-9]{1,3}[a-z]+!': ['[a-z]+', '[0-9]{1,3}', '[a-z]+', '!'],
  '.*(?:password|secret).*(?=\\s|$)': ['.*', '(?:password|secret)', '.*', '(?=\\s|$)'],
  '^.*(?:password|secret).*$': ['^', '.*', '(?:password|secret)', '.*', '$'],
  '.*(?=c{1,3}x)': ['.*', '(?=c{1,3}x)'],
  '(?:ab)+c(?:ba)+!': ['(?:ab)+', 'c', '(?:ba)+', '!'],
  '(?:ab)+b(?:ba)+!': ['(?:ab)+', 'b', '(?:ba)+', '!'],
  '[a-z]+(-[0-9]+)': ['[a-z]+', '(-[0-9]+)'],
  '.*(secret)': ['.*', '(secret)'],
  '.*(.*)': ['.*', '(.*)'],
  '(.*b)x': ['(.*b)', 'x'],
};

const t3Verdict = (reason) => (reason === null ? { ok: true } : { ok: false, reason });

test('TC-E2E-02 (003-04), EXPECTED_FAIL_REASON at 0efbcf9 (37 rows red): the C-2 verdict of each AC-4.3 vector in ESM and CJS', async () => {
  const bad = [];
  for (const [label, , redosMod] of await loadModules()) {
    for (const [id, pattern, reason] of T3_CASES) {
      if (Array.from(pattern).length > 512) bad.push(`${label}:${id}: longer than 512`);
      const got = redosMod.checkRegexSafety(pattern);
      if (JSON.stringify(got) !== JSON.stringify(t3Verdict(reason))) bad.push(`${label}:${id}: ${JSON.stringify(got)}`);
    }
  }
  assert.deepEqual(bad, [], 'rows with another verdict');
});

test('AC-4.3 (003-04): 69 ids, unique, in four classes (passes in the red run: it checks the list only)', () => {
  const ids = T3_CASES.map((c) => c[0]);
  assert.equal(new Set(ids).size, 69);
  assert.equal(ids.length, 69);
  assert.equal(ids.filter((i) => i.startsWith('reject-t3-sec19-')).length, 26);
  assert.equal(ids.filter((i) => i.startsWith('reject-t3-sec1-false-')).length, 6);
  assert.equal(ids.filter((i) => i.startsWith('reject-t3-guard-')).length, 6);
  assert.equal(ids.filter((i) => i.startsWith('accept-t3-')).length, 31);
  // the cap vectors are built from 32 and 33 distinct characters
  assert.equal(new Set(L32).size, 32);
  assert.equal(new Set(L33).size, 33);
});

test('TC-UNIT-04 (003-04): every T3_CASES id is in corpus/redos.json with the same pattern and expected_safe = (reason === null)', () => {
  const corpus = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/redos.json'), 'utf8'));
  const byId = new Map(corpus.vectors.map((v) => [v.id, v]));
  for (const [id, pattern, reason] of T3_CASES) {
    const v = byId.get(id);
    assert.ok(v !== undefined, id);
    assert.equal(v.pattern, pattern, `${id} pattern`);
    assert.equal(v.expected_safe, reason === null, `${id} expected_safe`);
  }
});

test('TC-UNIT-01 (003-04), EXPECTED_FAIL_REASON: the verdict that the C-2 text gives for each C2_EXAMPLES pattern', async () => {
  const bad = [];
  for (const [label, , redosMod] of await loadModules()) {
    for (const [pattern, reason] of C2_EXAMPLES) {
      const got = redosMod.checkRegexSafety(pattern);
      if (JSON.stringify(got) !== JSON.stringify(t3Verdict(reason))) bad.push(`${label}: ${pattern}: ${JSON.stringify(got)}`);
    }
  }
  assert.deepEqual(bad, [], 'examples with another verdict');
});

/** `[pattern, form, rewritten]` for every split X, Y of the elements (X, Y non-empty, no lone assertion). */
function wrapSplits() {
  const lone = new Set(['^', '$', '\\b', '\\B']);
  const isAssertion = (e) => lone.has(e) || ['(?=', '(?!', '(?<'].some((p) => e.startsWith(p));
  const out = [];
  for (const [pattern, els] of Object.entries(WRAP_ELEMENTS)) {
    assert.equal(els.join(''), pattern);
    for (let k = 1; k < els.length; k += 1) {
      if (k === 1 && isAssertion(els[0])) continue;
      if (k === els.length - 1 && isAssertion(els[els.length - 1])) continue;
      const x = els.slice(0, k).join('');
      const y = els.slice(k).join('');
      out.push(
        [pattern, 'X(Y)', `${x}(${y})`],
        [pattern, 'X(?:Y)', `${x}(?:${y})`],
        [pattern, '(X)Y', `(${x})${y}`],
        [pattern, '(?:X)Y', `(?:${x})${y}`],
        [pattern, '(X)(Y)', `(${x})(${y})`],
      );
    }
  }
  return out;
}

test('TC-UNIT-01 (AC-3.4, 003-04), EXPECTED_FAIL_REASON: group wrapping keeps the verdict', async () => {
  const wrapped = wrapSplits();
  assert.equal(Object.keys(WRAP_ELEMENTS).length, 26);
  // 215 wrapped forms: 43 splits of the 26 patterns, five forms each (the Python count of 003-03)
  assert.equal(wrapped.length, 215);
  assert.equal(wrapped.length, 43 * 5);
  const bad = [];
  for (const [label, , redosMod] of await loadModules()) {
    for (const [pattern, form, rewritten] of wrapped) {
      const got = JSON.stringify(redosMod.checkRegexSafety(rewritten));
      if (got !== JSON.stringify(redosMod.checkRegexSafety(pattern))) bad.push(`${label}: ${form} ${rewritten} vs ${pattern}: ${got}`);
    }
  }
  assert.deepEqual(bad, [], 'wrapped forms with another verdict');
});

test('TC-UNIT-02 (AC-4.1, 003-04): the 81 delimiter cases are 81 distinct patterns', () => {
  assert.equal(DELIMITER_CASES.length, 81);
  assert.equal(new Set(DELIMITER_CASES.map(([p]) => p)).size, 81);
});

// C-2 rule 10, walk memo key: the key holds the first WALK_CAP + 1 prefix entries, so two prefixes
// share a walk only when each has, or each lacks, a 17th entry. A key of 16 entries lets the
// 17-entry prefix reuse the walk of the 16-entry one, which did not stop, and accepts a cubic
// pattern. Not in T3_CASES or the corpus (AC-4.3 stays at 69 and 177).
const MEMO_KEY_CASES = [
  '(?:-xa*){2,}(?:' + 'a'.repeat(16) + '(?:b*x|-(?:xa*-)+y)|z)!',
  '(?:-xa*){2,}(?:' + 'a'.repeat(16) + '(?:-(?:xa*-)+y|b*x)|z)!',
];

test('C-2 rule 10 (003-04): the walk memo key holds a 17th prefix entry, in ESM and CJS', async () => {
  const bad = [];
  for (const [label, , redosMod] of await loadModules()) {
    for (const p of MEMO_KEY_CASES) {
      if (JSON.stringify(redosMod.checkRegexSafety(p)) !== JSON.stringify({ ok: false, reason: PB })) {
        bad.push(`${label}: ${p}`);
      }
    }
  }
  assert.deepEqual(bad, [], 'patterns not rejected');
});
