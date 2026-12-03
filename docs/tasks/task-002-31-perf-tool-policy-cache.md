# Task 002-31: `tool_policy` Digest-Keyed Compile Cache (WI-1, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-12 has no use case of its own)
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Cache compiled tool policies by content digest in Python, so that repeated `check` calls
compile once and return identical verdicts.

Scope change (operator decision 2026-12-02, after review round 1): the cache is Python-only. TS
`check` compiles on every call, as in 0.1.0; the TS per-call digest costs more than the compile it
saves. AD-8 and rule C-14 carry the amendment.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `python/inguard/tool_policy/__init__.py`

Rule C-14 (AD-8):

1. Per call, snapshot the policy into isolated plain data and compute `sha256(jcs(snapshot))`
   with `_canonical`.
2. A snapshot failure (failing mapping, non-JSON value) returns `deny` / `policy_invalid` and
   never throws; nothing is cached. A JCS failure on a valid snapshot (lone surrogate) compiles
   the snapshot without the cache.
3. Look the digest up in an LRU of compiled policies bounded by
   `TOOL_POLICY_CACHE_MAX_ENTRIES = 64` (Task 002-07 constant).
4. On a miss, compile from the snapshot, never from the caller's object; store only a
   successful compile.
5. A `threading.Lock` guards the LRU; evicted and cleared entries are released outside it.
6. The snapshot copies keys and scalars to exact built-in types (the helper also snapshots
   `args`). A key yielded twice (content-equal keys or a multi-valued mapping) is rejected, not
   merged.

- No handle API and no new public export (T2-OQ-8).

#### File: `ts/src/tool_policy/index.ts`

- `check` compiles on every call, as in 0.1.0. The `errors` of each `ajv` validator and of its
  `$ref` sub-validators are reset after each validation.

#### File: `ts/src/tool_policy/_stats.ts`

- `TOOL_POLICY_CACHE_MAX_ENTRIES` removed (the bound is Python-only); test-only schema-cache probe
  `__setToolPolicySchemaCacheProbe` / `__toolPolicySchemaCacheValues`.

#### File: `python/tests/test_exports_surface.py`

- The cache internals (`_tool_policy_cache_entries`, `_clear_tool_policy_cache`, `_cache_get`,
  `_cache_put`, `_POLICY_CACHE`, `_POLICY_CACHE_LOCK`) stay out of `__all__`.

#### File: `ts/test/tool-policy.test.mjs` and `python/tests/test_tool_policy.py`

- Tests below.

#### File: `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py`

- TC-UNIT-01 of Task 002-07 (5 calls → counter `5`) changes to counter `1` in Python; TS stays
  at `5`.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the cache, its key, and its bound.

### Component Integration

`corpus/tool_policy.json` outcomes and digests stay identical.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `corpus/tool_policy.json` in both runtimes and `run-parity`.
   - Expected Result: every verdict and `args_sha256` unchanged; parity `diffs=0`.

### Unit Tests

1. **TC-UNIT-01 (AC-12.1):** 100 `check` calls with unchanged content → compile counter `1`
   (Python); TS: the counter grows by one per call.
2. **TC-UNIT-02 (AC-12.1):** call; mutate one rule of the caller's object; call again.
   - Expected Result: counter `2`; the second verdict reflects the new rule.
   - A third call with a fresh object equal to the old content leaves the counter at `2`.
   - Fails when the cache key ignores policy content (object identity or a constant key).
3. **TC-UNIT-03:** 65 distinct policies → the first is evicted; counter `66` after a repeat of
   the first.
4. **TC-UNIT-04:** a failing mapping (Python) → `deny` / `policy_invalid`, counter unchanged, no
   exception; in TS the per-call test covers a throwing getter, a proxy and a cycle.
5. **TC-UNIT-05 (Python):** every one-field change of a cached policy compiles again and equals a
   cold run (key over the whole policy).

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-12.1: TC-UNIT-01 to TC-UNIT-05 pass in Python; the TS per-call compile tests pass.
- [ ] AC-12.5 (WI-1 part): the hand-back records before and after timings of 1,000 `check`
  calls, with the per-call digest cost measured on its own.
- [ ] AC-12.7 input: the hand-back records the per-call time of `tool_policy.check` in both
  runtimes, measured as the P-2 record does. The record states about 460 µs (Python) and 36 µs
  (TS) before the cache. Task 002-38 compares the new figures with it.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`, cuttable with R-12. No latency gate (TASK 001 D-10).
