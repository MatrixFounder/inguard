# Task 002-13: Construction Checks and Transport `ValueError` Mapping

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-4: A custom detector fails
- RTM: R-06

<!-- contract:goal -->

## Task Goal

Validate `revision` and `maxTokens` at construction and map transport parse failures to
`judge_invalid`, so that both runtimes return the same outcome on every shared vector.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/detectors/_options.ts` and `python/inguard/detectors/_options.py`

- Replace the `checkRevision` / `check_revision` stub: a string that matches the single-line
  identifier pattern of ARCHITECTURE §4.1 and holds 1..128 code points (TS counts code points,
  not UTF-16 units). Otherwise `TypeError` / `ValueError`.
- Replace the `checkMaxTokens` / `check_max_tokens` stub: a positive integer (TS
  `Number.isSafeInteger`; Python `int` and not `bool`). Otherwise `TypeError` / `ValueError`.

#### File: `ts/src/detectors/judge.ts` and `python/inguard/detectors/judge.py`

- `llmJudge` / `LlmJudge` construction calls both validators on `revision` (when given) and
  `maxTokens` / `max_tokens`.
- The construction error for a lowercase single-word literal rubric names the bundled-id rule
  `^[a-z0-9][a-z0-9._-]{0,63}$` (AC-6.6).
- Python transport call: any `ValueError` subclass raised by the transport maps to
  `judge_invalid` (AC-6.5). This covers `json.JSONDecodeError`, `UnicodeDecodeError`, and
  `orjson.JSONDecodeError`. TS keeps `SyntaxError` → `judge_invalid`.

#### File: `ts/src/detectors/http.ts` and `python/inguard/detectors/http.py`

- `httpDetector` / `HttpDetector` construction calls both validators (ARCHITECTURE §2.1
  `detectors`).

#### File: `ts/test/detector-options.test.mjs` and `python/tests/test_detector_options.py`

- For every `revision` and `max_tokens` vector of `corpus/detector_options.json` (Task 002-03):
  the validator verdict and the construction of the named constructor both equal `expected`.

#### File: `ts/test/_run-guard-harness.mjs` and `python/tests/test_run_guard.py`

- New judge transport kinds for vectors:
  - `parse_error`: TS throws `SyntaxError`, Python raises a plain `ValueError("bad json")`;
  - `runtime_error`: TS throws `Error`, Python raises `RuntimeError`.

#### File: `corpus/run_guard.json`

- Two shared vectors (AC-6.5), policy `on_detector_error: pass`, with goldens:
  - transport `parse_error` → `hold` with `judge_invalid`;
  - transport `runtime_error` → `pass` with `judge_error` (the override applies).

#### File: `ts/test/parity.test.mjs`

- Pins move by the two vectors, recomputed after rebasing (PLAN rule 4).

#### File: detector unit tests

- Files: `ts/test/detectors-judge.test.mjs`, `python/tests/test_detectors_judge.py`,
  `ts/test/detectors-http.test.mjs`, `python/tests/test_detectors_http.py`.
- Unit tests below.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the construction checks and the parse-failure mapping.

### Component Integration

The CHANGELOG entry for the `ValueError` move is Task 002-37.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-6.7):** the `revision` and `max_tokens` vectors of
   `corpus/detector_options.json` in both runtimes and `run-parity`.
   - Expected Result: verdicts and constructions equal `expected`; parity `diffs=0`.
   - Fails when TS counts UTF-16 units (the 128-code-point astral vector then fails) or when
     Python accepts `true` for `max_tokens`.
2. **TC-E2E-02 (AC-6.5):** the two `corpus/run_guard.json` vectors in both runtimes and
   `run-parity`.
   - Expected Result: goldens match; parity `diffs=0`.
   - Fails when Python maps a plain `ValueError` to `judge_error`.

### Unit Tests

1. **TC-UNIT-01 (AC-6.7):** the `revision` line-break vector (`a`, U+001C, `b`) is rejected in
   both runtimes, although Python `splitlines()` splits it and JS does not.
2. **TC-UNIT-02 (AC-6.5):** Python transport raising `UnicodeDecodeError` → `judge_invalid`.
3. **TC-UNIT-03 (AC-6.6):** `llmJudge({rubric: "custom", ...})` with no bundled `custom` file →
   the error message names the id rule.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.5: TC-E2E-02 and TC-UNIT-02 pass.
- [x] AC-6.6 (code part): TC-UNIT-03 passes.
- [x] AC-6.7: TC-E2E-01 and TC-UNIT-01 pass for `llmJudge` and `httpDetector` in both runtimes.
- [x] Parity pins match.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. README text for AC-6.4 and AC-6.6 is Task 002-37.

**Why shared vectors.** TASK §2 requires corpus vectors for every library behaviour change. The
construction checks and the parse mapping are such changes (plan review M-10).
