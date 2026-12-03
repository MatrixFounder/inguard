---
id: SEC-18
type: known-issue
status: documented
opened_at: 2026-12-02
category: security
severity: LOW
slug: sec-18-ci-only-checkov-closure-carries-asteval-and-ecdsa-advisories
---
# SEC-18: CI-only checkov closure carries asteval and ecdsa advisories

`pip-audit -r ci/locks/checkov.lock --require-hashes` reports two advisories in the hash-locked checkov closure that gate 9 (`iac-scan`, Task 002-27b) installs:

- `asteval` 1.0.6: PYSEC-2026-3807 / GHSA-9w56-46f6-3qhx, fixed in 1.0.9. Every checkov release up to 3.4.12 requires exactly `asteval==1.0.6`, so the lock cannot take a fixed release. checkov 3.4.13 and 3.4.14 were published on 2026-12-01 and are younger than the 7-day minimum release age; their `asteval` requirement was not checked.
- `ecdsa` 0.19.2: PYSEC-2026-1325, no fixed version.

Rationale for accepting both: checkov runs only in gate 9, against two repository files the maintainers author (`docker/sidecar.Dockerfile`, `.github/workflows/ci.yml`), in a job with `permissions: contents: read`, no secrets, no untrusted expression input and no network service. Neither package is part of the library or the sidecar image.

Gate 6 does not audit the tool locks (`ci/locks/checkov.lock`, `ci/locks/pip-audit.lock`): auditing them would turn gate 6 red on these two findings for a tool that never sees untrusted input. The decision is recorded in `ci/locks/.AGENTS.md`.

Revisit: from 2026-12-08, check whether checkov 3.4.13 or later allows `asteval>=1.0.9`; if it does, regenerate `ci/locks/checkov.lock` under the minimum-release-age rule and close the `asteval` half of this record.

> 2026-12-03: recheck not yet due (checkov 3.4.13 released 2026-12-01 is under the 7-day age rule
> until 2026-12-08); the lock stays at checkov 3.4.7.
