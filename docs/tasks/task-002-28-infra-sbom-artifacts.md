# Task 002-28: CycloneDX SBOMs of the npm Package and the Sidecar Image

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-01

<!-- contract:goal -->

## Task Goal

Publish CycloneDX SBOMs of the npm package and the sidecar image, so that a job fails on an
invalid or empty SBOM.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `.github/workflows/ci.yml`

- New job `sbom-npm`, name `gate 11 - npm SBOM (CycloneDX)`:
  1. `npm ci --ignore-scripts`;
  2. `npm sbom --sbom-format cyclonedx --omit=dev > sbom-npm.cdx.json`;
  3. `jq -e '.bomFormat == "CycloneDX" and (.components | length) > 0' sbom-npm.cdx.json`;
  4. upload `sbom-npm.cdx.json` with the pinned `actions/upload-artifact` SHA.
- Gate 8, after the image build of `docker/test-sidecar-container.sh`:
  1. `bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"` and
     `bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"` (Task 002-27a);
  2. `docker save <image> -o "$RUNNER_TEMP/sidecar.tar"`;
  3. `trivy image --input "$RUNNER_TEMP/sidecar.tar" --format cyclonedx --output
     sbom-sidecar-image.cdx.json --skip-version-check --skip-db-update --skip-java-db-update`
     plus the `--scanners` value of Trivy `0.76.2` that selects no vulnerability scan;
  4. the run uses an empty cache directory (`--cache-dir "$RUNNER_TEMP/trivy-cache"`), succeeds,
     and downloads nothing;
  5. `jq -e` asserts `bomFormat`, non-empty `components`, and `onnxruntime` among
     `.components[].name`;
  6. upload `sbom-sidecar-image.cdx.json`.
- The image tag that `docker/test-sidecar-container.sh` builds is exposed to the step (an output
  or a fixed tag variable).

#### File: `ts/test/ci-workflow.test.mjs`

- Gate 11 and the gate 8 SBOM step are asserted: commands, `--omit=dev`, the `jq` checks, and
  the flags `--skip-db-update` and `--skip-java-db-update`.

#### File: `ts/test/.AGENTS.md`

- Name the SBOM assertions.

#### Carried from the Task 002-25 review

- Follow the installer guard rules listed in Task 002-27a. `npm sbom` and `trivy … --format
  cyclonedx` steps pass the guard as written in the reviewer's scratch check; no Python lock is
  needed for this task.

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

- The `ci-workflow.test.mjs` tests "AC-1.3 mutants (ci.yml)" and the Task 002-26 planned-jobs test
  append synthetic jobs named `iac-scan` / `sbom-npm` (`TOOL_JOB`, `SBOM_JOB`) to `ci.yml` as
  positive examples. Once the real job of this task lands, those appends create duplicate keys and
  the tests fail with `Map keys must be unique`. Rename the synthetic jobs or replace them with the
  real ones in the same diff.

### Component Integration

The developer takes the accepted `--scanners` spelling from `trivy image --help` of `0.76.2` in
the CI log and records it in ARCHITECTURE §10.2 if it differs.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** CI run of gates 8 and 11 on the PR branch.
   - Expected Result: both artifacts are uploaded; every `jq` check passes.

### Unit Tests

1. **TC-UNIT-01 (AC-1.9):** structural test of both steps; an in-memory copy without
   `--omit=dev`, or without the `onnxruntime` check, fails it.
2. **TC-UNIT-02:** local `npm sbom --sbom-format cyclonedx --omit=dev` on the developer host
   yields `bomFormat == "CycloneDX"` and non-empty `components`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gates 8 and 11; gate 9 (it scans the edited `ci.yml`).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-1.9: both SBOMs are published; each job asserts both properties and fails when either
  is false; the image SBOM names `onnxruntime`.
- [ ] Gates 8, 9, and 11 pass on the PR branch (run ids in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` updated.

## Notes

`[INFRASTRUCTURE]` task.
