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
