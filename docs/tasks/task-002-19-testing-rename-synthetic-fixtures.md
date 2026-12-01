# Task 002-19: Rename `python/tests/fixtures` to `python/tests/synthetic`

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-14

<!-- contract:goal -->

## Task Goal

Rename the Python fixture package to `python/tests/synthetic` and update every reference, so
that no directory or module named `fixtures` remains under `python/tests` (WI-5).

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `python/tests/fixtures/` → `python/tests/synthetic/`

- `git mv` the package: `__init__.py` and `make_synthetic_onnx.py` (AD-10 name).

#### File: every importer under `python/tests/` and `ts/test/`

- `from fixtures.make_synthetic_onnx import ...` becomes `from synthetic.make_synthetic_onnx
  import ...` in:
  - `python/tests/test_sidecar_core.py:16`;
  - `python/tests/test_sidecar_hardening.py:20`;
  - `python/tests/test_stub_sidecar.py:10`;
  - `ts/test/sidecar-integration.test.mjs:50` (the embedded Python snippet).
- The search command `git grep -n "fixtures" -- python ts docker .github scripts` then finds
  no path reference (the word in test titles of `test_schemas.py` and `schemas.test.mjs` is not
  a path).

#### File: `.github/workflows/ci.yml`

- The gate 5 fixture step: `PYTHONPATH=python/tests/fixtures` becomes
  `PYTHONPATH=python/tests/synthetic`.

#### File: `docker/test-sidecar-container.sh`

- `PYTHONPATH="$REPO_ROOT/python/tests/fixtures"` becomes `.../python/tests/synthetic`.

#### File: `python/tests/test_scaffold.py`

- New assertion (AC-14.6): no directory and no module named `fixtures` exists under
  `python/tests`.

#### File: `python/tests/.AGENTS.md`, `docker/.AGENTS.md`, `ts/test/.AGENTS.md`

- Name `python/tests/synthetic`.

#### File: `ts/test/ci-workflow.test.mjs`

- Assertions that match the old `PYTHONPATH` string move to the new one.

### Component Integration

Tasks 002-22 (BPE fixture) and 002-25 (hashed installs) build on the renamed package.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** the TS live sidecar test and the Python live tests build the fixture through the
   renamed package.
   - Expected Result: they pass unchanged.

### Unit Tests

1. **TC-UNIT-01 (AC-14.6):** `test_scaffold.py` walks `python/tests`.
   - Expected Result: no entry named `fixtures` or `fixtures.py`. Fails when the old directory
     is restored.
2. **TC-UNIT-02:** `grep -rn "python/tests/fixtures"` over the repository, excluding `docs/`,
   returns nothing.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 5 (fixture step) and gate 8 (container smoke builds the fixture).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-14.6: the package is renamed; `test_scaffold.py` asserts it; every reference, including
  both `PYTHONPATH` strings and the `.AGENTS.md` files, names `synthetic`.
- [x] Gates 5 and 8 pass on the PR branch (run ids in the hand-back).
- [x] Full regression passes.

## Notes

`[TESTING]` task.

**Why rename.** The test package name `fixtures` collides with the PyPI package `fixtures`
(WI-5).
