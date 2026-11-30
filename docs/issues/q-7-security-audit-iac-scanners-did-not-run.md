---
id: Q-7
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-7-security-audit-iac-scanners-did-not-run
---
# Q-7: Security audit IaC scanners did not run

The release security audit (`docs/audit/security-001.md`) ran with `scan_status: NOT_RUN` for the `iac` (checkov) and `iac-misconfig` (trivy) slots: neither tool is installed on the audit host. `docker/sidecar.Dockerfile` and `.github/workflows/ci.yml` were reviewed by hand instead. Close by running `run_audit.py . --scan-type external` on a host with checkov and trivy, or by adding both scanners to CI.
