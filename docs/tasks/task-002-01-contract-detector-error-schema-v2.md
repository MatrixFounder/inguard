# Task 002-01: `detector_error`, `decision/2`, `audit/2`, and Archived `/1` Schemas

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-4: A custom detector fails
- RTM: R-05, R-14

<!-- contract:goal -->

## Task Goal

Add the closed code `detector_error` and move the decision and audit schemas to `/2` in both
runtimes, so that four code sets agree and stored `/1` documents keep a validator.

<!-- contract:changes -->

## Changes Description

### New Files

- `schemas/archive/decision.schema.json` — byte copy of `schemas/decision.schema.json` at
  `a2ba8a7`, taken with `git show a2ba8a7:schemas/decision.schema.json`.
- `schemas/archive/audit.schema.json` — byte copy of `schemas/audit.schema.json` at `a2ba8a7`.
- `ts/test/schema-migration.test.mjs` — archive, migration, and code-set tests (TS).
- `python/tests/test_schema_migration.py` — the same tests (Python).

### Changes in Existing Files

#### File: `schemas/decision.schema.json`

- `$id` becomes `inguard.decision/2`.
- The `ErrorCode` enum adds `detector_error`. No other change.

#### File: `schemas/audit.schema.json`

- `$id` and the `schema` const become `inguard.audit/2`.
- The `ErrorCode` enum adds `detector_error`. No other change.

#### File: `ts/src/_types.ts` and `python/inguard/_types.py`

- `ErrorCode` union / `Literal` and `ERROR_CODES` add `detector_error` (17 members).
- `AuditRecord.schema` becomes `'inguard.audit/2'` / `Literal["inguard.audit/2"]`.
- The `AuditRecord` docstring names `inguard.audit/2`:
  `python/inguard/_types.py:327@ee8925a` `Text-free`.

#### File: `ts/src/core/audit.ts` and `python/inguard/core/audit.py`

- `buildAuditRecord` / `build_audit_record` emit `schema: "inguard.audit/2"`.
- Every module docstring, function docstring, and `AuditError` message that names
  `inguard.audit/1` names `inguard.audit/2`.
- Check: `git grep -n "inguard.audit/1\|inguard.decision/1" -- ts/src python/inguard` returns
  nothing afterwards (whole trees, `.AGENTS.md` files included).

#### File: `ts/src/core/decide.ts` and `python/inguard/core/decide.py`

- No logic change: a known code outside `ALWAYS_HOLD` / `_ALWAYS_HOLD` already resolves as A1.
- Add a comment that names `detector_error` as an A1 code (AD-2).

#### File: `corpus/run_guard.json`

- Regenerate `decision_sha256` and `audit_sha256` with
  `RUN_GUARD_REGEN=1 node --test ts/test/run-guard.test.mjs`. Audit rows now carry `/2`.

#### File: `package.json`

- `files` gains `"!schemas/archive"` (ARCHITECTURE §3.3).

#### File: `pyproject.toml`

- Wheel and sdist targets exclude `schemas/archive` (ARCHITECTURE §3.3).
- The wheel maps `schemas` through `force-include`. If hatch `exclude` does not reach a
  force-included path, list the seven runtime schema files that exist at this task in
  `force-include` instead: `policy`, `finding`, `decision`, `audit`, `tool-policy`,
  `judge-response`, `sidecar-score` (`*.schema.json`). Task 002-02 adds `rules` and `doc`.
- The smoke assertion below decides between the two forms.

#### File: `scripts/smoke-install-ts.sh` and `scripts/smoke-install-py.sh`

- Assert that `schemas/archive` is absent from the `npm pack` listing, the installed npm
  package, the wheel (`inguard/_bundled/schemas/archive`), and the sdist.

#### File: `ts/test/schemas.test.mjs` and `python/tests/test_schemas.py`

- `EXPECTED_ERROR_CODES` adds `detector_error`; the expected ids name `/2`.
- The `VALID_AUDIT` fixtures carry `schema: 'inguard.audit/2'`:
  - `ts/test/schemas.test.mjs:142@ee8925a` `schema: 'inguard.audit/1'`;
  - `python/tests/test_schemas.py:147@ee8925a` `"schema": "inguard.audit/1"`.

#### File: tests that assert `inguard.audit/1`

Each assertion below changes to `inguard.audit/2`:

- `ts/test/audit-leakage.test.mjs:361@ee8925a` `r.record.schema === 'inguard.audit/1'`
- `python/tests/test_audit_leakage.py:416@ee8925a` `r["schema"] == "inguard.audit/1"`
- `ts/test/core-policy-audit.test.mjs:641@ee8925a` `row.schema, 'inguard.audit/1'`
- `python/tests/test_core_policy_audit.py:664@ee8925a` `assert row.schema == "inguard.audit/1"`
- `ts/test/stub-core-policy-audit.test.mjs:77@ee8925a` `auditRow.schema, 'inguard.audit/1'`
- `python/tests/test_stub_core_policy_audit.py:82@ee8925a` `assert audit_row.schema == "inguard.audit/1"`

#### File: `ts/src/.AGENTS.md` and `python/inguard/.AGENTS.md`

- Name `inguard.audit/2`, `inguard.decision/2`, and 17 codes.

### Component Integration

`decide` accepts `detector_error` as an overridable A1 code from this task on. Task 002-11 makes
`detect` and `runGuard` emit it.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `corpus/run_guard.json` in both runtimes and `run-parity`.
   - Input Data: every existing vector, regenerated goldens.
   - Expected Result: golden digests match; every audit row has `schema: "inguard.audit/2"`;
     `run-parity` reports `diffs=0` with unchanged counts.

### Unit Tests

1. **TC-UNIT-01 (AC-5.2):** code-set equality.
   - Tested Function/Method: `ERROR_CODES` (TS), `ERROR_CODES` (Python), both schema enums.
   - Input Data: the two schema files read from disk.
   - Expected Result: each runtime set equals both enums (17 members). Fails when one of the four
     lacks `detector_error`.
2. **TC-UNIT-02 (AC-14.3):** archive bytes.
   - Input Data: `schemas/archive/*.schema.json`.
   - Expected Result: sha256 equals the digest of the `a2ba8a7` file, pinned as a literal in the
     test. Fails on any byte change.
3. **TC-UNIT-03 (AC-14.3, UC-2 A1 and A2):** stored documents.
   - Input Data: a stored `inguard.decision/1` document and a stored `inguard.audit/1` row,
     written inline in both tests with identical content.
   - Expected Result: the decision validates against `decision/2`; the audit row validates against
     `schemas/archive/audit.schema.json`.
4. **TC-UNIT-04 (AC-5.5):** `decide` with `{source: 'acme:rules', code: 'detector_error'}`.
   - Input Data: default policy; a policy with `channel_error_overrides.<channel>: audit`.
   - Expected Result: `hold`, then `audit`. Fails when `detector_error` joins `ALWAYS_HOLD`.
5. **TC-UNIT-05 (AC-5.7):** `buildAuditRecord` emits `inguard.audit/2`; the audit-leakage tests
   pass with the `/2` schema assertion listed above.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- `bash scripts/smoke-install-ts.sh` and `bash scripts/smoke-install-py.sh` (archive absent). The
  host run of the Python smoke is valid until Task 002-25 (PLAN rule 7).
- CI: gate 1, and the smoke installs of gates 2 and 3.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-5.1: both `$id` values and the audit `schema` const read `/2`; the enums add only
  `detector_error`; the other seven schemas keep their ids.
- [x] AC-5.2: TC-UNIT-01 passes in both runtimes.
- [x] AC-5.5: TC-UNIT-04 passes in both runtimes.
- [x] AC-5.7: TC-UNIT-05 passes; the audit-leakage tests pass with their `/2` assertion.
- [x] AC-14.2: decision and audit ids are `/2` (the `rules/1` and `doc/1` part is Task 002-02).
- [x] AC-14.3: archive bytes, migration validation, and packaging absence pass.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[SETUP]` contract task, `tdd-strict`: TC-UNIT-01 and TC-UNIT-02 are written first and fail.

**Why archive outside the packages.** A consumer validator that loads `schemas/` would otherwise
pick up a stale `/1` id from the package (AD-2).
