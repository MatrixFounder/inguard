# Task 001-07: Detectors Interfaces, Stubs, and Transport Fixtures

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-7: Score windows in the classifier sidecar
- RTM: R-01, R-05, R-12

<!-- contract:goal -->

## Task Goal

Create TypeScript and Python detector interfaces, split stub modules, and passing 1-to-1 E2E stub
tests for `windows`/HTTP clients and `llmJudge`/`detect`.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/detectors/types.ts` — interfaces `Tokenizer`, typed `TokenizerError(code)`, `WindowMeta`,
  `DetectResult`, `Detector`, and `JudgeTransport`, importing `Doc`, `Unit`, `Window`, `Finding`,
  `DropReason`, and `ErrorCode` from `../_types`.
- `ts/src/detectors/http.ts` — stub `windows(doc, opts)`, `sidecarTokenizer(opts)`,
  `offlineTokenizer()`, and `httpDetector(opts)`.
- `ts/src/detectors/judge.ts` — stub `llmJudge(opts)` and `detect(ws, detector, opts)`.
- `ts/src/detectors/index.ts` — re-exports all six functions and detector types.
- `python/inguard/detectors/types.py` — matching `Protocol`, `TokenizerError(code)`, and dataclass
  definitions importing shared entities from `inguard._types`.
- `python/inguard/detectors/http.py` — stub `windows`, `SidecarTokenizer`, `OfflineTokenizer`, and
  `HttpDetector`.
- `python/inguard/detectors/judge.py` — stub `LlmJudge` and `detect`.
- `python/inguard/detectors/__init__.py` — re-exports all six classes/functions and types.
- `ts/test/stub-detectors-http.test.mjs` and `python/tests/test_stub_detectors_http.py` — E2E stub
  tests for `windows`, tokenizers, and `httpDetector`.
- `ts/test/stub-detectors-judge.test.mjs` and `python/tests/test_stub_detectors_judge.py` — E2E
  stub tests for `llmJudge` and `detect`.

### Changes in Existing Files

None (root barrel re-exports are consolidated into Task `001-08`).

### Component Integration

`core` orchestrates `windows`, `detect`, `httpDetector`, and `llmJudge` through these interfaces.
`detectors` imports zero symbols from `core`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run stub `windows` -> `detect` with `offlineTokenizer`, `httpDetector`, and
   `llmJudge` in TS and Python.
   - Input Data: Two-unit `Doc` and in-memory stub `JudgeTransport`.
   - Expected Result: Hardcoded `Window[]` and `DetectResult` (with `windowMeta`) match interfaces.
   - Note: Stub stage asserts hardcoded stub responses.

### Unit Tests

1. **TC-UNIT-01:** `inguard/detectors` exports all six functions/classes in ESM, CJS, and Python.
   - Tested Function/Method: Module export check.
   - Input Data: Subpath imports in TS and Python.
   - Expected Result: All six exports exist and match [ARCHITECTURE.md](../ARCHITECTURE.md) §5.1.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] Detector interfaces (`Tokenizer`, `TokenizerError`, `Detector`, `JudgeTransport`,
  `DetectResult`, `WindowMeta`) match [ARCHITECTURE.md](../ARCHITECTURE.md) §5.1 and §5.3.
- [x] `detectors` imports zero symbols from `core`.
- [x] Separate 1-to-1 stub test files exist for `http` (`001-18`) and `judge` (`001-18a`).
- [x] All E2E stub tests pass; zero infrastructure, budget, or hardening files are touched.

## Notes

`[STUB CREATION]` task. **Why split `http` and `judge`.** Separating `detectors/http` from
`detectors/judge` preserves an acyclic `core -> detectors` graph and gives Tasks `001-18` and
`001-18a` disjoint file ownership.
