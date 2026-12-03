---
id: Q-3
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: LOW
slug: q-3-live-sidecar-harness-residuals
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# Q-3: Live sidecar harness residuals

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-11.11 and AC-11.12 passed. Sub-items:
>
> - both live harnesses accept any `200` from `/healthz`: fixed (AC-11.11, Task 002-23; CI run
>   46849403270 on `34103da`); readiness needs the fixture `model_sha256`, and a foreign server on
>   the port fails the harness;
> - clients that send `Connection: close` can lose the early `413`: won't-fix (AC-11.12, Task
>   002-37). A server cannot guarantee delivery of a response while the client still sends and then
>   closes. The product clients (undici, httpx) keep the connection alive, and the README says so.

Both live harnesses accept a `200` from `/healthz` while their child is alive, so a foreign server on the same port could answer first. Clients that send `Connection: close` (urllib-style) can still lose the early `413`; the product clients (undici, httpx) keep the connection alive.
