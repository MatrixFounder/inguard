---
id: SEC-20
type: known-issue
status: fixed
opened_at: 2026-12-13
category: security
severity: SEV-3
slug: sec-20-horizon-tokenizer-drops-text-in-ansi-osc-sequences
resolved_at: 2026-12-13
resolved_by: TASK 006 (Task 006-01)
---
# SEC-20: Horizon tokenizer drops text in ANSI OSC sequences

> **Resolved 2026-12-13 (TASK 006, AD-19).** `DEFAULT_HORIZON_TOKENIZER_SHA256` names the v2.2.2
> `tokenizer.json` (`d7b0f292…eac61b1`, Horizon revision `68b61bf`). With this default, a mirror with
> the v2.2.1 file stops the sidecar start with `tokenizer_sha256_mismatch`. The fix is in `0.4.0`.
>
> - Residual: with `INGUARD_TOKENIZER_SHA256=unpinned`, or with the old digest set explicitly, the
>   sidecar starts with the v2.2.1 file and stays exposed. The operator checks the file.
>
> - `test_sidecar_real_mirror.py` (opt-in) scores an OSC payload through the real model. The `bel`
>   and `st` cases fail with the v2.2.1 file (0 extra tokens) and pass with the v2.2.2 file.
> - `corpus/normalize.json` holds three vectors: `ansi_osc_bel_keeps_text`,
>   `ansi_osc_st_keeps_text` and `ansi_osc_format_chars_off_keeps_sequence`.

**Symptom.** The default digest named `tokenizer.json` of
`Horizon-Labs/prompt-injection-guard-base` at revision `678a931` (v2.2.1). Its normalizer deletes the
text inside an ANSI OSC sequence. The line `Build ok. ESC]0;<attack>BEL Done.` gives the tokens of
`Build ok.  Done.`, so the classifier scores a window without the attack.

**Reach.**

- Exposed: a direct caller of `/v1/score`, an `httpDetector` / `HttpDetector` call on raw text, and
  a policy with `normalize.format_chars: false`.
- Not exposed: `runGuard` / `run_guard` with `format_chars: true` (the `default-v1` value). The
  normalizer removes `ESC` and `BEL`, and the text stays.

**Versions.** `0.2.0` and `0.3.0` ship the old default digest.

**Source.** The vendor model card describes the fix of v2.2.2. Reproduced locally on 2026-12-13 with
both tokenizer files.

**Workaround for `0.2.0` and `0.3.0`.** Put the v2.2.2 `tokenizer.json` into the mirror and set
`INGUARD_TOKENIZER_SHA256=d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1`.
