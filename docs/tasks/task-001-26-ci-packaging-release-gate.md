# Task 001-26: GitHub Actions CI, Isolated Packaging Smoke, and README

## Use Case Connection

- UC-6: Run library regression suite in CI
- UC-7: Score windows in the classifier sidecar
- RTM: R-06, R-07, R-11, R-12, R-13

<!-- contract:goal -->

## Task Goal

Implement `.github/workflows/ci.yml` covering all release gates (including Docker sidecar smoke and
pre-installed offline `promptfoo 0.126.0`), isolated TS/Python install smoke scripts, and
`README.md`.

<!-- contract:changes -->

## Changes Description

### New Files

- `.github/workflows/ci.yml` — GitHub Actions CI pipeline implementing all seven gates from
  [ARCHITECTURE.md](../ARCHITECTURE.md) §10.2:
  1. Schema validation, `verifyAssetPins`, and `default-v1.yaml` (`no stop`) check.
  2. TypeScript (`Node >= 22`) ESM+CJS build, `node --test`, and `scripts/smoke-install-ts.sh`.
  3. Python (`Python >= 3.12`) `pytest`, `python -m build`, `scripts/smoke-install-py.sh`, and
     sidecar container smoke (`docker/sidecar.Dockerfile`, `docker/test-sidecar-container.sh`).
  4. Dual-runtime `lintRulePack` across `assets/rules/` in TS and Python.
  5. Cross-runtime parity gate (`node scripts/run-parity.mjs`) publishing latency telemetry.
  6. Dependency advisory gate (`npm audit --audit-level=high` and `pip-audit`).
  7. Offline `promptfoo 0.126.0`: run `npm ci --prefix eval` first, then launch
     `docker run --network=none` mounting the workspace and `eval/node_modules` with
     `PROMPTFOO_DISABLE_TELEMETRY=1`, `PROMPTFOO_DISABLE_REMOTE_GENERATION=true`,
     `PROMPTFOO_DISABLE_UPDATE=1`, `PROMPTFOO_DISABLE_SHARING=1`, and `eval/deny-proxy.mjs`.
- `scripts/smoke-install-ts.sh` — runs `npm pack` and installs the tarball and `git+file://`
  checkout into isolated temp directories outside the repo tree. Imports all ten `inguard/<pkg>`
  subpaths from ESM and CJS verifying bundled `schemas/` and `assets/`.
- `scripts/smoke-install-py.sh` — runs `python -m build`, installs BOTH `.whl` and `.tar.gz` sdist
  into separate fresh virtualenvs outside the repo tree, and imports all `inguard.*` packages
  verifying bundled `_bundled/schemas` and `_bundled/assets`.
- `README.md` — concise consumer documentation covering git-tag/tarball installation (D-2),
  `JudgeTransport` contract, sidecar deployment flags, and web consumer `rehype-harden >= 1.1.9`
  recipe ([ARCHITECTURE.md](../ARCHITECTURE.md) §6.4).

### Changes in Existing Files

None.

### Component Integration

Closes the [task-001](task-001-inguard-v1.md) §6 Acceptance Gate for v1 release readiness across packaging, CI,
sidecar container smoke, offline evals, and security advisories.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Run `bash scripts/smoke-install-ts.sh` and `bash scripts/smoke-install-py.sh` in
   isolated temp directories outside the repository tree.
   - Input Data: Built `npm pack` tarball, `git+file://` tag, `.whl`, and `.tar.gz` sdist.
   - Expected Result: All four install paths succeed and pass `verifyAssetPins`, `loadPolicy`, and
     `normalize` smoke checks without reading from the repo tree.

### Unit Tests

1. **TC-UNIT-01:** Validate `.github/workflows/ci.yml` syntax and assert all required gates
   (`npm audit`, `pip-audit`, `docker/test-sidecar-container.sh`, `npm ci --prefix eval`,
   `docker run --network=none`, `PROMPTFOO_DISABLE_*`, dual linter, parity, isolated installs) are
   present.
   - Tested Function/Method: YAML parse and workflow assertion check.
   - Input Data: `.github/workflows/ci.yml`.
   - Expected Result: Valid YAML containing all required jobs/steps and pinned `promptfoo 0.126.0`.

### Regression Tests

- Run full TS suite (`npm run build && node --test ts/test/*.test.mjs`), full Python suite
  (`pytest python/tests/`), `node scripts/run-parity.mjs`, and both isolated install smoke scripts.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `.github/workflows/ci.yml` implements all seven gates from [ARCHITECTURE.md](../ARCHITECTURE.md)
  §10.2 including sidecar container smoke and pre-installed offline `promptfoo 0.126.0`.
- [x] `scripts/smoke-install-ts.sh` passes ESM + CJS isolated tarball and `git+file://` installs.
- [x] `scripts/smoke-install-py.sh` passes isolated `.whl` and `.tar.gz` sdist installs.
- [x] `README.md` documents git-tag/tarball install, sidecar env vars, and `rehype-harden >= 1.1.9`.

## Notes

Verification (2026-11-30): the seven gates are implemented and structurally tested
(`ts/test/ci-workflow.test.mjs`, mutation-checked by the reviewer); their execution on GitHub
Actions and Docker is open until the first CI run (KNOWN_ISSUES Q-1). The `git+file://` install
passed in a committed scratch copy; locally it needs `INGUARD_SMOKE_SKIP_GIT=1` until the first
commit. Security audit C-1 (hash-pinned pip in every venv) landed in this task's files. Review
residuals: KNOWN_ISSUES Q-9.

`[DEPLOYMENT]` task. Gate 7 runs `promptfoo` with in-process deterministic stubs while Gate 3 runs
`pytest` and `docker/test-sidecar-container.sh` on the synthetic ONNX sidecar. Final step before
running `/security-audit` per [task-001](task-001-inguard-v1.md) §6 Acceptance Gate.
