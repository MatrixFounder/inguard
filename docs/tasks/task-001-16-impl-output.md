# Task 001-16: Output Inspection, DecideOutput, and Markdown Escaper

## Use Case Connection

- UC-4: Inspect model output before delivery
- RTM: R-09, R-14

<!-- contract:goal -->

## Task Goal

Implement `checkOutput`, `decideOutput`, and `sanitizeMarkdownText` in TS and Python with strict
WHATWG/urllib URL allowlisting, protected fragment detection, and secret scanning.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/output.json` — golden vectors for plain, invisible, and encoded protected fragments plus
  allowlisted and spoofed URLs (`example.com.evil.tld`, `user@host`, `//host`, dot segments). Also
  covers Markdown images, HTML `src`/`href`, dangerous schemes, secrets toggle, `decideOutput`, and
  `sanitizeMarkdownText`.
- `ts/test/output.test.mjs` — unit and corpus tests covering AC-4.1 through AC-4.5.
- `python/tests/test_output.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/output/index.ts`

- Replace stubs in `checkOutput(out, opts)`, `decideOutput(findings, policy)`, and
  `sanitizeMarkdownText(text)`:
  - Validate `ProtectedFragment.id` against `/^[a-z0-9._-]{1,64}$/`.
  - Match protected fragments via `matchView` word `N`-grams (default `N = 5`; exact match when
    `< N` words) and `encodeVariants` (whole fragment and sliding `>= 8`-char N-grams); emit
    `{layer: 'output', source: 'output:fragment:<id>', severity: null}`.
  - Extract inline and reference-style Markdown links/images, autolinks, bare URLs, HTML
    `src`/`href`, protocol-relative `//host`, and dangerous schemes (`javascript:`, `data:`,
    `vbscript:`, `blob:`).
  - Parse candidate URLs with WHATWG `new URL(...)`: allow only when zero `@` userinfo, scheme in
    `allowSchemes`, AND normalized origin + path-segment boundary match `allowPrefixes`; emit
    `output:image` for images and `output:url` for links/URLs.
  - When `opts.secrets` is `true` or `SecretOptions`, call `redactSecrets` and emit
    `output:secret:<kind>` findings without raw secret values.
  - Implement `decideOutput(findings, policy)` returning `policy.output.onHit` (`mark`) when
    `findings.length > 0`, else `'pass'`.
  - Implement `sanitizeMarkdownText(text)` escaping HTML tags, Markdown links/images, backticks,
    and leading control characters (ported from
    `obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102@2c34fffa`).

#### File: `python/inguard/output/__init__.py`

- Replace stubs in `check_output`, `decide_output`, and `sanitize_markdown_text` using
  `urllib.parse.urlsplit` + path normalization, matching TypeScript output identically.

#### File: `ts/test/stub-output.test.mjs`

- Update `output` E2E stub assertions to real findings, decisions, and escaped prose.

#### File: `python/tests/test_stub_output.py`

- Update Python `output` E2E stub assertions to real findings, decisions, and escaped prose.

### Component Integration

Consumers call `checkOutput`, `decideOutput`, and `core.buildAuditRecord` (`stage: 'output'`);
`buildAuditRecord` serialization for AC-4.4 is verified in Tasks `001-19` and `001-24`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `checkOutput`, `decideOutput`, and `sanitizeMarkdownText` on all vectors in
   `corpus/output.json` in TS and Python.
   - Input Data: All vectors in `corpus/output.json`.
   - Expected Result: Identical `Finding[]`, `decideOutput` actions, and escaped strings.

### Unit Tests

1. **TC-UNIT-01:** Verify URL allowlist rejects `example.com.evil.tld`, `https://ok@evil.tld`,
   `https://example.com/ok/../admin`, `//evil.tld/x`, `javascript:`, `data:`, `vbscript:`, and
   `blob:` while permitting `https://example.com/docs/a` (AC-4.2).
   - Tested Function/Method: `checkOutput` / `check_output`.
   - Input Data: Allowlist `allow_schemes: ['https']`, `allow_prefixes: ['https://example.com/docs']`.
   - Expected Result: Zero findings for `/docs/a`; findings for every attack variant.
2. **TC-UNIT-02:** Verify `secrets: false` skips secret hits, `secrets: true` emits
   `output:secret:<kind>`, and reference-style `![alt][ref]` emits `output:image` (AC-4.3, AC-4.4).
   - Tested Function/Method: `checkOutput`, `decideOutput`.
   - Input Data: Output with `sk-...` key and reference-style image.
   - Expected Result: Exact expected findings and `decideOutput === 'mark'` (`'pass'` on clean).

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-4.1, AC-4.2, AC-4.3, AC-4.4 (findings), and AC-4.5 pass identically in TS and Python.
- [x] `checkOutput` findings carry `layer: 'output'`, `severity: null`, and zero raw secret text.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). `sanitizeMarkdownText` targets plain-prose fields; rich
Markdown UI rendering uses `rehype-harden >= 1.1.9` documented in README (Task `001-26`).
