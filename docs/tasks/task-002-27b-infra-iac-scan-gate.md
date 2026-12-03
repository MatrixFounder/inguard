# Task 002-27b: IaC Scan Job, Findings, and Audit Addendum

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-02

<!-- contract:goal -->

## Task Goal

Add gate 9, which scans `docker/sidecar.Dockerfile` and `.github/workflows/ci.yml` with the
hash-locked checkov and the verified Trivy, so that the `iac` and `iac-misconfig` slots of the
security audit read `RAN`.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `.github/workflows/ci.yml`

- New job `iac-scan`, name `gate 9 - IaC scan (checkov, trivy)`:
  - checkov from `ci/locks/checkov.lock` (Task 002-24) with
    `--require-hashes --only-binary=:all:`;
  - `checkov -f docker/sidecar.Dockerfile -f .github/workflows/ci.yml --framework dockerfile
    github_actions --skip-download --compact --quiet`;
  - `bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"` and
    `bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"` (Task 002-27a);
  - `trivy config --exit-code 1 --severity HIGH,CRITICAL --skip-check-update
    --skip-version-check --ignorefile .trivyignore.yaml --quiet docker`, then the same for
    `.github/workflows`.
- No `latest`, no tag of `trivy-action` or `setup-trivy`, no `curl | sh`, no `eval`.

#### File: `docker/sidecar.Dockerfile`, `.github/workflows/ci.yml`, `.trivyignore.yaml` (findings)

- Each failed check is fixed, or suppressed with an inline `#checkov:skip=<id>:<reason>` comment
  or a `.trivyignore.yaml` entry with a `statement`.
- The scan runs over the Dockerfile after Task 002-29 (`CMD` without the port).

#### File: `ts/test/ci-workflow.test.mjs`

- Gate 9 structural test: the checkov lock and command, the installer calls, the Trivy flags,
  and the forbidden forms above.

#### File: `docs/audit/security-001.md`

- Append an addendum after the last section. It holds:
  - the date, the CI run id, and the checkov and Trivy versions;
  - the `iac` and `iac-misconfig` slots as `RAN`, with findings and suppressions;
  - the statement that Trivy has no workflow scanner, so checkov is the scanner of record for
    `ci.yml`.
- Existing §2 and §7 rows and the JSON footer stay unchanged (AC-2.5).

#### File: `docker/.AGENTS.md`

- Describe the scan and its suppression rules.

#### Carried from the Task 002-24 hand-back

- `pip-audit -r ci/locks/checkov.lock --require-hashes` reports asteval 1.0.6 (PYSEC-2026-3807,
  GHSA-9w56-46f6-3qhx, fixed in 1.0.9) and ecdsa 0.19.2 (PYSEC-2026-1325, no fixed version). Bump
  asteval to a fixed release through the lock constraints if checkov's bounds allow it. For ecdsa,
  file a known issue with the rationale: checkov runs only in gate 9 against repository files.
- Decide whether gate 6 also audits the tool locks (`ci/locks/checkov.lock`,
  `ci/locks/pip-audit.lock`) and record the decision.

#### Carried from the Task 002-27a review

- The real-network installer test (TC-E2E-01 of 002-27a) is opt-in (`INGUARD_TEST_NETWORK=1`); set
  it in the IaC scan job so the verified install path runs once per CI run, not in gate 2.
- The scan step neutralises or asserts the absence of scanner config files that could carry
  suppressions (`trivy.yaml`, `.checkov.yaml`, `.checkov.yml` in the working directory and home).
- Tool binaries follow the 7-day minimum release age when this job first runs them
  (`deployment-and-ci-cd.md`); `cosign` `3.1.6` qualifies from 2026-12-02 22:06 UTC.

#### Carried from the Task 002-25 review

- Add `iac-scan: ['ci/locks/checkov.lock']` (or the final job name) to the AC-1.2 per-job lock
  table test in `ts/test/ci-workflow.test.mjs`; follow the installer guard rules listed in Task
  002-27a; the guard rejects `| sh` / `| bash`, which also covers "no `curl | sh`".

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

The developer confirms every flag against `--help` of the pinned versions in the CI log and
records any difference in the PR notes and in ARCHITECTURE §10.2. From this task on, every task
that edits a scanned file observes gate 9 (PLAN CI run matrix).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** CI run of gate 9 on the PR branch.
   - Expected Result: both scanners run and the job passes; the log shows no checks-bundle or
     database download.

### Unit Tests

1. **TC-UNIT-01 (AC-2.1 to AC-2.3):** the gate 9 structural test passes on `ci.yml`.
   - It fails on an in-memory copy without `--skip-check-update`.
   - It fails on a copy that installs checkov without `--require-hashes`.
   - It fails on a copy that replaces an installer with a `curl | sh` line.
2. **TC-UNIT-02 (AC-2.4):** the suppression test of Task 002-27a passes on the entries added
   here.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 9.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-2.1: checkov runs from the hashed lock over both files.
- [ ] AC-2.2: the job uses the verified Trivy; the PR notes cite GHSA-69fq-xp46-6x23.
- [ ] AC-2.3: no checks bundle and no database download at run time.
- [ ] AC-2.4: checkov fails on any failed check, Trivy on HIGH or CRITICAL; every suppression
  has a reason.
- [ ] AC-2.5: the audit addendum records the first CI scan result.
- [ ] Gate 9 passes on the PR branch (run id in the hand-back).
- [ ] Full regression passes; `.AGENTS.md` updated.

## Notes

`[INFRASTRUCTURE]` task, second half of the former Task 002-27 (plan review m-9). checkov and
Trivy run in CI only (host limits).
