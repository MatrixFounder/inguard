# Task 007-03: Release 0.5.0 documents

- **RTM:** R-04. **Acceptance:** TASK AC-4.1 to AC-4.4.

## Changes

- `package.json`, `package-lock.json`, `pyproject.toml`, `ts/src/index.ts`,
  `python/inguard/__init__.py` and the two scaffold tests — `0.5.0`.
- `CHANGELOG.md`, `README.md` — breaking changes and upgrade notes.
- `docs/ARCHITECTURE.md`, `docs/architectures/` — AD-21, AD-22, digest and version rows.
- `docs/backlog/wi-19-*.md`, `docs/BACKLOG.md`, `docs/research/wi-19-detector-reprobe.md` — the outcome.

## Checklist

- [ ] Version test of both runtimes
- [ ] `check_positional_refs.py --all docs`: 0 errors
- [ ] Review findings fixed
- [ ] Pull request open, CI green
