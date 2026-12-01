# Task 002-10: Fail-Closed Tokenizer Digest

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-04

<!-- contract:goal -->

## Task Goal

Check `tokenizer.json` against `DEFAULT_HORIZON_TOKENIZER_SHA256` by default, with `unpinned` as
the only opt-out, so that a tokenizer mismatch fails startup with `tokenizer_sha256_mismatch`
before bind.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `python/inguard/sidecar/model.py`

- `SidecarConfig.expected_tokenizer_sha256: str = DEFAULT_HORIZON_TOKENIZER_SHA256` (AC-4.2).
- `config_from_env`: `INGUARD_TOKENIZER_SHA256` unset → the built-in constant; set → the raw
  value. A custom `INGUARD_MODEL_SHA256` does not unpin the tokenizer (AC-4.6).
- `_read_verified(config)` follows rule C-9 step 5:
  1. Normalize the model digest (trim, lowercase); blank or malformed →
     `model_sha256_mismatch`.
  2. Normalize the tokenizer digest the same way. `None`, empty, or neither 64 hex nor
     `unpinned` → `tokenizer_sha256_invalid`. With both invalid, step 1 reports.
  3. Read both files once (`model_file_missing`).
  4. Compare the model digest (`model_sha256_mismatch`).
  5. Unless the value is `unpinned`, compare the tokenizer digest
     (`tokenizer_sha256_mismatch`). Today this case reports `model_sha256_mismatch`.

#### File: `python/inguard/sidecar/app.py`

- Remove the `tokenizer_unpinned` WARNING event.
- The lifespan logs the WARNING event `tokenizer_pin_disabled` whenever the config holds
  `TOKENIZER_SHA256_UNPINNED`, also for embedders that build `SidecarConfig` directly.

#### File: synthetic-fixture tests

- Files: `python/tests/test_sidecar_core.py`, `python/tests/test_sidecar_hardening.py`,
  `ts/test/sidecar-integration.test.mjs`.
- Every synthetic-fixture config sets the fixture tokenizer digest, never the opt-out (AC-4.7).

#### File: `python/tests/test_sidecar_real_mirror.py`

- Expect `DEFAULT_HORIZON_TOKENIZER_SHA256` for the mirror tokenizer. CI does not run this test
  (TASK §3).

#### File: `python/inguard/.AGENTS.md`

- Describe the default digest, the opt-out, the two codes, and the event.

#### File: `python/tests/test_stub_sidecar_startup.py` (carried from the Task 002-04 review, m-7)

- It asserts that `SidecarConfig(model_dir=...)` has `expected_tokenizer_sha256 is None`, the
  stub-stage default. This task changes the default to `DEFAULT_HORIZON_TOKENIZER_SHA256`; update
  that assertion in the same change.

### New Files

- `python/tests/test_sidecar_tokenizer_digest.py` — the tests below.

### Component Integration

`docker/test-sidecar-container.sh` and the gate 5 fixture step of `.github/workflows/ci.yml`
already pass `INGUARD_TOKENIZER_SHA256` with the fixture digest. TC-UNIT-06 asserts it.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-4.3):** `python -m inguard.sidecar` on a fixture copy with one changed byte in
   `tokenizer.json`, model digest correct, tokenizer digest = the original fixture digest.
   - Expected Result: exit non-zero, `startup_failed` line with `tokenizer_sha256_mismatch`,
     nothing bound. Fails when the tokenizer comparison is removed.

### Unit Tests

1. **TC-UNIT-01 (AC-4.2):** `SidecarConfig(model_dir=...)` and `config_from_env` without
   `INGUARD_TOKENIZER_SHA256` hold `DEFAULT_HORIZON_TOKENIZER_SHA256`; `create_app` on the
   fixture with that default fails `tokenizer_sha256_mismatch`.
2. **TC-UNIT-02 (AC-4.4):** `INGUARD_TOKENIZER_SHA256` values `unpinned`, `UNPINNED`,
   ` unpinned ` → start; one `tokenizer_pin_disabled` WARNING line; no `tokenizer_unpinned`
   line.
3. **TC-UNIT-03 (AC-4.5):** values `""`, `"zz"`, 63 hex characters, and `SidecarConfig(...,
   expected_tokenizer_sha256=None)` → `tokenizer_sha256_invalid`. Uppercase hex of the fixture
   digest → start.
4. **TC-UNIT-04 (AC-4.6):** custom `INGUARD_MODEL_SHA256` = fixture model digest, tokenizer
   variable unset → `tokenizer_sha256_mismatch`.
5. **TC-UNIT-05 (rule C-9):** both digests malformed → `model_sha256_mismatch`.
6. **TC-UNIT-06 (AC-4.7):** `docker/test-sidecar-container.sh` and `.github/workflows/ci.yml`
   set `INGUARD_TOKENIZER_SHA256`; neither file holds the value `unpinned`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gates 5 and 8.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-4.1: the constant is exported next to `DEFAULT_HORIZON_MODEL_SHA256` (Task 002-04
  literal test still passes).
- [ ] AC-4.2 to AC-4.6: TC-E2E-01 and TC-UNIT-01 to TC-UNIT-05 pass.
- [ ] AC-4.7: TC-UNIT-06 passes; fixture tests use the fixture digest.
- [ ] AC-4.8 (code part): `test_sidecar_real_mirror.py` expects the constant.
- [ ] AC-4.8 (evidence): the reproduction of Task 002-04 exists in its hand-back; this task
  changes no digest value.
- [ ] Full regression passes; `.AGENTS.md` updated.

## Notes

`[HARDENING]`, `tdd-strict`, Python only.

The digest reproduction of AC-4.8 runs in Task 002-04, before the constant is used.

**Why `unpinned` and not an empty value.** A blank variable in a deployment template would
disable the check with no log line (AD-4).
