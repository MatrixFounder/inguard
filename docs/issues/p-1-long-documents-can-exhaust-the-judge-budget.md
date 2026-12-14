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

**Since `0.5.0` (TASK 007, AD-21).** The shipped `flagged_windows` is affected more often than before: `default-v1` flags a window from the score 0.0441 on instead of 0.5 ⇒ a long document has more windows for the judge. A spent deadline or a judge failure on a flagged window gives `hold`. Set `deadlineMs` / `deadline_ms` for the longest document, or raise `l2.threshold` in a policy of your own and accept the lower recall.
