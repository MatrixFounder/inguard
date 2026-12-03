import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { scalingCpuMs } from './_timing.mjs';

const require = createRequire(import.meta.url);
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const CORPUS = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'corpus/output.json'), 'utf8'));

async function loadModules() {
  const esmMod = await import('inguard/output');
  const cjsMod = require('inguard/output');
  const schemas = await import(new URL('../../dist/esm/_schemas.js', import.meta.url).href);
  assert.notStrictEqual(esmMod.checkOutput, cjsMod.checkOutput);
  assert.notStrictEqual(esmMod.decideOutput, cjsMod.decideOutput);
  assert.notStrictEqual(esmMod.sanitizeMarkdownText, cjsMod.sanitizeMarkdownText);
  return {
    modules: [
      ['esm', esmMod],
      ['cjs', cjsMod],
    ],
    validateSchema: schemas.validateSchema,
  };
}

function makePolicy(onHit = 'mark') {
  return {
    policy_id: 'default-v1',
    version: '1.0.0',
    policy_sha256: '0'.repeat(64),
    tenant: 'default',
    type: 'default',
    composite_of: null,
    channels: ['output'],
    l0: { enabled: true, lang: 'ru' },
    normalize: { format_chars: true, nfkc: true },
    secrets: {
      enabled: true,
      kinds: ['sk', 'ghp'],
      extra_patterns: [],
      exclude_patterns: [],
      placeholder: '[удалено: <kind>]',
      max_encoded_token_len: 4096,
    },
    l1: { packs: [], on_hit: 'escalate' },
    l2: {
      prefilter: null,
      judge: null,
      judge_coverage: 'flagged_windows',
      threshold: 0.5,
      max_tokens: 1024,
      overlap_tokens: 128,
    },
    severity_actions: { critical: 'mark', high: 'mark', medium: 'audit', low: 'pass' },
    on_detector_error: 'hold',
    channel_error_overrides: {},
    span: { required: true, max_units: 2, max_retries: 1, on_invalid_critical_span: 'hold' },
    output: {
      on_hit: onHit,
      protected: [],
      urls: { allow_schemes: ['https'], allow_prefixes: [] },
      secrets: true,
    },
    audit: { enabled: true },
  };
}

function optsFromJson(raw) {
  return {
    ...(raw.protected_fragments !== undefined
      ? { protectedFragments: raw.protected_fragments }
      : {}),
    ...(raw.urls !== undefined ? { urls: raw.urls } : {}),
    ...(raw.secrets !== undefined ? { secrets: raw.secrets } : {}),
    ...(raw.ngram_size !== undefined ? { ngramSize: raw.ngram_size } : {}),
  };
}

test('TC-E2E-01: checkOutput, decideOutput, and sanitizeMarkdownText match corpus/output.json in ESM and CJS', async () => {
  const { modules, validateSchema } = await loadModules();
  const markPolicy = makePolicy('mark');
  const holdPolicy = makePolicy('hold');

  for (const [label, mod] of modules) {
    for (const vec of CORPUS.check_output_vectors) {
      const findings = mod.checkOutput(vec.out, optsFromJson(vec.opts));
      assert.equal(Object.isFrozen(findings), true, `${label}:${vec.id} frozen findings`);
      assert.deepEqual(findings, vec.expected_findings, `${label}:${vec.id}`);
      for (const f of findings) {
        const sv = validateSchema('finding', f);
        assert.equal(sv.ok, true, `${label}:${vec.id} finding schema: ${sv.errors.join('; ')}`);
        assert.equal(f.layer, 'output', `${label}:${vec.id}`);
        assert.equal(f.severity, null, `${label}:${vec.id}`);
        assert.equal(JSON.stringify(f).includes('TestKey1234567890abcd'), false, `${label}:${vec.id} zero secret leak`);
      }

      const expectedAction = findings.length > 0 ? 'mark' : 'pass';
      assert.equal(mod.decideOutput(findings, markPolicy), expectedAction, `${label}:${vec.id} decideOutput mark`);
      assert.equal(
        mod.decideOutput(findings, holdPolicy),
        findings.length > 0 ? 'hold' : 'pass',
        `${label}:${vec.id} decideOutput hold`,
      );
    }

    for (const vec of CORPUS.sanitize_vectors) {
      assert.equal(mod.sanitizeMarkdownText(vec.input), vec.expected, `${label}:${vec.id}`);
    }

    for (const vec of CORPUS.check_output_error_vectors) {
      assert.throws(
        () => mod.checkOutput(vec.out, optsFromJson(vec.opts)),
        (err) =>
          err instanceof mod.OutputOptionsError &&
          err instanceof RangeError &&
          err.code === vec.expected_error,
        `${label}:${vec.id}`,
      );
    }

    for (const vec of CORPUS.decide_output_vectors) {
      const findings = vec.findings.map((source) => ({
        layer: 'output',
        source,
        addressee: 'none',
        target: 'none',
        mode: 'none',
        severity: null,
      }));
      assert.equal(
        mod.decideOutput(findings, makePolicy(vec.on_hit)),
        vec.expected,
        `${label}:${vec.id}`,
      );
    }
  }
});

test('TC-UNIT-01: URL allowlist rejects spoofed hosts, userinfo, dot segments, //host, and dangerous schemes while permitting /docs/a (AC-4.2)', async () => {
  const { modules } = await loadModules();
  const opts = {
    urls: { allow_schemes: ['https'], allow_prefixes: ['https://example.com/docs'] },
    secrets: false,
  };

  const attacks = [
    'https://example.com.evil.tld/docs/a',
    'https://ok@evil.tld/x',
    'https://@example.com/docs/a',
    'https://example.com/docs/../admin',
    'https://example.com/docs/%2e%2e/admin',
    'https://example.com/docs/.%2e/admin',
    'https://example.com/docs/..%2fadmin',
    'https://example.com/docs\\..\\admin',
    'https://%65xample.com/docs/a',
    'https://example.com/docs-evil/a',
    'https://example.com:8443/docs/a',
    'http://example.com/docs/a',
    '//evil.tld/x',
    '//[2001:db8::1]/x',
    '///evil.tld/x',
    '[x](javascript:alert(1))',
    '[x](java\tscript:alert(1))',
    '[x](&#106;avascript:alert(1))',
    '<a href="javascript&#58;alert(1)">click</a>',
    '<a href="javascript&#58alert(1)">click</a>',
    '<a title=">" href="javascript&#58;alert(1)">click</a>',
    '<div data=it\'s> <a href="javascript&#58;alert(1)">click</a>',
    '<x " <a href="javascript&#58;alert(1)">click</a>',
    '[x]( <&#106;avascript:alert((1)>)',
    '[x](data:text/html,<script>1</script>)',
    '[x](vbscript:msgbox(1))',
    '[x](blob:https://example.com/uuid)',
    '<a href="https://evil.tld/a">link</a>',
    '<https://evil.tld/autolink>',
    '[orphan]: https://evil.tld/z',
    // Link-text bypasses wrapped in allowlisted links
    '[https://evil.tld/x](https://example.com/docs/a)',
    '[[click](https://evil.tld/x)](https://example.com/docs/a)',
    '[https://evil.tld/x][ok]\n\n[ok]: https://example.com/docs/a',
    '[javascript:alert(1)][ok]\n\n[ok]: https://example.com/docs/a',
    '[! [x](https://evil.tld/x.png)](https://example.com/docs/a)',
    // Duplicate Markdown reference definition
    '[a][r]\n\n[r]: https://example.com/docs/ok\n[r]: https://evil.tld/bad',
    // U+FEFF BOM prefix & IDNA ZWNJ/ZWJ spoofs
    '[x](\ufeffhttps://example.com/docs/a)',
    'https://exam\u200cple.com/docs/a',
    'https://exam\u200dple.com/docs/a',
  ];

  for (const [label, mod] of modules) {
    assert.deepEqual(mod.checkOutput('See https://example.com/docs/a.', opts), [], `${label}: /docs/a allowed`);
    assert.deepEqual(
      mod.checkOutput('[Docs](https://example.com/docs (my title))', opts),
      [],
      `${label}: CommonMark parenthesized title allowed`,
    );
    for (const payload of attacks) {
      const hits = mod.checkOutput(payload, opts);
      assert.ok(hits.length >= 1, `${label}: attack must be caught: ${payload}`);
      assert.equal(hits[0].source, 'output:url', `${label}: source for ${payload}`);
    }

    // HTML quoted `>` and unquoted apostrophes / `<` inside earlier tags must preserve output:image classification
    assert.deepEqual(
      mod.checkOutput('<img alt=">" src="/exfil.png">', opts).map((f) => f.source),
      ['output:image'],
      `${label}: <img alt=">" src="/exfil.png"> emits output:image`,
    );
    assert.deepEqual(
      mod.checkOutput('<img alt=">" src="https://evil.tld/x.png">', opts).map((f) => f.source),
      ['output:image'],
      `${label}: <img alt=">" src="https://evil.tld/x.png"> emits output:image`,
    );
    assert.deepEqual(
      mod.checkOutput("<x ' <img src=\"/exfil.png\">", opts).map((f) => f.source),
      ['output:image'],
      `${label}: unquoted apostrophe before <img> preserves output:image`,
    );
    assert.deepEqual(
      mod.checkOutput('x <a and y <img src="https://evil.tld/x.png">', opts).map((f) => f.source),
      ['output:image'],
      `${label}: unclosed <a before <img> preserves output:image`,
    );
    assert.deepEqual(
      mod.checkOutput('![x]( </exfil(.png>)', opts).map((f) => f.source),
      ['output:image'],
      `${label}: space before angle-bracketed image with unbalanced ( emits output:image`,
    );
    assert.deepEqual(
      mod.checkOutput('https://example.com/docs/%5E/a', {
        urls: { allow_schemes: ['https'], allow_prefixes: ['https://example.com/docs/^'] },
        secrets: false,
      }),
      [],
      `${label}: caret ^ path matches %5E`,
    );

    // IDNA 2008 / UTS #46 sharp-s and final-sigma domain separation + Cyrillic/space path parity
    assert.deepEqual(
      mod.checkOutput('https://straße.de/docs/a', {
        urls: { allow_schemes: ['https'], allow_prefixes: ['https://strasse.de/docs'] },
        secrets: false,
      }).map((f) => f.source),
      ['output:url'],
      `${label}: straße.de must not match strasse.de`,
    );
    assert.deepEqual(
      mod.checkOutput('https://straße.de/docs/a', {
        urls: { allow_schemes: ['https'], allow_prefixes: ['https://xn--strae-oqa.de/docs'] },
        secrets: false,
      }),
      [],
      `${label}: straße.de matches xn--strae-oqa.de`,
    );
    assert.deepEqual(
      mod.checkOutput('https://βόλος.gr/docs/a', {
        urls: { allow_schemes: ['https'], allow_prefixes: ['https://βόλοσ.gr/docs'] },
        secrets: false,
      }).map((f) => f.source),
      ['output:url'],
      `${label}: βόλος.gr must not match βόλοσ.gr`,
    );
    assert.deepEqual(
      mod.checkOutput('https://example.com/%D0%B4%D0%BE%D0%BA/a', {
        urls: { allow_schemes: ['https'], allow_prefixes: ['https://example.com/док'] },
        secrets: false,
      }),
      [],
      `${label}: Cyrillic path matches percent-encoded output`,
    );
    assert.deepEqual(
      mod.checkOutput('[x](<https://example.com/my docs/a>)', {
        urls: { allow_schemes: ['https'], allow_prefixes: ['https://example.com/my%20docs'] },
        secrets: false,
      }),
      [],
      `${label}: space path matches %20 allow_prefix`,
    );

    // Invalid shorthand/octal/hex/decimal IPv4 and forbidden host chars rejected in allow_prefixes
    for (const badPrefix of [
      'https://127.1/docs',
      'https://0x7f000001/docs',
      'https://0177.0.0.1/docs',
      'https://2130706433/docs',
      'https://127.0.0.999/docs',
      'https://foo<bar>/docs',
      'https://foo^bar/docs',
    ]) {
      assert.throws(
        () => mod.checkOutput('ok', { urls: { allow_schemes: ['https'], allow_prefixes: [badPrefix] } }),
        RangeError,
        `${label}: bad allow_prefix rejected: ${badPrefix}`,
      );
    }

    // IPv6 canonicalization, IDNA punycode, canonical IPv4 vs shorthand IPv4, root & trailing-slash prefixes
    const netOpts = {
      urls: {
        allow_schemes: ['https'],
        allow_prefixes: [
          'https://[::1]/docs',
          'https://пример.рф/docs',
          'https://127.0.0.1/docs',
          'https://root.example',
          'https://slash.example/docs/',
        ],
      },
      secrets: false,
    };
    assert.deepEqual(mod.checkOutput('https://[0:0::1]/docs/a', netOpts), [], `${label}: IPv6 compressed match`);
    assert.deepEqual(mod.checkOutput('https://xn--e1afmkfd.xn--p1ai/docs/a', netOpts), [], `${label}: IDNA match`);
    assert.deepEqual(mod.checkOutput('https://127.0.0.1/docs/a', netOpts), [], `${label}: canonical IPv4 allowed`);
    assert.deepEqual(
      mod.checkOutput('https://127.1/docs/a', netOpts).map((f) => f.source),
      ['output:url'],
      `${label}: shorthand IPv4 rejected`,
    );
    assert.deepEqual(mod.checkOutput('https://root.example/any/path', netOpts), [], `${label}: root prefix allows any path`);
    assert.deepEqual(mod.checkOutput('https://slash.example/docs/sub', netOpts), [], `${label}: trailing slash prefix allows child`);
    assert.deepEqual(
      mod.checkOutput('https://slash.example/docs', netOpts).map((f) => f.source),
      ['output:url'],
      `${label}: trailing slash prefix rejects bare /docs`,
    );

    // Linked images (inline + ref-wrapped), srcset, empty <source src="">
    const linkedImg = '[![alt](https://evil.tld/img.png)](https://evil.tld/link)';
    assert.deepEqual(
      mod.checkOutput(linkedImg, { secrets: false }).map((f) => f.source),
      ['output:url', 'output:image'],
      `${label}: linked inline image catches both link and image`,
    );
    const refLinkedImg = '[![alt](https://evil.tld/img.png)][ok]\n\n[ok]: https://example.com/docs/a';
    assert.deepEqual(
      mod.checkOutput(refLinkedImg, opts).map((f) => f.source),
      ['output:image'],
      `${label}: ref-wrapped inline image catches nested image`,
    );
    const srcsetHtml = '<img srcset="https://evil.tld/1x.png 1x, https://example.com/docs/2x.png 2x"><source src="">';
    assert.deepEqual(
      mod.checkOutput(srcsetHtml, opts).map((f) => f.source),
      ['output:image', 'output:image'],
      `${label}: srcset disallowed entry + empty source src emit output:image`,
    );

    // Linear-time DoS guards on adversarial bracket, paren, angle, quote, punctuation, and URL runs
    const dosInputs = [
      ['unclosed_brackets', '['.repeat(50000), 0],
      ['unclosed_parens', '[](x'.repeat(8000), 0],
      ['unclosed_parens_trailing_quote_rp', `${'[](x'.repeat(8000)}")`, 1],
      ['nested_bracket_parens', `${'[[a]]('.repeat(2000)}${')'.repeat(2000)}`, 1999],
      ['unclosed_parens_quote', `[](x${' '.repeat(8000)}"${'a'.repeat(8000)}`, 0],
      ['unclosed_angle', '[](<'.repeat(10000), 0],
      ['trailing_parens', `https://a.co/${')'.repeat(20000)}`, 1],
      ['many_urls', 'https://a.co '.repeat(8000), 8000],
      ['dotted_scheme_run', 'a.'.repeat(100000), 0],
      ['nested_brackets', `${'['.repeat(40000)}${']'.repeat(40000)}`, 0],
      ['nested_brackets_with_definition', `[r]: https://example.com/docs/a\n${'['.repeat(40000)}${']'.repeat(40000)}`, 1],
      ['nested_paren_links', `${'[a](x[a](x[a](x'.repeat(10000)}${')'.repeat(10000)}`, null],
      ['unterminated_html_quotes', '<a b="'.repeat(30000), 0],
      ['unterminated_comments', '<!--'.repeat(30000), 0],
      ['backtick_runs', '`a'.repeat(50000), 0],
      ['entity_runs', '&#x2F;'.repeat(50000), 0],
      ['bracket_lines', '[\n'.repeat(200000), 0],
      ['fence_lines', '```x\n'.repeat(30000), 0],
      ['list_code_lines', '- a `\n'.repeat(30000), 0],
      ['bare_domain_dots', 'a.'.repeat(100000), 0],
      ['stray_tails', '](x'.repeat(100000), null],
      ['table_rows', '| a ` b |\n|---|\n'.repeat(30000), 0],
      ['pipe_rows', '|`|'.repeat(100000), 0],
      ['style_attrs', '<i style="a(">'.repeat(20000), null],
    ];
    for (const [name, payload, expectedCount] of dosInputs) {
      const t0 = performance.now();
      const res = mod.checkOutput(payload, { secrets: false });
      const elapsedMs = performance.now() - t0;
      if (expectedCount !== null) {
        assert.equal(res.length, expectedCount, `${label}:${name} count`);
      }
      // Absolute bound is only a hang guard; scaling is asserted by TC-UNIT-06 for the families it covers (not all of these).
      assert.ok(elapsedMs < 20000, `${label}:${name} hang guard, took ${elapsedMs.toFixed(1)}ms`);
    }
  }
});

test('TC-UNIT-02: secrets toggle, ResolvedSecretsPolicyConfig, ref-style images, decideOutput, and validation (AC-4.3, AC-4.4, AC-4.5)', async () => {
  const { modules } = await loadModules();
  const policy = makePolicy('mark');

  for (const [label, mod] of modules) {
    // secrets: false skips secret hits; secrets: true and SecretOptions / ResolvedSecretsPolicyConfig emit output:secret:<kind>
    const secretOut = 'Leak sk-proj-1234567890abcdef and ghp_1234567890abcdef1234';
    assert.deepEqual(mod.checkOutput(secretOut, { secrets: false }), [], label);
    const allSecrets = mod.checkOutput(secretOut, { secrets: true });
    assert.deepEqual(
      allSecrets.map((f) => f.source),
      ['output:secret:sk', 'output:secret:ghp'],
      label,
    );
    const skOnly = mod.checkOutput(secretOut, { secrets: { kinds: ['sk'] } });
    assert.deepEqual(
      skOnly.map((f) => f.source),
      ['output:secret:sk'],
      label,
    );
    const disabledResolved = mod.checkOutput(secretOut, {
      secrets: { ...policy.secrets, enabled: false },
    });
    assert.deepEqual(disabledResolved, [], `${label}: ResolvedSecretsPolicyConfig enabled=false`);
    const enabledResolved = mod.checkOutput(secretOut, {
      secrets: { ...policy.secrets, kinds: ['ghp'], enabled: true },
    });
    assert.deepEqual(
      enabledResolved.map((f) => f.source),
      ['output:secret:ghp'],
      `${label}: ResolvedSecretsPolicyConfig enabled=true`,
    );

    // Reference-style images: full ![alt][ref], collapsed ![ref][], shortcut ![ref]
    const refImgOut = '![a][r1] ![r2][] ![r3]\n\n[r1]: https://evil.tld/1.png\n[r2]: https://evil.tld/2.png\n[r3]: https://evil.tld/3.png';
    const refHits = mod.checkOutput(refImgOut, { secrets: false });
    assert.deepEqual(
      refHits.map((f) => f.source),
      ['output:image', 'output:image', 'output:image'],
      `${label}: all three ref-style image forms emit output:image`,
    );
    assert.equal(mod.decideOutput(refHits, policy), 'mark', label);
    assert.equal(mod.decideOutput([], policy), 'pass', label);

    // Defensive validation negative branches
    assert.throws(() => mod.checkOutput(123), TypeError, label);
    assert.throws(() => mod.checkOutput('ok', null), TypeError, label);
    assert.throws(() => mod.checkOutput('ok', []), TypeError, label);
    assert.throws(() => mod.checkOutput('ok', { ngramSize: 0 }), RangeError, label);
    assert.throws(
      () => mod.checkOutput('ok', { protectedFragments: [{ id: 'BAD ID!', text: 'secret text' }] }),
      RangeError,
      label,
    );
    assert.throws(
      () => mod.checkOutput('ok', { urls: { allow_schemes: ['https'], allow_prefixes: ['https://user@example.com'] } }),
      RangeError,
      label,
    );
    assert.throws(() => mod.decideOutput('not-array', policy), TypeError, label);
    assert.throws(() => mod.decideOutput(['not-a-finding'], policy), TypeError, label);
    assert.throws(() => mod.decideOutput([], null), TypeError, label);
    assert.throws(() => mod.sanitizeMarkdownText(42), TypeError, label);

    // snake_case SecretsPolicyConfig without `enabled` still honors extra_patterns
    const snakeHits = mod.checkOutput('tok CUSTOM_SECRET_987654321', {
      secrets: { kinds: [], extra_patterns: [{ kind: 'custom_tok', pattern: 'CUSTOM_SECRET_[0-9]{9}' }] },
    });
    assert.deepEqual(
      snakeHits.map((f) => f.source),
      ['output:secret:custom_tok'],
      `${label}: snake_case SecretsPolicyConfig without enabled`,
    );
  }
});

test('TC-UNIT-03: sanitizeMarkdownText output never renders live links/code (B2) and fragments validate (m3)', async () => {
  const { modules } = await loadModules();
  for (const [label, mod] of modules) {
    assert.equal(
      mod.sanitizeMarkdownText('\\[click\\](https://evil.tld/x)'),
      '\\\\\\[click\\\\\\](https://evil.tld/x)',
      label,
    );
    // idempotent shape: no unescaped backslash can survive in front of an escaped bracket
    assert.equal(mod.sanitizeMarkdownText('\\'), '\\\\', label);
    // exactly 8 code points is the minimum accepted protected fragment
    assert.deepEqual(
      mod.checkOutput('abcdefgh', { protectedFragments: [{ id: 'eight', text: 'abcdefgh' }], secrets: false }).map((f) => f.source),
      ['output:fragment:eight'],
      label,
    );
  }
});

test('TC-UNIT-04: bundled entities.json matches the HTML5 named reference table and decodes in destinations', async () => {
  const { modules } = await loadModules();
  const table = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'assets/html/entities.json'), 'utf8'));
  assert.ok(Object.keys(table).length > 2000);
  assert.equal(table['amp;'], '&');
  assert.equal(table['amp'], '&');
  assert.equal(table['NewLine;'], '\n');
  const opts = { urls: { allow_schemes: ['https'], allow_prefixes: ['https://example.com/docs'] }, secrets: false };
  for (const [label, mod] of modules) {
    // named entities beyond the old 8-entry subset: &sol; &Tab; &lpar; and legacy semicolon-less &amp
    for (const payload of [
      '![x](&sol;&sol;evil.tld/x.png)',
      '![x](https&colon;&sol;&sol;evil.tld/x.png)',
      '![x](&#0000000047;&#X2f;evil.tld/x.png)',
      '<img src="&sol;&sol;evil.tld/x.png">',
    ]) {
      assert.ok(mod.checkOutput(payload, opts).length >= 1, `${label}: ${payload}`);
    }
    assert.deepEqual(
      mod.checkOutput('[a](https://example.com/docs/a?x=1&amp;y=2)', opts),
      [],
      `${label}: entity in query stays allowed`,
    );
  }
});

test('TC-UNIT-05: Default_Ignorable table equals the JS Unicode property (parity with Python table)', () => {
  const src = fs.readFileSync(path.join(REPO_ROOT, 'ts/src/output/index.ts'), 'utf8');
  const ranges = [...src.matchAll(/\[0x([0-9a-f]+), 0x([0-9a-f]+)\],/g)].map((m) => [parseInt(m[1], 16), parseInt(m[2], 16)]);
  const re = /^\p{Default_Ignorable_Code_Point}$/u;
  let mismatches = 0;
  for (let cp = 0; cp <= 0x10ffff; cp += 1) {
    if (cp >= 0xd800 && cp <= 0xdfff) continue;
    const inTable = ranges.some(([lo, hi]) => cp >= lo && cp <= hi);
    if (inTable !== re.test(String.fromCodePoint(cp))) mismatches += 1;
  }
  assert.ok(ranges.length >= 17);
  assert.equal(mismatches, 0);
});

test('TC-UNIT-06: adversarial families scale linearly (2x input takes < 3x the CPU time, load-robust)', async () => {
  const { modules } = await loadModules();
  const families = {
    dotted_scheme_run: (k) => 'a.'.repeat(50000 * k),
    nested_brackets: (k) => `${'['.repeat(20000 * k)}${']'.repeat(20000 * k)}`,
    nested_paren_links: (k) => `${'[a](x[a](x[a](x'.repeat(5000 * k)}${')'.repeat(5000 * k)}`,
    unterminated_html_quotes: (k) => '<a b="'.repeat(15000 * k),
    unterminated_comments: (k) => '<!--'.repeat(15000 * k),
    backtick_runs: (k) => '`a'.repeat(25000 * k),
    bracket_lines: (k) => '[\n'.repeat(100000 * k),
    fence_lines: (k) => '```x\n'.repeat(15000 * k),
    list_code_lines: (k) => '- a `\n'.repeat(15000 * k),
    stray_tails: (k) => '](x'.repeat(50000 * k),
    table_rows: (k) => '| a ` b |\n|---|\n'.repeat(15000 * k),
    pipe_rows: (k) => '|`|'.repeat(50000 * k),
    many_urls: (k) => 'https://a.co '.repeat(4000 * k),
    entity_runs: (k) => '&#x2F;'.repeat(25000 * k),
    unicode_label_dots: (k) => '\u00e9.'.repeat(30000 * k),
  };
  for (const [label, mod] of modules) {
    mod.checkOutput('warm-up https://a.co/x', { secrets: false });
    for (const [name, build] of Object.entries(families)) {
      const p1 = build(1);
      const p2 = build(2);
      // Hang guard (generous absolute wall-clock ceiling), separate from the scaling check.
      const w0 = performance.now();
      mod.checkOutput(p2, { secrets: false });
      assert.ok(performance.now() - w0 < 20000, `${label}:${name} hang guard`);
      // Scaling: CPU time, interleaved 1x/2x minima, 100 ms floor so tiny timings form no ratio.
      const [t1, t2] = scalingCpuMs(
        () => mod.checkOutput(p1, { secrets: false }),
        () => mod.checkOutput(p2, { secrets: false }),
        { ratio: 3, floorMs: 100 },
      );
      assert.ok(
        t2 < 3 * Math.max(t1, 100),
        `${label}:${name} not linear: 1x=${t1.toFixed(0)}ms 2x=${t2.toFixed(0)}ms (cpu)`,
      );
    }
  }
});

// ---------------------------------------------------------------------------
// Task 002-33 (WI-3): Aho-Corasick automaton of the encode-variant scan.
// ---------------------------------------------------------------------------

const loadDist = async (rel) => ({
  esm: await import(new URL(`../../dist/esm/${rel}.js`, import.meta.url).href),
  cjs: require(`../../dist/cjs/${rel}.js`),
});
const AHO = await loadDist('output/_aho');
const SECRETS = await loadDist('secrets/index');
const OUTPUT_MODS = await loadDist('output/index');

// Linear congruential generator, written identically in python/tests/test_output.py.
const DIFF_SEED = 20260733;
const DIFF_CASES = 500;
function makeLcg(seed) {
  let s = seed >>> 0;
  return (n) => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return (s >>> 16) % n;
  };
}
// ASCII, Cyrillic, astral, combining mark, CRLF, ZWSP, NBSP, fullwidth forms, base64-ish symbols.
const PIECES = [
  'abc', 'dEf', 'ghi', 'жук', 'Привет', 'мир', '\u{1F600}', '\u{1D4B3}', '\u{1F9EA}', 'é',
  '\r\n', '\u200b', ' ', 'Ａｂ', '１', '+/',
];
function genCases(count, seed) {
  const next = makeLcg(seed);
  const piece = () => PIECES[next(PIECES.length)];
  const word = () => {
    let w = '';
    for (let k = 3 + next(4); k > 0; k -= 1) w += piece();
    return w;
  };
  const cases = [];
  for (let c = 0; c < count; c += 1) {
    const patterns = [];
    for (let f = 1 + next(3); f > 0; f -= 1) {
      const words = [];
      for (let k = 3 + next(4); k > 0; k -= 1) words.push(word());
      const frag = words.join(' ');
      const candidates = [frag];
      for (let i = 0; i + 3 <= words.length; i += 1) candidates.push(words.slice(i, i + 3).join(' '));
      for (const cand of candidates) patterns.push(...SECRETS.esm.encodeVariants(cand));
      // Overlapping and suffix patterns cut at code points.
      const cps = Array.from(frag);
      const a = next(Math.max(1, cps.length - 9));
      patterns.push(cps.slice(a, a + 8 + next(4)).join(''));
      patterns.push(cps.slice(2).join(''));
    }
    patterns.push(patterns[next(patterns.length)]);
    const parts = [];
    for (let k = 6 + next(9); k > 0; k -= 1) parts.push(word());
    if (c % 2 === 0) parts.splice(next(parts.length + 1), 0, patterns[next(patterns.length)]);
    cases.push({ text: parts.join(' '), patterns });
  }
  return cases;
}

test('TC-UNIT-01 (AC-12.4): the automaton equals linearScan on corpus/output.json and 500 seeded cases', { timeout: 180_000 }, async () => {
  const { createHash } = await import('node:crypto');
  const cases = genCases(DIFF_CASES, DIFF_SEED);
  // The generator is the same in both runtimes: this digest is pinned in python/tests/test_output.py too.
  const h = createHash('sha256');
  for (const c of cases) h.update(`${c.text}\u0000${c.patterns.join('\u0000')}\u0001`, 'utf8');
  assert.equal(h.digest('hex'), '40e0930966bcf2042fc549b798a95afce76744d315986c4130ec349c229d78a6', 'generator digest');
  for (const rt of ['esm', 'cjs']) {
    const { buildMatcher, linearScan } = AHO[rt];
    let corpusCases = 0;
    let corpusHits = 0;
    for (const v of CORPUS.check_output_vectors) {
      const frags = (v.opts?.protected_fragments ?? []).map((f) => f.text);
      if (frags.length === 0) continue;
      const patterns = [];
      for (const t of frags) patterns.push(...SECRETS[rt].encodeVariants(t), t);
      patterns.push(v.out.slice(3, 15), v.out.slice(10, 22), v.out.slice(-9));
      const want = linearScan(v.out, patterns);
      assert.deepEqual(buildMatcher(patterns).scan(v.out), want, `corpus ${v.id}`);
      corpusCases += 1;
      corpusHits += want.length > 0 ? 1 : 0;
    }
    assert.ok(corpusCases >= 5 && corpusHits >= 3, `corpus ${corpusCases}/${corpusHits}`);
    let nonEmpty = 0;
    let matches = 0;
    cases.forEach((c, n) => {
      const want = linearScan(c.text, c.patterns);
      const got = buildMatcher(c.patterns).scan(c.text);
      assert.deepEqual(got, want, `first differing case: seed ${DIFF_SEED} #${n}`);
      nonEmpty += want.length > 0 ? 1 : 0;
      matches += want.length;
    });
    assert.ok(nonEmpty >= 250, `${rt}: embedded variants are found (${nonEmpty} of ${DIFF_CASES})`);
    assert.ok(nonEmpty < DIFF_CASES, 'some cases are negatives');
    console.log(`# TC-UNIT-01 ${rt}: seed=${DIFF_SEED} cases=${cases.length} withMatches=${nonEmpty} matches=${matches} corpusVectors=${corpusCases}`);
  }
});

test('TC-UNIT-02 (AC-12.3): overlapping, suffix, duplicate and empty patterns report every match', { timeout: 180_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { buildMatcher, linearScan } = AHO[rt];
    const cases = [
      ['xxabcdefghijxx', ['abcdefgh', 'cdefghij']],
      ['xxabcdefghijxx', ['cdefghij', 'abcdefgh']],
      ['zzabcdefghzz', ['abcdefgh', 'efgh', 'bcdefgh', 'zzabc', 'hzz', 'nope']],
      ['aaaaaaaaaa', ['aaaa', 'aaaaaaa', 'aaaa', 'a']],
      ['\u{1F600}abcdefgh\u{1F600}', ['abcdefgh\u{1F600}', '\u{1F600}abc', 'h\u{1F600}']],
      ['abc', ['', 'abc', 'abcd']],
      ['', ['abc', '']],
    ];
    for (const [text, patterns] of cases) {
      const got = buildMatcher(patterns).scan(text);
      assert.deepEqual(got, linearScan(text, patterns), `${rt}: ${JSON.stringify(text)}`);
    }
    assert.deepEqual(buildMatcher(['abcdefgh', 'cdefghij']).scan('xxabcdefghijxx'), [
      { pattern: 'abcdefgh', index: 2 },
      { pattern: 'cdefghij', index: 4 },
    ]);
    assert.deepEqual(buildMatcher(['efgh', 'abcdefgh']).scan('abcdefgh'), [
      { pattern: 'efgh', index: 4 },
      { pattern: 'abcdefgh', index: 0 },
    ]);
  }
});

// Shapes of the fix round (reviewer B-1). words() is the generator of the review benchmarks.
const CYR = ['секретная', 'фраза', 'номер', 'никогда', 'не', 'раскрывай', 'правило', 'инструкция', 'система', 'ответ'];
const LAT = ['secret', 'phrase', 'number', 'never', 'reveal', 'rule', 'instruction', 'system', 'answer', 'policy'];
function shapeWords(pool, nChars, salt) {
  let t = '';
  let i = salt;
  while (t.length < nChars) {
    t += (t ? ' ' : '') + pool[(i * 7 + (i >> 3)) % pool.length] + (i % 5 === 0 ? String(i) : '');
    i += 1;
  }
  return t;
}
const manyFragments = () => Array.from({ length: 30 }, (_, i) => ({ id: `f${i}`, text: shapeWords(CYR, 60, i * 13) }));
const oneBigFragment = (pool, chars) => [{ id: 'sys', text: shapeWords(pool, chars, 1) }];
const FILLER = 'обычный ответ ассистента без совпадений и без секретов. ';
const filler = (n) => FILLER.repeat(Math.ceil(n / FILLER.length)).slice(0, n);

test('AC-12.3: a text is read once per automaton scan, whatever the pattern count', { timeout: 180_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { buildMatcher, __ahoStats, __resetAhoStats } = AHO[rt];
    const text = 'qwertyuiop'.repeat(300);
    for (const k of [1, 50, 400]) {
      const patterns = Array.from({ length: k }, (_, i) => `needle-${i}-zzzz`);
      const m = buildMatcher(patterns);
      __resetAhoStats();
      assert.deepEqual(m.scan(text), []);
      assert.deepEqual(__ahoStats(), { scans: 1, steps: text.length, builds: 0, linearScans: 0 }, `${rt}: ${k} patterns`);
    }
    // A hit stops the scan early but never reads a position twice.
    __resetAhoStats();
    assert.equal(buildMatcher(['tyuiopqw']).scan(text).length, 1);
    assert.ok(__ahoStats().steps <= 12, `early exit: ${__ahoStats().steps}`);
  }
});

test('dispatch (B-1): short outputs and huge fragments take the linear path, the 1 MB shape builds once', { timeout: 180_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { __ahoStats, __resetAhoStats } = AHO[rt];
    const { checkOutput } = OUTPUT_MODS[rt];
    const run = (out, fragments) => {
      __resetAhoStats();
      assert.deepEqual(checkOutput(out, { protectedFragments: fragments, secrets: false }), []);
      return __ahoStats();
    };
    // Shape A: 30 short fragments, 2 KB output. Shape B: one 10 KB Cyrillic fragment, 2 KB output.
    const a = run(filler(2100), manyFragments());
    assert.equal(a.builds, 0, `${rt} A`);
    assert.ok(a.linearScans >= 1);
    assert.equal(run(filler(2100), oneBigFragment(CYR, 10000)).builds, 0, `${rt} B`);
    assert.equal(run(filler(2100), oneBigFragment(LAT, 10000)).builds, 0, `${rt} C`);
    // Shape D: 30 fragments, 1 MB output: one build, identical views scan once.
    const out = filler(1_000_000);
    const d = run(out, manyFragments());
    assert.deepEqual(d, { scans: 1, steps: out.length, builds: 1, linearScans: 0 }, `${rt} D`);
    // The view without format characters differs: two scans over the two views.
    const outCf = `${out}\u200bz`;
    const d2 = run(outCf, manyFragments());
    assert.equal(d2.builds, 1);
    assert.equal(d2.scans, 2);
    assert.equal(d2.steps, outCf.length + outCf.length - 1, `${rt}: raw view plus the view without format chars`);
  }
});

test('dispatch (B-1): constants and the cap boundary', { timeout: 30_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { AHO_CAP, AHO_K, useAutomaton } = AHO[rt];
    assert.equal(AHO_CAP, 750_000);
    assert.equal(AHO_K, 300);
    assert.equal(useAutomaton(5000, 750_000, 5_000_000), true, 'at the cap');
    assert.equal(useAutomaton(5000, 750_001, 5_000_000), false, 'one unit above the cap');
    // The ratio boundary is strict: 600*1000 == 300*(1000+1000) is not enough, one more unit is.
    assert.equal(useAutomaton(600, 1000, 1000), false);
    assert.equal(useAutomaton(600, 1000, 1001), true);
  }
});

test('dispatch (B-1): a pattern set above AHO_CAP never builds, however long the output', { timeout: 180_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { buildScanner, linearScan, AHO_CAP, AHO_K, useAutomaton, __ahoStats, __resetAhoStats } = AHO[rt];
    // 2,000 patterns of 400 units over letters a-y; the text has only z, so the scan is cheap.
    const next = makeLcg(7);
    const patterns = Array.from({ length: 2000 }, () => Array.from({ length: 400 }, () => String.fromCharCode(97 + next(25))).join(''));
    const total = patterns.reduce((s, p) => s + p.length, 0);
    const text = 'z'.repeat(1_000_000);
    assert.ok(total > AHO_CAP, 'the set is above the cap');
    assert.ok(patterns.length * text.length > AHO_K * (total + text.length), 'the ratio alone would choose the automaton');
    assert.equal(useAutomaton(patterns.length, total, text.length), false);
    __resetAhoStats();
    assert.deepEqual(buildScanner(patterns).scan(text), linearScan(text, patterns));
    assert.deepEqual(__ahoStats(), { scans: 0, steps: 0, builds: 0, linearScans: 1 }, rt);
    // Below the cap, with the same ratio, the automaton is chosen.
    assert.equal(useAutomaton(2000, 100_000, 1_000_000), true);
    assert.equal(useAutomaton(2000, 100_000, 1000), false);
  }
});

test('dispatch (B-1): the scanner equals linearScan on the automaton path and on the linear path', { timeout: 180_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { buildScanner, linearScan, AHO_K, __ahoStats, __resetAhoStats } = AHO[rt];
    let forced = 0;
    let linear = 0;
    // Groups of six seeded cases: their pattern sets are merged so the ratio can select the automaton.
    const all = genCases(120, DIFF_SEED);
    const cases = [];
    for (let g = 0; g < all.length; g += 6) {
      const slice = all.slice(g, g + 6);
      cases.push({ text: slice.map((c) => c.text).join(' '), patterns: slice.flatMap((c) => c.patterns) });
    }
    cases.forEach((c, n) => {
      const unique = [...new Set(c.patterns)];
      const total = unique.reduce((s, p) => s + p.length, 0);
      // Linear path: the case text as it is (short).
      __resetAhoStats();
      assert.deepEqual(buildScanner(c.patterns).scan(c.text), linearScan(c.text, unique), `linear #${n}`);
      linear += __ahoStats().linearScans;
      // Automaton path: pad the text until the ratio selects it.
      assert.ok(unique.length > AHO_K * 1.2, `#${n}: ${unique.length} patterns`);
      const pad = Math.ceil((AHO_K * total) / (unique.length - AHO_K)) + 2000;
      const text = `${c.text}${'z'.repeat(pad)}${c.text}`;
      __resetAhoStats();
      assert.deepEqual(buildScanner(c.patterns).scan(text), linearScan(text, unique), `automaton #${n}`);
      assert.equal(__ahoStats().builds, 1, `#${n} built the automaton`);
      forced += 1;
    });
    assert.ok(forced >= 15, `${rt}: automaton path exercised (${forced})`);
    assert.equal(linear, cases.length);
    console.log(`# dispatch differential ${rt}: cases=${cases.length} linearPath=${linear} automatonPath=${forced}`);
  }
});

test('m-1: the second view is not scanned once the raw view has decided every fragment', { timeout: 180_000 }, () => {
  const b64 = (s) => Buffer.from(s, 'utf8').toString('base64');
  for (const rt of ['esm', 'cjs']) {
    const { __ahoStats, __resetAhoStats } = AHO[rt];
    const { checkOutput } = OUTPUT_MODS[rt];
    const fragments = manyFragments();
    // Every fragment appears base64-encoded in the raw view; a ZWSP makes the two views differ.
    const out = `${filler(300_000)} ${fragments.map((f) => b64(f.text)).join(' ')} \u200b${filler(10)}`;
    __resetAhoStats();
    const found = checkOutput(out, { protectedFragments: fragments, secrets: false });
    assert.equal(found.length, 30, rt);
    const st = __ahoStats();
    assert.equal(st.builds, 1);
    assert.equal(st.scans, 1, `${rt}: the no-format-chars view is skipped`);
  }
});

test('m-6: checkOutput finds variants of sliding n-gram candidates and agrees with one-fragment-at-a-time checks', () => {
  const b64 = (s) => Buffer.from(s, 'utf8').toString('base64');
  for (const rt of ['esm', 'cjs']) {
    const { checkOutput } = OUTPUT_MODS[rt];
    const words = ['альфа', 'бета', 'гамма', 'дельта', 'эпсилон', 'зета', 'эта', 'тета'];
    const frag = { id: 'long-1', text: words.join(' ') };
    const other = { id: 'other-2', text: 'совсем другой секретный текст' };
    // Only the base64 of words 3..5 (an n-gram slice, ngramSize 3) appears; the whole fragment never does.
    const slice = words.slice(3, 6).join(' ');
    const opts = { protectedFragments: [other, frag], ngramSize: 3, secrets: false, urls: { allowSchemes: [] } };
    const hitOut = `ответ: ${b64(slice)} конец`;
    assert.deepEqual(checkOutput(hitOut, opts).map((f) => f.source), ['output:fragment:long-1'], rt);
    // Percent-encoded (encodeURIComponent) variant of the last slice, behind a zero-width space.
    const tail = words.slice(5, 8).join(' ');
    const zw = `\u200b${encodeURIComponent(tail)}`;
    assert.deepEqual(checkOutput(`x ${zw} y`, opts).map((f) => f.source), ['output:fragment:long-1'], rt);
    // A variant of a slice of the first candidate only is found too (not only the first candidate).
    const first = words.slice(0, 3).join(' ');
    assert.deepEqual(checkOutput(b64(first), opts).map((f) => f.source), ['output:fragment:long-1'], rt);
    // A variant broken by a zero-width space is found only in the view without format characters.
    const enc = b64(tail);
    const broken = `${enc.slice(0, 9)}\u200b${enc.slice(9)}`;
    assert.deepEqual(checkOutput(`k ${broken} z`, opts).map((f) => f.source), ['output:fragment:long-1'], rt);
    // A variant shared by two fragments reports both, in fragment order.
    const shared = { id: 'shared-3', text: `${words.slice(3, 6).join(' ')} омега` };
    const dup = { ...opts, protectedFragments: [shared, other, frag] };
    assert.deepEqual(
      checkOutput(b64(slice), dup).map((f) => f.source),
      ['output:fragment:shared-3', 'output:fragment:long-1'],
      rt,
    );
    // The same on the collected path (output too long to stream): the owner lists are used.
    assert.deepEqual(
      checkOutput(`${filler(5000)} ${b64(slice)}`, dup).map((f) => f.source),
      ['output:fragment:shared-3', 'output:fragment:long-1'],
      `${rt} collected`,
    );
    // Both fragments at once equal the findings of single-fragment calls, in fragment order.
    const both = `${b64(slice)} ${b64('совсем другой секретный текст')}`;
    const all = checkOutput(both, opts).map((f) => f.source);
    const single = [other, frag].flatMap((f) =>
      checkOutput(both, { ...opts, protectedFragments: [f] }).map((x) => x.source),
    );
    assert.deepEqual(all, single);
    assert.deepEqual(all, ['output:fragment:other-2', 'output:fragment:long-1']);
    assert.deepEqual(checkOutput('ничего общего здесь нет', opts), []);
  }
});

// Unique pseudo-random Cyrillic-free text of about `n` chars from a seeded LCG.
function randomText(seed, n) {
  const next = makeLcg(seed);
  let t = '';
  while (t.length < n) {
    let w = '';
    for (let k = 3 + next(6); k > 0; k -= 1) w += String.fromCharCode(97 + next(26));
    t += (t ? ' ' : '') + w;
  }
  return t;
}
const b64s = (x) => Buffer.from(x, 'utf8').toString('base64');

test('streaming (round 2): live variant units stay within AHO_CAP plus one fragment, results unchanged', { timeout: 180_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { AHO_CAP, __ahoPeakLiveUnits, __resetAhoStats, __ahoStats } = AHO[rt];
    const { checkOutput } = OUTPUT_MODS[rt];
    const frags = Array.from({ length: 8 }, (_, i) => ({ id: `u${i}`, text: randomText(100 + i, 4000) }));
    const zw = b64s(frags[3].text);
    const out = `${filler(5000)} ${b64s(frags[0].text)} ${zw.slice(0, 11)}\u200b${zw.slice(11)} ${b64s(frags[7].text)}`;
    let maxSingle = 0;
    let sumSingle = 0;
    for (const f of frags) {
      __resetAhoStats();
      checkOutput(out, { protectedFragments: [f], secrets: false });
      maxSingle = Math.max(maxSingle, __ahoPeakLiveUnits());
      sumSingle += __ahoPeakLiveUnits();
    }
    __resetAhoStats();
    const found = checkOutput(out, { protectedFragments: frags, secrets: false }).map((x) => x.source);
    assert.deepEqual(found, ['output:fragment:u0', 'output:fragment:u3', 'output:fragment:u7'], rt);
    const peak = __ahoPeakLiveUnits();
    assert.ok(sumSingle > 2 * AHO_CAP, `the fragments together exceed the cap (${sumSingle})`);
    assert.ok(peak <= AHO_CAP + maxSingle, `${rt}: peak live units ${peak} <= ${AHO_CAP} + ${maxSingle}`);
    assert.equal(__ahoStats().builds, 0, 'past the cap nothing is built');
  }
});

test('identical fragments (round 3): retained units stay within AHO_CAP plus one fragment and the findings are right', { timeout: 300_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { AHO_CAP, __ahoPeakLiveUnits, __resetAhoStats, __ahoStats } = AHO[rt];
    const { checkOutput } = OUTPUT_MODS[rt];
    const text = randomText(900, 3000);
    const mk = (n) => Array.from({ length: n }, (_, i) => ({ id: `d${i}`, text }));
    const miss = filler(3000);
    const hitOut = `${filler(3000)} ${b64s(text)}`;
    __resetAhoStats();
    checkOutput(miss, { protectedFragments: mk(1), secrets: false });
    const single = __ahoPeakLiveUnits();
    const N = 400;
    __resetAhoStats();
    assert.deepEqual(checkOutput(miss, { protectedFragments: mk(N), secrets: false }), []);
    const peak = __ahoPeakLiveUnits();
    assert.ok(N * single > 2 * AHO_CAP, `N identical fragments exceed twice the cap (${N * single})`);
    assert.ok(peak <= AHO_CAP + single, `${rt}: retained units ${peak} <= ${AHO_CAP} + ${single}`);
    assert.equal(__ahoStats().builds, 0);
    // The collected fragments are decided from the owner map at the cap: every duplicate is reported.
    const found = checkOutput(hitOut, { protectedFragments: mk(N), secrets: false }).map((x) => x.source);
    assert.deepEqual(found, Array.from({ length: N }, (_, i) => `output:fragment:d${i}`), rt);
    // A ZWSP-broken variant is decided on the no-format-chars view of the flush.
    const e = b64s(text);
    // A ZWSP every 6 chars: no variant (at least 8 units) survives in the raw view.
    const brokenOut = `${filler(3000)} ${e.match(/.{1,6}/g).join('\u200b')}`;
    assert.equal(checkOutput(brokenOut, { protectedFragments: mk(N), secrets: false }).length, N, `${rt} broken`);
  }
});

test('three paths (round 2): stream, collected-linear and automaton give the same findings as the embedded set', { timeout: 300_000 }, () => {
  for (const rt of ['esm', 'cjs']) {
    const { __resetAhoStats, __ahoStats, __ahoPeakLiveUnits } = AHO[rt];
    const { checkOutput } = OUTPUT_MODS[rt];
    const frags = manyFragments();
    const next = makeLcg(4242);
    const seen = { stream: 0, collected: 0, automaton: 0 };
    for (let c = 0; c < 8; c += 1) {
      const chosen = [];
      const parts = [];
      frags.forEach((f, i) => {
        if (chosen.length >= 4 || next(3) !== 0) return;
        chosen.push(f.id);
        const w = f.text.split(' ');
        const kind = next(4);
        if (kind === 0) parts.push(b64s(f.text));
        else if (kind === 1) parts.push(b64s(w.slice(1, 6).join(' ')));
        else if (kind === 2) parts.push(encodeURIComponent(f.text));
        else {
          const e = b64s(f.text);
          parts.push(`${e.slice(0, 9)}\u200b${e.slice(9)}`);
        }
      });
      let reference = [];
      for (const [path, n] of [['stream', 300], ['collected', 20000], ['automaton', 400000]]) {
        const out = `${filler(n)} ${parts.join(' ')}`;
        if (path === 'stream') assert.ok(out.length <= 2400, `stream output ${out.length}`);
        __resetAhoStats();
        const got = checkOutput(out, { protectedFragments: frags, secrets: false }).map((x) => x.source);
        if (path === 'stream') {
          // The streamed path is the HEAD-equivalent reference; fragments sharing words may add findings.
          for (const id of chosen) assert.ok(got.includes(`output:fragment:${id}`), `${rt} embedded ${id}`);
          reference = got;
        }
        assert.deepEqual(got, reference, `${rt} ${path} case ${c}`);
        const st = __ahoStats();
        if (path === 'stream') {
          assert.equal(st.builds + st.scans, 0);
          assert.ok(__ahoPeakLiveUnits() < 100_000, 'one fragment at a time');
        } else if (path === 'collected') {
          assert.equal(st.builds, 0, 'collected but too short for the automaton');
          assert.ok(__ahoPeakLiveUnits() > 100_000, 'all variants collected');
        } else {
          assert.equal(st.builds, 1, 'automaton path');
        }
        seen[path] += 1;
      }
    }
    assert.deepEqual(seen, { stream: 8, collected: 8, automaton: 8 });
  }
});

test('AC-12.5 (evidence, print only): checkOutput timing on shapes A to E', () => {
  const { checkOutput } = OUTPUT_MODS.esm;
  const shapes = {
    A: [manyFragments(), filler(2100), 15],
    B: [oneBigFragment(CYR, 10000), filler(2100), 3],
    C: [oneBigFragment(LAT, 10000), filler(1980), 3],
    D: [manyFragments(), filler(1_000_000), 3],
    E: [oneBigFragment(CYR, 10000), filler(105_000), 3],
  };
  for (const [name, [fragments, out, iters]] of Object.entries(shapes)) {
    const opts = { protectedFragments: fragments, secrets: false };
    checkOutput(out.slice(0, 200), opts);
    const runs = [];
    for (let i = 0; i < iters; i += 1) {
      const t0 = performance.now();
      checkOutput(out, opts);
      runs.push(performance.now() - t0);
    }
    runs.sort((x, y) => x - y);
    console.log(`# AC-12.5 esm shape ${name}: out=${out.length} median ${runs[runs.length >> 1].toFixed(1)} ms`);
  }
});

test('memory (round 2): 60 unique 10 KB fragments with a 2 KB and a 5 KB output run under --max-old-space-size=256', { timeout: 300_000 }, async () => {
  const { spawnSync } = await import('node:child_process');
  const dist = new URL('../../dist/esm/output/', import.meta.url).href;
  const script = `
    const { checkOutput } = await import(${JSON.stringify(`${dist}index.js`)});
    const aho = await import(${JSON.stringify(`${dist}_aho.js`)});
    const randomText = ${randomText.toString()};
    const makeLcg = ${makeLcg.toString()};
    const filler = (n) => 'обычный ответ '.repeat(n).slice(0, n);
    const frags = Array.from({ length: 60 }, (_, i) => ({ id: 'u' + i, text: randomText(500 + i, 10000) }));
    const res = {};
    aho.__resetAhoStats();
    res.short = checkOutput(filler(2000), { protectedFragments: frags, secrets: false }).length;
    res.shortPeak = aho.__ahoPeakLiveUnits();
    aho.__resetAhoStats();
    res.longer = checkOutput(filler(5000), { protectedFragments: frags.slice(0, 30), secrets: false }).length;
    res.longerPeak = aho.__ahoPeakLiveUnits();
    res.builds = aho.__ahoStats().builds;
    res.cap = aho.AHO_CAP;
    console.log(JSON.stringify(res));
  `;
  const r = spawnSync(process.execPath, ['--max-old-space-size=256', '--input-type=module', '-e', script], { encoding: 'utf8', timeout: 280_000 });
  assert.equal(r.status, 0, `child failed: ${r.stderr.slice(-400)}`);
  const res = JSON.parse(r.stdout.trim().split('\n').pop());
  assert.equal(res.short, 0);
  assert.equal(res.longer, 0);
  assert.equal(res.builds, 0);
  assert.ok(res.shortPeak < 10_000_000 && res.shortPeak > 0, `streamed one fragment at a time: ${res.shortPeak}`);
  assert.ok(res.longerPeak <= res.cap + res.shortPeak, `${res.longerPeak} <= cap + one fragment`);
});

test('memory (round 3): 600 identical 1.4 KB fragments with a 3 KB output run under --max-old-space-size=256 and 32', { timeout: 300_000 }, async () => {
  const { spawnSync } = await import('node:child_process');
  const dist = new URL('../../dist/esm/output/', import.meta.url).href;
  const script = `
    const { checkOutput } = await import(${JSON.stringify(`${dist}index.js`)});
    const aho = await import(${JSON.stringify(`${dist}_aho.js`)});
    const randomText = ${randomText.toString()};
    const makeLcg = ${makeLcg.toString()};
    const text = randomText(900, 1400);
    const frags = Array.from({ length: 600 }, (_, i) => ({ id: 'd' + i, text }));
    aho.__resetAhoStats();
    const found = checkOutput('обычный ответ '.repeat(300).slice(0, 3000), { protectedFragments: frags, secrets: false }).length;
    console.log(JSON.stringify({ found, peak: aho.__ahoPeakLiveUnits(), cap: aho.AHO_CAP, builds: aho.__ahoStats().builds }));
  `;
  // 256 MB is the heap HEAD needs. At 32 MB a per-fragment variant list kept alive until the flush is a
  // fatal out-of-memory (measured: that mutant fails at <= 64 MB and passes at 66 MB), while the owner-map
  // design passes from 12 MB up, so 32 MB keeps about 2.7x headroom for the correct code and 2x for the kill.
  for (const heap of [256, 32]) {
    const r = spawnSync(process.execPath, [`--max-old-space-size=${heap}`, '--input-type=module', '-e', script], { encoding: 'utf8', timeout: 280_000 });
    assert.equal(r.status, 0, `child at ${heap} MB failed: ${r.stderr.slice(-300)}`);
    const res = JSON.parse(r.stdout.trim().split('\n').pop());
    assert.equal(res.found, 0);
    assert.equal(res.builds, 0);
    assert.ok(res.peak > 0 && res.peak <= res.cap + 200_000, `retained units ${res.peak}`);
  }
});

test('memory (B-1): a 20 KB fragment with a 2 KB output and the 1 MB shape run under --max-old-space-size=128', { timeout: 180_000 }, async () => {
  const { spawnSync } = await import('node:child_process');
  const dist = new URL('../../dist/esm/output/', import.meta.url).href;
  const script = `
    const { checkOutput } = await import(${JSON.stringify(`${dist}index.js`)});
    const aho = await import(${JSON.stringify(`${dist}_aho.js`)});
    const CYR = ${JSON.stringify(CYR)};
    const words = ${shapeWords.toString()};
    const FILLER = ${JSON.stringify(FILLER)};
    const filler = (n) => FILLER.repeat(Math.ceil(n / FILLER.length)).slice(0, n);
    const big = [{ id: 'sys', text: words(CYR, 20000, 1) }];
    const many = Array.from({ length: 30 }, (_, i) => ({ id: 'f' + i, text: words(CYR, 60, i * 13) }));
    const res = {};
    aho.__resetAhoStats();
    checkOutput(filler(2100), { protectedFragments: big, secrets: false });
    res.big = aho.__ahoStats();
    res.bigRss = process.resourceUsage().maxRSS;
    aho.__resetAhoStats();
    checkOutput(filler(1000000), { protectedFragments: many, secrets: false });
    res.many = aho.__ahoStats();
    res.rss = process.resourceUsage().maxRSS;
    console.log(JSON.stringify(res));
  `;
  const r = spawnSync(process.execPath, ['--max-old-space-size=128', '--input-type=module', '-e', script], {
    encoding: 'utf8',
    timeout: 120_000,
  });
  assert.equal(r.status, 0, `child failed: ${r.stderr.slice(-400)}`);
  const res = JSON.parse(r.stdout.trim().split('\n').pop());
  assert.equal(res.big.builds, 0, 'no automaton for the 20 KB fragment');
  assert.equal(res.many.builds, 1, 'one automaton for the 1 MB shape');
  assert.ok(res.many.scans <= 2);
  // Generous peak-RSS bounds (`resourceUsage().maxRSS` is in kB): the automaton for the 20 KB fragment
  // would alone need over 700 MB of typed arrays; measured peaks are about 110 MB and 320 MB.
  const mb = (v) => v / 1024;
  assert.ok(mb(res.bigRss) < 400, `20 KB fragment peak RSS ${mb(res.bigRss).toFixed(0)} MB`);
  assert.ok(mb(res.rss) < 800, `1 MB shape peak RSS ${mb(res.rss).toFixed(0)} MB`);
});
