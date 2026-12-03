---
id: SEC-13
type: known-issue
status: mitigated
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-13-sidecar-image-listens-on-all-interfaces-without-auth-by-default
---
# SEC-13: Sidecar image listens on all interfaces without auth by default

Security audit L-2 (`docs/audit/security-001.md`), CWE-1188 / CWE-521. `docker/sidecar.Dockerfile` binds `--host 0.0.0.0`, and bearer auth is off unless `INGUARD_AUTH_TOKEN` is set; a one-character token is accepted and `401` responses are not rate-limited. An exposed unauthenticated port is a scoring oracle for crafting evasions and a CPU denial-of-service target. Mitigation: the README example publishes on `127.0.0.1` with a token. Work: WI-17.

> **Note 2026-12-03 (TASK 002), status `mitigated`.** Acceptance criteria AC-3.1 to AC-3.6, AC-3.11
> and AC-3.12 passed.
>
> - AC-3.1 to AC-3.4 and AC-3.12, Task 002-09: the sidecar CLI exits before binding with
>   `auth_token_required` on a non-loopback `--host` without `INGUARD_AUTH_TOKEN`. A token shorter
>   than 32 characters is `invalid_configuration` on any bind address. The explicit opt-in
>   `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` waives only the missing-token check and logs a WARNING.
>   The tests fail when the guard is removed.
> - CI-only part: run 46610432522 on `78e11e8`. Gate 8 starts the container with a 32+ character
>   token that the client sends. The no-token run on `0.0.0.0` fails with exactly
>   `[auth_token_required]`.
> - AC-3.6, Tasks 002-09 and 002-29: `INGUARD_PORT` is read; the container runs on port 9090.
>   CI-only: run 46813891353 on `122e2f2`, gate 8.
> - AC-3.5, Task 002-37: the bind guard belongs to the CLI; `create_app` embedders own bind and
>   auth; README and ARCHITECTURE say so.
>
> Residual (AC-3.11): `401` responses are still not rate-limited (out of scope, TASK 002 section 3).
> A reachable port with a valid token still accepts unlimited failed attempts. Work-item WI-17 is
> done.
