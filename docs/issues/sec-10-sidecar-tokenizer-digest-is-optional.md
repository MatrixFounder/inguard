---
id: SEC-10
type: known-issue
status: fixed
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-10-sidecar-tokenizer-digest-is-optional
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# SEC-10: Sidecar tokenizer digest is optional

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-4.1 to AC-4.8 passed.
>
> - AC-4.1 and the AC-4.8 evidence, Task 002-04: `DEFAULT_HORIZON_TOKENIZER_SHA256` is
>   `f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5`; the Hugging Face API oid and
>   `shasum -a 256` of the downloaded `tokenizer.json` (34,387,758 bytes, revision
>   `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c`) agree. CI run 46563229757.
> - AC-4.2 to AC-4.7, Task 002-10: `expected_tokenizer_sha256` defaults to that constant. A mismatch
>   exits before bind with `tokenizer_sha256_mismatch`. An empty, `None` or invalid value exits with
>   `tokenizer_sha256_invalid`. The warn-only `tokenizer_unpinned` event is gone. The explicit
>   opt-out `unpinned` logs the WARNING `tokenizer_pin_disabled`. A custom `INGUARD_MODEL_SHA256`
>   does not unpin the tokenizer. CI run 46617855073.
> - AC-4.8, Task 002-37: README and ARCHITECTURE describe the default digest, the codes and the
>   opt-out; the CHANGELOG lists the code change from `model_sha256_mismatch`. CI run 46874153764.
>
> Work-item WI-14 is done.

Security audit M-2 (`docs/audit/security-001.md`), CWE-345. `INGUARD_MODEL_SHA256` defaults to the built-in Horizon digest, but `INGUARD_TOKENIZER_SHA256` is optional: without it the sidecar only logs `tokenizer_unpinned` (`python/inguard/sidecar/app.py`, `model.py`). An attacker who can write to the model directory can swap `tokenizer.json` so that inputs map to benign-looking tokens and the prefilter stops flagging. Mitigation: operators set `INGUARD_TOKENIZER_SHA256` (the README `docker run` example includes it). A built-in default needs the digest of the pinned Horizon `tokenizer.json`, which this repository does not record. Work: WI-14.
