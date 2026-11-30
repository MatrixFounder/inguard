---
id: SEC-10
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-10-sidecar-tokenizer-digest-is-optional
---
# SEC-10: Sidecar tokenizer digest is optional

Security audit M-2 (`docs/audit/security-001.md`), CWE-345. `INGUARD_MODEL_SHA256` defaults to the built-in Horizon digest, but `INGUARD_TOKENIZER_SHA256` is optional: without it the sidecar only logs `tokenizer_unpinned` (`python/inguard/sidecar/app.py`, `model.py`). An attacker who can write to the model directory can swap `tokenizer.json` so that inputs map to benign-looking tokens and the prefilter stops flagging. Mitigation: operators set `INGUARD_TOKENIZER_SHA256` (the README `docker run` example includes it). A built-in default needs the digest of the pinned Horizon `tokenizer.json`, which this repository does not record. Work: WI-14.
