---
id: Q-3
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: LOW
slug: q-3-live-sidecar-harness-residuals
---
# Q-3: Live sidecar harness residuals

Both live harnesses accept a `200` from `/healthz` while their child is alive, so a foreign server on the same port could answer first. Clients that send `Connection: close` (urllib-style) can still lose the early `413`; the product clients (undici, httpx) keep the connection alive.
