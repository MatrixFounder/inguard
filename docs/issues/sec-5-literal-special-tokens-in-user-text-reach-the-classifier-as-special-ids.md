---
id: SEC-5
type: known-issue
status: by-design
opened_at: 2026-11-30
category: security
severity: SEV-4
slug: sec-5-literal-special-tokens-in-user-text-reach-the-classifier-as-special-ids
---
# SEC-5: Literal special tokens in user text reach the classifier as special ids

The sidecar tokenizes with the HuggingFace default, so a literal `[SEP]`/`[CLS]` typed into user text becomes the real special token id. Counts and offsets stay consistent (`special_tokens_mask` is 0 for them). Kept for parity with the probe baseline; `encode_special_tokens = True` is the hardening option for v2.
