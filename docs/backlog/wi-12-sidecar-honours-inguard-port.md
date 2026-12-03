---
id: WI-12
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-12-sidecar-honours-inguard-port
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-12: Sidecar honours INGUARD_PORT

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-3.6 passed. Task 002-09 makes the
> sidecar CLI read `INGUARD_PORT` (precedence `--port`, `INGUARD_PORT`, 8080); Task 002-29 drops the
> port from the Dockerfile `CMD` and runs the container smoke on port 9090 (CI run 46813891353).

Let `python -m inguard.sidecar` read `INGUARD_PORT` so the Dockerfile HEALTHCHECK and CMD share one setting.
