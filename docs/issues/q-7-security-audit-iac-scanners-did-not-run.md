---
id: Q-7
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-7-security-audit-iac-scanners-did-not-run
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# Q-7: Security audit IaC scanners did not run

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-2.1 to AC-2.5 passed.
>
> - AC-2.2 and AC-2.4 (installers and suppression test), Task 002-27a: verified Trivy and cosign
>   installers with committed digests; the Trivy releases named in advisory GHSA-69fq-xp46-6x23 are
>   excluded. CI run 46709348231.
> - AC-2.1 to AC-2.5, Task 002-27b: gate 9 (`iac-scan`) runs checkov from the hash-locked
>   `ci/locks/checkov.lock` and the verified Trivy over `docker/sidecar.Dockerfile` and
>   `.github/workflows/ci.yml`. Trivy downloads no bundle or database at run time; any failed
>   checkov check or a Trivy HIGH or CRITICAL result fails the job.
> - CI-only part: run 46981773960 on `80a61a5`, the first gate 9 run: checkov `dockerfile` 74 passed
>   / 1 skipped, `github_actions` 416 passed, Trivy 0 HIGH / CRITICAL.
> - AC-2.5: the addendum of `docs/audit/security-001.md` records the `iac` and `iac-misconfig` slots
>   as RAN.
>
> The checkov closure advisories are recorded in SEC-18 (`documented`).

The release security audit (`docs/audit/security-001.md`) ran with `scan_status: NOT_RUN` for the `iac` (checkov) and `iac-misconfig` (trivy) slots: neither tool is installed on the audit host. `docker/sidecar.Dockerfile` and `.github/workflows/ci.yml` were reviewed by hand instead. Close by running `run_audit.py . --scan-type external` on a host with checkov and trivy, or by adding both scanners to CI.
