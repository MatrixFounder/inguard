# Task 002-25: Hashed Installs in CI and the Smoke Script

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-01, R-11

<!-- contract:goal -->

## Task Goal

Switch every CI `pip install` to a hashed lock, so that no CI step resolves a Python package
from a bare specifier. The project itself keeps one allowed form.

<!-- contract:changes -->

## Changes Description

### New Files

- `scripts/check_wheel_metadata.py` — `compare(metadata_text: str, pyproject_text: str) ->
  list[str]` returns the differences between the wheel `Requires-Dist` entries and the
  `pyproject.toml` dependency lists (base and extras); CLI exit `1` on a difference.
- `python/tests/test_wheel_metadata.py` — unit tests of `compare` on fixed texts.

### Changes in Existing Files

#### File: `.github/workflows/ci.yml`

Every `pip install` reads a lock with `--require-hashes --only-binary=:all:`. The project itself
installs only as `--no-deps --no-index --no-build-isolation`, after its locks and after
`docker/requirements-build.lock` (AC-1.2).

| Job | Lock(s) before the project install |
| --- | --- |
| gate 2 (Node 22, 24) | `ci/locks/dev-cp312.lock` |
| gate 3 python 3.12 / 3.14 | `ci/locks/dev-cp312.lock` / `ci/locks/dev-cp314.lock` |
| gate 4 | `ci/locks/core-cp312.lock` (replaces `pip install -e .`) |
| gate 5 python 3.12 / 3.14 | `ci/locks/dev-cp312.lock` / `ci/locks/dev-cp314.lock` |
| gate 6 sidecar env | `docker/requirements-sidecar.lock` (replaces `pip install '.[sidecar]'`) |
| gate 6 audit env | `ci/locks/pip-audit.lock` (replaces `pip-audit==2.10.1`) |
| gate 8 | `ci/locks/dev-cp312.lock` |

- `scripts/requirements-pip.lock` stays the first install of every venv (C-1).

#### File: `scripts/smoke-install-py.sh`

Every project install uses the one allowed form `--no-deps --no-index --no-build-isolation`,
for an editable checkout, a wheel, and an sdist alike (m-10). Each venv installs
`docker/requirements-build.lock` before it.

- Base wheel: core lock of the running interpreter, then the wheel in the project form.
- `[sidecar]` wheel: `docker/requirements-sidecar.lock` on cp312, `ci/locks/dev-cp314.lock` on
  cp314, then the wheel in the project form. The developer records the cp314 choice in the PR
  notes.
- sdist: `docker/requirements-build.lock` (hatchling, AC-11.6), the core lock, then the sdist in
  the project form.
- After the build, run `scripts/check_wheel_metadata.py` on the wheel `METADATA` (AC-1.7).
- From this task on, the script installs from linux-only locks. It runs in CI only (PLAN
  rule 7); a host run on darwin fails at `--require-hashes --only-binary=:all:`.

#### File: `ts/test/ci-workflow.test.mjs`

- New test (AC-1.3): every `pip install` line of `ci.yml` and `scripts/smoke-install-py.sh`
  carries `--require-hashes --only-binary=:all:` with `-r <lock>` of a committed lock, or the
  project form `--no-deps --no-index --no-build-isolation`.
- The test names the three former lines: `pip install '.[sidecar]'`, `pip install -e .`, and the
  `"$target"` install of the smoke script.
- Mutation cases applied in memory: a bare `pip install foo` and a lock path that does not exist
  each fail the test.
- The existing gate 3 test keeps asserting that both gate 3 entries run
  `scripts/smoke-install-py.sh`. A mutation that drops the step fails it, so the CI-only smoke
  stays wired into gate 3.

#### File: `scripts/.AGENTS.md`, `ts/test/.AGENTS.md`

- Describe the lock per job and the metadata check.

#### Carried from the Task 002-24 review

- `docker/generate-locks.py` holds two exact-pin age exceptions (httpx 0.29.0, uvicorn 0.55.0).
  Each makes a regeneration fail once its pin is past 7 days (2026-12-03 15:58Z and 2026-12-05
  13:03Z), so the maintainer removes it. Do not add a CI step that regenerates the locks on every
  run; the offline lock test is the CI check. Remove both exceptions from `AGE_EXCEPTIONS` when a
  regeneration first reports them as no longer needed.

### Component Integration

The smoke script no longer exercises `Requires-Dist` resolution; `check_wheel_metadata.py`
replaces that coverage (AC-1.7).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** CI run of all 14 existing jobs on the PR branch.
   - Expected Result: every job passes with hashed installs.
   - The two gate 3 entries (Python 3.12, 3.14) run `scripts/smoke-install-py.sh`: wheel,
     `[sidecar]` wheel, and sdist install from locks and import; the metadata check passes. Their
     run ids are the evidence for the install paths (M-1).

### Unit Tests

1. **TC-UNIT-01 (AC-1.3):** the workflow test passes on the real files and fails on each
   in-memory mutation.
2. **TC-UNIT-02 (AC-1.7):** `compare` on a `METADATA` text missing `certifi>=2026.10.18`
   returns one difference; on a matching text returns none.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- `bash scripts/smoke-install-ts.sh`
- CI: all 14 existing jobs. The host does not run `scripts/smoke-install-py.sh` from this task
  on.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.2: every install line uses a lock or the project form.
- [x] AC-1.3: TC-UNIT-01 passes.
- [ ] AC-1.6: no CI install resolves without hashes.
- [ ] AC-1.7: the metadata check runs in the smoke script and TC-UNIT-02 passes.
- [ ] AC-11.6: `hatchling` in the sdist smoke comes from `docker/requirements-build.lock`.
- [ ] All 14 existing CI jobs pass on the PR branch (run ids in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[DEPLOYMENT]` task. The unicode job installs nothing and needs no lock (ARCHITECTURE §10.2).

**Why the Python smoke becomes CI-only.** The locks carry linux hashes only; a darwin host has no
matching wheel ⇒ `--require-hashes --only-binary=:all:` fails there (plan review M-1).
