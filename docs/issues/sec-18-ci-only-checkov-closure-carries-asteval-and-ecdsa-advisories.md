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

Revisit: the first of two triggers applies.

- A checkov release newer than 3.4.14 that allows `asteval>=1.0.9` and is at least 7 days old. When it fires, a work-item for the regeneration of the eight generated locks is filed under the minimum-release-age rule (UC-3 A1, TASK 003 D-7); `ci/locks/checkov.lock` stays until it is done.
- A dated recheck by the maintainer on 2027-01-04.

No automated watcher exists for the first trigger. The dated recheck bounds the time it goes unnoticed. The recheck of 2026-12-08 that this record first scheduled is dropped (TASK 003 D-3): every release that the 7-day age rule admits on that date requires `asteval==1.0.6`.

> 2026-12-03: recheck not yet due (checkov 3.4.13 released 2026-12-01 is under the 7-day age rule
> until 2026-12-08); the lock stays at checkov 3.4.7.

> **Note 2026-12-03 (TASK 003), status `documented`.** AC-5.1. Source: the PyPI JSON API,
> `https://pypi.org/pypi/checkov/<version>/json`, read on 2026-12-03.
>
> | Package | Version | First upload (UTC) | Requirement |
> | --- | --- | --- | --- |
> | checkov | 3.4.12 | 2026-11-30 16:37 | `asteval==1.0.6`, `ecdsa<1.0.0,>=0.19.0` |
> | checkov | 3.4.13 | 2026-12-01 10:46 | `asteval==1.0.6`, `ecdsa<1.0.0,>=0.19.0` |
> | checkov | 3.4.14 (latest) | 2026-12-01 12:20 | `asteval==1.0.6`, `ecdsa<1.0.0,>=0.19.0` |
>
> `asteval` 1.0.9 and 1.0.10 (2026-06-11 and 2026-08-21) fix PYSEC-2026-3807. `ecdsa` 0.19.2, the
> latest release (2026-03-26), has no fix for PYSEC-2026-1325. Every checkov release from 3.4.8 to
> 3.4.14 requires `asteval==1.0.6`. On 2026-12-08 the age rule admits only releases uploaded on or
> before 2026-12-01, so that recheck cannot change the result. `ci/locks/checkov.lock` is
> unchanged.

> **Release read 2026-12-04 (TASK 003, Task 003-11), status `documented`.** AC-5.6. Source: the
> PyPI JSON API, `https://pypi.org/pypi/checkov/json` for the release list and upload times. The
> latest release is checkov 3.4.14, uploaded 2026-12-01 12:20 UTC. No checkov release newer than
> 3.4.14 exists, so no `requires_dist` of a newer release was read. The first trigger has not
> fired. No work-item is filed. The lock stays. The next recheck is the maintainer's on
> 2027-01-04, or earlier when a newer release appears. Recorded in Task 003-11 after CI run
> 47306304309 on `1a6518d`, all 17 jobs green.
