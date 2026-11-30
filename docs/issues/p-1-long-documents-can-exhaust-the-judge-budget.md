---
id: P-1
type: known-issue
status: documented
opened_at: 2026-11-30
category: performance
severity: SEV-3
slug: p-1-long-documents-can-exhaust-the-judge-budget
---
# P-1: Long documents can exhaust the judge budget

The judge evaluates windows sequentially under one run deadline (default 30 s). Long documents with `judge_coverage: all_windows` can end in `judge_timeout` and therefore `hold`. No latency gate exists in v1 (D-10); measure on the stand before enabling `all_windows` broadly.
