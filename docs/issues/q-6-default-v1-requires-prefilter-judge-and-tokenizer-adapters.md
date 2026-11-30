---
id: Q-6
type: known-issue
status: documented
opened_at: 2026-11-30
category: quality
severity: LOW
slug: q-6-default-v1-requires-prefilter-judge-and-tokenizer-adapters
---
# Q-6: default-v1 requires prefilter, judge and tokenizer adapters

The shipped policy enables the classifier prefilter and the judge, so `runGuard` without the `prefilter`, `judge` and `tokenizer` adapters fails closed with `adapter_missing` (`hold`). Documented in the README quick start.
