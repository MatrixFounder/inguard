---
id: WI-2
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-2-prepared-document-cache-for-verifyspan
effort: S
source: TASK 001 inguard v1 code reviews
---
# WI-2: Prepared-document cache for verifySpan

Pass 2 of `verifySpan` re-normalizes the whole document per unverifiable finding (800-unit doc: 33 ms TS / 169 ms Python each). Prepare once per `runGuard` call.
