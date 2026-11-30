---
id: SEC-9
type: known-issue
status: open
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-9-ci-and-dev-python-installs-are-not-hash-locked
---
# SEC-9: CI and dev Python installs are not hash-locked

Security audit M-1 (`docs/audit/security-001.md`), CWE-1357 / CWE-829. `.github/workflows/ci.yml` runs `pip install -e '.[sidecar,dev]'` and `'.[sidecar]'` without `--require-hashes`; `pyproject.toml` gives the dev extras (`pytest`, `pytest-asyncio`, `build`) no upper bound, and transitive dependencies resolve fresh on every run. A malicious new release of any package in the closure runs inside every gate job and can fake gate results. pip itself is hash-pinned since the C-1 remediation (`scripts/requirements-pip.lock`). The sidecar image is not affected: it installs only from `docker/requirements-*.lock` with `--require-hashes`. Work: WI-13.
