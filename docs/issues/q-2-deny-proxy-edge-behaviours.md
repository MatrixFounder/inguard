---
id: Q-2
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: LOW
slug: q-2-deny-proxy-edge-behaviours
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# Q-2: Deny-proxy edge behaviours

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-11.8 to AC-11.10 passed in Task 002-23
> (CI run 46849403270 on `34103da`). Sub-items:
>
> - a bare TCP reset is counted as an `INVALID` attempt: won't-fix (AC-11.8); strict counting is the
>   fail-closed choice and `deny-proxy.test.mjs` asserts it;
> - a request with incomplete headers at stop is not counted: fixed (AC-11.9); the proxy logs it as
>   one `INVALID` attempt at stop;
> - a bare IPv6 `CONNECT` target is logged as `invalid`: won't-fix (AC-11.10). An unbracketed IPv6
>   authority is invalid per RFC 9110 section 9.3.6 and is still counted. A bracketed `[::1]:443`
>   target parses as valid (a test asserts it).

A bare TCP reset is counted as an `INVALID` attempt (strict); a request whose headers are still incomplete when the proxy is stopped is not counted; a bare IPv6 `CONNECT` target is logged as `invalid` (still counted).
