# Task 006-01: Tokenizer digest v2.2.2 (SEC-20)

- **RTM:** R-01. **Acceptance:** TASK AC-1.1 to AC-1.7.

## Changes

- `python/inguard/sidecar/model.py` — `DEFAULT_HORIZON_TOKENIZER_SHA256` and its comment.
- `assets/policies/default-v1.yaml`, `eval/stop-eval-policy.yaml` — `revision`, `version` `1.1.1`.
- `corpus/normalize.json` — two OSC vectors with default options, one with `format_chars: false`.
- Pinned digests in `python/tests/` and `ts/test/`.
- README, CHANGELOG, architecture documents, `.AGENTS.md`, `docs/issues/sec-20-*.md`.

## Tests

- TC-UNIT-01 — the default digest equals the v2.2.2 literal and differs from the v2.2.1 value.
- TC-UNIT-02 — the corpus vectors `ansi_osc_bel`, `ansi_osc_st` keep the text in both runtimes.
- TC-REAL-01 — opt-in: raw OSC text gives more tokens than the same line without the payload, and
  its score is at least 0.5. Fails with the `678a931` tokenizer.

## Checklist

- [x] Tests first; each one failed once on the old digest
- [x] Token ids equal on all stored windows (AC-1.6)
- [x] Full regression of both runtimes
- [x] Documents and ledger
