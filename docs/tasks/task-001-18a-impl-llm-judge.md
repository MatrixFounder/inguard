# Task 001-18a: Detectors LLM Judge and Detect Runner

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- RTM: R-01, R-02, R-05

<!-- contract:goal -->

## Task Goal

Implement `llmJudge` and `detect` in TS and Python with per-attempt `fence` framing, strict
`inguard.judge_response/1` validation, inbound `severity` stripping, and fail-closed error mapping.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/test/detectors-judge.test.mjs` — unit and E2E tests covering `llmJudge` framing, inbound
  `severity` stripping, `isPlainObject` guards, retry feedback notes, and error mapping.
- `python/tests/test_detectors_judge.py` — matching async Python unit and E2E tests.

### Changes in Existing Files

#### File: `ts/src/detectors/judge.ts`

- Replace stubs for `llmJudge(opts)` and `detect(ws, detector, opts)`:
  - Fence every evaluated window via `fence(window.text, {lang, label: 'transcript', mode:
    'judge'})` across all seven `Doc.channel` values (fresh nonce per attempt, integrating `rubric`
    into `system`).
  - Pass outbound `schemas/judge-response.schema.json`, `purpose: 'guard'`, `deadlineMs`,
    `attempt`, and `signal` to `JudgeTransport`.
  - On A5 retry (`attempt > 1`), append a structured feedback note listing only sorted deduplicated
    drop reason codes (`no_quote`, `outside_window`, `not_found`) and quote rules.
  - On reply, verify `json.findings` is an array, check `isPlainObject(item)` on each element
    before deleting any model-supplied `severity` key, validate against
    `schemas/judge-response.schema.json`, and return findings (`severity: null`) plus `windowMeta`
    (`callId`, `nonceSha256`).
  - Map internal `fence` failures and `JudgeTransport` throws to `judge_error`, timeouts or aborts
    to `judge_timeout`, and schema or non-object failures to `judge_invalid` in
    `DetectResult.errors`.
  - Implement `detect(ws, detector, opts)` enforcing overall `deadlineMs` and `AbortSignal` and
    returning `DetectResult` without propagating unhandled transport exceptions.

#### File: `python/inguard/detectors/judge.py`

- Replace stubs for `LlmJudge` and `detect` matching TypeScript framing, `isinstance(item, dict)`
  guard before removing `"severity"`, retry feedback, and error-code mapping identically.

#### File: `ts/test/stub-detectors-judge.test.mjs`

- Update `llmJudge` and `detect` E2E stub assertions to real fenced transport calls and results.

#### File: `python/tests/test_stub_detectors_judge.py`

- Update Python `LlmJudge` and `detect` E2E stub assertions to real fenced transport calls.

### Component Integration

`core.runGuard` (Task `001-20`) invokes `detect` with `llmJudge` and computes `severityOf()` on
validated findings; `detectors/judge` imports zero symbols from `core`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `detect` with `llmJudge` and a recorded fake `JudgeTransport` across all
   seven `Doc.channel` values in TS and Python.
   - Input Data: Windows from `title`, `transcript`, `external_context`, and `tool_result` docs
     plus fake `JudgeTransport`.
   - Expected Result: Every attempt uses `label: 'transcript', mode: 'judge'` with distinct fresh
     nonces and returns validated findings plus `windowMeta` (`callId`, `nonceSha256`).

### Unit Tests

1. **TC-UNIT-01:** Verify `llmJudge` strips inbound `severity` only after `isPlainObject(item)`,
   accepts omitted/`null`/empty `as_said`, and maps `findings: [null]`, unknown enums, or extra
   keys to `judge_invalid` (AC-1.5, AC-1.10).
   - Tested Function/Method: `llmJudge` / `LlmJudge`.
   - Input Data: Transport returning injected `severity: "low"`, `findings: [null]`,
     `as_said: null`, and unknown enum.
   - Expected Result: Injected `severity` stripped without error; `as_said: null` preserved; `null`
     element and unknown enum return `judge_invalid`.
2. **TC-UNIT-02:** Verify transport throw, timeout/`AbortSignal`, internal `fence` collision, and
   retry feedback (`attempt: 2`, sorted reason codes) produce exact `DetectResult.errors` and
   prompts (AC-1.2).
   - Tested Function/Method: `llmJudge`, `detect`.
   - Input Data: Throwing transport, timed-out transport, colliding `fence` stub, and retry opts.
   - Expected Result: Exact `judge_error` and `judge_timeout` codes; retry prompt contains only
     sorted drop reason codes and zero unverified quote text.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.2 (judge transport), AC-1.5 (inbound `severity` strip), and AC-1.10 pass in TS and
  Python.
- [x] `detectors/judge` contains zero imports from `core`.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). **Why `llmJudge` omits `severityOf`.** Leaving severity
computation to `core.runGuard` prevents a `core <-> detectors` cycle.
