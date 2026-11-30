---
id: SEC-14
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-14-detector-clients-allow-plain-http-to-remote-hosts
---
# SEC-14: Detector clients allow plain http to remote hosts

Security audit L-3 (`docs/audit/security-001.md`), CWE-319. `ts/src/detectors/http.ts` and `python/inguard/detectors/http.py` accept `http:` URLs for any host, so the bearer token and window text can travel in clear; the clients do not compare the returned `model_sha256` with an expected value, so an on-path attacker can return scores of 0. Detector URLs are operator-trusted configuration (ARCHITECTURE). Work: WI-17.
