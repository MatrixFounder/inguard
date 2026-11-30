# Task 001-18: Detectors Windowing, Tokenizers, and HTTP Client

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-7: Score windows in the classifier sidecar
- RTM: R-01, R-05, R-12

<!-- contract:goal -->

## Task Goal

Implement `windows`, `offlineTokenizer`, `sidecarTokenizer`, and `httpDetector` in TS and Python
with batch chunking, `return_offsets: true` giant-unit splitting, and strict HTTP redirect safety.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/test/detectors-http.test.mjs` — unit and loopback HTTP stub tests covering `windows`,
  giant-unit splitting, redirect and scheme rejection, and `400`/`401`/`413`/`5xx`/timeout mapping.
- `python/tests/test_detectors_http.py` — matching async Python unit and loopback HTTP stub tests.

### Changes in Existing Files

#### File: `ts/src/detectors/http.ts`

- Replace stubs for `windows`, `offlineTokenizer`, `sidecarTokenizer`, and `httpDetector`:
  - `windows(doc, opts)` — join `unit.text` with `"\n"` (omitting `speaker`), call
    `tokenizer.countTokensBatch`, and pack whole units up to `maxTokens` with strict forward
    progress (`next_start > prev_start`). Split giant units via `splitToTokenChunks` reserving
    `specialTokenOverhead` (`subCharFrom`/`subCharTo`), and recount assembled windows with
    `add_special_tokens=True` (shrinking on BPE growth).
  - `offlineTokenizer()` — deterministic Unicode-word tokenizer with `specialTokenOverhead = 2`.
  - `sidecarTokenizer(opts)` — validate `http:`/`https:` URL (strip userinfo), send optional
    `Authorization: Bearer`, and block redirects (`redirect: 'error'`). `countTokensBatch` calls
    `POST /v1/tokenize` in chunks `<= maxBatch` (`256`); `splitToTokenChunks` calls
    `POST /v1/tokenize` with `return_offsets: true` and converts returned code-point offsets into
    `{text, charFrom, charTo, tokens}` chunks; failures throw typed `TokenizerError(code)`
    (`tokenizer_error`, `tokenizer_timeout`, `sidecar_401`, `sidecar_413`, `sidecar_5xx`).
  - `httpDetector(opts)` — validate `http:`/`https:` URL (strip userinfo), call `POST /v1/score`
    in chunks `<= maxBatch` (`128`), send optional `Authorization: Bearer`, and block redirects.
    Validate `score_response`, returning `DetectResult` (`findings`, `modelSha256`, `windowMeta`,
    and closed `ErrorCode` values in `errors` on `400 window_exceeds_max_tokens`, `401`, `413`,
    `5xx`, timeout, or malformed JSON).

#### File: `python/inguard/detectors/http.py`

- Replace stubs for `windows`, `OfflineTokenizer`, `SidecarTokenizer`, and `HttpDetector` using
  `httpx.AsyncClient(follow_redirects=False)` and treating every non-`200` (including `3xx`) as an
  error.

#### File: `ts/test/stub-detectors-http.test.mjs`

- Update E2E stub assertions to real window slicing and loopback HTTP stub scoring.

#### File: `python/tests/test_stub_detectors_http.py`

- Update Python E2E stub assertions to real window slicing and loopback HTTP stub scoring.

### Component Integration

`core.runGuard` (Task `001-20`) calls `windows` (catching `TokenizerError` into `Decision.errors`)
and scores windows via `httpDetector`; `detectors/http` imports zero symbols from `core`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Slice a synthetic 40,000-token `Doc` plus a 2,500-token single unit with
   `windows` and score via loopback stub `httpDetector` in TS and Python.
   - Input Data: 40,000-token transcript, 2,500-token unit, and loopback HTTP server stubs.
   - Expected Result: Every window satisfies `token_count <= max_tokens`; split sub-windows carry
     `sub_char_from`/`sub_char_to`; `windowMeta` maps `score` and `latencyMs` by `windowIdx`.

### Unit Tests

1. **TC-UNIT-01:** Reject `file://`, `ftp://`, `302` redirect, `401`, `413`, `500`, `400
   window_exceeds_max_tokens`, and timeout in `httpDetector` (AC-1.2).
   - Tested Function/Method: `httpDetector` / `HttpDetector`.
   - Input Data: Loopback servers returning `302`, `401`, `413`, `500`, `400`, timeout, and invalid
     scheme URLs.
   - Expected Result: Exact closed `ErrorCode` values in `DetectResult.errors`.
2. **TC-UNIT-02:** Verify `sidecarTokenizer` sends `return_offsets: true` in `splitToTokenChunks`
   and throws typed `TokenizerError(code)` on `302`, `401`, `413`, `500`, timeout, and invalid
   scheme URLs (AC-1.2, AC-1.7).
   - Tested Function/Method: `sidecarTokenizer` / `SidecarTokenizer`.
   - Input Data: Loopback `/v1/tokenize` stub returning code-point offsets and error statuses.
   - Expected Result: Valid code-point `{text, charFrom, charTo, tokens}` chunks on `200`; typed
     `TokenizerError` with closed `ErrorCode` on errors.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.2 (sidecar/tokenizer) and AC-1.7 (windowing half) pass in both TS and Python.
- [x] `detectors/http` contains zero imports from `core`.
- [x] Redirects and non-`http:`/`https:` schemes fail closed in both TS and Python.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). `llmJudge` and `detect` live in Task `001-18a`; live
integration against the real Python `inguard.sidecar` runs in Task `001-23`.
