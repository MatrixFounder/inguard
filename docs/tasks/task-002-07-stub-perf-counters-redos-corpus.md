# Task 002-07: Performance Counters, Reference Paths, and `corpus/redos.json` (Stubs, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-12 and R-13 have no use case of their own)
- RTM: R-12, R-13

<!-- contract:goal -->

## Task Goal

Add test-only counters, the internal prepared-document and automaton modules as delegating stubs,
and the shared ReDoS corpus, so that Tasks 002-31 to 002-35 prove identical results against fixed
references.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/span/_prepared.ts` — internal module (not in `exports`).
  - `prepareDocument(doc: Doc, normalizeOpts?: NormalizeOptions): PreparedDoc`.
  - `verifySpanPrepared(finding: Finding, prepared: PreparedDoc, opts: VerifySpanOptions)`.
  - Stub: `PreparedDoc` holds the raw `doc`; `verifySpanPrepared` calls `verifySpan`.
- `python/inguard/span/_prepared.py` — `prepare_document(...)`, `verify_span_prepared(...)`,
  same stub behaviour.
- `ts/src/output/_aho.ts` — internal module.
  - `linearScan(text: string, patterns: readonly string[]): Match[]` — the current encode-variant
    scan of `checkOutput`, moved here unchanged as the reference implementation.
  - `buildMatcher(patterns: readonly string[]): { scan(text: string): Match[] }` — stub delegates
    to `linearScan`.
- `python/inguard/output/_aho.py` — `linear_scan(...)`, `build_matcher(...)`, same stub.
- `corpus/redos.json` — `{"vectors": [{"id", "pattern", "expected_safe"}]}`.
  - Accept: `(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$` (AC-13.1), and `(a?b)+`.
  - Reject: `(?:[0-9]+\.?)+`, `(?:[a-z.]+\.)+`, `(?:[a-z]+\s?)*`, and `(?:\w+\s?)*` (AC-13.3,
    rule C-2).
  - Amended 2026-12-01 (code review M-2/M-3): `(a?b)+` moves to accept under the AD-13 rule as
    written; `(?:[a-z]+\s?)*` is added because `(?:\w+\s?)*` is rejected earlier by
    `shorthand_char_class`. Seven vectors.
- `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py` — stub-stage tests. Tasks
  002-31, 002-32, and 002-35 change their assertions to the target values; Task 002-33 keeps
  TC-UNIT-03 as it is.

### Changes in Existing Files

#### File: `ts/src/tool_policy/index.ts` and `python/inguard/tool_policy/__init__.py`

- Add the named constant `TOOL_POLICY_CACHE_MAX_ENTRIES = 64` (rule C-14), not used yet.
- Add a test-only compile counter: TS `__toolPolicyStats()` in an internal module
  `ts/src/tool_policy/_stats.ts`; Python module-level `_COMPILE_COUNT` read through
  `_tool_policy_stats()`. Each policy compile increments it.

#### File: `ts/src/span/index.ts` and `python/inguard/span/__init__.py`

- Add a test-only counter of unit preparations, read through TS `__spanStats()` (internal module
  `ts/src/span/_stats.ts`) and Python `_span_stats()`; a reset function clears it per test.
- Scope of the counter (M-6): each normalization of a document unit inside the span module.
  That is each miss of the per-unit cache (Python `get_prepared` in `verify_span`, TS twin).
- Not counted: the normalization of the quote, the per-unit `normalize` of `runGuard`, and the
  view built by `scanRules`.

#### File: `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`

- `runGuard` calls `verifySpanPrepared` with one `prepareDocument` result per call. The stub
  keeps today's count of unit preparations.

#### File: `ts/src/output/index.ts` and `python/inguard/output/__init__.py`

- `checkOutput` calls `buildMatcher(...).scan(text)` for the encode-variant scan.

#### File: parity runners and pins

- Files: `ts/test/parity-runner.mjs`, `python/tests/parity_runner.py`, `scripts/run-parity.mjs`,
  `ts/test/parity.test.mjs`.
- New evaluator `redos`: per vector `{safe: <bool>}` from `checkRegexSafety` /
  `check_regex_safety`. `CORPORA` adds `redos`; pins move to the new counts.

### Component Integration

The counters are test-only and appear in no package `exports` map and no `__all__`. Task 002-31
fills the cache, 002-32 the prepared document, 002-33 the automaton, 002-35 the ReDoS rule.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `corpus/run_guard.json`, `corpus/output.json`, `corpus/span.json`,
   `corpus/tool_policy.json` in both runtimes after the moves.
   - Expected Result: every golden and outcome unchanged; parity `diffs=0`.
2. **TC-E2E-02:** `corpus/redos.json` in both runtimes.
   - Expected Result: today's outcome, `safe: false`, for all seven vectors; parity `diffs=0`.
   - Note: Task 002-35 asserts `expected_safe`.

### Unit Tests

1. **TC-UNIT-01:** 5 `check` calls with one unchanged policy → compile counter `5` (stub value).
2. **TC-UNIT-02:** one `runGuard` call with three unverifiable judge findings (`not_found`, so
   every unit is searched).
   - Setup: the three findings are non-critical (`mode: discussion_or_quote`, severity
     `medium`), so no A5 retry runs; the policy also sets `span.max_retries: 0`. The counter then
     sees exactly one `verifySpan` pass per finding.
   - One-unit document → unit-preparation counter `3` (stub value).
   - Four-unit document → counter `12` (stub value).
   - Note: Task 002-32 asserts `1` and `4` with the same setup.
3. **TC-UNIT-03:** `buildMatcher(p).scan(t)` equals `linearScan(t, p)` on `corpus/output.json`
   fragments.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] Internal modules, the constant, and the counters exist in both runtimes; no public export
  changes.
- [x] `corpus/redos.json` holds the AC-13.1 and AC-13.3 patterns; parity pins match.
- [x] Every existing corpus outcome and golden is unchanged.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[STUB CREATION]` task, cuttable with R-12 and R-13 (PLAN Notes, cut procedure). No latency gate
is added (TASK 001 D-10).

A cut of one Stage 5 task after this task landed removes its stub parts in the cut commit:
- its counter or delegating module and its stub test;
- for 002-35, `corpus/redos.json` with its pins.

**Why move the linear scan.** AC-12.4 compares the automaton with a retained linear-scan
reference. The reference exists before the automaton does.
