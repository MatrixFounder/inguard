---
id: SEC-7
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-7-fence-rng-option-is-a-public-test-seam
---
# SEC-7: fence `rng` option is a public test seam

`FenceOptions.rng` / `LlmJudgeOptions.rng` let a caller inject the nonce source; only the length is checked. It is documented as test-only; production callers must not pass it.
