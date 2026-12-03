# Task 002-36: Version `0.2.0` in Every Manifest and Constant

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-14

<!-- contract:goal -->

## Task Goal

Set version `0.2.0` in the three manifests and both source constants and add one equality test,
so that a manifest and a constant cannot disagree (TASK D-4, AD-12).

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/test/version.test.mjs` — the equality test.

### Changes in Existing Files

#### File: `package.json`, `package-lock.json`, `pyproject.toml`

- `version` becomes `0.2.0`. In `package-lock.json` both the root `version` and
  `packages[""].version` change; run `npm install --package-lock-only --ignore-scripts` to
  rewrite it.

#### File: `ts/src/index.ts` and `python/inguard/__init__.py`

- `PACKAGE_VERSION` becomes `'0.2.0'` / `"0.2.0"`.

#### File: `ts/test/scaffold.test.mjs` and `python/tests/test_scaffold.py`

- The `PACKAGE_VERSION` assertions read `0.2.0`.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Name the version.

### Component Integration

The `v0.2.0` tag is an operator action after merge (TASK §3). No npm or PyPI publishing.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `bash scripts/smoke-install-ts.sh` on the host.
   - Expected Result: the installed npm package reports `PACKAGE_VERSION === '0.2.0'` in ESM and
     CJS.
2. **TC-E2E-02:** the smoke installs of gate 3 (Python 3.12, 3.14) on the PR branch.
   - Expected Result: the wheel and sdist file names carry `0.2.0`; the installed package reports
     `PACKAGE_VERSION == "0.2.0"`. The Python smoke is CI-only from Task 002-25 on (PLAN rule 7).

### Unit Tests

1. **TC-UNIT-01 (AC-14.1):** `version.test.mjs` reads `package.json`, `package-lock.json` (both
   fields), `pyproject.toml`, `ts/src/index.ts`, and `python/inguard/__init__.py`.
   - Expected Result: all six values are equal. Fails when one value differs.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: smoke installs of gates 2 and 3.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-14.1: the three manifests read `0.2.0`; TC-UNIT-01 passes and fails on a planted
  difference.
- [ ] The TS smoke passes on the host; the gate 3 smoke run ids are in the hand-back.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[DOCUMENTATION]` task.

**Why `0.2.0`.** `0.1.1` would hide a schema id change and a startup-failure default change;
`1.0.0` waits for the v1 `stop` measurement (TASK D-4).
