---
id: Q-9
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-9-ci-workflow-structural-test-residuals
---
# Q-9: CI workflow structural-test residuals

Residuals from the Task 001-26 final review of `ts/test/ci-workflow.test.mjs` and `.github/workflows/ci.yml`:
- Mutants that stay green: the sidecar-latency assertion neutered with `false &&`; an `exit 0` before the unicode `--check`; `unset NODE_USE_ENV_PROXY` inside `PF_SCRIPT`; a `false &&` partial neuter of the empty-fixture stats check; `${{ github.event.* }}` passed through a step `env:` and then `eval`'d (contrived).
- Gate-4 lint steps exit 0 when `assets/rules` holds no `*.yaml` pack; gate 5 (`run-parity.mjs`) fails on an empty pack list.
- The gate-4 test fails instead of skipping locally when `dist/` or `.venv` is missing, also with `CI` unset.
- The C-1 test does not catch the smoke script building with `"$PY" -m build --no-isolation` instead of the build venv (that variant fails loudly: `.venv` has no hatchling).
- The parity fixture step picks a free port by binding port 0 and reusing the number (small race).
- The sdist target install in `scripts/smoke-install-py.sh` resolves hatchling unpinned, through the hash-pinned pip.
- `README.md` lines 9–10 exceed the usual wrap width (style).
