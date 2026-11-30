# Task 002-31: `tool_policy` Digest-Keyed Compile Cache (WI-1, Cuttable)

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-12 has no use case of its own)
- RTM: R-12

<!-- contract:goal -->

## Task Goal

Cache compiled tool policies by content digest, so that repeated `check` calls compile once and
return identical verdicts.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/tool_policy/index.ts` and `python/inguard/tool_policy/__init__.py`

Rule C-14 (AD-8):

1. Per call, snapshot the policy into isolated plain data and compute `sha256(jcs(snapshot))`
   with `_canonical`.
2. A snapshot or JCS failure (throwing getter, proxy, non-JSON value) returns `deny` /
   `policy_invalid` and never throws; nothing is cached.
3. Look the digest up in an LRU of compiled policies bounded by
   `TOOL_POLICY_CACHE_MAX_ENTRIES = 64` (Task 002-07 constant).
4. On a miss, compile from the snapshot, never from the caller's object; store only a
   successful compile.
5. Python guards the LRU with a `threading.Lock`.

- No handle API and no new public export (T2-OQ-8).

#### File: `ts/test/tool-policy.test.mjs` and `python/tests/test_tool_policy.py`

- Tests below.

#### File: `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py`

- TC-UNIT-01 of Task 002-07 (5 calls → counter `5`) changes to counter `1`.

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

1. **TC-UNIT-01 (AC-12.1):** 100 `check` calls with unchanged content → compile counter `1`.
2. **TC-UNIT-02 (AC-12.1):** call; mutate one rule of the caller's object; call again.
   - Expected Result: counter `2`; the second verdict reflects the new rule.
   - A third call with a fresh object equal to the old content leaves the counter at `2`.
   - Fails when the cache key ignores policy content (object identity or a constant key).
3. **TC-UNIT-03:** 65 distinct policies → the first is evicted; counter `66` after a repeat of
   the first.
4. **TC-UNIT-04:** a policy with a throwing getter (TS) / a failing mapping (Python) → `deny` /
   `policy_invalid`, counter unchanged, no exception.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-12.1: TC-UNIT-01 to TC-UNIT-04 pass in both runtimes.
- [ ] AC-12.5 (WI-1 part): the hand-back records before and after timings of 1,000 `check`
  calls, with the per-call digest cost measured on its own.
- [ ] AC-12.7 input: the hand-back records the per-call time of `tool_policy.check` in both
  runtimes, measured as the P-2 record does. The record states about 460 µs (Python) and 36 µs
  (TS) before the cache. Task 002-38 compares the new figures with it.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`, cuttable with R-12. No latency gate (TASK 001 D-10).
