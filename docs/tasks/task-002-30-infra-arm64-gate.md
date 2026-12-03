# Task 002-30: arm64 Container Smoke Job

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-3: Maintainer merges a change under CI
- RTM: R-02

<!-- contract:goal -->

## Task Goal

Add gate 10, which builds `docker/sidecar.Dockerfile` natively on `ubuntu-24.04-arm` and passes
the container smoke, so that the arm64 install and the `SIGINT` stop are exercised in CI (Q-10).

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `.github/workflows/ci.yml`

- New job `container-arm64`, name `gate 10 - sidecar container smoke (arm64)`,
  `runs-on: ubuntu-24.04-arm`:
  1. checkout and `setup-python` 3.12, pinned by SHA as in the other jobs;
  2. venv; `scripts/requirements-pip.lock`; `ci/locks/dev-cp312.lock` (aarch64 hashes, Task
     002-24); `docker/requirements-build.lock`; the project with
     `--no-deps --no-index --no-build-isolation`;
  3. `bash docker/test-sidecar-container.sh` (native build, token, `INGUARD_PORT=9090` run, stop
     check, Task 002-29).
- Fallback if the runner label is unavailable: the same steps on `ubuntu-24.04` with
  `docker/setup-qemu-action` and `docker/setup-buildx-action` pinned by SHA and
  `--platform linux/arm64`. The PR notes record which form ran.

#### File: `docker/sidecar.Dockerfile`

- `ARG PYTHON_IMAGE` digest is the multi-platform index digest of `python:3.12-slim`. The
  developer checks it with `docker buildx imagetools inspect` in the CI log; a single-platform
  digest is replaced by the index digest.

#### File: `ts/test/ci-workflow.test.mjs`

- Gate 10 structural test: runner label, locks, the shared smoke script, the no-`eval` rule.

#### File: `docker/.AGENTS.md`

- Name gate 10 and its fallback.

#### Carried from the Task 002-26 review (ci.yml surface pin)

- Task 002-26 pins the executable surface of `ci.yml` (workflow keys, every job's keys, every
  step's keys with `run` as logical lines) against a committed fixture, and keeps the
  `gateProblems` rules as the policy layer. The fixture file and its regeneration helper are named
  in `ts/test/.AGENTS.md`. A new job or step regenerates the fixture with that helper in the same
  diff; the test never regenerates it.
- New steps also pass `gateProblems`: no `set` or `shopt`; a step `if:` only as `always()`; no
  job-level `if:`; `continue-on-error` only on the one advisory step of job `container`; a tool
  under `$RUNNER_TEMP` only through the tool table (`bin/trivy`, `bin/cosign`,
  `<name>-env/bin/{python,pip-audit,checkov}`), with no `..`, glob or brace characters in a
  command word; no write to `$GITHUB_PATH`; no `$GITHUB_ENV` write other than the existing
  `INGUARD_PYTHON` line; no assignment to `RUNNER_*`, `GITHUB_*`, `HOME`, `PATH`, `BASH_ENV`, `ENV`
  or `DOCKER_CONFIG`; no `GITHUB_EVENT_PATH` and no bare `github` context in `${{ }}`.

### Component Integration

Every committed digest comes from a verified source (AC-2.6): the base image index digest from
the registry manifest, wheel hashes from `docker/generate-locks.py`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** CI run of gate 10 on the PR branch.
   - Expected Result: the native arm64 build installs the runtime lock with
     `--require-hashes`; both smoke runs reach `healthy`; both stops exit `0` in under 10 s.

### Unit Tests

1. **TC-UNIT-01:** gate 10 structural test passes; an in-memory copy that installs without
   `--require-hashes` fails it.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 10; gate 9 (it scans the edited `ci.yml`).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-2.6: gate 10 builds natively (or the recorded fallback runs), installs the runtime lock,
  and passes the container smoke.
- [ ] The base image reference is the multi-platform index digest.
- [ ] Gates 9 and 10 pass on the PR branch (run ids in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` updated.

## Notes

`[INFRASTRUCTURE]` task. The repository is public, which the `ubuntu-24.04-arm` label requires
(ARCHITECTURE §6.3).
