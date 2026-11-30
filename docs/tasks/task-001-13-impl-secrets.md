# Task 001-13: Secrets Redaction and Encoding Variants

## Use Case Connection

- UC-3: Redact secrets on ingress
- RTM: R-08, R-14

<!-- contract:goal -->

## Task Goal

Implement configurable 19-kind credential redaction with bounded single-pass encoded ingress
decoding and `encodeVariants` in TS and Python.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/secrets.json` — golden vectors covering all 19 canonical `SecretKind` formats, legacy
  aliases, overlapping matches (`Authorization: Bearer sk-proj-...`), `_is_masked`, and
  URL/base64/`base64url` encoded tokens. Also covers `max_encoded_token_len`, benign Russian
  numbers (`№ 12345-АБ/2026`, `ORD-2026-000123`, `ДОГ-123/45`), the curated benign Cyrillic corpus
  subset (negatives from `corpus/smoke_dataset.jsonl`), and `encodeVariants`.
- `ts/test/secrets.test.mjs` — unit and corpus tests covering AC-3.1, AC-3.2, AC-3.3, AC-3.4
  (cuts), and AC-3.5.
- `python/tests/test_secrets.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/secrets/index.ts`

- Replace stubs in `redactSecrets(text, opts?)` and `encodeVariants(knownSecret)` (ported from
  `agentic-development/.agent/skills/run-feedback/scripts/feedback_lib/body.py:47-105@134f7ea6` and
  `whip-insight/env-test/skills-executor/llm-log.js:86-175@416f7b39`):
  - Implement all 19 canonical `SecretKind` matchers (`sk`, `ghp`, `akia`, `kst`, `jwt`,
    `pem_private_key`, `password_pair`, `stripe_live_key`, `stripe_webhook`, `github_pat`,
    `gitlab_token`, `google_api_key`, `slack_token`, `slack_app_token`, `npm_token`,
    `sendgrid_key`, `bearer_token`, `url_credential`, `env_secret`) with fixed priority order.
  - Normalize policy aliases (`openai_key -> sk`, `github_token -> ghp`, `aws_access_key -> akia`).
  - Validate `extraPatterns` and `excludePatterns` via synchronous memoized
    `_redos.checkRegexSafety`; throw validation error on unsafe regex.
  - Skip `_is_masked` tokens (including default `[удалено: <kind>]` and active custom placeholder).
  - Decode single-pass (`depth = 1`) URL-encoded, base64, and unpadded `base64url` candidate tokens
    up to `maxEncodedTokenLen` (default `4096`). If decoded text matches an active format and not
    `excludePatterns`, cut the enclosing token at its original code-point `{at, len}`.
  - Resolve overlapping spans deterministically by `(at ASC, len DESC, kindPriority ASC)` and
    replace each match with `[удалено: <kind>]` (or configured `placeholder`).
  - Return `{text, cuts}` with original-text Unicode code-point `{kind, at, len}` and zero values.
  - Implement `encodeVariants(knownSecret)` returning `[]` for `< 8` chars, else raw, JSON-escaped,
    URL-encoded, `\u00XX`-escaped, and base64 variants.

#### File: `python/inguard/secrets/__init__.py`

- Replace stubs in `redact_secrets(text, opts=None)` and `encode_variants(known_secret)` with
  exact TS parity.

#### File: `ts/test/stub-secrets.test.mjs`

- Update `secrets` E2E stub assertions to real redaction cuts and variant lists.

#### File: `python/tests/test_stub_secrets.py`

- Update Python `secrets` E2E stub assertions to real redaction cuts and variant lists.

### Component Integration

`output.checkOutput` (Task `001-16`) calls `redactSecrets` and `encodeVariants`; `buildAuditRecord`
(`stage: 'secrets'`) serialization for AC-3.4 is verified in Tasks `001-19` and `001-24`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `redactSecrets` and `encodeVariants` on every vector in `corpus/secrets.json`
   in TS and Python.
   - Input Data: All vectors in `corpus/secrets.json`.
   - Expected Result: Identical redacted `text`, original code-point `cuts`, and variant arrays.

### Unit Tests

1. **TC-UNIT-01:** Verify second-pass idempotency on `[удалено: <kind>]` and custom placeholders,
   plus zero cuts on `№ 12345-АБ/2026`, `ORD-2026-000123`, `ДОГ-123/45`, and the curated benign
   Cyrillic corpus subset (AC-3.1, AC-3.2).
   - Tested Function/Method: `redactSecrets` / `redact_secrets`.
   - Input Data: Redacted strings, Russian order and contract numbers, and benign Cyrillic negative
     samples from `corpus/smoke_dataset.jsonl`.
   - Expected Result: Zero cuts and unchanged text.
2. **TC-UNIT-02:** Verify URL-encoded, base64, unpadded `base64url` secrets, `> 4096`-char token
   skip, `excludePatterns`, and ReDoS rejection on unsafe `extraPatterns` (AC-3.3, AC-3.5).
   - Tested Function/Method: `redactSecrets`, `encodeVariants`.
   - Input Data: Encoded `ghp_...` tokens, `4097`-char base64 token, unsafe `(a+)+`, 7-char string.
   - Expected Result: Encoded tokens redacted at original offsets; `4097`-char skipped; unsafe regex
     throws; `encodeVariants("1234567")` returns `[]`.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-3.1, AC-3.2, AC-3.3, AC-3.4 (`cuts`), and AC-3.5 pass identically in TS and Python.
- [x] Zero generic entropy heuristic exists in `secrets`.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). `kst` matches `kst_[A-Za-z0-9_-]{8,}` per
[ARCHITECTURE.md](../ARCHITECTURE.md) §4.1. **Why `_is_masked` skips placeholders.** Re-running
`redactSecrets` on already redacted text produces zero duplicate cuts.
