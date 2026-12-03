# Task 002-04: Sidecar Startup Contract — Digest Constants, Startup Codes, CLI Helpers (Stubs)

## Use Case Connection

- UC-1: Operator deploys the sidecar
- RTM: R-03, R-04

<!-- contract:goal -->

## Task Goal

Add the tokenizer digest constants, the closed set of startup failure codes, and the CLI helper
signatures to `inguard.sidecar`, so that Tasks 002-09 and 002-10 fill fixed interfaces. The task
also reproduces the tokenizer digest (AC-4.8 evidence).

<!-- contract:changes -->

## Changes Description

### New Files

- `python/tests/test_stub_sidecar_startup.py` — stub-stage tests of this task.

### Changes in Existing Files

#### File: `python/inguard/sidecar/model.py`

- Add `DEFAULT_HORIZON_TOKENIZER_SHA256` next to `DEFAULT_HORIZON_MODEL_SHA256`.
  - Value: `f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5`.
  - A comment names the repository `Horizon-Labs/prompt-injection-guard-base` and revision
    `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c` (TASK D-7).
- Add `TOKENIZER_SHA256_UNPINNED = "unpinned"`.
- Add `STARTUP_FAILURE_CODES: frozenset[str]` with the seven codes of ARCHITECTURE §4.1:
  `invalid_configuration`, `auth_token_required`, `model_file_missing`,
  `tokenizer_sha256_invalid`, `model_sha256_mismatch`, `tokenizer_sha256_mismatch`,
  `model_load_failed`.
- `SidecarErrorCode` adds `tokenizer_sha256_invalid` and `tokenizer_sha256_mismatch`.
- `SidecarConfig.expected_tokenizer_sha256` keeps its default `None` in this task.

#### File: `python/inguard/sidecar/__main__.py`

- Add `resolve_port(cli_port: str | None, environ: Mapping[str, str]) -> int`.
  - Stub: returns `int(cli_port)` when given, else `DEFAULT_PORT`.
  - Task 002-09 adds `INGUARD_PORT` and the `^[1-9][0-9]{0,4}$` rule.
- Add `parse_opt_in(raw: str | None) -> bool`.
  - Stub returns `False`. Task 002-09 adds the `1`-only rule and `invalid_configuration`.
- Add `check_bind_guard(host: str, token: str, opt_in: bool) -> str | None`.
  - `opt_in` is the parsed value of `parse_opt_in`.
  - Returns a startup code or `None`. Stub returns `None`.
- `main()` does not call the new helpers yet.
- `_fail(code)` checks membership in `STARTUP_FAILURE_CODES` with an explicit `if`; a code
  outside the set raises `ValueError` (a programming error). No `assert`: `python -O` strips it.

#### File: `python/inguard/sidecar/__init__.py`

- Export `DEFAULT_HORIZON_TOKENIZER_SHA256`, `TOKENIZER_SHA256_UNPINNED`, and
  `STARTUP_FAILURE_CODES` next to `DEFAULT_HORIZON_MODEL_SHA256` (AC-4.1).

#### File: `python/inguard/.AGENTS.md`

- List the new exports and helpers.

### Component Integration

`main()` keeps its current flow. Task 002-09 calls `parse_opt_in`, `resolve_port`, and
`check_bind_guard` in the rule C-9 order. Task 002-10 moves the `SidecarConfig` default to
`DEFAULT_HORIZON_TOKENIZER_SHA256`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `main()` on the synthetic fixture with `--host 127.0.0.1` keeps today's
   behaviour.
   - Input Data: fixture model dir, its model and tokenizer digests, a stubbed `_serve`.
   - Expected Result: `main` returns `0`; the stubbed `_serve` receives host `127.0.0.1` and port
     `8080`.
   - Note: the stub stage asserts unchanged behaviour.

### Unit Tests

1. **TC-UNIT-01 (AC-4.1):** `DEFAULT_HORIZON_TOKENIZER_SHA256` equals the literal of TASK D-7;
   `inguard.sidecar` exports it next to `DEFAULT_HORIZON_MODEL_SHA256`.
   - Fails when one hex digit changes.
2. **TC-UNIT-02:** `STARTUP_FAILURE_CODES` has exactly the seven codes listed above.
3. **TC-UNIT-03:** stub helpers.
   - Expected Result: `resolve_port("9091", {})` is `9091`; `resolve_port(None, {})` is `8080`;
     `check_bind_guard("0.0.0.0", "", False)` is `None`; `parse_opt_in("1")` is `False`.
   - Note: Task 002-09 changes these assertions to the rule C-9 outcomes.
4. **TC-UNIT-04 (m-18):** `_fail("not_a_code")` raises `ValueError`, also under
   `python -O` (the test runs one subprocess with `-O`).

### Digest reproduction (AC-4.8 evidence)

1. Create a temporary directory outside the repository (`mktemp -d`).
2. Query the Hugging Face API for `tokenizer.json` of `Horizon-Labs/prompt-injection-guard-base`
   at revision `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c`; record the LFS oid and the size.
3. Download the file into the temporary directory; run `shasum -a 256` on it.
4. Both values equal `f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5`, and the
   size is 34,387,758 bytes. The hand-back records the oid, the size, and the `shasum` line.
5. Delete the temporary directory. Nothing is written inside the repository.

If the value differs or cannot be reproduced, the constant is not committed and the task stops
(AC-4.8). The orchestrator's check of 2026-11-30 is TASK D-7.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-4.1 (constant and literal test): TC-UNIT-01 passes.
- [x] AC-4.8 (evidence): the reproduction above is in the hand-back; Task 002-38 copies it into
  the PR description.
- [x] Constants, code set, and helper signatures exist and are exported as listed.
- [x] Startup behaviour is unchanged; TC-E2E-01 passes.
- [x] No Dockerfile, container script, or middleware file is touched.
- [x] Full regression passes; `python/inguard/.AGENTS.md` updated.

## Notes

**Deviation (code review B-1, 2026-12-01).** One startup output changed: a warm-up
`WindowExceedsMaxTokens` now prints `startup_failed` with `model_load_failed` and
`detail: "WindowExceedsMaxTokens"` instead of `window_exceeds_max_tokens`. This follows data-model
§4.1 and rule C-9 step 5; the new `_fail` membership check would otherwise raise a traceback.

`[STUB CREATION]` task, Python only.

**Why the literal now.** The digest is a verified input (TASK D-7). Tasks 002-09 and 002-10
depend on its name, not on its use.
