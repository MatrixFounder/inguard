# Task 002-15: Shipped Defaults Switch to `wi63-v2`

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-6: Policy sets `span.max_units` other than 2
- RTM: R-07

<!-- contract:goal -->

## Task Goal

Name `wi63-v2` in every shipped policy and stub judge and regenerate the digests that depend on
them, so that every shipped default sends the `span.max_units` limit to the judge.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `assets/policies/default-v1.yaml`

- The judge detector names rubric `wi63-v2`.
- `version` becomes `"1.1.0"` (AD-6). The policy still holds no `stop` action.

#### File: `eval/stop-eval-policy.yaml`

- The judge detector names rubric `wi63-v2`.

#### File: `ts/src/eval-kit/index.ts` and `python/inguard/eval_kit/__init__.py`

- The stub judges build on `wi63-v2`: TS `rubric: 'wi63-v1'` and Python `rubric="wi63-v1"`
  become `wi63-v2`.

#### File: `ts/test/_run-guard-harness.mjs` and `python/tests/test_run_guard.py`

- The harness default judge rubric becomes `wi63-v2` (Task 002-14 field default).
- Unit tests in `python/tests/test_run_guard.py` that build `LlmJudge(..., rubric="wi63-v1")` on
  purpose for v1 behaviour keep `wi63-v1`; the others follow the default.

#### File: `corpus/run_guard.json`

- `base_policy` names rubric `wi63-v2`. If `base_policy` is a copy of `default-v1.yaml`, its
  `version` follows the file to `1.1.0`.
- Regenerate every golden: `RUN_GUARD_REGEN=1 node --test ts/test/run-guard.test.mjs`.
- `corpus/smoke_dataset.jsonl` stays byte-identical (a copy of the probe dataset).

#### File: `eval/baseline.json`

- Regenerate with `node eval/make-baseline.mjs --write`; `--check` then passes.

#### File: tests that read `default-v1.yaml` and pin its content

- `DEFAULT_V1_SHA256` moves to the new digest in:
  - `ts/test/core-policy-audit.test.mjs:23@ee8925a` `const DEFAULT_V1_SHA256`;
  - `ts/test/stub-core-policy-audit.test.mjs:7` `const DEFAULT_V1_SHA256`;
  - `python/tests/test_core_policy_audit.py:52@ee8925a` `DEFAULT_V1_SHA256 =`;
  - `python/tests/test_stub_core_policy_audit.py:28` `DEFAULT_V1_SHA256 =`.
- Version assertions and mutations of the loaded `DEFAULT_YAML` move from `1.0.0` to `1.1.0`:
  - `ts/test/core-policy-audit.test.mjs` lines 222–255 (@ee8925a) (`version: "1.0.0"` replacements and
    `assert.equal(p.version, '1.0.0', label)`);
  - `python/tests/test_core_policy_audit.py` lines 262–286 and 562 (@ee8925a) (`POLICY_REF` version).
  - Each `.replace(...)` mutation gains an assertion that the mutated text differs from
    `DEFAULT_YAML`, so a pattern that no longer matches fails the test.
- `ts/test/assets.test.mjs` and `python/tests/test_assets.py`: the default-v1 rubric and version
  checks.
- `ts/test/eval-kit.test.mjs` and `python/tests/test_eval_kit.py`: the policy drift guard and
  the stub judge source id.
- Inline synthetic policies with their own `version: "1.0.0"` (`ts/test/parity-runner.mjs`,
  `python/tests/parity_runner.py`, `ts/test/output.test.mjs`, `ts/test/stub-output.test.mjs`,
  `python/tests/_resolved_policy.py`) do not read `default-v1.yaml` and stay unchanged.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`, `eval/.AGENTS.md`

- Name `wi63-v2` as the shipped rubric and `wi63-v1` as kept for recorded measurements.

### Component Integration

README examples are Task 002-37 (AC-7.5, README part). `runGuard` does not compare the judge's
rubric with the policy (AD-6).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** offline eval regression in both runtimes.
   - Input Data: `corpus/smoke_dataset.jsonl`, `eval/stop-eval-policy.yaml`, stub judges.
   - Expected Result: `node eval/make-baseline.mjs --check` passes against the regenerated
     baseline; the Python eval-kit suite passes.
2. **TC-E2E-02:** `corpus/run_guard.json` in both runtimes and `run-parity`.
   - Expected Result: regenerated goldens match; parity `diffs=0`; counts unchanged.

### Unit Tests

1. **TC-UNIT-01 (AC-7.5):** `default-v1.yaml` names `wi63-v2`, `version` is `1.1.0`, and no
   value is `stop`.
2. **TC-UNIT-02 (AC-7.5):** a stub judge of the eval kit reports source `judge:wi63-v2`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- `node eval/make-baseline.mjs --check`
- CI: gate 1 (default-v1 without `stop`), gate 7 (baseline check).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-7.5 (code part): policies, eval-kit stub judges, `corpus/run_guard.json`, the offline
  baseline, and every `policy_sha256` expectation name or follow `wi63-v2`; `version` is `1.1.0`.
- [x] The default policy holds no `stop` action (gate 1).
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`. The `policy_sha256` change of `default-v1` is a CHANGELOG item (Task
002-37).
