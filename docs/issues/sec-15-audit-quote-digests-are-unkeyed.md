---
id: SEC-15
type: known-issue
status: by-design
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-15-audit-quote-digests-are-unkeyed
---
# SEC-15: Audit quote digests are unkeyed

Security audit L-4 (`docs/audit/security-001.md`), CWE-759. `quote_sha256 = sha256(as_said)` (`ts/src/core/audit.ts`, `python/inguard/core/audit.py`) is unkeyed by design (R-04), so a short quoted fragment of user content (a PIN, a short password) can be confirmed by brute force from the audit store. Consumers that move audit rows outside the trust boundary can re-key the digests with a per-tenant HMAC.
