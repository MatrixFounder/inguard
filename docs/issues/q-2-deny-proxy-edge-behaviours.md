---
id: Q-2
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: LOW
slug: q-2-deny-proxy-edge-behaviours
---
# Q-2: Deny-proxy edge behaviours

A bare TCP reset is counted as an `INVALID` attempt (strict); a request whose headers are still incomplete when the proxy is stopped is not counted; a bare IPv6 `CONNECT` target is logged as `invalid` (still counted).
