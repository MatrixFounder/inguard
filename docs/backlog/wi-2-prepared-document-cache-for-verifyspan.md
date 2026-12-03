---
id: WI-2
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-2-prepared-document-cache-for-verifyspan
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-2: Prepared-document cache for verifySpan

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-12.2 passed in Task 002-32. For 60
> units and 60 unverifiable findings, unit preparations fall from 3600 to 60; the median `runGuard`
> goes from about 66 to 4 ms in TS and from about 467 to 67 ms in Python. CI run 46739552284.

Pass 2 of `verifySpan` re-normalizes the whole document per unverifiable finding (800-unit doc: 33 ms TS / 169 ms Python each). Prepare once per `runGuard` call.
