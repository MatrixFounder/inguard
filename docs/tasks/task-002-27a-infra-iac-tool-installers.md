# Task 002-27a: Verified Trivy and cosign Installers, Tool Digests, Suppression Test

## Use Case Connection

- UC-3: Maintainer merges a change under CI
- RTM: R-02

<!-- contract:goal -->

## Task Goal

Add digest- and signature-verifying installers for Trivy and cosign and the suppression-reason
test, so that Task 002-27b can add the scan job on verified tools.

<!-- contract:changes -->

## Changes Description

### New Files

- `ci/tools.sha256` — sha256 of `trivy_0.76.2_Linux-64bit.tar.gz`, of
  `trivy_0.76.2_checksums.txt`, and of the `cosign` `3.1.6` linux-amd64 binary.
  - Each digest comes from the release checksum file and is cross-checked against the digest the
    GitHub release API reports for that asset. A digest from one source only is not accepted.
  - The hand-back records both sources per digest.
- `scripts/install-cosign.sh` — downloads the pinned `cosign` binary into a destination directory
  given as `$1`, verifies it against the digest file, and marks it executable as `$1/cosign`.
- Digest file of both installers: `ci/tools.sha256` by default. The environment variable
  `INGUARD_TOOLS_SHA256` overrides the path; TC-E2E-01 uses it to point at a temp copy.
- `scripts/install-trivy.sh` — ARCHITECTURE §10.2 steps, destination directory `$1`. It runs
  cosign from `$1/cosign`, so `install-cosign.sh "$1"` runs first; a missing `$1/cosign` exits
  non-zero before any download.
  1. download the tarball and the checksum file; compare both with the digest file; a mismatch
     exits non-zero before any extraction;
  2. `cosign verify-blob` of the checksum-file sigstore bundle, certificate identity at tag
     `v0.76.2` (exact string or the anchored regexp of §10.2), issuer
     `https://token.actions.githubusercontent.com`; `.sig` + `.pem` form if the release has no
     bundle;
  3. the tarball digest appears in the verified checksum file;
  4. extract `trivy` into the destination directory.
- `.trivyignore.yaml` — Trivy suppressions, empty list at this task; every later entry has a
  `statement`.
- `ts/test/iac-suppressions.test.mjs` — the suppression test.
- `ts/test/ci-tools.test.mjs` — structural tests of the two installers and the digest file.

### Changes in Existing Files

#### File: `scripts/.AGENTS.md`

- Describe the installers, the digest sources, and the suppression rules.

### Component Integration

Task 002-27b calls both installers in the gate 9 job; Task 002-28 reuses them for the image SBOM
in gate 8. No workflow file changes in this task.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `bash scripts/install-trivy.sh "$dest"` on the developer host, with
   `INGUARD_TOOLS_SHA256` pointing at a temp copy of `ci/tools.sha256` whose tarball digest has
   one changed hex digit.
   - Setup: `dest` is a new temp directory holding an executable placeholder named `cosign`
     that exits non-zero; step 1 fails before cosign would run.
   - Expected Result: exit non-zero after the download and before extraction; the destination
     directory holds no `trivy`.
   - Host-feasible: the script downloads over GitHub and exits before running any binary; nothing
     is installed on the host.

### Unit Tests

1. **TC-UNIT-01 (AC-2.4):** `iac-suppressions.test.mjs` lists every `#checkov:skip=` comment in
   `docker/sidecar.Dockerfile` and `.github/workflows/ci.yml` and every `.trivyignore.yaml`
   entry.
   - Expected Result: each has a non-empty reason. A planted in-memory entry without a reason
     fails the test.
2. **TC-UNIT-02 (AC-2.2):** `ci-tools.test.mjs`:
   - `ci/tools.sha256` holds three 64-hex lines for the three named assets;
   - neither installer holds `latest`, `curl ... | sh`, `trivy-action`, `setup-trivy`, or a
     reference to `v0.69.4`, `v0.69.5`, `v0.69.6`;
   - `install-trivy.sh` calls `cosign verify-blob` with `--certificate-oidc-issuer`.
   - An in-memory copy that drops the `verify-blob` line fails the test.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-2.2 (tooling): Trivy and cosign are pinned by version and digest; Trivy's checksum file
  is cosign-verified; the excluded releases appear nowhere.
- [ ] AC-2.4 (test): TC-UNIT-01 passes.
- [ ] TC-E2E-01 passes on the host; TC-UNIT-02 passes.
- [ ] Full regression passes; `scripts/.AGENTS.md` updated.

## Notes

`[INFRASTRUCTURE]` task, first half of the former Task 002-27 (plan review m-9).

**Why a signed checksum file.** The 2026 Trivy compromise force-pushed action tags
(GHSA-69fq-xp46-6x23). A digest plus a sigstore signature of the release checksum file does not
depend on a mutable tag (AD-11).
