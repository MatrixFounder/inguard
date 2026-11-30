---
id: WI-14
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-14-built-in-horizon-tokenizer-digest-with-fail-closed-check
effort: S
value: 'the sidecar refuses a swapped tokenizer.json without operator action'
source: security audit M-2 (SEC-10)
---
# WI-14: Built-in Horizon tokenizer digest with fail-closed check

Record the sha256 of `tokenizer.json` at the pinned Horizon revision, ship it as `DEFAULT_HORIZON_TOKENIZER_SHA256` next to `DEFAULT_HORIZON_MODEL_SHA256`, and fail startup with `tokenizer_sha256_mismatch` when it does not match. Replace the warn-only `tokenizer_unpinned` path with an explicit opt-out value. Update the ARCHITECTURE env table and README.
