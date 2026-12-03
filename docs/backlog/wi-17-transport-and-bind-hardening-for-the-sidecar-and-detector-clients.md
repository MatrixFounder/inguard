---
id: WI-17
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-17-transport-and-bind-hardening-for-the-sidecar-and-detector-clients
effort: S
value: 'secure-by-default deployment of the classifier path'
source: security audit L-2, L-3 (SEC-13, SEC-14)
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-17: Transport and bind hardening for the sidecar and detector clients

> **Resolved 2026-12-03 (TASK 002).** Requirement R-03 passed. Tasks 002-08 and 002-09 add the
> client URL rule and `expectedModelSha256`, the sidecar bind guard and the 32-character token
> minimum; Task 002-29 covers the container. CI runs 46590238326, 46610432522 and 46813891353. See
> SEC-13 and SEC-14.

Sidecar: refuse a non-loopback bind without `INGUARD_AUTH_TOKEN` unless the operator opts in, and require a token of at least 32 characters (the container smoke test must then pass a token). Clients: reject `http:` for non-loopback hosts unless opted in; add an optional `expectedModelSha256` / `expected_model_sha256` that turns a mismatching `model_sha256` into `sidecar_error`.
