# Task 002-05: `maxUnits` Option and `wi63-v2` Rubric Assets and Pins (Stubs)

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-6: Policy sets `span.max_units` other than 2
- RTM: R-07

<!-- contract:goal -->

## Task Goal

Add the pinned `wi63-v2` rubric assets and the `maxUnits` option types in both runtimes, so that a
judge built on `wi63-v2` constructs and Task 002-14 fills the substitution.

<!-- contract:changes -->

## Changes Description

### New Files

- `assets/rubrics/wi63-v2.en.txt` — copy of `wi63-v1.en.txt` with two changed lines:
  - line 1: the title names `wi63-v2`;
  - the quote-length line (line 30 of v1, `spanning at most 2 consecutive units`) states the limit
    through `{{MAX_UNITS}}`.
- `assets/rubrics/wi63-v2.ru.txt` — copy of `wi63-v1.ru.txt` with the same two lines changed
  (line 30 of v1 holds `длиной в 1–2 соседние реплики`).
- `ts/test/stub-max-units.test.mjs` and `python/tests/test_stub_max_units.py` — stub-stage tests.

### Wording of the `{{MAX_UNITS}}` line

- The line reads correctly for every positive integer `N` (AC-7.9, TASK OQ-4 brief).
- English: no noun that agrees with `N`, or `unit` for 1 and `units` otherwise.
- Russian: no numeral–noun agreement error for 1, 2–4, and 5+, for example a label followed by
  the number.
- The developer drafts both lines. This task fixes no final wording; the operator approves it
  (T2-OQ-4, procedure below).

### Wording approval (T2-OQ-4, AC-7.9)

1. Right after this task lands, the executor posts a comment in the draft PR. It holds:
   - both quote-length lines rendered for `N` = 1, 2, and 5;
   - the sha256 of `assets/rubrics/wi63-v2.ru.txt` and of `assets/rubrics/wi63-v2.en.txt`;
   - a request for the operator's approval of those exact bytes.
2. The operator's approval names the two digests. The hand-back records the link to the request
   and, once it exists, to the approval; Task 002-38 copies both into the PR description. This
   task does not edit `docs/PLAN.md`.
3. An approval binds only those bytes. Any later change to either file voids it.
4. A wording change after the approval runs this re-run scope, in order:
   1. edit both files as needed and update the two `wi63-v2` lines of `rubrics.sha256`;
   2. re-run TC-UNIT-01 to TC-UNIT-03 of this task;
   3. re-run the six `max_units` vectors of Task 002-14 and regenerate `corpus/run_guard.json`
      goldens (`RUN_GUARD_REGEN=1 node --test ts/test/run-guard.test.mjs`);
   4. re-run `node eval/make-baseline.mjs --check` (Task 002-15) and every test that hashes a
      rubric file;
   5. run the full regression and CI gates 1, 2, 3, 5, and 7;
   6. post a new approval request with the new digests (step 1).
5. L-2 flips in Task 002-38 only after an approval whose digests equal the merged files.

### Changes in Existing Files

#### File: `assets/rubrics/rubrics.sha256`

- Add two lines for `wi63-v2.en.txt` and `wi63-v2.ru.txt`. The two `wi63-v1` lines stay
  byte-identical to `a2ba8a7`.

#### File: `ts/src/detectors/types.ts`

- `DetectOptions` gains `maxUnits?: number` (ARCHITECTURE §5.1). `Detector.run` and `detect`
  share this type. `detect` already passes the value through to `run` unchanged (C-12); the stub
  `llmJudge.run` does not use it (amended 2026-12-01, code review m-6).

#### File: `python/inguard/detectors/types.py`

- `DetectOptions` gains `max_units: int | None = None`.

#### File: `ts/src/fence/index.ts` and `python/inguard/fence/__init__.py`

- `REQUIRED_RUBRICS` (`ts/src/fence/index.ts:97` `const REQUIRED_RUBRICS`) and
  `_REQUIRED_RUBRICS` (`python/inguard/fence/__init__.py:104@3c818ab` `_REQUIRED_RUBRICS`) add
  `wi63-v2.ru.txt` and `wi63-v2.en.txt`. `verifyAssetPins` then fails when a v2 file or its pin
  is missing.

#### File: `ts/test/assets.test.mjs` and `python/tests/test_assets.py`

- The expected rubric lists (`ts/test/assets.test.mjs:202@ee8925a` `const expectedRubrics` and
  `python/tests/test_assets.py:179@ee8925a` `expected_rubrics`) hold four files.
- `verifyAssetPins` / `verify_asset_pins` covers four rubric lines.

#### File: `ts/src/.AGENTS.md` and `python/inguard/.AGENTS.md`

- Name the `maxUnits` / `max_units` option and the `wi63-v2` assets.

### Component Integration

`llmJudge({rubric: 'wi63-v2'})` builds from this task on. Its `system` text holds the literal
token `{{MAX_UNITS}}` until Task 002-14 substitutes it.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `llmJudge` / `LlmJudge` built on `wi63-v2` in `en` and `ru`, one window, a
   recording stub transport.
   - Expected Result: construction succeeds; `id` is `judge:wi63-v2`; the recorded `system` text
     holds the literal `{{MAX_UNITS}}`.
   - Note: the stub stage asserts the literal token. Task 002-14 asserts the digits.

### Unit Tests

1. **TC-UNIT-01 (AC-7.1):** line diff of v1 and v2, per language.
   - Expected Result: exactly two lines differ: line 1 and the quote-length line; the v2
     quote-length line holds `{{MAX_UNITS}}`. Fails when a third line differs.
2. **TC-UNIT-02 (AC-7.2):** pins.
   - Expected Result: `rubrics.sha256` has four lines; `verifyAssetPins` passes.
   - The two v1 lines equal the `a2ba8a7` digests:
     `1c4492d33bb718786e13a8aafc4df467068ab237deffcc58577411e5f889ad90` (en),
     `9805b7f85cb453243aead32910575db51610f40a763a5a51b7595db67b1c1a04` (ru).
3. **TC-UNIT-03 (AC-7.2):** a temp copy of the asset tree with one changed byte in
   `wi63-v2.en.txt` and no new pin.
   - Expected Result: `verifyAssetPins(dir)` throws `asset_pin_mismatch`.
   - A second copy without `wi63-v2.ru.txt` also throws. Fails when the v2 files are missing from
     `REQUIRED_RUBRICS`.
4. **TC-UNIT-04:** option surface: `DetectOptions(max_units=3)` builds; the TS type check of a
   `detect` call with `maxUnits: 3` compiles.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 1 (pins).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-7.1: TC-UNIT-01 passes for both languages.
- [x] AC-7.2: TC-UNIT-02 and TC-UNIT-03 pass; `wi63-v1` files and pins are unchanged.
- [ ] AC-7.9 (draft): both lines read correctly for `N` = 1, 2, 5.
- [ ] The approval request with the two digests is in the draft PR; the hand-back links it.
- [x] `REQUIRED_RUBRICS` lists in both runtimes name the two v2 files.
- [x] Option types exist in both runtimes; TC-E2E-01 passes on the stub.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

**Deviations (code review, 2026-12-01).**

- m-7: the "unknown bundled rubric id" example in `ts/test/detectors-judge.test.mjs` and
  `python/tests/test_detectors_judge.py` moves from `wi63-v2` to `wi63-v9`, because `wi63-v2` now
  exists.
- MAJOR-2: line 30 uses "one or more" (EN) and "одну или несколько" (RU), so the main clause
  stays true at `N` = 1.
- m-8: Task 002-38 pins the approved v2 digests as literals in TC-UNIT-02 once the operator
  approves them.

`[STUB CREATION]` task.

**Why a new revision.** The `wi63-v1` sha256 identifies recorded measurements (TASK D-6). An
edit in place would invalidate them.
