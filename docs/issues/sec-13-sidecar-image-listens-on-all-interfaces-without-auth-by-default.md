---
id: SEC-13
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-13-sidecar-image-listens-on-all-interfaces-without-auth-by-default
---
# SEC-13: Sidecar image listens on all interfaces without auth by default

Security audit L-2 (`docs/audit/security-001.md`), CWE-1188 / CWE-521. `docker/sidecar.Dockerfile` binds `--host 0.0.0.0`, and bearer auth is off unless `INGUARD_AUTH_TOKEN` is set; a one-character token is accepted and `401` responses are not rate-limited. An exposed unauthenticated port is a scoring oracle for crafting evasions and a CPU denial-of-service target. Mitigation: the README example publishes on `127.0.0.1` with a token. Work: WI-17.
