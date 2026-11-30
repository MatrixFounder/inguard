---
id: WI-13
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-13-hash-locked-ci-requirements-for-the-sidecar-and-dev-closure
effort: M
value: 'removes the remaining TLS and new-release trust from every CI gate job'
source: security audit M-1 (SEC-9)
---
# WI-13: Hash-locked CI requirements for the sidecar and dev closure

Extend `docker/generate-locks.py` (or add a sibling) to emit a hashed lock for the `.[sidecar,dev]` closure on linux x86_64 for CPython 3.12 and 3.14. In `.github/workflows/ci.yml` and `scripts/smoke-install-py.sh` install it with `--require-hashes --only-binary=:all:`, then `pip install -e . --no-deps`. Give the dev extras in `pyproject.toml` upper bounds. Add a test that the lock matches `pyproject.toml` (see WI-7).
