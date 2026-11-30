---
id: Q-4
type: known-issue
status: documented
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-4-offline-eval-judge-stub-is-fitted-to-the-smoke-corpus
---
# Q-4: Offline eval judge stub is fitted to the smoke corpus

The deterministic judge stub used by eval-kit matches trigger phrases that almost all occur in `corpus/smoke_dataset.jsonl`; it is a regression harness for the library pipeline, not a model-quality metric. The stubs and `createOfflineRunner` ship in the public `inguard/eval-kit` and read `corpus/`/`eval/` from a repo checkout only.
