---
id: WI-14
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-14-built-in-horizon-tokenizer-digest-with-fail-closed-check
effort: S
value: 'the sidecar refuses a swapped tokenizer.json without operator action'
source: security audit M-2 (SEC-10)
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-14: Built-in Horizon tokenizer digest with fail-closed check

> **Resolved 2026-12-03 (TASK 002).** Requirement R-04 passed. Tasks 002-04 and 002-10 ship
> `DEFAULT_HORIZON_TOKENIZER_SHA256`, fail startup with `tokenizer_sha256_mismatch` and replace
> `tokenizer_unpinned` with the explicit opt-out `unpinned` (CI runs 46563229757 and 46617855073).
> See SEC-10.

Record the sha256 of `tokenizer.json` at the pinned Horizon revision, ship it as `DEFAULT_HORIZON_TOKENIZER_SHA256` next to `DEFAULT_HORIZON_MODEL_SHA256`, and fail startup with `tokenizer_sha256_mismatch` when it does not match. Replace the warn-only `tokenizer_unpinned` path with an explicit opt-out value. Update the ARCHITECTURE env table and README.
