---
id: SEC-16
type: known-issue
status: by-design
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-16-fail-open-error-overrides-turn-induced-detector-errors-into-bypasses
---
# SEC-16: Fail-open error overrides turn induced detector errors into bypasses

Security audit I-1 (`docs/audit/security-001.md`). An explicit fail-open setting (`on_detector_error` / `channel_error_overrides` for A1 codes) lets an attacker who can trigger A1 errors bypass detection: `judge_error` or `judge_timeout` through a provider refusal or a slow reply, `sidecar_413` through one oversized token-sparse window, `adapter_missing` through misconfiguration. The shipped default is `hold`; the README warns against fail-open overrides on untrusted channels.
