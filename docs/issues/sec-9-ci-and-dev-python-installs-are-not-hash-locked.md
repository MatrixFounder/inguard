---
id: SEC-9
type: known-issue
status: fixed
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-9-ci-and-dev-python-installs-are-not-hash-locked
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# SEC-9: CI and dev Python installs are not hash-locked

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-1.1 to AC-1.3 passed.
>
> - AC-1.1, Task 002-24: hashed locks for every closure that a CI job or smoke script installs
>   (`ci/locks/*.lock`, `docker/requirements-*.lock`), emitted by `docker/generate-locks.py`.
> - AC-1.2 and AC-1.3, Task 002-25: every `pip install` in `.github/workflows/ci.yml` and
>   `scripts/smoke-install-py.sh` uses `--require-hashes --only-binary=:all:`, and
>   `ts/test/ci-workflow.test.mjs` fails on a bare specifier (the hashed-install test).
> - CI-only part: run 46694551848 on `eefc1db` ran all 14 jobs with hashed installs (TC-E2E-01); run
>   46981773960 on `80a61a5` passed all 17 jobs.
>
> Work-item WI-13 is done.

Security audit M-1 (`docs/audit/security-001.md`), CWE-1357 / CWE-829. `.github/workflows/ci.yml` runs `pip install -e '.[sidecar,dev]'` and `'.[sidecar]'` without `--require-hashes`; `pyproject.toml` gives the dev extras (`pytest`, `pytest-asyncio`, `build`) no upper bound, and transitive dependencies resolve fresh on every run. A malicious new release of any package in the closure runs inside every gate job and can fake gate results. pip itself is hash-pinned since the C-1 remediation (`scripts/requirements-pip.lock`). The sidecar image is not affected: it installs only from `docker/requirements-*.lock` with `--require-hashes`. Work: WI-13.
