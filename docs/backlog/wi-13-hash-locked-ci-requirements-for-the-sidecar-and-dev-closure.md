---
id: WI-13
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-13-hash-locked-ci-requirements-for-the-sidecar-and-dev-closure
effort: M
value: 'removes the remaining TLS and new-release trust from every CI gate job'
source: security audit M-1 (SEC-9)
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-13: Hash-locked CI requirements for the sidecar and dev closure

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-1.1 to AC-1.4, AC-1.6 and AC-1.7
> passed. Task 002-24 emits hashed locks for every closure and bounds the dev extras. Task 002-25
> installs only from them in every CI job and in the Python smoke. CI run 46694551848 ran all 14
> jobs with hashed installs, and run 46981773960 all 17. See SEC-9.

Extend `docker/generate-locks.py` (or add a sibling) to emit a hashed lock for the `.[sidecar,dev]` closure on linux x86_64 for CPython 3.12 and 3.14. In `.github/workflows/ci.yml` and `scripts/smoke-install-py.sh` install it with `--require-hashes --only-binary=:all:`, then `pip install -e . --no-deps`. Give the dev extras in `pyproject.toml` upper bounds. Add a test that the lock matches `pyproject.toml` (see WI-7).
