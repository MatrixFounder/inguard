---
id: L-8
type: known-issue
status: documented
opened_at: 2026-11-30
category: logic
severity: LOW
slug: l-8-runguard-check-order-and-unbounded-retries
---
# L-8: runGuard check order and unbounded retries

An empty `Doc.units` returns `pass` before pack-name validation, so an unknown pack is not reported for empty input. `span.max_retries` has no schema maximum; without a `deadlineMs`, retries are bounded only by count and the judge's per-call default.
