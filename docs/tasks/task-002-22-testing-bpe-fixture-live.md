# Task 002-22: Byte-Level BPE Fixture and Live Multi-Byte Test (WI-6)

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-3: Maintainer merges a change under CI
- RTM: R-10

<!-- contract:goal -->

## Task Goal

Add a byte-level BPE fixture and live tests on multi-byte text, so that offsets and chunk cuts
stay on code-point boundaries.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `python/tests/synthetic/make_synthetic_onnx.py`

- `build_synthetic_model_dir(root, tokenizer: Literal["wordpiece", "bpe"] = "wordpiece")`.
- `"bpe"` writes a byte-level BPE `tokenizer.json` with `tokenizers` (`models.BPE`,
  `pre_tokenizers.ByteLevel`, `decoders.ByteLevel`) next to the same ONNX model; the returned
  artifact carries its digests.
- The default output stays byte-identical, so existing digests do not move.
- The synthetic ONNX model has no embedding table: it averages the `input_ids` values
  (`_build_synthetic_onnx_bytes`). Any BPE token id is valid input. The BPE vocabulary keeps
  every id below `2**24`, so the float cast of the ids stays exact (m-12).

### New Files

- `python/tests/test_sidecar_bpe.py` — live sidecar on the BPE fixture (Python clients).
- `ts/test/sidecar-bpe.test.mjs` — live sidecar on the BPE fixture (TS clients).
- Both harnesses take the port from the harness (bind port 0) and set the fixture digests
  through `INGUARD_MODEL_SHA256` and `INGUARD_TOKENIZER_SHA256`.
- Both accept readiness only when the `/healthz` body carries the fixture `model_sha256`.
- When `INGUARD_BPE_MODEL_DIR`, `INGUARD_BPE_MODEL_SHA256`, and `INGUARD_BPE_TOKENIZER_SHA256`
  are set, both tests use that fixture; otherwise they build their own into a temp directory.

### Changes in Existing Files

#### File: `.github/workflows/ci.yml`

- Gate 5 fixture step: also builds the BPE fixture with
  `build_synthetic_model_dir(<dir>, "bpe")` and writes `INGUARD_BPE_MODEL_DIR`,
  `INGUARD_BPE_MODEL_SHA256`, and `INGUARD_BPE_TOKENIZER_SHA256` to `$GITHUB_ENV`.
- Gate 5 gains a step after the parity gate: `node --test ts/test/sidecar-bpe.test.mjs` and
  `.venv/bin/python -m pytest python/tests/test_sidecar_bpe.py` against that fixture (AC-10.12).
- The WordPiece sidecar of the parity step is unchanged.

#### File: `ts/test/ci-workflow.test.mjs`

- The gate 5 test asserts the BPE fixture build and the BPE test step.

#### File: `python/tests/.AGENTS.md`, `ts/test/.AGENTS.md`

- Name the BPE fixture and the two tests.

### Component Integration

`windows` and both tokenizer clients already merge zero-width and overlapping offsets into atoms
(ARCHITECTURE §2.1 `detectors`). These tests exercise that path on a live sidecar.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-10.10):** `/v1/tokenize` with `return_offsets: true` on text
   `"ok 😀 ё 漢字 done"`.
   - Expected Result: every offset pair is a code-point pair within the text; no pair splits the
     emoji.
2. **TC-E2E-02 (AC-10.10):** `windows` through the TS and the Python client on a unit long enough
   to split, with `maxTokens` small enough for three or more chunks.
   - Expected Result: every cut falls on a code-point boundary; the chunks tile the text and
     duplicate only the overlap; TS and Python produce the same chunk bounds.
   - Fails when overlap merging is disabled in the client.

### Unit Tests

1. **TC-UNIT-01:** `build_synthetic_model_dir(tmp, "bpe")` writes a `tokenizer.json` whose model
   type is `BPE` with a `ByteLevel` pre-tokenizer; the WordPiece default digest is unchanged.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 5 with the BPE fixture present (AC-10.12); gates 2 and 3 run the live tests.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-10.10: TC-E2E-01 and TC-E2E-02 pass in both runtimes; the mutation clause is checked
  by the developer and reported.
- [ ] AC-10.12: gate 5 passes on the PR branch (run id in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[TESTING]` task.
